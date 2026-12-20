"""Two slabs of a stepped roof, same tilt, different heights, are not merged
into one fill facet (roof_partition.FILL_MERGE_STEP).

Run: python tests/test_fill_merge_step.py
"""
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import Point, box

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import roof_partition as rp  # noqa: E402


def _stepped(step):
    """A 16 x 8 m roof: two 8 x 8 m slabs tilted 10 degrees the same way, the
    east one `step` m higher."""
    rng = np.random.default_rng(3)
    xy = rng.uniform([0, 0], [16, 8], size=(4000, 2))
    z = 5 + np.tan(np.radians(10)) * xy[:, 1] + np.where(xy[:, 0] > 8, step, 0.0)
    return box(0, 0, 16, 8), np.column_stack([xy, z + rng.normal(0, 0.02, len(xy))])


def _fill(step, on):
    poly, pts = _stepped(step)
    was = rp.FILL_MERGE_STEP
    rp.FILL_MERGE_STEP = on
    try:
        return rp.residual_fill(1, poly, pts, [{"geometry": Point(0, 0).buffer(0.01)}]), pts
    finally:
        rp.FILL_MERGE_STEP = was


def _on_plane(f, pts):
    sub = rp._points_in(f["geometry"], pts)
    return rp._inlier_fraction(sub, (f["plane_a"], f["plane_b"], f["plane_c"]))


def test_plane_step_is_the_height_between_planes_at_the_shared_edge():
    a, b = box(0, 0, 8, 8), box(8, 0, 16, 8)
    assert abs(rp._plane_step(a, (0, 0.1, 5.0), b, (0, 0.1, 6.0)) - 1.0) < 1e-9
    assert rp._plane_step(a, (0, 0.1, 5.0), b, (0, 0.1, 5.0)) < 1e-9


def test_two_slabs_a_metre_apart_stay_two_facets_with_the_switch():
    cut, pts = _fill(1.0, True)
    assert len(cut) == 2, [round(f["area_m2"]) for f in cut]
    assert all(_on_plane(f, pts) > 0.9 for f in cut)


def test_without_the_switch_they_merge_into_one_facet_that_fits_no_plane():
    cut, pts = _fill(1.0, False)
    assert len(cut) == 1 and _on_plane(cut[0], pts) < 0.7, [(round(f["area_m2"]), _on_plane(f, pts)) for f in cut]


def test_one_plane_still_merges_with_the_switch():
    cut, pts = _fill(0.0, True)
    assert len(cut) == 1 and _on_plane(cut[0], pts) > 0.9


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
