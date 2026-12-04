"""trim_to_roof pulls in an overshooting outer edge and keeps the outline's holes.

A courtyard is a hole in the LINZ outline. Rebuilding the trimmed footprint
from its outer ring filled the hole, and residual fill then laid a flat face
and panels over the courtyard (32 Frankton Rd, 285 panels in the garden).
"""

import os
import sys

import numpy as np
from shapely.geometry import Polygon

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from src.roof_partition import trim_to_roof


def _roof_with_courtyard():
    outer = [(0, 0), (30, 0), (30, 30), (0, 30)]
    hole = [(10, 10), (20, 10), (20, 20), (10, 20)]
    return Polygon(outer, [hole])


def _returns(footprint, y_max):
    """Roof returns every 0.25 m over the footprint, but only up to y_max:
    the outline's north edge overshoots the roof by 30 - y_max metres."""
    xs, ys = np.meshgrid(np.arange(0.1, 30, 0.25), np.arange(0.1, 30, 0.25))
    xy = np.column_stack([xs.ravel(), ys.ravel()])
    from shapely import contains_xy
    keep = contains_xy(footprint, xy[:, 0], xy[:, 1]) & (xy[:, 1] <= y_max)
    xy = xy[keep]
    return np.column_stack([xy, np.full(len(xy), 400.0)])


def test_trim_keeps_courtyard_hole():
    fp = _roof_with_courtyard()
    trimmed = trim_to_roof(fp, _returns(fp, y_max=28.5))
    # the overshooting north edge came in...
    assert trimmed.bounds[3] < 29.9
    # ...and the courtyard is still a hole, not roof
    assert len(trimmed.interiors) == 1
    assert abs(Polygon(trimmed.interiors[0]).area - 100.0) < 1.0
    assert not trimmed.contains(Polygon([(14, 14), (16, 14), (16, 16), (14, 16)]))


def test_untrimmed_footprint_is_returned_unchanged():
    fp = _roof_with_courtyard()
    assert trim_to_roof(fp, _returns(fp, y_max=30)).equals(fp)


if __name__ == "__main__":
    test_trim_keeps_courtyard_hole()
    test_untrimmed_footprint_is_returned_unchanged()
    print("trim keeps holes: ok")
