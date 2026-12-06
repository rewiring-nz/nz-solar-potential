"""Build a Developer selection with the local regional executor."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.region_ids import is_grid_selection_id, validate


def build(regions: list[str], user: str, selection_id: str | None,
          paid_referee: bool, include_imagery: bool) -> None:
    if not regions or len(set(regions)) != len(regions):
        raise ValueError("Select distinct complete regions")
    for region in regions:
        validate(region)
        if is_grid_selection_id(region):
            raise ValueError("Developer builds require complete regions")
    referee = "--paid-referee" if paid_referee else "--no-paid-referee"
    for region in regions:
        command = [sys.executable, "tools/pipeline.py", region, "--regional-only",
                   "--no-preview-server", "--no-open-browser", referee]
        if not include_imagery:
            command.append("--no-imagery")
        print(f"=== Developer regional build: {region} ===", flush=True)
        subprocess.run(command, cwd=ROOT, check=True)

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
    args = parser.parse_args()
    try:
        build(args.regions.split(), args.user, args.selection_id,
              args.paid_referee, not args.no_imagery)
    except (ValueError, KeyError, TypeError, json.JSONDecodeError, OSError,
            subprocess.CalledProcessError) as exc:
        if isinstance(exc, subprocess.CalledProcessError) and exc.stderr:
            print(exc.stderr, file=sys.stderr)
        print(f"Developer build failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
