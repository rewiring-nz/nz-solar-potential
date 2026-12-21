"""The finer near-field shade: a wall beside a low roof is counted, the roof's own slope is not."""
import sys
import unittest
from pathlib import Path

import numpy as np
from rasterio.transform import from_origin
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import building_shading as bs


def north_horizon(profile):
    return max(v for k, v in profile.items() if k <= 20 or k >= 340)


class NearShadeFineTests(unittest.TestCase):
    def setUp(self):
        # 1 m surface, north up: ground at 0, a flat low roof at 3 m (rows
        # 30-35), and a block 2 m higher directly north of it (rows 24-29)
        z = np.zeros((60, 60))
        z[30:36, 20:30] = 3.0
        z[24:30, 20:30] = 5.0
        self.z, self.tr = z, from_origin(0, 60, 1, 1)
        self.low = box(20, 24, 30, 30)            # the low roof, in map coordinates
        self.plane = (0.0, 0.0, 3.0)

    def test_wall_beside_the_panel_is_seen_where_it_stands(self):
        x, y = 25.0, 29.3                          # 0.7 m south of the wall
        coarse = bs._near_profile(self.z, self.tr, None, x, y, self.low)
        fine = bs._fine_profile(self.z, self.tr, None, x, y, self.low, self.plane)
        # true angle to the top of a 2 m wall 0.7 m away is about 70 degrees
        self.assertGreater(north_horizon(fine), 60.0)
        self.assertLess(north_horizon(coarse), north_horizon(fine) - 10.0)

    def test_a_roofs_own_slope_is_not_its_shade(self):
        # one plane rising 0.5 m per metre to the north, nothing else around
        z = np.zeros((60, 60))
        rows = np.arange(60)[:, None] * np.ones((1, 60))
        north = 60 - rows - 0.5                    # y of each cell centre
        face = box(20, 20, 30, 30)
        inside = (north > 20) & (north < 30) & (np.arange(60)[None, :] >= 20) & (np.arange(60)[None, :] < 30)
        z[inside] = (0.5 * north + 1.0)[inside]
        plane = (0.0, 0.5, 1.0)
        fine = bs._fine_profile(z, self.tr, None, 25.0, 22.0, face, plane)
        self.assertLess(north_horizon(fine), 5.0)


    def test_a_plane_that_is_not_the_surface_keeps_the_default_scan(self):
        # the stored plane lies 4 m under the roof the survey saw
        self.assertTrue(bs._plane_is_the_surface(self.z, self.tr, None, 25.0, 27.0, (0.0, 0.0, 3.0)))
        self.assertFalse(bs._plane_is_the_surface(self.z, self.tr, None, 25.0, 27.0, (0.0, 0.0, -1.0)))
        self.assertFalse(bs._plane_is_the_surface(self.z, self.tr, None, 999.0, 999.0, (0.0, 0.0, 3.0)))


if __name__ == "__main__":
    unittest.main()
