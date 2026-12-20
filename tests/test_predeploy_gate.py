"""The deploy gate (tools/predeploy_check.py) on made-up summaries. Offline.

The gate decides whether a release needs a person's look, and three of its
inputs had no test: lost roof-face area, where the withheld reasons come
from, and summaries of LINZ locality regions, which are nested.
"""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import predeploy_check as G  # noqa: E402

WORKINGS = {"mismatched": 0, "missing_inputs": 0, "faces_mismatched": 0}


def summary(ladder, face_m2=None, withheld=None):
    doc = {"ladder": {str(b): v for b, v in ladder.items()}, "workings": WORKINGS}
    if face_m2 is not None:
        doc["face_m2"] = {str(b): v for b, v in face_m2.items()}
    if withheld is not None:
        doc["withheld"] = {str(b): v for b, v in withheld.items()}
    return doc


def run_gate(live_docs, new_docs, regions_files=None):
    """Exit status and printed text of the gate with `live_docs` as the live
    site ({region: summary}) and `new_docs` as the build under data/."""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        # the gate checks the build's own region list against its summaries,
        # each summary's region name, and that panel overlap was measured
        (root / "data").mkdir()
        (root / "data" / "build_summary.json").write_text(json.dumps({"regions": list(new_docs)}))
        for rid, doc in new_docs.items():
            doc = dict({"region": rid, "panel_overlap": {"pairs": 0}}, **doc)
            for folder, body in (("summaries", doc), ("sun", {})):
                f = root / "data" / folder / f"{rid}.json"
                f.parent.mkdir(parents=True, exist_ok=True)
                f.write_text(json.dumps(body))
        for rid, feats in (regions_files or {}).items():
            f = root / "data" / "regions" / rid / "solar_potential.geojson"
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({"features": [{"properties": p} for p in feats]}))

        def fake_live(_site):
            live, no_face = {}, []
            for rid, doc in live_docs.items():
                if not G._from_summary(doc, live)[0]:
                    no_face.append(rid)
            fake_live.regions = list(live_docs)
            fake_live.no_face = no_face
            return live

        keep = G.ROOT, G._live_from_summaries, sys.argv
        G.ROOT, G._live_from_summaries, sys.argv = root, fake_live, ["predeploy_check.py"]
        out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out):
                code = G.main()
        finally:
            G.ROOT, G._live_from_summaries, sys.argv = keep
        return code, out.getvalue()


class FaceArea(unittest.TestCase):
    def test_a_lost_face_is_listed_largest_loss_first(self):
        live = {1: {"face_m2": 300.0}, 2: {"face_m2": 100.0}, 3: {"face_m2": 100.0}}
        new = {1: {"face_m2": 70.0}, 2: {"face_m2": 80.0}, 3: {"face_m2": 95.0}}
        self.assertEqual(G.face_area_lost(live, new),
                         [(1, 300.0, 70.0), (2, 100.0, 80.0)])

    def test_small_roofs_and_missing_areas_are_not_compared(self):
        live = {1: {"face_m2": 15.0}, 2: {"face_m2": 200.0}, 3: {}}
        new = {1: {"face_m2": 2.0}, 2: {}, 3: {"face_m2": 50.0}}
        self.assertEqual(G.face_area_lost(live, new), [])

    def test_a_roof_already_listed_as_zeroed_is_skipped(self):
        live, new = {1: {"face_m2": 200.0}}, {1: {"face_m2": 0.0}}
        self.assertEqual(G.face_area_lost(live, new, skip={1}), [])


class Gate(unittest.TestCase):
    def test_an_unchanged_build_passes(self):
        doc = summary({1: [30, 9000]}, {1: 120.0}, {})
        code, text = run_gate({"a": doc}, {"a": doc})
        self.assertEqual(code, 0, text)

    def test_lost_face_area_fails_though_panels_barely_move(self):
        live = summary({1: [100, 30000]}, {1: 400.0}, {})
        new = summary({1: [90, 27000]}, {1: 250.0}, {})
        code, text = run_gate({"a": live}, {"a": new})
        self.assertEqual(code, 1, text)
        self.assertIn("LOST ROOF-FACE AREA", text)
        self.assertIn("#1  400 -> 250 m2", text)

    def test_summaries_without_face_areas_say_so(self):
        old = summary({1: [100, 30000]})
        code, text = run_gate({"a": old}, {"a": summary({1: [100, 30000]}, {1: 250.0}, {})})
        self.assertEqual(code, 0, text)
        self.assertIn("NOT COMPARED: no face areas in 1 live and 0 new", text)

    def test_withheld_reason_comes_from_the_summary_not_a_stale_local_file(self):
        live = summary({1: [40, 12000], 2: [40, 12000]}, {1: 150.0, 2: 150.0}, {})
        new = summary({1: [0, 0], 2: [40, 12000]}, {2: 150.0}, {1: "demolished"})
        # the checkout's own copy is from an older build and withholds #2
        stale = {"a": [{"building_id": 2, "no_estimate_reason": "low_confidence"}]}
        code, text = run_gate({"a": live}, {"a": new}, stale)
        self.assertEqual(code, 1, text)
        self.assertIn("#1  had 40 panels, now: demolished", text)
        self.assertNotIn("low_confidence", text)

    def test_an_older_summary_still_reads_the_local_reason(self):
        live = summary({1: [40, 12000]})
        new = summary({1: [0, 0]})
        local = {"a": [{"building_id": 1, "no_estimate_reason": "too_steep"}]}
        code, text = run_gate({"a": live}, {"a": new}, local)
        self.assertIn("#1  had 40 panels, now: too_steep", text)

    def test_a_locality_region_is_found_in_its_nested_folder(self):
        rid = "queenstown-lakes-district/queenstown/sunshine-bay"
        doc = summary({1: [30, 9000]}, {1: 120.0}, {})
        code, text = run_gate({rid: doc}, {rid: doc})
        self.assertEqual(code, 0, text)
        self.assertIn("1 buildings from 1 region summaries", text)
        self.assertNotIn("REGIONS LIVE BUT NOT IN THIS BUILD", text)


if __name__ == "__main__":
    unittest.main()
