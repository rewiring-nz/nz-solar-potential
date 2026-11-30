#!/usr/bin/env python3
"""Build reusable PMTiles render caches from cached council GeoPackages.

GeoPackages remain the source and calculation cache. The generated PMTiles are
viewport-scaled display assets and are rebuilt only when the LINZ export id,
layer version or source file size changes.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SOURCE_ROOT = DATA / "sources" / "linz"
RENDER_ROOT = DATA / "pipeline_web" / "cache" / "render" / "council-outlines"
SOURCE_LAYER = "nz_building_outlines"
PMTILES_LAYER = "council_buildings"
MIN_ZOOM = 13
MAX_ZOOM = 16
RENDER_SCHEMA = 1
SELECT = "building_id,name,use,suburb_locality,town_city,territorial_authority"


def _source_signature(gpkg: Path, manifest: dict) -> dict:
    return {
        "export_id": manifest.get("export_id"),
        "layer_version": manifest.get("layer_version"),
        "source_size": gpkg.stat().st_size,
        "minzoom": MIN_ZOOM,
        "maxzoom": MAX_ZOOM,
        "source_layer": PMTILES_LAYER,
        "render_schema": RENDER_SCHEMA,
    }


def _cached(manifest_path: Path, signature: dict) -> bool:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        pmtiles = manifest_path.parent / "buildings.pmtiles"
        return manifest.get("source") == signature and pmtiles.is_file() and pmtiles.stat().st_size > 0
    except (OSError, UnicodeError, json.JSONDecodeError):
        return False


def build_one(gpkg: Path, source_manifest: dict, *, force: bool = False) -> Path | None:
    out_dir = RENDER_ROOT / gpkg.parent.name
    render_manifest = out_dir / "manifest.json"
    signature = _source_signature(gpkg, source_manifest)
    if not force and _cached(render_manifest, signature):
        return out_dir / "buildings.pmtiles"
    if shutil.which("ogr2ogr") is None or shutil.which("tippecanoe") is None:
        raise RuntimeError("ogr2ogr and tippecanoe are required to build council outline tiles")

    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="council-render-", dir=out_dir) as tmp_name:
        tmp = Path(tmp_name)
        geojson = tmp / "buildings.geojsons"
        pmtiles = tmp / "buildings.pmtiles"
        subprocess.run([
            "ogr2ogr", "-f", "GeoJSONSeq", "-t_srs", "EPSG:4326",
            "-select", SELECT, str(geojson), str(gpkg), SOURCE_LAYER,
        ], check=True, cwd=ROOT)
        subprocess.run([
            "tippecanoe", "-q", "--force", "-l", PMTILES_LAYER,
            "-Z", str(MIN_ZOOM), "-z", str(MAX_ZOOM),
            "--no-feature-limit", "--no-tile-size-limit", "--simplification=2",
            "-o", str(pmtiles), str(geojson),
        ], check=True, cwd=ROOT)
        os.replace(pmtiles, out_dir / "buildings.pmtiles")

    authority = source_manifest.get("territorial_authority") or gpkg.parent.name
    record = {
        "schema": 1,
        "territorial_authority": authority,
        "source_path": gpkg.relative_to(DATA.parent).as_posix(),
        "source": signature,
        "features": source_manifest.get("features"),
        "rendered_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "pmtiles_bytes": (out_dir / "buildings.pmtiles").stat().st_size,
    }
    tmp_manifest = out_dir / "manifest.json.tmp"
    tmp_manifest.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    tmp_manifest.replace(render_manifest)
    return out_dir / "buildings.pmtiles"


def build_all(*, force: bool = False, council: str | None = None) -> list[Path]:
    built = []
    for source_manifest_path in sorted(SOURCE_ROOT.rglob("manifest.json")):
        try:
            source_manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, json.JSONDecodeError):
            continue
        authority = str(source_manifest.get("territorial_authority") or "")
        if council and council.casefold() not in {authority.casefold(), source_manifest_path.parent.name}:
            continue
        gpkg = source_manifest_path.parent / "building_outlines.gpkg"
        if not gpkg.is_file():
            continue
        output = build_one(gpkg, source_manifest, force=force)
        if output is not None:
            built.append(output)
    return built


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("council", nargs="?", help="council name or cache-directory slug")
    parser.add_argument("--force", action="store_true", help="rebuild even when source signatures match")
    args = parser.parse_args(argv)
    outputs = build_all(force=args.force, council=args.council)
    if not outputs:
        raise SystemExit("no matching cached council GeoPackages found")
    for output in outputs:
        print(f"{output} ({output.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
