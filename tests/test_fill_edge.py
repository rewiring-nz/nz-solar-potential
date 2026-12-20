"""A given roof edge is kept by the reader: its faces are cut to the edge and
grown to fill it (src/line_reader.fill_edge)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

from shapely.geometry import box, Polygon
from shapely.ops import unary_union


def _fill():
    from src.line_reader import fill_edge
    return fill_edge


def test_faces_short_of_the_edge_are_grown_to_it():
    edge = box(0, 0, 10, 8)
    # two faces straightened 0.4 m inside the edge, and one notch no face covers
    faces = [box(0.4, 0.4, 5, 7.6), box(5, 0.4, 9.6, 7.6)]
    assert unary_union(faces).symmetric_difference(edge).area > 10        # the fault
    out = _fill()(faces, edge)
    assert len(out) == 2
    assert unary_union(out).symmetric_difference(edge).area < 0.05
    assert out[0].intersection(out[1]).area < 0.05
    assert abs(out[0].area - 40) < 1 and abs(out[1].area - 40) < 1         # the ridge stays at x = 5


def test_faces_past_the_edge_are_cut_to_it():
    edge = box(0, 0, 10, 8)
    out = _fill()([box(-1, -1, 5, 9), box(5, -1, 11, 9)], edge)
    assert unary_union(out).symmetric_difference(edge).area < 0.05


def test_an_uncovered_part_goes_to_the_nearest_face():
    edge = Polygon([(0, 0), (10, 0), (10, 8), (0, 8)])
    faces = [box(0, 0, 5, 8), box(5, 0, 10, 6)]                           # 5 x 2 m unread, on the right face's side
    out = _fill()(faces, edge)
    # the face along its 5 m side takes most of it; the one on its 2 m end a corner
    assert unary_union(out).symmetric_difference(edge).area < 0.05
    assert out[1].area - 30 > 7 and out[0].area - 40 < 3


def test_the_scorecard_passes_the_outline_after_and_fails_it_before():
    import stage_scorecard as S
    edge = box(0, 0, 12, 9)
    drawn = {"facet": [(box(0, 0, 6, 9), 20), (box(6, 0, 12, 9), 20)], "panel": 10}
    short = [box(0.7, 0.7, 6, 8.3), box(6, 0.7, 11.3, 8.3)]
    before = S.score_roof(drawn, {"facet": [(f, 20) for f in short], "panel": 10})
    after = S.score_roof(drawn, {"facet": [(f, 20) for f in _fill()(short, edge)], "panel": 10})
    assert not before["ok"]["outline"]
    assert after["ok"]["outline"]


def test_real_readings_keep_every_face_in_the_readers_pixel_frame():
    """Three roofs as the reader read them inside their drawn outline. In the
    reader's own frame (pixels, y down) the first fill left 1 face in 4
    invalid; the caller drops an invalid face, and the roof lost up to half
    its area (outline right on 51 of 100 roofs, against 79 without the fill)."""
    import json
    from shapely.affinity import affine_transform
    fx = json.loads((Path(__file__).parent / "fixtures" / "fill_edge_readings.json").read_text())
    P = lambda pts: Polygon([(p[0], p[1]) for p in pts]).buffer(0)
    for bid, doc in fx.items():
        ring = P(doc["outline"]); b = ring.bounds
        for mpp in (0.1, 0.15, 0.25):
            to_px = [1 / mpp, 0, 0, -1 / mpp, -b[0] / mpp, b[3] / mpp]
            to_m = [mpp, 0, 0, -mpp, b[0], b[3]]
            faces = [affine_transform(P(f), to_px) for f in doc["faces"]]
            out = [affine_transform(f, to_m) for f in _fill()(faces, affine_transform(ring, to_px), step=0.1 / mpp)]
            assert len(out) == len(faces), (bid, mpp)
            assert all(f.is_valid and f.geom_type == "Polygon" for f in out), (bid, mpp)
            assert unary_union(out).symmetric_difference(ring).area < 0.005 * ring.area, (bid, mpp)
            assert sum(f.area for f in out) - unary_union(out).area < 0.005 * ring.area, (bid, mpp)


if __name__ == "__main__":
    n = 0
    for k, v in sorted(globals().items()):
        if k.startswith("test_"):
            v(); n += 1; print("ok ", k)
    print(f"{n} OK")
