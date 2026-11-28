"""Which drawn roofs tools/markup_benchmark.py scores. Offline.

The 30 held-back roofs of data/roof_set.json are the final test of a roof
method. The benchmark scored every drawn roof, 14 held-back ones among them,
and listed the worst by address: studying them while fixing.
"""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import markup_benchmark as M  # noqa: E402

DEV, HOLD = {1, 2}, {8, 9}


class Sets(unittest.TestCase):
    def test_open_is_every_roof_not_held_back(self):
        self.assertEqual([b for b in (1, 2, 5, 8, 9) if M.in_set(b, "open", DEV, HOLD)], [1, 2, 5])

    def test_dev_and_holdout_are_their_own_lists(self):
        self.assertEqual([b for b in (1, 2, 5, 8, 9) if M.in_set(b, "dev", DEV, HOLD)], [1, 2])
        self.assertEqual([b for b in (1, 2, 5, 8, 9) if M.in_set(b, "holdout", DEV, HOLD)], [8, 9])

    def test_all_keeps_everything(self):
        self.assertTrue(all(M.in_set(b, "all", DEV, HOLD) for b in (1, 5, 9)))

    def test_an_unknown_set_is_an_error_not_an_empty_score(self):
        with self.assertRaises(ValueError):
            M.in_set(1, "holdouts", DEV, HOLD)

    def test_the_default_set_leaves_out_the_held_back_roofs(self):
        self.assertEqual(M.SETS[0], "open")
        src = (ROOT / "tools" / "markup_benchmark.py").read_text()
        self.assertIn('default="open"', src)


class RoofSetFile(unittest.TestCase):
    def test_no_roof_is_both_development_and_held_back(self):
        dev, hold = M.roof_sets()
        self.assertEqual((len(dev), len(hold)), (100, 30))
        self.assertEqual(dev & hold, set())

    def test_the_default_set_scores_no_held_back_roof(self):
        dev, hold = M.roof_sets()
        regions, _ = M.labelled()
        drawn = {b for ids in regions.values() for b in ids}
        self.assertTrue(drawn & hold, "no held-back roof is drawn: this test checks nothing")
        scored = {b for b in drawn if M.in_set(b, "open", dev, hold)}
        self.assertEqual(scored & hold, set())
        self.assertEqual(len(scored), len(drawn) - len(drawn & hold))


if __name__ == "__main__":
    unittest.main()
