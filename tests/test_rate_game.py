"""tools/rate_game.py: the page carries no address, and answers tally by roof."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import rate_game as G

ROWS = [{"key": "h001", "id": 11, "kind": "home", "place": "Island Bay", "lon": 174.7, "lat": -41.3,
         "region": "wellington-city/wellington/island-bay", "address": "1 Secret Street"}]


class RateGameTests(unittest.TestCase):
    def test_the_page_names_a_roof_by_suburb_only(self):
        html = G.page(ROWS, "https://example.org/img/", "", "t")
        self.assertIn('"place":"Island Bay"', html)
        self.assertNotIn("Secret Street", html)
        self.assertNotIn("__", html.split("<script>")[1].split("const el")[0])

    def test_a_suburb_label_comes_from_the_region_id(self):
        self.assertEqual(G._place("wellington-city/wellington/island-bay"), "Island Bay")
        self.assertEqual(G._place("town_west_fernhill"), "Queenstown")
        self.assertEqual(G._place("wanaka_town"), "Wanaka")

    def test_answers_tally_by_roof_from_copied_text_and_stored_files(self):
        copied = {"who": "a", "answers": {"h001": {"id": 11, "verdict": "wrong", "points": [{"x": .5, "y": .5, "kind": "outline", "text": ""}]},
                                          "h002": {"id": 12, "verdict": "skip", "points": []}}}
        stored = {"set": "t", "who": "b", "key": "h001", "id": 11, "verdict": "minor", "points": []}
        t = G.tally([copied, stored])
        self.assertEqual((t["h001"]["wrong"], t["h001"]["minor"], len(t["h001"]["points"])), (1, 1, 1))
        self.assertNotIn("h002", t)

    def test_the_site_publishes_the_page_the_map_links_to(self):
        from tools.site_assets import FRONTEND_FILES
        root = Path(__file__).resolve().parents[1]
        self.assertIn('href="rate_roofs.html"', (root / "rooftop-solar.html").read_text())
        for name in ("rate_roofs.html", "mark_roofs.html", "label_progress.json"):
            self.assertIn(name, FRONTEND_FILES)
            self.assertTrue((root / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
