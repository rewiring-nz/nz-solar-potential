"""src/lidar_move.py: a gable's returns laid off its edge and ridge line are moved back onto them."""
import sys
import unittest
from pathlib import Path

import numpy as np
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import lidar_move as lm

MPP, N = 0.05, 392
B = (-4.8, -5.8, -4.8 + N * MPP, -5.8 + N * MPP)       # the frame of the maps: the roof in its middle


def gable(off, seed=3, w=10.0, d=8.0):
    """(edge, roof returns, ground returns, maps): a 10 x 8 m gable, ridge along x at y = 4, its returns
    laid `off` metres from where the edge and the ridge line are."""
    rng = np.random.default_rng(seed)
    x, y = rng.uniform(0, w, 2400), rng.uniform(0, d, 2400)
    z = 3.0 + 2.0 * (1 - np.abs(y - d / 2) / (d / 2)) + rng.normal(0, 0.02, len(x))
    roof = np.c_[x + off[0], y + off[1], z]
    gx, gy = rng.uniform(-4, w + 4, 1500), rng.uniform(-4, d + 4, 1500)
    out = (gx < -0.5) | (gx > w + 0.5) | (gy < -0.5) | (gy > d + 0.5)
    ground = np.c_[gx[out], gy[out], rng.normal(0, 0.02, int(out.sum()))]
    maps = np.zeros((8, N, N), np.float32)
    row = int((B[3] - d / 2) / MPP)
    c0, c1 = int((0 - B[0]) / MPP), int((w - B[0]) / MPP)
    for k in range(-3, 4):                                # the ridge, a line 0.35 m wide fading from its crest
        maps[2, row + k, c0:c1] = 1 - abs(k) / 4
    return box(0, 0, w, d), roof, ground, maps


def needs_watershed(test):
    """The finder cuts the roof at the reader's lines with scikit-image's watershed (src/line_graph.py), which
    CI's lock file does not hold: skipped there, run by tests/run_all.sh on the Mac and the VM."""
    def run(self):
        try:
            import skimage  # noqa: F401
        except ImportError:
            self.skipTest("scikit-image not installed")
        test(self)
    return run


class LidarMoveTests(unittest.TestCase):
    @needs_watershed
    def test_returns_laid_off_the_roof_are_moved_back(self):
        off = (-0.5, 0.35)
        mv = lm.found(*gable(off), B, MPP)
        self.assertIsNotNone(mv)
        self.assertLess(abs(mv[0] + off[0]), 0.2)
        self.assertLess(abs(mv[1] + off[1]), 0.15)        # the ridge line holds this direction

    @needs_watershed
    def test_returns_already_in_place_are_left(self):
        mv = lm.found(*gable((0.0, 0.0)), B, MPP)
        self.assertTrue(mv is None or float(np.hypot(*mv)) < 0.15)

    def test_a_roof_over_the_size_limit_is_left(self):
        edge, roof, ground, maps = gable((0.5, 0.0))
        self.assertIsNone(lm.found(box(0, 0, 50, 40), roof, ground, maps, B, MPP))

    def test_too_few_returns_is_no_move(self):
        edge, roof, ground, maps = gable((0.5, 0.0))
        self.assertIsNone(lm.found(edge, roof[:30], ground, maps, B, MPP))


if __name__ == "__main__":
    unittest.main()
