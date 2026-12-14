"""dedupe_outlines rewrites a region's owned file when an outline's shape
changes under the same id, and leaves it alone when nothing changed."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import region_build as rb  # noqa: E402

REGION = "nowhere-council/nowhere/nowhere-suburb"     # a locality id: owns its outlines outright


def write(path, shapes):
    path.write_text(json.dumps({
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::2193"}},
        "features": [{"type": "Feature", "geometry": g.__geo_interface__,
                      "properties": {"building_id": b}} for b, g in shapes.items()]}))


class DedupeShapesTest(unittest.TestCase):
    def test_a_reshaped_outline_rewrites_the_owned_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / REGION
            d.mkdir(parents=True)
            raw, dd = d / "building_outlines.geojson", d / "building_outlines_dedup.geojson"
            old, rb.REGIONS_DIR = rb.REGIONS_DIR, Path(tmp)
            try:
                write(raw, {1644407: box(1300000.123456789, 5000000, 1300020, 5000015), 7: box(1300050, 5000000, 1300060, 5000010)})
                rb.dedupe_outlines([REGION])
                os.utime(dd, (1, 1))
                rb.dedupe_outlines([REGION])                       # nothing changed
                self.assertEqual(dd.stat().st_mtime, 1)
                write(raw, {1644407: box(1300000.123456789, 5000000, 1300030, 5000020), 7: box(1300050, 5000000, 1300060, 5000010)})
                rb.dedupe_outlines([REGION])                       # same ids, one new shape
                self.assertGreater(dd.stat().st_mtime, 1)
                import geopandas as gpd
                got = gpd.read_file(dd).set_index("building_id").geometry
                self.assertAlmostEqual(got[1644407].area, (30 - 0.123456789) * 20, delta=0.01)
            finally:
                rb.REGIONS_DIR = old


if __name__ == "__main__":
    unittest.main()
