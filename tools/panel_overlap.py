"""Count pairs of buildings whose panels overlap, per region.

Reads each region's data/regions/<r>/panel_layouts.geojson (the buildings the
region owns, as emit_region ships them) and prints the pairs that
src/panel_overlap.py finds. emit_region records the same measure in each
summary.json and tools/predeploy_check.py fails a release that has any.

Usage:
    python tools/panel_overlap.py                 every region under data/out
    python tools/panel_overlap.py frankton_arm    named regions
    python tools/panel_overlap.py --json out.json also write every pair
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.panel_overlap import MIN_PAIR_M2, overlapping_pairs  # noqa: E402


def region_pairs(region_dir):
    lay = Path(region_dir) / "panel_layouts.geojson"
    if not lay.exists():
        return None
    feats = json.loads(lay.read_text())["features"]
    owned = Path(region_dir) / "building_outlines_dedup.geojson"
    if owned.exists():
        ids = {int(f["properties"]["building_id"])
               for f in json.loads(owned.read_text())["features"]}
        feats = [f for f in feats if f["properties"].get("building_id") is None
                 or int(f["properties"]["building_id"]) in ids]
    n = len({f["properties"]["building_id"] for f in feats
             if f["properties"].get("kind") == "panel"})
    return n, overlapping_pairs(feats)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("regions", nargs="*")
    ap.add_argument("--data", default=str(ROOT / "data"))
    ap.add_argument("--json", default=None)
    a = ap.parse_args()
    data = Path(a.data)
    regions = a.regions or sorted(
        p.parent.relative_to(data / "out").as_posix()
        for p in (data / "out").rglob("summary.json"))
    doc, total, total_b = {}, 0, 0
    for r in regions:
        got = region_pairs(data / "regions" / r)
        if got is None:
            print(f"{r:40s} no panel_layouts.geojson")
            continue
        n, pairs = got
        doc[r] = pairs
        total += len(pairs)
        total_b += n
        worst = f"worst {pairs[0][0]} x {pairs[0][1]} {pairs[0][2]} m2" if pairs else ""
        print(f"{r:40s} {n:6d} buildings with panels  {len(pairs):4d} pairs  {worst}", flush=True)
    print(f"\n{total} pairs of buildings share more than {MIN_PAIR_M2} m2 of panel, "
          f"among {total_b} buildings with panels in {len(doc)} regions")
    if a.json:
        Path(a.json).write_text(json.dumps(doc))
    return 0


if __name__ == "__main__":
    sys.exit(main())
