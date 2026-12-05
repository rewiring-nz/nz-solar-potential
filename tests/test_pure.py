"""
Unit tests for the pure functions -- the arithmetic you cannot see.

Why these functions and not others: every regression this project has caught
so far was caught by LOOKING at something. That works for geometry, which is
visible, and fails completely for coordinate conventions and unit conversions,
which are not. The irradiance bias found on 31 Aug lived undetected for as
long as it existed because every internal check agreed with every other
internal check. The functions below are the ones where a silent sign flip or
a factor-of-two would change published kWh figures with nothing on screen
looking wrong.

They are all pure -- no I/O, no rasters, no network -- so they are fast and
deterministic, which is the whole reason to start here.

Run:  .venv/bin/python tests/test_pure.py
      (or `pytest tests/` if pytest is ever added to the venv -- the
      test_* naming and bare asserts work under both.)
"""

import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import config
from src.building_horizon import N_BINS, AZ_STEP, decode_horizon, encode_horizon
from src.solar_model import _nearest_bin
from src.terrain_horizon import horizon_angle_at
from src.validate_against_pvgis import our_aspect_to_pvgis


# --------------------------------------------------------------------------
# Aspect convention: ours is a compass bearing (0 = north, 90 = east).
# PVGIS uses 0 = SOUTH, negative = east, positive = west, in both hemispheres.
# Getting this backwards would make the whole external validation agree with
# itself while comparing north-facing roofs against south-facing ones -- which
# in New Zealand is the difference between the best and worst roof on a house.
# --------------------------------------------------------------------------

def test_aspect_cardinals_map_to_pvgis():
    assert our_aspect_to_pvgis(180) == 0.0      # south -> PVGIS zero
    assert our_aspect_to_pvgis(90) == -90.0     # east  -> negative
    assert our_aspect_to_pvgis(270) == 90.0     # west  -> positive
    assert abs(our_aspect_to_pvgis(0)) == 180.0 # north -> the far side


def test_aspect_always_within_pvgis_range():
    for a in range(0, 360, 5):
        v = our_aspect_to_pvgis(a)
        assert -180.0 <= v <= 180.0, f"aspect {a} -> {v} outside PVGIS range"


def test_aspect_is_a_rotation_not_a_reflection():
    """A 10 deg step east of north must stay a 10 deg step in PVGIS terms.
    A reflection would preserve the cardinals above but silently mirror
    everything between them."""
    for a in range(0, 350, 10):
        d = our_aspect_to_pvgis(a + 10) - our_aspect_to_pvgis(a)
        d = (d + 180) % 360 - 180          # shortest way round
        assert abs(d - 10.0) < 1e-9, f"{a} -> {a+10} moved {d}, not 10"


# --------------------------------------------------------------------------
# Horizon encoding: 72 bins, uint8 = elevation degrees x 2, base64.
# This is baked onto every building and decoded by BOTH the frontend chart
# and the model's beam masking. If the two ever disagreed about the sky, the
# horizon tab would draw one thing and the economics would use another.
# --------------------------------------------------------------------------

def test_horizon_round_trip_preserves_half_degrees():
    profile = {i * AZ_STEP: (i % 40) * 0.5 for i in range(N_BINS)}
    back = decode_horizon(encode_horizon(profile))
    assert len(back) == N_BINS
    for az, v in profile.items():
        assert abs(back[az] - v) < 1e-9, f"bin {az}: {v} -> {back[az]}"


def test_horizon_quantises_to_the_nearest_half_degree():
    """0.5 deg is the storage resolution; a value between steps must land on
    the nearer one, not truncate downward."""
    back = decode_horizon(encode_horizon({0.0: 10.24, AZ_STEP: 10.26}))
    assert back[0.0] == 10.0
    assert back[AZ_STEP] == 10.5


def test_horizon_missing_bins_are_open_sky_not_dropped():
    """A sparse profile must encode as 72 bins with the gaps meaning 'no
    obstruction'. Dropping them would shift every later bin's azimuth."""
    back = decode_horizon(encode_horizon({0.0: 12.0, 180.0: 30.0}))
    assert len(back) == N_BINS
    assert back[0.0] == 12.0 and back[180.0] == 30.0
    assert back[90.0] == 0.0


def test_horizon_clamps_instead_of_wrapping():
    """uint8 caps at 127.5 deg. Wrapping would turn a bad value into a
    plausible small one -- a vertical wall becoming open sky."""
    back = decode_horizon(encode_horizon({0.0: 200.0, AZ_STEP: -5.0}))
    assert back[0.0] == 127.5
    assert back[AZ_STEP] == 0.0


# --------------------------------------------------------------------------
# Horizon lookup, called with the full 8760-hour array.
# --------------------------------------------------------------------------

def test_horizon_angle_interpolates_between_samples():
    profile = {0.0: 0.0, 90.0: 10.0, 180.0: 0.0, 270.0: 0.0}
    assert abs(horizon_angle_at(profile, 45.0) - 5.0) < 1e-9


def test_horizon_angle_wraps_past_north():
    """359 deg must interpolate across the 360/0 seam, not clamp to an end."""
    profile = {0.0: 10.0, 90.0: 0.0, 180.0: 0.0, 270.0: 10.0}
    assert horizon_angle_at(profile, 359.0) > 9.0
    assert abs(horizon_angle_at(profile, 720.0) - horizon_angle_at(profile, 0.0)) < 1e-9


def test_horizon_angle_accepts_arrays():
    """The hourly path passes all 8760 at once; scalar and array must agree."""
    profile = {i * AZ_STEP: float(i % 10) for i in range(N_BINS)}
    azs = np.array([0.0, 37.5, 123.0, 359.9])
    got = horizon_angle_at(profile, azs)
    assert isinstance(got, np.ndarray) and got.shape == azs.shape
    for i, a in enumerate(azs):
        assert abs(got[i] - horizon_angle_at(profile, float(a))) < 1e-9


# --------------------------------------------------------------------------
# Lookup-table binning.
# --------------------------------------------------------------------------

def test_nearest_bin_wraps_azimuth():
    assert _nearest_bin(359.0, 5.0) == 0        # 360 wraps to 0, not 360
    assert _nearest_bin(87.0, 5.0) == 85
    assert _nearest_bin(88.0, 5.0) == 90


def test_nearest_bin_clamps_slope():
    assert _nearest_bin(88.0, 5.0, max_value=60) == 60
    assert _nearest_bin(22.0, 5.0, max_value=60) == 20


# --------------------------------------------------------------------------
# Published assumptions. These are numbers the public reads.
# --------------------------------------------------------------------------

def test_total_losses_include_the_inverter_and_reflection():
    """The TOTAL is 16.4% including the inverter and the light the glass
    reflects at low angles, so the thing to pin is the product, not either
    factor alone. Losses compound multiplicatively, which is why the derate is
    13.79 and not a round number: 0.97 x (1 - 0.1134) x (1 - 0.0276) = 0.836.

    This test has now caught four deliberate changes to a published figure
    (0.81 -> 0.85 -> 0.86 -> 0.836). That is what it is for."""
    pv = config.PV_ASSUMPTIONS
    factor = (pv["inverter_efficiency_pct"] / 100.0) * (1 - pv["system_derate_pct"] / 100.0)
    assert abs(factor - 0.8362) < 2e-4, f"DC->AC {factor:.5f}, total loss {100*(1-factor):.2f}%"


def test_derate_stays_in_a_defensible_band():
    """A change that puts this outside 0.72-0.90 is either a typo or a decision
    that needs the public assumptions text updated with it -- either way it
    should stop the build. The upper bound was 0.85 and had to move when the
    total was set to 14%; it is a sanity rail, not a target."""
    pv = config.PV_ASSUMPTIONS
    factor = (pv["inverter_efficiency_pct"] / 100.0) * (1 - pv["system_derate_pct"] / 100.0)
    assert 0.72 <= factor <= 0.90, f"DC->AC factor {factor:.3f} outside sane band"


def test_inverter_loss_is_not_double_counted():
    """PVGIS folds inverter losses into its single loss number; we keep them
    separate. The comparison in validate_against_pvgis only holds if the
    system derate excludes them -- see the config breakdown."""
    pv = config.PV_ASSUMPTIONS
    assert pv["inverter_efficiency_pct"] < 100.0
    assert pv["system_derate_pct"] < 30.0, "derate looks like it swallowed the inverter"


# --------------------------------------------------------------------------
# Export cleanup. This one deletes files, so its refusal cases matter more
# than its happy path: a bug here either fills the disk (what happened) or
# throws away the only copy of a half-fetched multi-GB download.
# --------------------------------------------------------------------------

def _export_fixture(tmp, mosaic_bytes=b"x" * 1000):
    from pathlib import Path
    d = Path(tmp)
    z = d / "imagery_export.zip"
    z.write_bytes(b"z" * 5000)
    ex = d / "imagery"
    ex.mkdir()
    (ex / "a.tif").write_bytes(b"t" * 3000)
    m = d / "imagery_mosaic.tif"
    if mosaic_bytes is not None:
        m.write_bytes(mosaic_bytes)
    return z, ex, m


def test_export_cleanup_removes_intermediates_but_keeps_the_mosaic():
    import tempfile
    from src.fetch_data import reclaim_export_intermediates as reclaim
    with tempfile.TemporaryDirectory() as tmp:
        z, ex, m = _export_fixture(tmp)
        freed = reclaim(z, ex, m)
        assert freed == 8000, freed
        assert not z.exists() and not ex.exists()
        assert m.exists(), "the mosaic must never be deleted"


def test_export_cleanup_keeps_everything_when_the_mosaic_is_missing():
    """A failed merge must leave the multi-GB download in place to retry from."""
    import tempfile
    from src.fetch_data import reclaim_export_intermediates as reclaim
    with tempfile.TemporaryDirectory() as tmp:
        z, ex, m = _export_fixture(tmp, mosaic_bytes=None)
        assert reclaim(z, ex, m) == 0
        assert z.exists() and ex.exists()


def test_export_cleanup_keeps_everything_when_the_mosaic_is_empty():
    """A zero-byte mosaic means the merge failed, even though the file exists."""
    import tempfile
    from src.fetch_data import reclaim_export_intermediates as reclaim
    with tempfile.TemporaryDirectory() as tmp:
        z, ex, m = _export_fixture(tmp, mosaic_bytes=b"")
        assert reclaim(z, ex, m) == 0
        assert z.exists() and ex.exists()


def test_export_cleanup_can_be_opted_out_for_debugging():
    import tempfile
    from src.fetch_data import reclaim_export_intermediates as reclaim
    with tempfile.TemporaryDirectory() as tmp:
        z, ex, m = _export_fixture(tmp)
        assert reclaim(z, ex, m, keep=True) == 0
        assert z.exists() and ex.exists()


def test_export_cleanup_never_raises():
    """Cleanup must not fail a fetch: a full disk is recoverable, a
    half-fetched region is not."""
    import tempfile
    from pathlib import Path
    from src.fetch_data import reclaim_export_intermediates as reclaim
    with tempfile.TemporaryDirectory() as tmp:
        _, _, m = _export_fixture(tmp)
        assert reclaim(Path("/nonexistent/x.zip"), Path("/nonexistent/d"), m) == 0


def test_raster_export_creation_allows_slow_linz_responses():
    from unittest.mock import Mock, patch
    from src import fetch_data
    response = Mock(status_code=401)
    with patch.object(fetch_data.requests, "post", return_value=response) as post:
        try:
            fetch_data.fetch_raster([168.6, -45.1, 168.7, -45.0], "test-key", 123, "dsm")
        except SystemExit as exc:
            assert "export/download" in str(exc)
        else:
            raise AssertionError("export permission refusal was ignored")
    assert post.call_args.kwargs["timeout"] == 120
    assert post.call_count == 1


def test_raster_export_creation_timeout_is_actionable_and_not_retried():
    from unittest.mock import patch
    from src import fetch_data
    with patch.object(fetch_data.requests, "post",
                      side_effect=fetch_data.requests.ReadTimeout("test-key")) as post:
        try:
            fetch_data.fetch_raster([168.6, -45.1, 168.7, -45.0], "test-key", 123, "dsm")
        except RuntimeError as exc:
            message = str(exc)
            assert "120 seconds" in message and "layer 123 (dsm)" in message
            assert "Retry the build" in message and "not automatically repeated" in message
            assert "test-key" not in message
        else:
            raise AssertionError("export timeout was ignored")
    assert post.call_count == 1


def test_wide_dem_bbox_has_requested_metric_buffer():
    import pyproj
    from src.fetch_dem_wide import wide_dem_bbox_wgs84
    to_nztm = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:2193", always_xy=True)
    bbox = wide_dem_bbox_wgs84()
    min_x, min_y = to_nztm.transform(bbox[0], bbox[1])
    max_x, max_y = to_nztm.transform(bbox[2], bbox[3])
    district = [config.PILOT_BBOX, *config.REGIONS.values()]
    points = [to_nztm.transform(lon, lat)
              for item in district
              for lon, lat in ((item[0], item[1]), (item[2], item[3]))]
    assert min_x <= min(point[0] for point in points) - 29_999
    assert min_y <= min(point[1] for point in points) - 29_999
    assert max_x >= max(point[0] for point in points) + 29_999
    assert max_y >= max(point[1] for point in points) + 29_999


def test_wide_dem_fetch_skips_existing_mosaic():
    import os
    import tempfile
    from pathlib import Path
    from unittest.mock import patch
    from src.fetch_dem_wide import ensure_dem_wide
    import rasterio
    import numpy as np
    with tempfile.TemporaryDirectory() as tmp, \
         patch.dict(os.environ, {"SOLAR_DEM_WIDE_SOURCE": "exports"}), \
         patch("src.fetch_dem_wide.wide_dem_bbox_wgs84", return_value=[172.60, -43.50, 172.61, -43.49]), \
         patch("src.fetch_dem_wide.validate_dem_observers"):
        path = Path(tmp) / "dem_wide_mosaic.tif"
        with rasterio.open(path, "w", driver="GTiff", count=1, width=100, height=100,
                           dtype="float32", crs=2193,
                           transform=rasterio.transform.from_origin(1567000, 5185000, 100, 100)) as ds:
            ds.write(np.ones((100, 100), dtype="float32"), 1)
        assert ensure_dem_wide("unused", tmp) == path


# --------------------------------------------------------------------------

def _main():
    tests = [(n, f) for n, f in sorted(globals().items())
             if n.startswith("test_") and callable(f)]
    failed = []
    for name, fn in tests:
        try:
            fn()
            print(f"  pass  {name}")
        except AssertionError as e:
            failed.append((name, str(e) or "assertion failed"))
            print(f"  FAIL  {name}: {e}")
        except Exception as e:
            failed.append((name, f"{type(e).__name__}: {e}"))
            print(f"  ERROR {name}: {type(e).__name__}: {e}")
    print(f"\n{len(tests) - len(failed)}/{len(tests)} passed")
    return 1 if failed else 0



def test_frame_bearing_follows_the_eave():
    """The frame's family bearing is the eave's MATH angle, so panels lie
    along the strips of a 62-degree sawtooth (they were 34 degrees skew)."""
    import math
    import numpy as np
    from shapely.geometry import Polygon
    from src.panel_fitting import building_frame, _frame_axes, eave_bearing_deg
    assert abs(eave_bearing_deg(62.0) - 28.0) < 1e-9
    assert abs(eave_bearing_deg(90.0) - 0.0) < 1e-9
    assert abs(eave_bearing_deg(45.0) - 45.0) < 1e-9
    # a strip along the eave of a 62-deg-aspect face: plan vector (cos 62, -sin 62),
    # math angle -62 deg, which is 28 mod 90 -- the grid the frame must pick
    a = math.radians(-62.0)
    u = np.array([math.cos(a), math.sin(a)]); v = np.array([-u[1], u[0]])
    strip = Polygon([tuple(u * t + v * w) for t, w in ((0, 0), (20, 0), (20, 2.5), (0, 2.5))])
    facets = [{"geometry": strip, "slope_deg": 25.0, "aspect_deg": 62.0}]
    frame = building_frame(facets, strip)
    uh, _ = _frame_axes(frame, 62.0, 25.0)
    assert abs(abs(float(uh @ u)) - 1.0) < 1e-6, (frame, uh)


def test_address_shards_find_a_street_without_a_number():
    # Sharded addresses were keyed by their first two characters -- the house
    # number -- so "frankton" found nothing unless the "12" shard happened to be
    # loaded already. Each row now also lives under its street's key.
    import json, tempfile
    from pathlib import Path as P
    import src.combine_regions as cr
    assert cr._street_of("12 Frankton Road") == "Frankton Road"
    assert cr._street_of("1/23 Arrowtown-Lake Hayes Road") == "Arrowtown-Lake Hayes Road"
    assert cr._street_of("12A Main St") == "Main St"
    assert cr._street_of("12 A Main St") == "Main St"
    assert cr._street_of("Ōtāhuhu Lodge") == "Ōtāhuhu Lodge"
    assert cr._street_of("42") is None
    with tempfile.TemporaryDirectory() as t:
        t = P(t)
        (t / "out" / "r").mkdir(parents=True)
        rows = [["12 Frankton Road", 1, 2, 3], ["5 Gorge Road", 4, 5, 6]]
        (t / "out" / "r" / "addresses.json").write_text(json.dumps(rows))
        old = cr.ADDR_SHARD_AT
        cr.ADDR_SHARD_AT = 0
        try:
            cr._combine_addresses(["r"], t / "out", t)
        finally:
            cr.ADDR_SHARD_AT = old
        shard = lambda k: json.loads((t / "addresses" / f"{k}.json").read_text())
        assert shard("fr") == [rows[0]] and shard("12") == [rows[0]]
        assert shard("go") == [rows[1]] and shard("5g") == [rows[1]]


def test_address_index_holds_every_address_point():
    # The search index is every LINZ address point, not one title per
    # building: 10 Elspeth Street, Cromwell sits in no outline and was missing.
    import json, tempfile
    from pathlib import Path as P
    import src.combine_regions as cr
    from src.emit_region import _search_addresses
    with tempfile.TemporaryDirectory() as t:
        t = P(t)
        titles = [["12 Elspeth Street", 1.0, 2.0, 7]]
        assert _search_addresses(t, titles, {7}) == titles      # older region: titles
        (t / "address_points.json").write_text(json.dumps([
            ["12 Elspeth Street, Cromwell", 1.0, 2.0, 7],
            ["10 Elspeth Street, Cromwell", 1.1, 2.1, 0],
            ["9 Elspeth Street, Cromwell", 1.2, 2.2, 99]]))     # 99: not emitted here
        rows = _search_addresses(t, titles, {7})
        assert rows == [["10 Elspeth Street, Cromwell", 1.1, 2.1, 0],
                        ["12 Elspeth Street, Cromwell", 1.0, 2.0, 7],
                        ["9 Elspeth Street, Cromwell", 1.2, 2.2, 0]]
        # the same point in two overlapping regions: one row, the one with a building
        for r, bid in (("a", 0), ("b", 5)):
            (t / "out" / r).mkdir(parents=True)
            (t / "out" / r / "addresses.json").write_text(json.dumps(
                [["3 Ōtāhuhu Place, Cromwell", 1.0, 2.0, bid]]))
        old = cr.ADDR_SHARD_AT
        cr.ADDR_SHARD_AT = 0
        try:
            assert cr._combine_addresses(["a", "b"], t / "out", t)[0] == 1
        finally:
            cr.ADDR_SHARD_AT = old
        shard = lambda k: json.loads((t / "addresses" / f"{k}.json").read_text())
        assert shard("ōt") == shard("ot") == [["3 Ōtāhuhu Place, Cromwell", 1.0, 2.0, 5]]


def test_building_axis_follows_the_walls_not_the_bounding_box():
    """A stepped outline's minimum rectangle lies along the diagonal of the
    steps; racking and roof lines must follow the walls (8 Sydney Street:
    walls at 76 degrees, rectangle at 9, panels 21 degrees skew)."""
    from shapely.geometry import box
    from shapely import affinity
    from src.outline_axis import dominant_axis_deg, wall_families_deg, face_axis_deg, _dev
    from shapely.ops import unary_union
    from src.outline_axis import _mrr_long_side_deg
    # a diagonal band of stepped blocks, walls at 0 and 90, then turned 17
    stair = affinity.rotate(unary_union([box(3 * i, 3 * i, 3 * i + 6, 3 * i + 3) for i in range(7)]),
                            17, origin=(0, 0))
    assert _dev(_mrr_long_side_deg(stair), 17.0) > 20   # the box lies on the diagonal
    assert _dev(dominant_axis_deg(stair), 17.0) < 0.5
    assert _dev(dominant_axis_deg(affinity.rotate(box(0, 0, 20, 8), 33, origin=(0, 0))), 33.0) < 1e-6
    # a wing at 30 degrees is its own wall family, and its faces take it
    fp = box(0, 0, 20, 10).union(affinity.rotate(box(18, 2, 30, 8), 30, origin=(18, 5)))
    fams = wall_families_deg(fp)
    assert len(fams) == 2 and min(_dev(f, 30.0) for f in fams) < 0.5
    wing_face = affinity.rotate(box(21, 3, 28, 7), 30, origin=(18, 5))
    assert _dev(face_axis_deg(fp, wing_face), 30.0) < 0.5
    assert _dev(face_axis_deg(fp, box(2, 1, 15, 9)), 0.0) < 0.5


if __name__ == "__main__":
    sys.exit(_main())
