"""Fill order ranks one array's faces that face different ways apart.

5 Panorama Place: 4 panels on the north slope touched 34 on a south-falling
strip across a valley, so they were one array whose mean yield (441 kWh a
panel) filled after a separate south array (492): the sunniest panels on the
roof came after the south side. Ordered by array and orientation, the north
four fill first. Array ids are unchanged.
"""

import os
import sys

from shapely.geometry import box

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import src.panel_fitting as pf


def _row(x0, y, n, poa, slope, aspect, key):
    """n panels 1.0 m x 1.7 m side by side from x0 on one row."""
    return [{"geometry": box(x0 + i * 1.04, y, x0 + i * 1.04 + 1.0, y + 1.7),
             "poa_kwh_m2_yr": poa, "facet_slope_deg": slope, "facet_aspect_deg": aspect,
             "facet_key": key, "order": i, "area_m2": 1.7} for i in range(n)]


def _roof():
    north = _row(0.0, 3.6, 4, 1424.0, 16.6, 5.5, "n")             # sunny, small
    strip = []
    for r in range(2):                                             # touches north across the valley
        strip += _row(0.0, 5.5 + r * 1.74, 17, 1012.0, 23.9, 186.0, "s%d" % r)
    south = []
    for r in range(2):                                             # a separate south array
        south += _row(30.0, r * 1.74, 10, 1175.0, 16.1, 186.1, "q%d" % r)
    return north, strip, south


def test_sunny_face_fills_before_a_shadier_array():
    north, strip, south = _roof()
    panels = north + strip + south
    pf.assign_fill_ranks(panels)
    # contact makes the north four and the strip one array...
    assert len({p["array_id"] for p in north + strip}) == 1
    # ...but the north four take the first fill orders
    assert sorted(p["fill_order"] for p in north) == [1, 2, 3, 4]
    assert min(p["fill_order"] for p in south) < min(p["fill_order"] for p in strip)


def test_switch_off_restores_array_order():
    pf.ORDER_BY_ORIENTATION = False
    try:
        north, strip, south = _roof()
        pf.assign_fill_ranks(north + strip + south)
        assert min(p["fill_order"] for p in south) == 1
    finally:
        pf.ORDER_BY_ORIENTATION = True


def test_same_orientation():
    assert pf._same_orientation((2.0, 10.0), (1.0, 250.0))        # both flat
    assert pf._same_orientation((20.0, 350.0), (22.0, 15.0))      # across north
    assert not pf._same_orientation((16.6, 5.5), (23.9, 186.0))   # across a valley
    assert not pf._same_orientation((2.0, 0.0), (16.0, 0.0))      # flat against pitched


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("  pass ", name)
