#!/usr/bin/env python3
"""Observe or cancel an existing approved VM request; never start or sync a VM."""
from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import time


def command(connection: dict, request_id: str, action: str, region: str | None = None,
            offset: int = 0) -> list[str]:
    if not re.fullmatch(r"[a-f0-9]{32}", request_id):
        raise ValueError("Invalid Developer request ID")
    if action not in {"status", "cancel"}:
        raise ValueError("Unsupported Developer queue control")
    args = [".venv/bin/python", "tools/developer_queue.py", action,
            "--request-id", request_id]
    if action == "status":
        args.extend(["--offset", str(offset)])
    if region is not None:
        if action != "cancel":
            raise ValueError("A region can only be supplied for cancellation")
        args.extend(["--region", region])
    return [connection.get("gcloud") or "gcloud", "compute", "ssh",
            f"{connection.get('ssh_user') or 'j'}@{connection['vm']}",
            f"--project={connection['project']}", f"--zone={connection['zone']}",
            "--tunnel-through-iap", "--quiet",
            "--command=cd ~/solar-developer && " + shlex.join(args)]


def observe(connection: dict, request_id: str) -> int:
    offset = 0
    while True:
        result = subprocess.run(command(connection, request_id, "status", offset=offset),
                                text=True, capture_output=True, timeout=90)
        if result.returncode:
            raise RuntimeError("Developer queue status unavailable; VM work is retained. " +
                               (result.stderr or result.stdout)[-1000:])
        print(result.stdout, end="", flush=True)
        state = None
        for line in result.stdout.splitlines():
            if line.startswith("DEVELOPER_SERVICE_UNAVAILABLE="):
                raise RuntimeError(line.split("=", 1)[1])
            if line.startswith("DEVELOPER_LOG_OFFSET="):
                offset = int(line.split("=", 1)[1])
            if line.startswith("DEVELOPER_QUEUE_STATUS="):
                state = line.split("=", 1)[1]
        if state == "succeeded":
            return 0
        if state in {"failed", "cancelled", "interrupted"}:
            return 1
        time.sleep(5)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--connection", required=True)
    parser.add_argument("--request-id", required=True)
    args = parser.parse_args()
    return observe(json.loads(args.connection), args.request_id)


if __name__ == "__main__":
    raise SystemExit(main())
