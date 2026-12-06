"""Transfer and upload frozen Developer candidate regions."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
from src.region_ids import validate
from tools.artifact_common import ArtifactError, artifact_id
from tools.cloud_staging import CloudStaging
from tools.council_candidates import CouncilCandidateStore
from tools.pipeline_webui import remote_source_catalog as transfer
from tools.regional_staging import StagingStore

CHUNK = "DEV_STAGE_CHUNK="
END = "DEV_STAGE_END="
RESULT_CHUNK = "DEV_STAGE_RESULT_CHUNK="
RESULT_END = "DEV_STAGE_RESULT_END="
SHA256 = re.compile(r"[a-f0-9]{64}")


def validate_snapshot(value: object) -> dict:
    if (not isinstance(value, dict) or value.get("version") != 1
            or not isinstance(value.get("bucket"), str)
            or not isinstance(value.get("destination"), str)
            or not isinstance(value.get("staging"), list) or not value["staging"]):
        raise ValueError("Invalid Developer staging snapshot")
    try:
        artifact_id(value.get("candidate_id"))
    except ArtifactError as exc:
        raise ValueError("Invalid Developer candidate ID") from exc
    seen = set()
    for row in value["staging"]:
        if (not isinstance(row, dict) or not isinstance(row.get("region_id"), str)
                or not isinstance(row.get("manifest_sha256"), str)
                or not SHA256.fullmatch(row["manifest_sha256"])
                or type(row.get("bytes")) is not int or row["bytes"] < 0
                or type(row.get("artifact_count")) is not int or row["artifact_count"] < 1):
            raise ValueError("Invalid Developer staged region")
        validate(row["region_id"])
        try:
            artifact_id(row.get("staging_id"))
        except ArtifactError as exc:
            raise ValueError("Invalid Developer staging ID") from exc
        if row["region_id"] in seen:
            raise ValueError("Duplicate Developer staged region")
        seen.add(row["region_id"])
    return value


def snapshot(candidates: CouncilCandidateStore, cloud: CloudStaging, candidate_id: str) -> dict:
    candidate = candidates.verify(artifact_id(candidate_id))
    if candidate["target"] != "developer":
        raise ValueError("Not a Developer candidate")
    rows = []
    regions = candidate["regions"]
    for start in range(0, len(regions), 100):
        part = regions[start:start + 100]
        builds = candidate["region_builds"]
        quote = cloud.estimate([builds[region]["staging_id"] for region in part])
        for region, row in zip(part, quote["staging"]):
            if (row["region_id"] != region
                    or row["manifest_sha256"] != builds[region]["manifest_sha256"]):
                raise ValueError(f"{region}: staged copy differs from the candidate")
        rows.extend(quote["staging"])
    return validate_snapshot({"version": 1, "candidate_id": candidate_id,
                              "bucket": cloud.bucket, "destination": f"{cloud.root}/<staging-id>/",
                              "staging": rows})


def selection(snapshot_value: dict, regions: list[str]) -> dict:
    value = validate_snapshot(snapshot_value)
    if (not isinstance(regions, list) or not regions or len(regions) > 100
            or any(not isinstance(region, str) for region in regions)
            or len(set(regions)) != len(regions)):
        raise ValueError("Select between one and 100 distinct Developer regions")
    by_region = {row["region_id"]: row for row in value["staging"]}
    if not set(regions).issubset(by_region):
        raise ValueError("Selected regions are not in the same Developer candidate")
    rows = [by_region[region] for region in regions]
    return {"version": 1, "candidate_id": value["candidate_id"],
            "bucket": value["bucket"], "destination": value["destination"],
            "staging": rows, "bytes": sum(row["bytes"] for row in rows),
            "artifact_count": sum(row["artifact_count"] for row in rows)}


def upload(approved: dict, candidates: CouncilCandidateStore, cloud: CloudStaging) -> dict:
    if not isinstance(approved, dict) or approved.get("upload_confirmed") is not True:
        raise ArtifactError("Developer upload requires explicit confirmation")
    expected = approved.get("summary")
    if not isinstance(expected, dict) or not isinstance(expected.get("staging"), list):
        raise ArtifactError("Developer upload requires a verified selection")
    regions = [row["region_id"] for row in expected["staging"]]
    quote = cloud.candidate_quote(candidates, expected["candidate_id"], regions)
    actual = {"version": 1, "candidate_id": expected["candidate_id"],
              "bucket": quote["quote"]["bucket"], "destination": quote["quote"]["destination"],
              "staging": quote["quote"]["staging"], "bytes": quote["quote"]["bytes"],
              "artifact_count": quote["quote"]["artifact_count"]}
    if actual != expected:
        raise ArtifactError("Developer candidate changed after confirmation; review upload again", 409)
    return cloud.submit_candidate(candidates, quote)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--handoff", type=Path, required=True)
    parser.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    try:
        raw = args.handoff.read_bytes()
        if not SHA256.fullmatch(args.sha256) or hashlib.sha256(raw).hexdigest() != args.sha256:
            raise ValueError("Developer staging handoff digest differs")
        settings = config.CLOUD_SHARED_BUILD
        staging = StagingStore(ROOT / "data")
        cloud = CloudStaging(staging, settings["artifact_staging_bucket"], settings["preview_cost_model"])
        result = upload(json.loads(raw), CouncilCandidateStore(ROOT / "data", staging=staging), cloud)
        for line in transfer.encode(result, RESULT_CHUNK, RESULT_END):
            print(line, flush=True)
        return 0
    except (ArtifactError, OSError, TypeError, KeyError, ValueError) as exc:
        print(f"Developer staging failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
