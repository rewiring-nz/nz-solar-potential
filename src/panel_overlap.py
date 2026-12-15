"""Panels of two different buildings must not lie on top of each other.

THE FAULT. 2/14 Vancouver Drive (5370945) and 1/14 (5373415) are two surveyed
outlines that touch along a party wall under one roof. In v100 each unit's
outline had been replaced by a roof edge traced on the photo, and the photo
shows one roof: both units got an outline covering most of the whole roof,
and 51 and 41 panels were drawn over each other. No check looked at one
building's panels against another's.

THE MEASURE. A pair of buildings overlaps when their panels share more than
MIN_PAIR_M2 of area. One panel is about 1.9 m2, so 0.2 m2 is a tenth of a
panel: above the rounding of coordinates and of a per-building photo shift
(neighbours on one roof lean within centimetres of each other), below any
overlap a person would see as two panels in one place.

Works on layout features as the build writes them (EPSG:4326, `kind` panel,
`building_id`), in metres on a local plane.
"""

import math

MIN_PAIR_M2 = 0.2


def _local(features):
    """[(building_id, shapely polygon in local metres)] for the panels."""
    from shapely.geometry import Polygon
    panels = [f for f in features
              if f.get("properties", {}).get("kind") == "panel"
              and f["properties"].get("building_id") is not None
              and f.get("geometry", {}).get("type") == "Polygon"]
    if not panels:
        return []
    lon0, lat0 = panels[0]["geometry"]["coordinates"][0][0][:2]
    kx = 111320.0 * math.cos(math.radians(lat0))
    ky = 110540.0
    out = []
    for f in panels:
        ring = f["geometry"]["coordinates"][0]
        g = Polygon([((x - lon0) * kx, (y - lat0) * ky) for x, y, *_ in ring])
        if g.is_valid and g.area > 0:
            out.append((int(f["properties"]["building_id"]), g))
    return out


def overlapping_pairs(features, min_m2=MIN_PAIR_M2):
    """[(building_a, building_b, shared_m2)] for every pair of different
    buildings whose panels share more than `min_m2`, largest first."""
    from shapely.strtree import STRtree
    items = _local(features)
    if not items:
        return []
    geoms = [g for _, g in items]
    tree = STRtree(geoms)
    shared = {}
    left, right = tree.query(geoms, predicate="intersects")
    for i, j in zip(left.tolist(), right.tolist()):
        if i >= j or items[i][0] == items[j][0]:
            continue
        a = geoms[i].intersection(geoms[j]).area
        if a > 0:
            key = tuple(sorted((items[i][0], items[j][0])))
            shared[key] = shared.get(key, 0.0) + a
    return sorted(((a, b, round(m2, 2)) for (a, b), m2 in shared.items() if m2 > min_m2),
                  key=lambda r: -r[2])


def summary(features, keep=20):
    """What a region's summary.json records: the pair count and the worst."""
    pairs = overlapping_pairs(features)
    return {"min_m2": MIN_PAIR_M2, "pairs": len(pairs),
            "worst": [list(p) for p in pairs[:keep]]}
