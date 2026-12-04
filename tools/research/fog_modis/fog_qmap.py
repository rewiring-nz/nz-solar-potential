"""Dark-day quantile maps for every ERA5 cell from MODIS fog (no station needed).

    python fog_qmap.py check --feat OUT                       # score the rule at the pyranometers
    python fog_qmap.py build --feat OUT [--write]             # one qmap per ERA5 cell

OUT is nz_daily.py's output (grid.npz, days/*.npy).

The rule, measured at five Otago pyranometers over May-July 2016-2025
(README.md): a 0.02 degree cell is fogged on a day when both MODIS passes
show it bright (>= 0.70) and grey (spread < 0.10) and its top is warm
(band 31 >= 264 K; frontal cloud tops are near 240 K, fog tops near 270 K).
A day white on one pass between two fog days is fogged too: fog that lifts
before a pass. On a fogged day the cell's clearness is min(ERA5's, 0.20).

An ERA5 cell's valley is its land cells within 150 m of its lowest land
(and under 800 m): where the towns are, and where the fog lies. The cell is
fogged when half its valley is. index.json "fog" holds a bit per day per
cell from the first MODIS day (bit i of byte i>>3, little-endian; 1 = fogged);
low_solar.js caps a fogged day's clearness at "cap". A quantile map cannot
do this: it keeps ERA5's order of days, so it darkens days ERA5 already calls
dull, not the fog days it calls sunny (README.md). For the years before
MODIS, a qmap maps ERA5's daily share of its month's average onto the fogged
series' share, month by month, in the format tools/station_qmap.py writes;
low_solar.js applies a fog_cell qmap only outside the mask's days. Station
qmaps are listed first, and a cell under a station map takes no fog.
"""
import argparse
import base64
import datetime as dt
import glob
import json
import math
import os
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ERA5 = ROOT / "climate" / "era5"
sys.path.insert(0, str(HERE))
from station_h0 import h0  # noqa: E402

QS = np.round(np.concatenate([[0.0, 0.5, 1.0, 2.0, 3.0], np.arange(5.0, 96.0, 5.0), [97.0, 98.0, 99.0, 99.5, 100.0]]), 1)
BRIGHT, GREY, WARM_K, CAP = 0.66, 0.10, 264.0, 0.20
VALLEY_M, MAX_ELEV = 150.0, 800.0


def load_features(feat):
    g = np.load(os.path.join(feat, "grid.npz"))
    files = sorted(glob.glob(os.path.join(feat, "days", "*.npy")))
    dates = [dt.date.fromisoformat(os.path.basename(f)[:10]) for f in files]
    return g, dates, files


def white(f):
    """(n, 2) bool: each pass bright and grey; NaN-free (no data = not white)."""
    br = f[:, [0, 4]].astype(float); gr = f[:, [1, 5]].astype(float)
    ok = (br < 255) & (gr < 255)
    return ok & (br / 254 >= BRIGHT) & (gr / 254 < GREY)


def warm(f):
    k = f[:, [3, 7]].astype(float)
    k[k == 255] = np.nan
    with np.errstate(all="ignore"):
        return np.nanmean(k, 1) + 200 >= WARM_K


def fog_series(dates, files, cols):
    """Per day, the share of the given land columns fogged, persistence applied per column."""
    both = np.zeros((len(dates), len(cols)), bool)
    one = np.zeros_like(both)
    for i, f in enumerate(files):
        x = np.load(f, mmap_mode="r")[cols]
        w = white(x)
        both[i] = w.all(1) & warm(x)
        one[i] = w.any(1)
    fog = both.copy()
    idx = {d: i for i, d in enumerate(dates)}
    for i, d in enumerate(dates):
        a, b = idx.get(d - dt.timedelta(1)), idx.get(d + dt.timedelta(1))
        if a is not None and b is not None:
            fog[i] |= one[i] & both[a] & both[b]
    return fog.mean(1)


def era5_cell(name):
    d = json.loads((ERA5 / f"{name}.json").read_text())
    raw = base64.b64decode(d["v"]); t0 = dt.date.fromisoformat(d["start"])
    return {t0 + dt.timedelta(i): raw[i] / d["q"] for i in range(len(raw)) if raw[i] != 255}


def valley_cols(g, lat, lon, half=0.125):
    lats, lons, land, elev = g["lats"], g["lons"], g["land"], g["elev"]
    idx = -np.ones(land.shape, int); idx[land] = np.arange(land.sum())
    ii = np.where(np.abs(lats - lat) <= half)[0]; jj = np.where(np.abs(lons - lon) <= half)[0]
    sub = land[np.ix_(ii, jj)]
    if not sub.any():
        return np.array([], int)
    e = elev[np.ix_(ii, jj)]
    low = np.nanmin(np.where(sub, e, np.nan))
    pick = sub & (e <= low + VALLEY_M) & (e <= MAX_ELEV)
    return idx[np.ix_(ii, jj)][pick]


def fogged(base, fog_share, lat):
    out = {}
    for d, v in base.items():
        if d in fog_share and fog_share[d] >= 0.5:
            x = h0(lat, d.timetuple().tm_yday)
            v = min(v, CAP * x)
        out[d] = v
    return out


def qmap_months(base, target):
    months = []
    for m in range(1, 13):
        ks = [d for d in target if d.month == m and d in base]
        if not ks:                       # month not fetched: identity map
            months.append({"level": 1.0, "era5": [float(q) for q in QS / 50], "station": [float(q) for q in QS / 50], "days": 0})
            continue
        e = np.array([base[d] for d in ks]); s = np.array([target[d] for d in ks])
        re, rs = e / e.mean(), s / s.mean()
        months.append({"level": round(float(s.mean() / e.mean()), 4),
                       "era5": [round(float(x), 4) for x in np.percentile(re, QS)],
                       "station": [round(float(x), 4) for x in np.percentile(rs, QS)],
                       "days": int(len(e))})
    return months


def runs(series, days, thr):
    best = run = low = 0; prev = None
    for d in days:
        lo = series[d] < thr; low += lo
        run = run + 1 if lo and prev and (d - prev).days == 1 and run > 0 else (1 if lo else 0)
        best = max(best, run); prev = d
    return round(100 * low / len(days), 1), best


def check(a):
    sys.path.insert(0, str(HERE))
    from ev import ST, station
    g, dates, files = load_features(a.feat)
    lats, lons, land = g["lats"], g["lons"], g["land"]
    idx = -np.ones(land.shape, int); idx[land] = np.arange(land.sum())
    for n, (_, lat, lon) in ST.items():
        s = station(n)
        i, j = np.abs(lats - lat).argmin(), np.abs(lons - lon).argmin()
        share = dict(zip(dates, fog_series(dates, files, np.array([idx[i, j]]))))
        cell = f"{round(lat * 4) / 4:.2f}_{round(lon * 4) / 4:.2f}"
        try:
            base = era5_cell(cell)
        except FileNotFoundError:
            print(f"{n}: no ERA5 cell {cell}"); continue
        f = fogged(base, share, lat)
        days = [d for d in dates if d in s and d in base and d.month in (5, 6, 7) and 2016 <= d.year <= 2025]
        thr = 0.2 * np.mean(list(s.values()))
        S = np.array([s[d] for d in days]); F = np.array([f[d] for d in days])
        print(f"{n:10s} station {runs(s, days, thr)} | ERA5 {runs(base, days, thr)} | ERA5 + fog {runs(f, days, thr)} r {np.corrcoef(S, F)[0, 1]:.2f}")


def build(a):
    g, dates, files = load_features(a.feat)
    ix = json.loads((ERA5 / "index.json").read_text())
    ix.setdefault("qmaps", [])
    ix["qmaps"] = [q for q in ix["qmaps"] if not q.get("fog_cell")]
    d0, d1 = min(dates), max(dates)
    nday = (d1 - d0).days + 1
    fog = {"source": "NASA MODIS via GIBS (true colour and band 31), Copernicus DEM GLO-90; "
                     "tools/research/fog_modis/fog_qmap.py",
           "start": d0.isoformat(), "days": nday, "cap": CAP, "cells": {}}
    station_cells = {n for q in ix["qmaps"] for n in q.get("cells", [])}
    for c in ix["cells"]:
        if c["name"] in station_cells or (c.get("elev") is not None and c["elev"] > MAX_ELEV):
            continue
        cols = valley_cols(g, c["lat"], c["lon"])
        if not len(cols):
            continue
        share = dict(zip(dates, fog_series(dates, files, cols)))
        base = era5_cell(c["name"])
        target = fogged({d: v for d, v in base.items() if d in share}, share, c["lat"])
        months = qmap_months(base, target)
        bits = np.zeros(nday, bool)
        for d, v in share.items():
            bits[(d - d0).days] = v >= 0.5
        fog["cells"][c["name"]] = base64.b64encode(np.packbits(bits, bitorder="little").tobytes()).decode()
        foggy = sum(1 for d in share if share[d] >= 0.5 and d.month in (5, 6, 7)) / max(1, sum(1 for d in share if d.month in (5, 6, 7)))
        ix["qmaps"].append({
            "station": f"MODIS fog over the cell's valley ({len(cols)} cells of 0.02 degrees), for days before the fog mask",
            "fog_cell": c["name"],
            "source": "NASA MODIS via GIBS (true colour and band 31) on ERA5; tools/research/fog_modis/fog_qmap.py",
            "period": f"{min(share)} to {max(share)}",
            "quantiles": [float(q) for q in QS], "cells": [c["name"]], "months": months})
        print(f"{c['name']}: valley {len(cols)} cells, winter fog days {100 * foggy:.1f}%, "
              f"July 1st pct share {months[6]['era5'][2]:.2f} -> {months[6]['station'][2]:.2f}")
    ix["fog"] = fog
    if a.write:
        (ERA5 / "index.json").write_text(json.dumps(ix, separators=(",", ":")))
        print("written", ERA5 / "index.json")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "build"])
    ap.add_argument("--feat", required=True)
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    (check if a.cmd == "check" else build)(a)


if __name__ == "__main__":
    main()
