"""Push the combined, served data set to the tiles bucket, under a version.

    python tools/publish_served.py 42              # -> gs://solar-potential-map-tiles/v42/data/
    python tools/publish_served.py 42 --public     # ...and grant public read (idempotent)
    python tools/publish_served.py 42 --keep 3     # ...and delete all but the newest 3 versions
                                                   #    and every milestone (a multiple of MILESTONE_EVERY)
    python tools/publish_served.py --list          # what the bucket holds

Then in site-config.js:  dataBase: "https://storage.googleapis.com/solar-potential-map-tiles/v42/",
and dataVersion: "42". The page prefixes every data URL with dataBase
(rooftop-solar.html, DATA_BASE), so nothing else changes. tools/deploy_from_vm.sh
does all of this.

Writing or pruning requires SOLAR_PUBLICATION_TOKEN and
SOLAR_PUBLICATION_GENERATION from the shared production guard. The caller
must hold the guard through the gate and the Git site-config switch, not just
the upload; failed or interrupted callers retain it for manual recovery.

WHY A VERSION FOLDER. Tiles are fetched by byte range and cached by the
browser; replacing a file in place under a URL the page already holds is how
a client ends up reading the header of one build and the tiles of another.
A new version is a new folder, never changed after upload -- so its files are
served with a year-long cache -- and rolling back is pointing site-config.js
at an older folder. --keep holds the newest N for exactly that.

WHY MILESTONES. The newest three reach back only a few days when versions
ship daily, too short to undo a direction that turns out wrong after a week
or two. Every version that is a multiple of MILESTONE_EVERY is never pruned,
so a revert can go back to v85, v80, ... A version is about 1 GB (v90:
1.01 GB), about US$0.02 a month in Standard storage.

WHY A SEPARATE BUCKET. gs://solar-potential-map-data holds models and build inputs
and must stay private. gs://solar-potential-map-tiles holds only what the page
serves, has CORS for Range requests, and is the one that is made public.

WHY NOT GITHUB. The repository reached 2.3 GB with 42 copies of the panel
tiles in its history, and the panel tiles alone passed GitHub's 50 MB warning
(58 MB at v42; 100 MB is refused). Pages caps a site at 1 GB. The code and the
page stay on GitHub; the data lives here.
"""

import argparse
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from tools.publication_guard import PublicationGuard, tiles_bucket
from tools.served_outputs import GZIP_DIRS, SERVED_DIRS, SERVED_FILES, STATIC_DIRS

DATA = ROOT / "data"


BUCKET = tiles_bucket()
PUBLIC_BASE = f"https://storage.googleapis.com/{BUCKET.removeprefix('gs://')}"
CACHE = "public, max-age=31536000, immutable"


def _run(cmd, **kw):
    return subprocess.run(cmd, check=True, **kw)


def versions():
    """Version numbers present in the bucket, ascending."""
    # check=True: a failed listing must not read as an empty bucket
    r = subprocess.run(["gcloud", "storage", "ls", f"{BUCKET}/"], capture_output=True, text=True, check=True)
    return sorted(int(m.group(1)) for m in re.finditer(r"/v(\d+)/", r.stdout))


def publish(version, fresh_terrain=False):
    PublicationGuard(BUCKET).verify(os.environ.get("SOLAR_PUBLICATION_TOKEN"),
                                    os.environ.get("SOLAR_PUBLICATION_GENERATION"))
    base = f"{BUCKET}/v{version}/data"
    missing = [f for f in ("panel_layouts.pmtiles", "buildings.pmtiles", "building_cells.pmtiles")
               if not (DATA / f).exists()]
    if missing:
        raise SystemExit(f"not a combined build: missing {missing} -- run src/combine_regions.py first")
    # A version folder is written once. Publishing into one that exists (after
    # a rollback, or two publishers at once) mixes two builds under year-long
    # immutable caching.
    have = versions()
    if int(version) in have:
        raise SystemExit(f"v{version} already exists in {BUCKET} -- publish as v{max(have) + 1}")
    for f in SERVED_FILES:
        p = DATA / f
        if p.exists():
            _run(["gcloud", "storage", "cp", "-q", f"--cache-control={CACHE}", str(p), f"{base}/{f}"])
    for d in SERVED_DIRS:
        p = DATA / d
        if p.is_dir():
            if d in GZIP_DIRS:
                # stored gzip-encoded (rsync can only compress in transit)
                _run(["gcloud", "storage", "cp", "-r", "-q", f"--cache-control={CACHE}",
                      "--gzip-local-all", f"{p}/*", f"{base}/{d}/"])
            else:
                _run(["gcloud", "storage", "rsync", "-r", "-q", f"--cache-control={CACHE}",
                      str(p), f"{base}/{d}"])
    older = [v for v in versions() if v < int(version)]
    for d in STATIC_DIRS:
        if fresh_terrain and (DATA / d).is_dir():
            _run(["gcloud", "storage", "rsync", "-r", "-q", f"--cache-control={CACHE}",
                  str(DATA / d), f"{base}/{d}"])
        elif older:
            _run(["gcloud", "storage", "rsync", "-r", "-q",
                  f"{BUCKET}/v{older[-1]}/data/{d}", f"{base}/{d}"])
        elif (DATA / d).is_dir():
            _run(["gcloud", "storage", "rsync", "-r", "-q", f"--cache-control={CACHE}",
                  str(DATA / d), f"{base}/{d}"])
        else:
            raise SystemExit(f"no {d} to publish: no older version to copy it from and none in data/")
    return f"{PUBLIC_BASE}/v{version}/"


def site_versions():
    """The versions site-config.js points at: dataVersion AND dataBase's folder.
    A rollback points dataBase at an older folder and leaves dataVersion, so
    protecting dataVersion alone could delete the folder being served."""
    try:
        cfg = (ROOT / "site-config.js").read_text()
    except OSError:
        return set()
    return {int(v) for v in re.findall(r'dataVersion:\s*"(\d+)"', cfg)
            + re.findall(r'dataBase:\s*"[^"]*/v(\d+)/', cfg)}


MILESTONE_EVERY = 5


def to_prune(vs, keep, protect=()):
    """Versions to delete: all but the newest `keep`, never one in `protect`
    and never a milestone (a multiple of MILESTONE_EVERY)."""
    vs = sorted(vs)
    old = vs[:-keep] if keep > 0 else []
    return [v for v in old if v not in set(protect) and v % MILESTONE_EVERY]


def prune(keep, protect=()):
    """Delete all but the newest `keep` versions, never one in `protect`, one
    site-config.js points at, or a milestone."""
    PublicationGuard(BUCKET).verify(os.environ.get("SOLAR_PUBLICATION_TOKEN"),
                                    os.environ.get("SOLAR_PUBLICATION_GENERATION"))
    for v in to_prune(versions(), keep, set(protect) | site_versions()):
        _run(["gcloud", "storage", "rm", "-r", "-q", f"{BUCKET}/v{v}/"])
        print(f"  deleted v{v}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("version", nargs="?")
    ap.add_argument("--public", action="store_true",
                    help="grant allUsers objectViewer on the bucket (idempotent)")
    ap.add_argument("--keep", type=int, default=0,
                    help="after publishing, delete all but the newest N versions")
    ap.add_argument("--protect", type=int, action="append", default=[],
                    help="a version --keep must not delete (the one live now)")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--fresh-terrain", action="store_true",
                    help="upload data/terrain (a new build) instead of copying the previous version's")
    a = ap.parse_args()
    if a.list:
        print("versions in bucket:", ", ".join(f"v{v}" for v in versions()) or "none")
        return 0
    if not a.version:
        ap.error("version required")
    url = publish(a.version, fresh_terrain=a.fresh_terrain)
    if a.public:
        _run(["gcloud", "storage", "buckets", "add-iam-policy-binding", BUCKET,
              "--member=allUsers", "--role=roles/storage.objectViewer", "-q"], capture_output=True)
        print("public read granted on", BUCKET)
    if a.keep:
        prune(a.keep, protect=set(a.protect) | {int(a.version)})
    print(f"served set at {url}")
    print(f'site-config.js:  dataBase: "{url}",  dataVersion: "{a.version}"')
    return 0


if __name__ == "__main__":
    sys.exit(main())
