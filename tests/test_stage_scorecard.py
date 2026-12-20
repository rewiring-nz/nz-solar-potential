"""The stage scorecard calls a roof right or lost at the stage it should.

One drawn gable, 10 m by 8 m, ridge down the middle, and built roofs that
are wrong in exactly one way each: the check must fail at that stage and at
no earlier one, or the count of roofs lost per stage means nothing.

    python tests/test_stage_scorecard.py
"""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shapely.geometry import box  # noqa: E402

from tools.stage_scorecard import score_roof  # noqa: E402


def gable(ridge_x=5.0, w=10.0, d=8.0, panels=20, x0=0.0):
    return {"facet": [(box(x0, 0, ridge_x, d), 25.0), (box(ridge_x, 0, x0 + w, d), 25.0)], "panel": panels}


DRAWN = gable()


class Stages(unittest.TestCase):
    def test_same_roof_is_right_everywhere(self):
        r = score_roof(DRAWN, gable())
        self.assertIsNone(r["lost_at"])
        self.assertEqual(r["ridge_err_m"], 0.0)
        self.assertEqual(r["panel_err"], 0)

    def test_outline_a_metre_wide_is_lost_at_outline(self):
        r = score_roof(DRAWN, gable(ridge_x=5.0, w=11.5))
        self.assertEqual(r["lost_at"], "outline")

    def test_ridge_a_metre_off_is_lost_at_lines(self):
        r = score_roof(DRAWN, gable(ridge_x=6.0))
        self.assertTrue(r["ok"]["outline"])
        self.assertEqual(r["lost_at"], "lines")
        self.assertAlmostEqual(r["ridge_err_m"], 1.0, places=2)

    def test_ridge_inside_tolerance_is_right(self):
        r = score_roof(DRAWN, gable(ridge_x=5.3))
        self.assertTrue(r["ok"]["lines"])

    def test_one_face_for_two_is_lost_at_lines_and_faces(self):
        r = score_roof(DRAWN, {"facet": [(box(0, 0, 10, 8), 3.0)], "panel": 20})
        self.assertTrue(r["ok"]["outline"])
        self.assertFalse(r["ok"]["lines"])
        self.assertFalse(r["ok"]["faces"])
        self.assertEqual((r["faces_drawn"], r["faces_built"]), (2, 1))

    def test_an_invented_line_is_lost_at_lines(self):
        built = {"facet": [(box(0, 0, 5, 8), 25.0), (box(5, 0, 10, 4), 25.0), (box(5, 4, 10, 8), 25.0)], "panel": 20}
        r = score_roof(DRAWN, built)
        self.assertEqual(r["lost_at"], "lines")
        self.assertEqual(r["line_found"], 1.0)
        self.assertLess(r["line_real"], 0.95)

    def test_right_faces_and_short_of_panels_is_lost_at_panels(self):
        r = score_roof(DRAWN, gable(panels=12))
        self.assertEqual(r["lost_at"], "panels")
        self.assertEqual(r["panel_err"], -8)

    def test_one_panel_out_is_right(self):
        self.assertIsNone(score_roof(DRAWN, gable(panels=19))["lost_at"])

    def test_no_built_faces_is_lost_at_outline(self):
        r = score_roof(DRAWN, {"facet": [], "panel": 0})
        self.assertEqual(r["lost_at"], "outline")

    def test_pitch_error_on_matched_faces(self):
        built = {"facet": [(box(0, 0, 5, 8), 15.0), (box(5, 0, 10, 8), 25.0)], "panel": 20}
        self.assertAlmostEqual(score_roof(DRAWN, built)["pitch_err_deg"], 5.0, places=2)


class OutlineGiven(unittest.TestCase):
    def test_lines_hidden_outline_kept(self):
        """SOLAR_HIDE_LABELS=lines: every label is its outline and nothing else."""
        import os
        from unittest.mock import patch
        from src import roof_line_source as rls
        with patch.dict(os.environ, {"SOLAR_HIDE_LABELS": "lines"}):
            rls._OUTLINE_ONLY[0] = None
            lab = rls._labels()
            self.assertGreater(len(lab), 100)
            for v in lab.values():
                self.assertTrue(v["outline"])
                self.assertNotIn("lines", v)
                self.assertNotIn("faces", v)
        with patch.dict(os.environ, {"SOLAR_HIDE_LABELS": "1"}):
            self.assertEqual(rls._labels(), {})


if __name__ == "__main__":
    unittest.main(verbosity=1)
