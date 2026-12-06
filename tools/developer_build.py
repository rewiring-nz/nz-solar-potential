"""Build a Developer selection with the local regional executor."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.region_ids import file_slug, is_grid_selection_id, validate


def prepare_handoff(path: Path, digest: str, regions: list[str], paid_referee: bool,
                    include_imagery: bool) -> dict[str, dict[str, str]]:
    from src.raster_cache_config import display_cache_config
    from src.raster_plan_handoff import plan_digest, plan_for_regions
    from src.raster_prepare import EXISTING_RASTER_POLICIES
    from tools.pipeline_webui.common import write_json_atomic
    from tools.pipeline_webui.estimate import automatic_raster_estimate
    from tools.pipeline_webui.jobs import automatic_raster_bounds

    raw = path.read_bytes()
    if not re.fullmatch(r"[a-f0-9]{64}", digest) or hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError("Developer source handoff digest differs; estimate again")
    handoff = json.loads(raw)
    if (not isinstance(handoff, dict) or handoff.get("version") != 1
            or handoff.get("regions") != regions
            or handoff.get("paid_referee") is not paid_referee
            or handoff.get("include_imagery") is not include_imagery
            or handoff.get("existing_raster_policy") not in EXISTING_RASTER_POLICIES
            or not isinstance(handoff.get("rows"), list)):
        raise ValueError("Developer source handoff does not match the approved build")
    plans = handoff.get("raster_plans")
    digests = handoff.get("raster_plan_sha256")
    if (not isinstance(plans, dict) or not isinstance(digests, dict)
            or set(plans) != set(regions) or set(digests) != set(regions)
            or any(plan_digest(plans[region]) != digests[region] for region in regions)):
        raise ValueError("Developer raster plan digest differs; estimate again")
    rows = handoff["rows"]
    if len(rows) != len(regions) or any(
            not isinstance(row, dict) or row.get("region") != region
            for row, region in zip(rows, regions)):
        raise ValueError("Developer source handoff does not contain the selected areas")
    data = ROOT / "data"
    data.mkdir(parents=True, exist_ok=True)
    config, sources = display_cache_config(data)
    overview = {"policy": config.describe(sources)}
    result = {}
    for row, region in zip(rows, regions):
        selected = plan_for_regions(plans[region], [region])
        selected_digest = plan_digest(selected)
        if row.get("raster_sources") != selected["regions"][0]["inputs"]:
            raise ValueError(f"Developer raster sources differ for {region}")
        if not isinstance(row.get("source_layers"), dict):
            raise ValueError(f"Developer survey selection is missing for {region}")
        mapped = any(item["state"] == "mapped" for item in row["raster_sources"])
        job = {"raster_plan": selected, "raster_plan_sha256": selected_digest}
        if mapped:
            row = {**row, "raster_auto_estimate": automatic_raster_estimate(row, overview, data)}
            job["raster_admission"] = automatic_raster_bounds(
                row, data, ROOT, selected_digest, include_imagery, paid_referee)
        job_path = data / "developer_handoffs" / digest / f"{file_slug(region)}.json"
        write_json_atomic(job_path, job)
        result[region] = {
            "SOLAR_RASTER_PLAN_JOB": str(job_path),
            "SOLAR_RASTER_PLAN_SHA256": selected_digest,
            "SOLAR_RASTER_JOB_BOUNDS_SNAPSHOT": str(job_path) if mapped else "",
            "SOLAR_RASTER_JOB_BOUNDS": "",
            "SOLAR_EXISTING_RASTER_POLICY": handoff["existing_raster_policy"],
            "SOLAR_SURVEY_OVERRIDES": json.dumps({region: row["source_layers"]}),
            "SOLAR_SURVEY_OVERRIDES_B64": "",
        }
    return result


def build(regions: list[str], user: str, selection_id: str | None,
          paid_referee: bool, include_imagery: bool,
          handoff: Path | None = None, handoff_sha256: str | None = None) -> None:
    if not regions or len(set(regions)) != len(regions):
        raise ValueError("Select distinct complete regions")
    for region in regions:
        validate(region)
        if is_grid_selection_id(region):
            raise ValueError("Developer builds require complete regions")
    if (handoff is None) != (handoff_sha256 is None):
        raise ValueError("Developer handoff and digest must both be supplied")
    environments = (prepare_handoff(handoff, handoff_sha256, regions, paid_referee, include_imagery)
                    if handoff is not None else {})
    referee = "--paid-referee" if paid_referee else "--no-paid-referee"
    for region in regions:
        command = [sys.executable, "tools/pipeline.py", region, "--regional-only",
                   "--no-preview-server", "--no-open-browser", referee]
        if not include_imagery:
            command.append("--no-imagery")
        print(f"=== Developer regional build: {region} ===", flush=True)
        env = os.environ.copy()
        env.update(environments.get(region, {}))
        subprocess.run(command, cwd=ROOT, check=True, env=env)

    finalize(regions, user, selection_id)


def finalize(regions: list[str], user: str, selection_id: str | None) -> None:
    """Freeze and publish a selection only after its regional tasks succeed."""
    command = [sys.executable, "tools/council_candidates.py", "create", *regions,
               "--target", "developer"]
    if selection_id:
        command.extend(["--selection-id", selection_id])
    result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=True)
    candidate = json.loads(result.stdout)
    identifier = candidate["candidate_id"]
    if not isinstance(identifier, str) or len(identifier) != 32 or any(
            character not in "0123456789abcdef" for character in identifier):
        raise ValueError("Candidate creation returned an invalid ID")
    candidate_dir = ROOT / "data" / "council_candidates" / "candidates" / identifier
    for region in regions:
        subprocess.run(
            [sys.executable, "tools/validate_quickstart_map.py",
             "--region-out", str(candidate_dir / "regions" / region),
             "--map-data", str(candidate_dir / "site" / "data")],
            cwd=ROOT, check=True,
        )
    print(f"CANDIDATE_ID={identifier}", flush=True)
    print("GATE WARNING -- production comparison was not run for this isolated selection.",
          flush=True)
    print("GATE_RESULT=not-run", flush=True)
    subprocess.run(
        [sys.executable, "tools/publish_preview.py", "--user", user,
         "--regions", " ".join(regions), "--site-dir",
         f"data/council_candidates/candidates/{identifier}/site"],
        cwd=ROOT, check=True,
    )
    from tools import developer_staging
    from tools.artifact_common import ArtifactError
    from tools.cloud_staging import CloudStaging
    from tools.council_candidates import CouncilCandidateStore
    from tools.regional_staging import StagingStore
    from tools.pipeline_webui import remote_source_catalog
    try:
        import config
        staging = StagingStore(ROOT / "data")
        cloud = CloudStaging(staging, config.CLOUD_SHARED_BUILD["artifact_staging_bucket"],
                             config.CLOUD_SHARED_BUILD["preview_cost_model"])
        snapshot = developer_staging.snapshot(
            CouncilCandidateStore(ROOT / "data", staging=staging), cloud, identifier)
        for line in remote_source_catalog.encode(snapshot, developer_staging.CHUNK, developer_staging.END):
            print(line, flush=True)
    except (ArtifactError, OSError, TypeError, KeyError, ValueError) as exc:
        print(f"WARNING: Developer staging snapshot was not captured: {exc}", file=sys.stderr, flush=True)
    from tools.pipeline_webui import geo_worker, remote_source_catalog
    try:
        catalog = geo_worker.run(["catalog", str(ROOT / "data")], timeout=900)
        for line in remote_source_catalog.lines(catalog):
            print(line, flush=True)
    except (LookupError, OSError, TypeError, ValueError) as exc:
        print(f"WARNING: Developer source catalogue was not captured: {exc}", file=sys.stderr, flush=True)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--regions", required=True)
    parser.add_argument("--user", required=True)
    parser.add_argument("--selection-id")
    parser.add_argument("--paid-referee", action="store_true")
    parser.add_argument("--no-imagery", action="store_true")
    parser.add_argument("--handoff", type=Path)
    parser.add_argument("--handoff-sha256")
    args = parser.parse_args()
    try:
        build(args.regions.split(), args.user, args.selection_id,
              args.paid_referee, not args.no_imagery, args.handoff, args.handoff_sha256)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, OSError,
            subprocess.CalledProcessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr, file=sys.stderr)
        print(f"Developer build failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
