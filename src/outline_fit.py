"""The outline moved onto the roof the LiDAR sees, where it is clearly off.

THE PROBLEM. Every face, panel and 3D wall is clipped to the LINZ outline.
Where the outline is offset from the roof, the faces hang over the ground on
one side and miss roof on the other. 41 Ballarat St (4735359): its pyramid's
apex in the returns sits 1.4 m north-west of the outline's centre, and the
south-east panels sat over the yard. LINZ outlines here are traced on the 2021
photo, and a traced roof edge carries the photo's lean and the tracer's error.

THE RULE. Per building, the cells (CELL_M) holding roof-height returns
(MIN_HEIGHT_M above the local ground, LAS class 6, not on a mapped
neighbour, connected to this roof) are the roof. The outline is slid over
them in SHIFT_STEP_M steps up to SHIFT_MAX_M; the slide that best covers them
(intersection over union) is taken when it is a clear win: at least
MIN_SHIFT_M, raising the IoU by MIN_GAIN, to at least MIN_FIT_IOU, leaving behind a strip that is mostly not roof (VACATED_MAX).
Anything
less leaves the outline where it is -- tools/measure_outline_offset.py found
on 30 marked roofs that most outlines are the right place and the wrong
shape (eaves), which a slide cannot fix and should not try to.

The shape is not changed: growing outlines to the eaves fragmented faces
(geometry lessons), and a roof the LiDAR reads thinly would shrink. Roofs
with hand-drawn markup are not moved: the markup governs their geometry.

NEIGHBOURS KEEP THEIR OWN GROUND (keep_apart, SOLAR_OUTLINES_APART=0 turns it
off). An outline that replaces the surveyed one -- a roof edge traced on the
photo, an edge fitted to the returns, a slide -- is found one building at a
time, and nothing stopped it covering the building next door. Two units
under one roof (2/14 and 1/14 Vancouver Drive, 5370945 and 5373415: surveyed
outlines of 166 and 162 m2 that touch along the party wall) each got the
photo's whole roof as their outline, 216 and 174 m2 sharing 105 m2, and v100
drew 51 and 41 panels over each other. Across v100, 169 pairs of buildings
had overlapping panels this way (tools/panel_overlap.py). The rule: ground
inside another building's surveyed outline (moved by that building's own
slide) is that building's, and what two outlines still share goes to the
building whose surveyed outline holds it or is nearer.

Writes data/regions/<r>/outline_fit.json:
    {building_id: [dx_east_m, dy_north_m, iou_before, iou_after, vacated_roof_share]}
for every building measured. The stages that clip to the outline read it
through fitted_outlines(); SOLAR_OUTLINE_FIT=0 turns that off.

Usage: python src/outline_fit.py <region> [--ids ...]
"""

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

CELL_M = 0.25
PAD_M = 3.0
MIN_HEIGHT_M = 2.0       # gate_panels' bar for roof, not ground
SHIFT_MAX_M = 2.0        # traced offsets on the pilot renders were 0.5-1.4 m; every slide
# found past 1.75 m (5370967, 4735215, 4726056) was chasing an extension LINZ
# drew short, not an offset outline
SHIFT_STEP_M = 0.25
MIN_SHIFT_M = 0.75       # eaves overhang 0.45 m (median, tools/measure_outline_offset.py),
# and slides of 0.5-0.7 m moved two of six identical townhouses on
# Hallenstein St and not the other four: eave noise, not an offset
MIN_GAIN = 0.05          # 41 Ballarat St: 0.80 -> 0.92
MIN_FIT_IOU = 0.80       # the slid outline must then fit the roof well
MIN_ROOF_CELLS = 200     # 12.5 m2 of returns
VACATED_MAX = 0.35       # share of the vacated strip that may be roof
USE = os.environ.get("SOLAR_OUTLINE_FIT", "1") == "1"  # on; =0 turns it off
APART = os.environ.get("SOLAR_OUTLINES_APART", "1") == "1"  # keep_apart; =0 turns it off
APART_MIN_M2 = 0.05      # shared ground under this is coordinate rounding (outlines are kept to 1 cm)
APART_SLIVER_M = 0.1     # a strip narrower than twice this left by a cut is dropped: no panel fits on 0.2 m
COVERED_SHARE = 0.5      # an outline that keeps less than this share of its own ground is not a
# building of its own: v100's 56 such pairs were outlines detected on the photo (ids from
# 900,000,000) lying over a row of surveyed houses, a median 89% of each house covered


def roof_cells(pc, geom, others, ground_z=None):
    """(roof, inside, origin): boolean grids over the padded outline."""
    import shapely
    from scipy import ndimage
    minx, miny, maxx, maxy = geom.bounds
    x0, y0 = minx - PAD_M, miny - PAD_M
    nx = int((maxx - minx + 2 * PAD_M) / CELL_M) + 1
    ny = int((maxy - miny + 2 * PAD_M) / CELL_M) + 1
    pts = pc.points_in_bbox(x0, y0, x0 + nx * CELL_M, y0 + ny * CELL_M, building_only=True)
    gx = x0 + (np.arange(nx) + 0.5) * CELL_M
    gy = y0 + (np.arange(ny) + 0.5) * CELL_M
    XX, YY = np.meshgrid(gx, gy)
    inside = shapely.contains_xy(geom, XX.ravel(), YY.ravel()).reshape(ny, nx)
    roof = np.zeros((ny, nx), dtype=bool)
    if pts is not None and len(pts):
        # THE GROUND UNDER EACH RETURN, not one height for the building: on a
        # hillside a single median ground cuts the uphill side of the roof
        # out of the mask and every outline there "slides" downhill
        # (town_west_fernhill: 19% of outlines against 3.5% elsewhere).
        if ground_z is None:
            g = pc.ground_points_in_bbox(x0 - 8, y0 - 8, x0 + nx * CELL_M + 8, y0 + ny * CELL_M + 8)
            if g is None or len(g) < 20:
                return None
            from scipy.spatial import cKDTree
            _, k = cKDTree(g[:, :2]).query(pts[:, :2], k=min(8, len(g)))
            gz = np.median(g[:, 2][k], axis=1)
        else:
            gz = np.full(len(pts), ground_z)
        hi = pts[pts[:, 2] >= gz + MIN_HEIGHT_M]
        ix = ((hi[:, 0] - x0) / CELL_M).astype(int)
        iy = ((hi[:, 1] - y0) / CELL_M).astype(int)
        ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
        roof[iy[ok], ix[ok]] = True
    # sparse returns leave holes a cell wide: close them
    roof = ndimage.binary_closing(roof, structure=np.ones((3, 3)), iterations=1)
    if others is not None and not others.is_empty:
        roof &= ~shapely.contains_xy(others, XX.ravel(), YY.ravel()).reshape(ny, nx)
    seed = roof & inside
    if seed.any():
        lab, _ = ndimage.label(roof, structure=np.ones((3, 3), dtype=int))
        roof = np.isin(lab, list(set(np.unique(lab[seed])) - {0}))
    return roof, inside


def best_slide(roof, inside):
    """(dx, dy, iou) of the slide of `inside` that best covers `roof`."""
    steps = int(round(SHIFT_MAX_M / CELL_M))
    every = int(round(SHIFT_STEP_M / CELL_M))
    best = (0.0, 0.0, -1.0)
    for sy in range(-steps, steps + 1, every):
        for sx in range(-steps, steps + 1, every):
            sh = np.roll(np.roll(inside, sy, axis=0), sx, axis=1)
            u = (sh | roof).sum()
            iou = (sh & roof).sum() / u if u else 0.0
            if iou > best[2] + 1e-9 or (abs(iou - best[2]) < 1e-9
                                         and sx * sx + sy * sy < (best[0] ** 2 + best[1] ** 2) / CELL_M ** 2):
                best = (sx * CELL_M, sy * CELL_M, iou)
    return best


def measure(pc, geom, others):
    """[dx, dy, iou_before, iou_after] for one outline, or None."""
    r = roof_cells(pc, geom, others)
    if r is None:
        return None
    roof, inside = r
    if roof.sum() < MIN_ROOF_CELLS:
        return None
    u = (roof | inside).sum()
    iou0 = (roof & inside).sum() / u if u else 0.0
    dx, dy, iou1 = best_slide(roof, inside)
    sh = np.roll(np.roll(inside, int(round(dy / CELL_M)), axis=0), int(round(dx / CELL_M)), axis=1)
    left = inside & ~sh
    vacated = float((left & roof).sum() / left.sum()) if left.any() else 0.0
    return [round(dx, 2), round(dy, 2), round(float(iou0), 3), round(float(iou1), 3),
            round(vacated, 3)]


def accepted(entry):
    """The slide (dx, dy) to apply, or None."""
    if not entry:
        return None
    dx, dy, iou0, iou1 = entry[:4]
    if (dx * dx + dy * dy) ** 0.5 < MIN_SHIFT_M or iou1 - iou0 < MIN_GAIN or iou1 < MIN_FIT_IOU:
        return None
    # An offset outline leaves ground behind it. Where the strip it vacates is
    # itself roof, the roof runs on past the outline -- an extension or a
    # neighbour LINZ did not split off (5370967, a 2 m slide along a long
    # roof that continues south-east) -- and sliding only trades one edge
    # for the other.
    if len(entry) > 4 and entry[4] > VACATED_MAX:
        return None
    # A slide that runs to the edge of the search is chasing roof that is not
    # this outline's: 4735215's best slide (2.5, -2.25 m) dragged the whole
    # outline onto a lean-to beyond its south-east wall. An offset outline has
    # its best fit inside the search.
    if max(abs(dx), abs(dy)) >= SHIFT_MAX_M - SHIFT_STEP_M / 2:
        return None
    return dx, dy


def _marked():
    # SOLAR_HIDE_LABELS=1 builds as if nothing were drawn (the blind markup
    # benchmark, tools/markup_benchmark.py). A drawn roof must then slide like
    # any other, or the benchmark scores a roof built differently from every
    # undrawn one.
    if os.environ.get("SOLAR_HIDE_LABELS") == "1":
        return set()
    p = Path(__file__).resolve().parent.parent / "data" / "roof_labels.json"
    try:
        d = json.loads(p.read_text())
    except (OSError, ValueError):
        return set()
    return {int(k) for k in (d.get("buildings", d) or {}) if str(k).isdigit()}


def keep_apart(ids, surveyed, claims, used, fixed=()):
    """`used` with no two buildings covering the same ground, and the
    buildings left without ground of their own: ({id: polygon}, {ids}).

    ids       building ids
    surveyed  {id: outline as surveyed}
    claims    {id: the ground that is the building's own: its surveyed
              outline moved by the slide it is built with, or its hand-drawn
              outline}
    used      {id: the outline the build would use}
    fixed     ids whose outline is hand-drawn: a neighbour that is not
              gives up all of the ground it covers (markup wins)

    1. A building gives up the part of its outline that lies in a
       neighbour's claim and not in its own.
    2. Ground two outlines still share (two claims that overlap: one unit of
       a terrace slid and the next did not, or two surveyed outlines that
       overlap) goes, piece by piece, to the building whose surveyed outline
       is nearer the piece; equal, to the lower id, which puts a LINZ outline
       before one detected on the photo (ids from 900,000,000). Two
       hand-drawn outlines that overlap are divided the same way.
    A cut outline keeps its largest part. A building that keeps less than
    COVERED_SHARE of the ground of its own it had (or nothing) is covered:
    its roof is its neighbours'. It is drawn as surveyed and gets no layout
    (build_layout_geojson, reason `covered`). In v100's inputs these were
    3 outlines detected on the photo over rows of surveyed houses and about
    30 sheds of 10-30 m2 whose slide had put them on the house next door."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from shapely.strtree import STRtree
    ids = [int(b) for b in ids]
    fixed = {int(b) for b in fixed}
    out = {b: used[b] for b in ids}
    cut = set()

    def pairs(geoms):
        tree = STRtree(geoms)
        a, b = tree.query(geoms, predicate="intersects")
        return [(ids[i], ids[j]) for i, j in zip(a.tolist(), b.tolist()) if i != j]

    # 1. out of the neighbour's claim
    take = {}
    claim_list = [claims[b] for b in ids]
    tree = STRtree(claim_list)
    a, b = tree.query([out[i] for i in ids], predicate="intersects")
    for i, j in zip(a.tolist(), b.tolist()):
        bi, bj = ids[i], ids[j]
        if bi == bj or bi in fixed:
            continue
        theirs = claims[bj] if bj in fixed else claims[bj].difference(claims[bi])
        if out[bi].intersection(theirs).area > APART_MIN_M2:
            take.setdefault(bi, []).append(theirs)
    for bi, theirs in take.items():
        out[bi] = out[bi].difference(unary_union(theirs))
        cut.add(bi)

    # 2. what is still shared goes to the nearer surveyed outline
    lose = {}
    for bi, bj in pairs([out[b] for b in ids]):
        if bi > bj:
            continue
        shared = out[bi].intersection(out[bj])
        if shared.area <= APART_MIN_M2:
            continue
        if (bi in fixed) != (bj in fixed):
            lose.setdefault(bj if bi in fixed else bi, []).append(shared)
            continue
        # inside one surveyed outline only: that building's. The rest (in
        # both or in neither), piece by piece, to the nearer.
        only_i = surveyed[bi].difference(surveyed[bj])
        only_j = surveyed[bj].difference(surveyed[bi])
        lose.setdefault(bj, []).append(shared.intersection(only_i))
        lose.setdefault(bi, []).append(shared.intersection(only_j))
        rest = shared.difference(only_i).difference(only_j)
        for part in getattr(rest, "geoms", [rest]):
            if part.geom_type != "Polygon" or part.area <= 0:
                continue
            pt = part.representative_point()
            di, dj = surveyed[bi].distance(pt), surveyed[bj].distance(pt)
            lose.setdefault(bj if di <= dj else bi, []).append(part)   # bi is the lower id
    for b, parts in lose.items():
        gone = unary_union([p for p in parts if not p.is_empty])
        if gone.area > 0:
            out[b] = out[b].difference(gone)
            cut.add(b)

    covered = set()
    for b in cut:
        g = out[b].buffer(-APART_SLIVER_M, join_style=2).buffer(APART_SLIVER_M, join_style=2)
        parts = [p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon" and p.area > 1]
        out[b] = max(parts, key=lambda p: p.area) if parts else Polygon()
        own = used[b].intersection(claims[b]).area
        if out[b].is_empty or out[b].intersection(claims[b]).area < COVERED_SHARE * own:
            covered.add(b)
            out[b] = claims[b] if b in fixed else surveyed[b]
    return out, covered


def fitted_outlines(gdf, region_dir, use=None):
    """`gdf` with each accepted slide applied to its outline (in place, and
    returned). A no-op when SOLAR_OUTLINE_FIT=0, unless `use`. An outline
    drawn in the labelling tool replaces the surveyed and the fitted one:
    hand markup wins (roof_line_source.hand_outline). No two outlines
    returned cover the same ground (keep_apart), so `gdf` must hold the
    building's neighbours: pass a region's whole outline file. Column
    `outline_covered` marks a building whose ground is its neighbours'."""
    from src.roof_line_source import hand_outline
    from src.point_roof import point_outline, point_shift
    from src.vision_roof import vision_outline
    col = gdf.geometry.name
    ids = gdf["building_id"] if "building_id" in gdf.columns else gdf.index
    fits = {}
    if USE if use is None else use:
        try:
            fits = json.loads((Path(region_dir) / "outline_fit.json").read_text())
        except (OSError, ValueError):
            fits = {}
    from shapely.affinity import translate
    marked = _marked()
    new, claims, fixed, covered = [], {}, set(), set()
    surveyed = {int(b): g for b, g in zip(ids, gdf.geometry)}
    for bid, g in zip(ids, gdf.geometry):
        drawn = hand_outline(int(bid))
        if drawn is not None:
            new.append(drawn)
            claims[int(bid)] = drawn
            fixed.add(int(bid))
            continue
        # the roof edge a vision reading traced on the photo replaces the
        # surveyed outline, already in the LiDAR frame (src/vision_roof.py)
        # THE OUTLINE FOLLOWS THE READING THAT GIVES THE FACES. Where the
        # faces come from the returns and carry their own roof edge, that
        # edge is the outline; an edge traced on the photo by a reading the
        # build does not use for this roof would clip faces it was not drawn
        # round (17 Nov, town centre: 680 of 1,270 outlines came from a photo
        # reading, 327 of them on roofs whose faces did too).
        edge = None
        points_lead = False
        if int(bid) not in marked:
            from src import roof_partition
            points_lead = (roof_partition.selected_doc(int(bid)) or {}).get("source") == "points"
            if points_lead:
                edge = point_outline(bid)
        s = None if int(bid) in marked else accepted(fits.get(str(int(bid))))
        # faces made from the raw returns carry the slide they were made
        # with; the outline must be in their frame (src/point_roof.py)
        ps = point_shift(bid) if points_lead else None
        if ps is not None:
            s = ps if (ps[0] or ps[1]) else None
        # the building's own ground: its surveyed outline where its faces are
        claims[int(bid)] = translate(g, s[0], s[1]) if s else g
        if edge is not None:
            new.append(edge)
            continue
        seen = None if int(bid) in marked else vision_outline(bid)
        new.append(seen if seen is not None else claims[int(bid)])
    if APART and len(new) > 1:
        apart, covered = keep_apart(list(surveyed), surveyed, claims,
                                    {int(b): g for b, g in zip(ids, new)}, fixed)
        new = [apart[int(b)] for b in ids]
    gdf[col] = new
    gdf["outline_covered"] = [int(b) in covered for b in ids]
    return gdf


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("region")
    ap.add_argument("--ids", nargs="*", type=int, default=None)
    ap.add_argument("--out", default=None, help="write here instead of the region's outline_fit.json")
    a = ap.parse_args()
    import geopandas as gpd
    from shapely.ops import unary_union
    from shapely.strtree import STRtree
    from src.region_build import area_paths, write_json_atomic
    from src.pointcloud_source import PointCloudSource
    p = area_paths(a.region)
    gdf = gpd.read_file(p["outlines"])
    pc = PointCloudSource(max_cached_tiles=4)
    geoms = list(gdf.geometry)
    bids = [int(b) for b in gdf["building_id"]]
    tree = STRtree(geoms)
    want = set(a.ids) if a.ids else None
    out = {}
    for k, (bid, g) in enumerate(zip(bids, geoms)):
        if want and bid not in want:
            continue
        near = [geoms[int(j)] for j in tree.query(g.buffer(PAD_M + 1)) if int(j) != k]
        try:
            m = measure(pc, g, unary_union(near) if near else None)
        except Exception:
            m = None
        if m:
            out[str(bid)] = m
    write_json_atomic(Path(a.out) if a.out else p["dir"] / "outline_fit.json", out)
    moved = [v for v in out.values() if accepted(v)]
    print(f"{a.region}: {len(out)} outlines measured, {len(moved)} slid onto the roof "
          f"(median {np.median([np.hypot(v[0], v[1]) for v in moved]) if moved else 0:.2f} m)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
