"""The wide DEM covers an area only where it holds terrain, not where its bounds reach."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import fetch_dem_wide as f


class WideDemTerrainTests(unittest.TestCase):
    def test_bounds_round_an_empty_area_are_not_coverage(self):
        import rasterio
        from rasterio.transform import from_origin
        z = np.full((100, 100), -9999.0, dtype="float32")
        z[:20, :20] = 300.0                       # terrain in the north-west corner only
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "dem.tif"
            with rasterio.open(path, "w", driver="GTiff", height=100, width=100, count=1, dtype="float32",
                               crs="EPSG:4326", transform=from_origin(170.0, -40.0, 0.01, 0.01),
                               nodata=-9999.0) as dst:
                dst.write(z, 1)
            with_terrain = [170.05, -40.15, 170.15, -40.05]
            empty = [170.6, -40.8, 170.7, -40.7]   # inside the bounds, no height
            self.assertTrue(f.mosaic_covers(path, empty))
            with mock.patch.object(f, "_wide_dem_boxes", return_value=[with_terrain]):
                self.assertTrue(f.mosaic_has_terrain(path, ["x"]))
            with mock.patch.object(f, "_wide_dem_boxes", return_value=[with_terrain, empty]):
                self.assertFalse(f.mosaic_has_terrain(path, ["x"]))


if __name__ == "__main__":
    unittest.main()
