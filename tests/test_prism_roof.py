"""src/prism_roof.py: a sawtooth is read from its section; a hip roof is not a prism."""
import math
import sys
import unittest
from pathlib import Path

import numpy as np
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import prism_roof as pr


def sawtooth(n=900, bays=3, half=2.0, rise=3.0, length=12.0, seed=1, noise=0.04):
    """Gabled bays side by side: each slope `half` m wide in plan, rising `rise` m."""
    rng = np.random.default_rng(seed)
    w = 2 * half * bays
    x = rng.uniform(0, w, n)
    y = rng.uniform(0, length, n)
    z = 5.0 + rise * (1 - np.abs((x % (2 * half)) - half) / half) + rng.normal(0, noise, n)
    return box(0, 0, w, length), np.column_stack([x, y, z])


class PrismRoofTests(unittest.TestCase):
    def test_a_sawtooth_is_read_as_one_face_a_slope_with_lines_on_the_ridges(self):
        poly, pts = sawtooth()
        r = pr.read(poly, pts)
        self.assertIsNotNone(r)
        self.assertEqual(len(r["faces"]), 6)
        self.assertGreater(r["share"], 0.95)
        cuts = sorted({round(f.bounds[0], 1) for f in r["faces"]} | {round(f.bounds[2], 1) for f in r["faces"]})
        for got, want in zip(cuts, [0, 2, 4, 6, 8, 10, 12]):
            self.assertAlmostEqual(got, want, delta=0.15)
        for a, b, _ in r["planes"]:
            self.assertAlmostEqual(math.degrees(math.atan(math.hypot(a, b))), math.degrees(math.atan(1.5)), delta=2.0)

    def test_the_plane_of_a_face_gives_the_height_of_its_returns(self):
        poly, pts = sawtooth(noise=0.0)
        r = pr.read(poly, pts)
        f, (a, b, c) = r["faces"][0], r["planes"][0]
        x, y = f.centroid.x, f.centroid.y
        self.assertAlmostEqual(a * x + b * y + c, 5.0 + 3.0 * (1 - abs((x % 4.0) - 2.0) / 2.0), delta=0.1)

    def test_a_hip_roof_is_not_a_prism(self):
        rng = np.random.default_rng(2)
        x, y = rng.uniform(0, 10, 900), rng.uniform(0, 10, 900)
        z = 5.0 + 0.6 * np.minimum.reduce([x, 10 - x, y, 10 - y])        # a pyramid
        self.assertIsNone(pr.read(box(0, 0, 10, 10), np.column_stack([x, y, z])))

    def test_the_readers_faces_are_kept_when_they_explain_the_roof_as_well(self):
        poly, pts = sawtooth(bays=1)
        reader = [box(0, 0, 2, 12), box(2, 0, 4, 12)]                     # the gable, read right
        faces, note = pr.choose(poly, pts, reader)
        self.assertIs(faces, reader)
        self.assertFalse(note["prism"])

    def test_the_section_replaces_faces_that_miss_a_ridge(self):
        poly, pts = sawtooth(bays=2)
        reader = [box(0, 0, 4, 12), box(4, 0, 6, 12), box(6, 0, 8, 12)]   # first bay read as one face
        faces, note = pr.choose(poly, pts, reader)
        self.assertTrue(note["prism"])
        self.assertEqual(len(faces), 4)

    def test_a_flat_roof_on_two_levels_keeps_the_readers_faces(self):
        rng = np.random.default_rng(3)
        x, y = rng.uniform(0, 12, 900), rng.uniform(0, 12, 900)
        z = np.where(x < 5, 5.0, 8.0) + rng.normal(0, 0.03, 900)          # two flat levels, a 3 m step
        reader = [box(0, 0, 12, 12)]                                      # read as one face: explains about half
        faces, note = pr.choose(box(0, 0, 12, 12), np.column_stack([x, y, z]), reader)
        self.assertIs(faces, reader)
        self.assertFalse(note["prism"])
        self.assertLess(note["steep"], 0.5)

    def test_a_chimney_does_not_bend_the_line(self):
        poly, pts = sawtooth(bays=1)
        stack = np.column_stack([np.full(12, 1.0), np.linspace(5, 5.6, 12), np.full(12, 9.5)])
        r = pr.read(poly, np.vstack([pts, stack]))
        self.assertEqual(len(r["faces"]), 2)


if __name__ == "__main__":
    unittest.main()
