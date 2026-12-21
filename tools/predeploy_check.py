"""
Compare a build against the LIVE site before deploying it.

Three regressions were caught this way on 3 Sep, all of them introduced by
fixes that measured well:

  #4725584  465 panels -> 0   a borrowed plane dragged _area_weighted_inlier
                              below MIN_ROOF_CONFIDENCE and the roof was
                              withheld
  #4735242  156 panels -> 0   a 15 m2 markup on a 1,054 m2 building replaced
                              the whole partition
  23 buildings                withheld as low_confidence that had panels before

NONE of them were visible in tools/measure_facet_agreement.py, which is what
had been driving the work all day. That tool scores facet SHAPE against the
drawn markup; it has no idea whether a building ships any panels at all. A roof
can match the markup beautifully and show nothing on the map.

WHY AGAINST LIVE, NOT AGAINST THE LAST BUILD. `compare_builds.py --snapshot`
overwrites its baseline every run, so after two rebuilds in a day it compares a
build to itself and reports no change -- which happened. The deployed site is
the only baseline that cannot be overwritten by the thing being tested, and it
is also the thing people are actually looking at.

WHAT IS FLAGGED, worst first:
  ZEROED     had panels, now has none. The most visible failure there is: a
             building that simply disappears from the map.
  BIG DROP   lost more than DROP_FRAC of its panels AND more than DROP_MIN.
             Proportional alone flags every small shed; absolute alone flags
             every large roof.
  WITHHELD   newly carries a no_estimate_reason having been estimated before.
  OVERLAP    panels of two different buildings share ground (each region's
             summary `panel_overlap`, src/panel_overlap.py), or a region was
             emitted without that measure.
  LOST FACE  kept its estimate but lost more than FACE_DROP_FRAC of its
             roof-face area (from over FACE_MIN_M2): a face dropped or cut.

A drop is not automatically wrong -- better geometry legitimately removes
panels that were overlapping a ridge: on some faces better geometry adds
panels, on others it removes them. This does not judge.
It surfaces what a person should look at before pushing.

Usage:
    python tools/predeploy_check.py
    python tools/predeploy_check.py --live-url https://.../solar_potential.geojson
"""

import argparse
import json
import sys
import urllib.request
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parent.parent

LIVE_URL = ("https://rewiring-nz.github.io/nz-solar-potential/"
            "data/solar_potential.geojson")
NEW = ROOT / "data" / "solar_potential.geojson"

ZERO_MIN = 5        # ignore a building that only ever had a panel or two
DROP_FRAC = 0.30    # lost this share of its panels...
DROP_MIN = 20       # ...and at least this many
GONE_MAX = 25       # buildings with panels live may vanish from the new build
TOTAL_DROP_FRAC = 0.05  # a fall in the district's panels past this fails
FACE_DROP_FRAC = 0.08   # a building's roof-face area fell by this share...
FACE_MIN_M2 = 20.0      # ...from at least this much (tools/face_area_check.py)


def _summary_files(folder):
    """[(region id, path)] for every region summary under `folder`.

    A LINZ locality region is <council>/<town>/<suburb> and its summary is
    nested the same way (src/combine_regions.py), so a flat *.json glob saw
    only the legacy bbox regions and listed every locality as missing."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    return sorted((sp.relative_to(folder).with_suffix("").as_posix(), sp)
                  for sp in folder.rglob("*.json"))


def _from_summary(doc, into):
    """One region summary's buildings into `into` ({id: properties}). Returns
    whether the summary carries face areas and withheld reasons (emitted
    since src/emit_region.py wrote them)."""
    for b, (panels, kwh) in doc.get("ladder", {}).items():
        into[int(b)] = {"panel_count": panels, "fill_panels_100": panels,
                        "ac_kwh_year": kwh, "building_id": int(b)}
    for b, m2 in (doc.get("face_m2") or {}).items():
        if int(b) in into:
            into[int(b)]["face_m2"] = m2
    for b, why in (doc.get("withheld") or {}).items():
        if int(b) in into:
            into[int(b)]["no_estimate_reason"] = why
    return "face_m2" in doc, "withheld" in doc


def face_area_lost(live, new, skip=()):
    """Buildings whose roof-face area fell between the builds: [(id, before
    m2, after m2)], largest loss first.

    THE SEGMENTATION READS THE SAME ROOF, so a building's total face area
    should barely move whatever the layout code does. v51's worst bug -- a
    face split at a narrow neck and the smaller piece dropped, 230 m2 of
    12/16 Kent Street gone -- showed as a panel drop among many, and plainly
    as lost face area. Only buildings with an area in BOTH builds are
    compared: a summary emitted before face areas were recorded has none, and
    a roof that lost its whole estimate is already under ZEROED or WITHHELD
    (`skip`)."""
    out = []
    for b in set(live) & set(new):
        if b in skip:
            continue
        before, after = live[b].get("face_m2"), new[b].get("face_m2")
        if before is None or after is None:
            continue
        if before > FACE_MIN_M2 and after < (1 - FACE_DROP_FRAC) * before:
            out.append((b, before, after))
    return sorted(out, key=lambda r: r[2] - r[1])


def _panels(p):
    """Panels actually placed on this roof.

    THIS USED TO PREFER fill_panels_100, AND THAT MADE THE GATE LIE. The two
    are the same number by definition -- fill_panels_100 counts the panels at
    or below rank 100, which is all of them -- so preferring one over the
    other should never matter. It matters when the file is internally
    inconsistent, which the LIVE file is: on 21 Sep, 13,265 of its 15,353
    buildings carried a ladder that disagreed with their own panel_count,
    overstating the district by 116,470 panels (+18%). The ladder was baked
    from one generation of layouts and the count spliced in from another.

    Comparing that inflated ladder against a freshly-baked build reported a
    14% COLLAPSE on a build that in fact placed 1.5% MORE panels -- a false
    alarm big enough to stop a good release, and, pointed the other way, big
    enough to wave a bad one through.

    So: count what was placed, and let _ladder_consistent() report the
    disagreement as the defect it is instead of silently pricing it in.
    """
    return p.get("panel_count", 0) or 0


def _ladder_consistent(props_by_id, label):
    """fill_panels_100 must equal panel_count. Report where it does not."""
    bad = [(b, p) for b, p in props_by_id.items()
           if "fill_panels_100" in p
           and (p.get("fill_panels_100") or 0) != (p.get("panel_count") or 0)]
    if not bad:
        return
    over = sum((p.get("fill_panels_100") or 0) - (p.get("panel_count") or 0)
               for _, p in bad)
    print(f"\n  STALE DENSITY LADDER IN THE {label} BUILD")
    print(f"    {len(bad)} of {len(props_by_id)} buildings have fill_panels_100 "
          f"disagreeing with panel_count, {over:+,} panels")
    print("    The dashboard reads the ladder and the map draws the count, so "
          "they are telling\n    different stories about the same roof. "
          "Re-run src/bake_density_deciles.py.")


def _live_from_summaries(site):
    """The LIVE build as the site serves it: its per-region summaries, found
    through the site's own site-config.js dataBase (the tiles bucket since
    30 Sep). None where the site has none.

    THE GATE COMPARED AGAINST A FROZEN FILE. It read the site's
    data/solar_potential.geojson, which the build stopped producing when it
    went per-region -- so 'live' stayed the 21 Sep release (655,000 panels)
    through v40, v41 and v42, and every drop was measured against v39."""
    import re
    with urllib.request.urlopen(site + "site-config.js", timeout=60) as r:
        cfg = r.read().decode()
    m = re.search(r'dataBase:\s*"([^"]+)"', cfg)
    base = m.group(1) if m else site
    try:
        with urllib.request.urlopen(base + "data/build_summary.json", timeout=60) as r:
            regions = json.loads(r.read().decode()).get("regions") or []
    except Exception:
        return None
    if (not isinstance(regions, list) or not regions or
            any(not isinstance(region, str) or not region for region in regions) or
            len(set(regions)) != len(regions)):
        raise ValueError("live build summary has an invalid region list")
    live, no_face = {}, []
    for name in regions:
        with urllib.request.urlopen(f"{base}data/summaries/{name}.json", timeout=60) as r:
            doc = json.loads(r.read().decode())
        has_face, has_why = _from_summary(doc, live)
        if not has_face:
            no_face.append(name)
    print(f"  live: {len(live):,} buildings from {len(regions)} region summaries at {base}")
    _live_from_summaries.regions = list(regions)
    _live_from_summaries.no_face = no_face
    return live or None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--live-url", default=LIVE_URL)
    ap.add_argument("--new", default=str(NEW))
    ap.add_argument("--candidate-dir", type=Path,
                    help="compare a frozen release's site/data and regions instead of working data")
    ap.add_argument("--top", type=int, default=15)
    ap.add_argument("--accept-drop", metavar="REASON",
                    help="let a district-wide fall past TOTAL_DROP_FRAC through, saying why")
    a = ap.parse_args()

    data = a.candidate_dir / "site" / "data" if a.candidate_dir else ROOT / "data"
    region_inputs = a.candidate_dir / "regions" if a.candidate_dir else ROOT / "data" / "regions"
    newp = data / "solar_potential.geojson" if a.candidate_dir else Path(a.new)
    summaries = data / "summaries"
    if a.candidate_dir and not summaries.is_dir():
        print(f"candidate regional summaries are missing: {summaries}")
        return 2
    if not newp.exists() and not summaries.is_dir():
        print(f"no build at {newp} and no {summaries}")
        return 2
    print(f"fetching the live build from {a.live_url.split('/data/')[0]} ...")
    try:
        # NO FALLBACK to the site's old merged file: it is frozen at the 21
        # Sep release, so a blip fetching the summaries made the gate compare
        # against a months-old baseline and say so in one easily missed line.
        live = _live_from_summaries(a.live_url.split("/data/")[0] + "/")
        if live is None:
            raise RuntimeError("the live site's build_summary.json or region summaries could not be read")
    except Exception as e:
        print(f"could not fetch live: {type(e).__name__}: {e}")
        print("Refusing to pass a check that did not run.")
        return 2
    # THE NEW BUILD IS PER-REGION SUMMARIES NOW (docs/maintainers/scale-architecture.md).
    # Each carries a per-building [panel_count, kwh] ladder; that is what the
    # gate compares. The merged file is read only where a checkout still has
    # one and no summaries.
    twice, unchecked, overlapping, new_no_face = {}, [], [], []
    summary_files = sorted(summaries.rglob("*.json")) if summaries.is_dir() else []
    if a.candidate_dir and not summary_files:
        print("candidate has no regional summaries")
        return 2
    summary_name = lambda path: path.relative_to(summaries).with_suffix("").as_posix()
    if summary_files:
        try:
            regions = json.loads((data / "build_summary.json").read_text())["regions"]
            if (not isinstance(regions, list) or not regions or
                    any(not isinstance(region, str) or not region for region in regions) or
                    len(set(regions)) != len(regions) or
                    set(regions) != {summary_name(sp) for sp in summary_files}):
                raise ValueError("region list and per-region summaries differ")
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"Cannot verify regional coverage: {exc}")
            return 2
    if summary_files:
        new, owners = {}, {}
        local_reasons = set()   # regions whose summary predates "withheld"
        for sp in summary_files:
            region = summary_name(sp)
            summary = json.loads(sp.read_text())
            if not isinstance(summary, dict) or summary.get("region") != region:
                print(f"Cannot verify regional coverage: {region} summary has the wrong identity")
                return 2
            has_face, has_why = _from_summary(summary, new)
            if not has_face:
                new_no_face.append(region)
            if not has_why:
                local_reasons.add(region)
            for b in summary.get("ladder", {}):
                owners.setdefault(int(b), []).append(region)
        print(f"new build: {len(new):,} buildings from {len(summary_files)} region summaries")
        # A building in two regions' summaries is drawn and counted twice on
        # the map (567 of them shipped in v47 before this check existed).
        twice = {b: r for b, r in owners.items() if len(r) > 1}
        # WHY A ROOF HAS NO PANELS. The summaries carry only panels and kWh,
        # so since the build went per-region NEWLY WITHHELD could never fire:
        # v50 withheld a Wanaka shed that had 30 panels and the gate said 0.
        # The reason is in the summary ("withheld") since emit_region wrote
        # it there. For a region emitted before that, it is read from this
        # checkout's data/regions copy, which on a laptop can be months
        # older than the summaries pulled from the VM.
        for r in sorted(local_reasons):
            sp = region_inputs / r / "solar_potential.geojson"
            if not sp.exists():
                continue
            for f in json.loads(sp.read_text())["features"]:
                pr = f["properties"]
                b = pr.get("building_id")
                if pr.get("no_estimate_reason") and b is not None and int(b) in new:
                    new[int(b)]["no_estimate_reason"] = pr["no_estimate_reason"]
        # THE WORKINGS MUST ADD UP. emit_region re-derives every panel's kWh
        # from the inputs the browser is given and refuses to emit when they
        # disagree; this is the second lock, so a region emitted by older
        # code (no check) or without its sunlight file cannot ship.
        sun = data / "sun"
        for sp in summary_files:
            region = summary_name(sp)
            w = json.loads(sp.read_text()).get("workings")
            if not w:
                unchecked.append(f"{region}: no workings check (emitted before it existed)")
            elif w.get("mismatched") or w.get("missing_inputs") or w.get("faces_mismatched"):
                unchecked.append(f"{region}: workings do not reproduce kWh {w}")
            elif not (sun / f"{region}.json").exists():
                unchecked.append(f"{region}: no sunlight file for the workings")
        # NO TWO BUILDINGS' PANELS IN ONE PLACE. emit_region measures every
        # region (src/panel_overlap.py); v100 shipped 226 pairs, the worst
        # two units under one roof each drawn with the whole roof's panels
        # (2/14 Vancouver Drive). A region emitted before the measure
        # existed cannot ship either: it has not been looked at.
        for sp in summary_files:
            region = summary_name(sp)
            po = json.loads(sp.read_text()).get("panel_overlap")
            if not isinstance(po, dict) or not isinstance(po.get("pairs"), int):
                overlapping.append(f"{region}: not measured (emitted before the check existed)")
            elif po["pairs"]:
                worst = ", ".join(f"#{w[0]} x #{w[1]} {w[2]} m2" for w in (po.get("worst") or [])[:3])
                overlapping.append(f"{region}: {po['pairs']} pairs  {worst}")
    else:
        new = {int(f["properties"]["building_id"]): f["properties"]
               for f in json.loads(newp.read_text())["features"]
               if f["properties"].get("building_id") is not None}
    _ladder_consistent(live, "LIVE")
    _ladder_consistent(new, "NEW")

    # VANISHED. Comparing only the buildings in both builds let a missing
    # region (its data/out pruned, a fresh checkout) drop thousands of roofs
    # from the map with the gate at 0.
    gone = sorted(b for b in set(live) - set(new) if _panels(live[b]) >= ZERO_MIN)
    live_regions = set(getattr(_live_from_summaries, "regions", []) or [])
    new_regions = {summary_name(sp) for sp in summary_files}
    lost_regions = sorted(live_regions - new_regions) if new_regions else []

    common = sorted(set(live) & set(new))
    if not common:
        print("no buildings in common -- is this the same district?")
        if lost_regions:
            print(f"REGIONS LIVE BUT NOT IN THIS BUILD: {', '.join(lost_regions)}")
        return 3 if lost_regions else 2
    if not new_regions:
        print("Cannot verify regional coverage without per-region summaries.")
        return 2

    zeroed, dropped, withheld = [], [], []
    tot_live = tot_new = 0
    for b in common:
        wl, wn = _panels(live[b]), _panels(new[b])
        tot_live += wl
        tot_new += wn
        if wl >= ZERO_MIN and wn == 0:
            zeroed.append((b, wl, wn))
        elif wl > 0 and (wl - wn) >= DROP_MIN and (wl - wn) / wl >= DROP_FRAC:
            dropped.append((b, wl, wn))
        # withheld means it lost its estimate: a reason on a roof that still
        # has panels is a stale local file (the reasons come from this
        # checkout's data/regions, the panels from the VM's summaries; at
        # v72 and v73 that listed 309 and 313 roofs that kept every panel)
        if new[b].get("no_estimate_reason") and not live[b].get("no_estimate_reason") \
                and wl >= ZERO_MIN and wn == 0:
            withheld.append((b, wl, new[b]["no_estimate_reason"]))

    # PANEL COUNTS ARE POINTERS, NOT RESULTS. A count says nothing about
    # whether a layout is good: a roof can gain panels and get worse, and a
    # roof that loses all of them may now be right (owner, 8 Nov). The
    # totals below guard against lost data; the lists name roofs to render.
    # Accuracy comes from the markup, scored blind, and the owner's scores
    # on a sample of the live map (tools/review_page.py).
    print(f"\n{len(common)} buildings compared")
    print(f"  panels on the map {tot_live:,} -> {tot_new:,} "
          f"({100 * (tot_new - tot_live) / max(tot_live, 1):+.1f}%): a lost-data check, not accuracy")

    def show(title, rows, fmt):
        print(f"\n  {title}: {len(rows)}")
        for r in sorted(rows, key=lambda r: -r[1])[:a.top]:
            print("    " + fmt(r))

    show("ZEROED (had panels, now none)", zeroed,
         lambda r: f"#{r[0]}  {r[1]} -> 0")
    show(f"BIG DROP (>{100*DROP_FRAC:.0f}% and >{DROP_MIN} panels)", dropped,
         lambda r: f"#{r[0]}  {r[1]} -> {r[2]}  ({100*(r[2]-r[1])/r[1]:+.0f}%)")
    show(f"VANISHED (had panels live, not in the new build; more than {GONE_MAX} fails)", [(b, _panels(live[b])) for b in gone],
         lambda r: f"#{r[0]}  had {r[1]} panels")
    if lost_regions:
        print(f"\n  REGIONS LIVE BUT NOT IN THIS BUILD: {', '.join(lost_regions)}")
    total_drop = tot_live > 0 and (tot_live - tot_new) / tot_live > TOTAL_DROP_FRAC
    if total_drop:
        print(f"\n  DISTRICT PANELS FELL MORE THAN {100 * TOTAL_DROP_FRAC:.0f}%")
        if a.accept_drop:
            print(f"  accepted: {a.accept_drop}")
            total_drop = False
    show("NEWLY WITHHELD", withheld,
         lambda r: f"#{r[0]}  had {r[1]} panels, now: {r[2]}")

    # LOST ROOF-FACE AREA, on roofs that kept an estimate.
    lost_face = face_area_lost(live, new, skip={r[0] for r in zeroed} | {r[0] for r in withheld})
    print(f"\n  LOST ROOF-FACE AREA (over {100 * FACE_DROP_FRAC:.0f}% of more than "
          f"{FACE_MIN_M2:.0f} m2): {len(lost_face)}")
    for b, before, after in lost_face[:a.top]:
        print(f"    #{b}  {before:.0f} -> {after:.0f} m2  ({100 * (after - before) / before:+.0f}%)"
              f"  panels {_panels(live[b])} -> {_panels(new[b])}")
    live_no_face = sorted(getattr(_live_from_summaries, "no_face", []) or [])
    if live_no_face or new_no_face:
        print(f"    NOT COMPARED: no face areas in {len(live_no_face)} live and "
              f"{len(new_no_face)} new region summaries (emitted before they were "
              f"recorded). Use tools/face_area_check.py with saved layouts for those.")

    # THE FLAGGED ROOFS get their own section, always: flagged examples did
    # not reliably get fully fixed. A release that moves one of the cases
    # must say so here, and a release that moves one already PASSED is a
    # regression that has to be seen before the push, not after.
    try:
        import json as _json
        from pathlib import Path as _P
        reg = _json.loads((_P(__file__).resolve().parents[1]
                           / "data/roof_cases.json").read_text())
        moved, regressed = [], []   # a moved FIXED roof fails the gate
        for c in reg["cases"]:
            b = int(c["id"])
            if b not in new or b not in live:
                continue
            o = live[b].get("panel_count") or 0
            n2 = new[b].get("panel_count") or 0
            if n2 != o:
                moved.append((c, o, n2))
                if c.get("status") == "fixed":
                    regressed.append(c["id"])
        print(f"\n  JOSH'S CASE ROOFS: {len(reg['cases'])} tracked, "
              f"{len(moved)} with a changed layout: render each, the count says nothing")
        for c, o, n2 in moved:
            tag = "  <-- WAS MARKED FIXED" if c.get("status") == "fixed" else ""
            print(f"    #{c['id']}  [{c.get('status')}]  {c['defect'][:60]}{tag}")
        if regressed:
            print(f"    REGRESSION: {regressed} were confirmed fixed and have "
                  f"moved. Do not deploy without looking at them.")
        pending = [c["id"] for c in reg["cases"]
                   if c.get("status") in ("open", "wrong", "needs_verdict")]
        print(f"    {len(pending)} still unfixed or awaiting a verdict")
    except Exception as _exc:
        regressed = []
        print(f"\n  (case register unavailable: {_exc!r})")

    print(f"\n  IN TWO REGIONS (drawn and counted twice): {len(twice)}")
    for b, r in list(twice.items())[:a.top]:
        print(f"    #{b}  {', '.join(sorted(r))}")
    if twice:
        print("    Dedupe the built regions together (src/region_build.py with "
              "every built region) and re-run combine.")

    print(f"\n  WORKINGS THAT DO NOT ADD UP: {len(unchecked)}")
    for u in unchecked[:a.top]:
        print("    " + u)

    print(f"\n  PANELS OF DIFFERENT BUILDINGS OVERLAP: {len(overlapping)} regions")
    for u in overlapping[:max(a.top, 60)]:
        print("    " + u)

    bad = (len(zeroed) + len(withheld) + len(lost_face) + len(twice) + len(unchecked) + len(overlapping)
           + len(lost_regions) + len(regressed)
           + (len(gone) > GONE_MAX) + bool(total_drop))
    print(f"\n  {'LOOK AT THESE BEFORE DEPLOYING' if bad else 'nothing zeroed or newly withheld'}")
    print("  These lists name roofs to render, not verdicts: fewer panels can be a")
    print("  better layout and more can be a worse one. This surfaces, it does not judge.")
    return 3 if lost_regions else 1 if bad else 0


if __name__ == "__main__":
    # Exit 2 means the gate did not run; 3 means published regions are missing.
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        print("GATE DID NOT RUN: the check itself failed (exit 2)")
        sys.exit(2)
