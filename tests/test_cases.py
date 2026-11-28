"""tools/cases.py rebuilding case roofs across regions. Offline: the layout
worker is replaced by a stand-in with the same one-region-at-a-time state.

`cases.py check` failed on every roof with KeyError(<building id>) once the
build went per-region, and a rebuild that crashed was written into the
register as a change of geometry.
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import cases as C  # noqa: E402

# a 10 m square near Queenstown, in NZTM and in WGS84
SQUARE = [(1260000, 5005000), (1260010, 5005000), (1260010, 5005010), (1260000, 5005010), (1260000, 5005000)]


class FakeWorker:
    """build_layout_geojson's shape: one region's outlines held in module
    state, replaced by every _init_worker, and looked up by _build_one."""

    def __init__(self, members):
        self.members, self.active, self.inits = members, None, []

    def _init_worker(self, region, model):
        self.active = region
        self.inits.append(region)

    def _build_one(self, bid):
        if bid not in self.members[self.active]:
            print(f"  building {bid} FAILED: KeyError({bid})")
            return []
        import pyproj
        t = pyproj.Transformer.from_crs(2193, 4326, always_xy=True).transform
        ring = [list(t(x, y)) for x, y in SQUARE]
        return [{"type": "Feature", "geometry": {"type": "Polygon", "coordinates": [ring]},
                 "properties": {"kind": "facet", "building_id": bid}}]


def measure_all(cases, members):
    """measure() over `cases` with regions holding `members` ({region: ids})."""
    with tempfile.TemporaryDirectory() as td:
        td = Path(td)

        def paths(region):
            d = td / region
            d.mkdir(parents=True, exist_ok=True)
            out = d / "outlines.geojson"
            if not out.exists():
                (d / "imagery.tif").write_bytes(b"")
                out.write_text(json.dumps({
                    "type": "FeatureCollection",
                    "crs": {"type": "name", "properties": {"name": "EPSG:2193"}},
                    "features": [{"type": "Feature", "properties": {"building_id": b},
                                  "geometry": {"type": "Polygon", "coordinates": [SQUARE]}}
                                 for b in members[region]]}))
            return {"dir": d, "outlines": out, "imagery": d / "imagery.tif"}

        worker = FakeWorker(members)
        import src.build_layout_geojson as blg
        ctx = {}
        with mock.patch("src.region_build.area_paths", paths), \
                mock.patch("src.region_build.area_centroid_wgs84", lambda r: None), \
                mock.patch("src.solar_model.SolarModel", lambda *a: None), \
                mock.patch.object(blg, "_init_worker", worker._init_worker), \
                mock.patch.object(blg, "_build_one", worker._build_one), \
                mock.patch.object(C, "ROOT", td / "no-labels"):
            (td / "no-labels" / "data").mkdir(parents=True)
            (td / "no-labels" / "data" / "roof_labels.json").write_text('{"buildings": {}}')
            return [C.measure(c, ctx) for c in cases], worker


class Regions(unittest.TestCase):
    MEMBERS = {"a": [1, 2], "b": [3]}

    def test_a_roof_after_another_region_is_rebuilt_in_its_own(self):
        cases = [{"id": 1, "region": "a"}, {"id": 3, "region": "b"}, {"id": 2, "region": "a"}]
        out, worker = measure_all(cases, self.MEMBERS)
        self.assertEqual([m.get("error") for m in out], [None, None, None])
        self.assertEqual([m["facets"] for m in out], [1, 1, 1])
        self.assertEqual(worker.inits, ["a", "b", "a"])

    def test_region_order_starts_each_worker_once(self):
        cases = [{"id": 1, "region": "a"}, {"id": 3, "region": "b"}, {"id": 2, "region": "a"}]
        _, worker = measure_all(C.by_region(cases), self.MEMBERS)
        self.assertEqual(worker.inits, ["a", "b"])


class Failures(unittest.TestCase):
    def test_a_crashed_rebuild_is_an_error_not_a_roof_with_no_faces(self):
        self.assertIn("returned nothing", C.build_failure([]))
        crash = [{"properties": {"kind": "no_estimate", "no_estimate_reason": "failed"}}]
        self.assertIn("failed", C.build_failure(crash))
        slow = [{"properties": {"kind": "no_estimate", "no_estimate_reason": "timed_out"}}]
        self.assertIn("timed out", C.build_failure(slow))

    def test_a_roof_honestly_withheld_is_a_result(self):
        steep = [{"properties": {"kind": "no_estimate", "no_estimate_reason": "too_steep"}}]
        self.assertIsNone(C.build_failure(steep))
        self.assertIsNone(C.build_failure([{"properties": {"kind": "facet"}}]))


if __name__ == "__main__":
    unittest.main()
