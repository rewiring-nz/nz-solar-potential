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


def two_faces(gap):
    """A 60 x 40 roof with one line down the middle that stops `gap` px
    short of the edge at both ends: (line map, roof mask)."""
    inside = np.zeros((80, 100), bool); inside[20:60, 20:80] = True
    barrier = np.zeros((80, 100), np.float32); barrier[20 + gap:60 - gap, 49:52] = 1.0
    return barrier, inside


class Regions(unittest.TestCase):
    """Needs scikit-image (the watershed); skipped where it is not installed."""

    def setUp(self):
        try:
            import skimage  # noqa: F401
        except ImportError:
            self.skipTest("scikit-image not installed")

    def faces(self, barrier, inside):
        lab = LG._basins(barrier, inside)
        return len(np.unique(lab[lab > 0]))

    def test_a_line_that_stops_short_of_the_edge_divides_nothing(self):
        self.assertEqual(self.faces(*two_faces(5)), 1)

    def test_carried_to_the_edge_it_divides_the_roof(self):
        barrier, inside = two_faces(5)
        self.assertEqual(self.faces(LG.carry_to_edge(barrier, inside, 6), inside), 2)

    def test_carrying_adds_no_line_where_there_is_none(self):
        barrier, inside = two_faces(5)
        out = LG.carry_to_edge(barrier, inside, 6)
        self.assertEqual(float(out[:, :45].max()), 0.0)
        self.assertEqual(float(out[~inside].max()), 0.0)

    def test_a_small_enclosed_face_is_kept_only_with_the_rule(self):
        # a 10 x 10 px face boxed in by lines, inside a large face
        inside = np.zeros((80, 100), bool); inside[10:70, 10:90] = True
        barrier = np.zeros((80, 100), np.float32)
        barrier[30:43, 40:43] = barrier[30:43, 50:53] = barrier[30:33, 40:53] = barrier[40:43, 40:53] = 1.0
        keep = LG.SEED_ENCLOSED
        try:
            LG.SEED_ENCLOSED = 0.0
            self.assertEqual(self.faces(barrier, inside), 1)
            LG.SEED_ENCLOSED = 0.5
            self.assertEqual(self.faces(barrier, inside), 2)
        finally:
            LG.SEED_ENCLOSED = keep

    def test_both_rules_are_off_by_default(self):
        self.assertEqual((LG.RIM_PX, LG.SEED_ENCLOSED), (0, 0.0))


if __name__ == "__main__":
    unittest.main()
