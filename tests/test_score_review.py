"""Blind-review answers decode to version names, never to page sides."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.score_review import parse_answers, score

KEY = [
    {"key": "r01", "id": 1, "a": "old", "b": "new", "mine": "new"},
    {"key": "r02", "id": 2, "a": "new", "b": "old", "mine": "same"},
    {"key": "r03", "id": 3, "a": "old", "b": "new", "mine": "old"},
]


class ScoreReviewTests(unittest.TestCase):
    def test_pasted_text_parses(self):
        got = parse_answers('Review answers (review-x): {"r01": {"choice": "b"}}')
        self.assertEqual(got, {"r01": {"choice": "b"}})

    def test_shuffled_sides_decode_to_versions(self):
        # r01 shows new on B, r02 shows new on A: both picks are "new".
        r = score(KEY, {"r01": {"aspects": {"lines": "b"}},
                        "r02": {"aspects": {"lines": "a"}}})
        self.assertEqual(r["tally"]["lines"], {"new": 2})

    def test_agreement_skips_unsure_and_counts_same(self):
        r = score(KEY, {"r01": {"choice": "b"},       # new, agent said new
                        "r02": {"choice": "same"},    # same, agent said same
                        "r03": {"choice": "unsure"}})  # not counted
        self.assertEqual(r["agent_agreement"]["overall"], {"agreed": 2, "of": 2})

    def test_scores_and_faults_follow_the_version(self):
        r = score(KEY, {"r02": {"choice": "a", "score": {"a": 8, "b": 4},
                                "faults": {"b": ["ridge"]}}})
        self.assertEqual(r["mean_score"], {"new": 8.0, "old": 4.0})
        self.assertEqual(r["faults"], {"old": {"ridge": 1}})

    def test_unanswered_roofs_are_counted_not_guessed(self):
        r = score(KEY, {"r01": {"choice": "a"}})
        self.assertEqual((r["roofs_answered"], r["roofs_in_key"]), (1, 3))

    def test_one_drawing_ratings_and_points_are_reported(self):
        """A single drawing is rated per aspect and its marked spots come
        back with the roof's id (owner, 4 Dec 2026)."""
        r = score([{"key": "r01", "id": 7, "a": "v95"}],
                  {"r01": {"rating": {"lines": "wrong", "outline": "right"},
                           "points": {"a": [{"x": 0.3, "y": 0.4, "kind": "missing_line", "text": "north hip"}]}}})
        self.assertEqual(r["ratings"], {"lines": {"wrong": 1}, "outline": {"right": 1}})
        self.assertEqual(r["point_kinds"], {"missing_line": 1})
        self.assertEqual(r["picks"][0]["points"][0], {"side": "v95", "x": 0.3, "y": 0.4, "kind": "missing_line", "text": "north hip"})


if __name__ == "__main__":
    unittest.main()
