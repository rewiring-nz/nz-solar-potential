"""Immutable selected-set council candidate lifecycle."""

import json
from pathlib import Path
import shutil
import sys
import tempfile
import http.client
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_local_releases import emitted
from tools.artifact_common import ArtifactError
from tools.council_candidates import CORE_FILES, CouncilCandidateStore
from tools.build_markup_lines import build as build_markup
from tools.regional_staging import StagingStore
from tools.pipeline_webui.server import make_server
from tools.pipeline_webui import estimate as E
from test_pipeline_web_data import KEY, FakeLinz
from test_pipeline_web_jobs import _manager


def fixture_assemble(self, regions, partial, log):
    destination = partial / "site" / "data"
    destination.mkdir(parents=True, exist_ok=True)
    for name in CORE_FILES:
        (destination / name).write_text(json.dumps({"regions": regions}), encoding="utf-8")
    for name in ("terrain", "terrain_ground"):
        (destination / name).mkdir(parents=True, exist_ok=True)
        (destination / name / "meta.json").write_text("{}\n", encoding="utf-8")
    (destination / "markup_lines.geojson").write_text(
        '{"type":"FeatureCollection","features":[]}\n', encoding="utf-8")
    with log.open("a", encoding="utf-8") as output:
        output.write("fixture candidate assembly\n")


class CouncilCandidateTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.data = Path(self.temporary.name).resolve() / "data"
        self.staging = StagingStore(self.data)
        self.patcher = patch.object(CouncilCandidateStore, "_assemble", fixture_assemble)
        self.patcher.start()
        self.addCleanup(self.patcher.stop)
        self.store = CouncilCandidateStore(self.data, self.staging, frontend=ROOT)

    def build(self, region: str, building: str) -> None:
        emitted(self.data, region, building)

    def test_selection_is_frozen_and_preview_is_self_contained(self):
        self.build("a/c/b", "1")
        self.build("a/d/e", "2")
        manifest = self.store.create(
            ["a/c/b", "a/d/e"], target="local",
            selection_id="selection-1", job_id="job-1")
        identifier = manifest["candidate_id"]
        self.assertTrue(manifest["complete_selection"])
        self.assertEqual(manifest["councils"], ["a"])
        self.assertEqual(manifest["regions"], ["a/c/b", "a/d/e"])
        self.assertEqual(self.store.verify(identifier), manifest)

        shutil.rmtree(self.data / "out")
        shutil.rmtree(self.staging.root)
        self.assertEqual(self.store.verify(identifier), manifest)
        config = (self.store.path(identifier) / "site/site-config.js").read_text()
        self.assertIn('dataBase: "./"', config)
        self.assertIn(f'dataVersion: "{identifier}"', config)
        self.assertNotIn("terrainAvailable: false", config)

    def test_candidate_rejects_grid_cells_duplicates_and_overlapping_buildings(self):
        self.build("a/c/b", "1")
        with self.assertRaisesRegex(ArtifactError, "[Gg]rid"):
            self.store.create(["a/c/b/grid-0123456789abcdef"])
        with self.assertRaisesRegex(ArtifactError, "unique"):
            self.store.create(["a/c/b", "a/c/b"])

        self.build("a/d/e", "1")
        with self.assertRaisesRegex(ArtifactError, "overlap"):
            self.store.create(["a/c/b", "a/d/e"])

    def test_candidate_stages_every_selected_region(self):
        self.build("council/town/one", "1")
        self.build("council/town/two", "2")
        manifest = self.store.create(["council/town/one", "council/town/two"])
        self.assertEqual(
            set(self.staging.current()["regions"]),
            {"council/town/one", "council/town/two"},
        )
        self.assertEqual(
            {build["staging_id"] for build in manifest["region_builds"].values()},
            self.staging.current_ids(),
        )

    def test_changed_candidate_fails_verification(self):
        self.build("a/c/b", "1")
        identifier = self.store.create(["a/c/b"])["candidate_id"]
        (self.store.path(identifier) / "site" / "data" / "build_summary.json").write_text("{}")
        with self.assertRaisesRegex(ArtifactError, "integrity"):
            self.store.verify(identifier)

    def test_markup_overlay_keeps_only_selected_buildings(self):
        output = self.data / "markup.geojson"
        lines = {
            "1": {"lines": [{"kind": "ridge", "points": [[1250000, 5000000],
                                                           [1250010, 5000010]]}]},
            "2": {"lines": [{"kind": "valley", "points": [[1250020, 5000020],
                                                           [1250030, 5000030]]}]},
        }
        count = build_markup(lines, output, {"2"})
        features = json.loads(output.read_text())["features"]
        self.assertEqual(count, 1)
        self.assertEqual(features[0]["properties"]["building_id"], 2)

    def test_loopback_api_and_pinned_preview_are_available(self):
        with tempfile.TemporaryDirectory(dir=ROOT) as directory:
            jobs = _manager(Path(directory))
            estimates = E.EstimateStore(
                jobs.data, lambda region: {
                    "buildings": 1, "bbox": [168.6, -45.05, 168.61, -45.04],
                    "bbox_km2": 0.5,
                },
                disk_free=10**12,
                survey_fn=lambda bbox, region: {"name": "test", "elevation": "lidar"})
            from tools.pipeline_webui.server import App
            app = App(
                "candidate-token", data=jobs.data, root=ROOT,
                api_key_fn=lambda: KEY, http_get=FakeLinz(),
                estimates=estimates, jobs=jobs)
            server = make_server(app, 0, quiet=True)
            self.addCleanup(server.server_close)
            self.addCleanup(server.shutdown)
            import threading
            threading.Thread(target=server.serve_forever, daemon=True).start()
            emitted(jobs.data, "a/c/b", "1")
            manifest = app.artifacts.candidates.create(["a/c/b"])
            identifier = manifest["candidate_id"]

            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=30)
            headers = {"X-Pipeline-Token": "candidate-token"}
            connection.request("GET", "/api/candidates", headers=headers)
            response = connection.getresponse()
            body = json.loads(response.read())
            self.assertEqual(response.status, 200)
            self.assertEqual(body["candidates"][0]["candidate_id"], identifier)
            connection.close()

            connection = http.client.HTTPConnection(
                "127.0.0.1", server.server_address[1], timeout=30)
            prefix = f"/council-candidates/{identifier}/"
            connection.request("GET", prefix + "data/buildings.pmtiles",
                               headers={"Range": "bytes=0-6"})
            response = connection.getresponse()
            self.assertEqual(response.status, 206)
            self.assertEqual(response.read(), json.dumps({"regions": ["a/c/b"]}).encode()[:7])
            connection.close()


if __name__ == "__main__":
    unittest.main()
