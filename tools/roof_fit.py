#!/usr/bin/env python3
"""Score every built roof against the LiDAR surface under it.

    python tools/roof_fit.py <region id> [<region id> ...]      # writes data/regions/<r>/roof_fit.json
    python tools/roof_fit.py <region id> --list 40              # the worst 40, for a review set
    python tools/roof_fit.py <region id> --served               # and data/out/<r>/roof_fit.json, for the map

THE RULE. A drawn roof face agrees with the survey when FIT_MIN of the 1 m
surface samples under it lie within FIT_TOL of the face's own plane; a roof
is flagged when more than FLAG_SHARE of its area is on faces that do not, or
is covered by no face at all. These are the 3D view's own numbers
(buildings3d.js FIT: a face that fails is drawn as the raw survey), computed
at build time for every roof instead of in a browser for the roofs in view.

THE MEASUREMENT (3 Dec 2026, in the browser, v95). Buildings with more than a
fifth of the roof failing: 19% of 334 in Island Bay, 25% of 253 in Hillcrest,
9% of 254 in Somerfield, 31% of 54 in Fernhill and Frankton. The owner's own
estimate from looking at the map was one roof in five to ten with bad lines.

THE REASON. Nothing in the build said which roofs were read wrongly: the
deploy gate compares panel counts between versions, and the markup covers 168
roofs in one district. This costs nothing per roof, runs in every region, and
says where to look. It is the agent's measure, not a verdict: a flagged roof
can be right (a curved or cluttered roof fails a plane test) and an unflagged
one wrong (two faces that should be one both fit). It is checked against the
owner's blind review before it decides anything.

ON THE MAP. The flagged roofs of every region are served as
data/roof_fit.json ({building id: [percent off the survey, percent on failing faces]};
src/emit_region.py writes each region's, src/combine_regions.py joins them)
and the building panel says the panel placement on such a roof may not be
accurate. The note is a caution to the reader; it changes no layout.

Heights are read at the LiDAR position: a face is drawn where the photo
shows it, so the building's photo lean (image_shift.json) is taken off
first, as the 3D view does.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIT_TOL_M = 0.3        # buildings3d.js FIT.tol
FIT_MIN = 0.7          # buildings3d.js FIT.min
INSET_M = 0.45         # a roof edge in a 1 m surface is a cliff: samples stay this far in
FLAG_SHARE = 0.2       # this much of the roof failing or uncovered flags the building
MIN_SAMPLES = 3
JUDGED_MIN = 0.5       # a roof is scored when faces holding this much of its drawn area could be judged
PATCH_MARGIN_M = 6.0   # surface read around a footprint: the largest photo lean is under 3 m


class _Surfaces:
    """The 1 m surface under one building, from whichever region's raster holds it.

    A region owns buildings its own dsm_mosaic.tif does not reach (ownership
    is settled between neighbours after the fetch): 98% of Arrowtown hills'
    roofs and 30% of Arrowtown east's and Albert Town's lie outside their
    region's raster (4 Dec 2026). Scored against the region's raster alone,
    such a roof had no face judged and its sliver of uncovered outline made it
    100% off. The region's own raster is tried first, then every other
    region's; a roof none holds is not scored.
    """

    def __init__(self, own):
        from src.region_build import REGIONS_DIR
        self.paths = [Path(own)] + sorted(p for p in REGIONS_DIR.rglob("dsm_mosaic.tif") if p != Path(own))
        self.open = {}

    def _ds(self, path):
        import rasterio
        if path not in self.open:
            try:
                self.open[path] = rasterio.open(path)
            except Exception:
                self.open[path] = None
        return self.open[path]

    def patch(self, bounds):
        """(surface, transform, nodata) around `bounds` (EPSG:2193), or None."""
        from rasterio.windows import Window, from_bounds
        x0, y0, x1, y1 = bounds
        for path in self.paths:
            ds = self._ds(path)
            if ds is None:
                continue
            b = ds.bounds
            if not (b.left <= x0 and x1 <= b.right and b.bottom <= y0 and y1 <= b.top):
                continue
            m = PATCH_MARGIN_M
            win = from_bounds(x0 - m, y0 - m, x1 + m, y1 + m, transform=ds.transform).round_offsets().round_lengths()
            win = win.intersection(Window(0, 0, ds.width, ds.height))
            z = ds.read(1, window=win)
            if ds.nodata is not None and (z == ds.nodata).mean() > 0.5:
                continue                      # inside the raster's box but outside its survey
            return z, ds.window_transform(win), ds.nodata
        return None

    def close(self):
        for ds in self.open.values():
            if ds is not None:
                ds.close()


def face_fit(surface, transform, nodata, geom, plane, shift=(0.0, 0.0)):
    """(share of samples within FIT_TOL of the plane, sample count) for one face.

    `geom` is the face in EPSG:2193 as drawn; `shift` its building's photo
    lean, taken off to read the surface where the LiDAR saw the roof.
    """
    from rasterio.features import geometry_mask
    from rasterio.windows import from_bounds
    from shapely.affinity import translate

    inner = translate(geom, -shift[0], -shift[1]).buffer(-INSET_M)
    if inner.is_empty:
        return None, 0
    win = from_bounds(*inner.bounds, transform=transform).round_offsets().round_lengths()
    # clipped to the raster by hand: a face thinner than a pixel rounds to a
    # zero-height window, which rasterio's intersection refuses
    r0, c0 = max(0, int(win.row_off)), max(0, int(win.col_off))
    r1 = min(surface.shape[0], int(win.row_off + win.height))
    c1 = min(surface.shape[1], int(win.col_off + win.width))
    h, w = r1 - r0, c1 - c0
    if h < 1 or w < 1:
        return None, 0
    z = surface[r0:r0 + h, c0:c0 + w]
    tr = transform * transform.translation(c0, r0)
    inside = geometry_mask([inner.__geo_interface__], out_shape=z.shape, transform=tr, invert=True)
    ok = inside & np.isfinite(z)
    if nodata is not None:
        ok &= z != nodata
    n = int(ok.sum())
    if n < MIN_SAMPLES:
        return None, n
    rows, cols = np.nonzero(ok)
    xs = tr.c + (cols + 0.5) * tr.a + shift[0]        # back in the frame the plane is in
    ys = tr.f + (rows + 0.5) * tr.e + shift[1]
    a, b, c = plane
    resid = z[rows, cols] - (a * xs + b * ys + c)
    resid = resid - np.median(resid)                   # the plane's height is one number, fitted as the 3D view fits it
    return float(np.mean(np.abs(resid) <= FIT_TOL_M)), n


def score_region(region):
    import geopandas as gpd
    import pyproj
    from shapely.affinity import translate
    from shapely.geometry import shape
    from shapely.ops import transform as shp_transform, unary_union
    from src.region_build import area_paths, write_json_atomic

    paths = area_paths(region)
    d = paths["dir"]
    to_nztm = pyproj.Transformer.from_crs(4326, 2193, always_xy=True).transform
    try:
        shifts = json.loads((d / "image_shift.json").read_text())
    except (OSError, ValueError):
        shifts = {}
    faces = {}
    for f in json.loads(paths["panel_layouts"].read_text())["features"]:
        p = f["properties"]
        if p.get("kind") == "facet" and p.get("plane"):
            faces.setdefault(int(p["building_id"]), []).append((shp_transform(to_nztm, shape(f["geometry"])), p["plane"]))
    outlines_path = d / "building_outlines_dedup.geojson"
    if not outlines_path.exists():
        outlines_path = d / "building_outlines.geojson"
    g = gpd.read_file(outlines_path).to_crs(2193)
    idcol = "building_id" if "building_id" in g else "id"
    out, unread = {}, 0
    surfaces = _Surfaces(paths["dsm"])
    for bid, footprint in zip(g[idcol], g.geometry):
        bid = int(bid)
        fs = faces.get(bid)
        if not fs or footprint.area < 30.0:
            continue
        sh = (shifts.get(str(bid)) or [0.0, 0.0])[:2]
        patch = surfaces.patch(footprint.bounds)
        if patch is None:
            unread += 1                       # no region's surface holds this roof
            continue
        surface, tr, nodata = patch
        good = bad = unjudged = 0.0
        fits = []
        for geom, plane in fs:
            geom = geom.buffer(0)
            fit, n = face_fit(surface, tr, nodata, geom, plane, sh)
            if fit is None:
                unjudged += geom.area         # too small to judge either way
                continue
            fits.append(round(fit, 2))
            if fit >= FIT_MIN:
                good += geom.area
            else:
                bad += geom.area
        if good + bad < JUDGED_MIN * (good + bad + unjudged):
            unread += 1
            continue
        # buffer(0): a face ring that touches itself is invalid to the union.
        # The footprint is where the survey saw the roof and the faces are
        # where the photo shows it, so the lean goes onto the footprint first.
        drawn = unary_union([geom.buffer(0) for geom, _ in fs])
        seen = translate(footprint.buffer(0), sh[0], sh[1])
        uncovered = max(0.0, seen.area - drawn.intersection(seen).area)
        total = good + bad + uncovered
        if total <= 0:
            continue
        share = (bad + uncovered) / total
        out[bid] = {"off": round(share, 3), "bad_m2": round(bad, 1), "uncovered_m2": round(uncovered, 1),
                    "faces": len(fs), "fits": fits, "flag": share > FLAG_SHARE}
    surfaces.close()
    record = {"region": region, "rule": f"{FIT_MIN:.0%} of samples within {FIT_TOL_M} m; flagged over {FLAG_SHARE:.0%} of the roof",
              "buildings": len(out), "not_scored": unread, "flagged": sum(1 for v in out.values() if v["flag"]), "roofs": out}
    write_json_atomic(d / "roof_fit.json", record)
    return record


def served(record):
    """What the map carries of one region's record: the flagged roofs only,
    as {building id: [percent of the roof off the survey, percent on faces
    that fail the fit]}. The second number says which fault it is: faces in
    the wrong place, or (the rest) roof with no face drawn over it. In
    Kingston the faces cover a median 69% of each outline and 235 of 270
    flagged roofs have no failing face at all (4 Dec 2026)."""
    roofs = {}
    for b, v in record["roofs"].items():
        if v["flag"]:
            off = v["off"]
            both = v.get("bad_m2", 0.0) + v.get("uncovered_m2", 0.0)
            bad = off * v.get("bad_m2", 0.0) / both if both > 0 else off
            roofs[str(b)] = [int(round(100 * off)), int(round(100 * bad))]
    return {"rule": record["rule"], "buildings": record["buildings"], "roofs": roofs}


def write_served(region, out_dir):
    """Score `region` and write <out_dir>/roof_fit.json. Returns the served doc."""
    doc = served(score_region(region))
    Path(out_dir).mkdir(parents=True, exist_ok=True)
    (Path(out_dir) / "roof_fit.json").write_text(json.dumps(doc, separators=(",", ":")))
    return doc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("regions", nargs="+")
    ap.add_argument("--list", type=int, default=0, help="print the worst N building ids of each region")
    ap.add_argument("--served", action="store_true",
                    help="also write data/out/<region>/roof_fit.json, the file the combine joins for the map")
    a = ap.parse_args(argv)
    for region in a.regions:
        r = score_region(region)
        if a.served:
            from src.region_build import DATA_DIR
            out = DATA_DIR / "out" / region
            if not (out / "summary.json").exists():
                print(f"{region}: not emitted (no {out}/summary.json); nothing served")
            else:
                (out / "roof_fit.json").write_text(json.dumps(served(r), separators=(",", ":")))
        n = max(1, r["buildings"])
        off = np.array([v["off"] for v in r["roofs"].values()]) if r["roofs"] else np.array([0.0])
        print(f"{region}: {r['flagged']:,} of {r['buildings']:,} roofs flagged ({100 * r['flagged'] / n:.0f}%); "
              f"mean share of roof off the survey {100 * off.mean():.0f}%, over half off: {100 * (off > 0.5).mean():.0f}%")
        if a.list:
            worst = sorted(r["roofs"].items(), key=lambda kv: -kv[1]["off"])[:a.list]
            print("  " + " ".join(str(b) for b, _ in worst))
    return 0


if __name__ == "__main__":
    sys.exit(main())
