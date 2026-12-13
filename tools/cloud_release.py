"""Prepare a production-coverage candidate from verified imported staging copies."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.artifact_common import ArtifactError, artifact_id, inventory, now
from tools.local_releases import LocalReleases, atomic_document, digest, read_document
from tools.pipeline_webui.remote_catalog import RemoteCatalog
from tools.cloud_staging import CloudStaging, inventory_hash
from tools.regional_staging import StagingStore, manifest_hash


class ProductionCandidates:
    """Assemble complete staged regions against a pinned production snapshot."""

    def __init__(self, staging: StagingStore, releases: LocalReleases, remote: RemoteCatalog,
                 cloud_staging: CloudStaging | None = None):
        self.staging = staging
        self.releases = releases
        self.remote = remote
        self.cloud_staging = cloud_staging

    def plan_cloud(self, submissions: list[dict]) -> dict:
        """Plan a partial production update, carrying only VM outputs matching live summaries."""
        if self.cloud_staging is None:
            raise ArtifactError("Cloud production staging is not configured", 503)
        if (not isinstance(submissions, list) or not submissions or len(submissions) > 100
                or any(not isinstance(item, dict) for item in submissions)):
            raise ArtifactError("Select between one and 100 remote submissions")
        requested = {}
        for item in submissions:
            identifier = artifact_id(item.get("staging_id"))
            sha = item.get("source_manifest_sha256")
            if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha):
                raise ArtifactError("Each submission needs its source manifest SHA-256")
            if identifier in requested:
                raise ArtifactError("A cloud submission was selected more than once")
            requested[identifier] = sha

        catalog = self.cloud_staging.catalog()
        available = {row["staging_id"]: row for row in catalog["submissions"]}
        selected = {}
        for identifier, sha in requested.items():
            row = available.get(identifier)
            if row is None or row["source_manifest_sha256"] != sha:
                raise ArtifactError(f"Cloud submission {identifier} is missing, invalid or changed", 409)
            if row.get("importable") is False:
                raise ArtifactError(f"Cloud submission {identifier} has no original source manifest; upload it again", 409)
            region = row["region_id"]
            if region in selected:
                raise ArtifactError(f"Choose only one cloud submission for {region}", 409)
            selected[region] = {
                "kind": "submission", "staging_id": identifier,
                "source_manifest_sha256": sha, "bytes": row["bytes"],
            }

        baseline = self.remote.live_published_regions()
        if not baseline.get("checkout_matches_live"):
            raise ArtifactError("The VM checkout does not match the live production configuration", 409)
        live_regions = set(baseline["regions"])
        region_sources = dict(selected)
        for region in sorted(live_regions - selected.keys()):
            raw, published_summary = self.remote.published_region_summary(
                baseline["data_base"], region)
            source = self.staging.data / "out" / region
            summary_path = source / "summary.json"
            if not summary_path.is_file() or summary_path.is_symlink():
                raise ArtifactError(
                    f"{region} has no safe emitted output on the shared VM; stage it for this candidate", 409)
            if summary_path.read_bytes() != raw:
                raise ArtifactError(
                    f"{region} on the shared VM does not match its live production summary; stage it", 409)
            summary = self.releases._regional_summary(source, region)
            if summary != published_summary:
                raise ArtifactError(f"{region}: shared-VM output summary differs from production", 409)
            files = inventory(source)
            region_sources[region] = {
                "kind": "live-carry", "summary_sha256": digest(summary_path),
                "inventory_sha256": inventory_hash(files),
                "bytes": sum(item["bytes"] for item in files),
            }

        import_estimate = self.cloud_staging.estimate_import([
            {"staging_id": source["staging_id"],
             "source_manifest_sha256": source["source_manifest_sha256"],
             "bytes": source["bytes"]}
            for source in selected.values()
        ])
        all_regions = sorted(region_sources)
        if any(a != b and b.startswith(a + "/") for a in all_regions for b in all_regions):
            raise ArtifactError("Overlapping parent/child region namespaces cannot be assembled", 409)
        replacements = sorted(live_regions & selected.keys())
        return {
            "mode": "cloud-overlay-v1",
            "baseline": {"data_base": baseline["data_base"], "data_version": baseline["data_version"],
                         "regions": sorted(live_regions)},
            "submissions": [{"staging_id": identifier, "source_manifest_sha256": sha}
                            for identifier, sha in sorted(requested.items())],
            "import_estimate": import_estimate,
            "regions": dict(sorted(region_sources.items())),
            "unverified_replacements": replacements,
            "warnings": [
                "Staged submissions replace their selected regions and are not proven identical to production.",
                "Untouched regions are carried from the VM only when their emitted summary exactly matches "
                "the live published summary and their regional output contract passes.",
                "Terrain and markup are not included; 3D is disabled.",
            ],
        }

    def assemble_cloud(self, plan: dict, confirmed_replacements: list[str]) -> dict:
        """Import pinned remote inputs and assemble the overlay on the shared build VM."""
        if not isinstance(plan, dict) or plan.get("mode") != "cloud-overlay-v1":
            raise ArtifactError("Provide a reviewed cloud production plan")
        if self.plan_cloud(plan.get("submissions")) != plan:
            raise ArtifactError("Production or staged inputs changed; review the plan again", 409)
        if (not isinstance(confirmed_replacements, list)
                or any(not isinstance(region, str) for region in confirmed_replacements)
                or sorted(confirmed_replacements) != plan["unverified_replacements"]):
            raise ArtifactError("Confirm every unverified production replacement", 409)
        state = self.releases.state()
        if state["active"] is not None:
            raise ArtifactError("Production candidate assembly requires an inactive release store", 409)

        temporary_parent = self.staging.data / ".cloud-production-inputs"
        temporary_parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix="candidate-", dir=temporary_parent) as temporary:
            scratch = StagingStore(self.staging.data, Path(temporary) / "staging")
            cloud = CloudStaging(scratch, self.cloud_staging.bucket, self.cloud_staging.cost_model,
                                 runner=self.cloud_staging._runner, gcloud=self.cloud_staging._gcloud)
            selected_ids = {}
            for submission in plan["submissions"]:
                manifest = cloud.import_submission(
                    submission["staging_id"], submission["source_manifest_sha256"])
                selected_ids[manifest["region_id"]] = manifest["staging_id"]

            identifiers = dict(selected_ids)
            for region, source in plan["regions"].items():
                if source["kind"] != "live-carry":
                    continue
                identifier = uuid.uuid4().hex
                origin = self.staging.data / "out" / region
                before = inventory(origin)
                if (inventory_hash(before) != source["inventory_sha256"]
                        or digest(origin / "summary.json") != source["summary_sha256"]):
                    raise ArtifactError(f"{region}: shared-VM output changed; review the plan again", 409)
                staged = scratch.root / identifier
                partial = scratch.root / f".incomplete-{identifier}"
                partial.mkdir(parents=True)
                artifacts = partial / "artifacts"
                artifacts.mkdir()
                for item in before:
                    target = artifacts / item["path"]
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.link(origin / item["path"], target)
                if inventory(artifacts) != before or inventory(origin) != before:
                    raise ArtifactError(f"{region}: output changed while preparing candidate inputs", 409)
                summary = json.loads((artifacts / "summary.json").read_text(encoding="utf-8"))
                atomic_document(partial / "manifest.json", {
                    "schema_version": 2, "staging_id": identifier, "region_id": region,
                    "staged_at": now(), "built_at": summary.get("built_at"),
                    "producer_ref": summary.get("git"), "summary": summary,
                    "artifacts": before, "scope": "production-baseline-carry",
                })
                scratch._verify(partial, identifier)
                partial.rename(staged)
                scratch._set_current_many({region: identifier})
                identifiers[region] = identifier

            if self.plan_cloud(plan["submissions"]) != plan:
                raise ArtifactError("Production or staged inputs changed during assembly; review again", 409)
            builder = LocalReleases(
                scratch, self.releases.root, frontend=self.releases.frontend,
                python=self.releases.python, assembler=self.releases.assembler)
            candidate = builder.create([identifiers[r] for r in sorted(identifiers)], state["generation"])

        self._verify_cloud_candidate(candidate, plan)
        identifier = candidate["release_id"]
        record = {
            "version": 1, "release_id": identifier,
            "manifest_sha256": digest(self.releases.path(identifier) / "manifest.json"),
            "plan": plan, "confirmed_replacements": sorted(confirmed_replacements),
        }
        atomic_document(self.releases.root / "production-plans" / f"{identifier}.json", record)
        if self.plan_cloud(plan["submissions"]) != plan:
            raise ArtifactError("Production or staged inputs changed after assembly; review again", 409)
        return record

    def _verify_cloud_candidate(self, candidate: dict, plan: dict) -> None:
        sources = plan["regions"]
        if set(candidate["region_builds"]) != set(sources):
            raise ArtifactError("Candidate region coverage differs from the reviewed plan", 409)
        for region, source in sources.items():
            build = candidate["region_builds"][region]
            if source["kind"] == "submission":
                if (build.get("staging_id") != source["staging_id"]
                        or build.get("manifest_sha256") != source["source_manifest_sha256"]):
                    raise ArtifactError(f"{region}: candidate does not contain its pinned submission", 409)
            elif source["kind"] == "live-carry":
                _, published_summary = self.remote.published_region_summary(
                    plan["baseline"]["data_base"], region)
                if candidate["summaries"].get(region) != published_summary:
                    raise ArtifactError(f"{region}: candidate changed a carried production summary", 409)
            else:
                raise ArtifactError(f"{region}: candidate plan has an unknown source kind", 409)

    def _current_plan(self, plan: dict) -> dict:
        if plan.get("mode") == "cloud-overlay-v1":
            return self.plan_cloud(plan.get("submissions"))
        identifiers = [value["staging_id"] for value in plan["region_builds"].values()]
        return self.plan(identifiers)

    def import_cloud(self, cloud, submissions: list[dict], confirmed: bool) -> list[str]:
        """Import explicitly pinned submissions before planning a production candidate."""
        if confirmed is not True:
            raise ArtifactError("Cloud retrieval requires explicit confirmation")
        if (cloud.staging.root != self.staging.root
                or cloud.staging.data != self.staging.data):
            raise ArtifactError("Cloud imports must use the candidate staging store", 409)
        if not isinstance(submissions, list) or not submissions or len(submissions) > 100:
            raise ArtifactError("Select between one and 100 cloud submissions")
        identifiers = []
        for item in submissions:
            if not isinstance(item, dict):
                raise ArtifactError("Invalid cloud submission selection")
            identifier = artifact_id(item.get("staging_id"))
            sha = item.get("source_manifest_sha256")
            if not isinstance(sha, str) or not re.fullmatch(r"[a-f0-9]{64}", sha):
                raise ArtifactError("Each submission needs its source manifest SHA-256")
            identifiers.append(identifier)
        if len(set(identifiers)) != len(identifiers):
            raise ArtifactError("A cloud submission was selected more than once")
        for item in submissions:
            cloud.import_submission(item["staging_id"], item["source_manifest_sha256"])
        return identifiers

    def plan(self, identifiers: list[str]) -> dict:
        if (not isinstance(identifiers, list) or not identifiers or len(identifiers) > 5000
                or any(not isinstance(identifier, str) for identifier in identifiers)):
            raise ArtifactError("Select between one and 5000 staged regions")
        if len(set(identifiers)) != len(identifiers):
            raise ArtifactError("A staged copy was selected more than once")
        baseline = self.remote.live_published_regions()
        regions = {}
        for identifier in identifiers:
            identifier = artifact_id(identifier)
            manifest = self.staging.verify(identifier)
            region = manifest["region_id"]
            if region in regions:
                raise ArtifactError(f"Choose only one staged version of {region}", 409)
            self.releases._regional_summary(self.staging.artifacts_path(identifier), region)
            regions[region] = {"staging_id": identifier,
                               "manifest_sha256": manifest_hash(self.staging.root / identifier)}
        live = set(baseline["regions"])
        missing = sorted(live - regions.keys())
        if missing:
            raise ArtifactError("Production regions lack staged inputs: " + ", ".join(missing), 409)
        return {
            "baseline": {"data_base": baseline["data_base"], "data_version": baseline["data_version"],
                         "regions": sorted(live)},
            "region_builds": dict(sorted(regions.items())),
            "unverified_replacements": sorted(live),
            "warnings": ["Staged copies are not proven identical to the live production inputs.",
                         "Terrain and markup are not included; 3D is disabled."],
        }

    def assemble(self, plan: dict, confirmed_replacements: list[str]) -> dict:
        if not isinstance(plan, dict) or not isinstance(plan.get("region_builds"), dict):
            raise ArtifactError("Provide a reviewed production candidate plan")
        try:
            identifiers = [value["staging_id"] for value in plan["region_builds"].values()]
        except (KeyError, TypeError) as exc:
            raise ArtifactError("Invalid production candidate plan") from exc
        if self.plan(identifiers) != plan:
            raise ArtifactError("Production or staged inputs changed; review the plan again", 409)
        if (not isinstance(confirmed_replacements, list)
                or any(not isinstance(region, str) for region in confirmed_replacements)
                or sorted(confirmed_replacements) != plan["unverified_replacements"]):
            raise ArtifactError("Confirm every unverified production replacement", 409)
        state = self.releases.state()
        if state["active"] is not None:
            raise ArtifactError("Production candidate assembly requires an inactive release store", 409)
        candidate = self.releases.create(identifiers, state["generation"])
        if self.plan(identifiers) != plan:
            raise ArtifactError("Production or staged inputs changed during assembly; review again", 409)
        identifier = candidate["release_id"]
        record = {
            "version": 1, "release_id": identifier,
            "manifest_sha256": digest(self.releases.path(identifier) / "manifest.json"),
            "plan": plan, "confirmed_replacements": sorted(confirmed_replacements),
        }
        atomic_document(self.releases.root / "production-plans" / f"{identifier}.json", record)
        return record

    @staticmethod
    def _asset_review(candidate: dict) -> dict:
        assets = candidate.get("map_assets")
        if (not isinstance(assets, dict)
                or type(assets.get("production_ready")) is not bool
                or not isinstance(assets.get("warnings"), list)
                or any(not isinstance(item, str) or not item.strip() for item in assets["warnings"])):
            raise ArtifactError("Candidate map asset status is invalid; refusing production gate", 409)
        scope = assets.get("review_scope")
        if scope is None:
            scope = {"global": list(assets["warnings"]), "regions": {}}
        if (not isinstance(scope, dict) or not isinstance(scope.get("global"), list)
                or not isinstance(scope.get("regions"), dict)
                or any(not isinstance(item, str) or not item.strip() for item in scope["global"])
                or any(not isinstance(region, str) or not isinstance(items, list)
                       or any(not isinstance(item, str) or not item.strip() for item in items)
                       for region, items in scope["regions"].items())
                or any(region not in candidate["region_builds"] for region in scope["regions"])):
            raise ArtifactError("Candidate map asset review scope is invalid; refusing production gate", 409)
        scope = {
            "global": list(scope["global"]),
            "regions": {region: list(scope["regions"][region]) for region in sorted(scope["regions"])},
        }
        if not assets["production_ready"] and not scope["global"] and not scope["regions"]:
            scope["global"] = ["Terrain or markup is not production-ready."]
        return {
            "production_ready": assets["production_ready"],
            "warnings": list(assets["warnings"]),
            "scope": scope,
            "scope_sha256": hashlib.sha256(json.dumps(
                scope, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        }

    def review(self, identifier: str) -> dict:
        """Return the candidate's warning scopes for locality-based review."""
        identifier = artifact_id(identifier)
        candidate = self.releases.verify(identifier)
        review = self._asset_review(candidate)
        return {"release_id": identifier, **review}

    def gate(self, identifier: str, review_reason: str = "",
             reviewed_regions: list[str] | None = None, reviewed_global: bool = False) -> dict:
        """Run the production gate on the exact candidate and unchanged live baseline."""
        if not isinstance(review_reason, str) or len(review_reason) > 2000:
            raise ArtifactError("Production review reason must be text of at most 2000 characters")
        if (not isinstance(reviewed_regions, list | type(None))
                or (reviewed_regions is not None
                    and any(not isinstance(region, str) for region in reviewed_regions))
                or type(reviewed_global) is not bool):
            raise ArtifactError("Production asset review selections are invalid")
        with self.releases.locked():
            return self._gate(identifier, review_reason.strip(), reviewed_regions or [], reviewed_global)

    def _gate(self, identifier: str, review_reason: str,
              reviewed_regions: list[str], reviewed_global: bool) -> dict:
        identifier = artifact_id(identifier)
        directory = self.releases.root / "production-plans"
        plan_path = directory / f"{identifier}.json"
        gate_record = directory / f"{identifier}.gate.json"
        gate_record.unlink(missing_ok=True)
        record = read_document(plan_path)
        plan = record.get("plan")
        if (record.get("version") != 1 or record.get("release_id") != identifier
                or not isinstance(plan, dict)
                or record.get("confirmed_replacements") != plan.get("unverified_replacements")):
            raise ArtifactError("Invalid production candidate review record", 409)
        if plan.get("mode") == "cloud-overlay-v1":
            submissions = plan.get("submissions")
            if not isinstance(submissions, list):
                raise ArtifactError("Invalid production candidate review record", 409)
        else:
            try:
                identifiers = [value["staging_id"] for value in plan["region_builds"].values()]
            except (KeyError, TypeError, AttributeError) as exc:
                raise ArtifactError("Invalid production candidate review record", 409) from exc
        candidate = self.releases.verify(identifier)
        manifest_path = self.releases.path(identifier) / "manifest.json"
        asset_review = self._asset_review(candidate)
        scope = asset_review["scope"]
        required_regions = set(scope["regions"])
        if len(set(reviewed_regions)) != len(reviewed_regions):
            raise ArtifactError("Select each flagged locality only once", 409)
        unexpected_regions = sorted(set(reviewed_regions) - required_regions)
        if unexpected_regions:
            raise ArtifactError("Review selection includes unflagged localities: "
                                + ", ".join(unexpected_regions), 409)
        missing_regions = sorted(required_regions - set(reviewed_regions))
        if missing_regions:
            raise ArtifactError("Review flagged localities before gating: "
                                + ", ".join(missing_regions), 409)
        if scope["global"] and not reviewed_global:
            raise ArtifactError("Review candidate-wide warnings before gating: "
                                + "; ".join(scope["global"]), 409)
        if not scope["global"] and reviewed_global:
            raise ArtifactError("No candidate-wide warnings are available to approve", 409)
        needs_review = (not asset_review["production_ready"] or bool(scope["global"])
                        or bool(scope["regions"]))
        if needs_review and not review_reason:
            details = "; ".join(scope["global"] + [
                f"{region}: {'; '.join(messages)}"
                for region, messages in scope["regions"].items()
            ]) or "terrain or markup is not production-ready"
            raise ArtifactError(
                f"Review candidate map asset warnings before gating: {details}. "
                "Provide an explicit review reason.", 409)
        if plan.get("mode") == "cloud-overlay-v1":
            self._verify_cloud_candidate(candidate, plan)
        candidate_matches = (set(candidate["region_builds"]) == set(plan["regions"])
                             if plan.get("mode") == "cloud-overlay-v1"
                             else candidate["region_builds"] == plan["region_builds"])
        if (digest(manifest_path) != record.get("manifest_sha256")
                or not candidate_matches or self._current_plan(plan) != plan):
            raise ArtifactError("Candidate, staged inputs or live production changed; review again", 409)
        command = [self.releases.python, str(ROOT / "tools/predeploy_check.py"),
                   "--candidate-dir", str(self.releases.path(identifier))]
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)
        log = directory / f"{identifier}.gate.log"
        log.write_text(result.stdout + result.stderr, encoding="utf-8")
        if result.returncode:
            raise ArtifactError(f"Production gate failed (exit {result.returncode}); inspect {log}", 409)
        verified_candidate = self.releases.verify(identifier)
        if plan.get("mode") == "cloud-overlay-v1":
            self._verify_cloud_candidate(verified_candidate, plan)
        if (verified_candidate != candidate or digest(manifest_path) != record["manifest_sha256"]
                or read_document(plan_path) != record or self._current_plan(plan) != plan):
            raise ArtifactError("Candidate or live production changed during the gate; review again", 409)
        checked = {"version": 1, "release_id": identifier, "manifest_sha256": record["manifest_sha256"],
                   "plan_sha256": digest(plan_path), "gate_sha256": digest(ROOT / "tools/predeploy_check.py"),
                   "log_sha256": digest(log), "asset_review_scope_sha256": asset_review["scope_sha256"],
                   "reviewed_regions": sorted(reviewed_regions), "reviewed_global": reviewed_global,
                   "review_reason": review_reason}
        atomic_document(gate_record, checked)
        return checked

    def verify_gate(self, identifier: str) -> dict:
        """Verify the gate, its candidate and its production baseline still agree."""
        with self.releases.locked():
            identifier = artifact_id(identifier)
            directory = self.releases.root / "production-plans"
            plan_path = directory / f"{identifier}.json"
            gate_path = directory / f"{identifier}.gate.json"
            log_path = directory / f"{identifier}.gate.log"
            checked = read_document(gate_path)
            record = read_document(plan_path)
            plan = record.get("plan")
            if (not isinstance(plan, dict)
                    or record.get("version") != 1
                    or record.get("release_id") != identifier
                    or record.get("confirmed_replacements") != plan.get("unverified_replacements")
                    or checked.get("version") != 1
                    or checked.get("release_id") != identifier):
                raise ArtifactError("Invalid production gate or review record", 409)
            try:
                candidate = self.releases.verify(identifier)
                asset_review = self._asset_review(candidate)
                scope = asset_review["scope"]
                if (checked.get("asset_review_scope_sha256") != asset_review["scope_sha256"]
                        or checked.get("reviewed_regions") != sorted(scope["regions"])
                        or checked.get("reviewed_global") is not bool(scope["global"])
                        or ((not asset_review["production_ready"] or scope["global"] or scope["regions"])
                            and not str(checked.get("review_reason") or "").strip())):
                    raise ArtifactError("Production map asset review is incomplete; gate again", 409)
                if plan.get("mode") == "cloud-overlay-v1":
                    self._verify_cloud_candidate(candidate, plan)
                    candidate_matches = set(candidate["region_builds"]) == set(plan["regions"])
                else:
                    candidate_matches = candidate["region_builds"] == plan["region_builds"]
                if (not candidate_matches
                        or self._current_plan(plan) != plan
                        or checked["manifest_sha256"] != record["manifest_sha256"]
                        or checked["manifest_sha256"] != digest(self.releases.path(identifier) / "manifest.json")
                        or checked["plan_sha256"] != digest(plan_path)
                        or checked["gate_sha256"] != digest(ROOT / "tools/predeploy_check.py")
                        or checked["log_sha256"] != digest(log_path)):
                    raise ArtifactError("Production gate, candidate or live baseline changed; gate again", 409)
            except (KeyError, TypeError, AttributeError, OSError) as exc:
                raise ArtifactError("Invalid or incomplete production gate record", 409) from exc
            return checked


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--staging-root", type=Path)
    parser.add_argument("--release-root", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    assembly = commands.add_parser("assemble")
    assembly.add_argument("staging_ids", nargs="+")
    cloud_assembly = commands.add_parser("assemble-cloud")
    cloud_assembly.add_argument("--plan", type=Path, required=True,
                                help="JSON plan returned by plan-cloud")
    cloud_assembly.add_argument("--confirm-replacement", action="append", default=[],
                                help="region explicitly approved for replacement (repeatable)")
    cloud_plan = commands.add_parser("plan-cloud")
    cloud_plan.add_argument("--submission", action="append", required=True,
                            help="pinned STAGING_ID:SOURCE_MANIFEST_SHA256 (repeatable)")
    check = commands.add_parser("gate")
    check.add_argument("release_id")
    check.add_argument("--reviewed", default="",
                       help="shared reason for accepting candidate terrain/markup warnings")
    check.add_argument("--reviewed-region", action="append", default=[],
                       help="approve a flagged locality (repeat for each locality)")
    check.add_argument("--reviewed-global", action="store_true",
                       help="approve candidate-wide terrain/markup warnings")
    verify = commands.add_parser("verify-gate")
    verify.add_argument("release_id")
    args = parser.parse_args(argv)
    try:
        staging = StagingStore(args.data, args.staging_root)
        releases = LocalReleases(staging, args.release_root or args.data / "cloud_release_candidates")
        import config
        from tools.cloud_staging import CloudStaging

        settings = config.CLOUD_SHARED_BUILD
        cloud = CloudStaging(staging, settings["artifact_staging_bucket"], settings["preview_cost_model"])
        service = ProductionCandidates(staging, releases, RemoteCatalog(), cloud)
        if args.action == "plan-cloud":
            selections = []
            for value in args.submission:
                identifier, separator, sha = value.partition(":")
                if not separator:
                    raise ArtifactError("Each submission must be STAGING_ID:SOURCE_MANIFEST_SHA256")
                selections.append({"staging_id": identifier, "source_manifest_sha256": sha})
            result = service.plan_cloud(selections)
            print(json.dumps(result, indent=2))
            return 0
        if args.action in {"assemble", "assemble-cloud"}:
            if args.action == "assemble-cloud":
                plan = json.loads(args.plan.read_text(encoding="utf-8"))
                if not isinstance(plan, dict):
                    raise ArtifactError("Cloud candidate plan must be a JSON object")
                if not sys.stdin.isatty():
                    raise ArtifactError("Cloud candidate assembly requires interactive Import confirmation")
                print(f"Import {len(plan.get('submissions', []))} pinned submissions from {cloud.root}/. "
                      "Retrieval and transfer may incur charges.", flush=True)
                print("Type Import to confirm retrieval: ", end="", flush=True)
                if input().strip() != "Import":
                    raise ArtifactError("Cloud retrieval declined")
                print("Unverified production replacements: " +
                      (", ".join(plan.get("unverified_replacements", [])) or "none"), flush=True)
                print("Type Replace to approve the reviewed candidate sources: ", end="", flush=True)
                if input().strip() != "Replace":
                    raise ArtifactError("Unverified production replacements declined")
                result = service.assemble_cloud(plan, args.confirm_replacement)
                print(json.dumps(result, indent=2))
                return 0
            else:
                identifiers = args.staging_ids
            plan = service.plan(identifiers)
            print(json.dumps(plan, indent=2), flush=True)
            print("These live regions cannot be verified against staged copies. "
                  "Type Replace to approve replacing all listed regions: ", end="", flush=True)
            if not sys.stdin.isatty() or input().strip() != "Replace":
                raise ArtifactError("Unverified production replacements declined")
            result = service.assemble(plan, plan["unverified_replacements"])
        elif args.action == "gate":
            result = service.gate(args.release_id, args.reviewed,
                                  args.reviewed_region, args.reviewed_global)
        else:
            result = service.verify_gate(args.release_id)
        print(json.dumps(result, indent=2))
        return 0
    except (ArtifactError, EOFError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
