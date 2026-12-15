"""Outgrown outlines (tools/detect_new_buildings.py): the rule and the swap."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import box, shape

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import detect_new_buildings as D  # noqa: E402


class OutgrownTest(unittest.TestCase):
    def test_a_building_twice_its_outline_is_outgrown(self):
        """94 Barry Ave's shape: a 300 m2 outline inside a 640 m2 building."""
        outline = box(0, 0, 20, 15)
        building = box(-2, 0, 30, 20)
        self.assertEqual(D.outgrown(building, [box(100, 100, 110, 110), outline]), 1)

    def test_a_loose_fit_is_not(self):
        outline = box(0, 0, 20, 10)
        self.assertIsNone(D.outgrown(box(-1, -1, 21, 11), [outline]))          # 1.3 times
        self.assertIsNone(D.outgrown(box(0, 0, 20, 11.9), [outline]))          # under 40 m2 more

    def test_neighbours_run_together_are_not(self):
        a, b = box(0, 0, 10, 10), box(12, 0, 22, 10)
        self.assertIsNone(D.outgrown(box(0, 0, 22, 14), [a, b]))

    def test_an_outline_slid_off_its_roof_is_not(self):
        outline = box(0, 0, 10, 10)
        self.assertIsNone(D.outgrown(box(5, 0, 25, 10), [outline]))            # half the outline held

    def test_a_new_building_is_not(self):
        self.assertIsNone(D.outgrown(box(0, 0, 10, 10), [box(9.9, 0, 20, 10)]))

    def test_new_shape_holds_both(self):
        outline, building = box(0, 0, 20, 15), box(5, 0, 30, 20)
        g = D.reshaped(building, outline)
        self.assertEqual(g.geom_type, "Polygon")
        self.assertAlmostEqual(g.area, outline.union(building).area, delta=1.0)


class NotOnExistingTest(unittest.TestCase):
    """A finder building over a row of terraced units is not a new building."""

    def setUp(self):
        from shapely.strtree import STRtree
        # six 123 m2 units side by side, as at Cromwell west (5171797-5171810)
        self.units = [box(x, 0, x + 8.2, 15) for x in (0, 8.2, 16.4, 24.6, 32.8, 41.0)]
        self.tree = STRtree(self.units)

    def test_a_blob_over_a_row_of_units_is_on_existing_outlines(self):
        blob = box(-1, -1, 50.2, 14.5)            # 794 m2; each unit holds 15% of it
        self.assertTrue(all(u.intersection(blob).area < D.OVERLAP_MAX * blob.area for u in self.units))
        self.assertTrue(D.on_existing(blob, self.units))

    def test_a_building_beside_the_row_is_not(self):
        self.assertFalse(D.on_existing(box(60, 0, 75, 12), self.units))
        self.assertFalse(D.on_existing(box(60, 0, 75, 12), []))

    def test_a_new_outline_is_cut_clear_of_its_neighbours(self):
        g = D.new_outline(box(47, 0, 62, 12), self.units, self.tree)      # 2.2 m over the last unit
        self.assertIsNotNone(g)
        self.assertAlmostEqual(g.area, 12.8 * 12, delta=0.5)
        self.assertTrue(all(u.intersection(g).area < 0.01 for u in self.units))

    def test_nothing_is_left_of_a_shape_inside_existing_outlines(self):
        self.assertIsNone(D.new_outline(box(1, 1, 40, 14), self.units, self.tree))


class KeptIdsTest(unittest.TestCase):
    def test_a_building_found_again_keeps_its_id_when_an_earlier_one_is_dropped(self):
        before = [(900000000, box(0, 0, 10, 10)), (900000001, box(20, 0, 30, 10)), (900000002, box(40, 0, 50, 10))]
        now = [box(20.5, 0, 30, 10), box(40, 0, 50, 9), box(80, 0, 90, 10)]     # the first is gone, one is new
        self.assertEqual(D.kept_ids(now, before, 900000000), [900000001, 900000002, 900000003])

    def test_first_run_numbers_from_the_base(self):
        self.assertEqual(D.kept_ids([box(0, 0, 5, 5), box(9, 9, 12, 12)], [], 900000000), [900000000, 900000001])


class ApplyTest(unittest.TestCase):
    def test_reshaped_outline_replaces_linz_geometry_and_keeps_its_id(self):
        feat = lambda bid, g, **p: {"type": "Feature", "geometry": g.__geo_interface__,   # noqa: E731
                                    "properties": {"building_id": bid, **p}}
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "nowhere_region"
            d.mkdir()
            linz = {"type": "FeatureCollection", "features": [
                feat(1644407, box(0, 0, 20, 15), use="Unknown"), feat(7, box(50, 0, 60, 10))]}
            (d / "building_outlines.geojson").write_text(json.dumps(linz))
            det = {"type": "FeatureCollection", "features": [
                feat(1644407, box(0, 0, 30, 20), source="photo_reshaped", use="Unknown"),
                feat(900000001, box(100, 0, 110, 10), source="photo_detected")]}
            (d / "building_outlines_detected.geojson").write_text(json.dumps(det))
            old, D.REGIONS_DIR = D.REGIONS_DIR, Path(tmp)
            neighbours, D._neighbour_outlines = D._neighbour_outlines, lambda region: []
            try:
                D.apply("nowhere_region")
                D.apply("nowhere_region")          # a second run starts from LINZ's file again
            finally:
                D.REGIONS_DIR, D._neighbour_outlines = old, neighbours
            got = json.loads((d / "building_outlines.geojson").read_text())["features"]
            self.assertEqual([f["properties"]["building_id"] for f in got], [1644407, 7, 900000001])
            self.assertAlmostEqual(shape(got[0]["geometry"]).area, 600.0)
            self.assertEqual(got[0]["properties"]["source"], "photo_reshaped")
            kept = json.loads((d / "building_outlines.linz.geojson").read_text())["features"]
            self.assertAlmostEqual(shape(kept[0]["geometry"]).area, 300.0)

    def test_reshaped_outline_survives_a_neighbour_holding_the_same_building(self):
        """In two overlapping regions the neighbour has the building's LINZ
        outline under the new shape; a new building there is still dropped."""
        feat = lambda bid, g, **p: {"type": "Feature", "geometry": g.__geo_interface__,   # noqa: E731
                                    "properties": {"building_id": bid, **p}}
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "nowhere_region"
            d.mkdir()
            (d / "building_outlines.geojson").write_text(json.dumps(
                {"type": "FeatureCollection", "features": [feat(1644407, box(0, 0, 20, 15))]}))
            (d / "building_outlines_detected.geojson").write_text(json.dumps(
                {"type": "FeatureCollection", "features": [
                    feat(1644407, box(0, 0, 30, 20), source="photo_reshaped"),
                    feat(900000001, box(100, 0, 110, 10), source="photo_detected")]}))
            old, D.REGIONS_DIR = D.REGIONS_DIR, Path(tmp)
            neighbours, D._neighbour_outlines = D._neighbour_outlines, lambda region: [
                box(0, 0, 20, 15), box(100, 0, 110, 10)]
            try:
                D.apply("nowhere_region")
            finally:
                D.REGIONS_DIR, D._neighbour_outlines = old, neighbours
            got = json.loads((d / "building_outlines.geojson").read_text())["features"]
            self.assertEqual([f["properties"]["building_id"] for f in got], [1644407])
            self.assertAlmostEqual(shape(got[0]["geometry"]).area, 600.0)


if __name__ == "__main__":
    unittest.main()
