"""Exclusive cloud lock for production publishers.

A failed or interrupted publication leaves the lock in place. Recovery must
first establish that every publisher and its remote processes have stopped.
"""

from __future__ import annotations

import argparse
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

from tools.artifact_common import ArtifactError

DEFAULT_BUCKET = "gs://solar-potential-map-tiles"
LOCK_NAME = "publication-control/production.lock"
TOKEN = re.compile(r"[a-f0-9]{32}")
GENERATION = re.compile(r"[1-9][0-9]*")


def tiles_bucket() -> str:
    configured = os.environ.get("SOLAR_TILES_BUCKET")
    if configured:
        return configured
    if os.environ.get("SOLAR_CLOUD_PROFILE"):
        from cloud_profile import load_profile
        profile = load_profile()
        bucket = profile.values.get("tiles_bucket")
        if not bucket:
            raise ValueError(f"cloud profile {profile.name!r} has no tiles_bucket")
        return bucket
    return DEFAULT_BUCKET


class PublicationGuard:
    def __init__(self, bucket: str = DEFAULT_BUCKET, runner=subprocess.run):
        if not re.fullmatch(r"gs://[a-z0-9][a-z0-9.-]{1,61}[a-z0-9]", bucket):
            raise ArtifactError("Invalid production bucket")
        self.uri = f"{bucket}/{LOCK_NAME}"
        self.runner = runner

    def _run(self, *args: str) -> str:
        try:
            result = self.runner(["gcloud", "storage", *args], text=True,
                                 capture_output=True, check=False)
        except OSError as exc:
            raise ArtifactError(f"Cannot run gcloud: {exc}", 503) from exc
        if result.returncode:
            raise ArtifactError(f"Production lock operation failed: {(result.stderr or '').strip()[-500:]}", 409)
        return result.stdout or ""

    def acquire(self) -> tuple[str, str]:
        token = uuid.uuid4().hex
        with tempfile.TemporaryDirectory(prefix="solar-publication-lock-") as directory:
            path = Path(directory) / "owner.json"
            path.write_text(json.dumps({"version": 1, "token": token}), encoding="utf-8")
            self._run("cp", "--if-generation-match=0", str(path), self.uri)
        generation = self._run("objects", "describe", self.uri, "--format=value(generation)").strip()
        self.verify(token, generation)
        return token, generation

    def verify(self, token: str, generation: str) -> None:
        if not isinstance(token, str) or not TOKEN.fullmatch(token):
            raise ArtifactError("Production publication requires a valid lock token", 409)
        if not isinstance(generation, str) or not GENERATION.fullmatch(generation):
            raise ArtifactError("Production publication requires a valid lock generation", 409)
        try:
            owner = json.loads(self._run("cat", f"{self.uri}#{generation}"))
        except ValueError as exc:
            raise ArtifactError("Production lock metadata is invalid", 409) from exc
        current = self._run("objects", "describe", self.uri, "--format=value(generation)").strip()
        if owner != {"version": 1, "token": token} or current != generation:
            raise ArtifactError("Production lock ownership changed", 409)

    def release(self, token: str, generation: str) -> None:
        self.verify(token, generation)
        self._run("rm", f"--if-generation-match={generation}", self.uri)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("acquire", "verify", "release"))
    parser.add_argument("--bucket")
    parser.add_argument("--token", default=os.environ.get("SOLAR_PUBLICATION_TOKEN"))
    parser.add_argument("--generation", default=os.environ.get("SOLAR_PUBLICATION_GENERATION"))
    args = parser.parse_args(argv)
    try:
        guard = PublicationGuard(args.bucket or tiles_bucket())
        if args.action == "acquire":
            print(*guard.acquire())
        elif args.action == "verify":
            guard.verify(args.token, args.generation)
        else:
            guard.release(args.token, args.generation)
        return 0
    except (ArtifactError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
