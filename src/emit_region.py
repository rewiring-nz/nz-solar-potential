"""One region -> its own tiles, detail, cells, addresses and summary.

WHY THIS STAGE EXISTS. Everything the map serves used to be cut from two
merged files, and every stage after the merge read the whole district into
memory. That is 400 MB at Queenstown and 65 GB at New Zealand
(docs/maintainers/scale-architecture.md). The browser has read tiles since 20 September,
and tiles have the property the merge never had: they are built from a small
area and combined mechanically. So the region finishes by emitting its own,
and combine_regions joins them.

Reads:   data/regions/<r>/{solar_potential,panel_layouts}.geojson, the
         heat-map raster and its sidecar, the outlines (for LINZ `use`).
Writes:  data/out/<r>/
           buildings.pmtiles        z13-16, the map's building layer
           panel_layouts.pmtiles    z13-16, panels/facets/obstructions
           cells.json               PARTIAL sums per grid cell and type,
                                    to be added across regions before tiling
           detail/13/<x>/<y>.json   per-building horizons and shade masks
           heatmap/<z>/<x>/<y>.png  raster tiles, composited at seams later
           addresses.json           [address, lon, lat, id]
           solar_potential.geojson  the region's buildings, fully enriched
           summary.json             totals, provenance, and a per-building
                                    ladder the deploy gate compares

NEVER WRITES INTO data/regions/<r>/. The region files are what the gate,
rerank and patch tools read; this stage reads them and writes only under
data/out/<r>/, so running it twice is the same as running it once and a
half-finished run leaves nothing corrupted behind it.

Usage: python src/emit_region.py <region> [--out data/out]
"""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from src.build_keys import stage_code_hash
from src.output_contract import CONTRACT_VERSION
from src.region_build import (DATA_DIR, area_paths, area_centroid_wgs84,
                              write_json_atomic)
from src.bake_density_deciles import bake
from src.build_terrain_masks import apply_masks
from src.building_horizon import load_far_dem
from src.shrink_panels_for_tiles import shrink
from src.building_types import classify
from src.build_building_tiles import (tile_of, _centroid, _best_poa,
                                      CELL_BANDS, COVERAGE_STEPS, KEEP,
                                      BUILDING_MIN_Z, BUILDING_MAX_Z)
from src.split_building_detail import DETAIL_KEYS, DETAIL_Z

ROOT = Path(__file__).resolve().parent.parent
OUT_ROOT = DATA_DIR / "out"
DEM_WIDE = DATA_DIR / "dem_wide_mosaic.tif"
# z9, not 13: the live site has served heat-map tiles from z9 since the
# tile switch (2,205 tiles, 31 MB), and the district view at z10-12 is where
# most first looks happen. Emitting from 13 quietly deleted those zooms on
# the first combine.
HEATMAP_ZMIN, HEATMAP_ZMAX = 9, 17

# What the map's building layer carries, plus the type fields the toggle reads.
SLIM_KEEP = KEEP + ["btype", "use", "name", "img_dx", "img_dy", "pitch_guessed", "photo_changed", "sr",
                    "height_m"]

# The panel layer's properties -- the same list run_district_build.sh passed
# to tippecanoe, kept here because this is now the only place it is cut.
LAYOUT_PROPS = ["kind", "building_id", "fill_rank", "fill_order", "array_id",
                "array_size", "ac_kwh_year", "slope_deg", "aspect_deg",
                "roof_confidence", "poa_kwh_m2_yr", "panel_count", "btype",
                # the workings: sunlight-table bin and shading (src/workings_data.py)
                "sb", "ab", "sh",
                # panel_area's sizing set (output_contract LAYOUT_ALLOWED, same order)
                "set"]


def _git_sha():
    try:
        return subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT,
                              capture_output=True, text=True, timeout=10
                              ).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


# The map's default sizing for one household (rooftop-solar.html
# HOME_SYSTEM_CAP_KW and HOME_CAP_MAX_ROOF_M2): a home whose roof is under
# HOME_CAP_ROOF_M2 shows its best panels up to HOME_CAP_KW.
HOME_CAP_KW = 14
HOME_CAP_ROOF_M2 = 350
PANEL_AREA_MERGE_DEG = 3.5e-6     # ~0.3 m: closes the gaps between panels in a row


def _panel_areas(features, buildings):
    """kind "panel_area" features: each building's panels merged into the
    areas they cover, for the default sizing and for every panel."""
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union
    w = (getattr(config, "PV_ASSUMPTIONS", {}) or {}).get("panel_rated_power_w", 500)
    cap = int(HOME_CAP_KW * 1000 // w)
    roof = {int(b["properties"]["building_id"]): (b["properties"].get("facet_area_m2") or 0.0)
            for b in buildings if b["properties"].get("building_id") is not None}
    by = defaultdict(list)
    for f in features:
        q = f["properties"]
        if q.get("kind") == "panel" and q.get("building_id") is not None:
            by[int(q["building_id"])].append(f)
    out = []
    d = PANEL_AREA_MERGE_DEG
    for bid, ps in by.items():
        btype = ps[0]["properties"].get("btype") or "home"
        capped = btype == "home" and roof.get(bid, 0.0) < HOME_CAP_ROOF_M2
        sets = {"all": ps}
        sets["default"] = [p for p in ps if not capped or p["properties"].get("fill_order") is None
                           or p["properties"]["fill_order"] <= cap]
        for name, sel in sets.items():
            if not sel:
                continue
            try:
                g = unary_union([shape(p["geometry"]).buffer(d, join_style=2) for p in sel]) \
                    .buffer(-d, join_style=2).simplify(d / 3)
            except Exception:
                continue
            if g.is_empty:
                continue
            out.append({"type": "Feature", "geometry": mapping(g),
                        "properties": {"kind": "panel_area", "set": name, "building_id": bid,
                                       "btype": btype}})
    return out


# HOW TALL EACH BUILDING STANDS, so the bill tool can count its storeys:
# a business's electricity scales with its floor area, not its roof
# (bill_tool.js BT_BIZ_KWH_M2). The roof is the DSM's median (HEIGHT_ROOF_Q)
# inside the footprint; the ground, its HEIGHT_GROUND_Q percentile in a ring
# HEIGHT_RING_M outside it (the 3D view reads the ground the same way).
HEIGHT_ROOF_Q = 50
HEIGHT_GROUND_Q = 10
HEIGHT_RING_M = (2.0, 5.0)


def _heights(feats, dsm_path):
    """{building_id: metres the roof stands above the ground beside it}."""
    import numpy as np
    import pyproj
    import rasterio
    import rasterio.windows
    import shapely
    from shapely.geometry import shape
    from shapely.ops import transform as tf
    out = {}
    if not Path(dsm_path).exists():
        return out
    T = pyproj.Transformer.from_crs(4326, 2193, always_xy=True).transform
    with rasterio.open(dsm_path) as ds:
        nod = ds.nodata
        for f in feats:
            try:
                g = tf(T, shape(f["geometry"]))
                x0, y0, x1, y1 = g.buffer(HEIGHT_RING_M[1] + 1).bounds
                w = rasterio.windows.from_bounds(x0, y0, x1, y1, ds.transform).round_offsets().round_lengths()
                a = ds.read(1, window=w, boundless=True, fill_value=nod if nod is not None else np.nan).astype(float)
                if a.size == 0:
                    continue
                tr = ds.window_transform(w)
                rows, cols = np.indices(a.shape)
                xs = tr.c + (cols + 0.5) * tr.a
                ys = tr.f + (rows + 0.5) * tr.e
                ok = np.isfinite(a) & ((a != nod) if nod is not None else True) & (a > -1000)
                inside = shapely.contains_xy(g, xs, ys) & ok
                ring = (shapely.contains_xy(g.buffer(HEIGHT_RING_M[1]), xs, ys)
                        & ~shapely.contains_xy(g.buffer(HEIGHT_RING_M[0]), xs, ys) & ok)
                if inside.sum() < 4 or ring.sum() < 4:
                    continue
                h = float(np.percentile(a[inside], HEIGHT_ROOF_Q) - np.percentile(a[ring], HEIGHT_GROUND_Q))
                if 0 < h < 200:
                    out[int(f["properties"]["building_id"])] = round(h, 1)
            except Exception:
                continue
    return out


def _tippecanoe(out, layer, src, zmin, zmax, extra):
    cmd = ["tippecanoe", "-q", "-o", str(out), "--force", "-l", layer,
           "-Z", str(zmin), "-z", str(zmax), *extra, str(src)]
    subprocess.run(cmd, check=True, cwd=ROOT)


def _zones_by_id(paths):
    """{building_id: zone_class} from tools/fetch_zoning.py, or {}. The class
    is worked out here from the zone name (building_types.zone_class), not
    read from the file, so a change to which zones count as what applies at
    the next emit without fetching the zones again."""
    from src.building_types import zone_class
    f = paths["dir"] / "building_zones.json"
    try:
        return {int(b): (zone_class(v[0]) if v[0] else v[1])
                for b, v in json.loads(f.read_text())["zones"].items()}
    except (OSError, ValueError, KeyError):
        return {}


def _use_by_id(paths):
    """LINZ `use` and `name` per building, from the outlines this region was
    built from. Read with json rather than geopandas: two string columns do
    not need a GeoDataFrame."""
    out = {}
    for cand in (paths["dir"] / "building_outlines.geojson", paths["outlines"]):
        if cand.exists():
            try:
                for f in json.loads(cand.read_text())["features"]:
                    p = f["properties"]
                    out[int(p["building_id"])] = (p.get("use"), p.get("name"))
                break
            except Exception:
                continue
    return out


def _owned_ids(paths):
    """The buildings this region owns now. A neighbour deduped after this
    region was built can take boundary buildings from it (Mt Eden, 16 Oct:
    237 buildings drawn and counted twice); its layouts still hold them, so
    ownership is applied here, as merge_regions does."""
    f = paths["dir"] / "building_outlines_dedup.geojson"
    if not f.exists():
        return None
    return {int(ft["properties"]["building_id"]) for ft in json.loads(f.read_text())["features"]}


def _search_addresses(region_dir, title_rows, emitted_ids):
    """The search index: every LINZ address point add_addresses saw
    (address_points.json, full label with suburb and town), each pointing at
    the building that holds it when that building is on the map, else 0 --
    the page then opens whatever outline is under the point. A region built
    before address_points.json existed indexes its building titles, one
    address per building, as it always did."""
    from src.add_addresses import ADDRESS_POINTS_NAME
    p = Path(region_dir) / ADDRESS_POINTS_NAME
    if not p.exists():
        return sorted(title_rows)
    rows = []
    for label, lon, lat, bid in json.loads(p.read_text()):
        rows.append([label, lon, lat, bid if bid in emitted_ids else 0])
    return sorted(rows)


def emit(region, out_root=OUT_ROOT):
    t0 = time.time()
    paths = area_paths(region)
    sp_path, lay_path = paths["solar_potential"], paths["panel_layouts"]
    if not sp_path.exists() or not lay_path.exists():
        raise SystemExit(f"[{region}] missing solar_potential or panel_layouts -- "
                         f"run the region stages first")
    out = Path(out_root) / region
    tmp = out.with_name(out.name + ".tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)

    sp = json.loads(sp_path.read_text())
    layouts = json.loads(lay_path.read_text())
    owned = _owned_ids(paths)
    if owned is not None:
        n0 = len(sp["features"])
        sp["features"] = [f for f in sp["features"] if int(f["properties"]["building_id"]) in owned]
        layouts["features"] = [f for f in layouts["features"]
                               if f["properties"].get("building_id") is None
                               or int(f["properties"]["building_id"]) in owned]
        if len(sp["features"]) < n0:
            print(f"[{region}] {n0 - len(sp['features'])} buildings now owned by a neighbour, left out")
    feats = sp["features"]
    print(f"[{region}] {len(feats)} buildings, {len(layouts['features'])} layout features")

    # 1. the ladders (deciles, coverage POA, system steps) -- per building
    matched = bake(sp, layouts)

    # 1b. THE WORKINGS. The browser shows how every kWh was reached, from the
    # same inputs the model used: this region's sunlight table and hourly
    # days (captured from the model as it is built) and each panel's bin and
    # shading. Every panel's kWh is re-derived from exactly what ships, and a
    # mismatch stops the emit -- the map must never show workings that do
    # not add up to its own numbers (src/workings_data.py).
    from src import workings_data as WD
    c0 = area_centroid_wgs84(region)
    # built exactly as the layout stage builds it (None -> SolarModel())
    sun_model, captured, sun_source = WD.build_model_and_capture(*(c0 or (None, None)))
    slat, slon = sun_model.lat, sun_model.lon
    checks = WD.tag_and_check_panels(layouts, sun_model)
    used_bins, face_bad = set(), 0
    for f in layouts["features"]:
        fp = f["properties"]
        if fp.get("kind") == "panel" and "sb" in fp:
            used_bins.add((fp["sb"], fp["ab"]))
        elif fp.get("kind") == "facet" and fp.get("plane_slope_deg") is not None:
            fp["sb"], fp["ab"] = WD.bins_of(fp["plane_slope_deg"], fp["plane_aspect_deg"])
            fp["sh"] = round(float(fp.get("shading_factor", 1.0)), WD.SHADE_DP)
            used_bins.add((fp["sb"], fp["ab"]))
            if fp.get("poa_kwh_m2_yr") is not None and abs(
                    sun_model.lookup[(fp["sb"], fp["ab"])] * fp["sh"] - fp["poa_kwh_m2_yr"]) > WD.round_tol(
                    sun_model.lookup[(fp["sb"], fp["ab"])]):
                face_bad += 1
    checks["faces_mismatched"] = face_bad
    heights = _heights(feats, area_paths(region)["dsm"])
    for f in feats:
        f["properties"]["sr"] = region
        hb = heights.get(int(f["properties"]["building_id"]))
        if hb is not None:
            f["properties"]["height_m"] = hb
    print(f"[{region}] workings: {checks['panels']:,} panels re-derived, "
          f"{checks['mismatched']} mismatched, {checks['missing_inputs']} without inputs, "
          f"{face_bad} faces mismatched; sunlight from {sun_source}")
    if checks["mismatched"] or checks["missing_inputs"] or face_bad:
        raise SystemExit(f"[{region}] the shipped workings do not reproduce the model's kWh "
                         f"({checks}) -- re-run apply_yield for this region, then emit again")

    # 2. terrain masks, at THIS region's sun, from the DEM window it reaches
    # area_centroid_wgs84 returns (lat, lon) -- SolarModel's order, not
    # GeoJSON's. Unpacking it the other way round put every region's sun at
    # longitude 168 south and was caught only because pvlib refuses a latitude
    # of 168.
    c = area_centroid_wgs84(region)
    lat, lon = c if c else (-45.03, 168.66)
    if DEM_WIDE.exists():
        from src.region_build import area_bbox_nztm
        band, tr, nd = load_far_dem(DEM_WIDE, area_bbox_nztm(region))
        if band is not None:
            apply_masks(sp, band, tr, nd, lat, lon)
        else:
            print(f"[{region}] WARNING: wide DEM does not reach this region -- no tshade")
    else:
        print(f"[{region}] WARNING: no wide DEM -- no tshade")

    # 3. building type, from LINZ use/name or size
    use = _use_by_id(paths)
    zones = _zones_by_id(paths)
    # No LiDAR here: the roof was modelled at a guessed pitch
    # (src/synthesize_dsm.py), and the map has to say so on every building.
    from src.synthesize_dsm import is_synthetic
    guessed = is_synthetic(region)
    # ...and so was any roof the photo model read in a LiDAR town: buildings
    # newer than the survey, or in its gaps (tools/predict_photo_shape.py).
    from src.synthesize_dsm import load_photo_roofs
    photo_read = set(load_photo_roofs(region))
    # ...and roofs whose photo has changed since the survey (register_imagery)
    try:
        changed = {int(k) for k in json.loads((paths["dir"] / "image_change.json").read_text())}
    except Exception:
        changed = set()
    by_type = defaultdict(lambda: {"n": 0, "n_est": 0, "panel_count": 0,
                                   "kwp": 0.0, "kwh": 0.0})
    for f in feats:
        p = f["properties"]
        u, nm = use.get(int(p["building_id"]), (None, None))
        p["btype"] = classify(u, nm, p.get("facet_area_m2"), p.get("kwp"),
                              zones.get(int(p["building_id"])))
        if guessed or int(p["building_id"]) in photo_read:
            p["pitch_guessed"] = 1
        if int(p["building_id"]) in changed:
            p["photo_changed"] = 1
        if u and u != "Unknown":
            p["use"] = u
        if nm:
            p["name"] = nm
        t = by_type[p["btype"]]
        t["n"] += 1
        if (p.get("panel_count") or 0) > 0:
            t["n_est"] += 1
        t["panel_count"] += p.get("panel_count") or 0
        t["kwp"] += p.get("kwp") or 0.0
        t["kwh"] += p.get("ac_kwh_year") or 0.0

    # THE DRAWING FOLLOWS THE PHOTO. register_imagery measured, per building,
    # how far the orthophoto sits from the LiDAR (relief displacement: on the
    # town centre a median 0.57 m, p90 1.28 m, per building). Every
    # number was computed where the LiDAR is and stays there; the geometry
    # the map DRAWS -- outline, facets, panels, obstructions -- moves by the
    # shift so it lands on the roof people see in the image.
    # The shift is photo-to-photo (src/register_imagery.py): the map's photo
    # against the LiDAR year's own photo. An earlier edge-matching version
    # locked onto trees and shadows and stayed off; this one had 89% of
    # neighbouring roofs leaning the same way. SOLAR_IMAGE_SHIFT=0 draws
    # everything where the LiDAR is, for A/B.
    from src.register_imagery import drawing_shifts
    shifts = drawing_shifts(paths["dir"])
    def _shift_geom(geom, bid):
        s = shifts.get(str(bid))
        if not s:
            return geom
        dx, dy = s[0], s[1]
        c = _centroid(geom)
        if c is None:
            return geom
        lat = c[1]
        dlon = dx / (111320.0 * max(0.2, __import__("math").cos(__import__("math").radians(lat))))
        dlat = dy / 110540.0
        def mv(node):
            if isinstance(node[0], (int, float)):
                return [node[0] + dlon, node[1] + dlat]
            return [mv(n) for n in node]
        return {"type": geom["type"], "coordinates": mv(geom["coordinates"])}
    n_shifted = 0
    for f in feats:
        p = f["properties"]
        s = shifts.get(str(p["building_id"]))
        if s:
            p["img_dx"], p["img_dy"] = s[0], s[1]
            f["geometry"] = _shift_geom(f["geometry"], p["building_id"])
            n_shifted += 1
    if shifts:
        print(f"[{region}] drawing shifted onto the photo for {n_shifted} buildings")

    # The enriched region document, for tools and for the bucket. Written
    # BEFORE the detail is split out, so it is the complete record.
    write_json_atomic(tmp / "solar_potential.geojson", sp)

    # 4. detail tiles, and the slim buildings the map reads
    pv = config.PV_ASSUMPTIONS
    panel_kw = pv["panel_rated_power_w"] / 1000.0
    density_kw = panel_kw / pv["panel_area_m2"]
    derate = (pv["inverter_efficiency_pct"] / 100.0) * (1 - pv["system_derate_pct"] / 100.0)

    detail = defaultdict(dict)
    slim = []
    cells = defaultdict(lambda: {"n": 0, "n_est": 0, "panel_count": 0,
                                 "fitted_kwp": 0.0, "fitted_kwh": 0.0, "area": 0.0})
    addrs = []
    ladder = {}
    # For the deploy gate, beside the ladder: each building's roof-face area
    # (plan m2, to 0.1) and, for a roof without an estimate, why. The gate
    # compares these between the live summaries and the new ones, so it needs
    # no local data/regions copy (a laptop's stale copy listed 308 roofs as
    # newly withheld that the VM build had not withheld).
    face_m2, withheld = {}, {}
    # Each building's model version: the geometry code its layout was built
    # with (its build key) and the solar code that priced it (stamped on the
    # layouts). See src/output_contract.py.
    from src.build_keys import load_keys, geometry_hash_of_key, model_version
    keys = load_keys(region)
    yield_model = layouts.get("yield_model")
    for f in feats:
        p = f["properties"]
        cen = _centroid(f["geometry"])
        d = {k: p[k] for k in DETAIL_KEYS if k in p}
        d["mv"] = model_version(geometry_hash_of_key(keys.get(str(p["building_id"]))), yield_model)
        if d and cen is not None:
            x, y = tile_of(cen[0], cen[1], DETAIL_Z)
            detail[(x, y)][str(p["building_id"])] = d
        slim.append({"type": "Feature", "geometry": f["geometry"],
                     "properties": {k: p[k] for k in SLIM_KEEP if k in p}})
        ladder[str(p["building_id"])] = [p.get("panel_count") or 0,
                                         int(round(p.get("ac_kwh_year") or 0))]
        if (p.get("facet_area_m2") or 0) > 0:
            face_m2[str(p["building_id"])] = round(float(p["facet_area_m2"]), 1)
        if p.get("no_estimate_reason"):
            withheld[str(p["building_id"])] = p["no_estimate_reason"]
        if cen is None:
            continue
        if p.get("address"):
            addrs.append([p["address"], round(cen[0], 6), round(cen[1], 6), p["building_id"]])
        area = p.get("facet_area_m2") or 0.0
        per_pct = None
        if area > 0:
            per_pct = []
            for pct in COVERAGE_STEPS:
                kwp = area * (pct / 100.0) * density_kw
                per_pct.append((pct, kwp, kwp * _best_poa(p, pct) * derate))
        mg = money_group(p, region)
        # ONE CELL PER (grid, cell, type): the sums stay exact per type at
        # every zoom, and summing every type gives the old all-buildings total,
        # so a frontend that does not know about types reads the same numbers.
        for z, _, _ in CELL_BANDS:
            key = (z, *tile_of(cen[0], cen[1], z), p["btype"])
            cell = cells[key]
            cell["n"] += 1
            # Every cell carries the whole coverage ladder: a cell whose only
            # buildings have no usable area (Brooklyn, Dec 2026) otherwise has
            # no kwp_/kwh_ fields and fails the output contract.
            for pct in COVERAGE_STEPS:
                cell.setdefault(f"kwp_{pct}", 0.0)
                cell.setdefault(f"kwh_{pct}", 0.0)
            cell["area"] += area
            cell["panel_count"] += p.get("panel_count") or 0
            cell["fitted_kwp"] += p.get("kwp") or 0.0
            cell["fitted_kwh"] += p.get("ac_kwh_year") or 0.0
            # THE DENSITY LADDER, SUMMED. Below the building zoom the map adds
            # up cells, and with only fitted_kwp/kwh (every panel, 100%) the
            # density slider could not move the total from orbit. A building's
            # fill ladder is cumulative best-panels-first, so the cell's sum is
            # the same ladder for the whole cell, and interpolating it is
            # exactly the sum of its buildings' interpolations.
            for d in range(10, 101, 10):
                cell[f"fill_panels_{d}"] = cell.get(f"fill_panels_{d}", 0.0) + (p.get(f"fill_panels_{d}") or 0.0)
                cell[f"fill_kwh_{d}"] = cell.get(f"fill_kwh_{d}", 0.0) + (p.get(f"fill_kwh_{d}") or 0.0)
            if mg is not None:
                for fld, x in mg[1].items():
                    k = f"mg:{mg[0]}:{fld}"
                    cell[k] = cell.get(k, 0.0) + x
            if per_pct:
                cell["n_est"] += 1
                for pct, kwp, kwh in per_pct:
                    cell[f"kwp_{pct}"] = cell.get(f"kwp_{pct}", 0.0) + kwp
                    cell[f"kwh_{pct}"] = cell.get(f"kwh_{pct}", 0.0) + kwh

    for (x, y), payload in detail.items():
        p = tmp / "detail" / str(DETAIL_Z) / str(x) / f"{y}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload, separators=(",", ":")))

    slim_path = tmp / "_buildings_slim.geojson"
    slim_path.write_text(json.dumps({"type": "FeatureCollection", "features": slim},
                                    separators=(",", ":")))
    _tippecanoe(tmp / "buildings.pmtiles", "buildings", slim_path,
                BUILDING_MIN_Z, BUILDING_MAX_Z,
                ["--simplification=2", "--no-feature-limit", "--no-tile-size-limit"])
    slim_path.unlink()

    (tmp / "cells.json").write_text(json.dumps(
        {"/".join(map(str, k)): v for k, v in cells.items()}, separators=(",", ":")))
    addrs = _search_addresses(paths["dir"], addrs, {f["properties"]["building_id"] for f in feats})
    (tmp / "addresses.json").write_text(json.dumps(addrs, separators=(",", ":")))

    # 5. the panel layer, from the layouts SHRUNK for display. Every layout
    # feature also gets its building's type, so the map can hide a type's
    # panels with a plain attribute filter instead of a per-building lookup.
    btype_of = {int(f["properties"]["building_id"]): f["properties"]["btype"] for f in feats}
    from_selected = sum(1 for f in layouts["features"]
                        if f["properties"].get("kind") == "facet"
                        and f["properties"].get("from_selected"))
    # In place, not a deepcopy: past the count above nothing reads `layouts`
    # again and it is never written back to the region file, so the "copy"
    # was a second full copy of every panel in the region held in memory.
    lay_copy = layouts
    for f in lay_copy["features"]:
        b = f["properties"].get("building_id")
        f["properties"]["btype"] = btype_of.get(int(b), "home") if b is not None else "home"
        if b is not None and shifts.get(str(b)):
            f["geometry"] = _shift_geom(f["geometry"], b)
    # NO TWO BUILDINGS' PANELS IN ONE PLACE (src/panel_overlap.py), measured
    # on the panels where the map draws them and before they are shrunk for
    # display. v100 shipped 226 such pairs, 2/14 Vancouver Drive among them.
    # Recorded in the summary; tools/predeploy_check.py fails a release that
    # has any, or a region emitted without the measure.
    from src import panel_overlap
    overlap = panel_overlap.summary(lay_copy["features"])
    if overlap["pairs"]:
        print(f"[{region}] PANELS OF DIFFERENT BUILDINGS OVERLAP: {overlap['pairs']} pairs, "
              f"worst {overlap['worst'][0]}")
    shrink(lay_copy)
    lay_tmp = tmp / "_layouts.geojson"
    lay_tmp.write_text(json.dumps(lay_copy, separators=(",", ":")))
    # THE ZOOMED-OUT VIEW SHOWS EACH ROOF'S PANEL AREA, NOT A SAMPLE OF ITS
    # PANELS. The z13-14 tiles are held to a size budget, and thinned to it
    # a roof showed a scatter of its panels that filled in as the map
    # zoomed (Josh: "spotty and inconsistent"). Below the panel zoom each
    # building's panels, merged into the areas they cover, ship instead:
    # kind "panel_area", once for the map's default sizing ("default": a
    # one-household home held to HOME_CAP_KW, its best panels by fill_order)
    # and once for every panel ("all"). Panels themselves ship from z15
    # (below), whole.
    lo_tmp = tmp / "_layouts_lo.geojson"
    lo_tmp.write_text(json.dumps({"type": "FeatureCollection",
                                  "features": [f for f in lay_copy["features"]
                                               if f["properties"].get("kind") != "panel"]
                                  + _panel_areas(lay_copy["features"], feats)},
                                 separators=(",", ":")))
    # --maximum-tile-bytes is a PER-REGION budget on purpose. The district-wide
    # tippecanoe used to thin z13/z14 against one 500 kB tile budget; cut per
    # region and joined with -pk, each region thinned against its own smaller
    # share and the joined z13 tiles came out 3x heavier (1.1 MB max, 191 kB
    # median against 368/66). A 200 kB per-region cap leaves a seam tile
    # touched by three regions at about the old ceiling.
    #
    # ...BUT NEVER AT THE DEEPEST ZOOM. The map overzooms z16 for every closer
    # view, so a panel dropped there is never drawn: the v40 tiles held
    # 1,217,694 of 1,278,998 panels, 2,278 buildings lost over a quarter of
    # theirs, and the survivors read as staggered pairs with holes (13
    # Douglas Ave: 26 of 53). The overview zooms keep the budget; z16 ships
    # whole, and the two are joined.
    #
    # ...AND NOT AT ANY ZOOM THE MAP DRAWS PANELS AT. Thinned z15 tiles held
    # some of each roof's panels (a Wanaka house: 54 of 96), so a broad view
    # showed a thinned layout that filled in when the roof was clicked and
    # the map zoomed in. The map draws panels from z15 (rooftop-solar.html,
    # PANEL_MIN_ZOOM), so z15 ships whole too. Measured on wanaka_town: whole
    # z15 tiles median 100 kB, max 912 kB, against 299 kB max at z16. z13-14
    # keep the budget; they carry facets and the heat-map weights only.
    #
    # ...AND AT FULL PRECISION. At tippecanoe's default detail (12) a z16
    # tile unit is about 0.1 m here, and the map overzooms z16, so every
    # panel corner is rounded and simplified by up to 0.1 m: on
    # frankton_arm_lake 71% of the build's square panels came out skewed by
    # more than 2 deg (up to 10 deg), the wobbly panels seen on the map.
    # --full-detail=16 (0.007 m) leaves 2% (panels cut at a tile edge) for
    # 13% more bytes.
    props = [a for k in LAYOUT_PROPS for a in ("-y", k)]
    _tippecanoe(tmp / "_layout_lo.pmtiles", "layout", lo_tmp, 13, 14,
                ["--drop-densest-as-needed", "--detect-shared-borders",
                 "--maximum-tile-bytes=200000", *props])
    _tippecanoe(tmp / "_layout_hi.pmtiles", "layout", lay_tmp, 15, 16,
                ["--detect-shared-borders", "--no-feature-limit", "--no-tile-size-limit",
                 "--full-detail=16", *props])
    subprocess.run(["tile-join", "-q", "-pk", "--force", "-o", str(tmp / "panel_layouts.pmtiles"),
                    str(tmp / "_layout_lo.pmtiles"), str(tmp / "_layout_hi.pmtiles")],
                   check=True, cwd=ROOT)
    (tmp / "_layout_lo.pmtiles").unlink()
    (tmp / "_layout_hi.pmtiles").unlink()
    lay_tmp.unlink()
    lo_tmp.unlink()

    # 6. heat-map tiles
    n_heat = 0
    if paths["heatmap_png"].exists() and paths["heatmap_json"].exists():
        from importlib.util import spec_from_file_location, module_from_spec
        spec = spec_from_file_location("hmt", ROOT / "tools" / "build_heatmap_tiles.py")
        hmt = module_from_spec(spec)
        spec.loader.exec_module(hmt)
        corners = json.loads(paths["heatmap_json"].read_text())["coordinates"]
        n_heat = hmt.tiles_for_region(paths["heatmap_png"], corners, tmp / "heatmap",
                                      HEATMAP_ZMIN, HEATMAP_ZMAX, label=region)
        n_heat = max(n_heat, 0)
    else:
        print(f"[{region}] WARNING: no heat-map raster -- no heat-map tiles")

    # 7. the summary: what the gate compares and what status reports
    summary = {
        "region": region, "built_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "git": _git_sha(), "centroid": [round(lon, 5), round(lat, 5)],
        "n": len(feats), "n_est": sum(1 for f in feats if (f["properties"].get("panel_count") or 0) > 0),
        "n_matched_layout": matched,
        # "synthetic" where no LiDAR exists and roofs were guessed
        "elevation": "synthetic" if guessed else "lidar",
        "panel_count": sum(f["properties"].get("panel_count") or 0 for f in feats),
        "kwp": round(sum(f["properties"].get("kwp") or 0.0 for f in feats), 1),
        "kwh": round(sum(f["properties"].get("ac_kwh_year") or 0.0 for f in feats)),
        "by_type": {k: {kk: (round(vv, 1) if isinstance(vv, float) else vv)
                        for kk, vv in v.items()} for k, v in by_type.items()},
        "from_selected_facets": from_selected,
        "detail_tiles": len(detail), "heatmap_tiles": n_heat, "addresses": len(addrs),
        "assumptions": sp.get("assumptions", {}),
        "seconds": round(time.time() - t0, 1),
        "model": {"yield": yield_model,
                  "geometry": sorted({geometry_hash_of_key(k) or "unknown" for k in keys.values()}),
                  "emit": stage_code_hash("emit_region")},
        "contract": CONTRACT_VERSION,
        "ladder": ladder,
        "face_m2": face_m2,
        "withheld": withheld,
    }
    summary["workings"] = checks
    summary["panel_overlap"] = overlap
    (tmp / "sun.json").write_text(json.dumps(
        WD.sun_doc(region, slat, slon, sun_model, captured, sun_source, used_bins),
        separators=(",", ":")))
    (tmp / "summary.json").write_text(json.dumps(summary, separators=(",", ":")))

    # Which roofs' drawn faces do not match the survey (tools/roof_fit.py):
    # the building panel warns that panel placement there may not be accurate.
    # A failure here costs the region its warnings, not its build:
    # tools/check_region.py fails a region whose file is missing.
    try:
        from tools.roof_fit import write_served
        fit = write_served(region, tmp)
        print(f"[{region}] roof fit: {len(fit['roofs']):,} of {fit['buildings']:,} roofs flagged")
    except Exception as e:
        print(f"[{region}] WARNING roof fit not written: {type(e).__name__}: {e}")

    # Atomic swap: the region's output either is the previous complete set or
    # this one, never a mixture.
    if out.exists():
        shutil.rmtree(out)
    tmp.rename(out)
    sizes = {p.name: p.stat().st_size / 1e6 for p in out.glob("*.pmtiles")}
    print(f"[{region}] emitted in {summary['seconds']}s: "
          + ", ".join(f"{k} {v:.1f} MB" for k, v in sizes.items())
          + f", {len(detail)} detail tiles, {n_heat} heat-map tiles, "
          f"{summary['panel_count']:,} panels, {summary['kwh']/1e3:,.0f} MWh")
    return summary


# MONEY GROUPS: what the map needs to price a cell's roofs below the building
# zoom. The bill model is not linear in a roof's size (a home's use is met by
# its first panels, the rest export; a household's system is capped), a
# business's use comes from its floor area (roof x storeys, from its height),
# and prices are the area's own tariff. Priced as one average roof, a cell
# came out 7% high over central Queenstown and 23% low for Wanaka's homes
# (their tariff), businesses 30% low (no height). So each cell also sums its
# roofs by (sun region, size band, and for non-homes 1 m height band), and
# the map prices each group's average roof: within 2.5% of the per-roof sum
# for every type, on 4,900 Queenstown roofs at all three cell sizes (10 Nov).
# Keys are "<sr>|<size band>|<height band>"; size bands are half-octaves of
# the roof's full layout, floor(2 log2 panels).
MG_LADDER = range(10, 101, 10)


def money_group(p, sr):
    """(key, sums) for one building's money group, or None if unpriceable."""
    full = p.get("fill_panels_100")
    if not full:
        return None
    sb = int(math.floor(2 * math.log2(max(1.0, full))))
    hb = "" if (p.get("btype") or "home") == "home" else str(int(math.floor(p.get("height_m") or 0)))
    sums = {"n": 1, "a": p.get("facet_area_m2") or 0.0, "h": p.get("height_m") or 0.0}
    for d in MG_LADDER:
        sums[f"p{d}"] = p.get(f"fill_panels_{d}") or 0.0
        sums[f"k{d}"] = p.get(f"fill_kwh_{d}") or 0.0
    return f"{sr}|{sb}|{hb}", sums


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("region")
    ap.add_argument("--out", default=str(OUT_ROOT))
    a = ap.parse_args()
    from src.preflight import preflight
    preflight("emit_region", a.region)
    emit(a.region, a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
