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

The S3 path resolves required tiles on every acquisition. A VRT's outer bounds
do not prove coverage: disjoint tile groups can enclose an empty region.
Cached tiles are decoded before reuse, and the cumulative VRT is replaced
atomically only after checking the requested terrain observers.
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
    """Do a non-VRT mosaic's bounds contain `bbox`? False if unreadable.

    Densified reprojection, not four transformed corners: an NZTM rectangle is
    a curved quadrilateral in WGS84, and comparing corners alone would call a
    mosaic sufficient when its middle edge falls inside the requirement.
    """
    try:
        import rasterio
        from rasterio.warp import transform_bounds
    except ImportError:
        return False
    try:
        with rasterio.open(mosaic_path) as r:
            if r.driver == "VRT":
                return False
            have = transform_bounds(r.crs, "EPSG:4326", *r.bounds, densify_pts=21)
    except rasterio.errors.RasterioError:
        return False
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


def validate_dem_tile(path, bbox=None):
    """Decode every block before using or committing an 8 m NZTM DEM tile."""
    import rasterio
    from src.raster_cache import _validate_raster, RasterCacheError
    try:
        _validate_raster(Path(path))
        with rasterio.open(path) as ds:
            if ds.crs.to_epsg() != 2193 or ds.count != 1 or ds.res != (8.0, 8.0):
                raise ValueError(f"Expected a single-band EPSG:2193 8 m DEM: {path}")
            if bbox is not None:
                from rasterio.warp import transform
                # This collection publishes corner-derived STAC boxes, not
                # densified NZTM edges (up to 11 m different at Christchurch).
                w, s, e, n = ds.bounds
                xs, ys = transform(ds.crs, 4326, [w, w, e, e], [s, n, s, n])
                have = (min(xs), min(ys), max(xs), max(ys))
                if any(abs(a - b) > 1e-5 for a, b in zip(have, bbox)):
                    raise ValueError(f"DEM tile header does not match its source footprint: {path}")
    except (RasterCacheError, rasterio.errors.RasterioError) as exc:
        raise ValueError(str(exc)) from exc


def validate_dem_observers(path, areas=None, data_dir=DATA_DIR):
    """Require usable ground for regional origins and building horizon rays.

    Regional model origins use the DEM without an explicit observer height and
    must have a valid cell. Building horizons instead pass the eave height from
    the 1 m DSM, so an 8 m coastal centroid cell may be nodata when valid
    neighbouring terrain is available. The march begins 24 m from the
    building; accepting a valid 24 m-radius neighbourhood avoids treating the
    DEM's coastline rasterisation as missing acquisition coverage.
    """
    import json
    import numpy as np
    import pyproj
    import rasterio
    from rasterio.windows import Window
    import geopandas as gpd
    from src.region_build import area_centroid_wgs84
    to_nztm = pyproj.Transformer.from_crs(4326, 2193, always_xy=True)
    origins = []
    buildings = []
    if areas is None:
        boxes = _wide_dem_boxes(None, data_dir)
        origins.extend(to_nztm.transform((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
                       for b in boxes)
    else:
        for area in areas:
            directory = Path(data_dir) / "regions" / area
            locality = directory / "locality.json"
            task = directory / "task.json"
            metadata = task if task.exists() else locality
            if metadata.exists():
                b = json.loads(metadata.read_text())["bbox"]
                centroid = ((b[1] + b[3]) / 2, (b[0] + b[2]) / 2)
            else:
                centroid = area_centroid_wgs84(area)
                if centroid is None:
                    b = config.PILOT_BBOX
                    centroid = ((b[1] + b[3]) / 2, (b[0] + b[2]) / 2)
            origins.append(to_nztm.transform(centroid[1], centroid[0]))
            outlines = directory / "building_outlines_dedup.geojson"
            if not outlines.exists():
                outlines = directory / "building_outlines.geojson"
            if outlines.exists():
                frame = gpd.read_file(outlines).to_crs(2193)
                buildings.extend((g.centroid.x, g.centroid.y)
                                 for g in frame.geometry if g is not None and not g.is_empty)
    try:
        with rasterio.open(path) as ds:
            if ds.crs.to_epsg() != 2193:
                raise ValueError(f"Wide DEM must use EPSG:2193: {path}")
            for xy, sample in zip(origins, ds.sample(origins, masked=True)):
                row, col = ds.index(*xy)
                if (not (0 <= row < ds.height and 0 <= col < ds.width)
                        or np.ma.getmaskarray(sample).any() or not np.isfinite(sample).all()):
                    raise ValueError(
                        f"Wide DEM has no valid ground at NZTM {xy}; "
                        "run python src/fetch_dem_wide.py "
                        + " ".join(areas or [])
                        + ". Rebuild terrain-dependent layouts and outputs afterwards.")
            if buildings:
                values = list(ds.sample(buildings, masked=True))
                radius = 3
                for xy, sample in zip(buildings, values):
                    row, col = ds.index(*xy)
                    if (not (0 <= row < ds.height and 0 <= col < ds.width)):
                        raise ValueError(
                            f"Wide DEM does not contain building observer {xy}; "
                            "run python src/fetch_dem_wide.py "
                            + " ".join(areas or [])
                            + ". Rebuild terrain-dependent layouts and outputs afterwards.")
                    if not np.ma.getmaskarray(sample).any() and np.isfinite(sample).all():
                        continue
                    window = ds.read(
                        1,
                        window=Window(
                            max(0, col - radius), max(0, row - radius),
                            min(ds.width, col + radius + 1) - max(0, col - radius),
                            min(ds.height, row + radius + 1) - max(0, row - radius),
                        ),
                        masked=True,
                    )
                    left = max(0, col - radius)
                    top = max(0, row - radius)
                    rows, cols = np.indices(window.shape)
                    xs, ys = ds.transform @ (
                        left + cols.ravel() + 0.5,
                        top + rows.ravel() + 0.5,
                    )
                    within_ray_start = (
                        (xs - xy[0]) ** 2 + (ys - xy[1]) ** 2
                    ) <= (24.0 ** 2)
                    valid = (
                        ~np.ma.getmaskarray(window).ravel()
                        & np.isfinite(np.ma.getdata(window)).ravel()
                        & within_ray_start
                    )
                    if not valid.any():
                        raise ValueError(
                            f"Wide DEM has no valid ground within 24 m of building observer NZTM {xy}; "
                            "run python src/fetch_dem_wide.py "
                            + " ".join(areas or [])
                            + ". Rebuild terrain-dependent layouts and outputs afterwards.")
    except rasterio.errors.RasterioError as exc:
        raise ValueError(f"Cannot read wide DEM {path}: {exc}") from exc


def ensure_dem_wide_s3(out_dir=DATA_DIR, areas=None):
    """The wide DEM as a VRT over LINZ's open 8 m DEM tiles (the same NZ 8 m
    DEM as layer 51768), only the tiles near a region. Written as
    dem_wide_mosaic.vrt with dem_wide_mosaic.tif linked to it, so every
    stage that opens the .tif reads it unchanged."""
    from src import s3_rasters
    out_dir = Path(out_dir)
    vrt = out_dir / "dem_wide_mosaic.vrt"
    s3_rasters.vrt_of_tiles(DEM_8M_S3, wide_dem_area_wgs84(areas, out_dir),
                            vrt, out_dir / "dem8m_tiles", retain_existing=True,
                            validate_tile=validate_dem_tile,
                            validate_mosaic=lambda path: validate_dem_observers(path, areas, out_dir))
    tif = out_dir / "dem_wide_mosaic.tif"
    if tif.exists() and not tif.is_symlink():
        backup = out_dir / "dem_wide_mosaic.layer51768.tif"
        if backup.exists():
            import time
            backup = out_dir / f"dem_wide_mosaic.layer51768.{time.time_ns()}.tif"
        os.link(tif, backup)
    if not tif.is_symlink() or os.readlink(tif) != vrt.name:
        link = out_dir / f".dem_wide_mosaic.{os.getpid()}.link"
        try:
            link.symlink_to(vrt.name)
            os.replace(link, tif)
        finally:
            link.unlink(missing_ok=True)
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
    s3 = os.environ.get("SOLAR_DEM_WIDE_SOURCE", "s3") == "s3"
    covers = mosaic_covers(mosaic_path, bbox) if exists and not s3 else False
    outcome = "reused_from_cache" if covers else "downloaded"
    if s3:
        from src import s3_rasters
        from shapely.geometry import box
        geometry = wide_dem_area_wgs84(areas, out_dir)
        required = [out_dir / "dem8m_tiles" / url.rsplit("/", 1)[-1]
                    for bb, url in s3_rasters.tile_index(DEM_8M_S3).values()
                    if box(*bb).intersects(geometry)]
        if required and all(p.exists() for p in required):
            outcome = "reused_from_cache"
    if outcome == "downloaded" and any((out_dir / "dem8m_tiles").glob("*.tiff")):
        outcome = "partially_resumed"
    from src.dataset_timing import measure
    with measure("shared wide DEM", f"LINZ layer {DEM_WIDE_LAYER} / open S3", "shared", outcome) as timer:
        if s3:
            print("Wide 8 m DEM: checking required cached tiles and terrain coverage...")
            result = ensure_dem_wide_s3(out_dir, areas)
            if timer.transfer_measured and outcome == "reused_from_cache":
                timer.set_outcome("partially_resumed")
            return result
        if exists and covers:
            validate_dem_observers(mosaic_path, areas, out_dir)
            print(f"  {mosaic_path} exists, skipping")
            return mosaic_path
        if exists:
            print(f"  {mosaic_path} does not cover {bbox} -- refetching. Horizons "
                  f"baked against the old one are now stale.")
            import rasterio
            from rasterio.warp import transform_bounds
            with rasterio.open(mosaic_path) as ds:
                previous = transform_bounds(ds.crs, 4326, *ds.bounds, densify_pts=21)
            bbox = [min(bbox[0], previous[0]), min(bbox[1], previous[1]),
                    max(bbox[2], previous[2]), max(bbox[3], previous[3])]

        print(f"Fetching 8m DEM layer {DEM_WIDE_LAYER} for bbox {bbox}...")
        import tempfile
        with tempfile.TemporaryDirectory(prefix=".dem_wide-", dir=out_dir) as temporary:
            fresh = fetch_raster(bbox, api_key, DEM_WIDE_LAYER, "dem_wide", out_dir=Path(temporary))
            if not mosaic_covers(fresh, bbox):
                raise ValueError("Fetched wide DEM does not cover the requested extent")
            validate_dem_observers(fresh, areas, out_dir)
            os.replace(fresh, mosaic_path)
        return mosaic_path


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("areas", nargs="*", help="region IDs (default: configured district)")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parent.parent / ".env")
    from src.project_secrets import linz_api_key
    api_key = linz_api_key()
    if not api_key and os.environ.get("SOLAR_DEM_WIDE_SOURCE", "s3") != "s3":
        raise SystemExit("LINZ_API_KEY not set")
    DATA_DIR.mkdir(exist_ok=True)
    ensure_dem_wide(api_key, areas=args.areas or None)


if __name__ == "__main__":
    main()
