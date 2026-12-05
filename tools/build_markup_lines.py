"""The drawn lines as a GeoJSON overlay for the map.

A drawn line is not always meant to reach an edge, so it
cannot be forced into the face geometry -- cutting faces on those lines was
measured worse against the markup (fidelity 94.8% -> 77.2%). What was
actually missing is that the map never DREW them, so a drawn line looked
absent.

This extracts just the lines from data/roof_labels.json -- 2,380 of them
across 144 roofs -- as a small file the frontend can load on demand, rather
than shipping the 1.9 MB label file with its faces, obstructions and notes
to every visitor.

Usage: python tools/build_markup_lines.py
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

VOID = {"absent", "not_building", "unclear"}
OUT = ROOT / "data" / "markup_lines.geojson"


def _image_shifts():
    """Every region's per-building photo lean (src/register_imagery.py).
    Roofs whose markup was traced on the map's own photo are not in these
    files, so they stay where they were drawn."""
    import os
    if os.environ.get("SOLAR_IMAGE_SHIFT", "1") == "0":
        return {}
    out = {}
    from src.region_ids import list_regions
    regions_dir = ROOT / "data" / "regions"
    for r in list_regions(regions_dir, sentinel="image_shift.json"):
        f = regions_dir / r / "image_shift.json"
        try:
            out.update(json.loads(f.read_text()))
        except Exception:
            pass
    return out


def build(lines: dict, output: Path, building_ids: set[str] | None = None) -> int:
    import pyproj
    shifts = _image_shifts()
    to_wgs = pyproj.Transformer.from_crs(2193, 4326, always_xy=True).transform
    feats = []
    for k, v in lines.items():
        if building_ids is not None and str(k) not in building_ids:
            continue
        if v.get("problem") in VOID:
            continue
        for l in v.get("lines") or []:
            pts = l.get("points") or ([l.get("a"), l.get("b")]
                                      if l.get("a") and l.get("b") else None)
            if not pts or len(pts) < 2:
                continue
            dx, dy = (shifts.get(k) or [0.0, 0.0])[:2]
            coords = [list(to_wgs(float(p[0]) + dx, float(p[1]) + dy)) for p in pts]
            coords = [[round(x, 6), round(y, 6)] for x, y in coords]
            feats.append({
                "type": "Feature",
                "properties": {"building_id": int(k),
                               "kind": l.get("kind") or "line"},
                "geometry": {"type": "LineString", "coordinates": coords},
            })
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                                 separators=(",", ":")))
    return len(feats)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument(
        "--building-ids", type=Path,
        help="JSON list of building IDs to retain; omitted keeps every labelled building",
    )
    args = parser.parse_args()
    lines = json.loads((ROOT / "data/roof_labels.json").read_text())["buildings"]
    building_ids = None
    if args.building_ids:
        value = json.loads(args.building_ids.read_text())
        if not isinstance(value, list) or any(not isinstance(item, (str, int)) for item in value):
            parser.error("--building-ids must contain a JSON list of strings or integers")
        building_ids = {str(item) for item in value}
    count = build(lines, args.out, building_ids)
    print(f"{count} drawn lines -> {args.out} "
          f"({args.out.stat().st_size/1e3:.0f} kB)")


if __name__ == "__main__":
    sys.exit(main() or 0)
