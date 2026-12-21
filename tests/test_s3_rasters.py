"""Offline LERC dependency and strict mosaic checks."""

import base64
import json
import os
import shutil
import threading
import time
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import rasterio
from rasterio.warp import transform_bounds

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from src import s3_rasters
from src import fetch_dem_wide
from tools.pipeline import _preflight


@unittest.skipUnless(shutil.which("gdalbuildvrt") and shutil.which("gdal_translate"),
                     "GDAL CLI tools not installed")
class WideDemTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name).resolve()
        self.tiles = self.root / "dem8m_tiles"
        self.tiles.mkdir()
        self.region = "fixture/town/middle"
        self.directory = self.root / "regions" / self.region
        self.directory.mkdir(parents=True)
        self.index = {}
        self.sources = {}
        for name, x in (("left", 1567000), ("middle", 1567128), ("right", 1567256)):
            source = self.root / f"{name}.tiff"
            with rasterio.open(source, "w", driver="GTiff", count=1, width=8, height=8,
                               dtype="float32", crs=2193, nodata=-9999,
                               transform=rasterio.transform.from_origin(x, 5184000, 8, 8)) as ds:
                ds.write(np.full((8, 8), 30, dtype="float32"), 1)
                bounds = transform_bounds(ds.crs, 4326, *ds.bounds)
            self.index[name] = (bounds, f"https://example.test/{name}.tiff")
            self.sources[name] = source
        from shapely.geometry import box
        bounds = self.index["middle"][0]
        w, s, e, n = bounds
        self.bbox = [(3*w+e)/4, (3*s+n)/4, (w+3*e)/4, (s+3*n)/4]
        self.geometry = box(*self.bbox)
        (self.directory / "locality.json").write_text(json.dumps({
            "bbox": self.bbox, "acquisition_footprints": [self.bbox]}))
        self.vrt = self.root / "dem_wide_mosaic.vrt"
        for name in ("left", "right"):
            shutil.copyfile(self.sources[name], self.tiles / f"{name}.tiff")
        s3_rasters._build_vrt([str(self.tiles / f"{name}.tiff") for name in ("left", "right")],
                             self.vrt)
        (self.root / "dem_wide_mosaic.tif").symlink_to(self.vrt.name)

    def acquire(self):
        with patch.object(s3_rasters, "tile_index", return_value=self.index), \
             patch.object(fetch_dem_wide, "wide_dem_area_wgs84", return_value=self.geometry), \
             patch.dict(os.environ, {"SOLAR_DEM_WIDE_SOURCE": "s3"}):
            return fetch_dem_wide.ensure_dem_wide(None, self.root, [self.region])

    def download(self, url, destination):
        name = url.rsplit("/", 1)[-1].split(".")[0]
        shutil.copyfile(self.sources[name], destination)

    def test_gap_fetches_missing_tile_and_retains_existing_regions(self):
        previous = self.vrt.read_bytes()
        with self.assertRaisesRegex(ValueError, "no valid ground"):
            fetch_dem_wide.validate_dem_observers(self.vrt, [self.region], self.root)
        with rasterio.open(self.vrt) as old_reader, \
             patch("src.s3_rasters.urllib.request.urlretrieve", side_effect=self.download) as download:
            self.acquire()
            self.assertEqual(float(next(old_reader.sample([(1567032, 5183968)]))[0]), 30)
            self.assertTrue(np.ma.getmaskarray(
                next(old_reader.sample([(1567160, 5183968)], masked=True))).any())
        self.assertEqual(download.call_count, 1)
        self.assertNotEqual(self.vrt.read_bytes(), previous)
        self.assertFalse(fetch_dem_wide.mosaic_covers(self.vrt, self.bbox))
        fetch_dem_wide.validate_dem_observers(self.vrt, [self.region], self.root)
        with rasterio.open(self.vrt) as ds:
            samples = list(ds.sample([(1567032, 5183968), (1567160, 5183968),
                                     (1567288, 5183968)], masked=True))
        self.assertTrue(all(float(s[0]) == 30 for s in samples))

    def test_warm_cache_does_not_download_or_rewrite_vrt(self):
        with patch("src.s3_rasters.urllib.request.urlretrieve", side_effect=self.download):
            self.acquire()
        before = (self.vrt.read_bytes(), self.vrt.stat().st_mtime_ns)
        with patch("src.s3_rasters.urllib.request.urlretrieve") as download, \
             patch.object(s3_rasters, "_build_vrt") as build:
            self.acquire()
        download.assert_not_called()
        build.assert_not_called()
        self.assertEqual((self.vrt.read_bytes(), self.vrt.stat().st_mtime_ns), before)

    def test_corrupt_cached_tile_is_repaired(self):
        with patch("src.s3_rasters.urllib.request.urlretrieve", side_effect=self.download):
            self.acquire()
        previous_time = self.vrt.stat().st_mtime_ns
        (self.tiles / "middle.tiff").write_bytes(b"broken")
        with patch("src.s3_rasters.urllib.request.urlretrieve", side_effect=self.download) as download:
            self.acquire()
        self.assertEqual(download.call_count, 1)
        fetch_dem_wide.validate_dem_tile(self.tiles / "middle.tiff")
        self.assertGreater(self.vrt.stat().st_mtime_ns, previous_time)

    def test_source_box_allows_curved_edges_but_rejects_wrong_tile(self):
        path = self.root / "BW25.tiff"
        with rasterio.open(path, "w", driver="GTiff", count=1, width=3000, height=4500,
                           dtype="float32", crs=2193, tiled=True, SPARSE_OK=True,
                           transform=rasterio.transform.from_origin(1588000, 5226000, 8, 8)):
            pass
        # Public BW25 STAC bbox: its southern edge omits the curve's midpoint.
        bbox = [172.8517065, -43.4428039, 173.1482935, -43.1186376]
        fetch_dem_wide.validate_dem_tile(path, bbox)
        with self.assertRaisesRegex(ValueError, "source footprint"):
            fetch_dem_wide.validate_dem_tile(self.sources["middle"], bbox)

    def test_failed_download_preserves_mosaic_and_cleans_partial(self):
        before = self.vrt.read_bytes()
        def bad_download(url, destination):
            Path(destination).write_bytes(b"invalid download")
        with patch("src.s3_rasters.urllib.request.urlretrieve", side_effect=bad_download):
            with self.assertRaises(ValueError):
                self.acquire()
        self.assertEqual(self.vrt.read_bytes(), before)
        self.assertFalse((self.tiles / "middle.tiff").exists())
        self.assertFalse(list(self.tiles.glob("*.part")))

    def test_nodata_observer_blocks_publication_and_preflight(self):
        with rasterio.open(self.sources["middle"], "r+") as ds:
            ds.write(np.full((8, 8), -9999, dtype="float32"), 1)
        before = self.vrt.read_bytes()
        with patch("src.s3_rasters.urllib.request.urlretrieve", side_effect=self.download):
            with self.assertRaisesRegex(ValueError, "no valid ground"):
                self.acquire()
        self.assertEqual(self.vrt.read_bytes(), before)
        from src import preflight
        with patch.object(preflight, "DATA_DIR", self.root), \
             patch.dict(preflight.REQUIRED, {"fixture_dem": {"root": ["dem_wide_mosaic.tif"]}}):
            with self.assertRaises(preflight.PreflightError):
                preflight.preflight("fixture_dem", self.region)

    def test_coastal_building_centroid_can_use_nearby_valid_dem_ground(self):
        with patch("src.s3_rasters.urllib.request.urlretrieve", side_effect=self.download):
            self.acquire()
        self.assertIsNone(fetch_dem_wide.validate_dem_observers(
            self.vrt, [self.region], self.root))
        with rasterio.open(self.tiles / "left.tiff", "r+") as ds:
            row, col = 0, 0
            band = np.full((ds.height, ds.width), 30.0, dtype="float32")
            band[row, col] = -9999
            ds.write(band, 1)
            x, y = ds.xy(row, col)
        building = {
            "type": "FeatureCollection",
            "features": [{
                "type": "Feature",
                "properties": {"building_id": 1},
                "geometry": {
                    "type": "Polygon",
                    "coordinates": [[
                        [x - 1, y - 1], [x + 1, y - 1], [x + 1, y + 1],
                        [x - 1, y + 1], [x - 1, y - 1],
                    ]],
                },
            }],
            "crs": {"type": "name", "properties": {"name": "EPSG:2193"}},
        }
        (self.directory / "building_outlines.geojson").write_text(json.dumps(building))
        fetch_dem_wide.validate_dem_observers(self.vrt, [self.region], self.root)
        with rasterio.open(self.tiles / "left.tiff", "r+") as ds:
            band = np.full((ds.height, ds.width), 30.0, dtype="float32")
            band[:, :] = -9999
            ds.write(band, 1)
        with self.assertRaisesRegex(ValueError, "within 24 m"):
            fetch_dem_wide.validate_dem_observers(self.vrt, [self.region], self.root)

    def test_task_origin_takes_precedence_over_locality_origin(self):
        (self.directory / "task.json").write_text(json.dumps({
            "bbox": self.index["left"][0]}))
        fetch_dem_wide.validate_dem_observers(self.vrt, [self.region], self.root)

    def test_legacy_mosaic_stays_available_until_atomic_link_switch(self):
        tif = self.root / "dem_wide_mosaic.tif"
        tif.unlink()
        shutil.copyfile(self.sources["left"], tif)
        previous = tif.read_bytes()
        replace = os.replace
        def checked_replace(source, target):
            if Path(target) == tif:
                self.assertEqual(tif.read_bytes(), previous)
                self.assertFalse(tif.is_symlink())
            return replace(source, target)
        with patch("src.s3_rasters.urllib.request.urlretrieve", side_effect=self.download), \
             patch("os.replace", side_effect=checked_replace):
            self.acquire()
        self.assertTrue(tif.is_symlink())
        self.assertEqual((self.root / "dem_wide_mosaic.layer51768.tif").read_bytes(), previous)


class RasterSupportTests(unittest.TestCase):
    def test_fixture_decodes_exact_values(self):
        with rasterio.io.MemoryFile(base64.b64decode(s3_rasters._LERC_PROBE)) as memory:
            with memory.open() as source:
                self.assertEqual(source.read(1).tolist(), [[1, 2], [3, 4]])
                self.assertEqual(source.crs.to_epsg(), 2193)

    def test_tile_index_coalesces_concurrent_downloads(self):
        with tempfile.TemporaryDirectory() as directory, \
             patch.object(s3_rasters, "INDEX_DIR", Path(directory)):
            calls = []

            def fetch(url):
                calls.append(url)
                time.sleep(0.05)
                return {"tile": ([1, 2, 3, 4], "https://example.test/tile.tif")}

            results = []
            with patch.object(s3_rasters, "_fetch_tile_index", side_effect=fetch):
                threads = [threading.Thread(
                    target=lambda: results.append(s3_rasters.tile_index("https://example.test/collection/")))
                           for _ in range(4)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join()
            self.assertEqual(len(calls), 1)
            self.assertEqual(len(results), 4)

    def test_missing_tools_explain_native_dependencies(self):
        with patch("src.s3_rasters.shutil.which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "Missing GDAL commands.*requirements.txt"):
                s3_rasters.require_raster_support()

    def test_decode_failure_explains_native_install_and_does_not_download(self):
        with patch("src.s3_rasters.shutil.which", return_value="/bin/gdal"), \
             patch("src.s3_rasters.subprocess.run", return_value=subprocess.CompletedProcess(
                 [], 1, "", "missing codec LERC")), \
             patch("src.s3_rasters.tile_index") as index:
            with self.assertRaisesRegex(RuntimeError, "No available GDAL TIFF reader"):
                s3_rasters.require_raster_support()
            index.assert_not_called()

    def test_auto_falls_back_to_libertiff_without_environment_override(self):
        def decode(cmd, **kwargs):
            if "GTiff" in kwargs["env"].get("GDAL_SKIP", "").split():
                Path(cmd[-1]).write_text("1 2\n3 4\n")
                return subprocess.CompletedProcess(cmd, 0, "", "")
            return subprocess.CompletedProcess(cmd, 1, "", "GTiff lacks LERC")

        with patch.dict(os.environ, {}, clear=True), \
             patch("src.s3_rasters.shutil.which", return_value="/bin/gdal"), \
             patch("src.s3_rasters.subprocess.run", side_effect=decode):
            self.assertEqual(s3_rasters.require_raster_support(), "LIBERTIFF")

    def test_invalid_reader_is_rejected(self):
        with patch.dict(os.environ, {"SOLAR_TIFF_READER": "invalid"}):
            with self.assertRaisesRegex(RuntimeError, "must be auto, GTiff, or LIBERTIFF"):
                s3_rasters.require_raster_support()

    def test_reader_setting_is_scoped_and_preserves_environment(self):
        with patch.dict(os.environ, {"SOLAR_TIFF_READER": "LIBERTIFF",
                                     "GDAL_SKIP": "HDF5", "PATH": "/custom/bin"}):
            env = s3_rasters._reader_env("LIBERTIFF")
            self.assertEqual(env["GDAL_SKIP"], "HDF5 GTiff")
            self.assertEqual(env["PATH"], "/custom/bin")
            self.assertEqual(os.environ["GDAL_SKIP"], "HDF5")

    def test_pipeline_reports_decode_failure_before_credentials(self):
        with patch("tools.pipeline.subprocess.run", return_value=subprocess.CompletedProcess(
                [], 1, "", "No available GDAL TIFF reader can decode LERC")), \
             patch("tools.pipeline._key_available") as key:
            ok, details, _ = _preflight("pilot", Path(sys.executable))
            self.assertFalse(ok)
            self.assertIn("No available GDAL TIFF reader", details)
            key.assert_not_called()

    def test_pipeline_rejects_bad_raster_approval_before_preflight_work(self):
        from src.raster_plan_handoff import plan_digest

        region = "queenstown-lakes-district/queenstown/frankton"
        mapped = {"regions": [{"region": region, "inputs": [
            {"role": "dsm", "state": "mapped", "layer_id": 101}]}],
            "batch": {"inputs": [{"region": region, "role": "dsm", "layer_id": 101,
                                  "source": {"collection_url": "https://example.test"}}],
                      "export_fallbacks": [], "assets": [],
                      "footprints_without_intersecting_assets": [],
                      "footprint_bbox_coverage": []}}
        cases = [
            ({"regions": [{"region": region, "inputs": []}], "batch": None},
             "0" * 64, "plan changed"),
            ({"regions": [{"region": region, "inputs": [
                {"role": "dsm", "state": "exports_fallback", "layer_id": 101}]}],
              "batch": None}, None, "batch is missing selected inputs"),
            (mapped, None, "Mapped raster plans cannot be executed"),
        ]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "job.json"
            for plan, digest, error in cases:
                path.write_text(json.dumps({"raster_plan": plan}))
                with self.subTest(error=error), \
                        patch.dict(os.environ, {"SOLAR_RASTER_PLAN_JOB": str(path),
                                   "SOLAR_RASTER_PLAN_SHA256": digest or plan_digest(plan)}), \
                        patch("tools.pipeline.subprocess.run") as run, \
                        patch("tools.pipeline._key_available") as key:
                    ok, details, _ = _preflight(region, Path(sys.executable))
                    self.assertFalse(ok)
                    self.assertIn(error, details)
                    run.assert_not_called()
                    key.assert_not_called()

    def test_pipeline_preflight_accepts_approved_and_unplanned_locality(self):
        from src.raster_plan_handoff import plan_digest

        region = "queenstown-lakes-district/queenstown/frankton"
        plan = {"regions": [{"region": region, "inputs": []}], "batch": None}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "job.json"
            path.write_text(json.dumps({"raster_plan": plan}))
            area_dir = root / "regions" / region
            area_dir.mkdir(parents=True)
            (area_dir / "locality.json").write_text(json.dumps({"bbox": [168, -45, 169, -44]}))
            for env in ({}, {"SOLAR_RASTER_PLAN_JOB": str(path),
                             "SOLAR_RASTER_PLAN_SHA256": plan_digest(plan)}):
                with self.subTest(approved=bool(env)), \
                        patch.dict(os.environ, env, clear=True), \
                        patch("tools.pipeline.DATA", root), \
                        patch("tools.pipeline._key_available", return_value=True), \
                        patch("tools.pipeline.shutil.which", return_value="/tool"), \
                        patch("tools.pipeline.subprocess.run",
                              return_value=subprocess.CompletedProcess([], 0, "GTiff", "")) as run, \
                        patch("src.surveys.survey_for", return_value={"name": "fixture",
                              "elevation": "synthetic"}):
                    ok, details, _ = _preflight(region, Path(sys.executable))
                    self.assertTrue(ok, details)
                    self.assertEqual(len(run.call_args_list), 3)
                    self.assertEqual(run.call_args_list[-1].args[0][1:],
                                     ["src/localities.py", "prepare", region])

    def test_pipeline_rejects_incomplete_approval_environment(self):
        for env in ({"SOLAR_RASTER_PLAN_JOB": "/job.json"},
                    {"SOLAR_RASTER_PLAN_SHA256": "0" * 64}):
            with self.subTest(env=env), patch.dict(os.environ, env, clear=True), \
                    patch("tools.pipeline.subprocess.run") as run:
                ok, details, _ = _preflight("pilot", Path(sys.executable))
                self.assertFalse(ok)
                self.assertIn("path and digest must both be supplied", details)
                run.assert_not_called()

    def test_successful_cli_probe_also_checks_python_decoder(self):
        def decode(cmd, **kwargs):
            Path(cmd[-1]).write_text("1 2\n3 4\n")
            return subprocess.CompletedProcess(cmd, 0, "", "")

        with patch("src.s3_rasters.shutil.which", return_value="/bin/gdal"), \
             patch("src.s3_rasters.subprocess.run", side_effect=decode), \
             patch("rasterio.open", side_effect=rasterio.errors.RasterioIOError("missing codec")):
            with self.assertRaisesRegex(RuntimeError, "selected Python's Rasterio"):
                s3_rasters.require_raster_support()

    def test_cli_success_without_pixels_is_rejected(self):
        with patch("src.s3_rasters.shutil.which", return_value="/bin/gdal"), \
             patch("src.s3_rasters.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, "", "")):
            with self.assertRaisesRegex(RuntimeError, "No available GDAL TIFF reader"):
                s3_rasters.require_raster_support()

    def test_failed_build_preserves_previous_vrt(self):
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "terrain.vrt"
            target.write_text("previous valid mosaic")
            with patch("src.s3_rasters.subprocess.run",
                       side_effect=subprocess.CalledProcessError(1, ["gdalbuildvrt"])) as run:
                with self.assertRaises(subprocess.CalledProcessError):
                    s3_rasters._build_vrt(["missing.tif"], target, "LIBERTIFF")
            self.assertIn("-strict", run.call_args.args[0])
            self.assertEqual(target.read_text(), "previous valid mosaic")
            self.assertEqual(list(Path(directory).iterdir()), [target])

    @unittest.skipUnless(shutil.which("gdalbuildvrt") and shutil.which("gdal_translate"),
                         "GDAL CLI tools not installed")
    def test_alternative_crop_matches_cli_grid(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory).resolve()
            source = directory / "source.tif"
            with rasterio.open(
                    source, "w", driver="GTiff", count=1, width=8, height=8,
                    dtype="float32", crs="EPSG:2193",
                    transform=rasterio.transform.from_origin(1200000, 5000000, 8, 8),
                    compress="deflate") as dataset:
                dataset.write(np.arange(64, dtype="float32").reshape(8, 8), 1)
            bounds = (1200001, 4999950, 1200050, 4999999)
            for resolution in (None, 16):
                with self.subTest(resolution=resolution):
                    expected = directory / "expected.tif"
                    actual = directory / "actual.tif"
                    cmd = ["gdal_translate", "-q", "-projwin", str(bounds[0]), str(bounds[3]),
                           str(bounds[2]), str(bounds[1])]
                    if resolution:
                        cmd += ["-tr", str(resolution), str(resolution), "-r", "average"]
                    subprocess.run([*cmd, str(source), str(expected)], check=True)
                    s3_rasters._rasterio_crop(source, actual, bounds, resolution, "average")
                    with rasterio.open(actual) as a, rasterio.open(expected) as e:
                        self.assertEqual(a.shape, e.shape)
                        self.assertEqual(a.transform, e.transform)
                        np.testing.assert_allclose(a.read(), e.read(), atol=1e-5)

    @unittest.skipUnless(shutil.which("gdalbuildvrt") and shutil.which("gdal_translate"),
                         "GDAL CLI tools not installed")
    def test_real_libertiff_probe_mosaic_and_crop(self):
        drivers = subprocess.run(["gdal_translate", "--formats"],
                                 capture_output=True, text=True, check=True).stdout
        if "LIBERTIFF" not in drivers:
            self.skipTest("LIBERTIFF requires GDAL >=3.11")
        with patch.dict(os.environ, {"SOLAR_TIFF_READER": "auto"}):
            reader = s3_rasters.require_raster_support()
            self.assertIn(reader, ("GTiff", "LIBERTIFF"))
            with tempfile.TemporaryDirectory() as directory:
                directory = Path(directory).resolve()
                tile = directory / "input.tif"
                tile.write_bytes(base64.b64decode(s3_rasters._LERC_PROBE))
                vrt = directory / "terrain.vrt"
                s3_rasters._build_vrt([str(tile)], vrt, reader)
                output = directory / "cropped.tif"
                with rasterio.open(tile) as source:
                    bounds = source.bounds
                s3_rasters._rasterio_crop(vrt, output, bounds, None, "average")
                with rasterio.open(output) as result:
                    np.testing.assert_array_equal(result.read(1), [[1, 2], [3, 4]])
                    self.assertEqual(result.crs.to_epsg(), 2193)
                s3_rasters._rasterio_crop(vrt, output, bounds, 16, "average")
                with rasterio.open(output) as result:
                    self.assertEqual(result.shape, (1, 1))
                    self.assertAlmostEqual(result.read(1)[0, 0], 2.5)
                build_vrt = s3_rasters._build_vrt
                with patch("src.s3_rasters.tiles_touching", return_value=["offline-tile"]), \
                     patch("src.s3_rasters._nztm_bounds", return_value=tuple(bounds)), \
                     patch("src.s3_rasters._build_vrt",
                           side_effect=lambda paths, target, reader=None:
                           build_vrt([str(tile)], target, reader)):
                    fetched = directory / "fetched.tif"
                    s3_rasters.fetch("offline-collection", [], fetched)
                    with rasterio.open(fetched) as result:
                        np.testing.assert_array_equal(result.read(1), [[1, 2], [3, 4]])
                    self.assertFalse(fetched.with_suffix(".src.vrt").exists())
                previous = vrt.read_bytes()
                with self.assertRaises(subprocess.CalledProcessError):
                    s3_rasters._build_vrt([str(tile), str(directory / "missing.tif")], vrt)
                self.assertEqual(vrt.read_bytes(), previous)


class FootprintWithoutTile(unittest.TestCase):
    def test_footprint_without_tile_is_left_out(self):
        """One footprint past the collection's edge does not cost the region its raster."""
        from src import fetch_regions

        def fake_fetch(source, footprint, out, res=None):
            if footprint == "outside":
                raise s3_rasters.NoTile("no tile")
            out.write_bytes(b"x")
            return out

        merged = []
        with tempfile.TemporaryDirectory() as d, \
                patch.object(s3_rasters, "fetch", fake_fetch), \
                patch.object(fetch_regions, "_merge_footprints",
                             lambda parts, dest: merged.extend(p.name for p in parts)):
            out = Path(d) / "karori" / "imagery_mosaic.tif"
            out.parent.mkdir()
            fetch_regions.fetch_s3_footprints(["a", "outside", "b"], "https://x.amazonaws.com/c/", out)
            self.assertEqual(merged, ["part0000.tif", "part0002.tif"])
            with self.assertRaises(s3_rasters.NoTile):
                fetch_regions.fetch_s3_footprints(["outside"], "https://x.amazonaws.com/c/",
                                                  out.with_name("dsm_mosaic.tif"))


if __name__ == "__main__":
    unittest.main()