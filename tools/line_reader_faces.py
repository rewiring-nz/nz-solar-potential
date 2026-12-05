#!/usr/bin/env python3
"""Roof faces read by the roof-line reader (tools/train_roof_lines.py), written
as readings the build takes (data/student_faces format).

The reader was trained in the frame of the map's photo, so each roof is read
there: the roof edge (the edge fitted to the returns where there is one, else
the surveyed outline) and the LiDAR returns are both moved by the roof's
drawing shift onto the photo, the faces are read, and they are moved back and
stored with that slide, as a photo reading is.

    SOLAR_FACE_REGION_ARCH=dino SOLAR_FACE_REGION_MODEL=<model.pt> \\
        python tools/line_reader_faces.py <region> --out <dir> [--ids ...] [--jobs N]

SOLAR_LINE_READER=graph SOLAR_LINE_READER_MODEL=<model.pt> reads with the
typed reader instead (src/line_reader.py): the map's display photo, the roof
read twice, faces from joins and straight lines.
SOLAR_LINE_READER_SURVEY_EDGE=1 hands it the surveyed outline as the edge.
SOLAR_READ_LEAN=1 lays each roof's returns on the photo by the lean of its own
point faces (register_imagery.read_shifts) instead of its drawing shift.
SOLAR_PRISM_ROOF=1 reads a prism roof from the section of its returns instead,
where that explains them better (src/prism_roof.py).
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
MIN_AREA_M2 = 30.0
MIN_RETURNS_PER_M2 = 1.0
BRIDGE_M = 0.15
GRAPH = os.environ.get("SOLAR_LINE_READER", "") == "graph"
# The edge handed to the reader. Off: the edge fitted to the returns where
# there is one. On: the surveyed outline, which is what the unseen-roof
# scores were measured from (ROOF100_EDGE=regions_fit: outline right on 47
# of 99 against 34 with the reader's own edge); src/line_reader.py slides it
# onto the reader's edge map (SOLAR_LINE_EDGE_FIT=1).
SURVEY_EDGE = os.environ.get("SOLAR_LINE_READER_SURVEY_EDGE", "0") == "1"
# The move that lays a roof's returns on the photo. Off: the roof's drawing
# shift, which is empty for a region read before it was built. On: the lean
# of the roof's own point faces in the photo (register_imagery.read_shifts,
# with the measurement and the reason), the drawing shift where a roof has
# no point faces or where the returns do not back the lean (lean_holds).
READ_LEAN = os.environ.get("SOLAR_READ_LEAN", "0") == "1"
_W = {}


def _init(region):
    import rasterio
    from src import point_roof as pr, register_imagery as ri
    from src.region_build import area_paths
    from src.pointcloud_source import PointCloudSource
    p = area_paths(region)
    _W["img"] = rasterio.open(p["imagery"])
    _W["tiles"] = ri._Tiles(p["dir"] / "display_tiles")
    _W["O"] = pr.outlines(region)
    _W["shift"] = ri.drawing_shifts(p["dir"])
    # the roof's own lean, tried first (measured and written by main()
    # before the workers start)
    _W["lean"] = ri.read_shifts(region) if READ_LEAN else {}
    _W["pc"] = PointCloudSource(max_cached_tiles=3)


def returns_inside(edge, pts):
    """How many returns lie inside a read roof edge."""
    import shapely
    return int(shapely.contains_xy(edge, pts[:, 0], pts[:, 1]).sum())


def lean_holds(edge, pts_lean, pts_before):
    """True when the edge read with the roof's lean holds at least as many of
    the roof's returns as it would with the shift used before.

    THE RULE. The lean is kept only where it lays the returns inside the
    edge the reader found in the photo. THE MEASUREMENT (Cashmere, 5 Dec):
    on the four roofs reported for one row of panels where two fit, the lean
    put 1.3 to 2.1% more returns inside the edge; on #2006321, where the
    lean (0.67 m, sharpness 2.0) was wrong, 3.2% fewer, and its faces then
    hung 0.6 m over the south wall, which the fitter kept clear as an edge
    drop (58 panels to 28). The same edge counted at both positions agrees
    in sign with two separate readings on all 10 roofs checked. THE REASON.
    A lean measured from weak photo edges can be wrong, and the returns are
    the only check on it that does not come from the photo."""
    return returns_inside(edge, pts_lean) >= returns_inside(edge, pts_before)


def _read(geom, P, sx, sy):
    """(faces, lines, note, edge) read with the returns moved by (sx, sy), in
    the photo's frame; edge None when nothing was read."""
    import numpy as np
    from shapely.affinity import translate
    from shapely.ops import unary_union
    from src import face_regions as fr
    pts = P + np.array([sx, sy, 0.0])
    lines = []
    if GRAPH:
        # the typed reader, read twice (src/line_reader.py)
        from src import line_reader as lr
        faces, lines = lr.roof_faces(translate(geom, sx, sy), _W["tiles"], pts)
        faces = [f for f in faces if f.is_valid and f.geom_type == "Polygon" and f.area >= 1.0]
    else:
        faces = [f for f in fr.straight_faces(translate(geom, sx, sy), _W["img"], pts, (0.0, 0.0))
                 if f.is_valid and f.geom_type == "Polygon" and f.area >= 1.0]
    note = None
    from src import prism_roof
    if prism_roof.USE:
        # a prism roof is read from its section where that explains the
        # returns better than the reader's faces do (src/prism_roof.py)
        faces, note = prism_roof.choose(translate(geom, sx, sy), pts, faces)
    if not faces:
        return [], lines, note, None
    # square joins: a round join gives every corner of the roof edge a dozen points
    edge = unary_union([f.buffer(BRIDGE_M, join_style=2) for f in faces]).buffer(-BRIDGE_M, join_style=2).simplify(0.05)
    edge = max(edge.geoms, key=lambda q: q.area) if hasattr(edge, "geoms") else edge
    faces = [f for f in faces if f.representative_point().within(edge.buffer(0.05))]
    return faces, lines, note, edge


def _one(job):
    bid, out = job
    import numpy as np
    import shapely
    from src import point_roof as pr
    try:
        geom = _W["O"][bid] if SURVEY_EDGE else (pr.point_outline(bid) or _W["O"][bid])
        if geom.area < MIN_AREA_M2:
            return bid, -3
        dx, dy = (_W["shift"].get(str(bid)) or [0.0, 0.0])[:2]
        lean = _W["lean"].get(str(bid))
        x0, y0, x1, y1 = geom.bounds
        P = _W["pc"].points_in_bbox(x0 - 6, y0 - 6, x1 + 6, y1 + 6, building_only=True)
        on_roof = 0 if P is None or not len(P) else int(shapely.contains_xy(geom, P[:, 0], P[:, 1]).sum())
        if on_roof < MIN_RETURNS_PER_M2 * geom.area:
            return bid, -2
        sx, sy = (lean or [dx, dy])[:2]
        faces, lines, note, edge = _read(geom, P, sx, sy)
        used = "lean" if lean else "drawing"
        if lean and (sx, sy) != (dx, dy) and (
                edge is None or not lean_holds(edge, P + np.array([sx, sy, 0.0]), P + np.array([dx, dy, 0.0]))):
            # the returns do not back the lean: read as before the switch
            sx, sy = dx, dy
            faces, lines, note, edge = _read(geom, P, sx, sy)
            used = "drawing, lean set aside"
        if not faces:
            return bid, 0
        ring = lambda q: [[round(x - sx, 2), round(y - sy, 2)] for x, y in q.exterior.coords]
        doc = {"source": "student", "reader": "lines", "score": 1.0, "shift": [-sx, -sy], "outline": ring(edge),
               "faces": [ring(f) for f in faces], "obstructions": [],
               **({"read_with": used} if READ_LEAN else {}),
               **({"prism": note} if note else {}),
               # the reader's lines, for a markup draft (build_label_bundle --seed-lines)
               "lines": [{"a": [round(a[0] - sx, 2), round(a[1] - sy, 2)], "b": [round(q[0] - sx, 2), round(q[1] - sy, 2)], "kind": k}
                         for a, q, k in (lines if GRAPH and not (note or {}).get("prism") else [])]}
        dst = Path(out) / f"{bid}.json"
        tmp = Path(out) / f"{bid}.json.tmp"
        tmp.write_text(json.dumps(doc))
        os.replace(tmp, dst)
        return bid, len(faces)
    except Exception as e:                       # one roof never stops a region
        return bid, f"{type(e).__name__}: {e}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("region")
    ap.add_argument("--ids", nargs="*", type=int)
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) - 2))
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    Path(a.out).mkdir(parents=True, exist_ok=True)
    from src import point_roof as pr
    O = pr.outlines(a.region)
    ids = [b for b in (a.ids or sorted(O)) if b in O]
    if READ_LEAN:
        from src import register_imagery as ri
        ri.read_shifts(a.region)
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(a.jobs, initializer=_init, initargs=(a.region,)) as ex:
        res = list(ex.map(_one, [(b, a.out) for b in ids], chunksize=4))
    bad = [r for r in res if not isinstance(r[1], int)]
    print(f"line_reader_faces {a.region}: {sum(1 for r in res if isinstance(r[1], int) and r[1] > 0)} of {len(ids)} read; "
          f"{sum(1 for r in res if r[1] == 0)} no faces, {sum(1 for r in res if r[1] == -2)} too few returns, "
          # outlines under MIN_AREA_M2 (sheds, garages) are not read: counted,
          # so the line adds up to the region (565 of Island Bay's 3,607)
          f"{sum(1 for r in res if r[1] == -3)} under {MIN_AREA_M2:.0f} m2, {len(bad)} errors")
    for b, e in bad[:5]:
        print("  ", b, e)


if __name__ == "__main__":
    main()
