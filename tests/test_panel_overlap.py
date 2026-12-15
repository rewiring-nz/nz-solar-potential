"""Panels of two buildings must not overlap, and neighbours' outlines must
not cover each other's ground.

The real case is tests/fixtures/shared_roof_v100.json: 2/14 and 1/14
Vancouver Drive as built for v100, where the reader's outline of each unit
covered most of the shared roof and 92 panels were drawn over each other.

    python tests/test_panel_overlap.py
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from shapely.geometry import Polygon, box  # noqa: E402

from src.outline_fit import keep_apart  # noqa: E402
from src.panel_overlap import overlapping_pairs, summary  # noqa: E402
from tools import predeploy_check as gate  # noqa: E402

REAL = json.loads((ROOT / "tests/fixtures/shared_roof_v100.json").read_text())
A, B = 5370945, 5373415


def panel(bid, x, y, w=1.0, h=1.7):
    """A panel w by h metres with its corner x, y metres from a point in Queenstown."""
    lon0, lat0, kx, ky = 168.674, -45.03, 78690.0, 110540.0
    ring = [(x, y), (x + w, y), (x + w, y + h), (x, y + h), (x, y)]
    return {"type": "Feature", "properties": {"kind": "panel", "building_id": bid},
            "geometry": {"type": "Polygon",
                         "coordinates": [[[lon0 + px / kx, lat0 + py / ky] for px, py in ring]]}}


class PanelOverlapMeasure(unittest.TestCase):
    def test_the_real_pair_is_found(self):
        pairs = overlapping_pairs(REAL["panels"])
        self.assertEqual([(a, b) for a, b, _ in pairs], [(A, B)])
        self.assertAlmostEqual(pairs[0][2], 38.9, delta=0.3)

    def test_panels_side_by_side_are_not_a_pair(self):
        feats = [panel(1, 0, 0), panel(2, 1.0, 0), panel(2, 0, 1.7)]
        self.assertEqual(overlapping_pairs(feats), [])

    def test_one_buildings_own_panels_never_count(self):
        self.assertEqual(overlapping_pairs([panel(1, 0, 0), panel(1, 0.5, 0)]), [])

    def test_a_tenth_of_a_panel_is_the_bar(self):
        self.assertEqual(overlapping_pairs([panel(1, 0, 0), panel(2, 0.9, 0)]), [])   # 0.17 m2
        got = overlapping_pairs([panel(1, 0, 0), panel(2, 0.8, 0)])                    # 0.34 m2
        self.assertEqual([(a, b) for a, b, _ in got], [(1, 2)])

    def test_summary_counts_and_names_the_worst(self):
        s = summary(REAL["panels"])
        self.assertEqual(s["pairs"], 1)
        self.assertEqual(s["worst"][0][:2], [A, B])
        self.assertEqual(summary([panel(1, 0, 0)])["pairs"], 0)


class OutlinesKeptApart(unittest.TestCase):
    def test_the_real_pair_each_keeps_its_own_unit(self):
        surveyed = {int(k): Polygon(v) for k, v in REAL["surveyed"].items()}
        read = {int(k): Polygon(v).buffer(0) for k, v in REAL["read"].items()}
        # the fault: each reading covers the neighbour's unit
        self.assertGreater(read[A].intersection(read[B]).area, 100)
        self.assertGreater(read[A].intersection(surveyed[B]).area, 50)
        out, covered = keep_apart([A, B], surveyed, dict(surveyed), read)
        self.assertEqual(covered, set())
        self.assertLess(out[A].intersection(out[B]).area, 0.05)
        for me, other in ((A, B), (B, A)):
            self.assertLess(out[me].intersection(surveyed[other]).area, 0.05)
            # and it still has most of its own unit
            self.assertGreater(out[me].intersection(surveyed[me]).area, 0.5 * surveyed[me].area)

    def test_a_reading_alone_on_its_site_is_untouched(self):
        surveyed = {1: box(0, 0, 10, 10), 2: box(30, 0, 40, 10)}
        used = {1: box(-1, -1, 11, 11), 2: box(30, 0, 40, 10)}
        out, covered = keep_apart([1, 2], surveyed, dict(surveyed), used)
        self.assertTrue(out[1].equals(used[1]))
        self.assertEqual(covered, set())

    def test_a_slide_onto_a_terrace_neighbour_gives_the_strip_back(self):
        surveyed = {1: box(0, 0, 10, 10), 2: box(10, 0, 20, 10)}
        claims = {1: box(1, 0, 11, 10), 2: box(10, 0, 20, 10)}     # 1 slid 1 m east
        out, _ = keep_apart([1, 2], surveyed, claims, dict(claims))
        self.assertLess(out[1].intersection(out[2]).area, 0.05)
        self.assertAlmostEqual(out[2].area, 100, delta=0.5)        # 2 is as surveyed
        self.assertAlmostEqual(out[1].area, 90, delta=0.5)

    def test_a_terrace_that_slides_together_loses_nothing(self):
        surveyed = {1: box(0, 0, 10, 10), 2: box(10, 0, 20, 10)}
        claims = {1: box(1, 0, 11, 10), 2: box(11, 0, 21, 10)}
        out, _ = keep_apart([1, 2], surveyed, claims, dict(claims))
        self.assertTrue(out[1].equals(claims[1]) and out[2].equals(claims[2]))

    def test_a_hand_drawn_outline_is_never_cut(self):
        surveyed = {1: box(0, 0, 10, 10), 2: box(10, 0, 20, 10)}
        drawn = box(0, 0, 13, 10)
        claims = {1: drawn, 2: surveyed[2]}
        out, _ = keep_apart([1, 2], surveyed, claims, {1: drawn, 2: surveyed[2]}, fixed={1})
        self.assertTrue(out[1].equals(drawn))
        self.assertLess(out[2].intersection(drawn).area, 0.05)
        self.assertAlmostEqual(out[2].area, 70, delta=0.5)

    def test_two_hand_drawn_outlines_that_overlap_are_divided(self):
        surveyed = {1: box(0, 0, 10, 10), 2: box(10, 0, 20, 10)}
        drawn = {1: box(0, 0, 10.5, 10), 2: box(9.5, 0, 20, 10)}
        out, covered = keep_apart([1, 2], surveyed, dict(drawn), dict(drawn), fixed={1, 2})
        self.assertLess(out[1].intersection(out[2]).area, 0.05)
        self.assertEqual(covered, set())
        self.assertAlmostEqual(out[1].area, 100, delta=0.5)
        self.assertAlmostEqual(out[2].area, 100, delta=0.5)

    def test_a_reading_smaller_than_its_outline_is_not_covered(self):
        # the reading holds a third of the surveyed outline and loses none of it
        surveyed = {1: box(0, 0, 12, 12), 2: box(12, 0, 24, 12)}
        used = {1: box(0, 0, 13, 4), 2: surveyed[2]}
        out, covered = keep_apart([1, 2], surveyed, dict(surveyed), used)
        self.assertEqual(covered, set())
        self.assertAlmostEqual(out[1].area, 48, delta=0.5)

    def test_a_shed_slid_onto_the_house_is_covered_and_drawn_as_surveyed(self):
        surveyed = {1: box(0, 0, 12, 12), 2: box(12.5, 4, 15.5, 8)}
        claims = {1: surveyed[1], 2: box(9, 4, 12, 8)}               # the shed slid 3.5 m west
        out, covered = keep_apart([1, 2], surveyed, claims, dict(claims))
        self.assertEqual(covered, {2})
        self.assertTrue(out[2].equals(surveyed[2]))
        self.assertTrue(out[1].equals(surveyed[1]))

    def test_an_outline_lying_over_a_row_of_houses_is_covered(self):
        # a photo-detected outline (id from 900,000,000) over three surveyed houses
        surveyed = {1: box(0, 0, 10, 10), 2: box(12, 0, 22, 10), 3: box(24, 0, 34, 10),
                    900000001: box(-1, -1, 35, 11)}
        out, covered = keep_apart(list(surveyed), surveyed, dict(surveyed), dict(surveyed))
        self.assertEqual(covered, {900000001})
        for b in (1, 2, 3):
            self.assertTrue(out[b].equals(surveyed[b]))


class ModelledFacesStopAtTheOutline(unittest.TestCase):
    """Where there is no LiDAR the faces come from a file modelled on the
    surveyed outline; the build's outline may since have been cut."""

    def faces(self, outline):
        from src import roof_segmentation as RS
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / "data" / "selected_faces"
            d.mkdir(parents=True)
            (d / "7.json").write_text(json.dumps({
                "source": "synthetic", "score": 1.0,
                "faces": [[[0, 0], [10, 0], [10, 5], [0, 5]], [[0, 5], [10, 5], [10, 10], [0, 10]]],
                "planes": [[0.0, 0.3, 3.0], [0.0, -0.3, 6.0]]}))
            with patch.object(RS, "__file__", str(Path(tmp) / "src" / "roof_segmentation.py")):
                return RS._synthetic_facets(outline, 7)

    def test_faces_are_cut_to_a_cut_outline(self):
        got = self.faces(box(0, 0, 6, 10))          # the east 4 m went to a neighbour
        self.assertEqual(len(got), 2)
        self.assertAlmostEqual(sum(f["geometry"].area for f in got), 60, delta=0.1)
        self.assertTrue(all(f["geometry"].difference(box(0, 0, 6, 10)).area < 0.01 for f in got))

    def test_faces_on_a_whole_outline_are_unchanged(self):
        got = self.faces(box(0, 0, 10, 10))
        self.assertAlmostEqual(sum(f["geometry"].area for f in got), 100, delta=0.1)


class GateFailsOnOverlap(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "data/summaries").mkdir(parents=True)
        (self.root / "data/sun").mkdir()
        (self.root / "data/roof_cases.json").write_text('{"cases":[]}')
        (self.root / "data/sun/frankton_arm.json").write_text("{}")
        (self.root / "data/build_summary.json").write_text('{"regions":["frankton_arm"]}')

    def gate(self, panel_overlap):
        doc = {"region": "frankton_arm", "ladder": {str(A): [51, 27762], str(B): [41, 22339]},
               "workings": {"checked": 1}}
        if panel_overlap is not None:
            doc["panel_overlap"] = panel_overlap
        (self.root / "data/summaries/frankton_arm.json").write_text(json.dumps(doc))

        def live(_site):
            return {A: {"panel_count": 51, "fill_panels_100": 51},
                    B: {"panel_count": 41, "fill_panels_100": 41}}
        live.regions = ["frankton_arm"]
        out = io.StringIO()
        with patch.object(gate, "ROOT", self.root), patch.object(gate, "_live_from_summaries", live), \
                patch.object(sys, "argv", ["predeploy_check.py"]), contextlib.redirect_stdout(out):
            return gate.main(), out.getvalue()

    def test_the_real_pair_fails_the_gate(self):
        rc, out = self.gate(summary(REAL["panels"]))
        self.assertEqual(rc, 1, out)
        self.assertIn("PANELS OF DIFFERENT BUILDINGS OVERLAP: 1 regions", out)
        self.assertIn(f"#{A} x #{B}", out)

    def test_a_region_never_measured_fails_the_gate(self):
        rc, out = self.gate(None)
        self.assertEqual(rc, 1, out)
        self.assertIn("not measured", out)

    def test_a_region_with_no_pairs_passes(self):
        rc, out = self.gate({"min_m2": 0.2, "pairs": 0, "worst": []})
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
