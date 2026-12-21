"""Try roof-edge rules on saved reader maps, with no model and no VM: each
rule's edge scored against the drawn outline on the scorecard's outline bars.

A scorecard run with SOLAR_LINE_READER_DUMP=<dir> saves each roof's maps and
the edge the reader was given (src/line_reader.py). This rebuilds the edges
the reader can choose from (given: the surveyed outline with the photo
shift; own: the reader's roof area; fit: the surveyed outline slid onto the
edge map; live: the edge the reading used) and one trial rule (pieces), and
scores each. On the 100 tuning roofs its "live" row agrees with the
scorecard's outline stage on 94 (46 right against 44; median overlap
difference 0.002), so a rule that does not win here is not worth a VM run.

    python tools/experiments/outline_lab.py <maps dir> <label dir>/readings <label dir> [--set tune|test] [--ids ...]

Never run with --set test while fixing a rule: score it once, at the end.
"""
import argparse, json, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tools"))
import stage_scorecard as S
from shapely.geometry import Polygon
from shapely.affinity import affine_transform, translate
from shapely.ops import unary_union

NAMES = ["line", "core", "ridge", "valley", "cliff", "outline", "join", "roof"]


def big(g):
    g = g.buffer(0)
    return max(g.geoms, key=lambda q: q.area) if hasattr(g, "geoms") and len(g.geoms) else g


def mean_in(arr, poly):
    """Mean of a map inside a polygon (pixel frame)."""
    from rasterio.features import rasterize
    m = rasterize([(poly, 1)], out_shape=arr.shape, fill=0, dtype="uint8").astype(bool)
    return float(arr[m].mean()) if m.any() else 0.0


def pieces(g, w_px, min_px2):
    """Bodies of g at least w_px wide."""
    o = g.buffer(-w_px / 2).buffer(w_px / 2)
    return [q for q in getattr(o, "geoms", [o]) if q.area >= min_px2]


def rule_pieces(fit, own, roof, ppm, lo=0.35, hi=0.65, w_m=1.0, min_m2=1.0):
    """The slid survey outline, less its bodies the roof map says are not roof,
    plus bodies of the reader's own roof area the roof map is sure of."""
    w, a = w_m * ppm, min_m2 * ppm * ppm
    out = fit
    if own is not None:
        for q in pieces(fit.difference(own), w, a):
            if mean_in(roof, q) < lo:
                out = out.difference(q.buffer(0.1 * ppm))
        for q in pieces(own.difference(fit), w, a):
            if mean_in(roof, q) > hi:
                out = out.union(q.buffer(0.1 * ppm))
    out = big(out.buffer(0.15 * ppm).buffer(-0.15 * ppm))
    return out.simplify(0.05 * ppm)


def candidates(d, params):
    from src import line_graph as LG
    maps = d["maps"].astype(np.float32) / 255.0
    edge_map, roof = maps[NAMES.index("outline")], maps[NAMES.index("roof")]
    *b, mpp = d["frame"]; ppm = 1.0 / mpp
    given = big(Polygon(d["given"]))
    live = big(Polygon(d["edge"]))
    try:
        own = LG.roof_outline(roof, edge_map)
        own = big(own) if own is not None and not own.is_empty else None
    except Exception:
        own = None
    fit, iou = LG.fit_outline(given, edge_map, roof, ppm)
    out = {"given": given, "live": live, "fit": fit}
    if own is not None:
        out["own"] = own
    out["pieces"] = rule_pieces(fit, own, roof, ppm, **params) if iou >= LG.EDGE_FIT_MIN_IOU else (own or fit)
    return out, (b, mpp)


def to_m(poly, b, mpp, shift):
    g = affine_transform(poly, [mpp, 0, 0, -mpp, b[0], b[3]])
    return translate(g, shift[0], shift[1])


def outline_row(od, og):
    r = {"iou": od.intersection(og).area / max(od.union(og).area, 1e-9),
         "found": S._near_share(od.boundary, og.boundary, S.EDGE_TOL_M),
         "real": S._near_share(og.boundary, od.boundary, S.EDGE_TOL_M),
         "extra": S._bodies(og.difference(od)), "missing": S._bodies(od.difference(og))}
    r["right"] = r["iou"] >= 0.90 and r["found"] >= 0.95 and r["real"] >= 0.95
    return r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("maps"); ap.add_argument("readings"); ap.add_argument("drawn")
    ap.add_argument("--set", default="tune"); ap.add_argument("--ids", nargs="*")
    ap.add_argument("--lo", type=float, default=0.35); ap.add_argument("--hi", type=float, default=0.65)
    ap.add_argument("--out")
    a = ap.parse_args()
    split = json.loads((ROOT / "data" / "roof_split.json").read_text())
    roofs = [dict(r, set=k) for k in ("tune", "test") for r in split[k]]
    roofs = [r for r in roofs if (a.ids and str(r["id"]) in a.ids) or (not a.ids and r["set"] == a.set)]
    drawn = {}
    rows = {}
    for r in roofs:
        i = str(r["id"]); fm = Path(a.maps) / f"{i}.npz"; fr = Path(a.readings) / f"{i}.json"
        fd = Path(a.drawn) / f"{r['region']}_drawn.json"
        if not (fm.exists() and fr.exists() and fd.exists()):
            continue
        if fd not in drawn:
            drawn[fd] = S._load(fd)
        D = [p for p, _ in drawn[fd][i]["facet"] if p.area >= S.MIN_FACE_M2]
        if not D:
            continue
        od = unary_union([q.buffer(0.15) for q in D]).buffer(-0.15)
        shift = json.loads(fr.read_text()).get("shift") or [0, 0]
        c, (b, mpp) = candidates(np.load(fm), {"lo": a.lo, "hi": a.hi})
        rows[i] = {k: outline_row(od, to_m(g, b, mpp, shift)) for k, g in c.items()}
    kinds = ["given", "own", "fit", "live", "pieces"]
    print(f"{len(rows)} roofs ({a.set if not a.ids else 'ids'})")
    for k in kinds:
        v = [r[k] for r in rows.values() if k in r]
        if not v:
            continue
        print(f"  {k:7s} right {sum(x['right'] for x in v):3d} of {len(v)}   median iou {np.median([x['iou'] for x in v]):.3f}"
              f"  found {np.median([x['found'] for x in v]):.2f}  extra body on {sum(x['extra'] > 0 for x in v)}"
              f"  missing body on {sum(x['missing'] > 0 for x in v)}")
    both = [(r["live"], r["pieces"]) for r in rows.values() if "live" in r and "pieces" in r]
    print(f"  pieces vs live: iou better on {sum(p['iou'] > l['iou'] + 1e-4 for l, p in both)}, worse on "
          f"{sum(p['iou'] < l['iou'] - 1e-4 for l, p in both)}; right gained "
          f"{sum(p['right'] and not l['right'] for l, p in both)}, lost {sum(l['right'] and not p['right'] for l, p in both)}")
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
