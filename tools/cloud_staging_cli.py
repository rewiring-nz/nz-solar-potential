"""Upload or import explicitly selected immutable regional staging copies."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import config
from tools.artifact_common import ArtifactError
from tools.cloud_staging import CloudStaging
from tools.council_candidates import CouncilCandidateStore
from tools.regional_staging import StagingStore


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--staging-root", type=Path)
    commands = parser.add_subparsers(dest="action", required=True)
    upload = commands.add_parser("upload")
    upload.add_argument("staging_ids", nargs="+")
    candidate = commands.add_parser("upload-candidate")
    candidate.add_argument("candidate_id")
    candidate.add_argument("--regions", nargs="+")
    receive = commands.add_parser("import")
    receive.add_argument("staging_id")
    receive.add_argument("source_manifest_sha256")
    args = parser.parse_args(argv)
    settings = config.CLOUD_SHARED_BUILD
    try:
        cloud = CloudStaging(StagingStore(args.data, args.staging_root),
                             settings["artifact_staging_bucket"], settings["preview_cost_model"])
        if args.action in {"upload", "upload-candidate"}:
            if args.action == "upload-candidate":
                candidates = CouncilCandidateStore(args.data, staging=cloud.staging)
                approved = cloud.candidate_quote(candidates, args.candidate_id, args.regions)
            else:
                approved = cloud.estimate(args.staging_ids)
            print(json.dumps(approved, indent=2), flush=True)
            print("Storage and transfer may incur charges. Type Upload to continue: ", end="", flush=True)
            if not sys.stdin.isatty() or input().strip() != "Upload":
                raise ArtifactError("Cloud upload declined")
            if args.action == "upload-candidate":
                result = cloud.submit_candidate(candidates, approved)
            else:
                result = cloud.submit(args.staging_ids, quote_id=approved["quote_id"],
                                      cost_nzd=approved["cost_nzd"])
        else:
            print(f"Import from {cloud.root}/{args.staging_id}/. "
                  "Cloud retrieval and transfer may incur charges. "
                  "Type Import to continue: ", end="", flush=True)
            if not sys.stdin.isatty() or input().strip() != "Import":
                raise ArtifactError("Cloud import declined")
            result = cloud.import_submission(args.staging_id, args.source_manifest_sha256)
        print(json.dumps(result, indent=2))
        return 0
    except (ArtifactError, EOFError, OSError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
