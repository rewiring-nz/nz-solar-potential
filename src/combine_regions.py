"""Join every region's emitted output into the set of files the map serves.

The other half of emit_region. Each region emitted its own tiles, cells,
detail, heat-map tiles and addresses under data/out/<region>/; this joins them
into data/ without ever holding more than one region's worth of anything in
memory that is not itself a sum. What each join is and why it is safe is the
table in docs/maintainers/scale-architecture.md; in short:

    pmtiles      tile-join, hierarchically above 200 inputs
    cells        partial sums added, then tiled ONCE
    detail       per-tile dicts merged (keyed by building id)
    heat map     copied; a seam tile touched by two regions is composited
    addresses    concatenated, sharded by prefix when large
    curves       one per degree of latitude the build spans
    summaries    copied per region, totals added

Everything is built in a temporary folder and swapped in at the end, so the
served set is either the old complete one or the new complete one.

Usage: python src/combine_regions.py [--regions a b ...] [--out-root data/out]
                                     [--dest data]
"""

import argparse
import json
import math
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.region_build import DATA_DIR, area_paths
from src.region_build import write_json_atomic
from src.map_layer_catalog import build_static_catalog
from src import region_ids
from src.build_building_tiles import tile_bounds, CELL_BANDS, COVERAGE_STEPS
from src.building_types import BTYPES

ROOT = Path(__file__).resolve().parent.parent
OUT_ROOT = DATA_DIR / "out"
JOIN_BATCH = 200          # tile-join inputs per process
ADDR_SHARD_AT = 150_000   # above this, addresses are sharded by prefix
HEATMAP_TILE = 256


def _run(cmd, cwd=ROOT):
    subprocess.run(cmd, check=True, cwd=cwd)


def _tile_join(inputs, out, workdir):
    """tile-join over any number of pmtiles, batching so no single process
    holds hundreds of files open. Two levels is enough for 40,000 regions."""
    inputs = [Path(p) for p in inputs if Path(p).exists()]
    if not inputs:
        raise SystemExit(f"nothing to join into {out}")
    if len(inputs) == 1:
        shutil.copy2(inputs[0], out)
        return
    level = inputs
    round_no = 0
    while len(level) > 1:
        nxt = []
        for i in range(0, len(level), JOIN_BATCH):
            batch = level[i:i + JOIN_BATCH]
            target = out if (len(level) <= JOIN_BATCH) else \
                workdir / f"join_{round_no}_{i // JOIN_BATCH}.pmtiles"
            listing = workdir / f"join_{round_no}_{i // JOIN_BATCH}.txt"
            listing.write_text("\n".join(str(p) for p in batch) + "\n")
            # -pk: no tile size limit. Regions were already cut to their own
            # budgets; the join must not re-drop. (tile-join has no feature
            # limit of its own -- -pf is a tippecanoe flag and it rejects it.)
            _run(["tile-join", "-q", "-pk", "-f", "-o", str(target),
                  "-r", str(listing)])
            nxt.append(target)
        level = nxt
        round_no += 1


def _money_groups(v):
    """A cell's summed "mg:<key>:<field>" entries as sorted compact rows."""
    groups = defaultdict(dict)
    for k, x in v.items():
        if k.startswith("mg:"):
            _, key, fld = k.split(":")
            groups[key][fld] = x
    rows = []
    for key in sorted(groups):
        g = groups[key]
        rows.append([key, int(g.get("n", 0)), round(g.get("a", 0.0)), round(g.get("h", 0.0), 1)]
                    + [round(g.get(f"p{d}", 0.0), 1) for d in range(10, 101, 10)]
                    + [round(g.get(f"k{d}", 0.0)) for d in range(10, 101, 10)])
    return rows


def mixed_assumptions(summaries):
    """The numeric PV assumptions on which regions disagree, as
    {key: {value: [regions]}}. The served assumptions.json is taken from one
    region, and the page re-derives kWh from it, so regions emitted under a
    different derate or panel figure would disagree with their baked kWh.
    Text fields (notes) may differ between builds and are not compared."""
    seen = defaultdict(lambda: defaultdict(list))
    for s in summaries:
        for k, v in (s.get("assumptions") or {}).items():
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                seen[k][round(float(v), 6)].append(s.get("region", "?"))
    return {k: dict(vals) for k, vals in seen.items() if len(vals) > 1}


def _combine_cells(regions, out_root, dest_tmp):
    sums = defaultdict(lambda: defaultdict(float))
    for r in regions:
        p = out_root / r / "cells.json"
        if not p.exists():
            continue
        for key, v in json.loads(p.read_text()).items():
            acc = sums[key]
            for k, x in v.items():
                acc[k] += x
    BAND_ZOOMS = {lod: (lo, hi) for lod, lo, hi in CELL_BANDS}
    feats = []
    for key in sorted(sums):
        z, x, y, btype = key.split("/")
        z, x, y = int(z), int(x), int(y)
        v = sums[key]
        w, s, e, n = tile_bounds(x, y, z)
        props = {"cell": f"{z}/{x}/{y}", "lod": z, "btype": btype,
                 "n": int(v["n"]), "n_est": int(v["n_est"]),
                 "panel_count": int(v["panel_count"]),
                 "fitted_kwp": round(v["fitted_kwp"], 1),
                 "fitted_kwh": round(v["fitted_kwh"], 0),
                 "facet_area_m2": round(v["area"], 0),
                 "km2": round(abs(e - w) * abs(n - s) * 111.32 * 111.32
                              * math.cos(math.radians((n + s) / 2)), 3)}
        for pct in COVERAGE_STEPS:
            props[f"kwp_{pct}"] = round(v.get(f"kwp_{pct}", 0.0), 1)
            props[f"kwh_{pct}"] = round(v.get(f"kwh_{pct}", 0.0), 0)
        # the density ladder, so the slider moves the zoomed-out total
        # (emit_region: "THE DENSITY LADDER, SUMMED")
        for d in range(10, 101, 10):
            if f"fill_panels_{d}" in v:
                props[f"fill_panels_{d}"] = round(v[f"fill_panels_{d}"], 1)
                props[f"fill_kwh_{d}"] = round(v[f"fill_kwh_{d}"], 0)
        # the money groups (emit_region: "MONEY GROUPS"), one compact list per
        # cell: [key, n, roof m2, height sum, panels 10..100, kWh 10..100]
        mg = _money_groups(v)
        if mg:
            props["mg"] = json.dumps(mg, separators=(",", ":"))
        # Each cell size goes only into the tile zooms its band is drawn at
        # (the page's cells-fill-<lod> layers: minzoom from, maxzoom to), not
        # every zoom: with the money groups, the finest cells packed into
        # every zoom made the zoom 5-9 tiles about 1 MB each.
        lo, hi = BAND_ZOOMS[z]
        feats.append({"type": "Feature", "properties": props,
                      "tippecanoe": {"minzoom": lo, "maxzoom": hi},
                      "geometry": {"type": "Polygon", "coordinates": [[
                          [w, s], [e, s], [e, n], [w, n], [w, s]]]}})
    src = dest_tmp / "_cells.geojson"
    src.write_text(json.dumps({"type": "FeatureCollection", "features": feats},
                              separators=(",", ":")))
    # A SECOND LAYER OF CELL-CENTRE POINTS: the zoomed-out view is a
    # traditional heat map rather than blocks, based
    # on generation density across areas." MapLibre's heat-map rendering takes
    # points, not polygons, so each cell also ships as a point at its centre
    # carrying the same sums plus its density; the page draws the smooth
    # surface from these and keeps the (invisible) cells for exact sums.
    pts = []
    for f in feats:
        p = dict(f["properties"])
        p.pop("mg", None)   # the cells carry it for sums; the heat map needs none
        w, s_, e, n = tile_bounds(*[int(v) for v in p["cell"].split("/")[1:]], p["lod"])
        km2 = max(p.get("km2") or 0.001, 0.001)
        for pct in COVERAGE_STEPS:
            p[f"dens_{pct}"] = round((p.get(f"kwh_{pct}") or 0.0) / km2)   # kWh/yr per km2
        p["dens_fit"] = round((p.get("fitted_kwh") or 0.0) / km2)
        pts.append({"type": "Feature", "properties": p, "tippecanoe": f["tippecanoe"],
                    "geometry": {"type": "Point", "coordinates": [(w + e) / 2, (s_ + n) / 2]}})
    src_pts = dest_tmp / "_cellpts.geojson"
    src_pts.write_text(json.dumps({"type": "FeatureCollection", "features": pts},
                                  separators=(",", ":")))
    _run(["tippecanoe", "-q", "-o", str(dest_tmp / "building_cells.pmtiles"), "--force",
          "-Z", "0", "-z", str(max(hi for _, _, hi in CELL_BANDS)),
          "--simplification=2", "--no-feature-limit", "--no-tile-size-limit",
          "-r1", "-L", f"cells:{src}", "-L", f"cellpts:{src_pts}"])
    src.unlink(); src_pts.unlink()
    # the density scale the page normalises against: the 95th percentile of
    # the finest band's cells at full coverage, so the top of the ramp means
    # "among the densest 5% of built land in this build", whatever the build
    # -- and one per band, because a coarse cell averages its roofs over the
    # empty land around them: lod-12 densities run ~10x below lod-16, lod-9
    # ~30x below that, and one scale would leave the zoomed-out view blank.
    import numpy as np
    by_lod = {}
    for lod, _, _ in CELL_BANDS:
        d = [q["properties"]["dens_100"] for q in pts if q["properties"]["lod"] == lod and q["properties"]["n"] >= 5]
        by_lod[str(lod)] = float(np.percentile(d, 95)) if d else 0.0
    fine = str(max(z for z, _, _ in CELL_BANDS))
    _combine_cells.density_p95 = by_lod[fine]
    _combine_cells.density_p95_by_lod = by_lod
    return len(feats)


def _combine_detail(regions, out_root, dest_tmp):
    tiles = defaultdict(dict)
    z = None
    for r in regions:
        d = out_root / r / "detail"
        if not d.exists():
            continue
        for p in d.rglob("*.json"):
            z = int(p.parents[1].name)
            tiles[(p.parent.name, p.stem)].update(json.loads(p.read_text()))
    out = dest_tmp / "building_detail"
    index = {}
    for (x, y), payload in tiles.items():
        p = out / str(z) / x / f"{y}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, separators=(",", ":")))
        index[f"{x}/{y}"] = len(payload)
    out.mkdir(parents=True, exist_ok=True)
    from src.split_building_detail import DETAIL_KEYS, DETAIL_Z
    (out / "index.json").write_text(json.dumps(
        {"z": z or DETAIL_Z, "keys": DETAIL_KEYS, "tiles": index}, separators=(",", ":")))
    return len(tiles)


def _combine_heatmap(regions, out_root, dest_tmp):
    from PIL import Image
    out = dest_tmp / "heatmap_tiles"
    n = seams = 0
    zmin, zmax = 99, 0
    for r in regions:
        d = out_root / r / "heatmap"
        if not d.exists():
            continue
        for p in d.rglob("*.png"):
            z = int(p.parents[1].name)
            zmin, zmax = min(zmin, z), max(zmax, z)
            q = out / str(z) / p.parent.name / p.name
            q.parent.mkdir(parents=True, exist_ok=True)
            if q.exists():
                # a seam: both regions painted this tile; keep both
                Image.alpha_composite(Image.open(q).convert("RGBA"),
                                      Image.open(p).convert("RGBA")).save(q, optimize=True)
                seams += 1
            else:
                shutil.copy2(p, q)
            n += 1
    out.mkdir(parents=True, exist_ok=True)
    (out / "meta.json").write_text(json.dumps(
        {"minzoom": zmin if n else 13, "maxzoom": zmax if n else 17, "tileSize": HEATMAP_TILE}))
    return n, seams


def _fold(s):
    import unicodedata
    return "".join(ch for ch in unicodedata.normalize("NFD", s) if not unicodedata.combining(ch))


def _addr_key(addr):
    s = "".join(ch for ch in addr.lower() if ch.isalnum())
    return (s[:2] if len(s) >= 2 else (s + "_")[:2]) or "__"


def _street_of(addr):
    """The street part of "12 Frankton Road", "1/23 Arrowtown-Lake Hayes Road"
    or "12A Main St": everything from the first word that starts with a
    letter and is not a unit/number suffix. None if there is no such word."""
    words = addr.split()
    for i, w in enumerate(words):
        if w[:1].isalpha() and not (i == 0 and any(ch.isdigit() for ch in w)):
            if len(w) == 1 and i + 1 < len(words):   # "12 A Main St": a suffix
                continue
            return " ".join(words[i:])
    return None


def _combine_addresses(regions, out_root, dest_tmp):
    rows = []
    for r in regions:
        p = out_root / r / "addresses.json"
        if p.exists():
            rows.extend(json.loads(p.read_text()))
    # Neighbouring regions' bboxes overlap, so an address point near a border
    # is in both regions' indexes: keep one row per label and place, the one
    # that names a building.
    best = {}
    for row in rows:
        k = (row[0], round(row[1], 5), round(row[2], 5))
        if k not in best or (row[3] and not best[k][3]):
            best[k] = row
    rows = sorted(best.values())
    if len(rows) <= ADDR_SHARD_AT:
        (dest_tmp / "addresses.json").write_text(json.dumps(rows, separators=(",", ":")))
        return len(rows), 0
    # Sharded: the search box fetches the shard for the first two characters
    # typed. A flat 2-million-row file is 34 MB nobody asked for.
    #
    # Each address goes into TWO shards: its own first two characters (almost
    # always the house number, "12 Frankton Road" -> "12") and its street's
    # ("fr"). With the number shard alone, searching a street without a number
    # found nothing -- or, worse, found whatever an earlier search had happened
    # to load, so results depended on history. The matcher is a substring
    # match, so the street shard is all it takes.
    shards = defaultdict(list)
    for row in rows:
        # Under the macron-folded keys too: the page folds what is typed
        # ("Otahuhu" and "Ōtāhuhu" ask for the same shard).
        keys = set()
        for label in {row[0], _fold(row[0])}:
            keys.add(_addr_key(label))
            street = _street_of(label)
            if street:
                keys.add(_addr_key(street))
        for k in keys:
            shards[k].append(row)
    out = dest_tmp / "addresses"
    out.mkdir(parents=True, exist_ok=True)
    for k, v in shards.items():
        (out / f"{k}.json").write_text(json.dumps(v, separators=(",", ":")))
    (out / "index.json").write_text(json.dumps(
        {"prefix_chars": 2, "shards": sorted(shards), "total": len(rows),
         "keys": "house number and street name"}))
    return len(rows), len(shards)


def _combine_roof_fit(regions, out_root, dest_tmp):
    """data/roof_fit.json: every region's flagged roofs in one object the page
    fetches once, on the first building opened (about 15 bytes a flagged roof).
    Returns (flagged, regions without a file)."""
    roofs, rule, missing = {}, None, []
    for r in regions:
        p = out_root / r / "roof_fit.json"
        if not p.exists():
            missing.append(r)
            continue
        doc = json.loads(p.read_text())
        rule = rule or doc.get("rule")
        roofs.update(doc.get("roofs", {}))
    (dest_tmp / "roof_fit.json").write_text(json.dumps(
        {"rule": rule, "regions_missing": missing, "roofs": roofs}, separators=(",", ":")))
    return len(roofs), missing


def _combine_curves(summaries, dest_tmp):
    """One curve set per degree of latitude the build spans."""
    from src.build_seasonal_curves import curves_for
    bands = {}
    for s in summaries:
        lon, lat = s["centroid"]
        band = int(math.floor(lat))
        bands.setdefault(band, []).append((lat, lon))
    out = dest_tmp / "seasonal_curves"
    out.mkdir(parents=True, exist_ok=True)
    index = {}
    mean_lat = sum(lat for v in bands.values() for lat, _ in v) / max(
        1, sum(len(v) for v in bands.values()))
    nearest = None
    for band, pts in sorted(bands.items()):
        lat = sum(p[0] for p in pts) / len(pts)
        lon = sum(p[1] for p in pts) / len(pts)
        doc = curves_for(lat, lon)
        key = f"m{abs(band)}"
        (out / f"{key}.json").write_text(json.dumps(doc))
        index[key] = {"lat_min": band, "lat_max": band + 1}
        if nearest is None or abs(lat - mean_lat) < abs(nearest[0] - mean_lat):
            nearest = (lat, doc)
    (out / "index.json").write_text(json.dumps({"bands": index}))
    # The single file stays for anything that still reads it: the band
    # nearest the middle of the build.
    if nearest:
        (dest_tmp / "seasonal_curves.json").write_text(json.dumps(nearest[1]))
    return len(bands)


def combine(regions=None, out_root=OUT_ROOT, dest=DATA_DIR,
            build_markup_lines=True, frozen_inputs=False):
    t0 = time.time()
    out_root, dest = Path(out_root), Path(dest)
    if regions is None:
        import config
        skip = getattr(config, "SERVED_EXCLUDE", set())
        regions = [r for r in region_ids.list_regions(out_root, sentinel="summary.json")
                   if r not in skip]
    if not regions:
        raise SystemExit(f"no emitted regions under {out_root}")
    for r in regions:
        if frozen_inputs:
            from src.output_contract import validate_region
            problems = validate_region(out_root / r)
            if problems:
                raise SystemExit(f"{r}: invalid frozen input: " + "; ".join(problems[:10]))
            continue
        dd = area_paths(r)["dir"] / "building_outlines_dedup.geojson"
        if dd.exists() and dd.stat().st_mtime > (out_root / r / "summary.json").stat().st_mtime:
            print(f"[{r}] ownership changed since it was emitted; re-emitting")
            from src.emit_region import emit
            emit(r, out_root)
    summaries = [json.loads((out_root / r / "summary.json").read_text()) for r in regions]
    print(f"combining {len(regions)} regions")

    work = Path(tempfile.mkdtemp(prefix="combine_", dir=dest))
    try:
        _tile_join([out_root / r / "panel_layouts.pmtiles" for r in regions],
                   work / "panel_layouts.pmtiles", work)
        _tile_join([out_root / r / "buildings.pmtiles" for r in regions],
                   work / "buildings.pmtiles", work)
        n_cells = _combine_cells(regions, out_root, work)
        n_detail = _combine_detail(regions, out_root, work)
        n_heat, seams = _combine_heatmap(regions, out_root, work)
        n_addr, n_shards = _combine_addresses(regions, out_root, work)
        n_bands = _combine_curves(summaries, work)
        n_fit, fit_missing = _combine_roof_fit(regions, out_root, work)
        if fit_missing:
            print(f"WARNING roof_fit.json missing for {len(fit_missing)} regions "
                  f"(python tools/roof_fit.py <region> --served): " + " ".join(fit_missing[:8]))

        # assumptions.json is the one small file the page already fetches at
        # load, so the building-type list rides in it and the toggle needs no
        # extra request.
        mixed = mixed_assumptions(summaries)
        if mixed:
            raise SystemExit("regions were emitted under different PV assumptions; "
                             "re-emit them before combining: "
                             + "; ".join(f"{k}: {v}" for k, v in sorted(mixed.items())))
        assumptions = dict(next((s["assumptions"] for s in summaries if s.get("assumptions")), {}))
        assumptions["btypes"] = BTYPES
        assumptions["density_p95_kwh_km2"] = getattr(_combine_cells, "density_p95", 0.0)
        assumptions["density_p95_kwh_km2_by_lod"] = getattr(_combine_cells, "density_p95_by_lod", {})
        (work / "assumptions.json").write_text(json.dumps(assumptions))

        # each region's sunlight document, for the workings (src/workings_data.py)
        sun_dir = work / "sun"
        sun_dir.mkdir()
        for r in regions:
            if (out_root / r / "sun.json").exists():
                # A locality id nests: data/sun/<council>/<town>/<suburb>.json
                (sun_dir / f"{r}.json").parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(out_root / r / "sun.json", sun_dir / f"{r}.json")

        # per-region summaries for the gate, and the totals
        sdir = work / "summaries"
        sdir.mkdir()
        totals = defaultdict(float)
        by_type = defaultdict(lambda: defaultdict(float))
        for s in summaries:
            (sdir / f"{s['region']}.json").parent.mkdir(parents=True, exist_ok=True)
            (sdir / f"{s['region']}.json").write_text(json.dumps(s, separators=(",", ":")))
            for k in ("n", "n_est", "panel_count", "kwp", "kwh", "from_selected_facets"):
                totals[k] += s.get(k, 0) or 0
            for t, v in s.get("by_type", {}).items():
                for k, x in v.items():
                    by_type[t][k] += x
        (work / "build_summary.json").write_text(json.dumps({
            "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "regions": regions,
            "totals": {k: (round(v, 1) if isinstance(v, float) else v) for k, v in totals.items()},
            "by_type": {t: {k: round(x, 1) for k, x in v.items()} for t, v in by_type.items()},
            "btypes": BTYPES,
            "cells": n_cells, "detail_tiles": n_detail, "heatmap_tiles": n_heat,
            "addresses": n_addr, "address_shards": n_shards, "curve_bands": n_bands,
            "roofs_flagged": n_fit,
        }, indent=1))
        write_json_atomic(
            work / "map_layers.json",
            build_static_catalog(list(regions), out_root, work),
        )

        # swap in: files first, then folders
        for name in ("panel_layouts.pmtiles", "buildings.pmtiles", "building_cells.pmtiles",
                     "assumptions.json", "seasonal_curves.json", "build_summary.json",
                     "map_layers.json", "roof_fit.json"):
            if (work / name).exists():
                shutil.move(str(work / name), str(dest / name))
        if (work / "addresses.json").exists():
            shutil.move(str(work / "addresses.json"), str(dest / "addresses.json"))
            if (dest / "addresses").exists():
                shutil.rmtree(dest / "addresses")
        elif (work / "addresses").exists() and (dest / "addresses.json").exists():
            # this build sharded the index: the flat file is the build
            # before's, and the page and the deploy pull would prefer it
            (dest / "addresses.json").unlink()
        for folder in ("building_detail", "heatmap_tiles", "addresses", "seasonal_curves", "summaries", "sun"):
            if (work / folder).exists():
                if (dest / folder).exists():
                    shutil.rmtree(dest / folder)
                shutil.move(str(work / folder), str(dest / folder))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    # The drawn lines, as the overlay that shows them -- global and tiny.
    ml = ROOT / "tools" / "build_markup_lines.py"
    if build_markup_lines and ml.exists():
        subprocess.run([sys.executable, str(ml)], cwd=ROOT)

    print(f"combined in {time.time() - t0:.0f}s: "
          f"{int(totals['n']):,} buildings, {int(totals['panel_count']):,} panels, "
          f"{totals['kwh'] / 1e6:,.1f} GWh; {n_cells:,} cells, {n_detail:,} detail tiles, "
          f"{n_heat:,} heat-map tiles ({seams} seams), {n_addr:,} addresses"
          f"{' in ' + str(n_shards) + ' shards' if n_shards else ''}, {n_bands} curve bands")
    for name in ("panel_layouts.pmtiles", "buildings.pmtiles", "building_cells.pmtiles"):
        print(f"  {name}: {(dest / name).stat().st_size / 1e6:.1f} MB")
    return totals


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--regions", nargs="*", default=None)
    ap.add_argument("--out-root", default=str(OUT_ROOT))
    ap.add_argument("--dest", default=str(DATA_DIR))
    ap.add_argument("--skip-markup-lines", action="store_true",
                    help="do not regenerate the repository-wide markup overlay")
    ap.add_argument("--frozen-inputs", action="store_true",
                    help="assemble exact emitted snapshots without checking or re-emitting working regions")
    a = ap.parse_args()
    combine(a.regions, a.out_root, a.dest,
            build_markup_lines=not a.skip_markup_lines, frozen_inputs=a.frozen_inputs)
    return 0


if __name__ == "__main__":
    sys.exit(main())
