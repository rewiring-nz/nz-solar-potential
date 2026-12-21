"""A WFS reply at the feature cap is cut off: the box is fetched in quarters.

LINZ WFS 1.0.0 has no paging. Te Aro and Kelburn each returned exactly
10,000 address points (15 Dec 2026), so the rest were left out of the search.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src import fetch_data


def _server(points, cap):
    def reply(bbox, api_key, layer_id):
        minx, miny, maxx, maxy = bbox
        inside = [p for p in points if minx <= p[0] <= maxx and miny <= p[1] <= maxy]
        return {"features": [{"id": f"a.{i}", "geometry": {"type": "Point", "coordinates": list(p)}}
                             for i, p in enumerate(points) if p in inside][:cap]}
    return reply


class CappedReplyIsSplit(unittest.TestCase):
    def test_every_feature_comes_back_once(self):
        points = [(x + 0.5, y + 0.5) for x in range(10) for y in range(10)]
        points.append((5.0, 5.0))  # on the quarter lines: returned by all four
        with mock.patch.object(fetch_data, "WFS_MAX_FEATURES", 30), \
             mock.patch.object(fetch_data, "_wfs_features", _server(points, 30)):
            got = fetch_data.fetch_building_outlines([0, 0, 10, 10], "k", layer_id=1)
        self.assertEqual(sorted(f["id"] for f in got["features"]), sorted(f"a.{i}" for i in range(101)))

    def test_reply_under_the_cap_is_one_request(self):
        calls = []
        def reply(bbox, api_key, layer_id):
            calls.append(bbox)
            return {"features": [{"id": "a.1"}]}
        with mock.patch.object(fetch_data, "_wfs_features", reply):
            fetch_data.fetch_building_outlines([0, 0, 10, 10], "k", layer_id=1)
        self.assertEqual(len(calls), 1)


if __name__ == "__main__":
    unittest.main()
