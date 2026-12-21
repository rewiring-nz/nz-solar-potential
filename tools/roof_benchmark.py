#!/usr/bin/env python3
"""The public roof-reading benchmark: the hand-drawn roofs as model-ready
tiles, so a change to how roofs are read can be scored without the build
VM, the private bucket or a LINZ key.

    python tools/roof_benchmark.py fetch                 # core + baseline (~190 MB)
    python tools/roof_benchmark.py fetch --training      # also the training readings (~540 MB)
    python tools/roof_benchmark.py survey                # maintainer: the roofs' surveyed outlines, from data/regions
                                  [--also <dir>]         # and from <dir>/<region>/building_outlines.geojson
    python tools/roof_benchmark.py pack <out dir>        # maintainer: write the archives

WHAT IT HOLDS. Every hand-drawn roof in the line set (168, all 100 of
data/roof100.json among them) as data/line_set/typed_sharp/hand/<id>.npz:
a 384 px tile of the map's photo with LiDAR channels, the training targets
and the tile's frame. Also the five folds the reader is trained and scored
on, the faces rebuilt from the drawn lines that the ledger scores against,
the roofs' surveyed outlines (LINZ building outlines, EPSG:2193, in
data/line_set/survey_outlines.geojson; written by `survey`, in the archives
from the version after v1) so a round with the slid surveyed outline
(ROOF100_EDGE=regions_fit) needs no data/regions,
and the current reader's maps for each roof as read by the fold model that
never saw it (data/line_set/heldout_J). With those, `tools/roof_ledger.py
round` reproduces the ledger's round 0 exactly (13 of 99 right; outline
31, lines 38, faces 24; one of the 100 has no roof face once balconies and
canopies are left out). The markup itself, data/roof_labels.json, is
already in Git.

WHAT IT LEAVES OUT. The 30 held-back roofs (data/roof_set.json holdout):
they are scored once, at the end, and nobody studies them, so they are not
handed out. `pack` refuses to write an archive that holds one. Also left
out: the fold models (380 MB each), which can be retrained from the
archives here, and every input under data/regions.

WHY ARCHIVES ON A PUBLIC URL. Contributors have a clone and a browser, not
a Google account in the project's group. The files are LINZ aerial imagery
and LiDAR (CC BY 4.0) cut to roof tiles, plus the project's markup, so they
can be public. Each archive's SHA-256 is in the manifest, and fetch checks
it before extracting anything.
"""
import argparse
import hashlib
import json
import sys
import tarfile
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VERSION = "v1"
BASE_URL = f"https://storage.googleapis.com/solar-potential-map-tiles/benchmark/roof-lines/{VERSION}/"
GCS_DEST = f"gs://solar-potential-map-tiles/benchmark/roof-lines/{VERSION}/"

LS = "data/line_set"
PARTS = {
    "core": {
        "about": "the hand-drawn roofs as tiles, the folds and the faces the ledger scores against",
        "paths": [f"{LS}/typed_sharp/hand", f"{LS}/folds.json",
                  f"{LS}/faces_joined_side.json", f"{LS}/faces_joined_side_unused_m.json",
                  f"{LS}/survey_outlines.geojson"],
    },
    "baseline": {
        "about": "the current reader's maps of each drawn roof, read by the fold model that never saw it",
        "paths": [f"{LS}/heldout_J"],
    },
    "training": {
        "about": "716 paid photo readings as tiles, the reader's other training set",
        "paths": [f"{LS}/typed_sharp/vision"],
    },
}

README = """# NZ solar map: roof-reading benchmark {version}

Tiles of hand-drawn roofs for scoring how roofs are read. Code, instructions
and the markup are in https://github.com/rewiring-nz/nz-solar-potential
(`tools/roof_benchmark.py`, skill `roof-method-change`).

Fetch: `python tools/roof_benchmark.py fetch` from a clone of the repository.

## Attribution

The tiles are cut from LINZ aerial imagery and LiDAR, sourced from the LINZ
Data Service and licensed for reuse under CC BY 4.0
(https://creativecommons.org/licenses/by/4.0/). The roof markup and derived
targets are the NZ solar potential project's. The 30 held-back roofs of the
project's roof set are not included.

## Archives

{parts}
"""


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def holdout_ids():
    rs = json.loads((ROOT / "data/roof_set.json").read_text())
    return {str(x["id"] if isinstance(x, dict) else x) for x in rs["holdout"]}


def roof_ids(paths):
    """Building ids named by the files under these paths (<id>.npz)."""
    ids = set()
    for p in paths:
        p = ROOT / p
        for f in (p.glob("*.npz") if p.is_dir() else []):
            ids.add(f.stem)
    return ids


SURVEY = f"{LS}/survey_outlines.geojson"


def survey_ids(path):
    """Building ids in a surveyed-outlines file."""
    return {str(f["properties"]["building_id"]) for f in json.loads(Path(path).read_text())["features"]}


def write_survey(region_files, ids, held, out):
    """The surveyed outline of each wanted roof, as the region files hold it
    (EPSG:2193, no shift applied), in one small file. A roof in two regions is
    taken from the first file in name order. Held-back roofs are never written."""
    want = set(ids) - set(held)
    got = {}
    for g in sorted(region_files):
        for ft in json.loads(Path(g).read_text())["features"]:
            p = ft["properties"]
            k = str(p.get("building_id") or p.get("id") or ft.get("id"))
            if k in want and k not in got:
                got[k] = {"type": "Feature", "properties": {"building_id": int(k)}, "geometry": ft["geometry"]}
    Path(out).write_text(json.dumps({
        "type": "FeatureCollection",
        "crs": {"type": "name", "properties": {"name": "urn:ogc:def:crs:EPSG::2193"}},
        "features": [got[k] for k in sorted(got, key=int)]}))
    return sorted(want - set(got), key=int)


def cmd_survey(a):
    files = list((ROOT / "data/regions").glob("*/building_outlines.geojson"))
    # regions built on another machine (the VM holds Wanaka, Hawea and Kingston): a folder of
    # <region>/building_outlines.geojson copied from it
    for d in a.also or []:
        files += list(Path(d).glob("*/building_outlines.geojson"))
    if not files:
        sys.exit("no data/regions/*/building_outlines.geojson here: run this where the regions were built")
    ids = roof_ids([f"{LS}/typed_sharp/hand"])
    missing = write_survey(files, ids, holdout_ids(), ROOT / SURVEY)
    print(f"{len(ids) - len(missing)} of {len(ids)} outlines -> {SURVEY}")
    if missing:
        print(f"no surveyed outline found for: {', '.join(missing)}")


def cmd_pack(a):
    out = Path(a.out).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    held = holdout_ids()
    manifest = {"version": VERSION, "parts": {}}
    for name, part in PARTS.items():
        missing = [p for p in part["paths"] if not (ROOT / p).exists()]
        if missing:
            sys.exit(f"{name}: missing {', '.join(missing)}"
                     + (" (write it with `roof_benchmark.py survey`)" if SURVEY in missing else ""))
        ids = roof_ids(part["paths"])
        if SURVEY in part["paths"]:
            ids |= survey_ids(ROOT / SURVEY)
        if ids & held:
            sys.exit(f"{name}: holds held-back roofs {sorted(ids & held)[:5]}; refusing to pack")
        arc = out / f"{name}.tar.gz"
        with tarfile.open(arc, "w:gz") as t:
            for p in part["paths"]:
                t.add(ROOT / p, arcname=p)
        manifest["parts"][name] = {"file": arc.name, "bytes": arc.stat().st_size,
                                   "sha256": sha256(arc), "roofs": len(ids),
                                   "about": part["about"], "paths": part["paths"]}
        print(f"  {arc.name:<20} {arc.stat().st_size / 1e6:7.1f} MB  {len(ids)} roofs")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1))
    lines = "\n".join(f"- `{p['file']}` ({p['bytes'] / 1e6:.0f} MB, {p['roofs']} roofs): {p['about']}"
                      for p in manifest["parts"].values())
    (out / "README.md").write_text(README.format(version=VERSION, parts=lines))
    print(f"wrote {out}. Publish with:\n  gcloud storage cp {out}/* {GCS_DEST} "
          f"--project solar-potential-map-512020")


def safe_extract(arc, dest):
    """Extract only regular files and folders under data/line_set/."""
    with tarfile.open(arc, "r:gz") as t:
        members = t.getmembers()
        for m in members:
            p = Path(m.name)
            if p.is_absolute() or ".." in p.parts or not m.name.startswith(LS) or not (m.isfile() or m.isdir()):
                sys.exit(f"{arc.name}: refusing unexpected entry {m.name!r}")
        if hasattr(tarfile, "data_filter"):      # Python 3.12+: the standard safe filter as well
            t.extractall(dest, members=members, filter="data")
        else:
            t.extractall(dest, members=members)


def download(url, dest):
    with urllib.request.urlopen(url) as r, open(dest, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        done = 0
        for block in iter(lambda: r.read(1 << 20), b""):
            f.write(block)
            done += len(block)
            # a running counter on a terminal; in a log, one line per file
            if total and sys.stdout.isatty():
                print(f"\r  {dest.name}: {done / 1e6:.0f} of {total / 1e6:.0f} MB", end="", flush=True)
    print(f"  {dest.name}: {done / 1e6:.0f} MB" if not sys.stdout.isatty() else "")


def cmd_fetch(a):
    base = a.base_url.rstrip("/") + "/"
    cache = ROOT / "data/benchmark_download"
    cache.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(base + "manifest.json") as r:
        manifest = json.loads(r.read())
    want = ["core", "baseline"] + (["training"] if a.training else [])
    for name in want:
        part = manifest["parts"][name]
        arc = cache / part["file"]
        if not (arc.exists() and sha256(arc) == part["sha256"]):
            download(base + part["file"], arc)
            if sha256(arc) != part["sha256"]:
                arc.unlink()
                sys.exit(f"{part['file']}: checksum mismatch; download removed, nothing extracted")
        safe_extract(arc, ROOT)
        print(f"  {name}: {part['roofs']} roofs -> {', '.join(part['paths'])}")
    try:
        import skimage  # noqa: F401 -- the ledger's scorer and src/line_graph.py need it
    except ImportError:
        print("scikit-image is not installed and the ledger needs it: pip install -r requirements.txt")
    print("ready. Try:  SOLAR_LINE_STRAIGHT=1 python tools/roof_ledger.py round baseline data/line_set/heldout_J")
    print("expect:      all 99 right 13, outline 31, lines 38, faces 24")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("fetch", help="download and unpack the benchmark into data/line_set/")
    f.add_argument("--training", action="store_true", help="also the training readings (~540 MB)")
    f.add_argument("--base-url", default=BASE_URL)
    f.set_defaults(fn=cmd_fetch)
    v = sub.add_parser("survey", help="maintainer: write the line-set roofs' surveyed outlines from data/regions")
    v.add_argument("--also", action="append", metavar="DIR",
                   help="a further folder of <region>/building_outlines.geojson (regions built elsewhere)")
    v.set_defaults(fn=cmd_survey)
    p = sub.add_parser("pack", help="maintainer: write the archives, manifest and README")
    p.add_argument("out")
    p.set_defaults(fn=cmd_pack)
    a = ap.parse_args()
    a.fn(a)


if __name__ == "__main__":
    main()
