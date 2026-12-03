"""Fetch and pack the ERA5 daily sunlight cells a region needs for its
low-solar runs (low_solar.js, Resilience).

    python tools/fetch_era5_cells.py --region <region id>      # data/regions/<id>/locality.json or config.REGIONS
    python tools/fetch_era5_cells.py --bbox 168.5,-45.3,169.5,-44.5
    python tools/fetch_era5_cells.py --all-regions             # every region under data/regions/ and config.REGIONS

The map finds a roof's cell in climate/era5/index.json: the nearest
valley-level 0.25 degree cell within 0.4 degrees, else none, and then the card
has no Resilience. Before this tool only the Queenstown Lakes and Auckland
cells had been fetched, by hand. This takes the bbox, pads it by PAD_DEG so a
roof near its edge still has its valley cells around it, and fetches every
0.25 degree grid point in it not already packed. Responses are cached in
data/era5_raw/ (not in git); tools/pack_era5_daily.py packs them and merges
them into the index, keeping the station maps.

A newly fetched cell has no station map until `tools/station_qmap.py` is
rerun with a pyranometer near it (climate/stations.json); until then it is
raw ERA5, which undercounts dark days and cannot hold inversion fog.
`tools/sunlight_coverage.py` lists which cells have a station.

Source: ERA5 reanalysis (Copernicus Climate Change Service) via Open-Meteo,
CC BY 4.0. One cell is 1940-2025, ~31,000 days, one variable.
"""
import argparse
import json
import math
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
RAW = ROOT / "data" / "era5_raw"
ERA5 = ROOT / "climate" / "era5"
PAD_DEG = 0.4          # as low_solar.js: a roof uses a cell up to 0.4 degrees away
STEP = 0.25
API = ("https://archive-api.open-meteo.com/v1/archive?latitude={lat}&longitude={lon}"
       "&start_date=1940-01-01&end_date=2025-12-31&daily=shortwave_radiation_sum"
       "&models=era5&timezone=Pacific%2FAuckland")


def region_bbox(region):
    loc = ROOT / "data" / "regions" / region / "locality.json"
    if loc.exists():
        return json.loads(loc.read_text())["bbox"]
    import config
    if region in config.REGIONS:
        return config.REGIONS[region]
    raise SystemExit(f"no bbox for region {region!r}: no {loc} and not in config.REGIONS")


def all_region_bboxes():
    out = [json.loads(p.read_text())["bbox"] for p in (ROOT / "data" / "regions").glob("**/locality.json")]
    import config
    return out + list(config.REGIONS.values())


def grid_points(bboxes):
    pts = set()
    for x0, y0, x1, y1 in bboxes:
        la0, la1 = math.floor((y0 - PAD_DEG) / STEP) * STEP, math.ceil((y1 + PAD_DEG) / STEP) * STEP
        lo0, lo1 = math.floor((x0 - PAD_DEG) / STEP) * STEP, math.ceil((x1 + PAD_DEG) / STEP) * STEP
        la = la0
        while la <= la1 + 1e-9:
            lo = lo0
            while lo <= lo1 + 1e-9:
                pts.add((round(la, 2), round(lo, 2)))
                lo += STEP
            la += STEP
    return sorted(pts)


def fetch(lat, lon, dest):
    url = API.format(lat=lat, lon=lon)
    for attempt in range(6):
        try:
            body = urllib.request.urlopen(url, timeout=600).read()
            d = json.loads(body)
            if "daily" not in d:
                raise RuntimeError(d.get("reason", "no daily data"))
            dest.write_bytes(body)
            return True
        # a dropped connection mid-body (http.client.IncompleteRead) is an
        # OSError-family error from read(), not a URLError: uncaught, it ended
        # a region's whole run before anything was packed (3 Dec 2026)
        except (urllib.error.URLError, RuntimeError, TimeoutError, OSError, ValueError,
                __import__("http.client").client.HTTPException) as e:
            if attempt == 5:
                print(f"  {lat:.2f}_{lon:.2f}: gave up ({e})")
                return False
            wait = 60 * (attempt + 1)      # Open-Meteo's free tier answers 429 when pressed
            print(f"  {lat:.2f}_{lon:.2f}: {e}; retrying in {wait} s")
            time.sleep(wait)


def main():
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--region")
    g.add_argument("--bbox", help="min lon,min lat,max lon,max lat (WGS84)")
    g.add_argument("--all-regions", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="list the cells, fetch nothing")
    a = ap.parse_args()

    bboxes = ([region_bbox(a.region)] if a.region else
              [[float(x) for x in a.bbox.split(",")]] if a.bbox else all_region_bboxes())
    have = set()
    if (ERA5 / "index.json").exists():
        have = {c["name"] for c in json.loads((ERA5 / "index.json").read_text())["cells"]}
    pts = grid_points(bboxes)
    todo = [(la, lo) for la, lo in pts if f"{la:.2f}_{lo:.2f}" not in have]
    print(f"{len(pts)} cells cover the area; {len(pts) - len(todo)} already packed; {len(todo)} to fetch")
    if a.dry_run or not todo:
        return
    RAW.mkdir(parents=True, exist_ok=True)
    got = 0
    for la, lo in todo:
        dest = RAW / f"cell_{la:.2f}_{lo:.2f}.json"
        if dest.exists() or fetch(la, lo, dest):
            got += 1
            print(f"  {la:.2f}_{lo:.2f}")
        time.sleep(2)
    if got:
        subprocess.run([sys.executable, str(ROOT / "tools" / "pack_era5_daily.py"), str(RAW)], check=True)
    print(f"{got} of {len(todo)} fetched. Rerun tools/station_qmap.py <dir> to give new cells their station maps.")


if __name__ == "__main__":
    main()
