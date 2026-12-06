"""Prepare a production-coverage candidate from verified imported staging copies."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.artifact_common import ArtifactError, artifact_id
from tools.local_releases import LocalReleases, atomic_document, digest, read_document
from tools.pipeline_webui.remote_catalog import RemoteCatalog
from tools.regional_staging import StagingStore, manifest_hash


class ProductionCandidates:
    """Assemble complete staged regions against a pinned production snapshot."""

    def __init__(self, staging: StagingStore, releases: LocalReleases, remote: RemoteCatalog):
        self.staging = staging
        self.releases = releases
        self.remote = remote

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

    def gate(self, identifier: str) -> dict:
        """Run the production gate on the exact candidate and unchanged live baseline."""
        with self.releases.locked():
            return self._gate(identifier)

    def _gate(self, identifier: str) -> dict:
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
        try:
            identifiers = [value["staging_id"] for value in plan["region_builds"].values()]
        except (KeyError, TypeError, AttributeError) as exc:
            raise ArtifactError("Invalid production candidate review record", 409) from exc
        candidate = self.releases.verify(identifier)
        manifest_path = self.releases.path(identifier) / "manifest.json"
        if (digest(manifest_path) != record.get("manifest_sha256")
                or candidate["region_builds"] != plan["region_builds"]
                or self.plan(identifiers) != plan):
            raise ArtifactError("Candidate, staged inputs or live production changed; review again", 409)
        command = [self.releases.python, str(ROOT / "tools/predeploy_check.py"),
                   "--candidate-dir", str(self.releases.path(identifier))]
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=False)
        log = directory / f"{identifier}.gate.log"
        log.write_text(result.stdout + result.stderr, encoding="utf-8")
        if result.returncode:
            raise ArtifactError(f"Production gate failed (exit {result.returncode}); inspect {log}", 409)
        if (self.releases.verify(identifier) != candidate or digest(manifest_path) != record["manifest_sha256"]
                or read_document(plan_path) != record or self.plan(identifiers) != plan):
            raise ArtifactError("Candidate or live production changed during the gate; review again", 409)
        checked = {"version": 1, "release_id": identifier, "manifest_sha256": record["manifest_sha256"],
                   "plan_sha256": digest(plan_path), "gate_sha256": digest(ROOT / "tools/predeploy_check.py"),
                   "log_sha256": digest(log)}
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
                identifiers = [value["staging_id"] for value in plan["region_builds"].values()]
                candidate = self.releases.verify(identifier)
                if (candidate["region_builds"] != plan["region_builds"]
                        or self.plan(identifiers) != plan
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
    cloud_assembly.add_argument("--submission", action="append", required=True,
                                help="pinned STAGING_ID:SOURCE_MANIFEST_SHA256 (repeatable)")
    check = commands.add_parser("gate")
    check.add_argument("release_id")
    verify = commands.add_parser("verify-gate")
    verify.add_argument("release_id")
    args = parser.parse_args(argv)
    try:
        staging = StagingStore(args.data, args.staging_root)
        releases = LocalReleases(staging, args.release_root or args.data / "cloud_release_candidates")
        service = ProductionCandidates(staging, releases, RemoteCatalog())
        if args.action in {"assemble", "assemble-cloud"}:
            if args.action == "assemble-cloud":
                import config
                from tools.cloud_staging import CloudStaging

                selections = []
                for value in args.submission:
                    identifier, separator, sha = value.partition(":")
                    if not separator:
                        raise ArtifactError("Each submission must be STAGING_ID:SOURCE_MANIFEST_SHA256")
                    selections.append({"staging_id": identifier, "source_manifest_sha256": sha})
                settings = config.CLOUD_SHARED_BUILD
                cloud = CloudStaging(staging, settings["artifact_staging_bucket"], settings["preview_cost_model"])
                print(f"Import {len(selections)} pinned submissions from {cloud.root}/. "
                      "Cloud retrieval and transfer may incur charges. VM use needs separate cost approval.",
                      flush=True)
                print(json.dumps(selections, indent=2), flush=True)
                print("Type Import to confirm retrieval: ", end="", flush=True)
                if not sys.stdin.isatty() or input().strip() != "Import":
                    raise ArtifactError("Cloud retrieval declined")
                identifiers = service.import_cloud(cloud, selections, True)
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
            result = service.gate(args.release_id)
        else:
            result = service.verify_gate(args.release_id)
        print(json.dumps(result, indent=2))
        return 0
    except (ArtifactError, EOFError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
