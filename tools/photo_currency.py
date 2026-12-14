#!/usr/bin/env python3
"""Regions built from an older photo than LINZ now publishes.

WHAT GOES WRONG. A region's roofs are read from one aerial photo, fetched
when the region was first built, and nothing looked again. Cromwell was
built on 29 Sep 2026 from Otago 0.1m Urban (Oct 2023 - Feb 2024); LINZ has
since published Otago 0.15m (Oct 2025 - Jun 2026), which is what the map's
background shows. In an 800 m block around 94 Barry Ave the newer photo
holds 153 buildings with no LINZ outline against 86 in the older one, so the
map drew old roofs, and no roofs, over streets of new houses (14 Dec 2026).

THE RULE. A region is behind when a LINZ photo that
  * is fine enough to read roofs from (MAX_GSD_M or finer),
  * covers the region (COVER_MIN of its box, from the survey's tile index),
  * was finished at least MIN_GAIN_DAYS after the region's own photo was,
exists. The region's own photo is in data/photo_sources.json, written by
whatever swaps a region's photo (`--record`). A region with no record is
reported as unknown, never as current.

    python tools/photo_currency.py                 # table, most behind first
    python tools/photo_currency.py --report FILE   # the same as markdown
    python tools/photo_currency.py --record cromwell_east otago/otago_2025-2026_0.15m

Exit 1 when a served region is behind or unknown, 0 otherwise. Reads only
LINZ's open store (no key) and tracked files, so it runs in a workflow
(.github/workflows/photo-currency.yml, weekly): a finding opens one issue
labelled photo-currency, a clean run closes it.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

STORE = "https://nz-imagery.s3.ap-southeast-2.amazonaws.com/"
SOURCES = ROOT / "data" / "photo_sources.json"
# The building finder and the photo roof reader work at 0.25 m
# (tools/train_footprints.py RES_M_DEFAULT); a 0.3 m photo is coarser than
# that, so it cannot replace a finer one.
MAX_GSD_M = 0.2
# Share of the region's box the newer survey's tiles must cover: a survey
# that clips a corner of the box is not a replacement for the whole region.
COVER_MIN = 0.9
# Two captures of the same summer are one photo for this purpose.
MIN_GAIN_DAYS = 180
# No survey before this year can be newer than any region's photo.
FIRST_YEAR = 2021


def _get(url: str):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def gsd_m(path: str) -> float | None:
    """Ground sample distance from a collection path: 'otago/otago_2025_0.2m' -> 0.2."""
    m = re.search(r"_(\d+(?:\.\d+)?)m(?:/|$)", path)
    return float(m.group(1)) if m else None


def last_year(path: str) -> int:
    years = [int(y) for y in re.findall(r"(?<!\d)(?:19|20)\d\d(?!\d)", path.split("/")[-1])]
    return max(years, default=0)


def _day(text: str) -> dt.date:
    return dt.datetime.fromisoformat(text.replace("Z", "+00:00")).date()


def candidates(get=_get) -> list[dict]:
    """Every colour photo survey in LINZ's store fine and recent enough to matter."""
    hrefs = [l["href"].removeprefix("./") for l in get(STORE + "catalog.json")["links"]
             if l.get("rel") == "child"]
    want = []
    for h in hrefs:
        m = re.fullmatch(r"(.+)/rgb/2193/collection\.json", h)
        if not m:
            continue
        g = gsd_m(m.group(1))
        if g is None or g > MAX_GSD_M or last_year(m.group(1)) < FIRST_YEAR:
            continue
        want.append(m.group(1))

    def one(path):
        c = get(f"{STORE}{path}/rgb/2193/collection.json")
        start, end = c["extent"]["temporal"]["interval"][0]
        return {"path": path, "title": c.get("title", path), "gsd_m": gsd_m(path),
                "from": str(_day(start)), "to": str(_day(end or start)),
                "bbox": c["extent"]["spatial"]["bbox"][0],
                "draft": "draft" in c.get("title", "").casefold()}
    with ThreadPoolExecutor(16) as ex:
        return list(ex.map(one, want))


def _intersects(a, b) -> bool:
    return not (a[2] < b[0] or a[0] > b[2] or a[3] < b[1] or a[1] > b[3])


def coverage(tile_boxes, bbox) -> float:
    """Share of `bbox` under the union of `tile_boxes` (all lon/lat boxes)."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    region = box(*bbox)
    touching = [box(*t) for t in tile_boxes if _intersects(t, bbox)]
    if not touching:
        return 0.0
    return float(unary_union(touching).intersection(region).area / region.area)


def _tile_boxes(path: str):
    from src import s3_rasters
    return [bb for bb, _ in s3_rasters.tile_index(f"{STORE}{path}/rgb/2193/").values()]


def assess(regions: dict, sources: dict, surveys: list[dict], tile_boxes=_tile_boxes) -> list[dict]:
    """One row per region: its photo, the newest usable one, and the gap."""
    rows = []
    for name, bbox in regions.items():
        mine = sources.get(name)
        row = {"region": name, "built_from": mine and mine["collection"],
               "built_to": mine and mine["to"], "newest": None, "newest_to": None,
               "newest_title": None, "draft": False, "days_behind": None,
               "state": "unknown" if not mine else "current"}
        newer = [s for s in surveys
                 if not (mine and (s["path"] == mine["collection"]
                                   or (_day(s["to"]) - _day(mine["to"])).days < MIN_GAIN_DAYS))
                 and _intersects(s["bbox"], bbox)]
        newer.sort(key=lambda s: s["to"], reverse=True)
        covering = []
        for s in newer:
            # only surveys within one season of the newest covering one compete
            if covering and (_day(covering[0]["to"]) - _day(s["to"])).days >= MIN_GAIN_DAYS:
                break
            if coverage(tile_boxes(s["path"]), bbox) >= COVER_MIN:
                covering.append(s)
        # the newest wins; of two from the same season, the finer
        best = min(covering, key=lambda s: s["gsd_m"]) if covering else None
        if best:
            row.update(newest=best["path"], newest_to=best["to"], newest_title=best["title"],
                       draft=best["draft"])
            if mine:
                row.update(days_behind=(_day(best["to"]) - _day(mine["to"])).days, state="behind")
        rows.append(row)
    order = {"behind": 0, "unknown": 1, "current": 2}
    rows.sort(key=lambda r: (order[r["state"]], -(r["days_behind"] or 0), r["region"]))
    return rows


def markdown(rows: list[dict]) -> str:
    bad = [r for r in rows if r["state"] != "current"]
    out = [f"{len(bad)} of {len(rows)} served regions are not on LINZ's newest usable photo.", ""]
    if bad:
        out += ["| Region | Built from (finished) | Newest usable photo (finished) | Behind |",
                "| --- | --- | --- | --- |"]
        for r in bad:
            built = f"{r['built_from']} ({r['built_to']})" if r["built_from"] else "not recorded"
            new = (f"{r['newest']} ({r['newest_to']}{', draft' if r['draft'] else ''})"
                   if r["newest"] else "none found")
            behind = f"{round(r['days_behind'] / 30.4)} months" if r["days_behind"] else "unknown"
            out.append(f"| {r['region']} | {built} | {new} | {behind} |")
        out += ["", "Refresh a region: fetch the newer photo, run "
                "`tools/detect_new_buildings.py <region> --apply`, rebuild it, then "
                "`tools/photo_currency.py --record <region> <collection>`."]
    return "\n".join(out) + "\n"


def served_regions() -> dict:
    import config
    return {k: v for k, v in config.REGIONS.items() if k not in config.SERVED_EXCLUDE}


def record(region: str, collection: str, get=_get, path: Path = SOURCES) -> dict:
    """Write down that `region` is now built from `collection`."""
    collection = collection.strip("/").removesuffix("/rgb/2193")
    c = get(f"{STORE}{collection}/rgb/2193/collection.json")
    start, end = c["extent"]["temporal"]["interval"][0]
    sources = json.loads(path.read_text()) if path.exists() else {}
    sources[region] = {"collection": collection, "title": c.get("title", collection),
                       "from": str(_day(start)), "to": str(_day(end or start))}
    path.write_text(json.dumps(dict(sorted(sources.items())), indent=1) + "\n")
    return sources[region]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report", help="write the markdown table here")
    ap.add_argument("--json", help="write every row here")
    ap.add_argument("--record", nargs=2, metavar=("REGION", "COLLECTION"), action="append",
                    help="note the photo a region is now built from, then exit")
    a = ap.parse_args(argv)
    if a.record:
        for region, collection in a.record:
            print(region, record(region, collection))
        return 0
    sources = json.loads(SOURCES.read_text()) if SOURCES.exists() else {}
    rows = assess(served_regions(), sources, candidates())
    text = markdown(rows)
    print(text)
    if a.report:
        Path(a.report).write_text(text)
    if a.json:
        Path(a.json).write_text(json.dumps(rows, indent=1))
    return 1 if any(r["state"] != "current" for r in rows) else 0


if __name__ == "__main__":
    sys.exit(main())
