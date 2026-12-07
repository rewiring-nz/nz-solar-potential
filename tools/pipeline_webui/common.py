"""Paths and small JSON helpers shared by the web control panel modules."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


def web_dir(data: Path) -> Path:
    """Ignored state of the web panel: caches, estimates and job records."""
    return Path(data) / "pipeline_web"


def run_status(job: dict, run: dict) -> str | None:
    """A stopped batch cannot own active runs unless VM work is retained."""
    status = run.get("status") or job.get("status")
    parent = job.get("status")
    retained = parent == "interrupted" and job.get("developer_request_id")
    if parent in {"failed", "cancelled", "interrupted"} and not retained:
        if status in {"pending", "queued", "running"}:
            return "cancelled" if parent == "failed" and status != "running" else parent
    return status


def read_json(path: Path, default: Any = None) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json_atomic(path: Path, obj: Any) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(obj, indent=1, default=str), encoding="utf-8")
    os.replace(tmp, path)


def git_short(root: Path = ROOT) -> str:
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=root,
                              capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
