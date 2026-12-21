#!/usr/bin/env python3
"""Choose a region's LiDAR survey, point cloud and photos, and write its pins.

    python tools/plan_sources.py <region id>            # print the choice
    python tools/plan_sources.py <region id> --write    # ...and write pins/<flat region id>.json

THE RULE. A region builds from the newest LiDAR survey that has a public
point cloud, with the newest urban photos at 0.1 m or finer; where a newer
survey exists without a point cloud, its surface is named for the per-building
merge (src/merge_surfaces.py). Rasters are read from LINZ's open S3 stores,
so no key that can create exports is needed.

THE REASON. The automatic choice in src/surveys.py is the newest covering
survey. On 2 Dec 2026 that was wrong three ways for three new cities: the
newest Wellington and Christchurch surveys have no public point cloud, and
the roof reader reads nothing without point returns; Island Bay's photos came
out as the 0.2 m rural survey over the 0.075 m urban one; and the LINZ key
could not create the exports the fetch then asked for. The pins were written
by hand from bucket listings. This writes the same pins from the sources' own
metadata.

HOW EACH PART IS FOUND, so a wrong choice can be traced:
  surveys      LINZ layers titled "... LiDAR 1m DSM (years)" covering the
               region's bbox (src/surveys.py catalogue), newest first.
  point cloud  The survey's LINZ tile index names the 1:1,000 tiles over the
               region. A store under OpenTopography's pc-bulk has the survey
               when it holds CL2_<sheet>_<year>_<tile>.laz for every sampled
               tile, for one year in the survey's range.
  S3 surface   The nz-elevation collection whose title is the LINZ layer's,
               compared without punctuation.
  photos       nz-imagery collections titled "Urban Aerial Photos" whose
               tiles touch the region, at 0.1 m or finer: newest, then finest.

It reads only public listings and the LINZ catalogue and writes nothing
without --write. A region must have been prepared (its outlines on disk give
the bbox): python src/localities.py prepare <region id>.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATA = ROOT / "data"

ELEVATION = "https://nz-elevation.s3-ap-southeast-2.amazonaws.com/"
IMAGERY = "https://nz-imagery.s3-ap-southeast-2.amazonaws.com/"
PC_BULK = "https://opentopography.s3.sdsc.edu/pc-bulk"
PHOTO_MAX_GSD = 0.1     # the colour stage works on a 0.1 m grid; coarser photos blur roof lines
SAMPLE_TILES = 6        # point-cloud tiles checked in a store before it is accepted


# A SURVEY IS CHOSEN ONLY WHERE ITS SURFACE HOLDS THE REGION'S BUILDINGS. A
# sheet of a regional survey can touch a region's box and hold none of its
# roofs: for Cashmere (Christchurch, 4 Dec 2026) the first survey with a point
# cloud was Canterbury 2020-2025, whose one touching sheet has no value under
# any of the 3,632 buildings and whose point cloud has 3 tiles there, while
# the Christchurch 2020-2021 survey holds all 3,632 with 72 tiles.
HELD_MIN = 0.9
HELD_SAMPLE = 300


def _get(url, timeout=60, tries=3):
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError:
            raise
        except OSError:                 # a slow or dropped connection: the stores are public and busy
            if attempt == tries - 1:
                raise


def _exists(url, tries=3):
    """Whether a public object exists. A timeout is not an answer: it is
    asked again, and only a 404 says no."""
    for attempt in range(tries):
        try:
            urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=30)
            return True
        except urllib.error.HTTPError as e:
            if e.code in (403, 404):
                return False
        except OSError:
            pass
    raise RuntimeError(f"no answer from {url} after {tries} tries")


def norm(title):
    """A title without case, punctuation or spacing: LINZ writes
    "Wellington - City LiDAR 1m DSM (2025)" where the S3 store may not."""
    return re.sub(r"[^a-z0-9]+", "", title.casefold())


def years(title):
    """Every year a title's range covers: "(2019-2020)" -> [2019, 2020]."""
    found = [int(y) for y in re.findall(r"(?<!\d)(20\d\d)(?!\d)", title)]
    return list(range(min(found), max(found) + 1)) if found else []


def catalog_children(base):
    """[(title, collection folder URL)] of an open LINZ store."""
    doc = json.loads(_get(base + "catalog.json"))
    return [(link.get("title") or "", base + link["href"].removeprefix("./").removesuffix("collection.json"))
            for link in doc["links"] if link.get("rel") == "child"]


def pc_stores():
    """Store names under pc-bulk (NZ19_Wellington, ...)."""
    names, token = [], ""
    while True:
        text = _get(f"{PC_BULK}?delimiter=/&prefix=NZ&max-keys=1000" + (f"&marker={token}" if token else "")).decode()
        got = re.findall(r"<Prefix>(NZ[^<]+)/</Prefix>", text)
        names += got
        if "<IsTruncated>true</IsTruncated>" not in text or not got:
            return sorted(set(names))
        token = got[-1] + "/"


def find_point_cloud(tiles, survey_years, stores):
    """(store name, year) holding every sampled tile, or None.

    Stores are tried nearest the survey's years first: a store is named for
    the year its survey began (NZ19_Wellington holds 2019-2020).
    """
    sample = tiles[:: max(1, len(tiles) // SAMPLE_TILES)][:SAMPLE_TILES]
    if not sample or not survey_years:
        return None

    def distance(store):
        m = re.match(r"NZ(\d\d)_", store)
        return min(abs(2000 + int(m.group(1)) - y) for y in survey_years) if m else 99

    near = [s for s in sorted(stores, key=distance) if distance(s) <= 1]
    sheet, tile = sample[0].split("_", 1)
    firsts = [(s, y, f"{PC_BULK}/{s}/CL2_{sheet}_{y}_{tile}.laz") for s in near for y in survey_years]
    with ThreadPoolExecutor(16) as ex:
        hits = [(s, y) for (s, y, _), ok in zip(firsts, ex.map(_exists, [u for _, _, u in firsts])) if ok]
    for store, year in hits:
        rest = [f"{PC_BULK}/{store}/CL2_{t.split('_', 1)[0]}_{year}_{t.split('_', 1)[1]}.laz" for t in sample[1:]]
        with ThreadPoolExecutor(8) as ex:
            if all(ex.map(_exists, rest)):
                return store, str(year)
    return None


def plan(region):
    from src import s3_rasters, surveys
    from src.fetch_pointcloud_regions import tiles_for_bbox_wgs84
    from src.project_secrets import linz_api_key
    from src.region_build import area_bbox_wgs84
    import time

    bbox = area_bbox_wgs84(region)
    path = surveys._catalog_path(DATA)
    catalog = surveys._read_catalog(path)
    is_dsm = lambda title: "lidar" in title.casefold() and "dsm" in title.casefold()
    # A survey whose extent only overlaps the region's box is a candidate too:
    # the share of the region's buildings on its surface (HELD_MIN) decides.
    # Brooklyn's box runs to the south coast, 400 m past the edge of the
    # 2019-2020 city survey that holds its houses, and with whole-box cover
    # required the suburb had no survey with a point cloud (14 Dec 2026).
    layers = [l for l in surveys._layers_for("LiDAR 1m DSM", bbox, is_dsm, catalog, path, surveys._http_json,
                                             time.time(), reaches=surveys._touches)
              if "new zealand lidar" not in l["title"].casefold()]
    surveys._write_catalog(path, catalog)
    # newest first; among surveys ending the same year, the smaller extent
    # (a city's own survey before the regional one), as src/surveys.py ranks
    layers.sort(key=lambda l: (max(years(l["title"]), default=0),
                               -(l["bounds"][2] - l["bounds"][0]) * (l["bounds"][3] - l["bounds"][1])),
                reverse=True)
    if not layers:
        raise SystemExit(f"{region}: no LINZ LiDAR surface covers {bbox}")

    stores, key = pc_stores(), linz_api_key()
    surfaces = [(t, url) for t, url in catalog_children(ELEVATION) if "dsm" in t.casefold()]
    elevation = {norm(t): url for t, url in surfaces}

    def s3_surface(title):
        """The store's collection for a LINZ surface: the same title, else the
        same years with the most words in common whose tiles touch the region
        (LINZ "Wellington - City ... (2025)" is the store's "Wellington -
        Wellington City ... (2025)")."""
        def touches(url):
            try:
                return bool(s3_rasters.tiles_touching(url, bbox))
            except Exception:
                return False
        if norm(title) in elevation:
            # a LINZ layer's extent is a rectangle round the survey: only the
            # store's own tiles say whether the survey reaches the region
            # (Waikato 2024 "covers" Hillcrest by its rectangle and has no tile there)
            return elevation[norm(title)] if touches(elevation[norm(title)]) else None
        words = lambda t: set(re.findall(r"[a-z]+", t.casefold()))
        same_years = sorted(((len(words(t) & words(title)), t, url) for t, url in surfaces
                             if years(t) == years(title)), reverse=True)
        return next((url for _, _, url in same_years if touches(url)), None)
    def held(url):
        """Share of the region's buildings (a seeded sample of HELD_SAMPLE)
        whose centre has a value in this surface; None with no outlines yet."""
        try:
            import geopandas as gpd
            import numpy as np
            import rasterio
            from src.region_build import area_paths
            g = gpd.read_file(area_paths(region)["outlines"])
            c = g.geometry.centroid.sample(min(HELD_SAMPLE, len(g)), random_state=7)
            xs, ys = np.array(c.x), np.array(c.y)
            have = np.zeros(len(xs), bool)
            for t in s3_rasters.tiles_touching(url, bbox):
                with rasterio.open("/vsicurl/" + t) as ds:
                    b = ds.bounds
                    idx = np.where((xs > b.left) & (xs < b.right) & (ys > b.bottom) & (ys < b.top) & ~have)[0]
                    if not len(idx):
                        continue
                    vals = np.array([v[0] for v in ds.sample([(xs[i], ys[i]) for i in idx])])
                    have[idx[np.isfinite(vals) & (vals != ds.nodata)]] = True
            return float(have.mean()) if len(have) else None
        except Exception as exc:
            print(f"  (could not count buildings in {url}: {type(exc).__name__}: {exc})")
            return None

    rows, chosen, newer = [], None, None
    for layer in layers:
        sv = surveys.survey_for(bbox, region, overrides={"dsm_layer": layer["id"]})
        try:
            tiles = tiles_for_bbox_wgs84(bbox, key, sv["lidar_tile_index_layer"]) if sv.get("lidar_tile_index_layer") else []
        except KeyError:
            # the index a survey links can be its raster sheets, which carry no
            # point-cloud tile names (Wellington City 2025, layer 123810)
            tiles = []
        cloud = find_point_cloud(tiles, years(layer["title"]), stores)
        s3 = s3_surface(layer["title"])
        share = held(s3) if s3 else None
        rows.append({"layer": layer["id"], "title": layer["title"], "tiles": len(tiles),
                     "point_cloud": f"{cloud[0]} ({cloud[1]})" if cloud else None, "s3": s3, "held": share})
        if cloud and s3 and (share is None or share >= HELD_MIN):
            chosen = (layer, cloud, s3)
            break
    if chosen:
        # the newest survey that reaches the region and ends in a later year
        # than the one built from: its surface is for changed buildings
        last = max(years(chosen[0]["title"]))
        newer = next((row["s3"] for row in rows
                      if row["s3"] and max(years(row["title"]), default=0) > last
                      and (row["held"] is None or row["held"] >= HELD_MIN)), None)

    photos = []
    for title, url in catalog_children(IMAGERY):
        if "urban aerial photos" not in title.casefold():
            continue
        m = re.search(r"(\d*\.\d+)\s*m", title)
        gsd = float(m.group(1)) if m else 9.0
        if gsd > PHOTO_MAX_GSD or not years(title):
            continue
        photos.append((max(years(title)), -gsd, title, url))
    photos.sort(reverse=True)
    photo = None
    for year, neg_gsd, title, url in photos:
        try:
            if s3_rasters.tiles_touching(url, bbox):
                photo = {"title": title, "s3": url}
                break
        except Exception:
            continue
    if photo:
        is_photo = lambda t: "aerial" in t.casefold() and "photo" in t.casefold()
        match = [l for l in surveys._layers_for(photo["title"], bbox, is_photo, catalog, path, surveys._http_json, time.time())
                 if norm(l["title"]) == norm(photo["title"])]
        surveys._write_catalog(path, catalog)
        photo["layer"] = match[0]["id"] if match else None

    pins = None
    if chosen:
        layer, cloud, s3 = chosen
        pins = {"dsm_layer": layer["id"],
                "pointcloud_bulk_url": f"{PC_BULK}/{cloud[0]}", "pointcloud_tile_year": cloud[1],
                "dsm_s3": s3}
        if photo:
            pins["imagery_s3"] = photo["s3"]
            if photo.get("layer"):
                pins["imagery_layer"] = pins["reference_imagery_layer"] = photo["layer"]
        if newer:
            pins["newer_dsm_s3"] = newer
    return {"region": region, "bbox": bbox, "surveys": rows, "photo": photo, "pins": pins}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("region")
    ap.add_argument("--write", action="store_true", help="write pins/<flat region id>.json (commit it)")
    ap.add_argument("--force", action="store_true", help="replace an existing survey_pins.json")
    a = ap.parse_args(argv)
    result = plan(a.region)
    print(f"{a.region}")
    for row in result["surveys"]:
        print(f"  survey {row['layer']}  {row['title']}: "
              f"point cloud {row['point_cloud'] or 'none public'} ({row['tiles']} tiles), "
              f"S3 surface {'reaches the region' if row['s3'] else 'none reaching the region'}"
              + ("" if row.get("held") is None else f", holds {row['held']:.0%} of its buildings"))
    print(f"  photos: {result['photo']['title'] if result['photo'] else 'no urban survey at 0.1 m or finer covers it'}")
    if not result["pins"]:
        print("  NO SURVEY WITH A PUBLIC POINT CLOUD: the reader would read nothing here; "
              "the region can build from the surface alone, unpinned")
        return 1
    print(json.dumps(result["pins"], indent=1))
    if a.write:
        dst = ROOT / "pins" / (a.region.replace("/", "__") + ".json")   # tracked: every machine builds from the same sources
        dst.parent.mkdir(exist_ok=True)
        if dst.exists() and not a.force:
            print(f"  {dst} exists: not replaced (--force)")
            return 1
        dst.write_text(json.dumps(result["pins"], indent=1) + "\n")
        print(f"  wrote {dst}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
