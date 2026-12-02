"""Two-survey merge: which buildings changed, and the returns withheld over them."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import merge_surfaces, pointcloud_source


def _raster(path, array):
    import rasterio
    from rasterio.transform import from_origin
    with rasterio.open(path, "w", driver="GTiff", height=array.shape[0], width=array.shape[1],
                       count=1, dtype="float32", crs="EPSG:2193",
                       transform=from_origin(1000, 1100, 1, 1)) as dst:
        dst.write(array.astype("float32"), 1)


class MergeSurfacesTests(unittest.TestCase):
    def test_changed_building_is_found_after_the_survey_offset(self):
        import geopandas as gpd
        import rasterio
        from shapely.geometry import box
        older = np.full((100, 100), 10.0)
        newer = older + 0.3                      # the surveys sit 0.3 m apart everywhere
        newer[10:22, 60:72] += 4.0               # one building is new
        with tempfile.TemporaryDirectory() as d:
            _raster(Path(d) / "a.tif", older); _raster(Path(d) / "b.tif", newer)
            outlines = gpd.GeoDataFrame(
                {"building_id": [1, 2, 3]},
                geometry=[box(1010, 1060, 1020, 1070), box(1030, 1060, 1040, 1070),
                          box(1061, 1079, 1071, 1089)], crs=2193)
            with rasterio.open(Path(d) / "a.tif") as a, rasterio.open(Path(d) / "b.tif") as b:
                rows, offset = merge_surfaces.building_changes(outlines, a, b)
        self.assertAlmostEqual(offset, 0.3, places=3)
        changed = {bid for bid, _, _, share, rough in rows if merge_surfaces.is_changed(share, rough)}
        self.assertEqual(changed, {3})

    def test_a_rough_newer_surface_is_not_a_changed_roof(self):
        # most pixels moved, but the newer surface is canopy, not a plane
        self.assertFalse(merge_surfaces.is_changed(0.9, 1.5))
        self.assertTrue(merge_surfaces.is_changed(0.9, 0.2))
        self.assertFalse(merge_surfaces.is_changed(0.4, 0.2))

    def test_returns_over_a_superseded_zone_are_withheld(self):
        from shapely.geometry import box, mapping
        with tempfile.TemporaryDirectory() as d:
            zone_dir = Path(d) / "pointcloud_superseded"
            zone_dir.mkdir()
            (zone_dir / "r.geojson").write_text(json.dumps({"features": [
                {"type": "Feature", "properties": {}, "geometry": mapping(box(0, 0, 10, 10))}]}))
            zones = pointcloud_source._superseded_zones(zone_dir)
            x = np.array([5.0, 15.0]); y = np.array([5.0, 5.0])
            self.assertEqual(pointcloud_source._in_zones(zones, x, y, (0, 0, 20, 10)).tolist(), [True, False])
            self.assertIsNone(pointcloud_source._in_zones(zones, x, y, (100, 100, 120, 110)))
            self.assertIsNone(pointcloud_source._superseded_zones(Path(d) / "none"))


if __name__ == "__main__":
    unittest.main()
