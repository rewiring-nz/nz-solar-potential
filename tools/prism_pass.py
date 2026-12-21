#!/usr/bin/env python3
"""Read prism roofs from their sections (src/prism_roof.py), over the readings a region already has.

    python tools/prism_pass.py <region> --out <dir> [--ids ...] [--jobs N]
    SOLAR_PRISM_ROOF=1 SOLAR_STUDENT_FACES_DIR=<dir> <any build>      # builds with them

For each roof, the reading the build would use (roof_partition.selected_doc:
the paid reader's, the local reader's or the returns' own) is compared with
the roof's section on the returns. Where the roof is a prism and the section
explains clearly more of the returns, a local-reader doc holding the
section's faces is written to --out, marked "prism": the build takes it
before every other reading (vision_roof.prism_leads). --out is a whole
readings folder: on first use it is filled with hard links to the local
reader's readings, so pointing SOLAR_STUDENT_FACES_DIR at it changes only
the roofs taken from their sections.

It needs no reader and no photo: about 0.1 s a roof on the build VM, against
about 20 s for the reader (4 Dec 2026). On a region read with
SOLAR_PRISM_ROOF=1 (tools/line_reader_faces.py) the reader's own roofs are
already done; this pass also covers roofs another reading leads.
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
    from src import point_roof as pr, register_imagery as ri
    from src.pointcloud_source import PointCloudSource
    from src.region_build import area_paths
    _W["O"] = pr.outlines(region)
    _W["shift"] = ri.drawing_shifts(area_paths(region)["dir"])
    _W["pc"] = PointCloudSource(max_cached_tiles=3)


def _one(job):
    bid, out = job
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from src import prism_roof, roof_partition
    dst = Path(out) / f"{bid}.json"
    try:
        geom = _W["O"][bid]
        if geom.geom_type != "Polygon" or geom.area < 30.0:
            return bid, None
        lead = roof_partition.selected_doc(bid, prism=False) or {}
        if (lead.get("prism") or {}).get("prism"):
            return bid, True                              # read from its section already (line_reader_faces)
        # every reading stores its faces in the returns' frame
        faces = []
        for ring in lead.get("faces") or []:
            try:
                f = Polygon(ring).buffer(0)
                if f.geom_type == "Polygon" and f.area >= 1.0:
                    faces.append(f)
            except Exception:
                pass
        x0, y0, x1, y1 = geom.bounds
        pts = _W["pc"].points_in_bbox(x0 - 6, y0 - 6, x1 + 6, y1 + 6, building_only=True)
        if pts is None or not len(pts):
            return bid, None
        got, note = prism_roof.choose(geom, pts, faces)
        if not (note and note.get("prism")):
            return bid, False
        sx, sy = (_W["shift"].get(str(bid)) or [0.0, 0.0])[:2]
        # where the reading is drawn on the photo: by the slide of the photo
        # reading it replaces, else by the roof's own lean
        shift = lead.get("shift") if lead.get("source") in ("vision", "student") and lead.get("shift") else [-sx, -sy]
        ring = lambda q: [[round(x, 2), round(y, 2)] for x, y in q.exterior.coords]
        edge = unary_union([f.buffer(0.15, join_style=2) for f in got]).buffer(-0.15, join_style=2).simplify(0.05)
        edge = max(edge.geoms, key=lambda q: q.area) if hasattr(edge, "geoms") else edge
        doc = {"source": "student", "reader": "lines", "score": 1.0, "shift": [float(shift[0]), float(shift[1])],
               "outline": ring(edge), "faces": [ring(f) for f in got], "obstructions": [], "lines": [],
               "prism": dict(note, over=lead.get("source") or "none")}
        tmp = Path(out) / f"{bid}.json.tmp"
        tmp.write_text(json.dumps(doc))
        os.replace(tmp, dst)                              # a new file: a hard link to the reader's reading is left alone
        return bid, True
    except Exception as e:                                # one roof never stops a region
        return bid, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("region")
    ap.add_argument("--out", required=True)
    ap.add_argument("--ids", nargs="*", type=int)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    a = ap.parse_args()
    out = Path(a.out).expanduser()
    from src import point_roof as pr
    from src.vision_roof import STUDENT_FACES_DIR
    if out.resolve() == STUDENT_FACES_DIR.resolve():
        ap.error("--out is the readings folder in use: give a new folder")
    if not out.exists():
        out.mkdir(parents=True)
        for f in STUDENT_FACES_DIR.glob("*.json"):
            os.link(f, out / f.name)
    O = pr.outlines(a.region)
    ids = [b for b in (a.ids or sorted(O)) if b in O]
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(a.jobs, initializer=_init, initargs=(a.region,)) as ex:
        res = list(ex.map(_one, [(b, str(out)) for b in ids], chunksize=8))
    bad = [r for r in res if isinstance(r[1], str)]
    print(f"prism_pass {a.region}: {sum(1 for r in res if r[1] is True)} of {len(ids)} roofs read from their sections, {len(bad)} errors")
    for b, e in bad[:5]:
        print("  ", b, e)


if __name__ == "__main__":
    main()
