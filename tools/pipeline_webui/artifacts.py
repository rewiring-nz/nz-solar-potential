"""Asynchronous local staging and release operations for the authenticated web panel."""

from __future__ import annotations

import os
import re
import threading
import tempfile
import uuid
from contextlib import ExitStack
from pathlib import Path

from tools.artifact_common import ArtifactError, artifact_id, now
from tools.regional_staging import StagingStore
from tools.local_releases import AssemblyError, LocalReleases
from tools.council_candidates import CouncilCandidateStore
from tools.cloud_staging import CloudStaging, inventory_hash
from tools.cloud_release import ProductionCandidates
from tools.pipeline_webui.common import read_json, write_json_atomic, web_dir


class Artifacts:
    def __init__(self, data: Path, staging_root: Path | None = None,
                 release_root: Path | None = None, frontend: Path | None = None,
                 python: str | None = None, cloud_staging: CloudStaging | None = None,
                 remote=None):
        self.staging = StagingStore(data, staging_root)
        self.cloud_staging = cloud_staging
        options = {}
        if frontend is not None:
            options["frontend"] = frontend
        if python is not None:
            options["python"] = python
        self.releases = LocalReleases(self.staging, release_root, **options)
        self.production = (ProductionCandidates(
            self.staging, LocalReleases(self.staging, self.staging.data / "cloud_release_candidates", **options),
            remote, cloud_staging)
                           if remote is not None else None)
        self.candidates = CouncilCandidateStore(
            self.staging.data, staging=self.staging, root=None, **options)
        self.operations = web_dir(data) / "artifact_operations"
        self.lock = threading.Lock()
        self.busy = False
        self.current: dict | None = None
        for path in self.operations.glob("*.json"):
            record = read_json(path)
            if isinstance(record, dict) and record.get("status") == "running":
                try:
                    os.kill(int(record["pid"]), 0)
                except (KeyError, TypeError, ValueError, ProcessLookupError):
                    record.update(status="interrupted",
                                  finished_at=now(),
                                  error="Panel stopped during operation; check the artifact lifecycle lock before retrying.")
                    write_json_atomic(path, record)
                except PermissionError:
                    pass  # Another process owns the operation.

    def staging_regions(self) -> set[str]:
        """Regions being staged now, including one whose copy has not yet locked it."""
        with self.lock:
            current = self.current
        if current and current["action"] == "stage":
            pending = {current["value"]}
        elif current and current["action"] in {"stage_batch", "cloud_submit_builds"}:
            pending = set(current["value"].get("regions") or [])
        else:
            pending = set()
        return pending | self.staging.staging_regions()

    def get(self, identifier: str) -> dict:
        record = read_json(self.operations / f"{artifact_id(identifier)}.json")
        if not isinstance(record, dict):
            raise ArtifactError("Unknown operation", 404)
        return record

    def cloud_operations(self) -> list[dict]:
        return self.task_operations({"cloud_submit", "cloud_submit_builds", "cloud_import"})

    def task_operations(self, actions: set[str] | None = None) -> list[dict]:
        actions = actions or {"stage", "stage_batch", "cloud_submit", "cloud_submit_builds", "cloud_import"}
        records = []
        for path in self.operations.glob("*.json"):
            record = read_json(path)
            if isinstance(record, dict) and record.get("action") in actions:
                records.append(record)
        active = [record for record in records if record.get("status") == "running"]
        finished = [record for record in records if record.get("status") != "running"]
        active.sort(key=lambda record: str(record.get("started_at") or ""), reverse=True)
        finished.sort(key=lambda record: str(record.get("finished_at") or record.get("started_at") or ""),
                      reverse=True)
        return active + finished[:50]

    def current_staging(self) -> list[dict]:
        items = self.staging.current_list()
        verified = {}
        operations = []
        for path in self.operations.glob("*.json"):
            record = read_json(path)
            if isinstance(record, dict) and record.get("status") == "succeeded":
                operations.append(record)
        operations.sort(key=lambda record: str(record.get("finished_at") or ""), reverse=True)
        for record in operations:
            stamp = record.get("finished_at") or "verified"
            if record.get("action") == "verify_staged" and record.get("staging_id"):
                verified.setdefault(record["staging_id"], f"verified {stamp}")
            elif record.get("action") == "cloud_submit":
                for submission in (record.get("result") or {}).get("submissions", []):
                    identifier = submission.get("staging_id")
                    if identifier:
                        verified.setdefault(identifier, f"verified locally and remotely {stamp}")
        for item in items:
            if not item.get("error"):
                item["verification"] = verified.get(item.get("staging_id"), "not checked")
        return items

    def start(self, action: str, value: str | dict) -> dict:
        if action not in {"stage", "stage_batch", "verify_staged", "release_create",
                          "release_verify", "release_compare", "release_approve", "release_activate",
                          "release_rollback", "release_policy", "release_cleanup", "release_publish",
                          "cloud_submit", "cloud_submit_builds", "cloud_import", "cloud_catalog",
                          "production_plan", "production_cloud_plan", "production_cloud_assemble",
                          "production_assemble", "production_review", "production_gate", "production_verify"}:
            raise ArtifactError("Unknown operation")
        if (action.startswith(("release_", "production_")) or action in {"stage_batch", "cloud_submit", "cloud_submit_builds", "cloud_import", "cloud_catalog"}) and not isinstance(value, dict):
            raise ArtifactError("Operation request must be an object")
        if action.startswith("production_") and self.production is None:
            raise ArtifactError("Production candidate planning is unavailable", 503)
        if action == "stage_batch" and (not isinstance(value.get("regions"), list) or not value["regions"]):
            raise ArtifactError("Local staging batch needs one or more regions", 400)
        if action == "cloud_submit" and (value.get("upload_confirmed") is not True
                                          or self.cloud_staging is None
                                          or not isinstance(value.get("staging_ids"), list)):
            raise ArtifactError("Cloud submission needs an explicit upload confirmation and configured storage", 400)
        if action == "cloud_submit_builds" and (value.get("upload_confirmed") is not True
                                                 or self.cloud_staging is None
                                                 or not isinstance(value.get("regions"), list)
                                                 or not isinstance(value.get("upload_summary"), dict)):
            raise ArtifactError("Cloud submission needs an explicit upload confirmation and verified build summary", 400)
        if action == "cloud_import":
            artifact_id(value.get("staging_id"))
            digest = value.get("source_manifest_sha256")
            if (value.get("import_confirmed") is not True or self.cloud_staging is None
                    or not isinstance(digest, str) or not re.fullmatch(r"[a-f0-9]{64}", digest)):
                raise ArtifactError("Cloud import needs confirmation and a source manifest SHA-256", 400)
        if action == "cloud_catalog" and ((value.get("catalog_confirmed") is not True
                                           and value.get("automatic") is not True)
                                           or self.cloud_staging is None):
            raise ArtifactError("Cloud inventory needs an automatic or confirmed request and configured storage", 400)
        with self.lock:
            if self.busy:
                raise ArtifactError("Another staging or release operation is running", 409)
            identifier = uuid.uuid4().hex
            record = {"operation_id": identifier, "action": action, "value": value,
                      "status": "running", "started_at": now(), "pid": os.getpid()}
            write_json_atomic(self.operations / f"{identifier}.json", record)
            self.busy = True
            self.current = record
            threading.Thread(target=self._run, args=(record,), daemon=True).start()
            return dict(record)

    def _run(self, record: dict) -> None:
        try:
            action, value = record["action"], record["value"]
            if action.startswith("release_"):
                self._release_operation(record, action, value)
                return
            if action.startswith("production_"):
                if action == "production_plan":
                    result = self.production.plan(value.get("staging_ids"))
                elif action == "production_cloud_plan":
                    result = self.production.plan_cloud(value.get("submissions"))
                elif action == "production_cloud_assemble":
                    if value.get("replacement_confirmation") != "Import and Replace":
                        raise ArtifactError("Type Import and Replace to approve cloud retrieval and replacements")
                    reviewed = self.get(value.get("plan_operation_id"))
                    if reviewed.get("action") != "production_cloud_plan" or reviewed.get("status") != "succeeded":
                        raise ArtifactError("Review a successful cloud production plan first", 409)
                    plan = reviewed.get("result")
                    if not isinstance(plan, dict):
                        raise ArtifactError("Cloud production plan result is invalid", 409)
                    result = self.production.assemble_cloud(
                        plan, plan.get("unverified_replacements"))
                elif action == "production_assemble":
                    if value.get("replacement_confirmation") != "Replace":
                        raise ArtifactError("Type Replace to confirm the listed unverified replacements")
                    reviewed = self.get(value.get("plan_operation_id"))
                    if reviewed.get("action") != "production_plan" or reviewed.get("status") != "succeeded":
                        raise ArtifactError("Review a successful production plan first", 409)
                    plan = reviewed.get("result")
                    if not isinstance(plan, dict):
                        raise ArtifactError("Production plan result is invalid", 409)
                    result = self.production.assemble(plan, plan.get("unverified_replacements"))
                elif action == "production_review":
                    result = self.production.review(value.get("release_id"))
                elif action == "production_gate":
                    result = self.production.gate(
                        value.get("release_id"), value.get("review_reason", ""),
                        value.get("reviewed_regions", []), value.get("reviewed_global", False))
                else:
                    result = self.production.verify_gate(value.get("release_id"))
                record.update(status="succeeded", phase="complete", result=result)
                return
            if action == "cloud_catalog":
                import config
                from tools.pipeline_webui import region_status
                def progress(**state) -> None:
                    record.update(status="running", phase="reading_manifests", progress=state, progress_at=now())
                    write_json_atomic(self.operations / f"{record['operation_id']}.json", record)

                result = self.cloud_staging.catalog(progress=progress)
                model = region_status.current_model()
                for submission in result["submissions"]:
                    submission["freshness"] = region_status.staging_freshness(
                        submission.get("summary") if submission.get("importable") is not False else None,
                        model, config.PV_ASSUMPTIONS)
                result["freshness_checked_at"] = now()
                record.update(status="succeeded", phase="complete", result=result)
                return
            if action == "cloud_submit":
                def progress(phase: str, **state) -> None:
                    record.update(status="running", phase=phase, progress_at=now(), **state)
                    write_json_atomic(self.operations / f"{record['operation_id']}.json", record)

                result = self.cloud_staging.submit(value["staging_ids"], progress, require_current=True)
                record.update(status="succeeded", phase="complete", result=result)
                return
            if action == "cloud_import":
                record["phase"] = "importing"
                write_json_atomic(self.operations / f"{record['operation_id']}.json", record)
                manifest = self.cloud_staging.import_submission(
                    value["staging_id"], value["source_manifest_sha256"])
                record.update(status="succeeded", phase="complete", result={
                    "staging_id": manifest["staging_id"], "region_id": manifest["region_id"]})
                return
            if action == "cloud_submit_builds":
                def progress(phase: str, **state) -> None:
                    record.update(status="running", phase=phase, progress_at=now(), **state)
                    write_json_atomic(self.operations / f"{record['operation_id']}.json", record)

                if self.cloud_staging.build_upload_summary(value["regions"]) != value["upload_summary"]:
                    raise ArtifactError("Build outputs changed after confirmation; review the upload again", 409)
                self.operations.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(prefix="cloud-upload-", dir=self.operations) as temporary:
                    scratch = StagingStore(self.staging.data, Path(temporary) / "copies")
                    with ExitStack() as locks:
                        for region in sorted(value["regions"]):
                            locks.enter_context(self.staging.region_lock(region))
                        manifests = scratch.stage_many(value["regions"], progress=lambda region, done, total:
                            progress("staging", region_id=region, completed_regions=done, region_count=total))
                    for manifest, approved in zip(manifests, value["upload_summary"]["staging"]):
                        fingerprint = inventory_hash(manifest["artifacts"])
                        if manifest["region_id"] != approved["region_id"] or fingerprint != approved["inventory_sha256"]:
                            raise ArtifactError("Build outputs changed after confirmation; review the upload again", 409)
                    cloud = CloudStaging(scratch, self.cloud_staging.bucket, self.cloud_staging.cost_model,
                                         runner=self.cloud_staging._runner, gcloud=self.cloud_staging._gcloud)
                    result = cloud.submit([manifest["staging_id"] for manifest in manifests], progress)
                record.update(status="succeeded", phase="complete", result=result)
                return
            if action == "stage_batch":
                def progress(region: str, completed: int, total: int) -> None:
                    record.update(status="running", phase="staging", region_id=region,
                                  completed_regions=completed, region_count=total, progress_at=now())
                    write_json_atomic(self.operations / f"{record['operation_id']}.json", record)

                manifests = self.staging.stage_many(value["regions"], progress=progress)
                record.update(status="succeeded", phase="complete",
                              result={"regions": [manifest["region_id"] for manifest in manifests],
                                      "staging_ids": [manifest["staging_id"] for manifest in manifests],
                                      "generation": self.staging.current()["generation"]})
                return
            manifest = self.staging.stage(value) if action == "stage" else self.staging.verify(value)
            record.update(status="succeeded", staging_id=manifest["staging_id"],
                          region_id=manifest.get("region_id"),
                          artifact_count=len(manifest["artifacts"]),
                          bytes=sum(item["bytes"] for item in manifest["artifacts"]))
        except (ArtifactError, OSError, ValueError) as exc:
            record.update(status="failed", error=str(exc))
            if isinstance(exc, AssemblyError):
                record["failed_release_id"] = exc.release_id
        except Exception as exc:
            record.update(status="failed", error=f"Unexpected operation error ({type(exc).__name__})")
        finally:
            record["finished_at"] = now()
            # The finished record and the cleared busy flag change together:
            # a client that reads "failed"/"succeeded" from the record file and
            # at once stages, summarises or starts again must not be refused as
            # "already being staged". Readers of `current` take this lock, so
            # once the file shows the outcome they wait until it is cleared.
            try:
                with self.lock:
                    try:
                        write_json_atomic(self.operations / f"{record['operation_id']}.json", record)
                    finally:
                        self.busy = False
                        self.current = None
            finally:
                # Staged and live state feed the tree and map colours.
                from tools.pipeline_webui import region_status
                region_status.invalidate()

    def _release_operation(self, record: dict, action: str, value: dict) -> None:
        store = self.releases
        if action == "release_create":
            result = store.create(value.get("staging_ids"), value.get("generation"))
        elif action == "release_rollback":
            result = store.rollback(value.get("generation"))
        elif action == "release_policy":
            result = store.set_policy(value.get("policy"))
        elif action == "release_cleanup":
            if type(value.get("apply", False)) is not bool:
                raise ArtifactError("apply must be a boolean")
            result = store.cleanup(value.get("apply", False))
        else:
            identifier = artifact_id(value.get("release_id"))
            if action == "release_verify":
                manifest = store.verify(identifier)
                result = {"release_id": identifier, "verified": True,
                          "artifacts": len(manifest["site_inventory"])}
            elif action == "release_compare":
                result = store.compare(identifier)
            elif action in {"release_approve", "release_publish"}:
                reason = value.get("reason", "")
                if not isinstance(reason, str):
                    raise ArtifactError("Review reason must be text")
                method = store.publish if action == "release_publish" else store.approve
                result = method(identifier, value.get("generation"), reason)
            else:
                result = store.activate(identifier, value.get("generation"))
        if action == "release_create":
            result = {"release_id": result["release_id"], "region_builds": result["region_builds"],
                      "warnings": result["warnings"]}
        record.update(status="succeeded", result=result)
