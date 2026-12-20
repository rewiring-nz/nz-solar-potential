"""A region's pinned sources file is read by the survey lookup."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import surveys


class RegionPinsTests(unittest.TestCase):
    def test_missing_file_is_no_pins(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(surveys.region_pins("a/b/c", Path(d)))
            self.assertIsNone(surveys.region_pins(None, Path(d)))

    def test_file_is_read_and_bad_files_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "regions" / "a/b/c" / "survey_pins.json"
            f.parent.mkdir(parents=True)
            f.write_text(json.dumps({"dsm_layer": 1, "dsm_s3": "https://x/collection.json"}))
            self.assertEqual(surveys.region_pins("a/b/c", Path(d))["dsm_layer"], 1)
            f.write_text("[1]")
            with self.assertRaises(LookupError):
                surveys.region_pins("a/b/c", Path(d))
            f.write_text("{")
            with self.assertRaises(LookupError):
                surveys.region_pins("a/b/c", Path(d))


    def test_tracked_pins_are_read_and_a_local_file_wins(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            pins = Path(d) / "pins"; pins.mkdir()
            (pins / "a__b__c.json").write_text(json.dumps({"dsm_layer": 7}))
            with mock.patch.object(surveys, "PINS_DIR", pins):
                self.assertEqual(surveys.region_pins("a/b/c", Path(d) / "data")["dsm_layer"], 7)
                local = Path(d) / "data" / "regions" / "a/b/c" / "survey_pins.json"
                local.parent.mkdir(parents=True)
                local.write_text(json.dumps({"dsm_layer": 9}))
                self.assertEqual(surveys.region_pins("a/b/c", Path(d) / "data")["dsm_layer"], 9)


if __name__ == "__main__":
    unittest.main()
