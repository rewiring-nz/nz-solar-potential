"""A stage that goes on without its result leaves a note beside the region."""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import region_build as rb


class StageWarningTests(unittest.TestCase):
    def test_note_is_written_and_cleared(self):
        with tempfile.TemporaryDirectory() as d:
            region_dir = Path(d) / "r"; region_dir.mkdir()
            with mock.patch.object(rb, "area_paths", return_value={"dir": region_dir}):
                rb.stage_warning("r", "register_imagery", "failed (boom)")
                rb.stage_warning("r", "demolished", "failed (bang)")
                notes = json.loads((region_dir / "stage_warnings.json").read_text())
                self.assertEqual(set(notes), {"register_imagery", "demolished"})
                rb.stage_warning("r", "register_imagery")          # a clean run
                self.assertEqual(set(json.loads((region_dir / "stage_warnings.json").read_text())), {"demolished"})
                rb.stage_warning("r", "demolished")
                self.assertFalse((region_dir / "stage_warnings.json").exists())
                rb.stage_warning("r", "demolished")                # nothing to clear: no file written
                self.assertFalse((region_dir / "stage_warnings.json").exists())


if __name__ == "__main__":
    unittest.main()
