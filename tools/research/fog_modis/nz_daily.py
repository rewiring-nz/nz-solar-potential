"""Daily MODIS fog features for all of New Zealand on a 0.02 degree land grid.

    python nz_daily.py grid --dem-dir DIR --out OUT          # once: land grid and terrain
    python nz_daily.py fetch --out OUT --start 2002-07-04 --end 2025-12-31 [--workers 6] [--months 5,6,7]

Inland-basin fog is the dark-day weather that ERA5, BARRA2 and Himawari's
sunlight all miss (README.md). MODIS sees it: a smooth grey-white top on the
low ground while the hills above are clear, and a warm top (band 31) where
frontal cloud is cold. This keeps, per day and land cell, what a fog rule
needs, so the rule can be refitted without fetching again.

Per day, four NASA GIBS WMS images of NZ (166.0-178.8 E, 47.6-34.0 S) at
0.004 degrees (3200 x 3400 px, about 450 m; MODIS true colour is 250 m):
Terra and Aqua true colour (about 10:30 and 13:30) and Terra and Aqua band 31
brightness temperature. Each 5 x 5 px block becomes one 0.02 degree cell
(about 2 km), stored only for land cells (Copernicus GLO-90 above 0 m):

    per satellite: brightness, greyness (max-min of RGB), roughness (std of
    brightness over 3 x 3 px, mean over the block; snow on hills is rough,
    a cloud top smooth), band 31 kelvin - 200. uint8 each, 255 = no data.

Output: OUT/days/YYYY-MM-DD.npy, uint8 (n_land, 8): T bright, T grey,
T rough, T kelvin, A bright, A grey, A rough, A kelvin. A layer GIBS holds
no image of for the day is stored as no data (255). A day already on
disk is skipped, so a stopped run resumes. About 0.45 MB a day.

Licences: NASA GIBS imagery is open (acknowledge GIBS); Copernicus DEM GLO-90
is free for any use with attribution.
"""
import argparse
import datetime as dt
import glob
import io
import os
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from PIL import Image

S, N, W, E = -47.6, -34.0, 166.0, 178.8
PX = 0.004
BLOCK = 5                      # 5 px = 0.02 degrees
NX, NY = round((E - W) / PX), round((N - S) / PX)     # 3200, 3400
GX, GY = NX // BLOCK, NY // BLOCK                      # 640, 680
GIBS = ("https://gibs.earthdata.nasa.gov/wms/epsg4326/best/wms.cgi?SERVICE=WMS&REQUEST=GetMap"
        "&VERSION=1.3.0&LAYERS={layer}&CRS=EPSG:4326&BBOX={s},{w},{n},{e}&WIDTH={nx}&HEIGHT={ny}"
        "&FORMAT=image/png&TIME={day}")
LAYERS = {"T": "MODIS_Terra_CorrectedReflectance_TrueColor", "A": "MODIS_Aqua_CorrectedReflectance_TrueColor",
          "BT": "MODIS_Terra_Brightness_Temp_Band31_Day", "BA": "MODIS_Aqua_Brightness_Temp_Band31_Day"}
COLORMAP = "https://gibs.earthdata.nasa.gov/colormaps/v1.3/MODIS_Brightness_Temp_Band31.xml"
Image.MAX_IMAGE_PIXELS = None


def cell_centres():
    lats = N - (np.arange(GY) + 0.5) * BLOCK * PX
    lons = W + (np.arange(GX) + 0.5) * BLOCK * PX
    return lats, lons


def make_grid(dem_dir, out):
    """Land mask, mean and max elevation per 0.02 degree cell from GLO-90 tiles."""
    import rasterio
    from rasterio.merge import merge
    tiles = [rasterio.open(f) for f in sorted(glob.glob(os.path.join(dem_dir, "*.tif")))]
    arr, tr = merge(tiles, bounds=(W, S, E, N), res=(PX, PX), nodata=-9999)
    a = arr[0][:NY, :NX].astype(float)
    a[a <= -9998] = np.nan
    blocks = a.reshape(GY, BLOCK, GX, BLOCK)
    with np.errstate(all="ignore"):
        mean = np.nanmean(blocks, axis=(1, 3))
        mx = np.nanmax(blocks, axis=(1, 3))
    land = np.nan_to_num(mean, nan=0) > 0
    lats, lons = cell_centres()
    os.makedirs(out, exist_ok=True)
    np.savez_compressed(os.path.join(out, "grid.npz"), land=land, elev=mean, elev_max=mx, lats=lats, lons=lons)
    print(f"grid {GY} x {GX}, land cells {land.sum()}")


def colormap():
    xml = urllib.request.urlopen(COLORMAP, timeout=60).read().decode()
    ent = re.findall(r'rgb="([^"]*)" transparent="false" sourceValue="[^"]*" value="\(([\d.]+),([\d.]+)\]"', xml)
    rgb = np.array([[int(v) for v in r.split(",")] for r, _, _ in ent])
    kel = np.array([(float(a) + float(b)) / 2 for _, a, b in ent])
    lut = np.full(1 << 24, np.nan, dtype=np.float32)
    lut[(rgb[:, 0] << 16) | (rgb[:, 1] << 8) | rgb[:, 2]] = kel
    return lut


def get(layer, day):
    """The layer's image, or None where GIBS has no image for the day.

    GIBS answers a day it holds no granules for (band 31 for May 2023 on both
    satellites) with an XML ServiceException, not an image; retrying does not help."""
    url = GIBS.format(layer=LAYERS[layer], s=S, w=W, n=N, e=E, nx=NX, ny=NY, day=day)
    for attempt in range(5):
        try:
            raw = urllib.request.urlopen(url, timeout=180).read()
            if raw.lstrip()[:5] == b"<?xml":
                return None
            return np.asarray(Image.open(io.BytesIO(raw)).convert("RGBA"))
        except Exception as err:  # GIBS answers 5xx under load; back off and retry
            last = err
            time.sleep(10 * (attempt + 1))
    raise RuntimeError(f"{layer} {day}: {last}")


def block_mean(x):
    with np.errstate(all="ignore"):
        return np.nanmean(x[:GY * BLOCK, :GX * BLOCK].reshape(GY, BLOCK, GX, BLOCK), axis=(1, 3))


def q(x, scale, offset=0.0):
    v = np.round((x - offset) * scale)
    return np.where(np.isnan(v), 255, np.clip(v, 0, 254)).astype(np.uint8)


def true_colour(img):
    rgb = img[..., :3].astype(np.float32) / 255
    valid = (img[..., 3] > 0) & (rgb.sum(2) > 0.01)        # swath gaps are transparent or black
    br = rgb.mean(2)
    grey = rgb.max(2) - rgb.min(2)
    from scipy.ndimage import uniform_filter
    m = uniform_filter(br, 3)
    rough = np.sqrt(np.maximum(uniform_filter(br * br, 3) - m * m, 0))
    br[~valid] = np.nan; grey[~valid] = np.nan; rough[~valid] = np.nan
    return block_mean(br), block_mean(grey), block_mean(rough)


def kelvin(img, lut):
    code = (img[..., 0].astype(np.int64) << 16) | (img[..., 1].astype(np.int64) << 8) | img[..., 2]
    k = lut[code]
    k[img[..., 3] == 0] = np.nan
    return block_mean(k)


def one_day(day, out, land, lut):
    path = os.path.join(out, "days", f"{day}.npy")
    if os.path.exists(path) or os.path.exists(path + ".lock"):
        return
    open(path + ".lock", "w").close()        # a second fetch process skips a day in hand
    try:
        _one_day(day, path, land, lut)
    finally:
        os.remove(path + ".lock")


def _one_day(day, path, land, lut):
    cols = []
    for sat, bt in (("T", "BT"), ("A", "BA")):
        tc, b31 = get(sat, day), get(bt, day)
        br, grey, rough = true_colour(tc) if tc is not None else (np.full((GY, GX), np.nan),) * 3
        k = kelvin(b31, lut) if b31 is not None else np.full((GY, GX), np.nan)
        cols += [q(br, 254), q(grey, 254), q(rough, 254 * 4), q(k, 1, 200)]
    feat = np.stack([c[land] for c in cols], axis=1)
    tmp = path + ".tmp.npy"
    np.save(tmp, feat)
    os.replace(tmp, path)


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    g = sub.add_parser("grid"); g.add_argument("--dem-dir", required=True); g.add_argument("--out", required=True)
    f = sub.add_parser("fetch"); f.add_argument("--out", required=True)
    f.add_argument("--start", default="2002-07-04"); f.add_argument("--end", default="2025-12-31")
    f.add_argument("--workers", type=int, default=6)
    f.add_argument("--months", help="comma-separated months to fetch, e.g. 5,6,7 (default all)")
    a = ap.parse_args()
    if a.cmd == "grid":
        return make_grid(a.dem_dir, a.out)
    land = np.load(os.path.join(a.out, "grid.npz"))["land"]
    lut = colormap()
    os.makedirs(os.path.join(a.out, "days"), exist_ok=True)
    d0, d1 = dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end)
    months = {int(m) for m in a.months.split(",")} if a.months else set(range(1, 13))
    days = [(d0 + dt.timedelta(i)).isoformat() for i in range((d1 - d0).days + 1)
            if (d0 + dt.timedelta(i)).month in months]
    done = [0]

    def run(day):
        try:
            one_day(day, a.out, land, lut)
        except Exception as err:
            print(f"fail {day}: {err}", flush=True)
        done[0] += 1
        if done[0] % 50 == 0:
            print(f"{time.strftime('%H:%M:%S')} {done[0]}/{len(days)}", flush=True)

    with ThreadPoolExecutor(a.workers) as ex:
        list(ex.map(run, days))
    print("done", flush=True)


if __name__ == "__main__":
    sys.exit(main())
