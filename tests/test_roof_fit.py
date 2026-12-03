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

    def test_a_roof_outside_the_regions_raster_is_read_from_one_that_holds_it(self):
        import tempfile
        import rasterio
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            for name, x0, fill in (("own", 0, 1.0), ("other", 100, 2.0)):
                (t / name).mkdir()
                with rasterio.open(t / name / "dsm_mosaic.tif", "w", driver="GTiff", width=60, height=60, count=1,
                                   dtype="float32", nodata=-9999.0, transform=from_origin(x0, 60, 1, 1)) as ds:
                    ds.write(np.full((60, 60), fill, "float32"), 1)
            s = rf._Surfaces(t / "own" / "dsm_mosaic.tif")
            s.paths.append(t / "other" / "dsm_mosaic.tif")
            z, tr, _ = s.patch((120, 20, 130, 30))
            self.assertEqual(float(z[0, 0]), 2.0)
            self.assertAlmostEqual(tr.c, 120 - rf.PATCH_MARGIN_M)
            self.assertIsNone(s.patch((500, 20, 510, 30)))
            s.close()

    def test_the_map_carries_only_flagged_roofs_as_percent(self):
        record = {"rule": "r", "buildings": 3, "roofs": {
            11: {"off": 0.354, "bad_m2": 10.0, "uncovered_m2": 30.0, "flag": True}, 12: {"off": 0.05, "flag": False}, 13: {"off": 0.2, "flag": False}}}
        self.assertEqual(rf.served(record), {"rule": "r", "buildings": 3, "roofs": {"11": [35, 9]}})

    def test_the_combine_joins_regions_and_names_those_without_a_file(self):
        import json, tempfile
        from src.combine_regions import _combine_roof_fit
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / "out" / "a").mkdir(parents=True); (t / "out" / "b").mkdir(); (t / "dest").mkdir()
            (t / "out" / "a" / "roof_fit.json").write_text(json.dumps({"rule": "r", "buildings": 2, "roofs": {"11": [35, 9]}}))
            n, missing = _combine_roof_fit(["a", "b"], t / "out", t / "dest")
            doc = json.loads((t / "dest" / "roof_fit.json").read_text())
        self.assertEqual((n, missing), (1, ["b"]))
        self.assertEqual(doc["roofs"], {"11": [35, 9]})
        self.assertEqual(doc["regions_missing"], ["b"])


if __name__ == "__main__":
    unittest.main()
