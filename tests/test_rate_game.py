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

    def test_answers_tally_by_roof_with_their_comments(self):
        saved = {"who": "a", "answers": {"h001": {"id": 11, "verdict": "wrong", "comment": "ridge missing", "points": [{"x": .5, "y": .5, "text": "edge runs past the roof"}]},
                                         "h002": {"id": 12, "verdict": "skip", "points": []}}}
        stored = {"set": "t", "who": "b", "key": "h001", "id": 11, "verdict": "minor", "comment": " ", "points": []}
        first_version = {"set": "t", "who": "c", "key": "h001", "id": 11, "verdict": "right", "points": []}
        t = G.tally([saved, stored, first_version])
        self.assertEqual((t["h001"]["wrong"], t["h001"]["minor"], t["h001"]["perfect"], len(t["h001"]["points"])), (1, 1, 1, 1))
        self.assertEqual(t["h001"]["comments"], ["ridge missing"])
        self.assertNotIn("h002", t)

    def test_four_answers_and_only_near_perfect_asks_nothing(self):
        self.assertEqual([v[1] for v in G.VERDICTS], ["Near perfect", "Good(ish)", "Small faults", "Wrong"])
        self.assertEqual([v[3] for v in G.VERDICTS], [False, True, True, True])
        html = G.page(ROWS, "https://example.org/img/", "", "t")
        self.assertIn("const ROUND = 10;", html)
        self.assertIn('placeholder="Any other comments?"', html)
        self.assertIn("Click on the image and tell me what's wrong in a comment", html)
        self.assertNotIn("Copy my answers", html)

    def test_the_robot_has_a_line_for_every_answer_and_examples_show_when_given(self):
        self.assertEqual(sorted(G.PHRASES), sorted(G.VERDICT_KEYS))
        self.assertIn("I tried my best, but I am only robot", G.PHRASES["wrong"])
        self.assertIn("I knocked that bad boy out of the park, love it", G.PHRASES["perfect"])
        ex = [{"verdict": "wrong", "img": "x.jpg", "caption": "Not close"}]
        html = G.page(ROWS, "https://example.org/img/", "", "t", ex, "https://example.org/ex/")
        self.assertIn("See examples of ratings", html)
        self.assertIn('"caption":"Not close"', html)
        root = Path(__file__).resolve().parents[1]
        import json
        for e in json.loads((root / "data/review/rate_roofs1/examples.json").read_text()):
            self.assertIn(e["verdict"], G.VERDICT_KEYS)

    def test_the_site_publishes_the_page_the_map_links_to(self):
        from tools.site_assets import FRONTEND_FILES
        root = Path(__file__).resolve().parents[1]
        self.assertIn('href="rate_roofs.html"', (root / "rooftop-solar.html").read_text())
        for name in ("rate_roofs.html", "mark_roofs.html", "label_progress.json"):
            self.assertIn(name, FRONTEND_FILES)
            self.assertTrue((root / name).exists(), name)


if __name__ == "__main__":
    unittest.main()
