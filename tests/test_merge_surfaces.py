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
    def test_a_building_taken_down_is_gone_and_a_lowered_one_is_not(self):
        ground = np.full(200, 20.0)
        # flat ground where the building stood: gone
        h = merge_surfaces.height_above_ground(np.full(80, 20.1), ground)
        self.assertTrue(merge_surfaces.is_gone(-3.5, h))
        # a storey taken off, a storey left: standing
        h = merge_surfaces.height_above_ground(np.full(80, 23.0), ground)
        self.assertFalse(merge_surfaces.is_gone(-3.0, h))
        # low in the newer survey but not dropped (a deck or a pool cover): not this rule's
        self.assertFalse(merge_surfaces.is_gone(0.2, 0.3))
        # too little surface to measure
        self.assertIsNone(merge_surfaces.height_above_ground(np.full(3, 20.0), ground))
        self.assertFalse(merge_surfaces.is_gone(-3.0, None))

    def test_the_ground_is_the_low_side_of_a_sloping_site(self):
        ring = np.linspace(20.0, 26.0, 200)      # ground rises 6 m across the site
        h = merge_surfaces.height_above_ground(np.full(80, 23.0), ring)
        self.assertGreater(h, merge_surfaces.GONE_MAX_M)   # mid-slope ground errs high: kept

    def test_height_above_ground_is_read_from_the_newer_surface(self):
        import rasterio
        from shapely.geometry import box
        newer = np.full((100, 100), 10.0)
        newer[10:22, 60:72] += 4.0               # a building stands here
        with tempfile.TemporaryDirectory() as d:
            _raster(Path(d) / "b.tif", newer)
            with rasterio.open(Path(d) / "b.tif") as b:
                standing = merge_surfaces._standing_height(b, box(1061, 1079, 1071, 1089))
                cleared = merge_surfaces._standing_height(b, box(1010, 1060, 1020, 1070))
        self.assertAlmostEqual(standing, 4.0, places=3)
        self.assertAlmostEqual(cleared, 0.0, places=3)
        self.assertFalse(merge_surfaces.is_gone(-4.0, standing))
        self.assertTrue(merge_surfaces.is_gone(-4.0, cleared))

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
