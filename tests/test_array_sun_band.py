"""Arrays within a band of each other's yield: the larger fills first."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import panel_fitting as pf


def array(n, yield_):
    return [{"poa_kwh_m2_yr": yield_} for _ in range(n)]


class ArraySunBandTests(unittest.TestCase):
    def setUp(self):
        # 31 Trent Street: west face, a low lean-to, the east face
        self.west, self.lean_to, self.east = array(18, 1365), array(12, 1253), array(18, 1240)
        self.by_yield = [self.west, self.lean_to, self.east]

    def test_off_keeps_the_order_by_yield(self):
        self.assertEqual(pf._larger_first_among_equals(self.by_yield, "poa_kwh_m2_yr", band=0), self.by_yield)

    def test_equally_sunny_arrays_fill_largest_first(self):
        got = pf._larger_first_among_equals(self.by_yield, "poa_kwh_m2_yr", band=0.03)
        self.assertEqual([len(g) for g in got], [18, 18, 12])
        self.assertIs(got[0], self.west)      # 9% sunnier than the rest: still first
        self.assertIs(got[1], self.east)

    def test_a_chain_of_small_steps_does_not_promote_a_shady_array(self):
        a, b, c = array(4, 1000), array(6, 980), array(40, 955)   # c is 4.5% under a
        got = pf._larger_first_among_equals([a, b, c], "poa_kwh_m2_yr", band=0.03)
        self.assertEqual([len(g) for g in got], [6, 4, 40])


if __name__ == "__main__":
    unittest.main()
