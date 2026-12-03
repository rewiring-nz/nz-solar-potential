"""tools/roof_fit.py: a face on its plane fits; one drawn across a ridge does not."""
import sys
import unittest
from pathlib import Path

import numpy as np
from rasterio.transform import from_origin
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import roof_fit as rf


class RoofFitTests(unittest.TestCase):
    def setUp(self):
        # a gable 20 m long: ridge along x = 30, falling 0.5 m per metre each side from 8 m
        cols = np.arange(60)[None, :] + 0.5
        self.z = (8.0 - 0.5 * np.abs(cols - 30.0)) * np.ones((60, 1))
        self.tr = from_origin(0, 60, 1, 1)

    def test_a_face_on_its_plane_fits(self):
        west = box(20, 20, 30, 40)                       # the west slope: z = 0.5x - 7
        fit, n = rf.face_fit(self.z, self.tr, None, west, (0.5, 0.0, -7.0))
        self.assertGreater(n, 50)
        self.assertGreater(fit, 0.95)

    def test_a_face_across_the_ridge_does_not(self):
        both = box(20, 20, 40, 40)                       # one flat face drawn over both slopes
        fit, _ = rf.face_fit(self.z, self.tr, None, both, (0.0, 0.0, 6.0))
        self.assertLess(fit, rf.FIT_MIN)

    def test_the_photo_lean_is_taken_off(self):
        west_as_drawn = box(22, 20, 32, 40)              # drawn 2 m east of where the LiDAR saw it
        plane_as_drawn = (0.5, 0.0, -8.0)                # the same plane, moved with it
        fit, _ = rf.face_fit(self.z, self.tr, None, west_as_drawn, plane_as_drawn, shift=(2.0, 0.0))
        self.assertGreater(fit, 0.95)
        unshifted, _ = rf.face_fit(self.z, self.tr, None, west_as_drawn, plane_as_drawn)
        self.assertLess(unshifted, fit)


if __name__ == "__main__":
    unittest.main()
