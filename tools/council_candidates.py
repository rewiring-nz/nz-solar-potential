"""Frozen, self-contained candidates for an explicit Build data selection."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import uuid

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.output_contract import CONTRACT_VERSION, SUMMARY_REQUIRED
from src.region_ids import is_grid_selection_id, validate
from tools.artifact_common import ArtifactError, artifact_id, inventory, now
from tools.regional_staging import StagingStore, manifest_hash
from tools.site_assets import FRONTEND_FILES

SCHEMA_VERSION = 1
CORE_FILES = (
    "buildings.pmtiles",
    "panel_layouts.pmtiles",
    "building_cells.pmtiles",
    "build_summary.json",
    "assumptions.json",
    "seasonal_curves.json",
)


class CandidateAssemblyError(ArtifactError):
    def __init__(self, identifier: str, log: Path, code: int):
        super().__init__(f"Candidate assembly failed (exit {code}); inspect {log}", 409)
        self.candidate_id = identifier
        self.log = log


def _read(path: Path) -> dict:
    if path.is_symlink():
        raise ArtifactError(f"Refusing linked metadata: {path.name}", 409)
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ArtifactError(f"Cannot read {path.name}: {exc}", 409) from exc
    if not isinstance(value, dict):
        raise ArtifactError(f"{path.name} must be an object", 409)
    return value


def _atomic(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}-{uuid.uuid4().hex}")
    try:
        temporary.write_text(json.dumps(value, indent=2, allow_nan=False), encoding="utf-8")
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def digest(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


class CouncilCandidateStore:
    """Create and verify immutable candidates from selected regional outputs."""

    def __init__(self, data: Path, staging: StagingStore | None = None,
                 root: Path | None = None, frontend: Path = ROOT,
                 python: str = sys.executable):
        self.data = Path(data).resolve()
        self.staging = staging or StagingStore(self.data)
        configured = Path(root) if root else self.data / "council_candidates"
        if configured.is_symlink():
            raise ArtifactError("Candidate storage cannot use symlinks")
        self.root = configured.resolve()
        outputs = (self.data / "out").resolve()
        if self.root == outputs or self.root.is_relative_to(outputs) or outputs.is_relative_to(self.root):
            raise ArtifactError("Candidate storage must be separate from emitted outputs")
        self.frontend = Path(frontend).resolve()
        self.python = python

    @contextmanager
    def locked(self):
        self.root.mkdir(parents=True, exist_ok=True)
        lock = self.root / ".lifecycle-lock"
        try:
            lock.mkdir()
        except FileExistsError as exc:
            raise ArtifactError("Candidate creation is busy; inspect .lifecycle-lock", 409) from exc
        try:
            (lock / "owner.json").write_text(json.dumps({"pid": os.getpid(), "started_at": now()}))
            yield
        finally:
            (lock / "owner.json").unlink(missing_ok=True)
            lock.rmdir()

    def path(self, identifier: str) -> Path:
        return self.root / "candidates" / artifact_id(identifier)

    def incomplete_log(self, identifier: str) -> dict:
        path = self.root / "candidates" / f".incomplete-{artifact_id(identifier)}" / "assembly.log"
        if any(item.is_symlink() for item in (path, *path.parents)):
            raise ArtifactError("Refusing linked candidate log", 409)
        if not path.is_file():
            raise ArtifactError("Candidate assembly log is unavailable", 404)
        size, limit = path.stat().st_size, 64 * 1024
        with path.open("rb") as stream:
            stream.seek(max(0, size - limit))
            text = stream.read(limit).decode("utf-8", errors="replace")
        return {"candidate_id": identifier, "text": text, "truncated": size > limit}

    def _regional_summary(self, directory: Path, region: str) -> dict:
        summary = _read(directory / "summary.json")
        missing = [key for key in SUMMARY_REQUIRED if key not in summary]
        if missing or summary.get("region") != region or summary.get("contract") != CONTRACT_VERSION:
            raise ArtifactError(f"{region}: incompatible region summary", 409)
        if is_grid_selection_id(region):
            raise ArtifactError("Partial selections cannot form a council candidate", 409)
        for name in ("buildings.pmtiles", "panel_layouts.pmtiles", "cells.json",
                     "addresses.json", "sun.json", "solar_potential.geojson"):
            if not (directory / name).is_file():
                raise ArtifactError(f"{region}: required artifact {name} is missing", 409)
        for name in ("n", "n_est", "panel_count", "kwp", "kwh"):
            value = summary[name]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ArtifactError(f"{region}: invalid {name}", 409)
            if not math.isfinite(value) or value < 0:
                raise ArtifactError(f"{region}: invalid {name}", 409)
        for name in ("ladder", "by_type", "assumptions", "model", "workings"):
            if not isinstance(summary[name], dict):
                raise ArtifactError(f"{region}: invalid {name}", 409)
        if len(summary["ladder"]) != summary["n"] or summary["n_est"] > summary["n"]:
            raise ArtifactError(f"{region}: inconsistent building coverage", 409)
        centroid = summary["centroid"]
        if (not isinstance(centroid, list) or len(centroid) != 2
                or any(isinstance(item, bool) or not isinstance(item, (int, float))
                       or not math.isfinite(item) for item in centroid)
                or not -180 <= centroid[0] <= 180 or not -90 <= centroid[1] <= 90):
            raise ArtifactError(f"{region}: invalid centroid", 409)
        return summary

    def _copy_frontend(self, site: Path, identifier: str, summaries: dict[str, dict]) -> dict:
        site.mkdir(parents=True, exist_ok=True)
        hashes = {}
        for name in (*FRONTEND_FILES, "site-config.js"):
            source = self.frontend / name
            if not source.is_file() or source.is_symlink():
                raise ArtifactError(f"Required frontend asset unavailable: {name}", 409)
            source_hash = digest(source)
            target = site / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
            if digest(source) != source_hash or digest(target) != source_hash:
                raise ArtifactError("Frontend changed during candidate assembly; retry", 409)
            hashes[name] = source_hash
        config = (site / "site-config.js").read_text(encoding="utf-8")
        lon = sum(summary["centroid"][0] for summary in summaries.values()) / len(summaries)
        lat = sum(summary["centroid"][1] for summary in summaries.values()) / len(summaries)
        replacements = (
            (r'(dataBase:\s*)"[^"]*"', r'\1"./"'),
            (r'(dataVersion:\s*)"[^"]*"', lambda match: f'{match[1]}"{identifier}"'),
            (r'defaultView:\s*\{[^}]*\}',
             f"defaultView: {{ center: [{lon}, {lat}], zoom: 13 }}"),
        )
        for pattern, replacement in replacements:
            config, count = re.subn(pattern, replacement, config)
            if count != 1:
                raise ArtifactError("Cannot create isolated candidate site configuration", 409)
        (site / "site-config.js").write_text(config, encoding="utf-8")
        return hashes

    @staticmethod
    def _assembly_ref() -> dict:
        return {
            "source_sha256": {
                path.relative_to(ROOT).as_posix(): digest(path)
                for path in [
                    Path(__file__), ROOT / "config.py",
                    *sorted((ROOT / "src").glob("*.py")),
                ]
            }
        }

    def _run(self, command: list[str], log: Path) -> None:
        with log.open("a", encoding="utf-8") as output:
            process = subprocess.run(
                [str(item) for item in command],
                cwd=ROOT,
                stdout=output,
                stderr=subprocess.STDOUT,
                check=False,
            )
        if process.returncode:
            raise CandidateAssemblyError(
                artifact_id(log.parent.name.removeprefix(".incomplete-")),
                log,
                process.returncode,
            )

    def _assemble(self, regions: list[str], partial: Path, log: Path) -> None:
        site_data = partial / "site" / "data"
        site_data.mkdir(parents=True, exist_ok=True)
        self._run([
            self.python, ROOT / "src/combine_regions.py",
            "--regions", *regions,
            "--out-root", partial / "regions",
            "--dest", site_data,
            "--skip-markup-lines", "--frozen-inputs",
        ], log)
        self._run([
            self.python, ROOT / "tools/build_terrain_tiles.py", *regions,
            "--min-zoom", "11", "--max-zoom", "17",
            "--out", site_data / "terrain",
        ], log)
        self._run([
            self.python, ROOT / "tools/build_terrain_tiles.py", *regions,
            "--min-zoom", "11", "--max-zoom", "17", "--ground",
            "--out", site_data / "terrain_ground",
        ], log)
        summaries = [
            _read(partial / "regions" / region / "summary.json") for region in regions
        ]
        building_ids = sorted(
            {str(building) for summary in summaries for building in summary["ladder"]}
        )
        selected = partial / "selected_buildings.json"
        selected.write_text(json.dumps(building_ids), encoding="utf-8")
        self._run([
            self.python, ROOT / "tools/build_markup_lines.py",
            "--building-ids", selected,
            "--out", site_data / "markup_lines.geojson",
        ], log)
        selected.unlink()
        for name in CORE_FILES:
            if not (site_data / name).is_file():
                raise ArtifactError(f"Combined candidate is missing {name}", 409)
        for name in ("terrain", "terrain_ground"):
            if not (site_data / name / "meta.json").is_file():
                raise ArtifactError(f"Candidate is missing {name}", 409)

    def create(self, regions: list[str], target: str = "local",
               selection_id: str | None = None, job_id: str | None = None) -> dict:
        if target not in {"local", "developer"}:
            raise ArtifactError("Candidate target must be local or developer", 400)
        if not isinstance(regions, list) or not regions:
            raise ArtifactError("Select at least one complete locality")
        if len(regions) > 5000 or len(set(regions)) != len(regions):
            raise ArtifactError("Select between one and 5000 unique regions")
        try:
            normalized = [validate(region) for region in regions]
        except ValueError as exc:
            raise ArtifactError(str(exc), 400) from exc
        if any(is_grid_selection_id(region) for region in normalized):
            raise ArtifactError("Grid selections must be combined into complete localities first")

        staged = []
        for offset in range(0, len(normalized), 100):
            staged.extend(self.staging.stage_many(normalized[offset:offset + 100]))
        identifier = uuid.uuid4().hex
        with self.locked():
            partial = self.root / "candidates" / f".incomplete-{identifier}"
            partial.mkdir(parents=True)
            regions_dir = partial / "regions"
            regions_dir.mkdir()
            log = partial / "assembly.log"
            log.write_text("Candidate selection: " + " ".join(normalized) + "\n")
            summaries: dict[str, dict] = {}
            builds = {}
            assumptions = None
            owned: set[str] = set()
            try:
                for manifest in staged:
                    region = validate(manifest["region_id"])
                    source = self.staging.artifacts_path(manifest["staging_id"])
                    before = inventory(source)
                    summary = self._regional_summary(source, region)
                    if assumptions is not None and assumptions != summary["assumptions"]:
                        raise ArtifactError("Selected regions use mixed PV assumptions", 409)
                    assumptions = summary["assumptions"]
                    overlap = owned.intersection(summary["ladder"])
                    if overlap:
                        raise ArtifactError(
                            f"Selected regions overlap on building {next(iter(overlap))}", 409)
                    owned.update(summary["ladder"])
                    destination = regions_dir / region
                    shutil.copytree(source, destination)
                    if inventory(source) != before or inventory(destination) != before:
                        raise ArtifactError("A frozen regional input changed during candidate capture", 409)
                    summaries[region] = summary
                    builds[region] = {
                        "staging_id": manifest["staging_id"],
                        "manifest_sha256": manifest_hash(self.staging.root / manifest["staging_id"]),
                    }
                assembly_ref = self._assembly_ref()
                self._assemble(sorted(summaries), partial, log)
                if self._assembly_ref() != assembly_ref:
                    raise ArtifactError(
                        "Assembly code or config changed during candidate creation; retry",
                        409)
                frontend_ref = self._copy_frontend(partial / "site", identifier, summaries)
                manifest = {
                    "schema_version": SCHEMA_VERSION,
                    "candidate_id": identifier,
                    "selection_id": selection_id,
                    "job_id": job_id,
                    "created_at": now(),
                    "target": target,
                    "regions": sorted(summaries),
                    "councils": sorted({region.split("/", 1)[0] for region in summaries}),
                    "complete_selection": True,
                    "region_builds": builds,
                    "summaries": summaries,
                    "output_contract_version": CONTRACT_VERSION,
                    "frontend_source_sha256": frontend_ref,
                    "assembly_ref": assembly_ref,
                    "warnings": [],
                    "site_inventory": inventory(partial / "site"),
                    "region_inventory": inventory(partial / "regions"),
                }
                _atomic(partial / "manifest.json", manifest)
                final = self.path(identifier)
                final.parent.mkdir(parents=True, exist_ok=True)
                partial.rename(final)
                self.verify(identifier)
                return manifest
            except Exception:
                raise

    def manifest(self, identifier: str) -> dict:
        document = _read(self.path(identifier) / "manifest.json")
        if (document.get("schema_version") != SCHEMA_VERSION
                or document.get("candidate_id") != identifier
                or not isinstance(document.get("regions"), list)
                or not isinstance(document.get("summaries"), dict)
                or not isinstance(document.get("region_builds"), dict)
                or not isinstance(document.get("site_inventory"), list)
                or not isinstance(document.get("region_inventory"), list)):
            raise ArtifactError("Invalid council candidate manifest", 409)
        if set(document["regions"]) != set(document["summaries"]) or set(document["regions"]) != set(
                document["region_builds"]):
            raise ArtifactError("Candidate region inventories disagree", 409)
        if not document.get("complete_selection"):
            raise ArtifactError("Candidate selection is incomplete", 409)
        return document

    def verify(self, identifier: str) -> dict:
        manifest = self.manifest(identifier)
        directory = self.path(identifier)
        if inventory(directory / "site") != manifest["site_inventory"]:
            raise ArtifactError("Candidate site integrity failed", 409)
        if inventory(directory / "regions") != manifest["region_inventory"]:
            raise ArtifactError("Candidate regional inventory failed", 409)
        for region, summary in manifest["summaries"].items():
            if self._regional_summary(directory / "regions" / region, region) != summary:
                raise ArtifactError("Candidate regional summary differs from its frozen input", 409)
        if set(path.name for path in directory.iterdir()) != {
                "manifest.json", "site", "regions", "assembly.log"}:
            raise ArtifactError("Candidate contains unexpected files", 409)
        return manifest

    def list(self) -> list[dict]:
        candidates = self.root / "candidates"
        if not candidates.is_dir():
            return []
        values = []
        for path in sorted(candidates.glob("*")):
            if path.name.startswith("."):
                continue
            document = self.manifest(path.name)
            values.append({key: document[key] for key in (
                "candidate_id", "selection_id", "job_id", "created_at", "target",
                "regions", "councils", "complete_selection", "warnings")})
        values.sort(key=lambda item: (item["created_at"], item["candidate_id"]))
        return values


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=ROOT / "data")
    parser.add_argument("--candidate-root", type=Path)
    parser.add_argument("--python", default=sys.executable)
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("create")
    create.add_argument("regions", nargs="+")
    create.add_argument("--target", choices=("local", "developer"), default="local")
    create.add_argument("--selection-id")
    create.add_argument("--job-id")
    verify = sub.add_parser("verify")
    verify.add_argument("candidate_id")
    sub.add_parser("list")
    args = parser.parse_args(argv)
    store = CouncilCandidateStore(
        args.data, root=args.candidate_root, python=args.python)
    if args.action == "create":
        result = store.create(
            args.regions, target=args.target,
            selection_id=args.selection_id, job_id=args.job_id)
        print(json.dumps(result, indent=2))
    elif args.action == "verify":
        result = store.verify(args.candidate_id)
        print(json.dumps({"candidate_id": args.candidate_id, "verified": True,
                          "regions": result["regions"]}, indent=2))
    else:
        print(json.dumps(store.list(), indent=2))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ArtifactError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(2)
