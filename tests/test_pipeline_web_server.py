"""Pipeline web panel: HTTP API end to end on a loopback port.

Run: .venv/bin/python tests/test_pipeline_web_server.py
"""

import http.client
import contextlib
import io
import json
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_pipeline_web_data import KEY, FakeLinz
from test_cloud_staging import FakeGcloud
from test_pipeline_web_jobs import _manager
from test_local_releases import emitted
from tools.pipeline_webui import estimate as E
from tools.pipeline_webui import region_status as RS
from tools.pipeline_webui.server import App, make_server, port_in_use_message
from tools.pipeline_webui import server as web_server

TOKEN = "test-token-abc"


class Client:
    def __init__(self, port):
        self.port = port

    def request(self, method, path, body=None, token=TOKEN, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = dict(headers or {})
        if token:
            h["X-Pipeline-Token"] = token
        payload = None
        if body is not None:
            payload = json.dumps(body).encode()
            h.setdefault("Content-Type", "application/json")
        conn.request(method, path, body=payload, headers=h)
        res = conn.getresponse()
        raw = res.read()
        conn.close()
        try:
            return res.status, json.loads(raw)
        except ValueError:
            return res.status, raw


def _serve(tmp: Path):
    jobs = _manager(tmp)
    lookup = lambda region: {"buildings": 5, "bbox": [168.6, -45.05, 168.61, -45.04], "bbox_km2": 0.5}
    estimates = E.EstimateStore(jobs.data, lookup, disk_free=10**12,
                                survey_fn=lambda bbox, region: {"name": "t", "elevation": "lidar"})
    app = App(TOKEN, data=jobs.data, root=ROOT, api_key_fn=lambda: KEY, http_get=FakeLinz(),
              estimates=estimates, jobs=jobs)
    server = make_server(app, 0, quiet=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, Client(server.server_address[1])


def test_api_end_to_end():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        try:
            status, health = c.request("GET", "/api/health", token=None)
            assert status == 200 and health["ok"] and health["linz_key"] is True
            assert c.request("GET", "/api/regions", token=None)[0] == 403
            assert c.request("GET", "/api/regions", token="wrong")[0] == 403
            status, fc = c.request("GET", "/api/regions")
            assert status == 200 and fc["type"] == "FeatureCollection"
            assert c.request("GET", "/api/layers", token=None)[0] == 403
            assert c.request("POST", "/api/dsm-view", {"bbox": [168, -45, 169, -44]}, token=None)[0] == 403
            assert c.request("POST", "/api/dsm-view", {"bbox": [168, -45, 169, -44]},
                             headers={"Origin": "http://evil.example"})[0] == 403
            assert c.request("POST", "/api/dsm-view", {"bbox": [1, 2, 1, 3]})[0] == 400
            with patch("tools.pipeline_webui.geo_worker.run", return_value={"assets": [], "total": 0}):
                status, started_view = c.request("POST", "/api/dsm-view", {"bbox": [168, -45, 169, -44]})
                assert status == 202
                for _ in range(100):
                    _, result = c.request("GET", "/api/dsm-view/" + started_view["estimate_id"])
                    if result["status"] != "pending":
                        break
                    time.sleep(.01)
                assert result["status"] == "ready" and result["kind"] == "dsm-view"
                assert c.request("GET", "/api/dsm-view/" + started_view["estimate_id"], token=None)[0] == 403
                assert c.request("POST", "/api/jobs", {"estimate_id": started_view["estimate_id"],
                                                        "target": "local"})[0] == 404
            status, layers = c.request("GET", "/api/layers?source=local")
            assert status == 200 and layers["version"] == 1
            assert layers["availability"] == {"source": "local", "local_cache": True}
            status, unavailable = c.request("GET", "/api/layers?source=developer")
            assert status == 200
            assert unavailable["layers"]
            assert all(layer["representation"] == "metadata"
                       and not layer["defaultVisible"]
                       for layer in unavailable["layers"])
            assert unavailable["availability"] == {"source": "developer", "local_cache": False}
            assert "unavailable" in unavailable["warnings"][0]
            from tools.pipeline_webui import remote_source_catalog as RSC
            snapshot = RSC.snapshot({"version": 1, "layers": [{
                "id": "test", "label": "Remote DSM", "group": "source",
                "representation": "footprint",
                "data": {"type": "FeatureCollection", "features": []},
            }]})
            RSC.save(server.app.data, snapshot)
            code, remote = c.request("GET", "/api/layers?source=developer")
            assert code == 200 and remote == snapshot
            assert "not a live VM inventory" in remote["warnings"][0]
            RSC.path(server.app.data).write_text("invalid")
            code, broken = c.request("GET", "/api/layers?source=developer")
            assert code == 200 and any("Cannot read saved" in warning for warning in broken["warnings"])
            assert c.request("GET", "/api/layers?source=remote")[0] == 400
            status, loc = c.request("GET", "/api/localities?bbox=168.6,-45.1,168.7,-45.0")
            assert status == 200 and len(loc["features"]) == 2
            assert KEY not in json.dumps(loc)
            assert c.request("GET", "/api/localities?bbox=160,-46,170,-40")[0] == 413
            status, found = c.request("GET", "/api/localities/search?q=Frank")
            assert status == 200 and found["results"]
            status, feature = c.request("GET", "/api/localities/feature?region=queenstown-lakes-district%2Fqueenstown%2Ffrankton-1001")
            assert status == 200 and feature["properties"]["region_id"].endswith("/frankton-1001")
            assert feature["geometry"]["type"] in ("Polygon", "MultiPolygon")
            assert c.request("GET", "/api/localities/feature?region=pilot")[0] == 404
            assert c.request("GET", "/api/nope")[0] == 404

            region = "queenstown-lakes-district/queenstown/frankton"
            assert c.request("POST", "/api/estimate", {"regions": [region]},
                             headers={"Content-Type": "text/plain"})[0] == 415
            assert c.request("POST", "/api/estimate", {"regions": [region]},
                             headers={"Origin": "http://evil.example"})[0] == 403
            assert c.request("POST", "/api/estimate", {"regions": [region]}, token=None)[0] == 403
            status, started = c.request("POST", "/api/estimate", {
                "regions": [region], "include_imagery": False, "paid_referee": False},
                                        headers={"Origin": f"http://127.0.0.1:{c.port}"})
            assert status == 202
            for _ in range(100):
                status, est = c.request("GET", f"/api/estimate/{started['estimate_id']}")
                if est["status"] != "pending":
                    break
                time.sleep(0.05)
            assert est["status"] == "ready" and est["totals"]["buildings"] == 5, est
            assert est["options"] == {"include_imagery": False, "paid_referee": False,
                                      "existing_raster_policy": "reuse_valid"}
            preview_body = {"estimate_ids": [est["estimate_id"]]}
            assert c.request("POST", "/api/raster-preview", preview_body, token=None)[0] == 403
            assert c.request("POST", "/api/raster-preview", preview_body,
                             headers={"Origin": "http://evil.example"})[0] == 403
            with patch("tools.pipeline_webui.geo_worker.run", return_value={"assets": []}):
                status, started_preview = c.request("POST", "/api/raster-preview", preview_body)
                assert status == 202
                for _ in range(100):
                    _, preview = c.request("GET", "/api/estimate/" + started_preview["estimate_id"])
                    if preview["status"] != "pending":
                        break
                    time.sleep(0.01)
                assert preview["status"] == "ready"
                assert c.request("GET", "/api/estimate/" + started_preview["estimate_id"], token=None)[0] == 403
            assert c.request("POST", "/api/imagery-preview", preview_body, token=None)[0] == 403
            with patch("tools.pipeline_webui.geo_worker.run", return_value={"regions": []}):
                status, started_imagery = c.request("POST", "/api/imagery-preview", preview_body)
                assert status == 202
                for _ in range(100):
                    _, preview = c.request("GET", "/api/estimate/" + started_imagery["estimate_id"])
                    if preview["status"] != "pending":
                        break
                    time.sleep(0.01)
                assert preview["status"] == "ready" and preview["kind"] == "imagery-preview"
                assert c.request("POST", "/api/jobs", {"estimate_id": started_imagery["estimate_id"],
                                                       "target": "local"})[0] == 409

            body = {"estimate_id": est["estimate_id"],
                    "include_imagery": est["options"]["include_imagery"],
                    "paid_referee": est["options"]["paid_referee"],
                    "target": est["target"]}
            assert c.request("POST", "/api/jobs", {
                **body, "include_imagery": True})[0] == 409, "source choices are pinned to estimate"
            assert c.request("POST", "/api/jobs", {**body, "workers": 0})[0] == 400
            status, job = c.request("POST", "/api/jobs", {**body, "workers": 2})
            assert status == 202, job

            conn = http.client.HTTPConnection("127.0.0.1", c.port, timeout=30)
            conn.request("GET", f"/api/jobs/{job['job_id']}/stream?token={TOKEN}")
            res = conn.getresponse()
            assert res.status == 200 and res.getheader("Content-Type") == "text/event-stream"
            events = res.read().decode()
            conn.close()
            assert "event: log" in events and "event: end" in events and "built " + region in events
            summaries = [json.loads(block.split("data: ", 1)[1])
                         for block in events.split("\n\n") if block.startswith("event: status\n")]
            assert summaries and all("progress_known" in s and "elapsed_s" in s
                                     and "current_stage" in s and "last_activity_at" in s
                                     for s in summaries)
            status, view = c.request("GET", f"/api/jobs/{job['job_id']}")
            assert view["workers"] == 2
            assert view["status"] == "succeeded", view
            assert view["include_imagery"] is False
            status, queue = c.request("GET", "/api/queue")
            assert status == 200
            assert queue["lanes"]["local"]["recent"][0]["job_id"] == job["job_id"]
            status, log = c.request("GET", f"/api/jobs/{job['job_id']}/log?offset=0")
            assert status == 200 and log["eof"]
            assert "confirm" not in view.get("approved", {})
            status, listing = c.request("GET", "/api/jobs")
            assert listing["jobs"][0]["job_id"] == job["job_id"]
            assert c.request("POST", f"/api/jobs/{job['job_id']}/cancel", {})[0] == 409
        finally:
            server.shutdown()
            server.server_close()


def test_static_files_keep_pipeline_serve_rules():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        try:
            status, body = c.request("GET", "/build-maps.html", token=None)
            assert status == 200 and b"pipeline_ui.js" in body and b"pipeline_progress.js" in body
            assert b"pipeline_raster_preview.js" in body
            assert b"<title>Build data</title>" in body
            assert b'id="stage-build"' in body and b'id="stage-queue"' in body and b'id="stage-jobs"' in body
            queue_start = body.index(b'id="stage-queue"')
            jobs_start = body.index(b'id="stage-jobs"')
            build_start = body.index(b'id="build-dialog"')
            assert queue_start < build_start < jobs_start
            assert b'<details class="qrow build-plan" id="build-dialog" hidden>' in body
            assert b'<dialog id="build-dialog"' not in body
            assert b'id="map-action-status"' in body
            assert b'data-tab="regions"' not in body and b'id="region-list"' not in body
            status, progress = c.request("GET", "/pipeline_progress.js", token=None)
            assert status == 200 and b"data-map-region" in progress and b"matchingJobsForRegion" in progress
            status, raster_preview = c.request("GET", "/pipeline_raster_preview.js", token=None)
            assert status == 200 and b"renderAssetList" in raster_preview
            status, ui = c.request("GET", "/pipeline_ui.js", token=None)
            assert status == 200 and ui.count(b"renderAreaTitles(") >= 1
            assert b'$("build-dialog").showModal()' not in ui
            assert b'$("build-dialog").addEventListener("toggle", syncBuildLayout)' in ui
            assert b'dataset-plan-mock.html' not in ui
            assert b'openBuild([...selected], { plan: true })' in ui
            assert b'openBuild([...selected], { autoQueue: true })' in ui
            assert b'async function queueBuild()' in ui
            assert b'$("job-list").querySelectorAll("[data-map-region]")' in ui
            assert c.request("GET", "/.env", token=None)[0] == 404
            assert c.request("GET", "/api/health", token=None, headers={"Host": "evil.example"})[0] == 404
            assert c.request("POST", "/build-maps.html", {}, token=None)[0] == 405
            status, _ = c.request("GET", "/build-maps.html", token=None, headers={"Range": "bytes=0-9"})
            assert status == 206
            for path in ("/build-maps.html", "/pipeline_ui.js"):
                conn = http.client.HTTPConnection("127.0.0.1", c.port, timeout=30)
                conn.request("GET", path)
                res = conn.getresponse()
                res.read()
                conn.close()
                assert res.getheader("Cache-Control") == "no-cache", path
        finally:
            server.shutdown()
            server.server_close()


def test_port_in_use_message_says_how_to_stop_an_old_panel():
    busy = OSError(48, "Address already in use")
    panel = port_in_use_message(8766, busy, lambda port: (4242, "python tools/pipeline_web.py"))
    assert "earlier pipeline panel" in panel and "kill 4242" in panel and "--port 8767" in panel
    other = port_in_use_message(8766, busy, lambda port: (77, "/usr/bin/some-server"))
    assert "kill" not in other and "/usr/bin/some-server" in other
    unknown = port_in_use_message(8766, busy, lambda port: None)
    assert "--port 8767" in unknown and "kill" not in unknown


def test_launcher_page_selection():
    class FakeServer:
        server_address = ("127.0.0.1", 54321)
        def serve_forever(self):
            pass
        def server_close(self):
            pass

    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        app = App(TOKEN, data=Path(tmp) / "data")
        for option, expected in (([], "rooftop-solar.html"),
                                 (["--rooftop"], "rooftop-solar.html"),
                                 (["--build-map"], "build-maps.html")):
            output = io.StringIO()
            with (patch.object(web_server, "render_docs"),
                  patch.object(web_server, "App", return_value=app),
                  patch.object(web_server, "make_server", return_value=FakeServer()),
                  patch.object(web_server.webbrowser, "open", return_value=True) as opened,
                  patch.object(web_server.signal, "signal"),
                  contextlib.redirect_stdout(output)):
                assert web_server.main(option) == 0
            assert opened.call_args.args[0] == f"http://127.0.0.1:54321/{expected}#token={TOKEN}"
            assert "buildings.pmtiles" in output.getvalue()
            assert "build-maps.html#token=" in output.getvalue()

        with (patch.object(web_server, "App") as app_factory,
              patch.object(web_server.webbrowser, "open", return_value=True) as opened,
              contextlib.redirect_stdout(io.StringIO())):
            assert web_server.main(["--published"]) == 0
            opened.assert_called_once_with(web_server.PUBLISHED_URL)
            app_factory.assert_not_called()
        with (patch.object(web_server.webbrowser, "open") as opened,
              contextlib.redirect_stdout(io.StringIO())):
            assert web_server.main(["--published", "--no-open-browser"]) == 0
            opened.assert_not_called()


def test_staging_web_workflow():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        app = server.app
        data = Path(tmp) / "data"
        source = data / "out" / "pilot"
        source.mkdir(parents=True)
        (source / "summary.json").write_text('{"region":"pilot","n":1}')
        (source / "buildings.pmtiles").write_bytes(b"synthetic fixture")

        def wait_operation(identifier):
            for _ in range(200):
                code, operation = c.request("GET", f"/api/operations/{identifier}")
                assert code == 200, operation
                if operation["status"] != "running":
                    return operation
                time.sleep(0.02)
            raise AssertionError("staging operation did not finish")

        try:
            assert c.request("POST", "/api/staging", {"region": "pilot"}, token=None)[0] == 403
            assert c.request("POST", "/api/staging", {"region": "pilot"},
                             headers={"Origin": "http://evil.example"})[0] == 403
            assert c.request("POST", "/api/staging", {"region": "../pilot"})[0] == 400
            code, refused = c.request("POST", "/api/staging", {"region": "council/town/suburb"})
            assert code == 409 and "not built" in refused["error"], refused
            code, refused = c.request("POST", "/api/staging",
                                      {"region": "council/town/suburb/grid-0123456789abcdef"})
            assert code == 409 and "Grid cells" in refused["error"], refused

            # A build that is merely running elsewhere does not block staging;
            # the region itself being in the local queue does.
            lock = data / "pipeline-workspace.lock"
            lock.mkdir()
            queued = {"local": {"jobs": [{"job_id": "j", "status": "queued", "target": "local",
                                          "regions": ["pilot/grid-0123456789abcdef"]}]},
                      "cloud": {"jobs": []}}
            real_queue = app.jobs.queue
            app.jobs.queue = lambda: queued
            try:
                code, refused = c.request("POST", "/api/staging", {"region": "pilot"})
                assert code == 409 and "build queue" in refused["error"], refused
            finally:
                app.jobs.queue = real_queue

            real_status = RS.status
            RS.status = lambda *a, **k: {"regions": {"pilot": {"latest_local_status": "failed"}}}
            try:
                code, refused = c.request("POST", "/api/staging", {"region": "pilot"})
                assert code == 409 and "failed" in refused["error"], refused
            finally:
                RS.status = real_status

            code, operation = c.request("POST", "/api/staging", {"regions": ["pilot"]})
            assert code == 202, operation
            staged = wait_operation(operation["operation_id"])
            assert staged["status"] == "succeeded", staged
            assert staged["result"]["regions"] == ["pilot"]
            identifier = staged["result"]["staging_ids"][0]
            lock.rmdir()
            code, listing = c.request("GET", "/api/staging")
            assert code == 200 and [s["staging_id"] for s in listing["staged"]] == [identifier]
            assert listing["generation"] == 1
            assert listing["staged"][0]["verification"] == "not checked"
            assert listing["staged"][0]["artifact_count"] == 2
            assert listing["staged"][0]["bytes"] == len(b'{"region":"pilot","n":1}') + len(b"synthetic fixture")
            code, status = c.request("GET", "/api/catalog/status")
            assert code == 200 and status["regions"]["pilot"]["staged"]["staging_id"] == identifier

            (source / "buildings.pmtiles").write_bytes(b"new build")
            code, operation = c.request("POST", f"/api/staging/{identifier}/verify", {})
            assert code == 202
            assert wait_operation(operation["operation_id"])["status"] == "succeeded"
            code, listing = c.request("GET", "/api/staging")
            assert code == 200 and listing["staged"][0]["verification"].startswith("verified "), listing
            (data / "regional_staging" / identifier / "artifacts" / "buildings.pmtiles").write_bytes(b"corruption")
            code, operation = c.request("POST", f"/api/staging/{identifier}/verify", {})
            assert code == 202
            result = wait_operation(operation["operation_id"])
            assert result["status"] == "failed" and "verification failed" in result["error"], result
            assert c.request("GET", "/api/snapshots")[0] == 404

            # While a region is being staged, it cannot be queued.
            (data / "regional_staging" / ".locks" / "pilot").mkdir(parents=True)
            try:
                code, refused = c.request("POST", "/api/staging", {"region": "pilot"})
                assert code == 409 and "already being staged" in refused["error"], refused
                code, started = c.request("POST", "/api/estimate", {
                    "regions": ["pilot"], "include_imagery": False, "paid_referee": False})
                assert code == 202, started
                for _ in range(100):
                    code, est = c.request("GET", f"/api/estimate/{started['estimate_id']}")
                    if est["status"] != "pending":
                        break
                    time.sleep(0.05)
                assert est["status"] == "ready", est
                code, refused = c.request("POST", "/api/jobs", {
                    "estimate_id": est["estimate_id"], "include_imagery": False,
                    "paid_referee": False, "target": est["target"]})
                assert code == 409 and "being staged" in refused["error"], refused
            finally:
                (data / "regional_staging" / ".locks" / "pilot").rmdir()
            code, html = c.request("GET", "/build-maps.html", token=None)
            assert code == 200 and b'id="act-cloud-stage"' in html and b'id="staging-list"' not in html
        finally:
            server.shutdown()
            server.server_close()


def test_cloud_submission_requires_summary_and_explicit_upload_confirmation():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        app = server.app
        data = Path(tmp) / "data"
        source = data / "out" / "pilot"
        source.mkdir(parents=True)
        (source / "summary.json").write_text('{"region":"pilot"}')
        runner = FakeGcloud()
        app.artifacts.cloud_staging._runner = runner
        app.artifacts.cloud_staging._gcloud = "/fake/gcloud"

        def wait_operation(identifier):
            for _ in range(200):
                code, operation = c.request("GET", f"/api/operations/{identifier}")
                assert code == 200, operation
                if operation["status"] != "running":
                    return operation
                time.sleep(0.02)
            raise AssertionError("cloud staging operation did not finish")

        try:
            code, started = c.request("POST", "/api/staging", {"region": "pilot"})
            assert code == 202, started
            staged = wait_operation(started["operation_id"])
            assert staged["status"] == "succeeded", staged
            identifier = staged["staging_id"]

            code, summary = c.request("POST", "/api/staging/cloud-summary", {
                "staging_ids": [identifier],
            })
            assert code == 200 and summary["bucket"] == "gs://solar-potential-map-data", summary
            assert summary["bytes"] > 0 and summary["staging"][0]["staging_id"] == identifier
            denied, _ = c.request("POST", "/api/staging/cloud-submit", {"staging_ids": [identifier]})
            assert denied == 400 and runner.calls == []

            code, operation = c.request("POST", "/api/staging/cloud-submit", {
                "staging_ids": [identifier], "upload_confirmed": True,
            })
            assert code == 202, operation
            result = wait_operation(operation["operation_id"])
            assert result["status"] == "succeeded" and result["phase"] == "complete", result
            submission = result["result"]["submissions"][0]
            assert submission["status"] == "complete" and submission["region_id"] == "pilot"
            assert len(runner.objects) == 2
            assert app.artifacts.releases.state().get("active") is None
            code, history = c.request("GET", "/api/operations")
            assert code == 200 and len(history["operations"]) == 1, history
            assert history["operations"][0]["operation_id"] == operation["operation_id"]
            assert history["operations"][0]["verified_artifacts"] == 1
            assert c.request("GET", "/api/operations", token=None)[0] == 403
            code, tasks = c.request("GET", "/api/operations?view=tasks")
            assert code == 200
            assert {item["operation_id"] for item in tasks["operations"]} == {
                started["operation_id"], operation["operation_id"]}
            assert c.request("GET", "/api/operations?view=tasks", token=None)[0] == 403

            emitted = app.artifacts.staging.stage("pilot")
            newer = emitted["staging_id"]
            stale_summary, stale_body = c.request("POST", "/api/staging/cloud-submit", {
                "staging_ids": [identifier], "upload_confirmed": True,
            })
            assert stale_summary == 409 and "no longer the current" in stale_body["error"], stale_body
            runner.objects.clear()
            runner.fail_once = True
            code, failed = c.request("POST", "/api/staging/cloud-submit", {
                "staging_ids": [newer], "upload_confirmed": True,
            })
            assert code == 202, failed
            failure = wait_operation(failed["operation_id"])
            assert failure["status"] == "failed" and "Cloud upload failed" in failure["error"], failure
            code, history = c.request("GET", "/api/operations")
            assert code == 200 and any(item["operation_id"] == failed["operation_id"] and
                                       item["status"] == "failed" for item in history["operations"]), history
            from tools.pipeline_webui.artifacts import Artifacts
            interrupted_path = app.artifacts.operations / ("f" * 32 + ".json")
            interrupted_path.write_text(json.dumps({"operation_id": "f" * 32, "action": "cloud_submit",
                                                    "status": "running", "pid": None}))
            (app.artifacts.operations / "broken.json").write_text("{")
            restarted = Artifacts(data)
            assert any(item["operation_id"] == failed["operation_id"] and item["status"] == "failed"
                       for item in restarted.cloud_operations())
            assert restarted.get("f" * 32)["status"] == "interrupted"
        finally:
            server.shutdown()
            server.server_close()

def test_developer_staging_requires_both_approvals_and_exact_snapshot():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        app = server.app
        snapshot = {"version": 1, "candidate_id": "a" * 32, "bucket": "gs://test",
                    "destination": "gs://test/submissions/<staging-id>/",
                    "staging": [{"region_id": "pilot", "staging_id": "b" * 32,
                                 "manifest_sha256": "c" * 64, "bytes": 42, "artifact_count": 1}]}
        app.jobs._save({"job_id": "abc", "target": "developer", "status": "succeeded",
                        "created": "2026-01-01", "finished": "2026-01-02",
                        "developer_staging_snapshot": snapshot})
        cost = {"cost_nzd": "10", "cost_text": "not a spending cap"}
        try:
            with patch.object(app.cloud, "cost", return_value=cost), \
                    patch.object(app.cloud, "developer_blockers", return_value=([], "me")), \
                    patch.object(app.jobs, "start_developer_staging", return_value="queued") as start:
                body = {"regions": ["pilot"]}
                assert c.request("POST", "/api/staging/developer-summary", body, token=None)[0] == 403
                status, result = c.request("POST", "/api/staging/developer-summary", body)
                assert status == 200 and result["summary"]["bytes"] == 42
                selection = {key: value for key, value in result.items() if key != "cloud"}
                submit = {**body, "selection": selection, "cloud": cost,
                          "upload_confirmed": True, "vm_cost_confirmation": "yes"}
                assert c.request("POST", "/api/staging/developer-submit",
                                 {**submit, "upload_confirmed": False})[0] == 400
                assert c.request("POST", "/api/staging/developer-submit",
                                 {**submit, "vm_cost_confirmation": "Yes"})[0] == 400
                assert c.request("POST", "/api/staging/developer-submit",
                                 {**submit, "cloud": {**cost, "cost_nzd": "1"}})[0] == 409
                assert c.request("POST", "/api/staging/developer-submit",
                                 {**submit, "selection": {**selection, "job_id": "other"}})[0] == 409
                assert not start.called
                assert c.request("POST", "/api/staging/developer-submit", submit)[0] == 202
                start.assert_called_once_with(selection["summary"], cost)
        finally:
            server.shutdown()
            server.server_close()

def test_cloud_catalog_requires_confirmation_and_reports_results():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        try:
            import config
            expected = {"bucket": "gs://test", "submissions": [{
                "region_id": "pilot", "summary": {
                    "model": {"geometry": ["old"], "yield": "y"},
                    "assumptions": config.PV_ASSUMPTIONS,
                }}], "errors": [],
                        "verification": "Manifest checked; artifacts verified on import."}
            with patch.object(server.app.artifacts.cloud_staging, "catalog", return_value=expected) as catalog, \
                    patch.object(RS, "current_model", return_value={"geometry": "g", "yield": "y"}):
                body = {"catalog_confirmed": True}
                assert c.request("POST", "/api/staging/cloud-catalog", body, token=None)[0] == 403
                assert c.request("POST", "/api/staging/cloud-catalog", {})[0] == 400
                assert not catalog.called
                status, result = c.request("POST", "/api/staging/cloud-catalog", body)
                assert status == 202
                for _ in range(200):
                    _, record = c.request("GET", "/api/operations/" + result["operation_id"])
                    if record["status"] != "running":
                        break
                    time.sleep(.01)
                assert record["status"] == "succeeded"
                assert record["result"]["freshness_checked_at"]
                assert record["result"]["submissions"][0]["freshness"] == {
                    "code": "stale", "assumptions": "current", "sources": "unknown"}
                catalog.assert_called_once()
        finally:
            server.shutdown()
            server.server_close()


def test_automatic_cloud_catalog_reports_manifest_progress():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        ready, finish = threading.Event(), threading.Event()
        def catalog(progress):
            progress(completed=1, total=2)
            ready.set()
            assert finish.wait(10)
            return {"bucket": "gs://test", "submissions": [], "errors": [], "verification": "test"}

        try:
            with patch.object(server.app.artifacts.cloud_staging, "catalog", side_effect=catalog):
                assert c.request("POST", "/api/staging/cloud-catalog", {"automatic": True}, token=None)[0] == 403
                status, operation = c.request("POST", "/api/staging/cloud-catalog", {"automatic": True})
                assert status == 202
                assert ready.wait(10)
                _, record = c.request("GET", "/api/operations/" + operation["operation_id"])
                assert record["status"] == "running"
                assert record["progress"] == {"completed": 1, "total": 2}
                finish.set()
                for _ in range(200):
                    _, record = c.request("GET", "/api/operations/" + operation["operation_id"])
                    if record["status"] != "running":
                        break
                    time.sleep(.01)
                assert record["status"] == "succeeded", record
        finally:
            finish.set()
            server.shutdown()
            server.server_close()


def test_direct_cloud_staging_confirms_current_build_without_local_staging():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        app = server.app
        data = Path(tmp) / "data"
        source = data / "out" / "pilot"
        source.mkdir(parents=True)
        (source / "summary.json").write_text('{"region":"pilot"}')
        (source / "panels.pmtiles").write_bytes(b"first")
        runner = FakeGcloud()
        app.artifacts.cloud_staging._runner = runner
        app.artifacts.cloud_staging._gcloud = "/fake/gcloud"
        try:
            code, summary = c.request("POST", "/api/staging/build-summary", {"regions": ["pilot"]})
            assert code == 200 and summary["bytes"] > 0, summary
            body = {"regions": ["pilot"], "upload_summary": summary}
            assert c.request("POST", "/api/staging/build-submit", body)[0] == 400
            (source / "panels.pmtiles").write_bytes(b"changed")
            code, error = c.request("POST", "/api/staging/build-submit", {**body, "upload_confirmed": True})
            assert code == 409 and "changed" in error["error"] and not runner.calls
            code, summary = c.request("POST", "/api/staging/build-summary", {"regions": ["pilot"]})
            assert code == 200
            from tools.regional_staging import StagingStore
            stage_many = StagingStore.stage_many

            def mutate_before_copy(store, *args, **kwargs):
                (source / "panels.pmtiles").write_bytes(b"changed again")
                return stage_many(store, *args, **kwargs)

            with patch.object(StagingStore, "stage_many", mutate_before_copy):
                code, operation = c.request("POST", "/api/staging/build-submit", {
                    "regions": ["pilot"], "upload_summary": summary, "upload_confirmed": True})
                assert code == 202
                for _ in range(200):
                    _, result = c.request("GET", f"/api/operations/{operation['operation_id']}")
                    if result["status"] != "running":
                        break
                    time.sleep(0.02)
                assert result["status"] == "failed" and "changed" in result["error"], result
                assert not runner.calls
            code, summary = c.request("POST", "/api/staging/build-summary", {"regions": ["pilot"]})
            assert code == 200
            code, operation = c.request("POST", "/api/staging/build-submit", {
                "regions": ["pilot"], "upload_summary": summary, "upload_confirmed": True})
            assert code == 202, operation
            for _ in range(200):
                _, result = c.request("GET", f"/api/operations/{operation['operation_id']}")
                if result["status"] != "running":
                    break
                time.sleep(0.02)
            assert result["status"] == "succeeded", result
            assert result["result"]["submissions"][0]["region_id"] == "pilot"
            assert len(runner.objects) == 3
            assert app.artifacts.staging.current()["regions"] == {}
            assert not list(app.artifacts.operations.glob("cloud-upload-*"))
        finally:
            server.shutdown()
            server.server_close()


def test_finished_operation_frees_its_regions_before_its_outcome_is_readable():
    """A client that reads an operation's outcome and acts at once is not refused.

    The record write is slowed so the gap between "record says finished" and
    "operation no longer current" is 300 ms instead of microseconds: with the
    two updated separately, build-summary answers 409 "already being staged"
    (CI failure on 76512822 at the build-summary after a failed submit)."""
    import tools.pipeline_webui.artifacts as artifacts_module
    real_write = artifacts_module.write_json_atomic

    def slow_final_write(path, record, *args, **kwargs):
        real_write(path, record, *args, **kwargs)
        if isinstance(record, dict) and "finished_at" in record:
            time.sleep(0.3)

    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        source = Path(tmp) / "data" / "out" / "pilot"
        source.mkdir(parents=True)
        (source / "summary.json").write_text('{"region":"pilot"}')
        (source / "panels.pmtiles").write_bytes(b"first")
        server.app.artifacts.cloud_staging._runner = FakeGcloud()
        server.app.artifacts.cloud_staging._gcloud = "/fake/gcloud"
        from tools.regional_staging import StagingStore
        stage_many = StagingStore.stage_many

        def mutate_before_copy(store, *args, **kwargs):
            (source / "panels.pmtiles").write_bytes(b"changed")
            return stage_many(store, *args, **kwargs)

        try:
            code, summary = c.request("POST", "/api/staging/build-summary", {"regions": ["pilot"]})
            assert code == 200, summary
            with patch.object(artifacts_module, "write_json_atomic", slow_final_write), \
                    patch.object(StagingStore, "stage_many", mutate_before_copy):
                code, operation = c.request("POST", "/api/staging/build-submit", {
                    "regions": ["pilot"], "upload_summary": summary, "upload_confirmed": True})
                assert code == 202, operation
                for _ in range(500):
                    _, result = c.request("GET", f"/api/operations/{operation['operation_id']}")
                    if result["status"] != "running":
                        break
                    time.sleep(0.01)
                assert result["status"] == "failed", result
                code, again = c.request("POST", "/api/staging/build-summary", {"regions": ["pilot"]})
                assert code == 200, again
        finally:
            server.shutdown()
            server.server_close()


def test_release_readiness_checks_staged_inputs_without_claiming_live_identity():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        app = server.app
        data = Path(tmp) / "data"
        emitted(data, "pilot", "1")
        staged = app.artifacts.staging.stage("pilot")
        emitted(data, "busy", "2")
        busy_staged = app.artifacts.staging.stage("busy")
        baseline = {"data_base": "https://storage.googleapis.com/example/v1/",
                    "data_version": "1", "regions": ["pilot", "busy", "missing"],
                    "checkout_matches_live": False}
        queue = {"local": {"work_items": [{"status": "pending", "target": "local",
                                           "regions": ["busy"]}]},
                 "cloud": {"work_items": []}}
        try:
            assert c.request("GET", "/api/releases/readiness", token=None)[0] == 403
            with patch.object(app.remote, "live_published_regions", return_value=baseline), \
                    patch.object(app.jobs, "queue", return_value=queue):
                code, result = c.request("GET", "/api/releases/readiness")
                assert code == 200, result
                assert result["checkout_matches_live"] is False
                rows = {row["region"]: row for row in result["regions"]}
                assert rows["pilot"]["status"] == "unverified"
                assert rows["pilot"]["candidates"] == [
                    {"source": "verified staged copy", "staging_id": staged["staging_id"]},
                    {"source": "local build"}]
                assert rows["busy"]["status"] == "unverified"
                assert rows["busy"]["candidates"] == [
                    {"source": "verified staged copy", "staging_id": busy_staged["staging_id"]}]
                assert rows["busy"]["building"] == ["local"]
                assert rows["missing"]["status"] == "missing"
                (app.artifacts.staging.artifacts_path(staged["staging_id"]) / "sun.json").write_text("corrupt")
                code, result = c.request("GET", "/api/releases/readiness")
                assert code == 200
                pilot = result["regions"][0]
                assert pilot["status"] == "unverified"
                assert pilot["candidates"] == [{"source": "local build"}]
                assert len(pilot["errors"]) == 1 and staged["staging_id"] in pilot["errors"][0]
            with patch.object(app.remote, "live_published_regions", side_effect=ValueError("invalid")):
                code, result = c.request("GET", "/api/releases/readiness")
                assert code == 503 and "unavailable" in result["error"]
        finally:
            server.shutdown()
            server.server_close()


def test_default_local_jobs_queue_before_planning_and_require_no_cloud_approval():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        server, c = _serve(Path(tmp))
        planning, release = threading.Event(), threading.Event()
        def planner(region):
            planning.set()
            release.wait(10)
            return {"status": "error", "error": "fixture planning failure"}
        server.app.jobs.default_planner = planner
        try:
            assert c.request("POST", "/api/jobs/defaults", {"regions": ["pilot"]}, token=None)[0] == 403
            assert c.request("POST", "/api/jobs/defaults",
                             {"regions": ["pilot"], "target": "developer"})[0] == 400
            code, result = c.request("POST", "/api/jobs/defaults", {
                "regions": ["pilot", "other"],
                "candidate_selection_id": "selection-default",
                "candidate_regions": ["pilot", "other"],
                "candidate_finalizer": True,
            })
            assert code == 202 and len(result["job_ids"]) == 2, result
            assert planning.wait(10)
            first, last = [server.app.jobs.load(identifier)
                           for identifier in result["job_ids"]]
            assert first["candidate_selection_id"] == "selection-default"
            assert not first["candidate_finalizer"] and last["candidate_finalizer"]
            code, duplicate = c.request("POST", "/api/jobs/defaults", {"regions": ["pilot", "other"]})
            assert code == 202 and duplicate["job_ids"] == []
            assert duplicate["skipped"] == ["pilot", "other"]
            assert c.request("POST", f"/api/jobs/{result['job_ids'][1]}/cancel", {})[0] == 202
        finally:
            release.set()
            server.app.jobs.wait(10)
            server.shutdown()
            server.server_close()

def test_staging_task_history_keeps_active_and_orders_by_finish_time():
    from tools.pipeline_webui.artifacts import Artifacts
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        artifacts = Artifacts(Path(tmp) / "data")
        artifacts.operations.mkdir(parents=True, exist_ok=True)
        for index in range(52):
            record = {"operation_id": f"{index:032x}", "action": "stage_batch",
                      "status": "succeeded", "started_at": f"{52-index:03}",
                      "finished_at": f"{index:03}"}
            (artifacts.operations / f"{index:032x}.json").write_text(json.dumps(record))
        active = {"operation_id": "f" * 32, "action": "cloud_submit",
                  "status": "running", "started_at": "000"}
        (artifacts.operations / ("f" * 32 + ".json")).write_text(json.dumps(active))
        (artifacts.operations / ("e" * 32 + ".json")).write_text(json.dumps({
            "operation_id": "e" * 32, "action": "release_create", "status": "succeeded"}))
        tasks = artifacts.task_operations()
        assert len(tasks) == 51 and tasks[0]["operation_id"] == active["operation_id"]
        assert [item["finished_at"] for item in tasks[1:]] == [f"{i:03}" for i in range(51, 1, -1)]


def test_confirmed_cloud_import_and_mixed_candidate():
    from tools.cloud_staging import CloudStaging
    from tools.regional_staging import StagingStore
    from test_local_releases import fixture_assembler

    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        root = Path(tmp)
        (root / "consumer").mkdir()
        server, c = _serve(root / "consumer")
        try:
            app = server.app
            runner = FakeGcloud()
            app.artifacts.cloud_staging._runner = runner
            app.artifacts.cloud_staging._gcloud = "/fake/gcloud"
            producer = StagingStore(root / "producer" / "data")
            emitted(producer.data, "remote", "1")
            remote = producer.stage("remote")["staging_id"]
            cloud = CloudStaging(producer, app.artifacts.cloud_staging.bucket,
                                 app.artifacts.cloud_staging.cost_model,
                                 runner=runner, gcloud="/fake/gcloud")
            submission = cloud.submit([remote])["submissions"][0]
            body = {"staging_id": remote, "source_manifest_sha256": submission["source_manifest_sha256"]}
            calls = len(runner.calls)
            assert c.request("POST", "/api/staging/cloud-import", body, token=None)[0] == 403
            assert c.request("POST", "/api/staging/cloud-import", body)[0] == 400
            assert c.request("POST", "/api/staging/cloud-import",
                             {**body, "import_confirmed": True, "source_manifest_sha256": "bad"})[0] == 400
            assert len(runner.calls) == calls

            def wait(identifier):
                for _ in range(200):
                    code, record = c.request("GET", f"/api/operations/{identifier}")
                    assert code == 200
                    if record["status"] != "running":
                        return record
                    time.sleep(.02)
                raise AssertionError("operation timed out")

            status, operation = c.request("POST", "/api/staging/cloud-import",
                                          {**body, "import_confirmed": True})
            assert status == 202
            imported = wait(operation["operation_id"])
            assert imported["status"] == "succeeded", imported
            assert imported["result"]["region_id"] == "remote"
            assert app.artifacts.staging.current()["regions"] == {}
            emitted(app.data, "local", "2")
            local = app.artifacts.staging.stage("local")["staging_id"]
            code, copies = c.request("GET", "/api/staging/copies")
            assert code == 200 and {row["staging_id"] for row in copies["copies"]} == {local, remote}
            assert c.request("GET", "/api/staging/copies", token=None)[0] == 403
            app.artifacts.releases.assembler = fixture_assembler
            status, operation = c.request("POST", "/api/releases/create", {
                "staging_ids": [local, remote], "generation": 0})
            assert status == 202
            candidate = wait(operation["operation_id"])
            assert candidate["status"] == "succeeded", candidate
            assert set(candidate["result"]["region_builds"]) == {"local", "remote"}
            assert app.artifacts.releases.state()["active"] is None
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    test_api_end_to_end()
    test_static_files_keep_pipeline_serve_rules()
    test_port_in_use_message_says_how_to_stop_an_old_panel()
    test_launcher_page_selection()
    test_staging_web_workflow()
    test_cloud_submission_requires_summary_and_explicit_upload_confirmation()
    test_developer_staging_requires_both_approvals_and_exact_snapshot()
    test_cloud_catalog_requires_confirmation_and_reports_results()
    test_automatic_cloud_catalog_reports_manifest_progress()
    test_direct_cloud_staging_confirms_current_build_without_local_staging()
    test_finished_operation_frees_its_regions_before_its_outcome_is_readable()
    test_release_readiness_checks_staged_inputs_without_claiming_live_identity()
    test_default_local_jobs_queue_before_planning_and_require_no_cloud_approval()
    test_staging_task_history_keeps_active_and_orders_by_finish_time()
    test_confirmed_cloud_import_and_mixed_candidate()
    print("pipeline web server tests passed")
