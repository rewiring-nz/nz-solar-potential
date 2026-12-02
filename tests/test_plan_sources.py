"""tools/plan_sources.py: the parts that need no network."""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import plan_sources as ps


class PlanSourcesTests(unittest.TestCase):
    def test_titles_compare_without_punctuation(self):
        self.assertEqual(ps.norm("Wellington - City LiDAR 1m DSM (2025)"),
                         ps.norm("Wellington City LiDAR 1m DSM (2025)"))

    def test_years_cover_the_range(self):
        self.assertEqual(ps.years("Wellington City LiDAR 1m DSM (2019-2020)"), [2019, 2020])
        self.assertEqual(ps.years("Canterbury LiDAR 1m DSM (2020-2023)"), [2020, 2021, 2022, 2023])
        self.assertEqual(ps.years("no year"), [])

    def test_point_cloud_store_needs_every_sampled_tile(self):
        tiles = ["BQ31_1000_4946", "BQ31_1000_4947", "BQ31_1000_4948"]
        have = {f"{ps.PC_BULK}/NZ19_Wellington/CL2_BQ31_2019_1000_{n}.laz" for n in (4946, 4947, 4948)}
        have.add(f"{ps.PC_BULK}/NZ20_Other/CL2_BQ31_2020_1000_4946.laz")      # one tile only
        with mock.patch.object(ps, "_exists", side_effect=lambda url: url in have):
            # the year in the file names is 2019 although the survey ran to 2020
            self.assertEqual(ps.find_point_cloud(tiles, [2019, 2020], ["NZ19_Wellington", "NZ20_Other", "NZ13_Old"]),
                             ("NZ19_Wellington", "2019"))
            self.assertIsNone(ps.find_point_cloud(tiles, [2025], ["NZ19_Wellington", "NZ24_X"]))
            self.assertIsNone(ps.find_point_cloud([], [2019], ["NZ19_Wellington"]))


if __name__ == "__main__":
    unittest.main()
