# How to add a region in a new city

Use this when the region is outside the surveys the map already uses, and
when several regions build at once on clones of the build VM. It is the path
Island Bay (Wellington), Hillcrest (Auckland) and Somerfield (Christchurch)
took on 2 December 2026. For one more locality inside a city already on the
map, [How to build a region](howto-build-a-region.md) is enough.

Every step runs from a local checkout with Google Cloud access, on a pushed
commit. Each step names the check that must pass before the next.

## 1. Find the region and its sources

```sh
.venv/bin/python tools/find_area.py "island bay" --council wellington --details
```

Note the region id, the building count and the survey it names. Then check
three things about that survey, because the automatic choice is the newest
covering survey and that is not always the one to build from:

| Check | Why | Where to look |
| --- | --- | --- |
| Does the LiDAR survey have a public point cloud? | The roof reader reads nothing on a roof without point returns | `https://opentopography.s3.sdsc.edu/pc-bulk?delimiter=/&prefix=NZ` lists the stores; file names carry the map sheet and year |
| Are the photos the urban survey? | For Island Bay the automatic choice was the 0.2 m rural survey, not the 0.075 m urban one | `nz-imagery` on S3, `<region>/<survey>_<year>_<resolution>/rgb/2193/` |
| Can the LINZ key create exports? | `session-check.sh` says. The key in use on 2 Dec 2026 cannot | Without it, rasters come from the open S3 stores (step 2) |

Where the newest survey has no point cloud, build from the newest one that
has, and name the newer surface for the merge in step 5.

## 2. Pin the sources

```sh
.venv/bin/python src/localities.py prepare <region id>
.venv/bin/python tools/plan_sources.py <region id>            # prints the choice and why
.venv/bin/python tools/plan_sources.py <region id> --write
git add pins && git commit        # pins/<flat region id>.json is tracked: every machine reads it
```

Planners can run side by side (`xargs -P 8`); each takes about five minutes.
A region whose line ends "NO SURVEY WITH A PUBLIC POINT CLOUD" is listed with
the share of its buildings each survey holds: under 90% it stays unpinned.

`plan_sources.py` makes the three checks of step 1 from the sources' own
metadata and writes `data/regions/<region id>/survey_pins.json`: the newest
survey with a public point cloud, the newest urban photos at 0.1 m or finer,
their open S3 collections, and a newer survey's surface where there is one.
It reproduced the hand-written pins of Island Bay, Hillcrest and Somerfield.
Read its printed list before `--write`: every survey it considered is there
with what it found. Run it on the build VM, or copy the file there: every
process that resolves the survey reads it (`src/surveys.py`, `region_pins`).

```json
{
 "dsm_layer": 105024,
 "pointcloud_bulk_url": "https://opentopography.s3.sdsc.edu/pc-bulk/NZ19_Wellington",
 "pointcloud_tile_year": "2019",
 "imagery_layer": 124698,
 "reference_imagery_layer": 124698,
 "dsm_s3": "https://nz-elevation.s3-ap-southeast-2.amazonaws.com/wellington/wellington-city_2019-2020/dsm_1m/2193/",
 "imagery_s3": "https://nz-imagery.s3-ap-southeast-2.amazonaws.com/wellington/wellington_2025_0.075m/rgb/2193/",
 "newer_dsm_s3": "https://nz-elevation.s3-ap-southeast-2.amazonaws.com/wellington/wellington-city_2025/dsm_1m/2193/"
}
```

| Key | Meaning |
| --- | --- |
| `dsm_layer` | LINZ layer id of the LiDAR survey to build from. Its tile index and year follow from it |
| `pointcloud_bulk_url`, `pointcloud_tile_year` | The point-cloud store and the year in its file names (`CL2_<sheet>_<year>_<tile>.laz`). The year in the names can differ from the survey's last year: Wellington 2019-2020 is `2019` |
| `imagery_layer`, `reference_imagery_layer` | LINZ layer id of the photos. The same id for both means the photo is not shifted against a second one |
| `dsm_s3`, `imagery_s3` | The same surface and photos as open S3 collection folders, read with no key |
| `newer_dsm_s3` | Optional. A newer survey's surface, for buildings that changed (step 5) |

Check the pins resolve before fetching:

```sh
.venv/bin/python -c "from src.surveys import survey_for; from src.region_build import area_bbox_wgs84 as b; r='<region id>'; s=survey_for(b(r), r); print(s['name'], s['lidar_tile_index_layer'], s['pointcloud_tile_year'], s['imagery_title'])"
```

## 3. Fetch, audit, and read a few roofs

On the build VM, with no build running:

```sh
.venv/bin/python src/fetch_regions.py <region id> <region id> ...
.venv/bin/python tools/audit_region_inputs.py | grep -E "<suburb>|PROBLEM"
```

The fetch must end with every point-cloud tile present, and the audit must
say `ok` for each new region. Then read a handful of roofs with the reader
switches of `tools/reader_build.sh` and `tools/line_reader_faces.py <region
id> --ids <16 ids> --out ~/smoke`: most must be read, none with "too few
returns". A region that fails this is not ready for a clone.

`SOLAR_READ_LEAN=1` (off by default, not yet reviewed) reads each roof with
the lean of its own point faces in the photo. Each such roof is read both
ways (twice the reading time), and the lean is kept only where its reading
holds at least as many returns inside its edge and its faces lie on planes
no less well; otherwise the roof is read as before. Without it a region read
before it was built is read with no photo shift at all, and on a hillside
its roof lines land up to a metre off the surveyed roof (BACKLOG.md, "Roof
lines", 5 Dec 2026).

## 4. Build on clones

```sh
tools/fleet.sh image                       # the VM's disk, inputs included, as the clone image
tools/split_reader.sh launch <tag> "<regions for clone 1>" "<regions for clone 2>" ...
tools/split_reader.sh status <tag>         # clones alive, regions uploaded, regions still owed
```

- Take the image after the fetch: a clone holds only what the image holds.
  Or launch with `SPLIT_FETCH=1` and skip step 3's fetch: each clone fetches
  and audits its own regions and builds those the audit calls ok (the rest
  are named in `<clone>/fetch.out` in the bucket). Not yet run on a clone.
- A clone builds the commit the launch ran from. `SPLIT_COMMIT=<sha>` names
  another pushed commit.
- Clones are spot machines. A stockout moves the start to the next machine
  type and zone (`tools/vm_start.sh`). A clone Google takes back is deleted:
  `status` lists its regions under "launched, no upload yet" with no clone
  alive, and a second `launch` under the same tag finishes them.
- Quotas cap the clones before `data/vm_budget.json` does: each clone is 16
  CPUs and a 600 GB standard disk. With 100 CPUs and 4,096 GB in Sydney, five
  fit beside the build VM; a further `launch` under the same tag with
  `CLONE_MACHINE=n2-standard-16 CLONE_ZONE=australia-southeast2-a` puts one
  in Melbourne (Wellington City, 14 Dec 2026).
- One region builds on one machine. A region larger than a clone can build
  in its 12 hours needs splitting first; there is no tool for that yet.

When `status` shows every region uploaded, on the build VM:

```sh
tools/split_reader.sh collect <tag>
.venv/bin/python src/combine_regions.py
```

`collect` unpacks each region once; running it again after a relaunch
unpacks only the new ones. Before the combine, check each new region's
address search is not empty, and run the step again where it is (it failed
on every clone of the 2 Dec 2026 run, cause not yet known):

```sh
python3 -c "import json,sys; print(len(json.load(open('data/out/<region id>/addresses.json'))))"
.venv/bin/python src/run_stage.py add_addresses <region id> && .venv/bin/python src/run_stage.py emit_region <region id>
```

## 5. Merge a newer survey for changed buildings

After `collect`, before this step, confirm `data/student_faces` holds each
region's readings (`check_region.py` "roofs read"): a relaunched clone's tar
left out the readings it had restored, and they were put back from
`split_<tag>/faces/` in the bucket (five Wellington suburbs). Run the stages
that follow this step one region at a time: run side by side they share
`data/solar_potential.geojson.tmp` and one fails.

Where step 2 named `newer_dsm_s3`:

```sh
.venv/bin/python src/merge_surfaces.py <region id> --dry    # counts only
.venv/bin/python src/merge_surfaces.py <region id>
```

`--gone-only` in place of the full merge records the buildings taken down
since the older survey (they are withheld as demolished) and leaves every
standing building on the older survey. Use it where the before and after
renders of the changed buildings are not clearly better (Cashmere, v99).

A building that changed between the two surveys takes the newer surface, and
the older point cloud over it is withheld from every reader. The region is
then read and built again. The rule, its thresholds and the measured counts
are in the header of `src/merge_surfaces.py`.

## 6. Gate and publish

First the acceptance check, on the build VM, for every new region:

```sh
.venv/bin/python tools/check_region.py <region id> [<region id> ...]
```

It must print "all checks passed" before the combine. Each FAIL names its
fix. One of its checks is the region's `roof_fit.json`: the roofs whose drawn
faces do not match the survey, which the map warns about in the building
panel. The emit step writes it; `tools/roof_fit.py <region id> --served`
writes it again without a re-emit. After publishing, run it again with `--version <N>`: it then also
checks the 3D terrain tiles and the sun file of the published version.

Before the combine that is to be published, every region on disk must be in
the state that is meant to ship. If a test build changed regions that are
live, put them back first (`tools/keep_regions.sh restore <label>`; save them
before any test build with `save`).

**Other work shares the VM's `data/`.** Before the combine, compare the date
of each live region's `data/out/<region>/summary.json` with the live version:
a region emitted since then is another build's, and a plain combine would
publish it (three Cromwell regions and a Cashmere candidate, 15 Dec 2026).
Name the set instead. Make a folder of links, one per region to ship, each to
the `data/out/<region>` (or saved copy) that is meant to go out, and combine
from it into a side folder:

```sh
.venv/bin/python src/combine_regions.py --regions <ids> \
    --out-root ~/wcc/out_v102 --dest ~/wcc/v102/data --frozen-inputs
```

`--frozen-inputs` re-emits nothing and checks every region against the
output contract. Rehearse the combine and the gate this way while the build
is still finishing: for Wellington City the rehearsal found a region the
contract refused and a pull that stopped on the sharded address index (over
150,000 addresses the index is `data/addresses/`, with no `addresses.json`).
The pull through the tunnel stalls on a set this size; copy the side folder
to the private bucket from the VM and down from there
(`CLOUDSDK_STORAGE_SLICED_OBJECT_DOWNLOAD_THRESHOLD=0` on the Mac), then run
`tools/predeploy_check.py` and `tools/publish_served.py <N> --keep 3
--protect <live>`.

Then the [deploy gate and publish](dataset-operations.md#7-publish) as for
any build, and add the new places to `site-config.js`: `towns` for the search
box, and `priceRegionByArea` for the network's price region. Then run
`python src/methodology.py` and commit `methodology.json` with it: the page's
methodology text names every price region, and the tests fail on a stale one
(main, 2 Dec 2026).

Before publishing a new region, two things the build does not yet do for it:

- **3D terrain tiles.** A publish copies them from the version before, so a
  new region has none until they are built: on the build VM,
  `tools/build_terrain_tiles.py <regions> --out ~/terrain_new` and again with
  `--ground --out ~/terrain_ground_new`, then add those tiles to the new
  version's `data/terrain` and `data/terrain_ground` folders in the bucket.
  Do not publish with `--fresh-terrain` from a machine whose `data/terrain`
  is not the whole published set.
  Where the new region touches a published one, name both regions in the
  one run: they share tiles at every zoom, and a tile built from the new
  region alone replaces the neighbour's half (Cashmere beside Somerfield,
  v98). Leave out the run's `meta.json`; the published one covers the set.
- **Distant terrain.** `src/fetch_regions.py` must say it fetched the wide
  DEM around the new regions, and the build log must not say "outside
  dem_wide_mosaic.tif": that line means an open far horizon.

After the site switches, check it live, including the 3D button on one
building: open each new place by `lat`/`lng`,
search for the area and for one street address, and open one building.
