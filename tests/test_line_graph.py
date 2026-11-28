"""The roof edge's straightening step (src/line_graph.straighten). Offline.

Straightening turned every edge within 15 degrees of the roof's main
direction onto it, whatever its length. On the drawn lines themselves fed in
as a perfect reading, that moved 7 of 91 correct outlines out of the 0.5 m
tolerance (by 1.1 to 4.8 m). The length-aware rule is a switch, off by
default; these pin what it does when on and that off is unchanged.
"""
import sys
import unittest
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import src.line_graph as LG  # noqa: E402

# A roof whose long sides are parallel and whose right-hand end is cut 10
# degrees off square over 150 px: a real slanted edge, not a wobble.
SLANT = Polygon([(0, 0), (300, 0), (300 + 150 * np.tan(np.radians(10)), 150), (0, 150)])
# A square roof whose top edge wobbles by 3 px in short pieces.
WOBBLE = Polygon([(0, 0), (40, 3), (80, 0), (120, 3), (160, 0), (160, 120), (0, 120)])


def with_move(px, poly):
    keep = LG.STRAIGHT_SNAP_MOVE_PX
    LG.STRAIGHT_SNAP_MOVE_PX = px
    try:
        return LG.straighten(poly)
    finally:
        LG.STRAIGHT_SNAP_MOVE_PX = keep


class Straighten(unittest.TestCase):
    def test_off_by_default(self):
        self.assertEqual(LG.STRAIGHT_SNAP_MOVE_PX, 1e9)

    def test_without_the_rule_a_long_slanted_edge_is_squared_up(self):
        out = with_move(1e9, SLANT)
        self.assertGreater(out.exterior.hausdorff_distance(SLANT.exterior), 10.0)

    def test_with_the_rule_a_long_slanted_edge_stays_where_it_is(self):
        out = with_move(4.0, SLANT)
        # under 2 px, not 0: the main direction is read off one-degree bins,
        # so a square edge is itself turned by up to half a degree
        self.assertLess(out.exterior.hausdorff_distance(SLANT.exterior), 2.0)

    def test_with_the_rule_a_wobble_is_still_straightened(self):
        out = with_move(4.0, WOBBLE)
        self.assertEqual(len(out.exterior.coords) - 1, 4)
        self.assertLess(out.exterior.hausdorff_distance(Polygon([(0, 1.5), (160, 1.5), (160, 120), (0, 120)]).exterior), 3.0)


if __name__ == "__main__":
    unittest.main()
