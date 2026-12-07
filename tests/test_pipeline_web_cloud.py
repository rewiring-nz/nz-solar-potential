"""Pipeline web panel: cloud targets, remote catalog and cloud approval, all faked.

Nothing here calls gcloud, git remotes or the network: the runner and HTTP
getter are stand-ins.

Run: .venv/bin/python tests/test_pipeline_web_cloud.py
"""

import json
import hashlib
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from tools.pipeline_webui import cloud as C
from tools.pipeline_webui import estimate as E
from tools.pipeline_webui import remote_catalog as RM
from tools.pipeline_webui import remote_source_catalog as RSC
from tools import developer_build

LOCALITY = "queenstown-lakes-district/queenstown/frankton"
GCS = RM.GCS


def test_developer_uses_local_executor_and_candidate_before_preview():
    identifier = "a" * 32
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if "tools/council_candidates.py" in command:
            return subprocess.CompletedProcess(command, 0,
                                               json.dumps({"candidate_id": identifier}), "")
        return subprocess.CompletedProcess(command, 0, "", "")

    with patch.object(developer_build.subprocess, "run", side_effect=run), \
            patch("tools.pipeline_webui.geo_worker.run",
                  return_value={"version": 1, "layers": []}):
        developer_build.build(["a", "b"], "tester", "selection-1", False, False)
    assert len(calls) == 6
    for command, region in zip(calls[:2], ("a", "b")):
        assert command[1:3] == ["tools/pipeline.py", region]
        assert "--regional-only" in command and "--no-preview-server" in command
        assert "--no-imagery" in command and "--no-paid-referee" in command
    assert calls[2][1:5] == ["tools/council_candidates.py", "create", "a", "b"]
    assert calls[2][-2:] == ["--selection-id", "selection-1"]
    assert all(call[1] == "tools/validate_quickstart_map.py" for call in calls[3:5])
    assert calls[5][1] == "tools/publish_preview.py"
    assert calls[5][-1].endswith(f"{identifier}/site")


def test_developer_stops_before_preview_on_regional_failure():
    with patch.object(developer_build.subprocess, "run",
                      side_effect=subprocess.CalledProcessError(1, ["pipeline"])) as run:
        try:
            developer_build.build(["a", "b"], "tester", None, True, True)
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("regional failure must stop the candidate and preview")
    assert run.call_count == 1
    assert "--paid-referee" in run.call_args.args[0]


def test_developer_approved_mapped_plan_uses_vm_cache_and_rejects_tampering():
    from src.raster_region_plan import plan_regions
    from src.raster_source_selection import LayerMapping
    from src.raster_plan_handoff import plan_digest, plan_for_regions, optional_approved_raster_plan
    from src.raster_job_bounds import load_frozen_job_bounds
    from tools.pipeline_webui import geo_worker

    bbox = [168.6, -45.05, 168.61, -45.04]
    survey = {"name": "survey", "elevation": "lidar",
              "source_layers": {"dsm_layer": 101}}
    size = {"buildings": 10, "bbox": bbox, "bbox_km2": 1, "source": "fixture"}
    mapping = LayerMapping(101, "dsm", "https://example.test/collection.json",
                           "capture", "data", "reviewed mapping")
    docs = {
        mapping.collection_url: {"id": "capture", "links": [{"rel": "item", "href": "item.json"}]},
        "https://example.test/item.json": {
            "id": "tile", "collection": "capture", "bbox": bbox, "properties": {},
            "assets": {"data": {"href": "https://example.test/tile.tif",
                                "type": "image/tiff", "file:size": 1000}}},
    }

    def offline_plan(*args, **kwargs):
        kwargs.pop("get_assets", None)
        kwargs["get_json"] = docs.__getitem__
        return plan_regions(*args, **kwargs)

    def worker(args, input_text=None, **kwargs):
        request = json.loads(input_text)
        assert request["omit_cache_inspection"] is True
        return geo_worker._raster_plan(request)

    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        root = Path(tmp).resolve()
        client = root / "client"
        vm = root / "vm"
        client.mkdir()
        vm.mkdir()
        with patch.dict(os.environ, {}, clear=True), \
                patch.object(E, "region_size", return_value=size), \
                patch.object(geo_worker, "run", side_effect=worker), \
                patch("src.raster_source_selection.load_layer_mappings", return_value=[mapping]), \
                patch("src.raster_region_plan.plan_regions", side_effect=offline_plan):
            estimate = E.estimate(["area"], data=client, target="developer", cloud=fake_cloud(),
                                  survey_fn=lambda *_: survey, include_imagery=False,
                                  web_native_default=True)
            plan = estimate["raster_plan"]
            assert estimate["raster_cache_overview"] is None
            assert "cache" not in plan["batch"]
            assert not estimate["blockers"]
            row = estimate["regions"][0]
            handoff = {
                "version": 1, "regions": ["area"], "raster_plans": {"area": plan},
                "raster_plan_sha256": {"area": plan_digest(plan)}, "rows": [row],
                "include_imagery": False, "paid_referee": False,
                "existing_raster_policy": "reuse_valid",
            }
            path = root / "handoff.json"
            path.write_text(json.dumps(handoff))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            with patch.object(developer_build, "ROOT", vm):
                environment = developer_build.prepare_handoff(path, digest, ["area"], False, False)["area"]
            loaded = optional_approved_raster_plan(environment, ["area"], allow_mapped=True)
            assert loaded == plan_for_regions(json.loads(json.dumps(plan)), ["area"])
            bounds = load_frozen_job_bounds(Path(environment["SOLAR_RASTER_JOB_BOUNDS_SNAPSHOT"]),
                                             region="area", workspace=vm,
                                             plan_digest=environment["SOLAR_RASTER_PLAN_SHA256"],
                                             include_imagery=False, paid_referee=False)
            assert bounds["cache"]["directory"] == str(vm / "data" / "raster_cache")
            assert bounds["work_dir"] == str(vm / "data")
            assert bounds["processing"] == {"dsm": {"resolution": 1, "resampling": "average"}}
            from tools.pipeline_queue import make_task
            with patch.dict(os.environ, environment, clear=True), \
                    patch("tools.pipeline_queue.provenance", return_value={"commit": "fixture", "files": {}}):
                task = make_task(vm, "area", sys.executable, no_preview_server=True,
                                 include_imagery=False)
            assert task["raster_admission"] == bounds
            assert task["source_environment"]["SOLAR_EXISTING_RASTER_POLICY"] == "reuse_valid"
            for wrong_digest, wrong_paid in (("0" * 64, False), (digest, True)):
                try:
                    developer_build.prepare_handoff(path, wrong_digest, ["area"], wrong_paid, False)
                except ValueError:
                    pass
                else:
                    raise AssertionError("altered handoff or options were accepted")
            handoff["raster_plans"]["area"]["regions"][0]["inputs"][0]["layer_id"] = 999
            path.write_text(json.dumps(handoff))
            changed_digest = hashlib.sha256(path.read_bytes()).hexdigest()
            try:
                developer_build.prepare_handoff(path, changed_digest, ["area"], False, False)
            except ValueError as exc:
                assert "raster plan digest" in str(exc)
            else:
                raise AssertionError("altered approved raster plan was accepted")


def test_developer_workspace_uses_separate_worktree():
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        source = home / "solar-map"
        source.mkdir()
        env = dict(os.environ, HOME=str(home), GIT_AUTHOR_NAME="Test",
                   GIT_AUTHOR_EMAIL="test@example.invalid", GIT_COMMITTER_NAME="Test",
                   GIT_COMMITTER_EMAIL="test@example.invalid")
        for command in (["git", "init"], ["git", "add", "tracked.txt"],
                        ["git", "commit", "-m", "test"]):
            if command[1] == "add":
                (source / "tracked.txt").write_text("original")
            subprocess.run(command, cwd=source, env=env, check=True, capture_output=True)
        (source / ".venv/bin").mkdir(parents=True)
        python = source / ".venv/bin/python"
        python.write_text('#!/bin/sh\npwd > "$HOME/invoked-from"\nprintf "%s\\n" "$@" > "$HOME/invoked-args"\n')
        python.chmod(0o755)
        binaries = home / "bin"
        binaries.mkdir()
        flock = binaries / "flock"
        flock.write_text("#!/bin/sh\nexit 0\n")
        flock.chmod(0o755)
        env["PATH"] = f"{binaries}{os.pathsep}{env['PATH']}"
        subprocess.run(["bash", str(ROOT / "tools/developer_workspace.sh"),
                        "--regions", "pilot", "--user", "tester"],
                       env=env, check=True, capture_output=True, text=True)
        workspace = home / "solar-developer"
        assert Path((home / "invoked-from").read_text().strip()) == workspace
        assert (workspace / ".venv").resolve() == (source / ".venv").resolve()
        assert (source / "tracked.txt").read_text() == "original"
        assert (home / "invoked-args").read_text().splitlines() == [
            "tools/developer_build.py", "--regions", "pilot", "--user", "tester"]
        # A busy queue admits same-revision submissions without checking out code.
        flock.write_text("#!/bin/sh\nexit 1\n")
        args = ["--queue", "submit", "--request-id", "a" * 32,
                "--regions", "pilot", "--user", "tester"]
        subprocess.run(["bash", str(ROOT / "tools/developer_workspace.sh"), *args],
                       env=env, check=True, capture_output=True, text=True)
        assert (home / "invoked-args").read_text().splitlines() == [
            "tools/developer_queue.py", *args[1:]]
        (source / "tracked.txt").write_text("new revision")
        subprocess.run(["git", "add", "tracked.txt"], cwd=source, env=env, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "next"], cwd=source, env=env, check=True, capture_output=True)
        refused = subprocess.run(["bash", str(ROOT / "tools/developer_workspace.sh"), *args],
                                 env=env, text=True, capture_output=True)
        assert refused.returncode != 0 and "drain it" in refused.stderr


def test_developer_refreshes_pushed_revision_and_rejects_old_code_before_vm_use():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "tools").mkdir()
        script = root / "tools/remote_build.sh"
        script.write_text((ROOT / "tools/remote_build.sh").read_text())
        (root / "config.py").write_text(
            "CLOUD_SHARED_BUILD = dict(project='p', vm='v', zone='z', ssh_user='u')\n")
        binaries = root / "bin"
        binaries.mkdir()
        git = binaries / "git"
        git.write_text(
            '#!/bin/sh\nprintf "git %s\\n" "$*" >> "$CALLS"\n'
            'case "$1" in\n'
            'fetch) exit "$FETCH_EXIT" ;;\n'
            'rev-parse) printf "%s\\n" aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa ;;\n'
            'cat-file) exit "$QUEUE_EXIT" ;;\n'
            '*) exit 1 ;;\nesac\n')
        git.chmod(0o755)
        gcloud = binaries / "gcloud"
        gcloud.write_text(
            '#!/bin/sh\nprintf "gcloud %s\\n" "$*" >> "$CALLS"\n'
            'if [ "$VM_MISMATCH" = 1 ]; then\n'
            '  case "$*" in\n'
            '    *describe*) echo RUNNING; exit 0 ;;\n'
            '    *"echo up"*) echo up; exit 0 ;;\n'
            '    *"solar-developer rev-parse"*) echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; exit 0 ;;\n'
            '    *"solar-map rev-parse"*) echo bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb; exit 0 ;;\n'
            '  esac\nfi\n'
            'echo "VM inspection stopped by test" >&2\nexit 1\n')
        gcloud.chmod(0o755)
        calls = root / "calls"
        env = dict(os.environ, PATH=f"{binaries}{os.pathsep}{os.environ['PATH']}",
                   CALLS=str(calls))
        for fetch_exit, queue_exit, mismatch, expected in (
                ("1", "0", "0", "Cannot fetch"), ("0", "1", "0", "does not support"),
                ("0", "0", "0", "could not inspect VM"),
                ("0", "0", "1", "VM source revision differs")):
            calls.write_text("")
            result = subprocess.run(
                ["bash", str(script), "--preview-user", "tester",
                 "--regions", "pilot", "--no-paid-referee"],
                env=dict(env, FETCH_EXIT=fetch_exit, QUEUE_EXIT=queue_exit, VM_MISMATCH=mismatch),
                capture_output=True, text=True, timeout=10)
            assert result.returncode != 0 and expected in result.stdout, result.stdout + result.stderr
            commands = calls.read_text().splitlines()
            assert commands[0] == "git fetch --quiet origin main"
            if fetch_exit == "0":
                assert commands[1] == "git rev-parse FETCH_HEAD"
            assert any(line.startswith("gcloud ") for line in commands) == (
                fetch_exit == queue_exit == "0")
            assert not any("instances start" in line for line in commands)
            assert not any("--queue submit" in line for line in commands)


class FakeRunner:
    """gcloud describe and git, answering from a dict; records every command."""

    def __init__(self, vm="TERMINATED", branch="main", dirty="", ahead="0"):
        self.answers = {"describe": vm, "rev-parse": branch, "status": dirty,
                        "rev-list": ahead, "fetch": ""}
        self.calls = []

    def __call__(self, cmd):
        self.calls.append(cmd)
        for key, out in self.answers.items():
            if key in cmd:
                return subprocess.CompletedProcess(cmd, 0, out + "\n", "")
        return subprocess.CompletedProcess(cmd, 1, "", "unexpected")


def fake_cloud(**kw) -> C.Cloud:
    return C.Cloud(runner=FakeRunner(**kw), alias_lookup=lambda: "tester", gcloud="/fake/gcloud")


def test_commands_never_publish_past_the_gate():
    dev = C.cloud_command("developer", "py", ["a", LOCALITY], True)
    assert dev == ["py", "tools/pipeline.py", f"a {LOCALITY}", "--mode", "cloud", "--cloud",
                   "build", "--yes", "--no-open-browser", "--paid-referee"]
    pub = C.cloud_command("published", "py", ["a", LOCALITY], False)
    assert pub[:5] == ["bash", "tools/remote_build.sh", "--regions", f"a {LOCALITY}", "--publish"]
    assert "--fetch" in pub and pub[-1] == "--no-paid-referee"
    assert "--fetch" not in C.cloud_command("published", "py", ["a"], False)
    candidate = C.cloud_command(
        "developer", "py", ["a", LOCALITY], True, "selection-123")
    assert candidate[-2:] == ["--candidate-selection-id", "selection-123"]
    for cmd in (dev, pub):
        assert "--reviewed" not in cmd and "--keep-running" not in cmd
    for bad in (("local", ["a"]), ("developer", []), ("developer", ["../x"])):
        try:
            C.cloud_command(bad[0], "py", bad[1], False)
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_output_parsing():
    rec = {}
    for line in ("noise", "GATE_RESULT=flagged", "PREVIEW_URL=https://x/p.html",
                 "PUSHED (data v68)"):
        C.parse_cloud_line(line, rec)
    assert rec == {"gate_result": "flagged", "preview_url": "https://x/p.html",
                   "published_version": "68"}
    rec = {}
    C.parse_cloud_line("GATE FAILED -- the gate flagged items; not publishing", rec)
    assert rec["gate_result"] == "failed"
    rec = {"candidate_selection_id": "selection-123"}
    C.parse_cloud_line("CANDIDATE_ID=" + "a" * 32, rec)
    C.parse_cloud_line("PREVIEW_URL=https://x/candidate.html", rec)
    assert rec["candidate"]["candidate_id"] == "a" * 32
    assert rec["candidate_preview_url"] == "https://x/candidate.html"
    rec = {"candidate_selection_id": "selection-123"}
    C.parse_cloud_line("[QS-06] CANDIDATE_ID=" + "a" * 32, rec)
    C.parse_cloud_line("[QS-06] GATE_RESULT=not-run", rec)
    assert rec["candidate"]["candidate_id"] == "a" * 32
    assert rec["gate_result"] == "not-run"


def test_developer_source_catalogue_is_bounded_and_verified():
    catalog = {"version": 1, "layers": [
        {"id": "dsm", "label": "DSM", "group": "source", "representation": "footprint",
         "data": {"type": "FeatureCollection", "features": []}},
        {"id": "analysis", "label": "Analysis", "group": "analysis", "representation": "vector",
         "url": "data/anything"},
    ]}
    messages = RSC.lines(catalog)
    collector = RSC.Collector()
    for line in messages:
        assert len(line) < 220
        collector.accept("[QS-06] " + line)
    value = collector.result()
    assert [layer["id"] for layer in value["layers"]] == ["dsm"]
    assert value["availability"]["source"] == "developer"
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        RSC.save(data, value)
        assert RSC.load(data) == value
    for incomplete in (messages[:-1], messages[:-1] + [RSC.END + "0" * 64]):
        collector = RSC.Collector()
        for line in incomplete:
            collector.accept(line)
        try:
            collector.result()
        except ValueError:
            pass
        else:
            raise AssertionError("incomplete or altered source catalogue was accepted")


def test_cost_hours_and_wording():
    cloud = fake_cloud()
    assert cloud.vm_hours(None) == C.MIN_VM_HOURS
    assert cloud.vm_hours(10 * 3600) == 15
    assert cloud.vm_hours(100 * 3600) == C.MAX_VM_HOURS
    small, big = cloud.cost("developer", 3600), cloud.cost("published", 40 * 3600)
    assert float(big["cost_nzd"]) > float(small["cost_nzd"]) > 0
    assert "not a spending cap" in small["cost_text"] and "production" in big["cost_text"]
    assert "40 hours" in big["cost_basis"]


def test_vm_status_is_cached_and_reports_errors():
    runner = FakeRunner(vm="RUNNING")
    cloud = C.Cloud(runner=runner, alias_lookup=lambda: "t", gcloud="/fake/gcloud")
    assert cloud.vm_status()["status"] == "RUNNING"
    cloud.vm_status()
    assert sum("describe" in c for c in runner.calls) == 1
    cloud.vm_status(refresh=True)
    assert sum("describe" in c for c in runner.calls) == 2
    assert all("start" not in c for c in runner.calls), "status checks never start the VM"
    nog = C.Cloud(runner=runner, alias_lookup=lambda: "t", gcloud=None)
    nog._gcloud = None
    import shutil
    if not shutil.which("gcloud"):
        assert nog.vm_status()["error"]


def test_vm_status_failure_detail_and_single_describe():
    def failing(cmd):
        return subprocess.CompletedProcess(cmd, 1, "", "WARNING: x\nERROR: token expired\n")
    err = C.Cloud(runner=failing, alias_lookup=lambda: "t", gcloud="/g").vm_status()["error"]
    assert err.endswith(": ERROR: token expired"), err

    import threading
    import time
    calls, gate = [], threading.Event()

    def slow(cmd):
        calls.append(cmd)
        gate.wait(2)
        return subprocess.CompletedProcess(cmd, 0, "RUNNING\n", "")
    cloud = C.Cloud(runner=slow, alias_lookup=lambda: "t", gcloud="/g")
    results = []
    threads = [threading.Thread(target=lambda: results.append(cloud.vm_status(refresh=True)))
               for _ in range(4)]
    for t in threads:
        t.start()
    time.sleep(0.2)
    gate.set()
    for t in threads:
        t.join()
    assert len(calls) == 1 and [r["status"] for r in results] == ["RUNNING"] * 4


def test_publish_blockers():
    assert fake_cloud().publish_blockers() == []
    blockers = fake_cloud(branch="feature", dirty=" M site-config.js", ahead="2").publish_blockers()
    text = " ".join(blockers)
    assert "not on main" in text and "site-config.js" in text and "2 unpushed" in text


def _estimate(target, cloud, tmp):
    lookup = lambda region: {"buildings": 100, "bbox": [168.6, -45.05, 168.61, -45.04],
                             "bbox_km2": 0.5}
    return E.estimate(["a", LOCALITY], Path(tmp), target, lookup,
                      survey_fn=lambda b, r: {"name": "t", "elevation": "lidar"}, cloud=cloud)


def test_cloud_estimates():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        dev = _estimate("developer", fake_cloud(), tmp)
        assert not dev["blockers"], dev["blockers"]
        assert dev["cloud"]["preview_user"] == "tester"
        assert dev["cloud"]["preview_url"].endswith("/devel/tester/rooftop-solar.html")
        assert dev["cloud_cost_nzd"] == dev["cloud"]["cost_nzd"]
        assert "not a spending cap" in dev["cloud"]["cost_text"]
        assert "disk_free_gb" not in dev["machine"]
        pub = _estimate("published", fake_cloud(ahead="1"), tmp)
        assert any("unpushed" in b for b in pub["blockers"])
        assert any("live map" in w for w in pub["warnings"])
        busy = _estimate("developer", fake_cloud(vm="STOPPING"), tmp)
        assert any("STOPPING" in b for b in busy["blockers"])
        try:
            E.estimate(["a"], Path(tmp), "developer", None)
        except E.EstimateError:
            pass
        else:
            raise AssertionError("cloud estimate without a cloud")
        failing = lambda region: (_ for _ in ()).throw(LookupError("no outlines"))
        fresh = Path(tmp) / "fresh"
        row = E.estimate([LOCALITY], fresh, "developer", failing, cloud=fake_cloud(),
                         survey_fn=lambda b, r: {})["regions"][0]
        assert not row["blockers"] and "VM resolves" in row["warnings"][0]


def _fake_http(pages: dict):
    def get(url):
        for key, body in pages.items():
            if url == key or (key.endswith("*") and url.startswith(key[:-1])):
                return json.dumps(body).encode() if not isinstance(body, str) else body.encode()
        raise OSError("404 " + url)
    return get


def test_remote_catalog():
    pub_base = f"{GCS}/tiles/v67/"
    dev_base = f"{GCS}/previews/devel/al/runs/r1/"
    summary = lambda r: {"region": r, "built_at": "2026-01-01T00:00:00Z", "git": "abc",
                         "centroid": [168.7, -45.0], "n": 3, "n_est": 2, "kwp": 1.0, "kwh": 5}
    pages = {
        f"{GCS}/storage/v1/b/tiles/o*": {"prefixes": ["v66/", "v67/", "v100/", "misc/"]},
        pub_base + "data/build_summary.json": {"regions": ["a", LOCALITY, "../bad"]},
        pub_base + "data/summaries/a.json": summary("a"),
        f"{pub_base}data/summaries/{LOCALITY}.json": summary(LOCALITY),
        f"{GCS}/storage/v1/b/previews/o*": {"prefixes": ["devel/al/", "devel/BAD!/", "devel/nobody/"]},
        f"{GCS}/previews/devel/al/site-config.js": f'window.SITE = {{ dataVersion: "r1", dataBase: "{dev_base}" }};',
        dev_base + "data/build_summary.json": {"regions": ["a", "missing"]},
        dev_base + "data/summaries/a.json": summary("a"),
    }
    now = [1000.0]
    cat = RM.RemoteCatalog(http_get=_fake_http(pages), preview_bucket="gs://previews",
                           site_config_text=lambda: f'dataVersion: "67", dataBase: "{pub_base}"',
                           now=lambda: now[0])
    pub = cat.get("published")
    assert pub["versions"] == ["v66", "v67", "v100"] and pub["data_version"] == "67"
    assert [f["properties"]["region"] for f in pub["features"]] == ["a", LOCALITY]
    try:
        cat.published_regions()
    except ValueError:
        pass
    else:
        raise AssertionError("readiness must not silently omit an invalid published region")
    pages[pub_base + "data/build_summary.json"] = {"regions": ["a", LOCALITY]}
    assert cat.published_regions()["regions"] == ["a", LOCALITY]
    pages[pub_base + "data/build_summary.json"] = {"regions": ["a", "a"]}
    try:
        cat.published_regions()
    except ValueError:
        pass
    else:
        raise AssertionError("readiness must reject duplicate published regions")
    url = pub["features"][0]["properties"]["preview_url"]
    assert url.startswith(RM.LIVE_SITE + "?lat=-45.00000&lng=168.70000")
    dev = cat.get("developer")
    assert [a["alias"] for a in dev["aliases"]] == ["al", "nobody"]
    assert len(dev["features"]) == 1 and dev["features"][0]["properties"]["alias"] == "al"
    assert any("missing" in w for w in dev["warnings"]) and any("nobody" in w for w in dev["warnings"])
    assert cat.get("developer") is dev, "cached"
    now[0] += RM.CACHE_SECONDS + 1
    assert cat.get("developer") is not dev
    try:
        cat.get("local")
    except ValueError:
        pass
    else:
        raise AssertionError("local is not a remote source")
    try:
        RM._default_get("https://evil.example/x")
    except ValueError:
        pass
    else:
        raise AssertionError("remote catalog must read only storage.googleapis.com")


def test_live_release_baseline_uses_deployed_configuration_and_detects_changes():
    live_base = f"{GCS}/tiles/v68/"
    checkout_base = f"{GCS}/tiles/v67/"
    live_config = f'dataVersion: "68", dataBase: "{live_base}"'
    pages = {
        RM.LIVE_CONFIG: live_config,
        live_base + "data/build_summary.json": {"regions": ["a", LOCALITY]},
    }
    catalog = RM.RemoteCatalog(http_get=_fake_http(pages),
                               site_config_text=lambda: f'dataVersion: "67", dataBase: "{checkout_base}"')
    baseline = catalog.live_published_regions()
    assert baseline["regions"] == ["a", LOCALITY]
    assert baseline["data_base"] == live_base
    assert baseline["checkout_matches_live"] is False

    calls = []
    def changing(url):
        calls.append(url)
        if url == RM.LIVE_CONFIG and calls.count(url) > 1:
            return f'dataVersion: "69", dataBase: "{GCS}/tiles/v69/"'.encode()
        return _fake_http(pages)(url)
    catalog = RM.RemoteCatalog(http_get=changing, site_config_text=lambda: live_config)
    try:
        catalog.live_published_regions()
    except ValueError as exc:
        assert "changed" in str(exc)
    else:
        raise AssertionError("a changing live baseline must be retried")


def test_server_cloud_approval_and_queue():
    import http.client
    import threading
    from test_pipeline_web_data import KEY, FakeLinz
    from test_pipeline_web_jobs import _cloud_manager
    from test_pipeline_web_server import TOKEN, Client
    from tools.pipeline_webui.server import App, make_server

    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        jobs = _cloud_manager(Path(tmp))
        from tools.pipeline_webui.common import web_dir, write_json_atomic
        write_json_atomic(web_dir(jobs.data) / "cache" / "estimates" / "a.json",
                          {"buildings": 5, "bbox": [168.6, -45.05, 168.61, -45.04],
                           "bbox_km2": 0.5})
        cloud = fake_cloud()
        lookup = lambda region: {"buildings": 5, "bbox": [168.6, -45.05, 168.61, -45.04], "bbox_km2": 0.5}
        estimates = E.EstimateStore(jobs.data, lookup, disk_free=10**12, cloud=cloud,
                                    survey_fn=lambda b, r: {"name": "t", "elevation": "synthetic"})
        remote = RM.RemoteCatalog(http_get=_fake_http({}), preview_bucket="gs://previews",
                                  site_config_text=lambda: "")
        app = App(TOKEN, data=jobs.data, root=ROOT, api_key_fn=lambda: KEY, http_get=FakeLinz(),
                  estimates=estimates, jobs=jobs, cloud=cloud, remote=remote)
        server = make_server(app, 0, quiet=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        c = Client(server.server_address[1])
        try:
            status, pub = c.request("GET", "/api/regions?source=published")
            assert status == 200 and pub["features"] == [] and pub["warnings"]
            assert c.request("GET", "/api/regions?source=elsewhere")[0] == 400
            status, vm = c.request("GET", "/api/cloud/status")
            assert status == 200 and vm["status"] == "TERMINATED" and vm["busy_with"] is None

            status, started = c.request("POST", "/api/estimate", {"regions": ["a"], "target": "developer"})
            assert status == 202
            for _ in range(100):
                est = c.request("GET", f"/api/estimate/{started['estimate_id']}")[1]
                if est["status"] != "pending":
                    break
                time.sleep(0.05)
            assert est["status"] == "ready" and est["target"] == "developer", est
            body = {"estimate_id": est["estimate_id"],
                    "include_imagery": est["options"]["include_imagery"],
                    "paid_referee": est["options"]["paid_referee"],
                    "target": "developer"}
            assert c.request("POST", "/api/jobs", body)[0] == 400, "cloud cost needs checkbox approval"
            body["cloud_cost_acknowledged"] = True
            assert c.request("POST", "/api/jobs", body)[0] == 400, "cost must be echoed back"
            body["cost_nzd"] = "0.01"
            assert c.request("POST", "/api/jobs", body)[0] == 400
            body["cost_nzd"] = est["cloud"]["cost_nzd"]
            assert c.request("POST", "/api/jobs", {**body, "target": "published"})[0] == 409
            write_json_atomic(estimates._path(est["estimate_id"]), {**est, "raster_plan": None})
            assert c.request("POST", "/api/jobs", body)[0] == 409
            write_json_atomic(estimates._path(est["estimate_id"]), est)
            status, job = c.request("POST", "/api/jobs", body)
            assert status == 202, job
            status, queue = c.request("GET", "/api/queue")
            assert status == 200 and set(queue["lanes"]) == {"local", "cloud"}
            for _ in range(200):
                view = c.request("GET", f"/api/jobs/{job['job_id']}")[1]
                if view["status"] in ("succeeded", "failed"):
                    break
                time.sleep(0.05)
            assert view["status"] == "succeeded" and view["gate_result"] == "pass", view
            assert view["approved"]["cloud_cost_nzd"] == est["cloud"]["cost_nzd"]
            status, started = c.request("POST", "/api/estimate", {"regions": ["a"], "target": "published"})
            for _ in range(100):
                pub_est = c.request("GET", f"/api/estimate/{started['estimate_id']}")[1]
                if pub_est["status"] != "pending":
                    break
                time.sleep(0.05)
            assert pub_est["status"] == "ready" and not pub_est["blockers"], pub_est
            cloud._runner.answers["rev-list"] = "3"  # a commit lands after the estimate
            status, err = c.request("POST", "/api/jobs", {
                "estimate_id": pub_est["estimate_id"], "target": "published",
                "include_imagery": pub_est["options"]["include_imagery"],
                "paid_referee": pub_est["options"]["paid_referee"],
                "cloud_cost_acknowledged": True,
                "cost_nzd": pub_est["cloud"]["cost_nzd"]})
            assert status == 409 and "unpushed" in err["error"], err
            health = c.request("GET", "/api/health", token=None)[1]
            assert set(health["active_jobs"]) == {"local", "cloud"}
        finally:
            server.shutdown()
            server.server_close()


def test_pipeline_cli_checks_every_cloud_region_before_any_cloud_call():
    # An invalid region in the list fails argument parsing, before gcloud is touched.
    result = subprocess.run(
        [sys.executable, "tools/pipeline.py", "pilot ../escape", "--mode", "cloud",
         "--cloud", "build", "--no-open-browser", "--no-paid-referee"],
        cwd=ROOT, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert result.returncode == 2, result.stdout + result.stderr
    result = subprocess.run(
        [sys.executable, "tools/pipeline.py", "pilot ../escape"],
        cwd=ROOT, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
    assert result.returncode == 2, "local mode still takes one region"


def test_developer_selection_is_one_cloud_job_with_candidate_metadata():
    import threading
    from test_pipeline_web_data import KEY, FakeLinz
    from test_pipeline_web_jobs import _cloud_manager
    from test_pipeline_web_server import TOKEN, Client
    from tools.pipeline_webui.server import App, make_server

    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        jobs = _cloud_manager(Path(tmp))
        from tools.pipeline_webui.common import web_dir, write_json_atomic
        for region in ("a", "b"):
            write_json_atomic(web_dir(jobs.data) / "cache" / "estimates" / f"{region}.json",
                              {"buildings": 1, "bbox": [168.6, -45.05, 168.61, -45.04],
                               "bbox_km2": 0.5})
        cloud = fake_cloud()
        estimates = E.EstimateStore(
            jobs.data,
            lambda region: {"buildings": 1, "bbox": [168.6, -45.05, 168.61, -45.04],
                            "bbox_km2": 0.5},
            disk_free=10**12, cloud=cloud,
            survey_fn=lambda b, r: {"name": "t", "elevation": "synthetic"})
        app = App(
            TOKEN, data=jobs.data, root=ROOT, api_key_fn=lambda: KEY,
            http_get=FakeLinz(), estimates=estimates, jobs=jobs, cloud=cloud)
        server = make_server(app, 0, quiet=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        client = Client(server.server_address[1])
        old = os.environ.get("FAKE_CANDIDATE_ID")
        os.environ["FAKE_CANDIDATE_ID"] = "4" * 32
        try:
            identifiers = []
            for region in ("a", "b"):
                status, started = client.request(
                    "POST", "/api/estimate", {"regions": [region], "target": "developer"})
                assert status == 202
                for _ in range(100):
                    estimate = client.request(
                        "GET", f"/api/estimate/{started['estimate_id']}")[1]
                    if estimate["status"] != "pending":
                        break
                    time.sleep(0.05)
                assert estimate["status"] == "ready", estimate
                assert estimate.get("raster_plan") is not None, estimate
                identifiers.append(estimate["estimate_id"])
            cost = f"{sum(float(estimate.get('cloud', {}).get('cost_nzd', 0)) for estimate in [estimates.get(item) for item in identifiers]):.2f}"
            status, result = client.request("POST", "/api/jobs/selection", {
                "estimate_ids": identifiers,
                "candidate_selection_id": "selection-aggregate",
                "candidate_regions": ["a", "b"],
                "cloud_cost_acknowledged": True,
                "cost_nzd": cost,
            })
            assert status == 202 and len(result["job_ids"]) == 1, result
            for _ in range(200):
                job = client.request("GET", f"/api/jobs/{result['job_id']}")[1]
                if job["status"] in ("succeeded", "failed"):
                    break
                time.sleep(0.05)
            assert job["status"] == "succeeded"
            assert job["regions"] == ["a", "b"]
            assert set(job["developer_plans"]) == {"a", "b"}
            assert job["candidate"]["candidate_id"] == "4" * 32
            assert job["candidate_preview_url"] == job["preview_url"]
        finally:
            if old is None:
                os.environ.pop("FAKE_CANDIDATE_ID", None)
            else:
                os.environ["FAKE_CANDIDATE_ID"] = old
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    for test in (test_developer_uses_local_executor_and_candidate_before_preview,
                 test_developer_stops_before_preview_on_regional_failure,
                 test_developer_approved_mapped_plan_uses_vm_cache_and_rejects_tampering,
                 test_developer_workspace_uses_separate_worktree,
                 test_developer_refreshes_pushed_revision_and_rejects_old_code_before_vm_use,
                 test_commands_never_publish_past_the_gate, test_output_parsing,
                 test_developer_source_catalogue_is_bounded_and_verified,
                 test_cost_hours_and_wording, test_vm_status_is_cached_and_reports_errors,
                 test_vm_status_failure_detail_and_single_describe,
                 test_publish_blockers, test_cloud_estimates, test_remote_catalog,
                 test_live_release_baseline_uses_deployed_configuration_and_detects_changes,
                 test_server_cloud_approval_and_queue,
                 test_developer_selection_is_one_cloud_job_with_candidate_metadata,
                 test_pipeline_cli_checks_every_cloud_region_before_any_cloud_call):
        test()
    print("pipeline web cloud tests passed")
