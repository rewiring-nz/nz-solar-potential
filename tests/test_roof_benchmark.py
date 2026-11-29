"""The benchmark fetch extracts only plain files under data/line_set/."""

import io
import sys
import tarfile
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tools.roof_benchmark as RB


def archive(path, names):
    with tarfile.open(path, "w:gz") as t:
        for n in names:
            info = tarfile.TarInfo(n); data = b"x"; info.size = len(data)
            t.addfile(info, io.BytesIO(data))


class SafeExtractTests(unittest.TestCase):
    def test_line_set_files_extract(self):
        with tempfile.TemporaryDirectory() as d:
            arc = Path(d) / "ok.tar.gz"; archive(arc, ["data/line_set/folds.json"])
            RB.safe_extract(arc, Path(d) / "out")
            self.assertTrue((Path(d) / "out/data/line_set/folds.json").exists())

    def test_paths_outside_line_set_are_refused(self):
        for bad in ["../evil", "/etc/evil", "data/line_set/../../evil", "src/evil.py"]:
            with tempfile.TemporaryDirectory() as d:
                arc = Path(d) / "bad.tar.gz"; archive(arc, [bad])
                with self.assertRaises(SystemExit):
                    RB.safe_extract(arc, Path(d) / "out")
                self.assertFalse((Path(d) / "out").exists())

    def test_every_part_stays_under_line_set(self):
        for part in RB.PARTS.values():
            for p in part["paths"]:
                self.assertTrue(p.startswith(RB.LS), p)


class SurveyOutlineTests(unittest.TestCase):
    def test_wanted_roofs_written_and_held_back_left_out(self):
        import json
        sq = {"type": "Polygon", "coordinates": [[[0, 0], [1, 0], [1, 1], [0, 0]]]}
        feats = lambda ids: {"features": [{"type": "Feature", "properties": {"building_id": i}, "geometry": sq} for i in ids]}
        with tempfile.TemporaryDirectory() as d:
            a, b, out = Path(d) / "a.geojson", Path(d) / "b.geojson", Path(d) / "out.geojson"
            a.write_text(json.dumps(feats([1, 2, 9]))); b.write_text(json.dumps(feats([2, 3])))
            missing = RB.write_survey([b, a], {"1", "2", "3", "4", "9"}, {"9"}, out)
            self.assertEqual(missing, ["4"])
            self.assertEqual(RB.survey_ids(out), {"1", "2", "3"})
            self.assertEqual(len(json.loads(out.read_text())["features"]), 3)


if __name__ == "__main__":
    unittest.main()
