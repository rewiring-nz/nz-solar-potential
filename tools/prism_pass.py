#!/usr/bin/env python3
"""Apply the prism reading (src/prism_roof.py) to roofs the reader has already read.

    python tools/prism_pass.py <region> --from data/student_faces --out <dir> [--ids ...] [--jobs N]

Each reading in --from is copied to --out; where the roof is a prism whose
section explains its returns better than the reader's faces, the faces are
the section's instead. It gives what SOLAR_PRISM_ROOF=1 tools/line_reader_faces.py
gives without running the reader again: the reader takes about 20 s a roof on
the build VM, this about 0.1 s (4 Dec 2026).
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_W = {}


def _init(region):
    from src import point_roof as pr
    from src.pointcloud_source import PointCloudSource
    _W["O"] = pr.outlines(region)
    _W["pc"] = PointCloudSource(max_cached_tiles=3)


def _one(job):
    bid, src, out = job
    import numpy as np
    from shapely.affinity import translate
    from shapely.geometry import Polygon
    from src import prism_roof
    try:
        doc = json.loads((Path(src) / f"{bid}.json").read_text())
        note = None
        if doc.get("reader") == "lines" and bid in _W["O"]:
            sx, sy = -doc["shift"][0], -doc["shift"][1]           # the reading is stored moved back by its drawing shift
            geom = _W["O"][bid]
            x0, y0, x1, y1 = geom.bounds
            pts = _W["pc"].points_in_bbox(x0 - 6, y0 - 6, x1 + 6, y1 + 6, building_only=True)
            if pts is not None and len(pts):
                faces = [translate(Polygon(r).buffer(0), sx, sy) for r in doc["faces"]]
                got, note = prism_roof.choose(translate(geom, sx, sy), pts + np.array([sx, sy, 0.0]), faces)
                if note and note.get("prism"):
                    ring = lambda q: [[round(x - sx, 2), round(y - sy, 2)] for x, y in q.exterior.coords]
                    doc["faces"] = [ring(f) for f in got if f.geom_type == "Polygon"]
                    doc["lines"] = []
                    # the roof edge is the faces' own, made as tools/line_reader_faces.py makes it
                    from shapely.ops import unary_union
                    edge = unary_union([f.buffer(0.15, join_style=2) for f in got]).buffer(-0.15, join_style=2).simplify(0.05)
                    edge = max(edge.geoms, key=lambda q: q.area) if hasattr(edge, "geoms") else edge
                    doc["outline"] = ring(edge)
        if note:
            doc["prism"] = note
        dst = Path(out) / f"{bid}.json"
        tmp = Path(out) / f"{bid}.json.tmp"
        tmp.write_text(json.dumps(doc))
        os.replace(tmp, dst)
        return bid, bool(note and note.get("prism"))
    except Exception as e:                       # one roof never stops a region
        return bid, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("region")
    ap.add_argument("--from", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", nargs="*", type=int)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    from src import point_roof as pr
    O = pr.outlines(a.region)
    ids = [b for b in (a.ids or sorted(O)) if b in O and (Path(a.src) / f"{b}.json").exists()]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(a.jobs, initializer=_init, initargs=(a.region,)) as ex:
        res = list(ex.map(_one, [(b, a.src, a.out) for b in ids], chunksize=8))
    bad = [r for r in res if isinstance(r[1], str)]
    print(f"prism_pass {a.region}: {sum(1 for r in res if r[1] is True)} of {len(ids)} readings taken from the section, {len(bad)} errors")
    for b, e in bad[:5]:
        print("  ", b, e)


if __name__ == "__main__":
    main()
