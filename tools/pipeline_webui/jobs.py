"""Pipeline jobs for the web panel, queued in two lanes.

The local lane builds in this checkout. Each region runs `tools/pipeline.py
<region> --no-open-browser --no-preview-server --no-paid-referee|--paid-referee`
in its own session, with stdout appended to data/pipeline_web/jobs/<id>/stdout.log.
A failed region is recorded and the job continues with the rest. Each
successful complete locality gets an immutable rooftop preview; normal local
jobs no longer combine unrelated outputs from data/out. Grid-cell batches still
combine only their explicitly submitted cells. A job whose turn comes while a CLI build holds
data/pipeline-workspace.lock waits for it.
Selected-set candidates explicitly combine only their selected regional outputs.

Web submissions use start_batch: one job per estimated region or cell,
enqueued together in selection order. start still accepts legacy multi-region
jobs for existing callers/history.

Developer observers can run together so approved selections join the VM-owned
regional queue while previous work runs. Published builds and staging uploads
wait for those observers to finish. Developer snapshots expose individual areas;
only a complete successful selection gets a preview. Explicit cancellation is
durable on the VM; closing the panel stops only the observer.

Local jobs remain FIFO. Cancellation stops their process groups with SIGINT,
escalating only after CANCEL_GRACE_S, before workspace ownership is released.
"""

from __future__ import annotations

import base64
import concurrent.futures
import hashlib
import json
import os
import secrets
import shutil
import signal
import statistics
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

from src.region_ids import file_slug, is_grid_selection_id, validate
from src.raster_plan_handoff import plan_digest, plan_for_regions
from tools.artifact_common import ArtifactError
from tools.pipeline_webui.cloud import parse_cloud_line
from tools.pipeline_webui.estimate import referee_note
from tools.pipeline_webui.common import DATA, ROOT, read_json, web_dir, write_json_atomic
from tools.developer_queue_client import command as developer_control

TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}
STEP_DONE = {"PASS", "DEGRADED", "SKIPPED"}
CANCEL_GRACE_S = 30.0
LOG_CHUNK = 256 * 1024
LIST_LIMIT = 50
RECENT_QUEUE_S = 600
RECENT_QUEUE_LIMIT = 3
RUN_DIR_PREFIX = "PIPELINE_RUN_DIR="

LOCK_POLL_S = 5.0
LANES = {"local": ("local",), "cloud": ("developer", "published")}
LANE_OF = {target: lane for lane, targets in LANES.items() for target in targets}

CommandBuilder = Callable[[str, str, bool], list]
CombineBuilder = Callable[[str, list], list]
CloudBuilder = Callable[..., list]


class JobError(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


def automatic_raster_bounds(row: dict, data: Path, workspace: Path, digest: str,
                            include_imagery: bool, paid_referee: bool) -> dict:
    """Freeze the web estimate in the existing admission contract."""
    from src.raster_job_bounds import validate_job_bounds

    estimate = row["raster_auto_estimate"]
    config = estimate["cache_policy"]
    if estimate["work_dir"] != str(data.resolve()) or estimate["output_dir"] != str(data.resolve()):
        raise ValueError("Automatic disk estimate no longer matches the data directory")
    bounds = {
        "version": 1, "region": row["region"], "workspace": str(workspace.resolve()),
        "plan_sha256": digest, "include_imagery": include_imagery,
        "paid_referee": paid_referee,
        "evidence": "Automatically estimated from area, buildings and download assumptions; "
                    "not an upper bound or enforced limit.",
        "cache_policy": str(Path(os.environ.get(
            "SOLAR_RASTER_CACHE_POLICY") or data / "raster-cache-policy.json").resolve()),
        "work_dir": estimate["work_dir"], "output_dir": estimate["output_dir"],
        "mosaic_bytes": estimate["mosaic_bytes"], "scratch_bytes": estimate["scratch_bytes"],
        "output_bytes": estimate["output_bytes"], "export_bytes": estimate["export_bytes"],
        "extra_allocations": [
            {"name": "other_inputs", "directory": estimate["work_dir"],
             "bytes": estimate["other_bytes"]},
            {"name": "temporary_files", "directory": estimate["temp_dir"],
             "bytes": estimate["scratch_bytes"]},
        ],
        "processing": {item["role"]: {
            "resolution": 1 if item["role"] == "dsm" else 0.1, "resampling": "average"}
            for item in row.get("raster_sources", [{"role": "dsm", "state": "mapped"}])
            if item["state"] == "mapped"},
        "cache": {key: config[key] for key in
                  ("directory", "max_bytes", "min_free_bytes", "unknown_asset_bytes")},
        "cleanup": {
            "lookahead": config["queue_lookahead"], "near_distance_m": config["near_distance_m"],
            "max_unused_age_s": config["max_unused_age_s"],
            "partial_expiry_s": config["partial_expiry_s"],
            "high_water_bytes": config["high_water_bytes"], "target_bytes": config["target_bytes"]},
        "freshness": {"metadata_refresh_s": config["metadata_refresh_s"]},
    }
    return validate_job_bounds(bounds, region=row["region"], workspace=workspace,
                               plan_digest=digest, include_imagery=include_imagery,
                               paid_referee=paid_referee, frozen=True)


def pipeline_command(python: str, region: str, paid_referee: bool) -> list[str]:
    return [python, "tools/pipeline.py", region, "--python", python, "--no-open-browser",
            "--no-preview-server", "--paid-referee" if paid_referee else "--no-paid-referee"]


def combine_command(python: str, regions: list[str]) -> list[str]:
    return [python, "src/combine_regions.py", "--regions", *regions, "--out-root", "data/out",
            "--dest", "data", "--skip-markup-lines"]


def terrain_command(python: str, regions: list[str], destination: Path) -> list[str]:
    return [python, "tools/build_terrain_tiles.py", *regions,
            "--min-zoom", "11", "--max-zoom", "17", "--out", str(destination)]


def validate_command(python: str, region: str, data: Path) -> list[str]:
    return [python, "tools/validate_quickstart_map.py", "--region-out", str(data / "out" / region),
            "--map-data", str(data)]


def _now() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def step_weights(data: Path, runs: int = 10) -> dict[str, float]:
    """Median seconds per step key over the last finished runs."""
    runs_dir = Path(data) / "pipeline_runs"
    if not runs_dir.is_dir():
        return {}
    seen: dict[str, list[float]] = {}
    used = 0
    for run_dir in sorted(runs_dir.iterdir(), key=lambda p: p.name, reverse=True):
        status = read_json(run_dir / "status.json")
        if not isinstance(status, dict) or status.get("overall") not in {"PASS", "DEGRADED"}:
            continue
        for s in status.get("steps", []):
            if s.get("seconds") is not None:
                seen.setdefault(s["key"], []).append(float(s["seconds"]))
        used += 1
        if used >= runs:
            break
    return {k: statistics.median(v) for k, v in seen.items()}


def run_fraction(status: dict | None, weights: dict[str, float]) -> float:
    """Share of a run's expected time that its finished steps account for."""
    steps = (status or {}).get("steps") or []
    if not steps:
        return 0.0
    w = [max(weights.get(s.get("key"), 1.0), 1.0) if weights else 1.0 for s in steps]
    done = sum(wi for wi, s in zip(w, steps) if s.get("status") in STEP_DONE)
    return min(done / sum(w), 1.0)


def progress(job: dict, statuses: list[dict | None], weights: dict[str, float]) -> float:
    regions = job.get("regions") or []
    if not regions:
        return 0.0
    if job.get("status") == "succeeded":
        return 1.0
    total = 0.0
    for i, run in enumerate(job.get("runs") or []):
        if run.get("status") == "succeeded":
            total += 1.0
        else:
            total += run_fraction(statuses[i] if i < len(statuses) else None, weights)
    return round(min(total / len(regions), 0.99), 4)


def progress_summary(job: dict, statuses: list[dict | None], weights: dict[str, float],
                     now: float) -> dict:
    runs = job.get("runs") or []
    current = next((i for i, run in enumerate(runs) if run.get("status") == "running"), None)
    status = statuses[current] if current is not None and current < len(statuses) else None
    step = next((s for s in (status or {}).get("steps", []) if s.get("status") == "RUNNING"),
                None)
    known = job.get("status") == "succeeded" or any(
        (s or {}).get("steps") or r.get("status") == "succeeded"
        for r, s in zip(runs, statuses))
    cloud = job.get("target", "local") != "local" and not job.get("developer_queue")
    if job.get("waiting"):
        stage = "Waiting for workspace"
    elif job.get("remote_disconnected"):
        stage = "Disconnected: last-known VM status"
    elif any((run.get("preview") or {}).get("status") == "running"
             for run in job.get("runs") or []):
        stage = "Creating locality preview"
    elif (job.get("candidate") or {}).get("status") == "running":
        stage = "Creating selected-set candidate"
    elif (job.get("final_combine") or {}).get("status") == "running":
        stage = "Combining map outputs"
    elif cloud:
        stage = "Running on the shared VM"
    elif step:
        stage = step.get("label") or step["key"]
    else:
        stage = ("Preparing area" if current is not None else
                 "Finalizing build" if runs and all(r.get("status") in TERMINAL for r in runs)
                 else "Preparing build")
    started = job.get("started_clock")
    finished = job.get("finished")
    end = datetime.fromisoformat(finished).timestamp() if finished else now
    elapsed = max(0, round(end - started)) if started is not None else 0
    estimate = job.get("estimated_total_s")
    active = job.get("status") == "running"
    eta = max(0, round(float(estimate) - elapsed)) if active and estimate is not None else None
    return {
        "progress": progress(job, statuses, weights),
        "progress_known": (bool(known and not cloud) or job.get("status") == "succeeded")
                          and not job.get("remote_disconnected"),
        "current_stage": stage if active else None,
        "current_region": runs[current]["region"] if current is not None and not cloud else None,
        "area_number": current + 1 if current is not None and not cloud else None,
        "elapsed_s": elapsed,
        "eta_s": 0 if job.get("status") in TERMINAL else eta,
        "eta_overdue": active and eta == 0,
    }


class Lane:
    """One FIFO of jobs and the single job it is running."""

    def __init__(self, name: str):
        self.name = name
        self.queue: list[str] = []
        self.active: str | None = None
        self.process: subprocess.Popen | None = None
        self.processes: dict[int, subprocess.Popen] = {}
        self.cancel_requested = False
        self.thread: threading.Thread | None = None


def lane_for(target: str) -> str:
    if target not in LANE_OF:
        raise JobError(f"unknown target: {target}")
    return LANE_OF[target]


class JobManager:
    """Two lanes: local builds in this checkout, and cloud builds on the shared VM.

    Local work is FIFO and emits one independently viewable candidate per locality;
    it does not automatically combine every emitted region already on disk.
    Developer clients observe the VM-owned regional queue.
    Published builds and staging uploads wait for Developer observers because
    they share one VM; code sync refuses while its queue service is running.
    """

    def __init__(self, data: Path = DATA, root: Path = ROOT, python: str = "python3",
                 command_builder: CommandBuilder | None = None,
                 combine_builder: CombineBuilder | None = None,
                 cancel_grace_s: float = CANCEL_GRACE_S,
                 validate_builder: Callable[[str, str, Path], list] | None = None,
                 terrain_builder: Callable[[str, list, Path], list] | None = None,
                 cloud_builder: CloudBuilder | None = None,
                 cloud_env: Callable[[], dict] | None = None,
                 candidate_store=None,
                 lock_poll_s: float = LOCK_POLL_S):
        self.data = Path(data)
        self.root = Path(root)
        self.python = python
        self.command_builder = command_builder or pipeline_command
        self.combine_builder = combine_builder or combine_command
        self.validate_builder = validate_builder or validate_command
        self.terrain_builder = terrain_builder or terrain_command
        self.cloud_builder = cloud_builder
        self.cloud_env = cloud_env
        self.candidate_store = candidate_store
        self.cancel_grace_s = cancel_grace_s
        self.lock_poll_s = lock_poll_s
        self.dir = web_dir(self.data) / "jobs"
        self.lock = threading.Lock()
        self.lanes = {name: Lane(name) for name in LANES}
        self.remote_lanes: dict[str, Lane] = {}
        self.default_planner = None
        self.recover()

    @property
    def active(self) -> str | None:
        """The local lane's running job (kept for callers that predate lanes)."""
        return self.lanes["local"].active

    def active_jobs(self) -> dict[str, str | None]:
        out = {name: lane.active for name, lane in self.lanes.items()}
        remote = list(self.remote_lanes)
        if remote and out["cloud"] is None:
            out["cloud"] = remote.pop(0)
        out.update({f"developer-{identifier}": identifier for identifier in remote})
        return out

    # ---- records -------------------------------------------------------
    def _job_dir(self, job_id: str) -> Path:
        if not job_id or not all(c in "0123456789abcdef-T" for c in job_id) or len(job_id) > 40:
            raise JobError("unknown job", 404)
        return self.dir / job_id

    def _save(self, job: dict) -> None:
        write_json_atomic(self._job_dir(job["job_id"]) / "job.json", job)

    def load(self, job_id: str) -> dict:
        job = read_json(self._job_dir(job_id) / "job.json")
        if not isinstance(job, dict):
            raise JobError("unknown job", 404)
        return job

    def recover(self) -> None:
        """Jobs left queued or running by a stopped server are marked interrupted."""
        if not self.dir.is_dir():
            return
        reconnect = []
        for path in self.dir.glob("*/job.json"):
            job = read_json(path)
            if isinstance(job, dict) and self._finalize_runs(job):
                self._save(job)
            if isinstance(job, dict) and job.get("status") in ("queued", "running", "interrupted"):
                if job.get("developer_request_id") and job.get("cloud"):
                    job.update(reconnect=True, status="queued", error=None)
                    job.pop("finished", None)
                    self._save(job)
                    reconnect.append(job)
                    continue
                if job.get("status") == "interrupted":
                    continue
                job["status"] = "interrupted"
                job["finished"] = _now()
                for run in job.get("runs", []):
                    if run.get("status") in ("queued", "running"):
                        run["status"] = "interrupted"
                write_json_atomic(path, job)
        if reconnect:
            self._enqueue(sorted(reconnect, key=lambda job: job["created"]))

    def list(self) -> list[dict]:
        if not self.dir.is_dir():
            return []
        jobs = [read_json(p) for p in self.dir.glob("*/job.json")]
        jobs = [j for j in jobs if isinstance(j, dict)]
        jobs.sort(key=lambda j: j.get("created") or "", reverse=True)
        return jobs[:LIST_LIMIT]

    def workspace_locks(self, region: str | None = None) -> list[Path]:
        legacy = self.data / "pipeline-workspace.lock"
        locks = self.data / "pipeline-region-locks"
        regional = ([locks / file_slug(region)] if region
                    else list(locks.iterdir()) if locks.is_dir() else [])
        return ([legacy] if legacy.is_dir() else []) + [
            lock for lock in regional if lock.is_dir()]

    def recover_stale_workspace_locks(self, region: str | None = None) -> dict[str, str]:
        from tools.pipeline_queue import recover_stale_workspace

        errors = {}
        for lock in self.workspace_locks(region):
            try:
                recover_stale_workspace(lock)
            except Exception as exc:  # noqa: BLE001 - report the blocking owner to the UI
                errors[str(lock.relative_to(self.data))] = str(exc)
        return errors

    def workspace_lock(self, region: str | None = None) -> Path | None:
        return next(iter(self.workspace_locks(region)), None)

    def workspace_owner(self, region: str | None = None, *, recover: bool = True) -> dict | None:
        if recover:
            self.recover_stale_workspace_locks(region)
        for lock in self.workspace_locks(region):
            owner = read_json(lock / "owner.json")
            if isinstance(owner, dict):
                return owner
            return {}
        return None

    def queue(self) -> dict:
        """Each lane's running job and its queued jobs, in run order."""
        with self.lock:
            snapshot = {n: (lane.active, list(lane.queue)) for n, lane in self.lanes.items()}
            remote_active = list(self.remote_lanes)
        weights = step_weights(self.data)
        now = time.time()
        recent = [j for j in self.list() if j.get("status") in TERMINAL and j.get("finished")
                  and now - datetime.fromisoformat(j["finished"]).timestamp() <= RECENT_QUEUE_S]
        recent.sort(key=lambda j: j["finished"], reverse=True)

        def compact(job: dict) -> dict:
            view = self._view(job, weights, now)
            return {k: view.get(k) for k in (
                "job_id", "target", "regions", "workers", "status", "created", "started", "finished",
                "estimated_total_s", "current_index", "waiting", "approved", "queue_position",
                "progress", "progress_known", "current_stage", "current_region", "area_number",
                "elapsed_s", "eta_s", "eta_overdue", "last_activity_at", "preview_url",
                "local_previews", "candidate", "candidate_preview_url", "gate_result", "published_version",
                "error", "reports")}

        out = {}
        for name, (active, queued) in snapshot.items():
            running = (remote_active if name == "cloud" else []) + ([active] if active else [])
            jobs = []
            work_items = []
            # A Developer job is in remote_lanes from hand-off and can still be
            # the lane's active or queued entry for a moment: list it once.
            for job_id in dict.fromkeys(running + queued):
                try:
                    job = self.load(job_id)
                except JobError:
                    continue
                queue_position = queued.index(job_id) + 1 if job_id in queued else None
                aggregate = compact(job)
                aggregate["queue_position"] = queue_position
                jobs.append(aggregate)
                runs = job.get("runs") or []
                if not job.get("developer_queue") and (job.get("target") != "local" or len(runs) <= 1):
                    work_items.append(aggregate)
                    continue
                for index, run in enumerate(runs):
                    item = dict(aggregate)
                    item.update({
                        "regions": [run.get("region")],
                        "status": run.get("status") or "queued",
                        "queue_position": queue_position,
                        "run_index": index,
                        "batch_job_id": job_id,
                        "batch_status": job.get("status"),
                        "batch_size": len(runs),
                        "cancel_region": run["region"] if job.get("developer_request_id") else None,
                        "error": run.get("error"),
                    })
                    if job.get("developer_queue"):
                        item.update(progress_summary(
                            {**job, "regions": [run["region"]], "runs": [run],
                             "status": item["status"]},
                            [run.get("status_json")], weights, now))
                        work_items.append(item)
                        continue
                    item.pop("progress", None)
                    item.pop("progress_known", None)
                    item.pop("current_stage", None)
                    item.pop("current_region", None)
                    item.pop("area_number", None)
                    work_items.append(item)
            finished = [j for j in recent
                        if (j.get("lane") or lane_for(j.get("target", "local"))) == name
                        and j["job_id"] not in running + queued]
            out[name] = {"targets": list(LANES[name]), "active": active or (running[0] if running else None),
                         "jobs": jobs, "work_items": work_items,
                         "queued": len(queued),
                         "recent": [compact(j) for j in finished[:RECENT_QUEUE_LIMIT]]}
        return out

    # ---- lifecycle -----------------------------------------------------
    def start(self, estimate: dict, paid_referee: bool = False,
              cloud_cost_acknowledged: bool = False) -> str:
        """Queue a job from an approved estimate; it runs when its lane is free."""
        job = self._prepare_job(estimate, paid_referee, cloud_cost_acknowledged)
        self._enqueue([job])
        return job["job_id"]

    def developer_staging_summary(self, regions: list[str]) -> dict:
        from tools.developer_staging import selection

        if (not isinstance(regions, list) or not regions or len(regions) > 100
                or any(not isinstance(region, str) for region in regions)
                or len(set(regions)) != len(regions)):
            raise JobError("Select between one and 100 distinct Developer regions")
        for job in self.list():
            if (job.get("target") != "developer" or job.get("status") != "succeeded"
                    or not job.get("developer_staging_snapshot")):
                continue
            try:
                return {"summary": selection(job["developer_staging_snapshot"], regions),
                        "captured_at": job.get("finished"), "job_id": job["job_id"]}
            except ValueError as exc:
                if "same Developer candidate" not in str(exc):
                    raise JobError(str(exc), 409) from exc
        raise JobError("No saved Developer candidate contains these areas; build them together first", 409)

    def start_developer_staging(self, summary: dict, cloud: dict) -> str:
        regions = [row["region_id"] for row in summary["staging"]]
        estimate = {"target": "developer", "regions": [{"region": region} for region in regions],
                    "options": {"paid_referee": False}, "cloud": cloud}
        job = self._prepare_job(estimate, False, True)
        job["operation"] = "developer_staging"
        job.pop("developer_queue", None)
        job.pop("developer_queue_id", None)
        job["runs"] = [{"region": " ".join(regions), "run_dir": None, "exit_code": None,
                        "status": "queued"}]
        job["developer_staging_summary"] = summary
        job["approved"]["upload_confirmed"] = True
        job["approved"]["vm_cost_confirmation"] = "yes"
        self._enqueue([job])
        return job["job_id"]

    def start_batch(self, estimate: dict, paid_referee: bool = False,
                    cloud_cost_acknowledged: bool = False, workers: int = 1) -> list[str]:
        """Queue one independently cancellable job per estimated area, in order."""
        rows = estimate.get("regions") or []
        if type(workers) is not int or not 1 <= workers <= 32:
            raise JobError("workers must be between 1 and 32")
        if not rows:
            raise JobError("the estimate names no regions")
        if (estimate.get("target", "local") == "local"
                and os.environ.get("SOLAR_RASTER_JOB_BOUNDS") and len(rows) != 1):
            raise JobError("operator-bounded local jobs must be submitted one area at a time", 409)
        if any(row.get("selection_count", 1) != 1 for row in rows):
            raise JobError("this estimate groups grid cells; estimate again for separate jobs", 409)
        if (estimate.get("target") == "developer"
                and estimate.get("candidate_selection_id")
                and len(rows) > 1):
            job = self._prepare_job(estimate, paid_referee, cloud_cost_acknowledged)
            job["workers"] = 1
            job["approved"]["workers"] = 1
            self._enqueue([job])
            return [job["job_id"]]
        jobs = []
        for row in rows:
            child = {
                **estimate, "regions": [row],
                "totals": {key: row.get(key) for key in
                           ("buildings", "download_gb", "download_s", "compute_s", "total_s", "disk_gb")},
                "paid_referee": referee_note([row]),
            }
            if estimate.get("target", "local") in ("local", "developer") and estimate.get("raster_plan") is not None:
                try:
                    plan = estimate["raster_plan"]
                    if ("raster_sources" not in row and isinstance(plan, dict)
                            and isinstance(plan.get("regions"), list)
                            and all(isinstance(item, dict) and item.get("region") != row["region"]
                                    for item in plan["regions"])):
                        child["raster_plan"] = None
                    else:
                        child["raster_plan"] = plan_for_regions(plan, [row["region"]])
                except (KeyError, TypeError, ValueError) as exc:
                    raise JobError(f"the estimate's raster plan is invalid; estimate again: {exc}", 409) from exc
            if estimate.get("target", "local") != "local":
                if len(rows) > 1 and not row.get("cloud"):
                    raise JobError("this estimate lacks per-job cloud costs; estimate again", 409)
                child["cloud"] = row.get("cloud") or estimate.get("cloud")
            jobs.append(self._prepare_job(child, paid_referee, cloud_cost_acknowledged))
        for job in jobs:
            job["workers"] = workers
            job["approved"]["workers"] = workers
            job["candidate_finalizer"] = bool(
                estimate.get("candidate_finalizer") and job is jobs[-1])
        if (len(jobs) > 1 and jobs[-1]["lane"] == "local"
                and all(is_grid_selection_id(job["regions"][0]) for job in jobs)):
            jobs[-1]["combine_existing"] = True
            jobs[-1]["combine_regions"] = [job["regions"][0] for job in jobs]
        if estimate.get("target", "local") == "local" and len(jobs) > 1 and workers > 1:
            tasks = json.loads(json.dumps(jobs))
            parallel = jobs[0]
            parallel["regions"] = [region for job in tasks for region in job["regions"]]
            parallel["runs"] = [run for job in tasks for run in job["runs"]]
            parallel["parallel_tasks"] = tasks
            parallel["workers"] = workers
            parallel["estimated_total_s"] = estimate.get("totals", {}).get("total_s")
            parallel["approved"]["workers"] = workers
            parallel["combine_existing"] = all(
                is_grid_selection_id(run["region"]) for run in parallel["runs"])
            parallel["candidate_finalizer"] = bool(estimate.get("candidate_finalizer"))
            jobs = [parallel]
        self._enqueue(jobs)
        return [job["job_id"] for job in jobs]

    def start_defaults(self, regions: list[str], selection: dict | None = None) -> dict:
        """Queue local whole-area jobs now; plan each one when it starts."""
        if self.default_planner is None:
            raise JobError("default local planning is not configured", 503)
        if not isinstance(regions, list) or not regions or len(regions) > 100:
            raise JobError("select between one and 100 areas")
        for region in regions:
            try:
                validate(region)
            except ValueError as exc:
                raise JobError(str(exc)) from exc
            if is_grid_selection_id(region):
                raise JobError("grid cells require the existing build dialog")
        if len(set(regions)) != len(regions):
            raise JobError("an area was selected more than once")
        created, skipped = [], []
        with self.lock:
            occupied = []
            for lane in self.lanes.values():
                for identifier in ([lane.active] if lane.active else []) + lane.queue:
                    occupied.extend(self.load(identifier).get("regions") or [])
            lane = self.lanes["local"]
            used_ids = set()
            for region in regions:
                if any(other == region or other.startswith(region + "/grid-")
                       or region.startswith(other + "/grid-") for other in occupied):
                    skipped.append(region)
                    continue
                estimate = {"regions": [{"region": region}], "target": "local",
                            "options": {"include_imagery": True, "paid_referee": False}}
                if selection:
                    estimate.update(selection)
                job = self._prepare_job(estimate, False, False)
                while job["job_id"] in used_ids or self._job_dir(job["job_id"]).exists():
                    job = self._prepare_job(estimate, False, False)
                used_ids.add(job["job_id"])
                job["plan_on_start"] = True
                self._save(job)
                lane.queue.append(job["job_id"])
                created.append(job["job_id"])
                occupied.append(region)
            if created and selection and selection.get("candidate_finalizer"):
                final = self.load(created[-1])
                for identifier in created[:-1]:
                    item = self.load(identifier)
                    item["candidate_finalizer"] = False
                    self._save(item)
                final["candidate_finalizer"] = True
                self._save(final)
            elif created and selection:
                for identifier in created:
                    item = self.load(identifier)
                    item["candidate_finalizer"] = False
                    self._save(item)
            if created and (lane.thread is None or not lane.thread.is_alive()):
                lane.thread = threading.Thread(target=self._worker, args=(lane,), daemon=True,
                                               name="lane-local")
                lane.thread.start()
        return {"job_ids": created, "skipped": skipped}

    def _prepare_job(self, estimate: dict, paid_referee: bool,
                     cloud_cost_acknowledged: bool) -> dict:
        target = estimate.get("target", "local")
        lane_name = lane_for(target)
        if lane_name == "cloud" and self.cloud_builder is None:
            raise JobError("cloud targets are not configured on this server", 409)
        regions = [r["region"] for r in estimate.get("regions", [])]
        if not regions:
            raise JobError("the estimate names no regions")
        options = estimate.get("options") or {}
        include_imagery = options.get("include_imagery", True)
        if not isinstance(include_imagery, bool):
            raise JobError("the estimate has invalid source choices")
        from src.raster_prepare import EXISTING_RASTER_POLICIES
        existing_raster_policy = options.get("existing_raster_policy", "reuse_valid")
        if existing_raster_policy not in EXISTING_RASTER_POLICIES:
            raise JobError("the estimate has an invalid existing raster policy")
        if paid_referee != options.get("paid_referee", paid_referee):
            raise JobError("the estimate's paid-extra choice changed")
        if paid_referee and not include_imagery:
            raise JobError("the paid AI referee requires aerial imagery")
        cloud = estimate.get("cloud") or {}
        survey_overrides = {
            row["region"]: row["source_layers"]
            for row in estimate.get("regions", [])
            if isinstance(row.get("source_layers"), dict)
        }
        raster_plan = estimate.get("raster_plan")
        raster_admission = None
        developer_plans = None
        if target == "developer" and estimate.get("developer_plans") is not None:
            try:
                plans = estimate["developer_plans"]
                if not isinstance(plans, dict) or set(plans) != set(regions):
                    raise ValueError("the plans do not match the selected areas")
                developer_plans = {region: plan_for_regions(plans[region], [region])
                                   for region in regions}
            except (KeyError, TypeError, ValueError) as exc:
                raise JobError(f"the estimate's raster plans are invalid; estimate again: {exc}", 409) from exc
            raster_plan = None
        elif target == "developer" and raster_plan is not None:
            try:
                developer_plans = {region: plan_for_regions(raster_plan, [region])
                                   for region in regions}
            except (KeyError, TypeError, ValueError) as exc:
                raise JobError(f"the estimate's raster plan is invalid; estimate again: {exc}", 409) from exc
            raster_plan = None
        elif target == "developer" and any("raster_sources" in row for row in estimate["regions"]):
            raise JobError("the estimate's raster plan is missing; estimate again", 409)
        if (lane_name == "local" and raster_plan is None
                and any("raster_sources" in row for row in estimate["regions"])):
            raise JobError("the estimate's raster plan is missing; estimate again", 409)
        if lane_name == "local" and raster_plan is not None:
            if not isinstance(raster_plan, dict) or not isinstance(raster_plan.get("regions"), list):
                raise JobError("the estimate's raster plan is invalid; estimate again", 409)
            planned_regions = raster_plan["regions"]
            if any(not isinstance(entry, dict) for entry in planned_regions):
                raise JobError("the estimate's raster plan is invalid; estimate again", 409)
            if any(not isinstance(entry.get("inputs"), list) for entry in planned_regions):
                raise JobError("the estimate's raster source selections are invalid; estimate again", 409)
            batch = raster_plan.get("batch")
            if batch is not None and (not isinstance(batch, dict)
                                      or not isinstance(batch.get("inputs"), list)
                                      or any(not isinstance(item, dict) for item in batch["inputs"])):
                raise JobError("the estimate's raster batch is invalid; estimate again", 409)
            mapped = any(isinstance(status, dict) and status.get("state") == "mapped"
                   for entry in planned_regions for status in entry["inputs"]) or (
                       batch is not None and any(item.get("source") is not None
                                                 for item in batch["inputs"]))
            automatic = len(regions) == 1 and estimate["regions"][0].get("raster_auto_estimate")
            if mapped and not os.environ.get("SOLAR_RASTER_JOB_BOUNDS") and not automatic:
                raise JobError("mapped raster plans are preview-only; live cache acquisition "
                               "requires operator-supplied whole-job bounds", 409)
            counts = {region: sum(entry.get("region") == region for entry in planned_regions)
                      for region in regions}
            if any(count > 1 for count in counts.values()):
                raise JobError("the estimate has duplicate raster selections; estimate again", 409)
            for row in estimate["regions"]:
                if "raster_sources" in row and counts[row["region"]] != 1:
                    raise JobError("the estimate's raster selection is missing; estimate again", 409)
            if not all(count == 1 for count in counts.values()):
                raster_plan = None
            else:
                try:
                    plan_for_regions(raster_plan, regions)
                except (KeyError, TypeError, ValueError) as exc:
                    raise JobError(f"the estimate's raster plan is invalid; estimate again: {exc}", 409) from exc
            if mapped or os.environ.get("SOLAR_RASTER_JOB_BOUNDS"):
                if len(regions) != 1 or raster_plan is None:
                    raise JobError("operator-bounded jobs require one region and its approved plan", 409)
                try:
                    from src.raster_job_bounds import load_job_bounds, processing_for_snapshot
                    if os.environ.get("SOLAR_RASTER_JOB_BOUNDS"):
                        bounds = load_job_bounds(
                            Path(os.environ["SOLAR_RASTER_JOB_BOUNDS"]), region=regions[0],
                            workspace=self.root, plan_digest=plan_digest(raster_plan),
                            include_imagery=include_imagery, paid_referee=paid_referee)
                    else:
                        bounds = automatic_raster_bounds(
                            estimate["regions"][0], self.data, self.root,
                            plan_digest(raster_plan), include_imagery, paid_referee)
                    processing_for_snapshot(bounds, raster_plan, regions[0])
                    raster_admission = bounds
                except (KeyError, TypeError, OSError, ValueError) as exc:
                    raise JobError(f"job bounds are invalid: {exc}", 409) from exc
        elif lane_name == "local" and os.environ.get("SOLAR_RASTER_JOB_BOUNDS"):
            raise JobError("operator-bounded jobs require an approved raster plan", 409)
        job_id = time.strftime("%Y%m%dT%H%M%S", time.gmtime()) + "-" + secrets.token_hex(3)
        job = {
            "job_id": job_id, "estimate_id": estimate.get("estimate_id"),
            "regions": regions, "target": target, "lane": lane_name,
            "paid_referee": bool(paid_referee),
            "include_imagery": include_imagery,
            "existing_raster_policy": existing_raster_policy,
            "workers": 1,
            "survey_overrides": survey_overrides,
            "raster_plan": raster_plan if lane_name == "local" else None,
            "developer_plans": developer_plans,
            "raster_rows": ([{key: row.get(key) for key in
                              ("region", "raster_sources", "source_layers", "bbox_km2",
                               "buildings", "download_components_gb")}
                             for row in estimate["regions"]] if developer_plans is not None else None),
            "raster_admission": raster_admission,
            "raster_plan_sha256": (plan_digest(raster_plan)
                                   if lane_name == "local" and raster_plan is not None else None),
            "approved": {"at": _now(),
                         "cloud_cost_acknowledged": (target == "local"
                                                     or cloud_cost_acknowledged),
                         "estimate_totals": estimate.get("totals"),
                         "paid_referee_usd_upper": (estimate.get("paid_referee") or {}).get("usd_upper")
                         if paid_referee else 0.0,
                         "cloud_cost_nzd": cloud.get("cost_nzd"),
                         "cloud_cost_text": cloud.get("cost_text")},
            "estimated_total_s": (estimate.get("totals") or {}).get("total_s"),
            "created": _now(), "started_clock": None, "finished": None,
            "status": "queued", "current_index": -1, "waiting": None,
        }
        candidate_id = estimate.get("candidate_selection_id")
        if candidate_id is not None:
            if not isinstance(candidate_id, str) or not candidate_id.strip():
                raise JobError("candidate selection ID is invalid")
            job["candidate_selection_id"] = candidate_id
            candidate_regions = estimate.get("candidate_regions") or regions
            if (not isinstance(candidate_regions, list) or not candidate_regions
                    or any(not isinstance(region, str) for region in candidate_regions)):
                raise JobError("candidate selection regions are invalid")
            try:
                job["candidate_regions"] = [validate(region) for region in candidate_regions]
            except ValueError as exc:
                raise JobError(f"candidate selection regions are invalid: {exc}") from exc
            job["candidate_finalizer"] = bool(estimate.get("candidate_finalizer"))
        if lane_name == "local":
            job["runs"] = [{"region": r, "run_dir": None, "exit_code": None, "status": "queued"}
                           for r in regions]
            job["final_combine"] = {"status": "not needed", "exit_code": None}
        else:
            if target == "developer" and job.get("operation") != "developer_staging":
                job["developer_queue"] = True
                job["developer_queue_id"] = secrets.token_hex(16)
                job["runs"] = [{"region": r, "run_dir": None, "exit_code": None, "status": "queued"}
                               for r in regions]
            else:
                job["runs"] = [{"region": " ".join(regions), "run_dir": None, "exit_code": None,
                                "status": "queued"}]
            job["final_combine"] = {"status": "not needed", "exit_code": None}
            job["cloud"] = {k: cloud.get(k) for k in ("project", "vm", "zone", "ref",
                                                       "preview_user", "preview_url", "ssh_user")}
            job["preview_url"] = None
            job["gate_result"] = None
            job["published_version"] = None
            if job.get("candidate_selection_id"):
                job["candidate"] = {
                    "status": "queued",
                    "selection_id": job["candidate_selection_id"],
                    "regions": job.get("candidate_regions") or regions,
                }
        return job

    def _candidate_store(self):
        if self.candidate_store is None:
            from tools.council_candidates import CouncilCandidateStore
            self.candidate_store = CouncilCandidateStore(
                self.data, frontend=self.root, python=self.python)
        return self.candidate_store

    def _selection_jobs(self, selection_id: str) -> list[dict]:
        jobs = []
        directory = self.dir
        if not directory.is_dir():
            return jobs
        for path in directory.glob("*/job.json"):
            record = read_json(path)
            if isinstance(record, dict) and record.get("candidate_selection_id") == selection_id:
                jobs.append(record)
        return jobs

    def _finalize_local_previews(self, job: dict, log) -> None:
        """Freeze each successful locality so it can be viewed independently."""
        job.setdefault("local_previews", {})
        for run in job.get("runs") or []:
            region = run.get("region")
            if run.get("status") != "succeeded" or not region:
                continue
            if is_grid_selection_id(region):
                continue
            run["preview"] = {"status": "running", "region": region}
            self._save(job)
            log.write(f"\n=== create locality preview for {region} ===\n")
            log.flush()
            try:
                manifest = self._candidate_store().create(
                    [region], target="local",
                    selection_id=f"locality:{job['job_id']}:{region}",
                    job_id=job["job_id"])
                preview = f"/council-candidates/{manifest['candidate_id']}/rooftop-solar.html"
                result = {
                    "status": "succeeded", "region": region,
                    "candidate_id": manifest["candidate_id"],
                    "preview_url": preview,
                }
                run["preview"] = result
                job["local_previews"][region] = result
                if len(job.get("runs") or []) == 1:
                    job["preview_url"] = preview
            except Exception as exc:  # noqa: BLE001 - persisted as preview failure
                run["preview"] = {
                    "status": "failed", "region": region,
                    "error": str(exc) if isinstance(exc, ArtifactError) else type(exc).__name__,
                }
                job["local_previews"][region] = run["preview"]
            self._save(job)

    def _finalize_candidate(self, lane: Lane, job: dict, log) -> None:
        if not job.get("candidate_finalizer"):
            return
        selection_id = job.get("candidate_selection_id")
        regions = job.get("candidate_regions") or job.get("regions") or []
        failed_runs = [run for run in job.get("runs") or []
                       if run.get("status") != "succeeded"
                       or (run.get("preview") or {}).get("status") == "failed"]
        if failed_runs or lane.cancel_requested:
            job["candidate"] = {
                "status": "blocked", "selection_id": selection_id,
                "error": "the selected locality build did not succeed or was cancelled",
            }
            self._save(job)
            return
        related = self._selection_jobs(selection_id)
        submitted = {region for item in related for region in (item.get("regions") or [])}
        missing = set(regions) - submitted
        failures = [item for item in related
                    if item.get("status") in {"cancelled", "interrupted"}
                    or any((run.get("status") != "succeeded"
                            or (run.get("preview") or {}).get("status") == "failed")
                           for run in item.get("runs") or [])]
        pending = [item for item in related
                   if item.get("status") in {"queued", "running"}
                   and item.get("job_id") != job.get("job_id")]
        if missing or failures:
            reason = (f"selection is missing job records for: {', '.join(sorted(missing))}"
                      if missing else
                      f"{len(failures)} selected locality job(s) did not succeed")
            job["candidate"] = {
                "status": "blocked", "selection_id": selection_id,
                "error": reason,
            }
            self._save(job)
            return
        if pending:
            job["candidate"] = {
                "status": "waiting", "selection_id": selection_id,
                "waiting_jobs": [item["job_id"] for item in pending],
            }
            self._save(job)
            return
        if len(regions) == 1:
            previews = [
                run.get("preview") for item in related for run in item.get("runs") or []
                if run.get("region") in regions and (run.get("preview") or {}).get("status") == "succeeded"
            ]
            if previews:
                preview = previews[0]
                job["candidate"] = {
                    "status": "succeeded", "selection_id": selection_id,
                    "candidate_id": preview["candidate_id"], "regions": regions,
                    "preview_url": preview["preview_url"],
                }
                job["candidate_preview_url"] = preview["preview_url"]
                self._save(job)
                return
        job["candidate"] = {"status": "running", "selection_id": selection_id}
        self._save(job)
        log.write(
            f"\n=== create council candidate for {len(regions)} selected region(s) ===\n")
        log.flush()
        try:
            manifest = self._candidate_store().create(
                list(regions), target="local",
                selection_id=selection_id, job_id=job["job_id"])
            preview = f"/council-candidates/{manifest['candidate_id']}/rooftop-solar.html"
            job["candidate"] = {
                "status": "succeeded",
                "selection_id": selection_id,
                "candidate_id": manifest["candidate_id"],
                "regions": manifest["regions"],
                "preview_url": preview,
            }
            job["candidate_preview_url"] = preview
        except Exception as exc:  # noqa: BLE001 - persisted as a candidate failure
            job["candidate"] = {
                "status": "failed", "selection_id": selection_id,
                "error": str(exc) if isinstance(exc, ArtifactError) else type(exc).__name__,
            }
        self._save(job)

    def _enqueue(self, jobs: list[dict]) -> None:
        with self.lock:
            lane = self.lanes[jobs[0]["lane"]]
            incoming: set[tuple[str, str]] = set()
            duplicates: set[str] = set()
            for job in jobs:
                for region in job.get("regions") or []:
                    key = (job["target"], region)
                    if key in incoming:
                        duplicates.add(region)
                    incoming.add(key)
            for job_id in ([lane.active] if lane.active else []) + lane.queue + (
                    list(self.remote_lanes) if lane.name == "cloud" else []):
                try:
                    active = self.load(job_id)
                except JobError:
                    continue
                for region in active.get("regions") or []:
                    if (active.get("target", "local"), region) in incoming:
                        duplicates.add(region)
            if duplicates:
                names = ", ".join(sorted(duplicates)[:3])
                suffix = "" if len(duplicates) <= 3 else f" and {len(duplicates) - 3} more"
                raise JobError(f"already queued or running: {names}{suffix}", 409)
            for job in jobs:
                self._save(job)
            lane.queue.extend(job["job_id"] for job in jobs)
            if lane.thread is None or not lane.thread.is_alive():
                lane.thread = threading.Thread(target=self._worker, args=(lane,), daemon=True,
                                               name=f"lane-{lane.name}")
                lane.thread.start()

    def _worker(self, lane: Lane) -> None:
        while True:
            with self.lock:
                if not lane.queue:
                    lane.thread = None
                    return
                job_id = lane.queue.pop(0)
                lane.active = job_id
                lane.cancel_requested = False
            try:
                job = self.load(job_id)
                if lane.name == "local":
                    if job.get("plan_on_start") and not self._plan_default(lane, job):
                        continue
                    self._run_local(lane, job)
                else:
                    if job.get("developer_queue"):
                        remote = Lane("cloud")
                        remote.active = job_id
                        remote.thread = threading.Thread(target=self._observe_developer,
                                                         args=(remote, job), daemon=True)
                        with self.lock:
                            self.remote_lanes[job_id] = remote
                        remote.thread.start()
                    else:
                        while self.remote_lanes:
                            time.sleep(0.1)
                        self._run_cloud(lane, job)
            except Exception:  # noqa: BLE001 - one broken record must not stop the lane
                pass
            finally:
                with self.lock:
                    lane.active = None
                    lane.process = None

    def _observe_developer(self, lane: Lane, job: dict) -> None:
        try:
            self._run_cloud(lane, job)
        finally:
            with self.lock:
                self.remote_lanes.pop(job["job_id"], None)

    def _plan_default(self, lane: Lane, job: dict) -> bool:
        self._begin(job)
        try:
            with (self._job_dir(job["job_id"]) / "stdout.log").open("a", encoding="utf-8") as log:
                if not self._wait_for_region(lane, job, job["regions"][0], log):
                    job["status"] = "cancelled"
                    job["runs"][0]["status"] = "cancelled"
                    self._finish(job)
                    return False
            job["waiting"] = "Planning datasets and checking disk"
            self._save(job)
            estimate = self.default_planner(job["regions"][0])
            if lane.cancel_requested:
                job["status"] = "cancelled"
                job["runs"][0]["status"] = "cancelled"
                self._finish(job)
                return False
            if estimate.get("status") != "ready":
                raise JobError(estimate.get("error") or "Dataset planning failed")
            job["planning_warnings"] = list(estimate.get("warnings") or [])
            for row in estimate.get("regions") or []:
                job["planning_warnings"].extend(row.get("warnings") or [])
            if estimate.get("blockers"):
                raise JobError("; ".join(estimate["blockers"]))
            planned = self._prepare_job(estimate, False, False)
            for key in ("estimate_id", "survey_overrides", "raster_plan", "raster_admission",
                        "raster_plan_sha256", "approved", "estimated_total_s"):
                job[key] = planned[key]
            job["plan_on_start"] = False
            job["waiting"] = None
            self._save(job)
            return True
        except Exception as exc:
            job["status"] = "cancelled" if lane.cancel_requested else "failed"
            job["runs"][0]["status"] = job["status"]
            detail = str(exc) if isinstance(exc, JobError) else type(exc).__name__
            job["error"] = f"Dataset planning failed: {detail}"
            self._finish(job)
            return False

    def _popen(self, cmd: list, log, env: dict | None = None) -> subprocess.Popen:
        return subprocess.Popen(
            [str(c) for c in cmd], cwd=self.root, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1,
            start_new_session=True,
            env={**os.environ, **(env or {}), "PYTHONUNBUFFERED": "1"})

    def _launch(self, lane: Lane, cmd: list, log, env: dict | None = None) -> subprocess.Popen:
        """Start a lane's process; a cancel that arrived just before still stops it."""
        with self.lock:
            lane.process = self._popen(cmd, log, env)
            if lane.cancel_requested:
                threading.Thread(target=self._stop, args=(lane.process,), daemon=True).start()
            return lane.process

    def _stream(self, proc: subprocess.Popen, log, on_line=None) -> int:
        assert proc.stdout is not None
        for line in proc.stdout:
            log.write(line)
            log.flush()
            if on_line:
                on_line(line.rstrip("\n"))
        return proc.wait()

    def _begin(self, job: dict) -> None:
        job["status"] = "running"
        job["started"] = _now()
        job["started_clock"] = time.time()
        self._save(job)

    def _finish(self, job: dict) -> None:
        job["finished"] = _now()
        job["waiting"] = None
        self._finalize_runs(job)
        self._save(job)

    @staticmethod
    def _finalize_runs(job: dict) -> bool:
        from tools.pipeline_webui.common import run_status

        changed = False
        for run in job.get("runs") or []:
            status = run_status(job, run)
            if status != run.get("status"):
                run.update(status=status, finished=job.get("finished") or _now(),
                           error=f"Batch {job['status']}; this area did not complete. See the job log.")
                changed = True
        return changed

    def _wait_for_workspace(self, lane: Lane, job: dict, log) -> bool:
        return self._wait_for_region(lane, job, (job.get("regions") or [None])[0], log)

    def _wait_for_region(self, lane: Lane, job: dict, region: str | None, log) -> bool:
        """Wait for an overlapping CLI/queue build; False if cancelled."""
        announced = False
        while not lane.cancel_requested:
            lock = self.workspace_lock(region)
            if lock:
                from tools.pipeline_queue import recover_stale_workspace
                try:
                    if recover_stale_workspace(lock):
                        log.write("Recovered a stopped build's workspace lock.\n")
                        log.flush()
                        continue
                except Exception as exc:  # noqa: BLE001 - retain the lock and show why
                    log.write(f"Workspace lock recovery needs inspection: {exc}\n")
                    log.flush()
            owner = (read_json(lock / "owner.json", {}) or {}) if lock else None
            if lock is None:
                if announced:
                    job["waiting"] = None
                    self._save(job)
                return True
            if not announced:
                lock_name = lock.relative_to(self.data)
                job["waiting"] = (f"a build holds {lock_name} "
                                  f"(pid {owner.get('pid', '?')}); waiting for it to finish")
                self._save(job)
                log.write(job["waiting"] + "\n")
                log.flush()
                announced = True
            time.sleep(self.lock_poll_s)
        return False

    def _finalize_map(self, lane: Lane, job: dict, regions: list[str], log) -> None:
        """Persist the failing shared-map phase without changing regional results."""
        result = {"status": "running", "exit_code": None, "regions": regions}
        job["final_combine"] = result

        def execute(phase: str, command: list[str], region: str | None = None) -> int:
            result.update(phase=phase, region=region)
            self._save(job)
            tail = ""

            def capture(line: str) -> None:
                nonlocal tail
                tail = (tail + line[:8000] + "\n")[-8000:]

            try:
                code = self._stream(self._launch(lane, command, log), log, capture)
            except (OSError, subprocess.SubprocessError) as exc:
                result.update(status="failed", error=f"{phase.capitalize()} failed: {exc}")
                self._save(job)
                raise
            if code:
                result["error"] = (
                    f"{phase.capitalize()} failed (exit {code})"
                    + (f" for {region}" if region else "")
                    + f". {tail.strip() or 'No command output; inspect the job log.'}")
            return code

        from tools.pipeline import _shared_map_output_lock
        with _shared_map_output_lock():
            log.write(f"\n=== combine {len(regions)} built regions into the map ===\n")
            log.flush()
            code = execute("combine", self.combine_builder(self.python, regions))
            if code == 0 and not lane.cancel_requested:
                terrain_stage = self._job_dir(job["job_id"]) / "terrain-stage"
                shutil.rmtree(terrain_stage, ignore_errors=True)
                terrain_stage.mkdir(parents=True)
                log.write(f"\n=== build shared terrain for {len(regions)} regions ===\n")
                log.flush()
                code = execute("terrain", self.terrain_builder(self.python, regions, terrain_stage))
                if code == 0:
                    terrain_dir = self.data / "terrain"
                    if terrain_dir.exists():
                        shutil.rmtree(terrain_dir)
                    os.replace(terrain_stage, terrain_dir)
            if code == 0 and not lane.cancel_requested:
                for region in regions:
                    log.write(f"\n=== validate combined map for {region} ===\n")
                    log.flush()
                    code = execute("validation", self.validate_builder(self.python, region, self.data), region)
                    if code or lane.cancel_requested:
                        break
        with self.lock:
            lane.process = None
        result.update(exit_code=code, status="cancelled" if lane.cancel_requested
                      else "succeeded" if code == 0 else "failed")
        self._save(job)

    def _run_parallel_local(self, lane: Lane, job: dict) -> None:
        job_dir = self._job_dir(job["job_id"])
        self._begin(job)
        state_lock = threading.Lock()
        log_lock = threading.Lock()

        def execute(index: int, task: dict) -> tuple[int, str]:
            run = job["runs"][index]
            if lane.cancel_requested:
                with state_lock:
                    run["status"] = "cancelled"
                    self._save(job)
                return 130, "cancelled"
            with (job_dir / "stdout.log").open("a", encoding="utf-8") as wait_log:
                if not self._wait_for_region(lane, job, run["region"], wait_log):
                    with state_lock:
                        run["status"] = "cancelled"
                        self._save(job)
                    return 130, "cancelled"
            with state_lock:
                job["current_index"] = index
                run["status"] = "running"
                run["started"] = _now()
                self._save(job)
            command = self.command_builder(self.python, run["region"], task["paid_referee"])
            command.append("--regional-only")
            if not task.get("include_imagery", True):
                command.append("--no-imagery")
            task_file = job_dir / f"task-{index}.json"
            write_json_atomic(task_file, task)
            task_file = str(task_file.resolve())
            env = {
                "SOLAR_RASTER_PLAN_JOB": task_file if task.get("raster_plan") else "",
                "SOLAR_RASTER_PLAN_SHA256": task.get("raster_plan_sha256") or "",
                "SOLAR_RASTER_JOB_BOUNDS_SNAPSHOT": task_file if task.get("raster_admission") else "",
                "SOLAR_RASTER_JOB_BOUNDS": "",
                "SOLAR_EXISTING_RASTER_POLICY": task.get("existing_raster_policy", "reuse_valid"),
                "SOLAR_SURVEY_OVERRIDES": json.dumps(task.get("survey_overrides") or {}),
                "SOLAR_SURVEY_OVERRIDES_B64": "",
            }
            with (job_dir / "stdout.log").open("a", encoding="utf-8") as log:
                with log_lock:
                    log.write(f"\n=== [{index + 1}/{len(job['runs'])}] {run['region']} (parallel) ===\n")
                    log.flush()
                with self.lock:
                    process = self._popen(command, log, env)
                    lane.processes[index] = process
                    cancelled_during_launch = lane.cancel_requested
                if cancelled_during_launch:
                    threading.Thread(target=self._stop, args=(process,), daemon=True).start()
                assert process.stdout is not None
                for line in process.stdout:
                    with log_lock:
                        log.write(line)
                        log.flush()
                    if line.startswith(RUN_DIR_PREFIX):
                        with state_lock:
                            run["run_dir"] = line[len(RUN_DIR_PREFIX):].strip()
                            self._save(job)
                code = process.wait()
                with self.lock:
                    lane.processes.pop(index, None)
            with state_lock:
                run["exit_code"] = code
                run["finished"] = _now()
                run["status"] = ("cancelled" if lane.cancel_requested
                                 else "succeeded" if code == 0 else "failed")
                self._save(job)
            return code, run["status"]

        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=job["workers"]) as pool:
                futures = [pool.submit(execute, index, task)
                           for index, task in enumerate(job["parallel_tasks"])]
                concurrent.futures.wait(futures)
                for future in futures:
                    future.result()
            with (job_dir / "stdout.log").open("a", encoding="utf-8") as log:
                self._finalize_local_previews(job, log)
                if job.get("combine_existing") and any(
                        is_grid_selection_id(run["region"]) for run in job["runs"]
                        if run["status"] == "succeeded"):
                    regions = list(dict.fromkeys(job.get("combine_regions") or [
                        run["region"] for run in job["runs"] if run["status"] == "succeeded"]))
                    self._finalize_map(lane, job, regions, log)
            if job.get("candidate_finalizer"):
                with (job_dir / "stdout.log").open("a", encoding="utf-8") as log:
                    self._finalize_candidate(lane, job, log)
            statuses = [run["status"] for run in job["runs"]]
            previews = [(run.get("preview") or {}) for run in job["runs"]
                        if run["status"] == "succeeded" and not is_grid_selection_id(run["region"])]
            if lane.cancel_requested:
                job["status"] = "cancelled"
            elif all(status == "succeeded" for status in statuses) \
                    and all(preview.get("status") == "succeeded" for preview in previews) \
                    and job["final_combine"]["status"] != "failed" \
                    and (job.get("candidate") or {}).get("status") not in {"failed", "blocked"}:
                job["status"] = "succeeded"
            else:
                job["status"] = "failed"
        except Exception as exc:
            job["status"] = "failed"
            job["error"] = f"parallel job runner failed ({type(exc).__name__}): {exc}"
        finally:
            with self.lock:
                lane.processes.clear()
            self._finish(job)

    def _run_local(self, lane: Lane, job: dict) -> None:
        if job.get("parallel_tasks"):
            return self._run_parallel_local(lane, job)
        job_dir = self._job_dir(job["job_id"])
        if job.get("status") != "running":
            self._begin(job)
        try:
            with (job_dir / "stdout.log").open("a", encoding="utf-8") as log:
                for i, run in enumerate(job["runs"]):
                    if lane.cancel_requested or not self._wait_for_region(lane, job, run["region"], log):
                        run["status"] = "cancelled"
                        continue
                    job["current_index"] = i
                    run["status"] = "running"
                    run["started"] = _now()
                    self._save(job)
                    log.write(f"\n=== [{i + 1}/{len(job['runs'])}] {run['region']} ===\n")
                    log.flush()

                    def on_line(line, run=run):
                        if line.startswith(RUN_DIR_PREFIX):
                            run["run_dir"] = line[len(RUN_DIR_PREFIX):].strip()
                            self._save(job)

                    cmd = self.command_builder(self.python, run["region"], job["paid_referee"])
                    cmd.append("--regional-only")
                    if not job.get("include_imagery", True):
                        cmd.append("--no-imagery")
                    env = {
                        "SOLAR_RASTER_PLAN_JOB": (
                            str((job_dir / "job.json").resolve()) if job.get("raster_plan") else ""),
                        "SOLAR_RASTER_PLAN_SHA256": job.get("raster_plan_sha256") or "",
                        "SOLAR_RASTER_JOB_BOUNDS_SNAPSHOT": (
                            str((job_dir / "job.json").resolve()) if job.get("raster_admission") else ""),
                        "SOLAR_RASTER_JOB_BOUNDS": "",
                        "SOLAR_EXISTING_RASTER_POLICY": job.get("existing_raster_policy", "reuse_valid"),
                        "SOLAR_SURVEY_OVERRIDES": json.dumps(job.get("survey_overrides") or {}),
                        "SOLAR_SURVEY_OVERRIDES_B64": "",
                    }
                    code = self._stream(self._launch(lane, cmd, log, env), log, on_line)
                    with self.lock:
                        lane.process = None
                    run["exit_code"] = code
                    run["finished"] = _now()
                    run["status"] = ("cancelled" if lane.cancel_requested
                                     else "succeeded" if code == 0 else "failed")
                    self._save(job)
                self._finalize_local_previews(job, log)
                if job.get("combine_existing") and (built_grids := [
                        run["region"] for run in job["runs"]
                        if run["status"] == "succeeded" and is_grid_selection_id(run["region"])]):
                    regions = list(dict.fromkeys(job.get("combine_regions") or built_grids))
                    self._finalize_map(lane, job, regions, log)
                if job.get("candidate_finalizer"):
                    self._finalize_candidate(lane, job, log)
            statuses = [r["status"] for r in job["runs"]]
            previews = [(run.get("preview") or {}) for run in job["runs"]
                        if run["status"] == "succeeded" and not is_grid_selection_id(run["region"])]
            if lane.cancel_requested:
                job["status"] = "cancelled"
            elif all(s == "succeeded" for s in statuses) \
                    and all(preview.get("status") == "succeeded" for preview in previews) \
                    and job["final_combine"]["status"] != "failed" \
                    and (job.get("candidate") or {}).get("status") not in {"failed", "blocked"}:
                job["status"] = "succeeded"
            else:
                job["status"] = "failed"
        except Exception as exc:
            job["status"] = "failed"
            job["error"] = f"job runner failed ({type(exc).__name__}): {exc}"
        finally:
            self._finish(job)

    def _run_cloud(self, lane: Lane, job: dict) -> None:
        from tools.pipeline_webui import remote_source_catalog
        from tools import developer_staging

        job_dir = self._job_dir(job["job_id"])
        run = job["runs"][0]
        source_catalog = remote_source_catalog.Collector()
        stage_snapshot = remote_source_catalog.Collector(
            developer_staging.CHUNK, developer_staging.END, developer_staging.validate_snapshot)
        stage_result = remote_source_catalog.Collector(
            developer_staging.RESULT_CHUNK, developer_staging.RESULT_END, lambda value: value)
        def validate_queue(value: dict) -> dict:
            if value.get("request_id") != job.get("developer_queue_id") \
                    or value.get("regions") != job["regions"]:
                raise ValueError("VM queue snapshot differs from the approved request")
            tasks = value.get("tasks")
            if not isinstance(tasks, list) or any(not isinstance(task, dict) for task in tasks) \
                    or [task.get("region") for task in tasks] != job["regions"]:
                raise ValueError("VM queue task inventory differs from the approved areas")
            allowed = {"pending", "running", *TERMINAL}
            if any(task.get("status") not in allowed for task in tasks) \
                    or value.get("status") not in allowed | {"queued", "ready", "finalizing"}:
                raise ValueError("Invalid VM queue status")
            return value
        queue_collector = remote_source_catalog.Collector(
            "DEVELOPER_QUEUE_CHUNK=", "DEVELOPER_QUEUE_END=", validate_queue)
        snapshot_seen = False
        self._begin(job)
        try:
            with (job_dir / "stdout.log").open("a", encoding="utf-8") as log:
                if lane.cancel_requested:
                    run["status"] = "cancelled"
                else:
                    job["current_index"] = 0
                    run["status"] = "running"
                    if job.get("candidate"):
                        job["candidate"]["status"] = "building"
                    run["started"] = _now()
                    self._save(job)
                    action = "staging upload" if job.get("operation") == "developer_staging" else "build"
                    log.write(f"\n=== {job['target']} {action} on the shared VM: "
                              f"{' '.join(job['regions'])} ===\n")
                    log.flush()

                    def on_line(line):
                        nonlocal queue_collector, snapshot_seen
                        if "Developer status unavailable; VM work is retained" in line:
                            job.update(remote_disconnected=True,
                                       error="Connection lost; showing last-known VM status.")
                            self._save(job)
                        if job["target"] == "developer":
                            source_catalog.accept(line)
                            stage_snapshot.accept(line)
                            stage_result.accept(line)
                        before = (job.get("preview_url"), job.get("gate_result"),
                                  job.get("developer_request_id"),
                                  job.get("published_version"), job.get("candidate"))
                        parse_cloud_line(line, job)
                        if before != (job.get("preview_url"), job.get("gate_result"),
                                      job.get("developer_request_id"),
                                      job.get("published_version"), job.get("candidate")):
                            self._save(job)
                        queue_collector.accept(line)
                        if queue_collector.digest is not None:
                            remote = queue_collector.result()
                            snapshot_seen = True
                            job["developer_request_id"] = remote["request_id"]
                            job["remote_status"] = remote["status"]
                            job["remote_disconnected"] = bool(remote.get("service_error"))
                            job["error"] = remote.get("service_error")
                            for item, task in zip(job["runs"], remote["tasks"]):
                                item.update(
                                    status="queued" if task["status"] == "pending" else task["status"],
                                    status_json=task.get("status_json"), error=task.get("error"),
                                    cancel_requested=task.get("cancel_requested", False),
                                    last_activity_at=task.get("last_activity_at"))
                            candidate = job.get("candidate") or {}
                            candidate["status"] = ("running" if remote["status"] == "finalizing"
                                                   else remote["status"])
                            job["candidate"] = candidate
                            self._save(job)
                            queue_collector = remote_source_catalog.Collector(
                                "DEVELOPER_QUEUE_CHUNK=", "DEVELOPER_QUEUE_END=", validate_queue)

                    if job.get("reconnect"):
                        cmd = [self.python, str(self.root / "tools" / "developer_queue_client.py"),
                               "--connection", json.dumps(job["cloud"]),
                               "--request-id", job["developer_request_id"]]
                    elif job.get("candidate_selection_id"):
                        cmd = self.cloud_builder(
                            job["target"], self.python, job["regions"],
                            job["paid_referee"], job["candidate_selection_id"])
                    else:
                        cmd = self.cloud_builder(
                            job["target"], self.python, job["regions"], job["paid_referee"])
                    if job.get("developer_queue") and not job.get("reconnect"):
                        cmd.extend(["--developer-request-id", job["developer_queue_id"]])
                    if not job.get("include_imagery", True):
                        cmd.append("--no-imagery")
                    if job.get("operation") == "developer_staging":
                        handoff_path = (job_dir / "developer-upload.json").resolve()
                        write_json_atomic(handoff_path, {
                            "upload_confirmed": True, "summary": job["developer_staging_summary"]})
                        digest = hashlib.sha256(handoff_path.read_bytes()).hexdigest()
                        cmd.extend(["--developer-upload", str(handoff_path),
                                    "--developer-upload-sha256", digest])
                    if job.get("developer_plans") is not None and not job.get("reconnect"):
                        handoff = {
                            "version": 1, "regions": job["regions"],
                            "raster_plans": job["developer_plans"],
                            "raster_plan_sha256": {
                                region: plan_digest(plan)
                                for region, plan in job["developer_plans"].items()},
                            "rows": job["raster_rows"],
                            "include_imagery": job["include_imagery"],
                            "paid_referee": job["paid_referee"],
                            "existing_raster_policy": job["existing_raster_policy"],
                        }
                        handoff_path = (job_dir / "developer-handoff.json").resolve()
                        write_json_atomic(handoff_path, handoff)
                        digest = hashlib.sha256(handoff_path.read_bytes()).hexdigest()
                        cmd.extend(["--developer-handoff", str(handoff_path),
                                    "--developer-handoff-sha256", digest])
                    overrides = job.get("survey_overrides") or {}
                    if overrides and job.get("developer_plans") is None:
                        encoded = base64.b64encode(
                            json.dumps(overrides, separators=(",", ":")).encode("utf-8")
                        ).decode("ascii")
                        cmd.extend(["--survey-overrides-b64", encoded])
                        if all(not layer_set.get("pointcloud_bulk_url")
                               for layer_set in overrides.values()):
                            cmd.append("--no-pointcloud")
                    env = self.cloud_env() if self.cloud_env else None
                    if job.get("reconnect"):
                        cmd = [self.python, str(self.root / "tools" / "developer_queue_client.py"),
                               "--connection", json.dumps(job["cloud"]),
                               "--request-id", job["developer_request_id"]]
                    code = self._stream(self._launch(lane, cmd, log, env), log, on_line)
                    with self.lock:
                        lane.process = None
                    if job.get("developer_queue") and code == 0 and not snapshot_seen:
                        raise ValueError("Developer build returned no verified VM queue snapshot")
                    if job.get("operation") == "developer_staging" and code == 0 and not lane.cancel_requested:
                        result = stage_result.result()
                        if not isinstance(result, dict) or not isinstance(result.get("submissions"), list):
                            raise ValueError("Developer upload returned no verified submissions")
                        expected = {(row["region_id"], row["staging_id"], row["manifest_sha256"])
                                    for row in job["developer_staging_summary"]["staging"]}
                        actual = {(item.get("region_id"), item.get("staging_id"), item.get("source_manifest_sha256"))
                                  for item in result["submissions"] if isinstance(item, dict)
                                  and item.get("status") == "complete"}
                        if actual != expected or len(result["submissions"]) != len(expected):
                            raise ValueError("Developer upload returned different submissions")
                        job["staging_result"] = result
                    elif job["target"] == "developer" and code == 0 and not lane.cancel_requested:
                        try:
                            catalog = source_catalog.result()
                            if catalog is None:
                                raise ValueError("the build did not return a source catalogue")
                            remote_source_catalog.save(self.data, catalog)
                            job["source_catalogue_captured_at"] = catalog["captured_at"]
                        except (OSError, ValueError) as exc:
                            job["source_catalogue_warning"] = str(exc)
                            log.write(f"WARNING: Developer source catalogue unavailable: {exc}\n")
                            log.flush()
                        try:
                            snapshot = stage_snapshot.result()
                            if snapshot is None or snapshot["candidate_id"] != (job.get("candidate") or {}).get("candidate_id"):
                                raise ValueError("the build did not return its Developer staging snapshot")
                            job["developer_staging_snapshot"] = snapshot
                        except (OSError, ValueError) as exc:
                            job["developer_staging_warning"] = str(exc)
                            log.write(f"WARNING: Developer staging unavailable: {exc}\n")
                            log.flush()
                    run["exit_code"] = code
                    run["finished"] = _now()
                    if not job.get("developer_queue") or not snapshot_seen:
                        run["status"] = ("cancelled" if lane.cancel_requested
                                         else "succeeded" if code == 0 else "failed")
            if job.get("developer_queue") and job.get("developer_request_id"):
                if not snapshot_seen or job.get("remote_status") not in TERMINAL:
                    job.update(status="interrupted", remote_disconnected=True,
                               error="Observer disconnected; VM work retained. Reopen the panel to reconnect.")
                else:
                    job["status"] = job["remote_status"]
                    if code != 0 and job["status"] == "succeeded":
                        job.update(status="interrupted", remote_disconnected=True,
                                   error="VM work succeeded but preview handoff was not fully received; reconnect.")
            else:
                job["status"] = run["status"] if run["status"] != "queued" else "cancelled"
                if job.get("developer_queue") and lane.cancel_requested and run.get("started"):
                    job.update(status="interrupted", remote_disconnected=True,
                               developer_request_id=job["developer_queue_id"],
                               error="Submission/cancellation outcome uncertain; reconnect to inspect the VM request.")
            if job.get("operation") == "developer_staging" and job["status"] == "cancelled":
                job["error"] = ("The VM upload may still be running if the VM was already on; "
                                "check the VM and cloud staging before retrying.")
            if job.get("candidate") and job["candidate"].get("status") != "succeeded":
                job["candidate"]["status"] = (
                    "succeeded" if job["status"] == "succeeded"
                    and job["candidate"].get("candidate_id")
                    else "cancelled" if job["status"] == "cancelled" else "failed")
        except Exception as exc:
            if lane.process is not None and lane.process.poll() is None:
                try:
                    os.killpg(lane.process.pid, signal.SIGHUP)
                    lane.process.wait(timeout=10)
                except ProcessLookupError:
                    pass
                except subprocess.TimeoutExpired:
                    os.killpg(lane.process.pid, signal.SIGKILL)
                    lane.process.wait()
            job["status"] = "interrupted" if job.get("developer_request_id") else "failed"
            job["remote_disconnected"] = bool(job.get("developer_request_id"))
            if job.get("operation") == "developer_staging":
                run["status"] = "failed"
                run["finished"] = _now()
                job["error"] = (str(exc) if isinstance(exc, ValueError)
                                else f"Developer staging job failed ({type(exc).__name__}); see log")
            else:
                job["error"] = f"job runner failed ({type(exc).__name__}): {exc}"
        finally:
            self._finish(job)

    def cancel(self, job_id: str, region: str | None = None) -> dict:
        """Remove a queued job, or stop the running one."""
        job = self.load(job_id)
        if job.get("developer_request_id"):
            if region is not None and region not in job["regions"]:
                raise JobError("Cancellation area is not in this request")
            try:
                result = subprocess.run(developer_control(
                    {key: value for key, value in job["cloud"].items() if value is not None},
                    job["developer_request_id"], "cancel", region),
                    capture_output=True, text=True, timeout=90)
            except (OSError, subprocess.TimeoutExpired) as exc:
                raise JobError("VM cancellation not confirmed; work may still run") from exc
            if result.returncode:
                raise JobError("VM cancellation not confirmed: " +
                               (result.stderr or result.stdout)[-500:])
            return self.load(job_id)
        if region is not None:
            raise JobError("Per-area cancellation requires a submitted Developer request")
        with self.lock:
            for lane in self.lanes.values():
                if job_id in lane.queue:
                    lane.queue.remove(job_id)
                    job["status"] = "cancelled"
                    job["finished"] = _now()
                    for run in job.get("runs", []):
                        run["status"] = "cancelled"
                    self._save(job)
                    return job
            lane = self.remote_lanes.get(job_id) or next(
                (ln for ln in self.lanes.values() if ln.active == job_id), None)
            if lane is None:
                raise JobError("that job is not queued or running", 409)
            lane.cancel_requested = True
            proc = lane.process
        processes = [proc] if proc is not None else []
        with self.lock:
            processes.extend(lane.processes.values())
        for process in set(processes):
            threading.Thread(target=self._stop, args=(process,), daemon=True).start()
        return job

    def _stop(self, proc: subprocess.Popen) -> None:
        for sig, wait in ((signal.SIGINT, self.cancel_grace_s), (signal.SIGTERM, 10.0),
                          (signal.SIGKILL, None)):
            if proc.poll() is not None:
                return
            try:
                if os.name == "posix":
                    os.killpg(proc.pid, sig)
                else:
                    proc.terminate()
            except ProcessLookupError:
                return
            if wait is None:
                break
            try:
                proc.wait(timeout=wait)
                return
            except subprocess.TimeoutExpired:
                continue

    def wait(self, timeout: float | None = None) -> None:
        """Wait for every lane to drain (tests and shutdown)."""
        deadline = None if timeout is None else time.time() + timeout
        for lane in self.lanes.values():
            thread = lane.thread
            if thread:
                thread.join(None if deadline is None else max(deadline - time.time(), 0))
        for lane in list(self.remote_lanes.values()):
            if lane.thread:
                lane.thread.join(None if deadline is None else max(deadline - time.time(), 0))

    # ---- views ---------------------------------------------------------
    def run_status(self, run: dict) -> dict | None:
        if run.get("status_json") is not None and not run.get("run_dir"):
            return run["status_json"]
        if not run.get("run_dir"):
            return None
        path = Path(run["run_dir"])
        path = path if path.is_absolute() else self.root / path
        try:
            path.resolve().relative_to(self.data.resolve())
        except ValueError:
            return None
        return read_json(path / "status.json")

    def view(self, job_id: str) -> dict:
        job = self.load(job_id)
        job = self._view(job, step_weights(self.data), time.time())
        job["active"] = job_id in self.active_jobs().values()
        with self.lock:
            lane = self.lanes.get(job.get("lane") or "local")
            job["queue_position"] = (lane.queue.index(job_id) + 1
                                     if lane and job_id in lane.queue else None)
        return job

    def detach_developer(self, job_id: str) -> None:
        """Close a local observer without cancelling durable VM work."""
        with self.lock:
            lane = self.remote_lanes.get(job_id)
            if lane and lane.process and lane.process.poll() is None:
                try:
                    os.killpg(lane.process.pid, signal.SIGHUP)
                except ProcessLookupError:
                    pass

    def _view(self, job: dict, weights: dict[str, float], now: float) -> dict:
        statuses = [self.run_status(r) for r in job.get("runs", [])]
        activity = [job["started_clock"]] if job.get("started_clock") is not None else []
        job["reports"] = []
        for run, status in zip(job.get("runs", []), statuses):
            run["status_json"] = status
            if run.get("run_dir"):
                path = Path(run["run_dir"])
                path = path if path.is_absolute() else self.root / path
                if path.resolve().is_relative_to(self.data.resolve()):
                    relative = path.resolve().relative_to(self.root.resolve()) \
                        if path.resolve().is_relative_to(self.root.resolve()) else None
                    run["report_url"] = "/" + relative.as_posix() + "/report.md" if relative else None
                    if run["report_url"]:
                        job["reports"].append({"region": run["region"], "url": run["report_url"]})
                    if status:
                        activity.append((path / "status.json").stat().st_mtime)
        log = self._job_dir(job["job_id"]) / "stdout.log"
        if log.exists():
            activity.append(log.stat().st_mtime)
        job["last_activity_at"] = max(activity) if activity else None
        job.update(progress_summary(job, statuses, weights, now))
        return job

    def log(self, job_id: str, offset: int = 0) -> dict:
        path = self._job_dir(job_id) / "stdout.log"
        self.load(job_id)
        try:
            size = path.stat().st_size
        except OSError:
            size = 0
        offset = max(0, min(int(offset), size))
        with (path.open("rb") if size else open(os.devnull, "rb")) as f:
            f.seek(offset)
            chunk = f.read(LOG_CHUNK)
        job = self.load(job_id)
        next_offset = offset + len(chunk)
        return {"text": chunk.decode("utf-8", errors="replace"), "next_offset": next_offset,
                "eof": job.get("status") in TERMINAL and next_offset >= size}
