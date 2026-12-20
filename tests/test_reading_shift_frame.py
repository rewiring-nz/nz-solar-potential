"""A reading traced on the survey-year photo takes the roof's measured lean,
not its slide (register_imagery.drawing_shifts). The roof-line reader traces
on the map's tiles and keeps its slide in every region."""
import json
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src import register_imagery as ri  # noqa: E402


def _region(tmp, same_photo):
    d = tmp / ("ref" if same_photo else "map")
    d.mkdir()
    (d / "photo.tif").write_bytes(b"x")
    os.symlink(d / "photo.tif", d / "imagery_mosaic.tif")
    if same_photo:
        os.symlink(d / "photo.tif", d / "reference_imagery_mosaic.tif")
    else:
        (d / "reference_imagery_mosaic.tif").write_bytes(b"y")
    (d / "image_shift.json").write_text(json.dumps({"1": [1.3, 0.1, 6.2], "2": [0.4, 0.4, 3.0]}))
    return d


def test_reading_frame():
    os.environ["SOLAR_IMAGE_SHIFT"] = "1"
    tmp_path = Path(tempfile.mkdtemp())
    ri._READING_SHIFTS[:] = [{"1": [-0.75, -0.75, 1.0, False], "2": [0.2, 0.0, 1.0, True]}]
    try:
        ref = ri.drawing_shifts(_region(tmp_path, True))
        assert ref["1"] == [1.3, 0.1, 6.2]          # traced on the reference photo: the lean
        assert ref["2"] == [0.2, 0.0, 1.0]          # traced on the map's tiles: the slide
        own = ri.drawing_shifts(_region(tmp_path, False))
        assert own["1"] == [-0.75, -0.75, 1.0]      # traced on the map's capture: the slide
        assert own["2"] == [0.2, 0.0, 1.0]
    finally:
        ri._READING_SHIFTS[:] = []


def test_a_reader_roof_moves_by_its_slide_when_the_reader_leads():
    """SOLAR_STUDENT_LEADS=1: the build takes the reader's reading before the
    faces from the returns, so the drawing moves by the reading's slide."""
    from src import point_roof, vision_roof
    tmp = Path(tempfile.mkdtemp())
    stu, pts = tmp / "student", tmp / "points"
    stu.mkdir(), pts.mkdir()
    (stu / "7.json").write_text(json.dumps({"reader": "lines", "shift": [0.23, -0.86]}))
    (pts / "7.json").write_text("{}")
    keep = vision_roof.STUDENT_FACES_DIR, vision_roof.VISION_FACES_DIR, point_roof.POINT_FACES_DIR, os.environ.get("SOLAR_STUDENT_LEADS")
    vision_roof.STUDENT_FACES_DIR, vision_roof.VISION_FACES_DIR, point_roof.POINT_FACES_DIR = stu, tmp / "none", pts
    try:
        for leads, want in (("0", None), ("1", [-0.23, 0.86, 1.0, True])):
            os.environ["SOLAR_STUDENT_LEADS"] = leads
            ri._READING_SHIFTS[:] = []
            assert ri._reading_shifts().get("7") == want, (leads, ri._reading_shifts())
    finally:
        vision_roof.STUDENT_FACES_DIR, vision_roof.VISION_FACES_DIR, point_roof.POINT_FACES_DIR = keep[:3]
        os.environ.pop("SOLAR_STUDENT_LEADS", None) if keep[3] is None else os.environ.__setitem__("SOLAR_STUDENT_LEADS", keep[3])
        ri._READING_SHIFTS[:] = []


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("  pass ", name)
