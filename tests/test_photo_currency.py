"""The photo-currency rule (tools/photo_currency.py), replayed on Cromwell, 14 Dec 2026."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import photo_currency as P  # noqa: E402

CROMWELL = [169.1931, -45.0527, 169.2196, -45.0274]
OTAGO = [168.0, -46.0, 171.0, -44.0]


def survey(path, to, bbox=OTAGO, draft=False):
    return {"path": path, "title": path, "gsd_m": P.gsd_m(path), "from": to, "to": to,
            "bbox": bbox, "draft": draft}


URBAN_2024 = survey("otago/otago_2023-2024_0.1m", "2024-02-17")
RURAL_2025 = survey("otago/otago_2025_0.2m", "2025-04-24")
DRAFT_2026 = survey("otago/otago_2025-2026_0.15m", "2026-06-27", draft=True)
BUILT = {"cromwell_east": {"collection": URBAN_2024["path"], "to": URBAN_2024["to"]}}
whole = lambda path: [OTAGO]          # noqa: E731  every survey covers the whole box


class PathTest(unittest.TestCase):
    def test_gsd_and_year(self):
        self.assertEqual(P.gsd_m("otago/otago_2025-2026_0.15m"), 0.15)
        self.assertEqual(P.gsd_m("otago/queenstown_2026_0.1m/rgb/2193"), 0.1)
        self.assertIsNone(P.gsd_m("otago/otago_2025"))
        self.assertEqual(P.last_year("otago/otago_2025-2026_0.15m"), 2026)
        self.assertEqual(P.last_year("canterbury/canterbury_otago_sn8337_1984_0.75m"), 1984)


class AssessTest(unittest.TestCase):
    def one(self, surveys, sources=BUILT, tiles=whole):
        return P.assess({"cromwell_east": CROMWELL}, sources, surveys, tiles)[0]

    def test_the_fault_it_was_written_for(self):
        """Cromwell on the 2023-24 photo with the 2025-26 one published: behind."""
        r = self.one([URBAN_2024, RURAL_2025, DRAFT_2026])
        self.assertEqual(r["state"], "behind")
        self.assertEqual(r["newest"], DRAFT_2026["path"])
        self.assertEqual(r["days_behind"], 861)
        self.assertTrue(r["draft"])

    def test_current_when_nothing_newer(self):
        self.assertEqual(self.one([URBAN_2024])["state"], "current")

    def test_same_summer_is_not_newer(self):
        self.assertEqual(self.one([URBAN_2024, survey("otago/x_2024_0.1m", "2024-06-01")])["state"],
                         "current")

    def test_a_survey_that_misses_the_region_does_not_count(self):
        corner = lambda path: [[169.19, -45.06, 169.20, -45.04]]     # noqa: E731
        self.assertEqual(self.one([URBAN_2024, DRAFT_2026], tiles=corner)["state"], "current")
        far = survey("otago/dunedin_2026_0.1m", "2026-03-01", bbox=[170.2, -46.0, 170.8, -45.7])
        self.assertEqual(self.one([URBAN_2024, far])["state"], "current")

    def test_finer_of_two_from_one_season_wins(self):
        r = self.one([URBAN_2024, DRAFT_2026, survey("otago/queenstown_2026_0.1m", "2026-03-02")])
        self.assertEqual(r["newest"], "otago/queenstown_2026_0.1m")

    def test_an_older_finer_survey_does_not_beat_the_newest(self):
        r = self.one([URBAN_2024, RURAL_2025, DRAFT_2026])
        self.assertEqual(r["newest"], DRAFT_2026["path"])

    def test_unrecorded_region_is_unknown_not_current(self):
        r = self.one([URBAN_2024], sources={})
        self.assertEqual(r["state"], "unknown")
        self.assertIn("not recorded", P.markdown([r]))

    def test_behind_sorts_first_and_report_names_it(self):
        rows = P.assess({"a": CROMWELL, "cromwell_east": CROMWELL},
                        {"a": {"collection": DRAFT_2026["path"], "to": DRAFT_2026["to"]}, **BUILT},
                        [URBAN_2024, DRAFT_2026], whole)
        self.assertEqual([r["region"] for r in rows], ["cromwell_east", "a"])
        text = P.markdown(rows)
        self.assertIn("1 of 2", text)
        self.assertIn("28 months", text)


class CoverageTest(unittest.TestCase):
    def test_share_of_the_box(self):
        self.assertAlmostEqual(P.coverage([[0, 0, 1, 2], [5, 5, 6, 6]], [0, 0, 2, 2]), 0.5)
        self.assertEqual(P.coverage([[5, 5, 6, 6]], [0, 0, 2, 2]), 0.0)


class CatalogueTest(unittest.TestCase):
    def test_coarse_old_and_infrared_surveys_are_left_out(self):
        store = {
            "catalog.json": {"links": [{"rel": "child", "href": f"./{p}/collection.json"} for p in (
                "otago/otago_2025-2026_0.15m/rgb/2193", "otago/otago_2025-2026_0.15m/rgbnir/2193",
                "otago/otago_2019-2021_0.3m/rgb/2193", "otago/dunedin_2013_0.125m/rgb/2193")]},
            "otago/otago_2025-2026_0.15m/rgb/2193/collection.json": {
                "title": "Otago 0.15m Ancillary Aerial Photos (2025-2026) - Draft",
                "extent": {"spatial": {"bbox": [OTAGO]},
                           "temporal": {"interval": [["2025-10-31T11:00:00Z", "2026-06-27T12:00:00Z"]]}}},
        }
        got = P.candidates(get=lambda url: store[url.removeprefix(P.STORE)])
        self.assertEqual([s["path"] for s in got], ["otago/otago_2025-2026_0.15m"])
        self.assertEqual((got[0]["to"], got[0]["draft"]), ("2026-06-27", True))

    def test_record_writes_the_survey_dates(self):
        meta = {"title": "T", "extent": {"temporal": {"interval": [["2023-10-24T11:00:00Z",
                                                                    "2024-02-17T11:00:00Z"]]}}}
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "s.json"
            P.record("cromwell_east", "otago/otago_2023-2024_0.1m/rgb/2193/", get=lambda u: meta, path=path)
            self.assertEqual(json.loads(path.read_text())["cromwell_east"]["to"], "2024-02-17")


class RecordedTest(unittest.TestCase):
    def test_every_recorded_region_is_a_served_one(self):
        recorded = json.loads(P.SOURCES.read_text())
        self.assertFalse(set(recorded) - set(P.served_regions()))


if __name__ == "__main__":
    unittest.main()
