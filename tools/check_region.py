#!/usr/bin/env python3
"""Is a built region fit to go on the map? Fails loudly; run before the combine.

    python tools/check_region.py <region id> [<region id> ...]
    python tools/check_region.py <region id> --version 95     # also what is published

THE RULE. A region is combined and published only when this passes. Every
check here is a fault that reached the live map, or the deploy gate, without
any step failing, when Island Bay, Hillcrest and Somerfield were added in
December 2026: the gate compares buildings that are live with the same
buildings rebuilt, so it says almost nothing about a region that is new.

WHAT EACH CHECK IS FOR (FAIL stops; WARN is printed and counted):
  pins               no pinned sources: the automatic choice took a survey with
                     no point cloud and rural photos
  point cloud        tiles the region lists that are not on disk; a second
                     year of the same tile in the shared folder (two surveys
                     mixed in every roof's returns)
  photos             missing, or coarser than 0.1 m; no pixels under buildings
  surface            no height under buildings (a survey edge, sea, a gap)
  distant terrain    the wide DEM has no height here: every roof was modelled
                     with an open far horizon (Island Bay, Somerfield)
  weather cell       no ERA5 cell near: the sun is not scaled to the place and
                     the page has no long-term record (WARN)
  roofs read         the roof reader read too few roofs (it reads nothing
                     without point returns)
  photo lean         image_shift.json missing or empty: the whole region is
                     drawn at the LiDAR position
  stage warning      a stage that must not stop a build went on without its
                     result (data/regions/<region>/stage_warnings.json)
  built              buildings with no estimate, no panels at all, a build
                     log with FAILED, WARN or an open horizon
  emitted            files the page reads that are missing; an empty address
                     search (all three clones)
  site               no electricity price region or search entry in
                     site-config.js: homes priced at Queenstown's prices
  published          (--version) no 3D terrain tiles for the region in that
                     version; its sun file missing

It reads files and, with --version, a few public URLs. It changes nothing.
"""
import argparse
import json
import math
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data"
TILES = "https://storage.googleapis.com/solar-potential-map-tiles"

PHOTO_MAX_M = 0.11          # the build's colour grid is 0.1 m
MIN_ESTIMATED = 0.85        # share of buildings with an estimate (v92: 0.95 to 0.97)
MIN_READ = 0.60             # share of outlines of 30 m2 or more read by the reader (v92: 0.98)
MIN_ADDRESS_SHARE = 0.30    # address points per building (v92: 1.2 to 2.6)
ERA5_MAX_DEG = 0.40         # low_solar.js getCell
SAMPLE = 300


def _head(url):
    try:
        urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30)
        return True
    except (urllib.error.HTTPError, urllib.error.URLError, OSError):
        return False


def _tile(lon, lat, z=17):
    n = 2 ** z
    x = int((lon + 180) / 360 * n)
    y = int((1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n)
    return f"{z}/{x}/{y}.png"


class Report:
    def __init__(self, region):
        self.region, self.rows = region, []

    def add(self, level, check, detail):
        self.rows.append((level, check, detail))

    def ok(self, check, detail=""):
        self.add("ok", check, detail)

    def fail(self, check, detail):
        self.add("FAIL", check, detail)

    def warn(self, check, detail):
        self.add("WARN", check, detail)

    def print(self):
        print(f"\n{self.region}")
        for level, check, detail in self.rows:
            print(f"  {level:4s}  {check:16s} {detail}")

    @property
    def failed(self):
        return sum(1 for r in self.rows if r[0] == "FAIL")


def check(region, version=None, site_config=None):
    import numpy as np
    from src import region_ids
    from src.region_build import area_paths, area_bbox_wgs84
    from src.surveys import region_pins

    R = Report(region)
    paths = area_paths(region)
    d = paths["dir"]
    out = DATA / "out" / region
    locality = region_ids.is_locality_id(region)
    try:
        bbox = area_bbox_wgs84(region)
    except Exception as e:
        R.fail("region", f"no bbox: {e}")
        return R
    lon, lat = (bbox[0] + bbox[2]) / 2, (bbox[1] + bbox[3]) / 2

    # --- inputs ---
    pins = region_pins(region)
    if locality and not pins:
        R.fail("pins", "no pins/<region>.json: run tools/plan_sources.py <region> --write")
    elif pins and not pins.get("pointcloud_bulk_url"):
        R.fail("pins", "no pointcloud_bulk_url: the reader reads nothing")
    elif pins:
        R.ok("pins", "point cloud " + pins["pointcloud_bulk_url"].rsplit("/", 1)[-1])

    listing = d / "pointcloud_tiles.txt"
    tiles = [t for t in listing.read_text().split() if t] if listing.is_file() else []
    pc = DATA / "pointcloud"
    missing = [t for t in tiles if not (pc / t).exists() and not (pc / t.replace(".laz", ".copc.laz")).exists()]
    if not tiles and not locality:
        R.warn("point cloud", "an old district region with no tile list: its tiles are not checked")
    elif not tiles:
        R.fail("point cloud", "the region lists no point-cloud tiles")
    elif missing:
        R.fail("point cloud", f"{len(missing)} of {len(tiles)} tiles not on disk, e.g. {missing[0]}")
    else:
        twins = []
        for t in tiles:                      # CL2_<sheet>_<year>_<tile>.laz
            m = re.match(r"(CL2_[A-Z0-9]+)_(\d{4})_(.+)\.laz$", t)
            if m:
                twins += [p.name for p in pc.glob(f"{m.group(1)}_*_{m.group(3)}*.laz") if f"_{m.group(2)}_" not in p.name]
        if twins:
            R.fail("point cloud", f"{len(twins)} tiles of another year share the folder (e.g. {twins[0]}): two surveys would be mixed")
        else:
            R.ok("point cloud", f"{len(tiles)} tiles")

    import geopandas as gpd
    import rasterio
    outlines_path = d / "building_outlines.geojson"
    try:
        g = gpd.read_file(outlines_path).to_crs(2193)
    except Exception as e:
        R.fail("outlines", str(e))
        return R
    big = g[g.geometry.area >= 30.0]
    pts = [(p.x, p.y) for p in big.geometry.representative_point().sample(min(SAMPLE, len(big)), random_state=1)] if len(big) else []

    def valid_share(path, zero_is_empty=False):
        with rasterio.open(path) as r:
            vals = np.array([v for v in r.sample(pts, masked=True)], dtype=object)
            ok = 0
            for v in vals:
                a = np.ma.masked_invalid(np.ma.asarray(v, dtype=float))
                good = not np.ma.is_masked(a[0])
                if good and zero_is_empty:
                    good = float(np.ma.filled(a, 0).sum()) > 0
                ok += bool(good)
            return ok / max(1, len(pts)), abs(r.transform.a)

    if not paths["imagery"].exists():
        R.fail("photos", "no imagery_mosaic.tif: the reader and the obstruction step have no photo")
    else:
        share, res = valid_share(paths["imagery"], zero_is_empty=True)
        if res > PHOTO_MAX_M:
            R.fail("photos", f"{res:.2f} m pixels: coarser than the 0.1 m the build works at")
        elif share < 0.98:
            R.fail("photos", f"no photo under {100 * (1 - share):.0f}% of sampled buildings")
        else:
            R.ok("photos", f"{res:.3f} m pixels")
    if not paths["dsm"].exists():
        R.fail("surface", "no dsm_mosaic.tif")
    else:
        share, _ = valid_share(paths["dsm"])
        R.ok("surface") if share >= 0.99 else R.fail("surface", f"no height under {100 * (1 - share):.0f}% of sampled buildings")

    from src.fetch_dem_wide import mosaic_has_terrain
    wide = DATA / "dem_wide_mosaic.tif"
    has = mosaic_has_terrain(wide, [region]) if wide.exists() else False
    # The centre of a coastal locality's box can be sea, where the DEM has no
    # height (Breaker Bay, Lyall Bay, Dec 2026): then the buildings decide.
    under = None
    if not has and wide.exists() and pts:
        with rasterio.open(wide) as r:
            if r.crs and r.crs.to_epsg() == 2193:
                under, _ = valid_share(wide)
    if has:
        R.ok("distant terrain")
    elif under is not None and under >= 0.99:
        R.ok("distant terrain", "box centre is sea; height under the buildings")
    else:
        R.fail("distant terrain", "the wide DEM has no height here: run src/fetch_regions.py for the region, then rebuild")

    try:
        cells = json.loads((ROOT / "climate" / "era5" / "index.json").read_text()).get("cells", [])
        near = any(abs(float(c["lat"]) - lat) <= ERA5_MAX_DEG and abs(float(c["lon"]) - lon) <= ERA5_MAX_DEG
                   for c in (cells.values() if isinstance(cells, dict) else cells) if isinstance(c, dict))
    except Exception:
        near = False
    R.ok("weather cell") if near else R.warn("weather cell", "no ERA5 cell within 0.4 deg: sun not scaled to the place, no long-term record on the page")

    # --- build ---
    ids = [int(i) for i in big["building_id" if "building_id" in big else "id"]] if len(big) else []
    faces = DATA / "student_faces"
    read = sum(1 for i in ids if (faces / f"{i}.json").exists())
    share = read / max(1, len(ids))
    (R.ok if share >= MIN_READ else R.fail)("roofs read", f"{read:,} of {len(ids):,} outlines of 30 m2 or more ({share:.0%})")

    shift = d / "image_shift.json"
    try:
        n_shift = len(json.loads(shift.read_text()))
    except Exception:
        n_shift = 0
    R.ok("photo lean", f"{n_shift:,} roofs placed") if n_shift else R.fail("photo lean", "image_shift.json missing or empty")

    try:
        notes = json.loads((d / "stage_warnings.json").read_text())
    except (OSError, ValueError):
        notes = {}
    for stage, note in notes.items():
        R.fail("stage warning", f"{stage}: {note[:120]}")

    summary = {}
    try:
        summary = json.loads((out / "summary.json").read_text())
    except Exception:
        R.fail("built", "no data/out/<region>/summary.json: not emitted")
    if summary:
        n, n_est = summary.get("n", 0), summary.get("n_est", 0)
        if n and n_est / n < MIN_ESTIMATED:
            R.fail("built", f"only {n_est:,} of {n:,} buildings have an estimate")
        elif not summary.get("panel_count"):
            R.fail("built", "no panels on any roof")
        elif summary.get("elevation") != "lidar":
            R.fail("built", f"elevation is {summary.get('elevation')!r}, not lidar")
        else:
            R.ok("built", f"{n_est:,} of {n:,} with an estimate, {summary.get('panel_count'):,} panels, commit {summary.get('git')}")
        addresses = summary.get("addresses", 0)
        missing_files = [f for f in ("buildings.pmtiles", "panel_layouts.pmtiles", "cells.json", "sun.json", "addresses.json")
                         if not (out / f).exists()]
        if missing_files:
            R.fail("emitted", "missing " + ", ".join(missing_files))
        elif not summary.get("heatmap_tiles") or not summary.get("detail_tiles"):
            R.fail("emitted", f"heat-map tiles {summary.get('heatmap_tiles')}, detail tiles {summary.get('detail_tiles')}")
        elif n and addresses < MIN_ADDRESS_SHARE * n:
            R.fail("emitted", f"{addresses:,} addresses for {n:,} buildings: run add_addresses, then emit_region")
        else:
            R.ok("emitted", f"{addresses:,} addresses, {summary.get('heatmap_tiles')} heat-map tiles")
        try:
            fit = json.loads((out / "roof_fit.json").read_text())
            R.ok("roof fit", f"{len(fit['roofs']):,} of {fit['buildings']:,} roofs carry the placement warning")
        except Exception:
            R.fail("roof fit", "no data/out/<region>/roof_fit.json: run tools/roof_fit.py <region> --served")

    log = DATA / "build_logs" / (region_ids.file_slug(region) + ".log")
    if log.is_file():
        text = log.read_text(errors="replace")
        last = text[text.rfind("build_layout_geojson") if "build_layout_geojson" in text else 0:]
        bad = [l.strip()[:110] for l in last.splitlines()
               if "outside dem_wide_mosaic" in l or re.search(r"\bFAILED\b|Traceback", l)]
        R.fail("build log", f"{len(bad)} line(s), e.g. {bad[0]}") if bad else R.ok("build log")
    else:
        R.warn("build log", "none on this machine (built on a clone: read its uploaded log)")

    # --- site ---
    text = (Path(site_config) if site_config else ROOT / "site-config.js").read_text()
    legacy_default = not locality          # the old district's regions take the site default
    if f'"{region}"' in text or re.search(rf"\b{re.escape(region)}\s*:", text) or legacy_default:
        R.ok("site", "price region set" if not legacy_default else "the district's default price region")
    else:
        R.fail("site", "no priceRegionByArea entry in site-config.js: homes would be priced at the site default")

    # --- published ---
    if version:
        base = f"{TILES}/v{version}/data"
        t = _tile(lon, lat)
        miss = [name for name, url in (("terrain", f"{base}/terrain/{t}"), ("terrain_ground", f"{base}/terrain_ground/{t}"),
                                       ("sun file", f"{base}/sun/{region}.json")) if not _head(url)]
        R.fail("published", f"v{version} has no " + ", ".join(miss) + " for this region") if miss else R.ok("published", f"v{version}: 3D tiles and sun file")
    return R


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("regions", nargs="+")
    ap.add_argument("--version", type=int, help="also check this published version")
    ap.add_argument("--site-config", help="site-config.js to read (default: this checkout's)")
    a = ap.parse_args(argv)
    failed = 0
    for region in a.regions:
        r = check(region, a.version, a.site_config)
        r.print()
        failed += r.failed
    print(f"\n{'NOT FIT TO PUBLISH: ' + str(failed) + ' failed check(s)' if failed else 'all checks passed'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
