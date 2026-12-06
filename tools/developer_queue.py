"""Durable single-VM Developer submissions using the shared regional queue."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.local_queue import Coordinator, QueueClient, QueueError, TERMINAL, atomic_json
from src.region_ids import file_slug, validate
from tools import developer_build
from tools.artifact_common import ArtifactError
from tools.pipeline_queue import make_task, process_group_stopped, provenance, stop_process
from tools.local_releases import read_document

CHUNK = "DEVELOPER_QUEUE_CHUNK="
END = "DEVELOPER_QUEUE_END="
REQUEST_ID = re.compile(r"[a-f0-9]{32}")


class DeveloperQueue:
    def __init__(self, root: Path = ROOT):
        self.root = root.resolve()
        self.directory = self.root / "data" / "developer_queue"
        self.requests = self.directory / "requests"
        self.queue = self.directory / "regional"

    @contextmanager
    def locked(self):
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / "submissions.lock").open("a+b") as stream:
            fcntl.flock(stream, fcntl.LOCK_EX)
            yield

    def path(self, identifier: str) -> Path:
        if not isinstance(identifier, str) or not REQUEST_ID.fullmatch(identifier):
            raise ValueError("Developer queue request ID must be 32 lowercase hex characters")
        return self.requests / identifier

    def request_records(self) -> list[dict]:
        if not self.requests.exists():
            return []
        records = []
        for directory in self.requests.iterdir():
            self.path(directory.name)
            records.append(read_document(directory / "request.json"))
        return records

    def submit(self, identifier: str, regions: list[str], user: str,
               selection_id: str | None, paid: bool, imagery: bool,
               handoff: Path | None, sha256: str | None) -> dict:
        if not regions or len(regions) > 5000 or len(set(regions)) != len(regions):
            raise ValueError("Select between one and 5000 distinct regions")
        for region in regions:
            validate(region)
        if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,37}[a-z0-9])?", user):
            raise ValueError("Invalid Developer preview alias")
        if (handoff is None) != (sha256 is None):
            raise ValueError("Developer handoff and digest are both required")
        source = {"regions": regions, "user": user, "selection_id": selection_id,
                  "paid": paid, "imagery": imagery, "handoff_sha256": sha256}
        if handoff is not None and hashlib.sha256(handoff.read_bytes()).hexdigest() != sha256:
            raise ValueError("Developer handoff digest differs")
        with self.locked():
            directory = self.path(identifier)
            if directory.exists():
                record = read_document(directory / "request.json")
                if record["source"] != source:
                    raise ValueError("Developer request ID already belongs to another submission")
                return record
            environments = (developer_build.prepare_handoff(handoff, sha256, regions, paid, imagery)
                            if handoff is not None else {})
            tasks = []
            for region in regions:
                env = dict(os.environ)
                env.update(environments.get(region, {}))
                task = make_task(self.root, region, sys.executable, no_open_browser=True,
                                 no_preview_server=True, paid_referee=paid,
                                 include_imagery=imagery, regional_only=True, environment=env)
                task["id"] = uuid.uuid5(uuid.UUID(identifier), region).hex
                tasks.append(task)
            pending = self.request_records()
            snapshots = [self.status(record["request_id"]) for record in pending]
            busy = {task["region"] for snapshot in snapshots for task in snapshot["tasks"]
                    if task["status"] not in TERMINAL or snapshot["status"] not in TERMINAL}
            if busy.intersection(regions):
                raise ValueError("Developer areas are already queued or running: " +
                                 ", ".join(sorted(busy.intersection(regions))))
            revision = tasks[0]["provenance"]["commit"]
            if any(task["provenance"] != tasks[0]["provenance"] for task in tasks):
                raise ValueError("Developer code changed during submission")
            record = {"version": 1, "request_id": identifier, "source": source,
                      "commit": revision, "submitted_at": time.time(), "tasks": tasks}
            directory.mkdir(parents=True)
            atomic_json(directory / "request.json", record)
            atomic_json(directory / "status.json", {
                "request_id": identifier, "regions": regions, "status": "queued", "tasks": [
                    {"id": task["id"], "region": task["region"], "status": "pending"}
                    for task in tasks]})
            return record

    def status(self, identifier: str) -> dict:
        directory = self.path(identifier)
        record = read_document(directory / "request.json")
        path = directory / "status.json"
        if path.exists():
            return read_document(path)
        return {"request_id": identifier, "regions": record["source"]["regions"], "status": "queued", "tasks": [
            {"id": task["id"], "region": task["region"], "status": "pending"}
            for task in record["tasks"]]}

    def cancel(self, identifier: str, region: str | None = None) -> None:
        with self.locked():
            directory = self.path(identifier)
            request = read_document(directory / "request.json")
            selected = [task["id"] for task in request["tasks"]
                        if region is None or task["region"] == region]
            if not selected:
                raise ValueError("Area is not in this Developer submission")
            path = directory / "cancel.json"
            value = read_document(path) if path.exists() else {"tasks": []}
            atomic_json(path, {"tasks": sorted(set(value["tasks"]) | set(selected))})

    def _snapshot(self, request: dict, records: dict) -> dict:
        directory = self.path(request["request_id"])
        previous = self.status(request["request_id"])
        previous_tasks = {task["id"]: task for task in previous["tasks"]}
        tasks = []
        for task in request["tasks"]:
            record = records.get(task["id"], {"status": "pending"})
            item = {"id": task["id"], "region": task["region"], "status": record["status"],
                    "cancel_requested": bool(record.get("cancel_requested")),
                    "error": record.get("error")}
            attempt = record.get("attempt")
            if attempt:
                log = self.queue / "attempts" / f"{task['id']}-{attempt}.log"
                if log.exists():
                    item["last_activity_at"] = log.stat().st_mtime
                    run_dir = previous_tasks.get(task["id"], {}).get("run_dir")
                    with log.open("rb") as stream:
                        first = stream.read(65536)
                        stream.seek(max(0, log.stat().st_size - 65536))
                        text = (first + stream.read()).decode("utf-8", errors="replace")
                    matches = re.findall(r"PIPELINE_RUN_DIR=(.+)", text)
                    if matches or run_dir:
                        run = Path(run_dir or matches[0].strip())
                        run = run if run.is_absolute() else self.root / run
                        if run.resolve().is_relative_to((self.root / "data").resolve()):
                            item["run_dir"] = str(run)
                            status = run / "status.json"
                            if status.exists():
                                item["status_json"] = read_document(status)
            tasks.append(item)
        complete = all(item["status"] in TERMINAL for item in tasks)
        failed = any(item["status"] != "succeeded" for item in tasks)
        status = (("cancelled" if any(item["status"] == "cancelled" for item in tasks)
                   else "interrupted" if any(item["status"] == "interrupted" for item in tasks)
                   else "failed" if failed else "ready") if complete else
                  "running" if any(item["status"] == "running" for item in tasks) else "queued")
        if previous["status"] in {"finalizing", *TERMINAL}:
            status = previous["status"]
        snapshot = {**previous, "status": status, "tasks": tasks}
        atomic_json(directory / "status.json", snapshot)
        return snapshot

    def serve(self, idle_seconds: float = 15) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        with (self.directory / "service.lock").open("a+b") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return
            worker = None
            finalizer = None
            finalizer_log = None
            finalizing_request = None
            owner = self.directory / "owner.json"
            if owner.exists():
                raise QueueError("Previous Developer ownership is retained; recover after stopping consumers")
            atomic_json(owner, {"pid": os.getpid(), "children": []})
            try:
                with Coordinator(self.queue, preserve_pending=True) as coordinator:
                    client = QueueClient(self.queue)
                    idle_since = time.monotonic()
                    while True:
                        with self.locked():
                            requests = sorted(self.request_records(),
                                              key=lambda record: (record["submitted_at"], record["request_id"]))
                            records = {r["task"]["id"]: r for r in client.call("status")["tasks"]}
                            for request in requests:
                                directory = self.path(request["request_id"])
                                for task in request["tasks"]:
                                    if task["id"] not in records:
                                        client.call("submit", task=task)
                                cancel = directory / "cancel.json"
                                if cancel.exists():
                                    for identifier in read_document(cancel)["tasks"]:
                                        client.call("cancel", id=identifier)
                            records = {r["task"]["id"]: r for r in client.call("status")["tasks"]}
                            snapshots = [(request, self._snapshot(request, records)) for request in requests]
                        if worker is not None and worker.poll() is not None:
                            if any(r["status"] == "running" for r in records.values()):
                                raise QueueError("Developer worker exited with a running claim; recover before restarting")
                            worker = None
                            atomic_json(owner, {"pid": os.getpid(), "children":
                                               [finalizer.pid] if finalizer else []})
                        if worker is None and any(r["status"] == "pending" for r in records.values()):
                            worker = subprocess.Popen(
                                [sys.executable, "-m", "tools.pipeline_queue", "worker",
                                 "--queue-dir", str(self.queue), "--worker", "developer-vm"],
                                cwd=self.root, start_new_session=True)
                            atomic_json(owner, {"pid": os.getpid(), "children":
                                               [worker.pid] + ([finalizer.pid] if finalizer else [])})
                        if finalizer is not None:
                            directory = self.path(finalizing_request)
                            cancelled = (directory / "cancel.json").exists()
                            if cancelled and finalizer.poll() is None:
                                stop_process(finalizer)
                            if finalizer.poll() is not None:
                                if not process_group_stopped(finalizer.pid):
                                    raise QueueError("Preview consumers survive their leader; ownership retained")
                                code = finalizer.wait()
                                finalizer_log.close()
                                finalizer_log = None
                                snapshot = self.status(finalizing_request)
                                snapshot.update(status="succeeded" if code == 0 else (
                                    "interrupted" if cancelled else "failed"),
                                                error=None if code == 0 else
                                                "Preview failed or cancelled; inspect preview.log")
                                atomic_json(directory / "status.json", snapshot)
                                finalizing_request = None
                                finalizer = None
                                atomic_json(owner, {"pid": os.getpid(), "children":
                                                   [worker.pid] if worker else []})
                        if finalizer is None:
                            ready = next(((request, snapshot) for request, snapshot in snapshots
                                          if snapshot["status"] == "ready"), None)
                            if ready:
                                request, snapshot = ready
                                directory = self.path(request["request_id"])
                                snapshot["status"] = "finalizing"
                                atomic_json(directory / "status.json", snapshot)
                                finalizing_request = request["request_id"]
                                command = [sys.executable, str(ROOT / "tools/developer_queue.py"),
                                           "finalize", "--request-id", finalizing_request]
                                finalizer_log = (directory / "preview.log").open("w")
                                finalizer = subprocess.Popen(
                                    command, cwd=self.root, stdout=finalizer_log,
                                    stderr=subprocess.STDOUT, start_new_session=True)
                                atomic_json(owner, {"pid": os.getpid(), "children":
                                                   ([worker.pid] if worker else []) + [finalizer.pid]})
                        busy = worker is not None or finalizer is not None or any(
                            self.status(r["request_id"])["status"] in {"queued", "running", "ready"}
                            for r in requests)
                        if busy:
                            idle_since = time.monotonic()
                        elif time.monotonic() - idle_since >= idle_seconds:
                            return
                        time.sleep(0.2)
            finally:
                for child in (worker, finalizer):
                    if child is not None:
                        stop_process(child)
                        if not process_group_stopped(child.pid):
                            raise QueueError("Developer child process group survives; ownership retained")
                if finalizer_log is not None:
                    finalizer_log.close()
                for path in self.requests.glob("*/status.json"):
                    status = read_document(path)
                    if status["status"] == "finalizing":
                        status.update(status="interrupted", error="Preview outcome uncertain; inspect preview.log before retrying")
                        atomic_json(path, status)
                owner.unlink(missing_ok=True)

    def recover(self) -> None:
        """Refuse recovery while any recorded consumer could still be alive."""
        from tools.pipeline_queue import recover_stale_workspace
        with self.locked():
            owner = self.directory / "owner.json"
            if owner.exists():
                record = read_document(owner)
                for pid in [record["pid"], *record["children"]]:
                    if not process_group_stopped(pid):
                        raise QueueError(f"Developer process/group {pid} is still alive; recovery refused")
                    try:
                        os.kill(pid, 0)
                    except ProcessLookupError:
                        pass
                    else:
                        raise QueueError(f"Developer process {pid} is still alive; recovery refused")
            coordinator = self.queue / "coordinator.lock"
            if coordinator.exists():
                record = read_document(coordinator / "owner.json")
                try:
                    os.kill(record["pid"], 0)
                except ProcessLookupError:
                    pass
                else:
                    raise QueueError("Developer coordinator is still running")
            for request in self.requests.glob("*/request.json"):
                for task in read_document(request)["tasks"]:
                    lock = self.root / "data" / "pipeline-region-locks" / file_slug(task["region"])
                    if lock.exists() and not recover_stale_workspace(lock):
                        raise QueueError(f"Developer workspace lock cannot be recovered: {lock}")
            if coordinator.exists():
                (coordinator / "owner.json").unlink()
                coordinator.rmdir()
            owner.unlink(missing_ok=True)
            for path in self.requests.glob("*/status.json"):
                value = read_document(path)
                if value["status"] == "finalizing":
                    value.update(status="interrupted", error="Preview outcome uncertain; inspect preview.log")
                    atomic_json(path, value)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("submit", "serve", "status", "cancel", "recover", "finalize"))
    parser.add_argument("--request-id")
    parser.add_argument("--regions")
    parser.add_argument("--region")
    parser.add_argument("--user")
    parser.add_argument("--selection-id")
    parser.add_argument("--paid-referee", action="store_true")
    parser.add_argument("--no-imagery", action="store_true")
    parser.add_argument("--handoff", type=Path)
    parser.add_argument("--handoff-sha256")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--commit")
    parser.add_argument("--workspace-lock-fd", type=int)
    args = parser.parse_args()
    queue = DeveloperQueue()
    if args.action == "submit":
        if args.commit and provenance(ROOT)["commit"] != args.commit:
            raise QueueError("Developer workspace revision differs from the approved pushed code")
        queue.submit(args.request_id, (args.regions or "").split(), args.user, args.selection_id,
                     args.paid_referee, not args.no_imagery, args.handoff, args.handoff_sha256)
        if args.workspace_lock_fd is not None:
            fcntl.flock(args.workspace_lock_fd, fcntl.LOCK_UN)
            os.close(args.workspace_lock_fd)
        log = queue.directory / "service.log"
        with log.open("a") as output:
            service = None
            print(f"DEVELOPER_REQUEST_ID={args.request_id}", flush=True)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if service is None or service.poll() is not None:
                    service = subprocess.Popen(
                        ["bash", str(ROOT / "tools/developer_workspace.sh"), "--serve"],
                        cwd=ROOT, stdin=subprocess.DEVNULL, stdout=output,
                        stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    ids = {r["task"]["id"] for r in QueueClient(queue.queue).call("status")["tasks"]}
                    if {task["id"] for task in queue.status(args.request_id)["tasks"]} <= ids:
                        break
                except (OSError, ValueError, QueueError):
                    pass
                time.sleep(0.1)
            else:
                raise QueueError("Submission persisted but worker service is unavailable; inspect service.log")
    elif args.action == "serve":
        queue.serve()
    elif args.action == "recover":
        queue.recover()
    elif args.action == "cancel":
        queue.cancel(args.request_id, args.region)
    elif args.action == "finalize":
        record = read_document(queue.path(args.request_id) / "request.json")
        if provenance(ROOT) != record["tasks"][0]["provenance"]:
            raise QueueError("Developer code changed before finalization")
        source = record["source"]
        developer_build.finalize(source["regions"], source["user"], source["selection_id"])
    else:
        from tools.pipeline_webui.remote_source_catalog import encode
        value = queue.status(args.request_id)
        service_error = None
        if value["status"] not in TERMINAL:
            try:
                QueueClient(queue.queue).call("status")
            except (OSError, QueueError, ValueError) as exc:
                service_error = f"VM queue service unavailable: {exc}; request retained"
                value["service_error"] = service_error
        for line in encode(value, CHUNK, END):
            print(line, flush=True)
        log = queue.path(args.request_id) / "preview.log"
        remaining = False
        if log.exists():
            with log.open("rb") as stream:
                stream.seek(max(0, args.offset))
                chunk = stream.read(128 * 1024)
                remaining = bool(stream.read(1))
                if remaining or value["status"] not in TERMINAL:
                    end = chunk.rfind(b"\n") + 1
                    if not end and len(chunk) >= 128 * 1024:
                        raise QueueError("Preview log contains an oversized unterminated line")
                    chunk = chunk[:end]
            print(chunk.decode("utf-8", errors="replace"), end="", flush=True)
            print(f"\nDEVELOPER_LOG_OFFSET={max(0, args.offset) + len(chunk)}", flush=True)
        print("DEVELOPER_QUEUE_STATUS=" + ("finalizing" if remaining else value["status"]), flush=True)
        if service_error:
            print("DEVELOPER_SERVICE_UNAVAILABLE=" + service_error, flush=True)
    return 0


if __name__ == "__main__":
    def interrupted(_signum, _frame):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit(130)
    except (ArtifactError, QueueError, OSError, ValueError, TypeError, KeyError,
            subprocess.SubprocessError) as exc:
        print(f"Developer queue failed: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
