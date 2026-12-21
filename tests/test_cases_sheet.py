"""A case snapshot finds a reported roof in a region whose id is a path
(tools/cases_sheet.py, snap).

Run: python tests/test_cases_sheet.py
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import cases_sheet as C  # noqa: E402


def test_a_kept_copy_of_a_locality_region_is_searched_three_folders_down():
    keep = C._cases, C.SNAPS
    with tempfile.TemporaryDirectory() as d:
        reg = Path(d) / "kept" / "some-city" / "some-town" / "some-suburb"
        reg.mkdir(parents=True)
        (reg / "panel_layouts.geojson").write_text(json.dumps({"features": [
            {"type": "Feature", "properties": {"building_id": 7, "kind": "panel"}, "geometry": None}]}))
        (reg / "image_shift.json").write_text(json.dumps({"7": [0.4, -0.2, 3.0]}))
        C._cases, C.SNAPS = (lambda: [{"id": 7}]), Path(d) / "snaps"
        try:
            C.snap("t", str(Path(d) / "kept"))
            got = json.loads((Path(d) / "snaps" / "t.json").read_text())["buildings"]
        finally:
            C._cases, C.SNAPS = keep
    assert got["7"]["region"] == "some-city/some-town/some-suburb"
    assert got["7"]["shift"] == [0.4, -0.2] and len(got["7"]["features"]) == 1


def test_a_kept_copy_is_drawn_by_the_slide_of_a_roof_built_from_a_reading():
    from src import register_imagery as ri
    keep = C._cases, C.SNAPS, list(ri._READING_SHIFTS)
    with tempfile.TemporaryDirectory() as d:
        reg = Path(d) / "kept" / "some-city" / "some-town" / "some-suburb"
        reg.mkdir(parents=True)
        (reg / "panel_layouts.geojson").write_text(json.dumps({"features": [
            {"type": "Feature", "properties": {"building_id": b, "kind": "panel"}, "geometry": None}
            for b in (7, 8)]}))
        (reg / "image_shift.json").write_text(json.dumps({"7": [0.4, -0.2, 3.0], "8": [0.4, -0.2, 3.0]}))
        C._cases, C.SNAPS = (lambda: [{"id": 7}, {"id": 8}]), Path(d) / "snaps"
        ri._READING_SHIFTS[:] = [{"7": [0.9, 0.1, 1.0, True]}]      # 7 is built from a reading
        try:
            C.snap("t", str(Path(d) / "kept"))
            got = json.loads((Path(d) / "snaps" / "t.json").read_text())["buildings"]
        finally:
            C._cases, C.SNAPS = keep[:2]
            ri._READING_SHIFTS[:] = keep[2]
    assert got["7"]["shift"] == [0.9, 0.1]       # its slide, not the lean on file
    assert got["8"]["shift"] == [0.4, -0.2]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
