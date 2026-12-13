"""Pipeline web panel: the job runner, with a fake pipeline script.

Run: .venv/bin/python tests/test_pipeline_web_jobs.py
"""

import base64
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.pipeline_webui.jobs import JobError, JobManager, progress, progress_summary, run_fraction
from tools.pipeline_webui.common import write_json_atomic

# A stand-in for tools/pipeline.py: announces its run directory, writes
# status.json, then exits 0, or 1 for region "bad", or waits for SIGINT for "slow".
FAKE = r'''
import json, os, signal, sys, time
from pathlib import Path
data, region = Path(sys.argv[1]), sys.argv[2]
if os.environ.get("SOLAR_SURVEY_OVERRIDES"):
    print("SURVEY_OVERRIDES=" + os.environ["SOLAR_SURVEY_OVERRIDES"], flush=True)
if os.environ.get("SOLAR_SURVEY_OVERRIDES_B64"):
    print("ENCODED_SURVEY_OVERRIDES_PRESENT", flush=True)
if os.environ.get("SOLAR_RASTER_PLAN_JOB"):
    job = json.loads(Path(os.environ["SOLAR_RASTER_PLAN_JOB"]).read_text())
    print("APPROVED_RASTER_PLAN=" + json.dumps(job["raster_plan"]), flush=True)
run = data / "pipeline_runs" / ("run-" + region.replace("/", "_"))
run.mkdir(parents=True, exist_ok=True)
starts = data / "parallel-starts"
starts.mkdir(exist_ok=True)
(starts / region.replace("/", "_")).write_text(str(time.monotonic()))
print("PIPELINE_RUN_DIR=" + str(run), flush=True)
def status(overall, s):
    (run / "status.json").write_text(json.dumps({"overall": overall, "area": region,
        "steps": [{"key": "a", "status": s, "seconds": 1}, {"key": "b", "status": "PENDING"}]}))
status("RUNNING", "PASS")
if region.startswith("parallel"):
    time.sleep(0.8)
if region == "slow":
    def stop(*_):
        print("interrupted cleanly", flush=True)
        status("FAIL", "INTERRUPTED")
        sys.exit(130)
    signal.signal(signal.SIGINT, stop)
    for _ in range(600):
        time.sleep(0.05)
    sys.exit(0)
if region != "bad":
    out = data / "out" / region
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text("{}")
print("built " + region, flush=True)
sys.exit(1 if region == "bad" else 0)
'''

COMBINE = r'''
import sys
print("combined " + " ".join(sys.argv[1:]), flush=True)
'''


def _manager(tmp: Path, grace: float = 5.0) -> JobManager:
    # lock_poll_s keeps the workspace-lock wait test fast.
    (tmp / "fake.py").write_text(FAKE)
    (tmp / "combine.py").write_text(COMBINE)
    data = tmp / "data"
    data.mkdir()
    manager = JobManager(
        data, ROOT, sys.executable,
        command_builder=lambda py, region, paid: [py, str(tmp / "fake.py"), str(data), region],
        combine_builder=lambda py, regions: [py, str(tmp / "combine.py"), *regions],
        validate_builder=lambda py, region, data: [py, str(tmp / "combine.py"), "validated", region],
        terrain_builder=lambda py, regions, destination: [py, "-c",
            "from pathlib import Path; import sys; Path(sys.argv[1]).mkdir(parents=True, exist_ok=True)",
            str(destination)],
        cancel_grace_s=grace, lock_poll_s=0.05)

    class Candidates:
        def create(self, regions, **_kwargs):
            return {"candidate_id": ("f" * 32), "regions": regions}

    manager.candidate_store = Candidates()
    return manager


def _estimate(*regions):
    return {"estimate_id": "0123456789abcdef", "regions": [{"region": r} for r in regions],
            "totals": {"total_s": 100}, "paid_referee": {"usd_upper": 1.0},
            "options": {"include_imagery": True, "paid_referee": False}}


def _wait(manager, job_id, timeout=30):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if manager.load(job_id)["status"] in ("succeeded", "failed", "cancelled", "interrupted"):
            return manager.view(job_id)
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_regions_run_in_order_failures_continue_and_each_success_gets_preview():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        job_id = m.start(_estimate("a", "bad", "b"))
        second = m.start(_estimate("c"))
        assert m.load(second)["status"] == "queued"
        job = _wait(m, job_id)
        assert [r["status"] for r in job["runs"]] == ["succeeded", "failed", "succeeded"], job["runs"]
        assert job["status"] == "failed"
        assert job["runs"][0]["run_dir"].endswith("run-a")
        assert job["runs"][0]["status_json"]["overall"] == "RUNNING"
        assert job["final_combine"]["status"] == "not needed"
        assert sorted(job["local_previews"]) == ["a", "b"]
        log = m.log(job_id)
        assert "built a" in log["text"] and "create locality preview for a" in log["text"]
        assert "combined" not in log["text"] and log["eof"]
        tail = m.log(job_id, offset=log["next_offset"] - 5)
        assert len(tail["text"]) == 5
        assert job["progress"] == 1.0 or job["status"] == "failed"
        later = _wait(m, second)
        assert later["status"] == "succeeded" and later["started"] >= job["finished"]
        assert later["preview_url"].endswith("/rooftop-solar.html")


def test_successful_local_selection_creates_one_pinned_candidate():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        calls = []

        class Candidates:
            def create(self, regions, target, selection_id, job_id):
                calls.append((regions, target, selection_id, job_id))
                return {
                    "candidate_id": "1" * 32,
                    "regions": regions,
                }

        m.candidate_store = Candidates()
        estimate = {
            **_estimate("a", "b"),
            "candidate_selection_id": "selection-1",
            "candidate_regions": ["a", "b"],
            "candidate_finalizer": True,
        }
        job = _wait(m, m.start(estimate))
        assert job["status"] == "succeeded"
        assert calls == [
            (["a"], "local", f"locality:{job['job_id']}:a", job["job_id"]),
            (["b"], "local", f"locality:{job['job_id']}:b", job["job_id"]),
            (["a", "b"], "local", "selection-1", job["job_id"]),
        ]
        assert job["candidate"]["status"] == "succeeded"
        assert job["candidate_preview_url"] == \
            "/council-candidates/" + "1" * 32 + "/rooftop-solar.html"


def test_failed_local_selection_does_not_create_candidate():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))

        class Candidates:
            def create(self, *_args, **_kwargs):
                raise AssertionError("candidate must not be created")

        m.candidate_store = Candidates()
        estimate = {
            **_estimate("a", "bad"),
            "candidate_selection_id": "selection-2",
            "candidate_regions": ["a", "bad"],
            "candidate_finalizer": True,
        }
        job = _wait(m, m.start(estimate))
        assert job["status"] == "failed"
        assert job["candidate"]["status"] == "blocked"


def test_unrelated_combine_failure_is_not_part_of_local_job():
    for parallel in (False, True):
        for phase in ("combine", "terrain", "validation"):
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                m = _manager(Path(tmp))
                failure = [sys.executable, "-c",
                           "import sys; print('different PV assumptions <test>'); sys.exit(1)"]
                setattr(m, phase + "_builder" if phase != "validation" else "validate_builder",
                        lambda *_args: failure)
                estimate = _estimate("a", "b") if parallel else _estimate("a")
                job_id = m.start_batch(estimate, workers=2)[0] if parallel else m.start(estimate)
                job = _wait(m, job_id)
                assert job["status"] == "succeeded"
                assert all(run["status"] == "succeeded" for run in job["runs"])
                assert job["final_combine"]["status"] == "not needed"
                assert all(run["preview"]["status"] == "succeeded" for run in job["runs"])


def test_candidate_does_not_depend_on_unrelated_shared_map_outputs():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        calls = []

        class Candidates:
            def create(self, regions, **_kwargs):
                calls.append(regions)
                return {"candidate_id": "1" * 32, "regions": regions}

        m.candidate_store = Candidates()
        m.combine_builder = lambda *_args: [sys.executable, "-c",
            "import sys; print('different PV assumptions in unrelated region'); sys.exit(1)"]
        first = {**_estimate("a"), "candidate_selection_id": "selection",
                 "candidate_regions": ["a", "b"]}
        last = {**_estimate("b"), "candidate_selection_id": "selection",
                "candidate_regions": ["a", "b"], "candidate_finalizer": True}
        first_job = _wait(m, m.start(first))
        last_job = _wait(m, m.start(last))
        assert first_job["status"] == last_job["status"] == "succeeded"
        assert calls == [["a"], ["b"], ["a", "b"]], \
            "locality previews and the selected-set candidate ignore unrelated map outputs"
        assert last_job["candidate"]["status"] == "succeeded"
        assert last_job["candidate_preview_url"].startswith("/council-candidates/")


def test_candidate_failure_does_not_hide_successful_regional_and_preview_phases():
    from tools.artifact_common import ArtifactError
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))

        class Candidates:
            def create(self, regions, **_kwargs):
                if len(regions) > 1:
                    raise ArtifactError("candidate terrain unavailable", 409)
                return {"candidate_id": "1" * 32, "regions": regions}

        m.candidate_store = Candidates()
        job = _wait(m, m.start({**_estimate("a", "b"), "candidate_selection_id": "selection",
                               "candidate_regions": ["a", "b"],
                               "candidate_finalizer": True}))
        assert job["status"] == "failed"
        assert all(run["status"] == "succeeded" for run in job["runs"])
        assert job["final_combine"]["status"] == "not needed"
        assert all(run["preview"]["status"] == "succeeded" for run in job["runs"])
        assert job["candidate"]["status"] == "failed"
        assert job["candidate"]["error"] == "candidate terrain unavailable"


def test_selected_candidate_finalizes_without_shared_map_even_when_it_fails():
    from tools.artifact_common import ArtifactError
    for parallel in (False, True):
        for candidate_fails in (False, True):
            with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
                m = _manager(Path(tmp))
                candidates = []

                class Candidates:
                    def create(self, regions, **_kwargs):
                        candidates.append(regions)
                        if candidate_fails and len(regions) > 1:
                            raise ArtifactError("Selected regions use mixed PV assumptions", 409)
                        return {"candidate_id": "1" * 32, "regions": regions}

                m.candidate_store = Candidates()
                m.combine_builder = lambda *_args: (_ for _ in ()).throw(
                    AssertionError("shared map must not be combined"))
                estimate = {**_estimate("a", "b"), "candidate_selection_id": "selection",
                            "candidate_regions": ["a", "b"], "candidate_finalizer": True}
                identifier = m.start_batch(estimate, workers=2)[0] if parallel else m.start(estimate)
                job = _wait(m, identifier)
                assert candidates == [["a"], ["b"], ["a", "b"]]
                assert job["status"] == ("failed" if candidate_fails else "succeeded")
                assert all(run["status"] == "succeeded" for run in job["runs"])
                assert job["final_combine"]["status"] == "not needed"
                if candidate_fails:
                    assert job["candidate"]["status"] == "failed"
                    assert "mixed PV assumptions" in job["candidate"]["error"]
                    assert not job.get("candidate_preview_url")
                else:
                    assert job["candidate"]["status"] == "succeeded"
                    assert job["candidate_preview_url"].startswith("/council-candidates/")


def test_multi_chunk_selection_finalizes_candidate_once_after_last_job():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        calls = []

        class Candidates:
            def create(self, regions, **_kwargs):
                calls.append(regions)
                return {"candidate_id": "2" * 32, "regions": regions}

        m.candidate_store = Candidates()
        first = {
            **_estimate("a", "b"),
            "candidate_selection_id": "selection-many",
            "candidate_regions": ["a", "b", "c"],
            "candidate_finalizer": False,
        }
        last = {
            **_estimate("c"),
            "candidate_selection_id": "selection-many",
            "candidate_regions": ["a", "b", "c"],
            "candidate_finalizer": True,
        }
        first_jobs = m.start_batch(first)
        last_jobs = m.start_batch(last)
        assert [m.load(identifier)["runs"][0]["region"] for identifier in first_jobs + last_jobs] == [
            "a", "b", "c"]
        views = [_wait(m, identifier) for identifier in first_jobs + last_jobs]
        assert all(view["status"] == "succeeded" for view in views)
        assert calls == [["a"], ["b"], ["c"], ["a", "b", "c"]]
        assert not any(view.get("candidate") for view in views[:-1])
        assert views[-1]["candidate"]["status"] == "succeeded"


def test_default_jobs_plan_at_launch_skip_duplicates_and_remove_waiting():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        planning, release = threading.Event(), threading.Event()
        calls = []

        def planner(region):
            calls.append(region)
            if region == "first":
                planning.set()
                assert release.wait(10)
                return {"status": "ready", "blockers": ["Insufficient disk"]}
            return {**_estimate(region), "status": "ready", "blockers": []}

        m.default_planner = planner
        result = m.start_defaults(["first", "remove", "last"])
        first, remove, last = result["job_ids"]
        try:
            assert planning.wait(10)
            assert calls == ["first"]
            duplicate = m.start_defaults(["first", "last", "extra"])
            assert duplicate["skipped"] == ["first", "last"]
            extra = duplicate["job_ids"][0]
            assert m.cancel(remove)["status"] == "cancelled"
        finally:
            release.set()
        failed = _wait(m, first)
        assert failed["status"] == "failed" and "Insufficient disk" in failed["error"]
        assert _wait(m, last)["status"] == "succeeded"
        assert _wait(m, extra)["status"] == "succeeded"
        assert calls == ["first", "last", "extra"]


def test_cancel_during_default_planning_does_not_start_a_build():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        planning, release = threading.Event(), threading.Event()
        def planner(region):
            planning.set()
            assert release.wait(10)
            return {**_estimate(region), "status": "ready", "blockers": []}
        m.default_planner = planner
        job_id = m.start_defaults(["pilot"])["job_ids"][0]
        try:
            assert planning.wait(10)
            m.cancel(job_id)
        finally:
            release.set()
        assert _wait(m, job_id)["status"] == "cancelled"
        assert not (m.data / "out" / "pilot").exists()


def test_parallel_batch_uses_selected_workers_and_builds_locality_previews():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        commands = []
        original = m.command_builder
        m.command_builder = lambda *args: commands.append(original(*args)) or commands[-1]
        ids = m.start_batch(_estimate("parallel-a", "parallel-b", "parallel-c"), workers=2)
        assert len(ids) == 1
        job = _wait(m, ids[0])
        assert job["workers"] == 2 and job["status"] == "succeeded"
        assert [run["status"] for run in job["runs"]] == ["succeeded", "succeeded", "succeeded"]
        assert all("--regional-only" in command for command in commands)
        assert job["final_combine"]["status"] == "not needed"
        assert sorted(job["local_previews"]) == ["parallel-a", "parallel-b", "parallel-c"]
        starts = sorted(float(path.read_text())
                        for path in (m.data / "parallel-starts").iterdir())
        assert starts[1] - starts[0] < 0.5 and starts[2] - starts[0] >= 0.6

        aggregate = m.load(ids[0])
        aggregate["status"] = "running"
        for index, run in enumerate(aggregate["runs"]):
            run["status"] = "running" if index < 2 else "queued"
        m._save(aggregate)
        with m.lock:
            m.lanes["local"].active = ids[0]
            m.lanes["local"].queue = []
        items = m.queue()["local"]["work_items"]
        assert [item["status"] for item in items] == ["running", "running", "queued"]
        assert len(items) == 3 and all(item["target"] == "local" for item in items)


def test_grid_batch_final_job_combines_all_submitted_cells():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        cells = [f"district/town/area/grid-{i:016x}" for i in range(1, 4)]
        jobs = [_wait(m, job_id) for job_id in m.start_batch(_estimate(*cells))]
        assert all(job["status"] == "succeeded" for job in jobs)
        assert jobs[-1]["final_combine"]["regions"] == cells


def test_single_region_success_gets_its_own_preview():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        commands = []
        original = m.command_builder
        m.command_builder = lambda *args: commands.append(original(*args)) or commands[-1]
        est = _estimate("a")
        est["options"]["paid_referee"] = True
        job = _wait(m, m.start(est, paid_referee=True))
        assert job["status"] == "succeeded" and job["progress"] == 1.0 and job["eta_s"] == 0
        assert job["final_combine"]["status"] == "not needed"
        assert job["local_previews"]["a"]["status"] == "succeeded"
        assert job["preview_url"].endswith("/rooftop-solar.html")
        assert "--regional-only" in commands[0]
        assert job["paid_referee"] is True and job["approved"]["paid_referee_usd_upper"] == 1.0


def test_source_choice_is_pinned_to_job_and_command():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        commands = []
        original = m.command_builder

        def capture(*args):
            command = original(*args)
            commands.append(command)
            return command

        m.command_builder = capture
        estimate = _estimate("a")
        estimate["options"]["include_imagery"] = False
        estimate["regions"][0]["source_layers"] = {
            "dsm_layer": 123194, "imagery_layer": 123118,
        }
        with patch.dict(os.environ, {"SOLAR_SURVEY_OVERRIDES_B64": "c3RhbGU="}):
            job = _wait(m, m.start(estimate))
        assert job["include_imagery"] is False
        assert "--no-imagery" in commands[0]
        assert job["survey_overrides"]["a"] == estimate["regions"][0]["source_layers"]
        assert '"dsm_layer": 123194' in m.log(job["job_id"])["text"]
        assert "ENCODED_SURVEY_OVERRIDES_PRESENT" not in m.log(job["job_id"])["text"]


def test_approved_raster_batch_is_passed_to_each_local_job():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        from src.raster_acquisition_plan import plan_batch
        from src.raster_plan_handoff import plan_digest
        from src.raster_source_selection import survey_requests

        m = _manager(Path(tmp))
        estimate = _estimate("a", "b")
        footprints = [[168, -45, 168.1, -44.9]]
        selected = {region: survey_requests(region, footprints,
                    {"elevation": "lidar", "dsm_layer": layer}, mappings=[])
                    for region, layer in (("a", 101), ("b", 102))}
        plan = {"regions": [{"region": region, "footprints_wgs84": footprints,
                             "inputs": selected[region]["inputs"]} for region in ("a", "b")],
                "batch": plan_batch([request for selection in selected.values()
                                     for request in selection["requests"]])}
        estimate["raster_plan"] = plan
        with patch.dict(os.environ, {"SOLAR_RASTER_PLAN_JOB": "/inherited/stale"}):
            ids = m.start_batch(estimate)
            for job_id, region in zip(ids, ("a", "b")):
                job = _wait(m, job_id)
                assert job["status"] == "succeeded"
                assert [entry["region"] for entry in job["raster_plan"]["regions"]] == [region]
                assert [entry["region"] for entry in job["raster_plan"]["batch"]["inputs"]] == [region]
                assert job["raster_plan_sha256"] == plan_digest(job["raster_plan"])
                assert "APPROVED_RASTER_PLAN=" in m.log(job_id)["text"]
            assert len(plan["regions"]) == len(plan["batch"]["inputs"]) == 2
            unplanned = _wait(m, m.start(_estimate("c")))
            assert unplanned["status"] == "succeeded"
            assert "APPROVED_RASTER_PLAN=" not in m.log(unplanned["job_id"])["text"]


def test_invalid_approved_raster_plan_is_not_silently_discarded():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        estimate = _estimate("a")
        estimate["regions"][0]["raster_sources"] = []
        for plan in (None, {"regions": []},
                     {"regions": [{"region": "a"}, {"region": "a"}]},
                     {"regions": [None]}):
            estimate["raster_plan"] = plan
            try:
                m.start(estimate)
            except JobError as exc:
                assert exc.status == 409
            else:
                raise AssertionError("invalid raster plan was accepted")


def test_job_environment_overrides_preserve_parent_environment():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        probe = [
            sys.executable, "-c",
            "import json, os; print(json.dumps({key: os.environ.get(key) "
            "for key in ('PATH', 'SOLAR_TEST_PARENT', 'SOLAR_TEST_OVERRIDE', "
            "'PYTHONUNBUFFERED')}))",
        ]
        with patch.dict(os.environ, {"PATH": tmp, "SOLAR_TEST_PARENT": "inherited",
                                     "SOLAR_TEST_OVERRIDE": "parent"}):
            for overrides in (None, {}, {"SOLAR_TEST_OVERRIDE": "child"}):
                process = m._popen(probe, None, overrides)
                stdout, _ = process.communicate(timeout=10)
                assert process.returncode == 0, stdout
                environment = json.loads(stdout)
                assert environment == {
                    "PATH": tmp,
                    "SOLAR_TEST_PARENT": "inherited",
                    "SOLAR_TEST_OVERRIDE": "child" if overrides else "parent",
                    "PYTHONUNBUFFERED": "1",
                }, environment


def test_cancel_sends_sigint_and_skips_the_rest():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        job_id = m.start(_estimate("slow", "a"))
        deadline = time.time() + 10
        while not (m.load(job_id)["runs"][0].get("run_dir")) and time.time() < deadline:
            time.sleep(0.05)
        m.cancel(job_id)
        job = _wait(m, job_id)
        assert job["status"] == "cancelled", job
        assert [r["status"] for r in job["runs"]] == ["cancelled", "cancelled"]
        assert "interrupted cleanly" in m.log(job_id)["text"], "SIGINT must reach the pipeline first"
        try:
            m.cancel(job_id)
        except JobError as exc:
            assert exc.status == 409


def test_workspace_lock_makes_local_jobs_wait_and_stale_jobs_recover():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        lock = m.data / "pipeline-workspace.lock"
        lock.mkdir()
        write_json_atomic(lock / "owner.json", {"pid": 4242})
        job_id = m.start(_estimate("a"))
        deadline = time.time() + 10
        while not m.load(job_id).get("waiting") and time.time() < deadline:
            time.sleep(0.02)
        assert "4242" in m.load(job_id)["waiting"]
        assert m.load(job_id)["runs"][0]["status"] == "queued"
        (lock / "owner.json").unlink()
        lock.rmdir()
        job = _wait(m, job_id)
        assert job["status"] == "succeeded" and job["waiting"] is None
        write_json_atomic(m.dir / "20260101T000000-abcdef" / "job.json",
                          {"job_id": "20260101T000000-abcdef", "status": "running", "created": "x",
                           "regions": ["a"], "runs": [{"region": "a", "status": "running"}]})
        again = JobManager(m.data, ROOT, sys.executable)
        job = again.load("20260101T000000-abcdef")
        assert job["status"] == "interrupted" and job["runs"][0]["status"] == "interrupted"
        for bad in ("../x", "", "a" * 50):
            try:
                again.load(bad)
            except JobError as exc:
                assert exc.status == 404
            else:
                raise AssertionError(bad)


def test_health_lock_check_recovers_dead_region_owner_but_keeps_live_owner():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        lock = m.data / "pipeline-region-locks" / "a"
        lock.mkdir(parents=True)
        write_json_atomic(lock / "owner.json", {
            "pid": 99999999, "process_group": 99999998, "task": "dead"})
        assert m.workspace_owner("a") is None
        assert not lock.exists()

        write_json_atomic(lock / "owner.json", {
            "pid": os.getpid(), "process_group": os.getpgrp(), "task": "live"})
        assert m.workspace_owner("a")["task"] == "live"
        assert lock.exists()


CLOUD_FAKE = r'''
import os, sys, time
target, regions = sys.argv[1], sys.argv[2]
print("building " + target + " " + regions, flush=True)
if "slow" in regions:
    time.sleep(30)
print("GATE_RESULT=pass", flush=True)
if os.environ.get("FAKE_CANDIDATE_ID"):
    print("CANDIDATE_ID=" + os.environ["FAKE_CANDIDATE_ID"], flush=True)
print("PREVIEW_URL=https://example.test/devel/me/preview.html", flush=True)
if target == "published":
    print("PUSHED (data v68)", flush=True)
if target == "developer":
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from tools.pipeline_webui.remote_source_catalog import encode
    identifier = sys.argv[sys.argv.index("--developer-request-id") + 1]
    value = {"request_id": identifier, "regions": regions.split(), "status": "succeeded",
             "tasks": [{"region": region, "status": "succeeded"} for region in regions.split()]}
    for line in encode(value, "DEVELOPER_QUEUE_CHUNK=", "DEVELOPER_QUEUE_END="):
        print(line, flush=True)
'''


def _queue_output(regions):
    return ("\nimport sys\n"
            f"sys.path.insert(0, {str(ROOT)!r})\n"
            "from tools.pipeline_webui.remote_source_catalog import encode\n"
            "if '--developer-request-id' in sys.argv:\n"
            "    identifier = sys.argv[sys.argv.index('--developer-request-id') + 1]\n"
            f"    regions = {regions!r}\n"
            "    value = {'request_id': identifier, 'regions': regions, 'status': 'succeeded',"
            " 'tasks': [{'region': region, 'status': 'succeeded'} for region in regions]}\n"
            "    for line in encode(value, 'DEVELOPER_QUEUE_CHUNK=', 'DEVELOPER_QUEUE_END='):\n"
            "        print(line, flush=True)\n")


def _cloud_manager(tmp: Path) -> JobManager:
    m = _manager(tmp)
    (tmp / "cloud.py").write_text(CLOUD_FAKE)
    m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
        py, str(tmp / "cloud.py"), target, " ".join(regions)]
    m.cloud_env = lambda: dict(os.environ, CLOUD_VM="fake",
                               FAKE_CANDIDATE_ID=os.environ.get("FAKE_CANDIDATE_ID", ""))
    return m


def _cloud_estimate(target, *regions):
    est = _estimate(*regions)
    est["target"] = target
    est["cloud"] = {"cost_nzd": "5.00", "cost_text": "up to NZD 5.00; not a spending cap",
                    "project": "p", "vm": "v", "zone": "z", "ref": "main",
                    "preview_user": "me", "preview_url": "https://example.test/x"}
    return est


def test_cloud_lane_runs_beside_local_and_records_outputs():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        local = m.start(_estimate("slow"))
        dev = m.start(_cloud_estimate("developer", "a", "b/c/d"))
        pub = m.start(_cloud_estimate("published", "a"))
        q = m.queue()
        assert [j["job_id"] for j in q["local"]["jobs"]] == [local]
        assert [j["job_id"] for j in q["cloud"]["jobs"]] == [dev, pub]
        assert m.view(pub)["queue_position"] in (1, 2, None)
        job = _wait(m, dev)
        assert job["status"] == "succeeded" and job["lane"] == "cloud"
        assert job["gate_result"] == "pass"
        assert job["preview_url"] == "https://example.test/devel/me/preview.html"
        assert job["approved"]["cloud_cost_nzd"] == "5.00"
        assert "building developer a b/c/d" in m.log(dev)["text"]
        assert m.load(local)["status"] in ("queued", "running"), "the local lane runs independently"
        published = _wait(m, pub)
        assert published["published_version"] == "68"
        m.cancel(local)
        assert _wait(m, local)["status"] == "cancelled"


def test_developer_vm_tasks_accept_later_submissions_and_cancel_individually():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        def build(target, py, regions, paid, candidate_selection_id=None):
            script = ("from pathlib import Path\n"
                      f"Path({str(Path(tmp) / ('submitted-' + regions[0]))!r}).touch()\n"
                      + _queue_output(regions).replace("'succeeded'", "'running'")
                      + "\nimport time; time.sleep(1)\n" + _queue_output(regions))
            return [py, "-c", script]
        m.cloud_builder = build
        first = m.start(_cloud_estimate("developer", "a", "b"))
        second = m.start(_cloud_estimate("developer", "c"))
        deadline = time.monotonic() + 0.8
        while time.monotonic() < deadline and not (
                (Path(tmp) / "submitted-a").exists() and (Path(tmp) / "submitted-c").exists()):
            time.sleep(0.01)
        assert (Path(tmp) / "submitted-a").exists() and (Path(tmp) / "submitted-c").exists()
        while not m.load(first).get("developer_request_id"):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        items = m.queue()["cloud"]["work_items"]
        assert {item["regions"][0] for item in items} == {"a", "b", "c"}
        assert all(len(item["regions"]) == 1 for item in items)
        from unittest.mock import patch
        import subprocess
        with patch("tools.pipeline_webui.jobs.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, "", "")) as control:
            m.cancel(first, "b")
            command = control.call_args.args[0]
            assert "--tunnel-through-iap" in command
            assert "--region b" in command[-1]
            assert "instances start" not in " ".join(command)
        m.detach_developer(first)
        interrupted = _wait(m, first)
        assert interrupted["status"] == "interrupted" and interrupted["remote_disconnected"]
        assert _wait(m, second)["status"] == "succeeded"
        m.wait(5)


def test_developer_rejects_missing_or_wrong_vm_snapshots():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
            py, "-c", "print('no task status')"]
        job = _wait(m, m.start(_cloud_estimate("developer", "a")))
        assert job["status"] == "failed" and "no verified VM queue snapshot" in job["error"]
        m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
            py, "-c", _queue_output(["wrong-area"])]
        job = _wait(m, m.start(_cloud_estimate("developer", "a")))
        assert job["status"] == "failed" and "differs" in job["error"]


def test_failed_developer_submission_closes_unstarted_areas_and_repairs_old_records():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
            py, "-c", "import sys; print('submission rejected'); sys.exit(2)"]
        job = _wait(m, m.start(_cloud_estimate("developer", "a", "b")))
        m.wait(5)
        assert job["status"] == "failed"
        assert [run["status"] for run in job["runs"]] == ["failed", "cancelled"]
        assert "Batch failed" in job["runs"][1]["error"]
        assert not m.queue()["cloud"]["work_items"]
        job["runs"][1].update(status="queued", finished=None, error=None)
        m._save(job)
        reopened = JobManager(m.data, ROOT, sys.executable)
        repaired = reopened.load(job["job_id"])
        assert repaired["runs"][0]["status"] == "failed"
        assert repaired["runs"][1]["status"] == "cancelled"
        assert repaired["runs"][1]["finished"] == job["finished"]
        assert not reopened.queue()["cloud"]["work_items"]


def test_developer_reconnect_only_observes_original_request():
    from unittest.mock import patch
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
            py, "-c", _queue_output(regions).replace("'succeeded'", "'running'")]
        first = _wait(m, m.start(_cloud_estimate("developer", "a")))
        assert first["status"] == "interrupted"
        commands = []
        launch = JobManager._launch
        def fake_launch(self, lane, cmd, log, env=None):
            commands.append(cmd)
            script = _queue_output(["a"]).replace(
                "sys.argv[sys.argv.index('--developer-request-id') + 1]",
                repr(first["developer_request_id"])).replace(
                    "if '--developer-request-id' in sys.argv:", "if True:")
            return launch(self, lane, [self.python, "-c", script], log, env)
        with patch.object(JobManager, "_launch", fake_launch):
            reopened = JobManager(m.data, ROOT, sys.executable)
            result = _wait(reopened, first["job_id"])
            assert result["status"] == "succeeded", result.get("error")
            reopened.wait(5)
        assert len(commands) == 1 and "developer_queue_client.py" in commands[0][1]
        assert "--request-id" in commands[0]
        assert "--yes" not in commands[0] and "--cloud" not in commands[0]


def test_developer_records_verified_source_snapshot_without_vm_calls():
    from tools.pipeline_webui import remote_source_catalog as RSC
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        lines = RSC.lines({"version": 1, "layers": [{
            "id": "dsm", "label": "DSM", "group": "source", "representation": "footprint",
            "data": {"type": "FeatureCollection", "features": []},
        }]})
        script = "import sys; " + "; ".join(f"print({('[QS-06] ' + line)!r})" for line in lines)
        m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
            py, "-c", script + _queue_output(regions)]
        job = _wait(m, m.start(_cloud_estimate("developer", "a")))
        assert job["status"] == "succeeded"
        assert job.get("source_catalogue_captured_at")
        previous = RSC.load(m.data)
        assert previous["layers"][0]["id"] == "dsm"
        m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
            py, "-c", f"print({lines[0]!r})" + _queue_output(regions)]
        bad = _wait(m, m.start(_cloud_estimate("developer", "a")))
        assert bad["status"] == "succeeded"
        assert "incomplete" in bad["source_catalogue_warning"]
        assert RSC.load(m.data) == previous


def test_developer_staging_jobs_capture_candidate_and_require_verified_result():
    from tools import developer_staging as ds
    from tools.pipeline_webui import region_status, remote_source_catalog as transfer

    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        candidate, staging_id, digest = "a" * 32, "b" * 32, "c" * 64
        snapshot = {"version": 1, "candidate_id": candidate, "bucket": "gs://test",
                    "destination": "gs://test/submissions/<staging-id>/",
                    "staging": [{"region_id": "a", "staging_id": staging_id,
                                 "manifest_sha256": digest, "bytes": 20, "artifact_count": 1}]}
        lines = [f"CANDIDATE_ID={candidate}"] + transfer.encode(snapshot, ds.CHUNK, ds.END)
        script = "; ".join(f"print({('[QS-06] ' + line)!r})" for line in lines)
        m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
            py, "-c", script + _queue_output(regions)]
        built = _wait(m, m.start(_cloud_estimate("developer", "a")))
        assert built["developer_staging_snapshot"] == snapshot
        selected = m.developer_staging_summary(["a"])
        assert selected["summary"]["candidate_id"] == candidate
        result = {"submissions": [{"region_id": "a", "staging_id": staging_id,
                                   "source_manifest_sha256": digest, "status": "complete"}]}
        result_lines = transfer.encode(result, ds.RESULT_CHUNK, ds.RESULT_END)
        script = "; ".join(f"print({('[QS-06] ' + line)!r})" for line in result_lines)
        staged = _wait(m, m.start_developer_staging(selected["summary"], {"cost_nzd": "5"}))
        assert staged["status"] == "succeeded" and staged["staging_result"] == result
        handoff = json.loads((m._job_dir(staged["job_id"]) / "developer-upload.json").read_text())
        assert handoff == {"upload_confirmed": True, "summary": selected["summary"]}
        assert all(item.get("job_id") != staged["job_id"]
                   for item in region_status.attempts(m.data, runs={}, jobs=m.list()).get("a", []))
        script = "print('missing upload result')"
        failed = _wait(m, m.start_developer_staging(selected["summary"], {"cost_nzd": "5"}))
        assert failed["status"] == "failed"
        assert "verified submissions" in failed["error"]
        wrong = {"submissions": [{**result["submissions"][0], "staging_id": "d" * 32}]}
        script = "; ".join(f"print({line!r})" for line in
                           transfer.encode(wrong, ds.RESULT_CHUNK, ds.RESULT_END))
        failed = _wait(m, m.start_developer_staging(selected["summary"], {"cost_nzd": "5"}))
        assert failed["status"] == "failed" and "different submissions" in failed["error"]
        script = "; ".join(f"print({line!r})" for line in
                           [f"CANDIDATE_ID={'d' * 32}"] + transfer.encode(snapshot, ds.CHUNK, ds.END))
        mismatch = _wait(m, m.start(_cloud_estimate("developer", "a")))
        assert mismatch["status"] == "succeeded"
        assert "developer_staging_snapshot" not in mismatch
        assert "staging snapshot" in mismatch["developer_staging_warning"]


def test_developer_cloud_job_persists_approved_plan_for_transfer():
    from src.raster_source_selection import survey_requests
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        selected = survey_requests("a", [[168, -45, 168.1, -44.9]],
                                   {"elevation": "synthetic"}, mappings=[],
                                   include_imagery=False)
        estimate = _cloud_estimate("developer", "a")
        estimate["options"]["include_imagery"] = False
        estimate["regions"][0]["raster_sources"] = selected["inputs"]
        estimate["raster_plan"] = {
            "regions": [{"region": "a", "inputs": selected["inputs"]}], "batch": None}
        script = "import sys; print('HANDOFF_ARGS=' + repr(sys.argv[1:]))"
        m.cloud_builder = lambda target, py, regions, paid, candidate_selection_id=None: [
            py, "-c", script + _queue_output(regions)]
        job = _wait(m, m.start(estimate))
        assert job["status"] == "succeeded"
        path = m._job_dir(job["job_id"]) / "developer-handoff.json"
        handoff = json.loads(path.read_text())
        from src.raster_plan_handoff import plan_digest
        assert handoff["raster_plans"] == job["developer_plans"]
        assert handoff["raster_plan_sha256"]["a"] == plan_digest(job["developer_plans"]["a"])
        assert handoff["include_imagery"] is False
        assert "--developer-handoff" in m.log(job["job_id"])["text"]
        assert "--developer-handoff-sha256" in m.log(job["job_id"])["text"]


def test_developer_selection_runs_once_and_records_candidate_preview():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        old = os.environ.get("FAKE_CANDIDATE_ID")
        os.environ["FAKE_CANDIDATE_ID"] = "3" * 32
        try:
            m = _cloud_manager(Path(tmp))
            estimate = {
                **_cloud_estimate("developer", "a", "b"),
                "candidate_selection_id": "selection-cloud",
                "candidate_regions": ["a", "b"],
                "candidate_finalizer": True,
            }
            identifiers = m.start_batch(estimate)
            assert len(identifiers) == 1
            job = _wait(m, identifiers[0])
            assert job["regions"] == ["a", "b"]
            assert job["candidate"]["candidate_id"] == "3" * 32
            assert job["candidate_preview_url"] == job["preview_url"]
        finally:
            if old is None:
                os.environ.pop("FAKE_CANDIDATE_ID", None)
            else:
                os.environ["FAKE_CANDIDATE_ID"] = old


def test_developer_job_passes_pinned_sources_to_launcher():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        (Path(tmp) / "cloud.py").write_text(
            'import json, sys\nprint("ARGS=" + json.dumps(sys.argv[1:]), flush=True)\n'
            + _queue_output(["a", "b"]))
        estimate = _cloud_estimate("developer", "a", "b")
        pins = {"a": {"dsm_layer": 123, "pointcloud_bulk_url": None},
                "b": {"dsm_layer": 456, "pointcloud_bulk_url": None}}
        for row in estimate["regions"]:
            row["source_layers"] = pins[row["region"]]
        job = m.start(estimate)
        assert _wait(m, job)["status"] == "succeeded"
        line = next(line for line in m.log(job)["text"].splitlines() if line.startswith("ARGS="))
        args = json.loads(line.removeprefix("ARGS="))
        encoded = args[args.index("--survey-overrides-b64") + 1]
        assert json.loads(base64.b64decode(encoded)) == pins
        assert "--no-pointcloud" in args


def test_queued_job_can_be_removed_and_cloud_needs_a_builder():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _cloud_manager(Path(tmp))
        first = m.start(_estimate("slow"))
        second = m.start(_estimate("a"))
        m.cancel(second)
        assert m.load(second)["status"] == "cancelled"
        assert second not in [j["job_id"] for j in m.queue()["local"]["jobs"]]
        m.cancel(first)
        assert _wait(m, first)["status"] == "cancelled"
        try:
            m.cancel(second)
        except JobError as exc:
            assert exc.status == 409
        else:
            raise AssertionError("cancelled a finished job")
        plain = JobManager(m.data, ROOT, sys.executable)
        try:
            plain.start(_cloud_estimate("developer", "a"))
        except JobError as exc:
            assert exc.status == 409
        else:
            raise AssertionError("cloud job without a cloud builder")
        try:
            plain.start(_cloud_estimate("elsewhere", "a"))
        except JobError as exc:
            assert exc.status == 400
        else:
            raise AssertionError("unknown target accepted")


def test_progress_weights_finished_steps():
    status = {"steps": [{"key": "a", "status": "PASS"}, {"key": "b", "status": "RUNNING"}]}
    assert run_fraction(status, {}) == 0.5
    assert abs(run_fraction(status, {"a": 30, "b": 90}) - 0.25) < 1e-9
    job = {"regions": ["x", "y"], "status": "running",
           "runs": [{"status": "succeeded"}, {"status": "running"}]}
    assert progress(job, [None, status], {}) == 0.75


def test_progress_does_not_count_abandoned_steps_or_finish_before_combine():
    status = {"steps": [{"key": "a", "status": "PASS"},
                        {"key": "b", "status": "INTERRUPTED"},
                        {"key": "c", "status": "NOT RUN"},
                        {"key": "d", "status": "FAIL"}]}
    assert run_fraction(status, {}) == 0.25
    job = {"regions": ["x", "y"], "status": "cancelled",
           "runs": [{"status": "succeeded"}, {"status": "cancelled"}]}
    assert progress(job, [None, None], {}) == 0.5
    job["runs"][1]["status"] = "succeeded"
    job["status"] = "running"
    job["final_combine"] = {"status": "running"}
    assert progress(job, [None, None], {}) == 0.99
    assert progress_summary(job, [None, None], {}, time.time())["current_stage"] == "Combining map outputs"
    job["status"] = "succeeded"
    assert progress(job, [None, None], {}) == 1


def test_progress_summary_reports_stage_unknown_progress_and_overdue_eta():
    job = {"regions": ["x", "y"], "status": "running", "started_clock": 100,
           "estimated_total_s": 100, "runs": [{"region": "x", "status": "running"},
                                             {"region": "y", "status": "queued"}]}
    status = {"steps": [{"key": "a", "status": "PASS"},
                        {"key": "b", "label": "Building panel layouts", "status": "RUNNING"}]}
    summary = progress_summary(job, [status, None], {"a": 30, "b": 90}, 150)
    assert summary == {
        "progress": 0.125, "progress_known": True, "current_stage": "Building panel layouts",
        "current_region": "x", "area_number": 1, "elapsed_s": 50, "eta_s": 50,
        "eta_overdue": False,
    }, summary
    assert progress_summary(job, [None, None], {}, 210)["eta_overdue"]
    assert not progress_summary(job, [None, None], {}, 150)["progress_known"]
    job["waiting"] = "a CLI build holds the workspace"
    assert progress_summary(job, [None, None], {}, 150)["current_stage"] == "Waiting for workspace"
    job["waiting"] = None
    job["target"] = "developer"
    summary = progress_summary(job, [status, None], {}, 150)
    assert not summary["progress_known"] and summary["area_number"] is None
    assert summary["current_stage"] == "Running on the shared VM"
    job["status"] = "failed"
    job["finished"] = "1970-01-01T00:02:40Z"
    assert progress_summary(job, [status, None], {}, 900)["elapsed_s"] == 60
    job["status"] = "queued"
    job["started_clock"] = None
    job["finished"] = None
    assert progress_summary(job, [None, None], {}, 900)["eta_s"] is None


def test_queue_and_detail_share_progress_and_recent_outcomes():
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        m = _manager(Path(tmp))
        # Persist records without starting processes so timing and ordering are deterministic.
        now = time.time()
        running = {"job_id": "aaa", "target": "local", "lane": "local", "regions": ["x"],
                   "status": "running", "started_clock": now - 50, "estimated_total_s": 100,
                   "runs": [{"region": "x", "status": "running", "run_dir": None}]}
        run_dir = m.data / "pipeline_runs" / "test"
        write_json_atomic(run_dir / "status.json", {"steps": [
            {"key": "a", "status": "PASS"}, {"key": "b", "label": "Layout", "status": "RUNNING"}]})
        running["runs"][0]["run_dir"] = str(run_dir)
        m._save(running)
        queued = {**running, "job_id": "bbb", "status": "queued", "started_clock": None,
                  "runs": [{"region": "y", "status": "queued", "run_dir": None}]}
        m._save(queued)
        m.lanes["local"].active = "aaa"
        m.lanes["local"].queue = ["bbb"]
        with patch("tools.pipeline_webui.jobs.time.time", return_value=now):
            queue = m.queue()["local"]
            detail = m.view("aaa")
        for key in ("progress", "progress_known", "current_stage", "current_region", "area_number",
                    "elapsed_s", "eta_s", "eta_overdue", "last_activity_at", "reports"):
            assert queue["jobs"][0][key] == detail[key], key
        assert queue["jobs"][0]["progress"] == 0.5
        assert queue["jobs"][0]["reports"][0]["url"].endswith("/test/report.md")
        assert "status_json" not in json.dumps(queue)
        assert queue["jobs"][1]["queue_position"] == 1
        assert queue["jobs"][1]["eta_s"] is None
        m.lanes["local"].active = None
        finished = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))
        for job_id in ("aaa", "ccc", "ddd", "eee"):
            m._save({**running, "job_id": job_id, "status": "failed", "finished": finished})
        m._save({**running, "job_id": "fff", "status": "succeeded",
                 "finished": "2000-01-01T00:00:00Z"})
        recent = m.queue()["local"]["recent"]
        assert len(recent) == 3 and all(j["job_id"] != "fff" for j in recent)
        assert all(j["status"] == "failed" for j in recent)


if __name__ == "__main__":
    for test in (test_regions_run_in_order_failures_continue_and_each_success_gets_preview,
                 test_successful_local_selection_creates_one_pinned_candidate,
                 test_failed_local_selection_does_not_create_candidate,
                 test_unrelated_combine_failure_is_not_part_of_local_job,
                 test_candidate_does_not_depend_on_unrelated_shared_map_outputs,
                 test_candidate_failure_does_not_hide_successful_regional_and_preview_phases,
                 test_selected_candidate_finalizes_without_shared_map_even_when_it_fails,
                 test_multi_chunk_selection_finalizes_candidate_once_after_last_job,
                 test_default_jobs_plan_at_launch_skip_duplicates_and_remove_waiting,
                 test_cancel_during_default_planning_does_not_start_a_build,
                 test_parallel_batch_uses_selected_workers_and_builds_locality_previews,
                 test_grid_batch_final_job_combines_all_submitted_cells,
                 test_single_region_success_gets_its_own_preview,
                 test_source_choice_is_pinned_to_job_and_command,
                 test_approved_raster_batch_is_passed_to_each_local_job,
                 test_invalid_approved_raster_plan_is_not_silently_discarded,
                 test_job_environment_overrides_preserve_parent_environment,
                 test_cancel_sends_sigint_and_skips_the_rest,
                 test_workspace_lock_makes_local_jobs_wait_and_stale_jobs_recover,
                 test_health_lock_check_recovers_dead_region_owner_but_keeps_live_owner,
                 test_cloud_lane_runs_beside_local_and_records_outputs,
                 test_developer_vm_tasks_accept_later_submissions_and_cancel_individually,
                 test_developer_rejects_missing_or_wrong_vm_snapshots,
                 test_failed_developer_submission_closes_unstarted_areas_and_repairs_old_records,
                 test_developer_reconnect_only_observes_original_request,
                 test_developer_records_verified_source_snapshot_without_vm_calls,
                 test_developer_staging_jobs_capture_candidate_and_require_verified_result,
                 test_developer_cloud_job_persists_approved_plan_for_transfer,
                 test_developer_selection_runs_once_and_records_candidate_preview,
                 test_developer_job_passes_pinned_sources_to_launcher,
                 test_queued_job_can_be_removed_and_cloud_needs_a_builder,
                 test_progress_weights_finished_steps,
                 test_progress_does_not_count_abandoned_steps_or_finish_before_combine,
                 test_progress_summary_reports_stage_unknown_progress_and_overdue_eta,
                 test_queue_and_detail_share_progress_and_recent_outcomes):
        test()
    print("pipeline web job tests passed")
