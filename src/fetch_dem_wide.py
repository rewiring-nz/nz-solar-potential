"""Fetch the wide, 8m DEM used for distant terrain horizons.

The output is the root-level asset every horizon stage reads:
data/dem_wide_mosaic.tif.

WHY THE EXTENT IS DERIVED AND THE FILE IS CHECKED. Both used to be taken on
trust -- the extent from a constant in config.py, and the file from the fact
that it existed. On 22 September both were wrong at once:

  * config.DEM_WIDE_BBOX was written when the district was Queenstown. Adding
    Kingston and Wanaka to config.REGIONS did not widen it, so the towns being
    built sat outside the extent their own horizons were supposed to come from.
  * The mosaic actually on disk -- on the laptop AND on the build VM -- covered
    168.47 to 168.87 lon, smaller again than even that stale constant, and
    `ensure_dem_wide` skipped the fetch because the file was present.

Neither failure is visible. building_horizon.far_profile marches out to
FAR_MAX_KM and "stops at the DEM edge anyway", so a DEM that ends early does
not error: the horizon simply comes back lower, the roof looks sunnier than it
is, and the number ships. Kingston is 20 km south of that mosaic's bottom edge
and Wanaka is off it entirely, so every building in both towns would have been
modelled with open sky in the directions that are in fact mountains.

So: the extent is computed from the regions that exist right now, and the file
is trusted only if its own bounds contain that extent.
"""

import fcntl
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from src.fetch_data import fetch_raster

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
DEM_WIDE_LAYER = config.LINZ_WIDE_DEM_LAYER

WIDE_DEM_BUFFER_M = config.ACQUISITION_BUFFER_M["wide_dem"]


def _wide_dem_boxes(areas=None, data_dir=DATA_DIR):
    if areas is None:
        return [config.PILOT_BBOX, *config.REGIONS.values()]
    import json
    from src import region_ids
    from src.region_build import area_bbox_wgs84

    boxes = []
    for area in areas:
        area = region_ids.validate(area)
        path = Path(data_dir) / "regions" / area / "locality.json"
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
            footprints = record.get("acquisition_footprints")
        except (OSError, ValueError, AttributeError):
            footprints = None
        if footprints:
            boxes.extend(footprints)
        else:
            boxes.append(area_bbox_wgs84(area))
    return boxes or [config.PILOT_BBOX, *config.REGIONS.values()]


def wide_dem_bbox_wgs84(areas=None, data_dir=DATA_DIR):
    """The WGS84 extent the wide DEM must cover: every region, buffered.

    Buffered in METRES, in NZTM, because a degree of longitude is 0.7 km
    narrower at Kingston than at Hawea and a degree-based buffer would be
    short exactly where the district is longest.

    config.DEM_WIDE_BBOX, where a deployment sets one, is unioned in rather
    than replaced: it may cover terrain that matters for reasons this function
    cannot know, and widening is always safe.
    """
    import pyproj

    fwd = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:2193", always_xy=True)
    inv = pyproj.Transformer.from_crs("EPSG:2193", "EPSG:4326", always_xy=True)
    boxes = _wide_dem_boxes(areas, data_dir)
    pts = [fwd.transform(lon, lat)
           for b in boxes
           for lon, lat in ((b[0], b[1]), (b[2], b[3]))]
    b = WIDE_DEM_BUFFER_M
    w, s = inv.transform(min(p[0] for p in pts) - b, min(p[1] for p in pts) - b)
    e, n = inv.transform(max(p[0] for p in pts) + b, max(p[1] for p in pts) + b)

    fixed = getattr(config, "DEM_WIDE_BBOX", None) if areas is None else None
    if fixed:
        w, s = min(w, fixed[0]), min(s, fixed[1])
        e, n = max(e, fixed[2]), max(n, fixed[3])
    return [w, s, e, n]


def mosaic_covers(mosaic_path, bbox):
    """Do the mosaic's own bounds contain `bbox`? None if it cannot be read.

    Densified reprojection, not four transformed corners: an NZTM rectangle is
    a curved quadrilateral in WGS84, and comparing corners alone would call a
    mosaic sufficient when its middle edge falls inside the requirement.
    """
    try:
        import rasterio
        from rasterio.warp import transform_bounds
    except ImportError:
        return None
    try:
        with rasterio.open(mosaic_path) as r:
            have = transform_bounds(r.crs, "EPSG:4326", *r.bounds, densify_pts=21)
    except Exception:
        return None
    return (have[0] <= bbox[0] and have[1] <= bbox[1]
            and have[2] >= bbox[2] and have[3] >= bbox[3])


def mosaic_has_terrain(mosaic_path, areas=None, data_dir=DATA_DIR):
    """Does the mosaic hold terrain at every area, not only bounds round them?

    THE RULE. The wide DEM covers an area when it has a height at the centre
    of the area's box. THE REASON. Since the mosaic became a VRT over tiles
    near each region, its bounds are one rectangle round all of them: with
    Queenstown and Auckland in it, that rectangle contains Wellington and
    Christchurch, which have no tile. mosaic_covers said yes, the fetch was
    skipped, and Island Bay and Somerfield were built with an open far
    horizon (v92 to v95, Dec 2026; the build log said "outside
    dem_wide_mosaic.tif" and went on). None if it cannot be read.
    """
    try:
        import numpy as np
        import rasterio
        from rasterio.warp import transform as warp_transform
    except ImportError:
        return None
    try:
        with rasterio.open(mosaic_path) as r:
            for b in _wide_dem_boxes(areas, data_dir):
                xs, ys = warp_transform("EPSG:4326", r.crs, [(b[0] + b[2]) / 2], [(b[1] + b[3]) / 2])
                value = next(r.sample([(xs[0], ys[0])], masked=True))[0]
                if np.ma.is_masked(value) or not np.isfinite(float(value)):
                    return False
    except Exception:
        return None
    return True


DEM_8M_S3 = ("https://nz-elevation.s3.ap-southeast-2.amazonaws.com/"
             "new-zealand/new-zealand-contour/dem_8m/2193/")


def wide_dem_area_wgs84(areas=None, data_dir=DATA_DIR):
    """The area the wide DEM must cover as a SHAPE: each region buffered,
    unioned. Once the district spans Otago and Auckland, its bounding box is
    most of the country; the shape is two small patches."""
    import pyproj
    from shapely.geometry import box
    from shapely.ops import transform, unary_union
    fwd = pyproj.Transformer.from_crs("EPSG:4326", "EPSG:2193", always_xy=True).transform
    inv = pyproj.Transformer.from_crs("EPSG:2193", "EPSG:4326", always_xy=True).transform
    boxes = _wide_dem_boxes(areas, data_dir)
    return transform(inv, unary_union([transform(fwd, box(*b)).buffer(WIDE_DEM_BUFFER_M) for b in boxes]))


def ensure_dem_wide_s3(out_dir=DATA_DIR, areas=None):
    """The wide DEM as a VRT over LINZ's open 8 m DEM tiles (the same NZ 8 m
    DEM as layer 51768), only the tiles near a region. Written as
    dem_wide_mosaic.vrt with dem_wide_mosaic.tif linked to it, so every
    stage that opens the .tif reads it unchanged."""
    from src import s3_rasters
    out_dir = Path(out_dir)
    vrt = out_dir / "dem_wide_mosaic.vrt"
    s3_rasters.vrt_of_tiles(DEM_8M_S3, wide_dem_area_wgs84(areas, out_dir),
                            vrt, out_dir / "dem8m_tiles")
    tif = out_dir / "dem_wide_mosaic.tif"
    if tif.exists() and not tif.is_symlink():
        tif.rename(out_dir / "dem_wide_mosaic.layer51768.tif")   # kept: what earlier builds read
    if tif.is_symlink():
        tif.unlink()
    tif.symlink_to(vrt.name)
    return tif


def ensure_dem_wide(api_key, out_dir=DATA_DIR, areas=None):
    """Fetch the wide DEM once, then reuse it across concurrent regional builds."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    with (out_dir / ".dem_wide.lock").open("a+b") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
        return _ensure_dem_wide_unlocked(api_key, out_dir, areas)


def _ensure_dem_wide_unlocked(api_key, out_dir, areas):
    out_dir = Path(out_dir)
    mosaic_path = out_dir / "dem_wide_mosaic.tif"
    bbox = wide_dem_bbox_wgs84(areas, out_dir)
    exists = mosaic_path.exists() and mosaic_path.stat().st_size > 0
    covers = mosaic_covers(mosaic_path, bbox) if exists else False
    if covers and mosaic_has_terrain(mosaic_path, areas, out_dir) is False:
        covers = False
    outcome = "reused_from_cache" if covers is not False else "downloaded"
    if outcome == "downloaded" and any((out_dir / "dem8m_tiles").glob("*.tif")):
        outcome = "partially_resumed"
    from src.dataset_timing import measure
    with measure("shared wide DEM", f"LINZ layer {DEM_WIDE_LAYER} / open S3", "shared", outcome):
        if exists and covers is not False:
            # None means rasterio is not installed here, so presence is the only available check.
            print(f"  {mosaic_path} exists, skipping")
            return mosaic_path
        if exists:
            print(f"  {mosaic_path} does not cover {bbox} -- refetching. Horizons "
                  f"baked against the old one are now stale.")

        if os.environ.get("SOLAR_DEM_WIDE_SOURCE", "s3") == "s3":
            print("Wide 8 m DEM from LINZ's open tiles, around every region...")
            # every region on disk as well as the ones asked for: the VRT is
            # rewritten whole, and one written for the new regions alone would
            # take the terrain away from every region built before
            if areas is not None:
                from src.region_build import all_areas
                areas = sorted(set(all_areas()) | set(areas))
            return ensure_dem_wide_s3(out_dir, areas)
        print(f"Fetching 8m DEM layer {DEM_WIDE_LAYER} for bbox {bbox}...")
        return fetch_raster(bbox, api_key, DEM_WIDE_LAYER, "dem_wide", out_dir=out_dir)


def main():
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    from src.project_secrets import linz_api_key
    api_key = linz_api_key()
    if not api_key:
        raise SystemExit("LINZ_API_KEY not set")
    DATA_DIR.mkdir(exist_ok=True)
    ensure_dem_wide(api_key)


if __name__ == "__main__":
    main()
