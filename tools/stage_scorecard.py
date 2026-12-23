#!/usr/bin/env python3
"""Where each hand-drawn roof is lost: one score per stage, per roof.

The roof ledger (tools/roof_ledger.py) scores the reader's maps turned into
faces. It does not score what the build ships, and it stops before panels.
This scores the BUILD, stage by stage, on roofs with complete hand markup:

  outline  the built roof edge against the drawn one: overlap (IoU) and the
           share of each edge within EDGE_TOL_M of the other
  lines    the built ridges, hips, valleys and steps (edges two faces share)
           against the drawn ones: share found, share real, and the median
           distance from a drawn line to the nearest built one (ridge error)
  faces    built face count against drawn, and how many drawn faces have a
           built face of their own (overlap FACE_IOU or more, one to one)
  pitch    tilt difference on the matched faces, weighted by area
  panels   the panel count on the built roof against the count the same
           packer places on the drawn roof

Each roof is built twice by the build's own function (tools/layout_ab.py):
blind (SOLAR_HIDE_LABELS=1, as if nobody had drawn it) and drawn (the markup
governs). Both come out in the same frame, so they are compared as they lie,
with no sliding to a best fit. The drawn build is the reference.

Blind means blind to the reader too: each roof is read by the fold model
that never trained on it (data/line_set/folds.json, J_fold<k>.pt), into a
folder of its own, and the paid photo readings are switched off (the shipped
method costs nothing per roof).

A roof is RIGHT at a stage on the ledger's bars: outline IoU 0.90 and 95% of
each edge within 0.5 m; 95% of line length found and real within 0.5 m;
every drawn face matched and the counts equal; panels within one panel or
10%. The first stage a roof fails, in the order outline, lines, faces,
panels, is where it is lost.

Two sets (data/roof_split.json, written by `split`): `tune`, the 100
reference roofs, which rules are fixed against; and `test`, every other
fully marked roof, which is scored and reported but never studied roof by
roof. A change ships when it lifts the test score.

    python tools/stage_scorecard.py split
    python tools/stage_scorecard.py run   <label> [--set tune|test|all] [--jobs N]
    python tools/stage_scorecard.py score <label>
    python tools/stage_scorecard.py diff  <label a> <label b>
    python tools/stage_scorecard.py run   <label> --given outline   # the drawn outline given, the rest blind

Outputs: data/stage_scores/<label>/{<region>_blind.json, <region>_drawn.json,
readings/, scores.json}. Environment switches (SOLAR_*) pass through to the
blind build, so a change is scored by running a new label with its switch.
"""
import argparse
import json
import os
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
OUT = ROOT / "data" / "stage_scores"
SPLIT = Path(os.environ.get("SOLAR_ROOF_SPLIT") or ROOT / "data" / "roof_split.json")
EDGE_TOL_M = 0.5
LINE_TOL_M = 0.5
FACE_IOU = 0.8
MIN_FACE_M2 = 1.0
OUTLINE_BAND_M = 0.4      # a seam this close to the roof edge is the edge
SEAM_GAP_M = 0.2
BODY_MIN_WIDTH_M = 1.0    # an outline error this wide is a body (porch, deck, wing), not an edge a little off
BODY_MIN_M2 = 0.5
RIDGE_CAP_M = 5.0         # a drawn line with no built line near it counts this far
STAGES = ("outline", "lines", "faces", "panels")
# The switches the live Queenstown build was read and built with
# (tools/reader_build.sh, the 1 Dec district rebuild). A scorecard run with
# fewer of them scores some other method: the first runs (20 Dec) set four
# of the twelve and were not the live method.
LIVE_ENV = {"SOLAR_POINT_MERGE_LOOSE": "1", "SOLAR_ROOF_EDGE": "survey", "SOLAR_POINT_GAP_SEAMS": "1",
            "SOLAR_READ_MAIN_PLANE": "1", "SOLAR_KEEP_READ_FACES": "1", "SOLAR_STUDENT_LEADS": "1",
            "SOLAR_KEEP_UNREAD_FACE": "1"}
READER_ENV = {"SOLAR_LINE_READER": "graph", "SOLAR_LINES_ARCH": "vitb14", "SOLAR_LINE_STRAIGHT": "1",
              "SOLAR_LINE_PLANES": "1", "SOLAR_LINE_EDGE_FIT": "1", "SOLAR_ST_KEEP_EDGE": "1",
              "SOLAR_LINE_READER_SURVEY_EDGE": "1"}
VOID = {"absent", "not_building", "unclear"}


def _labels():
    return json.loads((ROOT / "data" / "roof_labels.json").read_text())["buildings"]


def split(_a=None):
    """tune = the 100 reference roofs; test = every other fully marked roof
    that is not one of the 30 held back in data/roof_set.json."""
    B = _labels()
    ref = json.loads((ROOT / "data" / "roof100.json").read_text())["roofs"]
    hold = {str(h["id"]) for h in json.loads((ROOT / "data" / "roof_set.json").read_text())["holdout"]}
    tune = [{"id": r["id"], "cls": r["cls"], "region": B[r["id"]]["area"]} for r in ref]
    seen = {r["id"] for r in ref}
    test = [{"id": k, "region": v["area"]} for k, v in sorted(B.items())
            if k not in seen and k not in hold and v.get("complete") and v.get("faces")
            and not v.get("problem") and v.get("area")]
    SPLIT.write_text(json.dumps({
        "rule": "tune: the 100 reference roofs (data/roof100.json). test: every other roof marked "
                "complete with no problem noted, outside the 30 held back. Rules are fixed on tune; "
                "test is scored, never studied roof by roof.",
        "tune": tune, "test": test}, indent=1))
    print(f"tune {len(tune)}, test {len(test)} -> {SPLIT}")


def _roofs(which):
    s = json.loads(SPLIT.read_text())
    sets = ("tune", "test") if which == "all" else (which,)
    return [dict(r, set=k) for k in sets for r in s[k]]


def run(a):
    out = OUT / a.label
    (out / "readings").mkdir(parents=True, exist_ok=True)
    roofs = _roofs(a.set)
    folds = json.loads((ROOT / "data" / "line_set" / "folds.json").read_text())
    py = sys.executable
    by_region = defaultdict(list)
    for r in roofs:
        by_region[r["region"]].append(int(r["id"]))
    # the live switches are defaults: one set in the environment wins, so a
    # label can score another method (SOLAR_STUDENT_LEADS=0: the LiDAR planes lead)
    base = dict(LIVE_ENV, **os.environ, SOLAR_VISION_FACES_DIR=str(out / "no_paid_readings"),
                SOLAR_STUDENT_FACES_DIR=str(out / "readings"))
    # --given outline: the drawn outline is kept and only the lines are hidden,
    # in the reading and the build alike; the reader keeps the edge it is given
    hide = "lines" if a.given == "outline" else "1"
    given = {"SOLAR_LINE_READER_EDGE": "given"} if a.given == "outline" else {}
    # 1. each roof read by the fold model that never saw it (a roof outside
    #    the folds was in no model's training: fold 0 reads it)
    if not a.no_read:
        jobs = defaultdict(list)
        for r in roofs:
            jobs[(r["region"], int(folds.get(str(r["id"]), 0)))].append(str(r["id"]))
        def read(job):
            (region, k), ids = job
            model = ROOT / "data" / "line_set" / "runs" / f"J_fold{k}.pt"
            env = dict(READER_ENV, **base, **given, SOLAR_HIDE_LABELS=hide, SOLAR_LINE_READER_MODEL=str(model))
            p = subprocess.run([py, "tools/line_reader_faces.py", region, "--out", str(out / "readings"),
                                "--jobs", str(min(a.jobs, 4, len(ids))), "--ids", *ids],
                               cwd=ROOT, env=env, capture_output=True, text=True)
            tail = [l for l in p.stdout.splitlines() if l.startswith("line_reader_faces")]
            return f"read {region} fold {k}: {tail[-1] if tail else p.stderr[-400:]}"
        # A region and fold is one reader process, and most hold one to three
        # roofs: run one after another, 53 of them took an hour of a 75-minute
        # run with 4 of 16 cores busy. Several at once, each on its own roofs
        # and its own output files.
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max(1, a.jobs // 4)) as ex:
            for line in ex.map(read, sorted(jobs.items())):
                print(line, flush=True)
    # 2. the build's own function, blind and drawn
    for region, ids in sorted(by_region.items()):
        for kind, extra in (("blind", {"SOLAR_HIDE_LABELS": hide}), ("drawn", {})):
            dst = out / f"{region}_{kind}.json"
            if dst.exists() and not a.force:
                continue
            p = subprocess.run([py, "tools/layout_ab.py", region, "--jobs", str(a.jobs), "--out", str(dst),
                                "--ids", *map(str, ids)], cwd=ROOT, env=dict(base, **extra),
                               capture_output=True, text=True)
            tail = [l for l in p.stdout.splitlines() if "roofs in" in l]
            print(f"{kind} {region}: {tail[-1] if tail else p.stderr[-400:]}", flush=True)
    score(a)


def _seams(polys, outline):
    """Edges two faces share, away from the roof edge."""
    from shapely.ops import unary_union
    s = []
    for i, p in enumerate(polys):
        for q in polys[i + 1:]:
            if p.distance(q) > SEAM_GAP_M:
                continue
            x = p.boundary.intersection(q.buffer(SEAM_GAP_M))
            if not x.is_empty and x.length > 0.3:
                s.append(x)
    if not s:
        return None
    u = unary_union(s).difference(outline.boundary.buffer(OUTLINE_BAND_M))
    return u if (not u.is_empty and u.length > 0.3) else None


def _bodies(g):
    """Area of the parts of `g` over BODY_MIN_WIDTH_M wide, m2."""
    o = g.buffer(-BODY_MIN_WIDTH_M / 2).buffer(BODY_MIN_WIDTH_M / 2)
    return round(sum(q.area for q in getattr(o, "geoms", [o]) if q.area >= BODY_MIN_M2), 1)


def _near_share(a, b, tol):
    """Share of line a's length within tol of b."""
    return a.intersection(b.buffer(tol)).length / max(a.length, 1e-9)


def _median_gap(a, b):
    """Median distance from points every 0.25 m along a to b, capped."""
    import numpy as np
    parts = list(a.geoms) if hasattr(a, "geoms") else [a]
    d = []
    for ln in parts:
        if ln.geom_type not in ("LineString", "LinearRing"):
            continue
        for t in np.arange(0.0, ln.length + 1e-9, 0.25):
            d.append(min(RIDGE_CAP_M, ln.interpolate(float(t)).distance(b)))
    return float(np.median(d)) if d else None


def score_roof(drawn, built):
    """drawn, built: {"facet": [(polygon, slope_deg)], "panel": n}. One row."""
    from shapely.ops import unary_union
    D = [(p, s) for p, s in drawn["facet"] if p.area >= MIN_FACE_M2]
    G = [(p, s) for p, s in built["facet"] if p.area >= MIN_FACE_M2]
    close = lambda ps: unary_union([q.buffer(0.15) for q, _ in ps]).buffer(-0.15)
    row = {"faces_drawn": len(D), "faces_built": len(G),
           "panels_drawn": drawn["panel"], "panels_built": built["panel"]}
    if not D:
        return None
    od = close(D)
    if not G:
        row.update(extra_m2=0.0, missing_m2=round(od.area, 1))
        row.update(outline_iou=0.0, edge_found=0.0, edge_real=0.0, line_found=0.0, line_real=1.0,
                   ridge_err_m=RIDGE_CAP_M, faces_matched=0, face_iou=0.0, pitch_err_deg=None)
    else:
        og = close(G)
        row["outline_iou"] = od.intersection(og).area / max(od.union(og).area, 1e-9)
        row["edge_found"] = _near_share(od.boundary, og.boundary, EDGE_TOL_M)
        row["edge_real"] = _near_share(og.boundary, od.boundary, EDGE_TOL_M)
        # roof built where none is drawn, and drawn roof not built, counting
        # only bodies over BODY_MIN_WIDTH_M wide: a porch, a deck, a wing,
        # as against an edge that is a little off all the way along
        row["extra_m2"], row["missing_m2"] = _bodies(og.difference(od)), _bodies(od.difference(og))
        ld, lg = _seams([p for p, _ in D], od), _seams([p for p, _ in G], og)
        if ld is None and lg is None:
            row.update(line_found=1.0, line_real=1.0, ridge_err_m=0.0)
        elif ld is None:
            row.update(line_found=1.0, line_real=0.0, ridge_err_m=0.0)
        elif lg is None:
            row.update(line_found=0.0, line_real=1.0, ridge_err_m=RIDGE_CAP_M)
        else:
            row.update(line_found=_near_share(ld, lg, LINE_TOL_M), line_real=_near_share(lg, ld, LINE_TOL_M),
                       ridge_err_m=_median_gap(ld, lg))
        # one built face per drawn face, best overlaps first
        pairs = sorted(((p.intersection(q).area / max(p.union(q).area, 1e-9), i, j)
                        for i, (p, _) in enumerate(D) for j, (q, _) in enumerate(G)), reverse=True)
        ui, uj, match = set(), set(), {}
        for v, i, j in pairs:
            if v < 1e-6:
                break
            if i in ui or j in uj:
                continue
            ui.add(i); uj.add(j); match[i] = (j, v)
        area = sum(p.area for p, _ in D)
        row["faces_matched"] = sum(1 for i, (j, v) in match.items() if v >= FACE_IOU)
        row["face_iou"] = sum(D[i][0].area * v for i, (j, v) in match.items()) / area
        good = [(D[i][0].area, abs(D[i][1] - G[j][1])) for i, (j, v) in match.items()
                if v >= FACE_IOU and D[i][1] is not None and G[j][1] is not None]
        row["pitch_err_deg"] = (sum(w * e for w, e in good) / sum(w for w, _ in good)) if good else None
    pd_, pb = row["panels_drawn"], row["panels_built"]
    row["panel_err"] = pb - pd_
    ok = {
        "outline": row["outline_iou"] >= 0.90 and row["edge_found"] >= 0.95 and row["edge_real"] >= 0.95,
        "lines": row["line_found"] >= 0.95 and row["line_real"] >= 0.95,
        "faces": row["faces_matched"] == len(D) and len(G) == len(D),
        "panels": abs(pb - pd_) <= max(1.0, 0.10 * pd_),
    }
    row["ok"] = ok
    row["lost_at"] = next((s for s in STAGES if not ok[s]), None)
    for k, v in list(row.items()):
        if isinstance(v, float):
            row[k] = round(v, 3)
    return row


def _load(fp):
    from shapely.geometry import shape
    from shapely.ops import transform as tf
    from pyproj import Transformer
    T = Transformer.from_crs(4326, 2193, always_xy=True).transform
    out = defaultdict(lambda: {"facet": [], "panel": 0})
    doc = json.loads(fp.read_text())
    out["_ids"] = {str(i) for i in doc.get("ids") or []}
    for f in doc.get("features") or []:
        q = f["properties"]
        if q.get("kind") == "facet":
            g = tf(T, shape(f["geometry"])).buffer(0)
            for part in (g.geoms if hasattr(g, "geoms") else [g]):
                out[str(q["building_id"])]["facet"].append((part, q.get("slope_deg")))
        elif q.get("kind") == "panel":
            out[str(q["building_id"])]["panel"] += 1
    return out


def moved_back(built, mv):
    """A blind roof with its reading's LiDAR move taken off (`mv`, metres; None or zeros: as it is).

    A reading stored with the LiDAR's move onto the photo (src/lidar_move.py) is built that far from where
    the same faces stood without it, and the drawn build has no such move: the two are compared where the
    photo shows them. The move comes off every blind face of the roof, which is wrong by the move for a
    roof the build did not take from its reading."""
    if not mv or not (mv[0] or mv[1]):
        return built
    from shapely.affinity import translate
    return dict(built, facet=[(translate(g, mv[0], mv[1]), s) for g, s in built["facet"]])


def score(a):
    out = OUT / a.label
    rows = {}
    for r in _roofs("all"):
        fb, fd = out / f"{r['region']}_blind.json", out / f"{r['region']}_drawn.json"
        if not (fb.exists() and fd.exists()):
            continue
        key = (fb, fd)
        if key not in score.__dict__.setdefault("cache", {}):
            score.cache[key] = (_load(fb), _load(fd))
        blind, drawn = score.cache[key]
        if str(r["id"]) not in blind["_ids"] or str(r["id"]) not in drawn["_ids"]:
            continue            # not built under this label
        try:
            mv = json.loads((out / "readings" / f"{r['id']}.json").read_text()).get("lidar_move")
        except (OSError, ValueError):
            mv = None
        built = moved_back(blind[str(r["id"])], mv)
        row = score_roof(drawn[str(r["id"])], built)
        if row is None:
            continue            # the drawn build made no faces: no reference
        row.update(set=r["set"], region=r["region"], cls=r.get("cls"),
                   read=(out / "readings" / f"{r['id']}.json").exists())
        rows[str(r["id"])] = row
    (out / "scores.json").write_text(json.dumps(rows, indent=1))
    report(a.label, rows)


def summary(rows):
    import statistics as st
    n = len(rows)
    if not n:
        return {}
    v = list(rows.values())
    med = lambda k: round(st.median([r[k] for r in v if r.get(k) is not None]), 3)
    s = {"roofs": n, "all_right": sum(1 for r in v if r["lost_at"] is None)}
    for g in STAGES:
        s[f"{g}_right"] = sum(1 for r in v if r["ok"][g])
        s[f"lost_at_{g}"] = sum(1 for r in v if r["lost_at"] == g)
    s.update(outline_iou=med("outline_iou"), ridge_err_m=med("ridge_err_m"), face_iou=med("face_iou"),
             pitch_err_deg=med("pitch_err_deg"),
             face_count_equal=sum(1 for r in v if r["faces_built"] == r["faces_drawn"]),
             face_count_more=sum(1 for r in v if r["faces_built"] > r["faces_drawn"]),
             face_count_fewer=sum(1 for r in v if r["faces_built"] < r["faces_drawn"]),
             panels_drawn=sum(r["panels_drawn"] for r in v), panels_built=sum(r["panels_built"] for r in v),
             panel_abs_err_share=round(sum(abs(r["panel_err"]) for r in v) / max(1, sum(r["panels_drawn"] for r in v)), 3))
    return s


def report(label, rows):
    for name in ("tune", "test"):
        sub = {k: r for k, r in rows.items() if r["set"] == name}
        if not sub:
            continue
        s = summary(sub)
        print(f"\n{label} / {name}: {s['roofs']} roofs, {s['all_right']} right at every stage")
        print("  stage     right   lost here (first failure)   right of those right so far")
        alive = list(sub.values())
        for g in STAGES:
            cond = sum(1 for r in alive if r["ok"][g])
            print(f"  {g:8s} {s[g + '_right']:5d}   {s['lost_at_' + g]:5d}                       {cond} of {len(alive)}")
            alive = [r for r in alive if r["ok"][g]]
        print(f"  medians: outline IoU {s['outline_iou']}, ridge error {s['ridge_err_m']} m, face IoU {s['face_iou']}, "
              f"pitch error {s['pitch_err_deg']} deg")
        bad = [r for r in sub.values() if not r["ok"]["outline"]]
        ex, mi = [r for r in bad if r.get("extra_m2", 0) > 0], [r for r in bad if r.get("missing_m2", 0) > 0]
        both = sum(1 for r in ex if r.get("missing_m2", 0) > 0)
        print(f"  outline failures ({len(bad)}): roof built where none is drawn on {len(ex)}, drawn roof missing on {len(mi)} "
              f"(both on {both}); edge off with no body {len(bad) - len(ex) - len(mi) + both}")
        print(f"  face count: equal {s['face_count_equal']}, more built {s['face_count_more']}, fewer built {s['face_count_fewer']}")
        print(f"  panels: {s['panels_built']} built against {s['panels_drawn']} on the drawn roofs; "
              f"summed error per roof {100 * s['panel_abs_err_share']:.0f}% of the drawn total")


def diff(a):
    """Roof by roof, two labels: which roofs changed state at which stage, and
    a paired sign test on each continuous measure (tools/roof_ledger.py's
    rule: no accept or reject on one coarse count)."""
    from math import comb
    A = json.loads((OUT / a.label / "scores.json").read_text())
    B = json.loads((OUT / a.other / "scores.json").read_text())
    for name in ("tune", "test"):
        ids = [k for k in A if k in B and A[k]["set"] == name]
        if not ids:
            continue
        print(f"\n{a.label} -> {a.other} / {name}: {len(ids)} roofs")
        for g in STAGES + ("all",):
            st = (lambda r: r["lost_at"] is None) if g == "all" else (lambda r: r["ok"][g])
            gain = [k for k in ids if not st(A[k]) and st(B[k])]
            loss = [k for k in ids if st(A[k]) and not st(B[k])]
            print(f"  {g:8s} gained {len(gain):3d}  lost {len(loss):3d}" + (f"   lost: {' '.join(loss[:12])}" if loss and name == "tune" else ""))
        for k_, better in (("outline_iou", 1), ("face_iou", 1), ("ridge_err_m", -1), ("pitch_err_deg", -1)):
            d = [better * (B[k][k_] - A[k][k_]) for k in ids if A[k].get(k_) is not None and B[k].get(k_) is not None]
            up, dn = sum(1 for x in d if x > 1e-3), sum(1 for x in d if x < -1e-3)
            n = up + dn
            p = min(1.0, 2 * sum(comb(n, i) for i in range(0, min(up, dn) + 1)) / 2 ** n) if n else 1.0
            print(f"  {k_:14s} better on {up}, worse on {dn}, sign test p = {p:.3f}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["split", "run", "score", "diff"])
    ap.add_argument("label", nargs="?")
    ap.add_argument("other", nargs="?")
    ap.add_argument("--set", default="all", choices=["tune", "test", "all"])
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--given", choices=["outline"], default=None,
                    help="give the blind build the drawn outline: what the later stages score when the outline is right")
    ap.add_argument("--no-read", action="store_true", help="keep the readings already in the label's folder")
    ap.add_argument("--force", action="store_true", help="rebuild regions already built under this label")
    a = ap.parse_args()
    {"split": split, "run": run, "score": score, "diff": diff}[a.what](a)


if __name__ == "__main__":
    main()
