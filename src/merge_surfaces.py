"""One 3D source per building from two LiDAR surveys.

    python src/merge_surfaces.py <region> [--dry]
    python src/merge_surfaces.py <region> --undo     # inputs back to the older survey alone
    python src/merge_surfaces.py <region> --gone-only   # record the buildings taken down, merge nothing

THE RULE. A region whose newest LiDAR survey has no public point cloud builds
from the newest survey that has one, and takes the newer survey's 1 m surface
only for the buildings that changed between the two. A building changed when
its outline is at least MIN_AREA_M2, more than CHANGED_SHARE of its roof
pixels sit more than CHANGED_M from the older surface (after the region's own
offset between the surveys is taken out), and the newer surface over it is
smooth: its median distance from one fitted plane is at most ROUGH_MAX_M. For
a changed building the newer surface replaces the older one in dsm_mosaic.tif
(outline + PASTE_PAD_M), and the older survey's returns over it are withheld
from every reader of the point cloud (src/pointcloud_source.py reads
data/pointcloud_superseded/), so the building is fitted from the newer
surface, as a building outside point-cloud coverage is.

THE MEASUREMENT (2 Dec 2026). The surveys: Island Bay, Wellington 2019-2020
against 2025, 0.02 m apart; Somerfield, Christchurch 2020-2021 against
2024-2025, 0.20 m apart, which is why the offset is removed first.
  First rule (share over 30%, any roughness, 20 m2): 131 of 3,306 Island Bay
buildings (4.0%), 324 of 4,213 in Somerfield (7.7%). Island Bay was rebuilt
with it and each changed building compared with its build from the older
returns: 68 lost panels and 49 gained. The losers were roofs that had not
changed: half their pixels moved (a tree grown over a garage, a rough newer
surface), and the 1 m surface then replaced a good fit from the returns.
  By group, panels before -> after: share under 60%, 722 -> 490 (41 lost, 8
gained); newer surface rougher than 0.6 m, 716 -> 407; outlines under 60 m2,
415 -> 195; share of 60% or more, 616 -> 1,228.
  This rule (60%, smooth to 0.8 m, 40 m2) keeps 39 of the 131: 30 gained, 6
lost, 287 -> 1,010 panels; it leaves out 19 that gained. Panel counts are a
proxy here: the check that counts is the before and after render of each
changed building.

THE REASON. The point cloud carries many returns per square metre and the
roof reader needs them; the 1 m surface is one sample per square metre. So
the older returns are the better source for a roof that has not changed, and
the wrong source for one built or rebuilt since: they describe bare ground or
another roof.

GONE ONLY. --gone-only compares the surveys and records the buildings taken
down (`gone`, withheld by src/demolished.py) but pastes no surface and
withholds no returns: every standing building stays on the older survey.
Cashmere, Christchurch (4 Dec 2026), merged in full: of the 25 changed
buildings still standing, renders before and after were mixed, and two
standing houses lost every panel (#2092186 41 -> 0, #2147028 13 -> 0). The
16 gone were clear in both the measure and the photo. So Cashmere ships gone
only until the standing ones are understood.

INPUTS. data/regions/<region>/survey_pins.json names the newer surface as
`newer_dsm_s3` (an open LINZ S3 collection folder). The older surface is kept
once as dsm_points_survey.tif, so a re-run compares against the original and
gives the same answer.
"""
import json
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data"
SUPERSEDED_DIR = DATA / "pointcloud_superseded"

CHANGED_M = 1.0        # a roof pixel this far from the older surface has changed
CHANGED_SHARE = 0.60   # this share of changed pixels makes the building changed
ROUGH_MAX_M = 0.8      # newer surface this close to one plane: a roof, not tree canopy
MIN_AREA_M2 = 40.0     # smaller outlines (sheds, garages) lose more than they gain
PASTE_PAD_M = 2.0      # newer surface pasted this far past the outline (eaves, walls)
WITHHOLD_PAD_M = 1.0   # older returns withheld this far past the outline
# A changed building that dropped and now stands under GONE_MAX_M above the
# ground around it has been taken down: src/demolished.py withholds it. The
# ground is the GROUND_PCT-th percentile of the newer surface in a ring
# GROUND_RING_M outside the outline, the low side of a sloping site, so the
# height errs high and a standing building is not taken for a gone one.
# Cashmere, Christchurch (4 Dec 2026): of 41 changed buildings 16 stood under
# 1.5 m (15 of them under 0.5 m) and the next lowest at 1.7 m; every one
# stood 1.8 m or more in the older survey. The photo shows bare ground at the
# ones rendered, and both builds had laid panels on it.
GONE_MAX_M = 1.5
GROUND_RING_M = (2.0, 6.0)
GROUND_PCT = 10


def building_changes(outlines, older, newer):
    """[(building id, geometry, median offset, share changed, newer roughness)] and the survey offset.

    `outlines` is a GeoDataFrame in EPSG:2193; `older` and `newer` are open
    rasterio datasets on the same 1 m NZTM grid family.
    """
    from rasterio.mask import mask

    rows = []
    for _, f in outlines.iterrows():
        inner = f.geometry.buffer(-0.5)
        if inner.is_empty or f.geometry.area < MIN_AREA_M2:
            continue
        try:
            a, _ = mask(older, [inner], crop=True, filled=False)
            b, _ = mask(newer, [inner], crop=True, filled=False)
        except ValueError:
            continue
        if a.shape != b.shape:
            continue
        ok = ~(np.ma.getmaskarray(a) | np.ma.getmaskarray(b)) & np.isfinite(a.data) & np.isfinite(b.data)
        if ok.sum() < 10:
            continue
        rows.append((f["building_id"], f.geometry, (b.data - a.data)[ok], _roughness(b[0], ok[0])))
    if not rows:
        return [], 0.0
    offset = float(np.median([np.median(d) for _, _, d, _ in rows]))
    return [(bid, geom, float(np.median(d)) - offset, float(np.mean(np.abs(d - offset) > CHANGED_M)), rough)
            for bid, geom, d, rough in rows], offset


def _roughness(surface, ok):
    """Median distance (m) of a surface's pixels from the one plane fitted to them."""
    yy, xx = np.nonzero(ok)
    z = np.asarray(surface.data if hasattr(surface, "data") else surface, dtype=float)[yy, xx]
    A = np.c_[xx, yy, np.ones(len(z))]
    coef, *_ = np.linalg.lstsq(A, z, rcond=None)
    return float(np.median(np.abs(z - A @ coef)))


def height_above_ground(inside, ring):
    """Height (m) of a building over the ground around it: the median of the
    surface inside its outline less the low ground in the ring outside."""
    inside, ring = np.asarray(inside, float), np.asarray(ring, float)
    inside, ring = inside[np.isfinite(inside)], ring[np.isfinite(ring)]
    if len(inside) < 10 or len(ring) < 10:
        return None
    return float(np.median(inside) - np.percentile(ring, GROUND_PCT))


def is_gone(median_offset, height):
    """A changed building that dropped and no longer stands above the ground."""
    return median_offset < -CHANGED_M and height is not None and height < GONE_MAX_M


def _standing_height(newer, geom):
    from rasterio.mask import mask
    try:
        a, _ = mask(newer, [geom], crop=True, filled=False)
        ring = geom.buffer(GROUND_RING_M[1]).difference(geom.buffer(GROUND_RING_M[0]))
        b, _ = mask(newer, [ring], crop=True, filled=False)
    except ValueError:
        return None
    return height_above_ground(a.compressed(), b.compressed())


def is_changed(share, rough):
    return share > CHANGED_SHARE and rough <= ROUGH_MAX_M


def merge(region, dry=False, gone_only=False):
    import geopandas as gpd
    import rasterio
    from rasterio.features import geometry_mask
    from rasterio.windows import from_bounds
    from shapely.geometry import mapping
    from src import s3_rasters
    from src.region_build import area_paths, write_json_atomic
    from src.region_ids import file_slug
    from src.surveys import region_pins

    paths = area_paths(region)
    d = paths["dir"]
    source = (region_pins(region) or {}).get("newer_dsm_s3")
    if not source:
        print(f"[{region}] no newer_dsm_s3 in survey_pins.json: one survey, nothing to merge")
        return None
    bbox = json.loads((d / "locality.json").read_text())["bbox"]
    newer_path = s3_rasters.fetch(source, bbox, d / "dsm_newer_mosaic.tif")
    kept = d / "dsm_points_survey.tif"
    if not kept.exists() and not dry:
        shutil.copy2(paths["dsm"], kept)
    older_path = kept if kept.exists() else paths["dsm"]
    outlines_path = d / "building_outlines_dedup.geojson"
    if not outlines_path.exists():
        outlines_path = d / "building_outlines.geojson"
    outlines = gpd.read_file(outlines_path).to_crs(2193)
    if "building_id" not in outlines:
        outlines["building_id"] = outlines["id"]

    with rasterio.open(older_path) as older, rasterio.open(newer_path) as newer:
        rows, offset = building_changes(outlines, older, newer)
    changed = [(bid, geom, med, share) for bid, geom, med, share, rough in rows if is_changed(share, rough)]
    with rasterio.open(newer_path) as newer:
        gone = sorted(int(bid) for bid, geom, med, _ in changed if is_gone(med, _standing_height(newer, geom)))
    print(f"[{region}] {len(rows)} buildings compared, surveys {offset:+.2f} m apart, "
          f"{len(changed)} changed ({100 * len(changed) / max(1, len(rows)):.1f}%): "
          f"{sum(1 for r in changed if r[2] > CHANGED_M)} higher, "
          f"{sum(1 for r in changed if r[2] < -CHANGED_M)} lower, "
          f"{len(gone)} gone (under {GONE_MAX_M} m above the ground)")
    if dry:
        return {"compared": len(rows), "changed": len(changed), "gone": len(gone), "offset_m": offset}

    rule = (f"outline of {MIN_AREA_M2:.0f} m2 or more, more than {CHANGED_SHARE:.0%} of roof pixels over "
            f"{CHANGED_M} m from the older surface, newer surface within {ROUGH_MAX_M} m of a plane")
    if gone_only:
        # nothing merged: the older surface and every return stay as they are
        if kept.exists():
            shutil.copy2(kept, paths["dsm"])
        (SUPERSEDED_DIR / f"{file_slug(region)}.geojson").unlink(missing_ok=True)
        record = {"region": region, "newer_dsm_s3": source, "offset_m": round(offset, 3), "rule": rule,
                  "mode": "gone only", "compared": len(rows), "changed": [],
                  "changed_not_merged": sorted(int(r[0]) for r in changed), "gone": gone}
        write_json_atomic(d / "surface_merge.json", record)
        return record

    # The newer surface, brought to the older survey's level, over each changed building.
    shutil.copy2(older_path, paths["dsm"])
    with rasterio.open(paths["dsm"], "r+") as out, rasterio.open(newer_path) as newer:
        for _, geom, _, _ in changed:
            pad = geom.buffer(PASTE_PAD_M)
            win = from_bounds(*pad.bounds, transform=out.transform).round_offsets().round_lengths()
            win = win.intersection(rasterio.windows.Window(0, 0, out.width, out.height))
            if win.width < 1 or win.height < 1:
                continue
            tr = out.window_transform(win)
            new = newer.read(1, window=from_bounds(*rasterio.windows.bounds(win, out.transform),
                                                   transform=newer.transform),
                             out_shape=(int(win.height), int(win.width)), masked=True)
            cur = out.read(1, window=win)
            inside = geometry_mask([mapping(pad)], out_shape=cur.shape, transform=tr, invert=True)
            take = inside & ~np.ma.getmaskarray(new) & np.isfinite(new.data)
            cur[take] = new.data[take] - offset
            out.write(cur, 1, window=win)

    SUPERSEDED_DIR.mkdir(parents=True, exist_ok=True)
    zones = {"type": "FeatureCollection", "region": region, "crs_epsg": 2193, "features": [
        {"type": "Feature", "properties": {"building_id": int(bid)},
         "geometry": mapping(geom.buffer(WITHHOLD_PAD_M))} for bid, geom, _, _ in changed]}
    write_json_atomic(SUPERSEDED_DIR / f"{file_slug(region)}.geojson", zones)
    record = {"region": region, "newer_dsm_s3": source, "offset_m": round(offset, 3), "rule": rule,
              "compared": len(rows), "changed": sorted(int(r[0]) for r in changed),
              # taken down since the older survey: withheld by src/demolished.py
              "gone": gone}
    write_json_atomic(d / "surface_merge.json", record)
    return record


def undo(region):
    """Put a region's inputs back to the older survey alone.

    The older surface returns to dsm_mosaic.tif and no returns are withheld.
    What was built from the merge stays as built: restore a kept copy
    (tools/keep_regions.sh) or rebuild. The changed buildings' readings were
    removed for the merged build (tools/reader_build.sh, READER_IDS_FILE);
    the ids are printed so they can be read again.
    """
    from src.region_build import area_paths
    from src.region_ids import file_slug
    paths = area_paths(region)
    kept = paths["dir"] / "dsm_points_survey.tif"
    record_path = paths["dir"] / "surface_merge.json"
    if not kept.exists():
        print(f"[{region}] no dsm_points_survey.tif: nothing was merged")
        return []
    shutil.copy2(kept, paths["dsm"])
    (SUPERSEDED_DIR / f"{file_slug(region)}.geojson").unlink(missing_ok=True)
    try:
        changed = json.loads(record_path.read_text()).get("changed", [])
    except (OSError, ValueError):
        changed = []
    record_path.unlink(missing_ok=True)
    print(f"[{region}] older surface restored, no returns withheld; read again: {' '.join(map(str, changed))}")
    return changed


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if not args:
        sys.exit(__doc__)
    for name in args:
        if "--undo" in sys.argv:
            undo(name)
        else:
            merge(name, dry="--dry" in sys.argv, gone_only="--gone-only" in sys.argv)
