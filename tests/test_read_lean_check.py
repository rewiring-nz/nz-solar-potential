"""The reader keeps a roof's lean only where the returns back it
(tools/line_reader_faces.py, lean_holds).

Run: python tests/test_read_lean_check.py
"""
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from shapely.geometry import box

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import line_reader_faces as L  # noqa: E402


def _roof_points():
    """Returns over a 10 x 8 m roof at (0..10, 0..8), one every 0.25 m."""
    xs, ys = np.meshgrid(np.arange(0.125, 10, 0.25), np.arange(0.125, 8, 0.25))
    return np.column_stack([xs.ravel(), ys.ravel(), np.full(xs.size, 5.0)])


def test_the_lean_holds_when_it_lays_more_returns_inside_the_edge():
    P = _roof_points()
    edge = box(0.5, 0.5, 10.5, 8.5)          # the roof as the photo shows it: 0.5 m up and right
    assert L.lean_holds(edge, P + [0.5, 0.5, 0], P)
    assert not L.lean_holds(box(0, 0, 10, 8), P + [0.5, 0.5, 0], P)


class _Cloud:
    def points_in_bbox(self, *a, **k):
        return _roof_points()


def _run(photo_roof, lean):
    """Read one roof whose photo shows it at `photo_roof`; the stub reader
    returns that roof whatever shift it is given, and records the shifts."""
    calls = []

    def read(geom, P, sx, sy):
        calls.append((sx, sy))
        return [photo_roof], [], None, photo_roof

    keep = dict(L._W), L._read, L.READ_LEAN, L.SURVEY_EDGE
    L._W.clear()
    L._W.update({"O": {7: box(0, 0, 10, 8)}, "shift": {}, "lean": {"7": lean + [3.0]}, "pc": _Cloud()})
    L._read, L.READ_LEAN, L.SURVEY_EDGE = read, True, True
    try:
        with tempfile.TemporaryDirectory() as d:
            assert L._one((7, d)) == (7, 1)
            return calls, json.loads((Path(d) / "7.json").read_text())
    finally:
        L._W.clear()
        L._W.update(keep[0])
        L._read, L.READ_LEAN, L.SURVEY_EDGE = keep[1:]


def test_a_lean_the_returns_back_is_kept_and_the_faces_moved_back_by_it():
    calls, doc = _run(box(0.5, 0.5, 10.5, 8.5), [0.5, 0.5])
    assert calls == [(0.5, 0.5)]
    assert doc["shift"] == [-0.5, -0.5] and doc["read_with"] == "lean"
    assert min(x for x, _ in doc["outline"]) == 0.0      # back on the returns


def test_a_lean_the_returns_do_not_back_is_set_aside_and_the_roof_read_as_before():
    calls, doc = _run(box(0, 0, 10, 8), [0.5, 0.5])      # the photo shows the roof where the returns are
    assert calls == [(0.5, 0.5), (0.0, 0.0)]
    assert doc["shift"] == [-0.0, -0.0] and doc["read_with"] == "drawing, lean set aside"
    assert min(x for x, _ in doc["outline"]) == 0.0


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
