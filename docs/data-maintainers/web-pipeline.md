# Build data

The local **Build data** workspace is one list of areas beside a map. Tick
areas, build them, follow tasks and stage the results without leaving
the list: each row's status updates in place. Advanced, rarely used settings
(the national area catalogue, local staging, local releases and retention) are on
the **⚙ Config** page. A target toggle at the top picks where the work
applies:

| Target | Shows | A build runs | Costs |
| --- | --- | --- | --- |
| **Local** | Prepared and built areas in this checkout, plus its cached datasets | `tools/pipeline.py <region>` on this computer, as the [quickstart](quickstart.md) does | Nothing in the cloud |
| **Developer** | Built areas in developer previews on the shared VM | `tools/pipeline.py "<regions>" --mode cloud --cloud build` on the shared build VM, publishing to your own `devel/<alias>/` preview, as the [cloud quickstart](quickstart-cloud.md) does | Google Cloud, shown before you start |
| **Published** | Built areas in the live map data version | `tools/remote_build.sh --regions "<regions>" --publish` on the shared build VM; it publishes only if the [deploy gate](../../tools/predeploy_check.py) passes | Google Cloud, shown before you start |

The panel never publishes past a failed gate: `--reviewed` is left to the
command line, after someone has rendered and judged the gate's list.

## Start it

Do the [local setup](local-setup.md) first; the panel needs the same Python
environment and LINZ API key. The Developer and Published targets also need
`gcloud` signed in with access to the shared project
([team access](team-access.md)) and the GitHub CLI for your preview alias.

```bash
./solar-map.sh                 # local rooftop map
./solar-map.sh --build-map     # Build data
./solar-map.sh --published     # live site, no local server
```

The wrapper uses the project's `.venv`; `.venv/bin/python tools/pipeline_web.py`
accepts the same options. The local server prints links to both pages and opens
the rooftop map by default. Follow its **Map Builder** link in the same tab to
open Build data with the server's token. The token is removed from the address
bar and kept in that tab's session storage. To open Build data in a separate
tab, use the token-bearing link printed by the server. Anyone with either
printed link can start builds, including chargeable cloud builds after the
panel's approval; keep the links private.

The rooftop map reads combined local outputs, not the published data. The
launcher warns if its combined building, cell or layout tiles or heatmap
metadata are missing;
build and combine regions to populate them. Build data lists available local
source and analysis datasets and reports catalogue warnings in its layer
legend. A cached dataset's presence does not guarantee its coverage or
integrity. External browser libraries and basemaps need network access; the
launcher does not check their availability. Select **Outlines & obstructions**
on the rooftop map to show obstructions.

Options:

| Option | Meaning |
| --- | --- |
| `--rooftop` | Open the local rooftop map (default). |
| `--build-map` | Open the local Build data page. |
| `--published` | Open the live site without starting a local server. |
| `--port N` | Listen on another loopback port (default 8766; the map preview uses 8765). |
| `--python PATH` | Interpreter for pipeline runs (default: the one running the panel). |
| `--no-open-browser` | Print the link without opening it. |
| `--staging-root PATH` | Store staged copies here instead of ignored `data/regional_staging/`. Use an untracked location outside emitted outputs. |
| `--release-root PATH` | Store isolated local candidates, deployment state and purge records here instead of ignored `data/local_releases/`. Must not overlap staging or working outputs. |

`Ctrl+C` stops the panel. Running builds are cancelled first and queued
ones are dropped. Cancelling a cloud build stops the local command; the VM
is stopped only if that build started it.

Closing the browser tab does not stop the panel. If its terminal is still
open, return to it and press `Ctrl+C`. If the terminal is gone, starting a new
panel on the same port fails and names the old one:

```text
Cannot listen on 127.0.0.1:8766 (Address already in use).
An earlier pipeline panel is still running (process 12345).
Stop it with Ctrl+C in its terminal, or from here with:
  kill 12345
```

Run the `kill` command it prints. The panel treats `kill` (SIGTERM) and
`Ctrl+C` (SIGINT) the same way: it cancels running builds and drops queued
ones before exiting, including when it was started in the background. If the
port belongs to another program, the message shows that program's command
instead; check it yourself with:

```sh
lsof -nP -iTCP:8766 -sTCP:LISTEN
ps -p 12345 -o pid=,command=
```

For a panel started with `--port N`, use `N` instead of `8766`. Check that the
listener is gone by repeating the `lsof` command. Do not stop a process just
because it owns the port if its command is unrelated.

## Use it

### Areas

The list is a tree of LINZ building-outline levels: **council** (territorial
authority) › **town or city** › **suburb or locality**. Only areas with
buildings appear; water such as lakes and inland bays is left out. The tree
starts collapsed to councils. Each row is one line: tick box, name, building
count and a status dot; click ▸ to expand a row and see its options, its last
completed build and every earlier attempt (latest first).

- **Search** matches council, town and locality names; several words narrow
  the match (`queenstown fern`).
- **Filters** are fixed choices: *Built OK*, *Failed*, *Queued / running*,
  *Never built*, *Stale* (a rebuild would change some buildings),
  *Built without imagery*, *Built with imagery*, *Built with paid referee* and
  *Built, not staged*. Several filters must all pass.
- **Sort**: *Geographic (tree)* keeps the hierarchy; the others (last
  completed, last attempt, status, buildings, name) list matching localities
  flat, with their council and town shown beneath.
- **Select all matching** ticks every area that passes the search and filters.
- Ticking a council or town ticks every locality inside it; untick
  individual localities afterwards. A partly ticked parent shows a dash.
- Clicking an area's name zooms the map to it. Clicking an area on the map at
  zoom 10 or closer ticks or unticks it.

Status colours are shared by the list dots, the map fill and the legend:
*Not built*, *Queued*, *Running*, *Built*, *Staged*, *Live* and *Failed*.
Click a legend entry to hide or show areas in that state.
Status is per target: Local reads this checkout's runs and staging; Developer and Published read the cloud data catalogue. Local areas
that are not in the national catalogue (for example `pilot`) are listed under
**Other local areas**.

The sticky bar under the list sums the selection (areas, buildings and a
rough compute time from this checkout's measured rate; downloads are extra and
appear in the dataset plan) and offers the actions the selection allows. Click
the selection count to list the selected areas and untick any of them; the list
stays open until you close it.

- **Plan datasets…** opens the real build planner for the selected areas. It resolves
  required inputs automatically, exposes only supported optional choices, and shows
  per-area estimates before submission.
- **Build** queues each selected whole local area immediately with recommended
  defaults. Each job plans its datasets and checks disk when it reaches the
  front of the local lane; source and coverage warnings appear in job details.
  Areas already queued or running in either lane, or being staged locally, are
  skipped and listed. Planning failure affects only that job. Use **Plan
  datasets…** to review or change options before queueing. Grid cells retain
  the build planner. Cloud targets still require explicit acknowledgement of
  the displayed cost.
- **Push to staging** (Local only) copies each selected region's built
  output into a frozen, checksummed [staged copy](#config-page). A region can
  be staged when it is built, its latest local build succeeded and no queued
  or running local job includes it or its grid cells. Other builds may keep
  running. Regions that do not qualify are skipped and the result lists why;
  the button's tooltip gives the same reasons. While a region is being
  staged, it cannot be queued. Grid cells are never staged. Staged regions
  may come from different input settings and code or data versions.
- **Cancel queued** removes the selection's waiting jobs.
- **Clear** unticks everything.

### Dataset plan and build

The build planner estimates every selected area and applies one set of supported
source choices to all of them. Required outlines, elevation and terrain inputs are
resolved automatically rather than offered as mock alternatives. Per area it shows:

- building count
- download size
- time
- disk use
- warnings, such as no LiDAR or a large area
- blockers, such as unavailable LINZ metadata or too little disk

Aerial imagery is included by default and can be unchecked. That skips its
download, alignment, image-based obstruction checks, and paid AI referee;
outlines, elevation and LiDAR remain unchanged. The estimate recalculates
when the imagery or paid-referee choice changes, and the resulting choices
are pinned to the job. The paid AI referee is off by default and is only
available when imagery is included.

The **Existing regional rasters** choice applies a standard evaluation at both
planning and acquisition. Its default, **Reuse valid caches; rebuild corrupt or
uncovered files**, reuses a DSM whose GeoTIFF can be read, checksums successfully,
and covers every planned footprint, even when it predates the source-provenance
sidecar. A selected imagery source still replaces an unverified old photo. Invalid
or partial files are moved under `previous_rasters/` and rebuilt from approved
native tiles. **Preserve and rebuild** refreshes every selected mapped raster;
**Require verified source provenance** retains the strict blocker. Planning is
read-only: preservation happens only when the admitted job acquires the input.

For local builds, each area's **Build imagery** dropdown is single-select and
controls the imagery actually acquired. The first, preselected recommendation
prefers full survey-footprint coverage, then finer ground resolution, then more
recent capture. Alternatives stay in that order. Changing the selection
re-estimates the build; the selected layer, tile-index identity and STAC plan are
pinned through queue admission and fetching. If no survey fully covers the
requested footprints, the best partial survey is selected with a prominent
**PARTIAL IMAGERY** warning; uncovered pixels remain invalid, not invented photos.
Reference imagery associated with the LiDAR survey remains a separate input
unless it is the same layer.

The national imagery survey index (LINZ layer 95677, EPSG:2193) is cached once
at `data/pipeline_web/cache/imagery-surveys.gpkg` and reused without an expiry.
**Refresh imagery index** explicitly replaces it and re-estimates the current
selection. Failed refreshes retain the previous cache but do not enable a stale
build submission. Only surveys with published public RGB EPSG:2193 S3 collections
and tile-index IDs are offered. Each survey's spatial tile index is cached under
`data/sources/linz/imagery_tiles/`; it limits STAC item reads to intersecting tiles.
Index downloads need a LINZ key; the selected public S3 imagery payloads do not.
The native tiles use the same validated shared raster cache as DSM inputs.
Regional imagery is prepared on an aligned 0.1 m EPSG:2193 grid, preserving
alpha masks and valid black pixels; native cache payloads are not resampled.

LINZ elevation and imagery layers are discovered from public layer metadata,
cached under ignored `data/sources/linz/`, and pinned from estimate through
execution. Selection checks layer bounding extents, not actual valid-data
coverage; review the survey before building. Areas with no matching LiDAR
extent use the warned synthetic surface path; they are not blocked by a static
survey list.
Local estimates prefer the experimental LINZ national DSM native-tile source
for LiDAR areas. They plan against the same `data/raster_cache` location used
by the map, unless a cache policy or `SOLAR_RASTER_CACHE_DIR` selects another
directory. Synthetic areas stay synthetic and explicit raster overrides take
precedence. Set `SOLAR_PREFER_NATIONAL_DSM=0` before starting the panel to
retain regional exports by default. Cloud targets and the CLI retain their
existing defaults.

The local panel can submit a mapped job using its automatic disk estimates.
These are **not guaranteed bounds or enforced
limits**; actual usage can be higher and unrelated processes can consume disk.
The panel estimates working space for mapped DSM and 0.1 m RGBA imagery,
scratch, an export allowance per fallback, estimated LiDAR inputs and building
output, and a separate temporary-files allowance equal to scratch. The
allocation formulas are in
[`automatic_raster_estimate`](../../tools/pipeline_webui/estimate.py).
The tile transfer calculation uses published sizes or the cache policy's
unknown-asset allowance. When a national DSM or selected imagery STAC item does
not publish a size, the local estimate sends a `HEAD` request for each selected
tile and uses its `Content-Length` for the reservation and transfer limit.
No tile payload is downloaded during estimation. If the size cannot be
determined, the estimate fails rather than starting an under-reserved transfer.
The advertised size is rechecked when the source metadata is due for refresh;
a change requires a new estimate. Other mapped sources may still use the
unknown-asset allowance. These assumptions can underestimate other
inputs, peak usage or files on other filesystems. **Plan datasets…** displays
allocations and cache budget before submission; default Build plans at launch.
The cooperative reservation checks available space at launch, but does not
allocate or cap it.

Multiple automatically estimated mapped areas can be queued together or added
to a busy local queue. The local build card lets the user select concurrent
workers, defaulting to one. With more than one selected, the areas form one
parallel batch, while duplicate-region work and the final map combine remain
serialised. One worker retains the separate, sequential job behaviour. Each
launch rechecks source metadata and disk admission. An operator-supplied bounds
document still applies to one area per
submission. After a job finishes or is interrupted, the queue releases its reservation and
workspace lock when the recorded process group has stopped. On a subsequent
submission it also recovers a stopped raster job's stale reservation and lock.
Recovery cannot detect descendants that left the recorded process group;
incomplete ownership records, active groups and other recovery errors block
the job instead. See the
[recovery procedure](pipeline-reference.md#experimental-local-queue-admission).
Existing DSM mosaics without provenance
are preserved and block the mapped build; move them aside deliberately before
retrying. A mosaic with provenance is verified against the approved plan.
Indexed imagery has an explicit replacement policy: a different or legacy
regional photo is preserved with its sidecar, when present, under that area's
`previous_rasters/` before the selected tiles are prepared (`previous_imagery/`
in builds before 1 Dec 2026). Matching verified
mosaics are reused. Corrupted manifests, changed output hashes and symlinked
photos block replacement rather than silently discarding data. These preserved
photos are not automatically deleted.
The local queue does not automatically delete cached tiles or partial downloads
when admitting a job; if the configured budget or available disk is insufficient,
admission fails before the build starts.
For an offline-reviewed custom mapping file, set `SOLAR_RASTER_SOURCE_MAPPINGS`
before starting the panel (format and evidence requirements are in the
[pipeline reference](pipeline-reference.md)). Without one, the panel uses
[`tools/national-dsm-mapping.json`](../../tools/national-dsm-mapping.json)
for its default national DSM; a custom mapping without that source blocks the
national build rather than silently switching to exports. Review the
reference-survey and coverage warnings before building. An estimate with mapped inputs
shows a preview of unique required tiles and, when cache policy is configured,
cached and missing counts and known transfer sizes. Unknown sizes for other
sources remain explicit; the configured per-asset amount is a transfer limit,
not a measured size. Expand the native tile list to inspect individual tile identities, cache
states and using areas. Large selections are split into separate estimates, so
the same tile may appear in more than one list. The inventory is a snapshot,
not a reservation. Per-area warnings identify requested footprints not covered by the
planned item bounding boxes; covered bounding boxes do not prove valid-pixel
coverage. National DSM plans also compare the footprints to LINZ's simplified
capture-area boundary and warn where it does not cover them; that boundary
can itself contain nodata. With a cache policy configured, download and disk estimates replace
mapped inputs' export estimates with missing unique tiles, attributed once to
the first area using each tile; unknown sizes use the configured transfer limit.
Other inputs remain area-based estimates. Mapped
jobs use the displayed per-area plan SHA-256; the default DSM processing
choice is 1 m resolution and average resampling.
The displayed STAC check time is used by the local queue to recheck overdue
plans before admission; a changed source requires a new estimate.
Mapped execution is experimental, and output equivalence to existing mosaics
has not been established. Set `SOLAR_PREFER_NATIONAL_DSM=0` and re-estimate to
use the regional path. Metadata discovery can make public STAC requests; the preview
does not download raster payloads.

To use operator-supplied bounds instead of the automatic estimate for one local area:

1. Prepare an absolute-path cache-policy JSON file with explicit `max_bytes`
   and `min_free_bytes`, and choose an absolute path for the per-job bounds
   JSON file. The policy format and required bounds are in the
   [pipeline reference](pipeline-reference.md#experimental-local-queue-admission).
   Size all bounds for the whole job and its filesystems, not just the DSM.
2. Start the panel with `SOLAR_PREFER_NATIONAL_DSM=1`,
   optionally `SOLAR_RASTER_SOURCE_MAPPINGS` pointing to a reviewed mapping,
   `SOLAR_RASTER_CACHE_POLICY` pointing to the policy, and
   `SOLAR_RASTER_JOB_BOUNDS` pointing to the bounds file. The bounds file can
   be written after the estimate; its path must be set before the panel starts.
3. Select **Local**, choose one area and the imagery/referee options, and
   request an estimate. Review its source and coverage warnings. Copy the
   displayed raster plan SHA-256 into `plan_sha256` in the bounds file, along
   with the exact region, checkout path, options, allocation evidence, and
   processing choice for each mapped role. Use absolute paths for the policy
   and allocation directories. The estimate expires; if a new estimate is
   needed, update the digest in the bounds file before submission.
4. Submit that estimate. The queue checks the bounds and plan before starting
   and releases its reservation after the process group stops. A subsequent
   area needs a new estimate and matching bounds. Consult the run report if a
   job fails.

Optionally set `SOLAR_RASTER_CACHE_POLICY` to the path of an experimental
cache-policy JSON file before starting the panel (see
[pipeline reference](pipeline-reference.md)). Local estimates then show a
point-in-time cache inventory: logical bytes leased, currently eligible for
cleanup, or unmanaged/awaiting recovery. This inventory is not a reservation.

For Developer and Published the estimate also shows the Google Cloud
cost (see [Cloud builds](#cloud-builds)). Cloud totals sum the separate jobs'
VM/startup/storage allowances rather than assuming a single combined run.
The queue button is enabled after checking the cost-acknowledgment box.
Reviewed local plans queue directly from **Add to queue**. Paid options, such as the
AI referee, start unticked every time the dialog opens, whatever was chosen
before; the estimate shows their upper cost when ticked.

Building counts and outline extents are calculated in one worker process per
estimate batch. Prepared areas and per-region estimate caches are reused without
outline queries. Unprepared localities use the council GeoPackage under
`data/sources/linz/layer-101290/` when it exists; otherwise the first lookup
creates that one council export rather than issuing a separate WFS outline query
for every locality. The shared process and council file are then reused for the
rest of the batch, while exact outline bounds are retained for raster planning.
A council export failure still falls back to the locality WFS query. Selectable
locality boundaries use their local map-cache copy, and native raster STAC
documents are cached under `data/pipeline_web/cache/raster-metadata/`. The
national DSM asset inventory is reused from `national_dsm_tiles.json` as well.

The estimate checks more than buildings: imagery survey selection, raster
capture metadata, individual tile sizes and cache state. The UI's planning
message reports those phases instead of attributing the whole wait to a
building count.

### Grid cells

Grid cells are a build option, not a list level. Use them for a quick
developer check of a small area, or for a locality too large to build on one
computer in reasonable time. In the build dialog (Local only), **Split each
locality into grid cells** offers *Off* (default), *Auto* or a fixed 2×2
to 10×10 grid. *Auto* splits only localities over 12,000 buildings, into
N×N cells with N = ceil(√(buildings / 12,000)), clamped to 2–10, so each cell
holds roughly 12,000 buildings or fewer. Cells with no buildings are dropped.
The cells then appear as a fourth level under their locality, and stay there
until the locality is built whole.

When every estimated cell has built, the locality row offers **Combine**.
That queues an ordinary whole-locality build. It reuses the downloaded
sources but reruns geometry and yields. Once it succeeds, the cells are
hidden again. Cells are never staged or published.

Each locality boundary is the LINZ suburb/locality polygon, not a council
boundary. The grid divides its bounding box and clips each cell to the
polygon. It needs no additional API key or dataset.

The estimate reports the selected building count, the sum of disjoint
buffered acquisition footprints, download estimate, runtime, disk estimate
and warnings. These are planning estimates, not limits. A partial-area build
runs locally only; it cannot start a Developer or Published build. Each
selected cell is estimated and built as its own work area and queue job.
The estimate lists each cell separately and totals their costs/resources;
shared source caches may reduce actual downloads on later jobs.

Buildings are selected as whole LINZ building-outline features. For each
outline, the pipeline finds its representative point in EPSG:2193 and assigns
it to the lexically lowest selected-area ID whose polygon covers that point.
Only buildings owned by a selected grid cell are included; boundaries never
clip buildings and ties cannot duplicate them. This is a stable rule for an
identical parent, grid size and selection.

Each selected cell has a deterministic selection ID below its parent:
`data/regions/<parent>/grid-<16-hex-id>/`. Its `selection.json`
records the parent, selected IDs, boundary dataset/version and geometry,
ownership rule, building IDs and acquisition footprints. Pipeline artefacts
are written below that selection directory, and emitted artefacts below the
matching `data/out/` directory; the parent locality's files are not changed.
Each run emits only its own cell. The job coordinator then combines the
submission's emitted cells with the other complete emitted regions into the
shared local map without rerunning geometry or yields. Cancelling that final
job also cancels its combine. Partial outputs remain partial, not complete
parent coverage.
Selections are excluded from normal complete-area listings and are never
published as complete coverage.

### Queue and jobs

The **Tasks** and **History** panels sit over the map.

- **Tasks**: each build lane's running and waiting jobs, titled by locality rather
  than job ID. Submitting two regions creates two jobs; submitting two grid
  cells creates two jobs, rather than one grouped selection. Jobs from a
  submission are added together in order (grid cells in row/column ID order)
  and run sequentially within their lane. Each job has independent progress,
  logs and cancellation; failure of one does not prevent the next from running.
  Existing multi-area job history remains readable. Each job is one line —
  its areas, a short summary (*42% · 25 min left*, *Queued #2 · ≈ 12 min*),
  download size, status and **Remove**/**Cancel** — and clicking the line expands it,
  like a region row. Expanded jobs also show approved building, download and disk
  estimates once available. Default local jobs plan at launch; cancellation
  while planning takes effect when the current metadata calculation returns,
  before a build starts. Expanded jobs stay open across refreshes. Expanded
  running jobs show the current stage and area, approximate progress,
  elapsed time, estimated remaining time and the age of the last log/status
  activity. Waiting jobs show their lane position, wait reason and estimated
  runtime, not a moving bar or a promised start time. **Remove** drops a
  waiting job; **Cancel** stops a running one. Click an area's title on a queue or completed-job card
  to zoom to its boundary and highlight it briefly; multi-area jobs show each
  area as a separate link. If a grid-selection boundary is not available yet,
  the map shows its parent locality. Expanding an area's row also shows its
  attempts, with links to their job details. Use **Details / log** to open a
  completed job's report and log view. Completed jobs are shown only in
  **History** so each job appears in one stage at a time. Local and remote
  staging pushes appear separately from the build lanes: they are operations,
  not jobs waiting in those lanes. Staging shows **idle** when no push is
  running. Starting a push opens Tasks and its staging card; progress then
  appears there rather than in the selection bar. Local staging reports copied and verified
  areas; remote staging reports artifacts uploaded or checked for the current
  area and phase. A phase bar can reach its end before the whole push finishes.
  Preparation and local verification without counts are indeterminate.
- **History**: completed builds and staging pushes, newest first. Like the build
  queue, each job is
  one line (areas, duration, finish time, target if not local, and status);
  select it to expand, then **Details / log** for per-area status, report
  links and the live log. **Cancel** stops a running build; finished areas
  are kept.

Task cards refresh every five seconds. Build cards use the same progress calculation
as job details. Completed and deliberately skipped stages advance progress,
weighted by historical stage durations when available; interrupted, failed
and unrun stages do not count as complete. Percentages can remain still
during a long stage and are approximate, not elapsed-time animations.
Only a successful job reaches 100%, after final combining or publishing.
Preparation and cloud builds without measured stage telemetry show an
indeterminate indicator instead of an invented percentage. Cloud stage
details are not currently streamed from the VM.

An exhausted runtime estimate reads **Taking longer than estimated**, not
zero seconds remaining. **Last activity** measures log/status writes, not a
worker heartbeat; a quiet stage is not necessarily stuck. If updates fail,
the last known cards remain visible with a disconnected warning; progress
bars are hidden until updates reconnect so stale work does not appear live.

Estimates are planning assumptions, not limits; actual time and download can
be higher. The time per building comes from the median of this checkout's
last ten finished runs, or the defaults in
[`estimate_defaults.json`](../../tools/pipeline_webui/estimate_defaults.json),
which record where each figure was measured. An estimate expires after 30
minutes; a build can only start from the estimate that was shown.

### Config page

**⚙ Config** holds settings that are rarely needed.

- **Production baseline readiness** reads the complete region list from the
  production data URL configured in this checkout, then checks current local
  staged copies and local emitted outputs against the local release contract.
  Staged copies are checksum-verified; neither kind is proven to match the
  published version and both are marked unverified. Queued or running local
  builds prevent their mutable outputs from being inspected. The check does not
  inspect remote staging or the build VM, assemble a candidate, or block the
  existing production workflow. A missing area can be selected in the area
  tree for a grouped build estimate; areas absent from the tree or already
  queued are skipped and reported. Choose Local or Developer before building.
  The configured checkout may not match the live GitHub Pages deployment.

- **National area catalogue**: the council › town › locality list, building
  counts, areas and simplified boundaries come from LINZ and are cached under
  ignored `data/pipeline_web/cache/` (`national_catalog.json` and
  `national_localities.geojson`). The list opens from that cache. **Refresh
  from LINZ** rebuilds it in the background, in about a minute and a half;
  do this when LINZ publishes new outlines or locality boundaries. The same
  build runs from the command line:

  ```sh
  .venv/bin/python -m tools.pipeline_webui.national_catalog
  ```

  The authenticated API is `GET /api/catalog`, `GET /api/catalog/geometry`,
  `POST /api/catalog/refresh` (poll it with `GET`) and
  `GET /api/catalog/status` for per-area status on the selected target.

- **Local staging**: the area list is where areas are selected and acted on.
  **Push to local staging** adds each eligible built area to the current set or
  replaces that area's current pointer with a new frozen copy. Other staged
  areas stay in the set. The atomic
  `data/regional_staging/current.json` maps each region to its current immutable
  `data/regional_staging/<staging-id>/artifacts/` copy. Staging is local,
  regardless of the target toggle; it does not rebuild, upload, approve,
  deploy or change the current map. The copy is checked against the source
  inventory before and after copying, so a rebuild that changes the output
  mid-copy fails rather than mixing builds. Manifests preserve emitted
  summaries and leave missing provenance unknown. A local staging batch accepts
  up to 100 areas.

  Config shows only the current copy per area, grouped under expandable
  councils. **Verify current copy** checks the full inventory, sizes and
  SHA-256 checksums, including unexpected files. Listing is not verification or
  quality approval. Frozen copies contain no raw sources or shared release
  assets and are not standalone deployable maps. Older immutable copies remain
  available for candidates that pin them and are removed only by explicit local
  retention cleanup. Failed or interrupted copies stay under
  `.incomplete-<staging-id>/`; they never become current. A region being staged
  holds a lock under `data/regional_staging/.locks/`; after a crash, check its
  `owner.json` process ID before removing a stale lock.

  **Push to remote staging** uploads the selected areas' current local staged
  versions to the private bucket configured by
  `CLOUD_SHARED_BUILD.artifact_staging_bucket` (default
  `gs://solar-potential-map-data`), under
  `pipeline-staging/submissions/<staging-id>/`. It requires `gcloud` access.
  One final Upload/Cancel dialog shows the verified total bytes in GB, the
  private destination and the selected areas; it warns that transfer and
  ongoing storage may incur charges. It does not show a cost estimate or ask
  for typed `yes`; select up to 100 areas per upload. The server rechecks that
  each selected immutable ID is still
  current before uploading. It creates objects without overwriting, checks the
  remote inventory, sizes, SHA-256 metadata and server-computed MD5, and writes
  the submission manifest last. The artifact lifecycle lock prevents local
  cleanup during transfer. Failed partial transfers are not complete; retrying
  the same staging ID reuses matching objects. Gcloud runs per object, so a
  large number of objects can take minutes.

  Tasks shows live upload and verification counts; History shows success,
  failure and interruption. Both reconnect after reload. Staging records are
  the latest 50 finished local and remote pushes recorded by this checkout under
  `data/pipeline_web/artifact_operations/`, not a bucket inventory. History
  shows up to 50 recent builds and pushes combined. Resolve a
  failure, then select the current area again and upload. Local retention does
  not set cloud expiry or delete cloud objects; cloud cleanup is not
  implemented. Remote staging does not assemble, approve, activate, switch a
  production pointer or publish to the served tiles bucket. A future A/B
  staging-to-production pointer switch is not implemented. The public
  developer-preview bucket is not used.

  The same operations are available on the command line:

  ```sh
  .venv/bin/python tools/regional_staging.py stage pilot
  .venv/bin/python tools/regional_staging.py list
  .venv/bin/python tools/regional_staging.py verify <staging-id>
  ```

  `--staging-root PATH` selects custom storage. The command line does not
  check the build queue; run it only when that region is not being built.
  Existing emitted data is sufficient; no LINZ or cloud credentials, source
  acquisition or workspace build lock are needed.

- **Local releases**: this is a filesystem-only publication rehearsal. It
  never uploads, starts a VM, switches the published site's configuration or
  changes the working map under `data/`, regardless of the target toggle.
  Keep using the separate Developer/Published build workflow for cloud work.

    1. **Create local candidate** uses all current staged versions. Grid
      selections cannot replace a complete region.
    2. Choose **Create local candidate**. All other active regions are carried
     forward. Creation copies regional inputs and the frontend, validates the
     frozen region contract, and assembles shared map assets using
     `combine_regions.py --frozen-inputs --skip-markup-lines`. It does not fetch
     sources, re-emit mutable regions or rerun geometry/yields. Tile joining,
     checksum verification, shared cells and seasonal-curve assembly still use
     CPU and additional disk.
  3. Open **Preview candidate**. This immutable release URL remains pinned
     even if another release becomes active. **Verify release** checks the full
     site and regional inventories. Compare candidate previews with the active
     map; integrity verification does not establish roof/model quality.
  4. Choose **Compare with local deployment**. Green/pass means recorded and
     compatible, amber/warning means changed, red/fail means a coverage
     regression, and grey/unknown means metadata is missing. Increases are not
     assumed to be quality improvements. Different regional source datasets are
     allowed; source and boundary metadata is compared when present, never
     invented for older outputs. Unknown/new fields are preserved in summaries.
     Automatic review requires explicit `coverage.complete: true`; false is a
     failure, while absent/unrecognized completeness metadata is unknown.
     The current shared assumptions document requires equal PV assumptions
     across regions; incompatible contracts, partial regions and overlapping
     building ownership are blocked, not review overrides.
    5. Under **Local retention and cleanup**, review the populated defaults:
      30 days for rollback, candidates and unused staged copies, 7 days for
      incomplete copies and 3 days' grace. Change and save them if needed. No
      cleanup runs automatically; marking and permanent deletion remain explicit.
  6. Choose **Approve and activate locally**. An all-pass comparison is approved
     by the automatic policy. Warnings, regressions or unknowns require the
     recorded **Manual review reason**. The optional **Approve candidate**
     button records a review without activating. Both records bind the exact
     candidate manifest, comparison-policy version and baseline generation.
     Integrity failures cannot be overridden.
  7. Open **Open local deployed map**. `/local-deploy/` resolves once to an
     immutable release URL; reload that entry URL to follow a later activation.
     A single atomic state replacement switches the complete site, rather than
     copying files over a live deployment. Stale candidates cannot overwrite a
     newer deployment: refresh and create a new candidate, which preserves
     unrelated regional updates.
  8. **Roll back local deployment** verifies and switches to the one previous
     release inside its configured window. Repeated rollbacks do not extend
     that window. Existing browser tabs remain pinned to their original release.

  Candidates live in `data/local_releases/releases/<release-id>/`. Their manifest
  records regional staging IDs/checksums, emitted summaries, output contract,
  copied frontend hashes and assembly-source hashes. Assembly uses the current
  checkout's producer; hashes describe it, but do not archive its dependencies
  or make missing source datasets reproducible. Staged copies can be
  verified independently; a release also keeps its own regional copies.
  Local releases omit shared terrain/terrain-ground tiles and hand-drawn markup
  overlays: 3D is explicitly disabled, with no fallback to working/cloud data.
  Basemap imagery and frontend CDNs still require network access.

  **Preview cleanup / mark eligible** lists unprotected expired releases,
  unused staged copies and abandoned incomplete copies, and starts their
  configured grace period. It deletes nothing. After the grace period, tick
  the permanent-deletion confirmation and choose **Delete eligible artifacts
  after grace**. Eligibility/references are checked again under a process lock.
  Active and unexpired rollback releases are protected; retained candidates
  protect their regional staging IDs. Only managed child directories
  are removed. Lightweight purge metadata remains under `purged/`; raw source
  caches and tracked curated assets are outside this cleanup. No scheduled
  cleanup runs, and changing policy resets existing grace marks.

  Release operations share the persistent artifact-operation status and
  refresh/reconnect behavior. Failed assembly stays `.incomplete-<release-id>/`;
  its error names `assembly.log`, and **Read assembly log** shows its last 64 KiB
  in the panel. It is never activated. After a crash, inspect
  owner PIDs in `data/.artifact-lifecycle-lock`, the release root's
  `.lifecycle-lock` and any workspace lock before removing only a demonstrably
  stale lock. Managed stage/release/cleanup writers serialize across
  processes; keep uncoordinated external artifact edits idle.

  CLI equivalents (use `--generation` from `list`; IDs below are placeholders):

  ```sh
  .venv/bin/python tools/local_releases.py list
  .venv/bin/python tools/local_releases.py create <staging-id> --generation 0
  .venv/bin/python tools/local_releases.py verify <release-id>
  .venv/bin/python tools/local_releases.py compare <release-id>
  .venv/bin/python tools/local_releases.py policy --policy-json '{"rollback_hours":24,"candidate_hours":72,"staging_hours":72,"incomplete_hours":24,"grace_hours":24}'
  .venv/bin/python tools/local_releases.py publish <release-id> --generation 0 --reason "Inspected candidate against working output"
  .venv/bin/python tools/local_releases.py rollback --generation 1
  .venv/bin/python tools/local_releases.py cleanup
  .venv/bin/python tools/local_releases.py cleanup --apply
  ```

  The example windows are illustrative, not defaults. `approve` and `activate`
  are separate CLI/API actions when review and switching need separate steps.
  Pass matching `--data`, `--staging-root` and `--release-root`
  when using custom stores. The same data root must coordinate all writers.
  The authenticated API uses `GET /api/releases` and background
  `POST /api/releases/{create,verify,compare,approve,activate,publish,rollback,policy,cleanup}`.
  Poll the returned `/api/operations/<operation-id>` for the result.
  Local approvals are rehearsal records, not independent-user authorization
  or a production review service.


## What a build does

### Map layers

The **Rooftop solar** page link retains the map's current geographic extent,
and its **Build data** link retains the extent in the opposite direction.
The root loopback rooftop page uses the latest combined local `data/` outputs;
it no longer reads the published bucket by default. Developer/Published target
links use `?data=published` to retain configured-deployment access. Immutable
local releases keep their pinned dataset. Every successful local queue job
runs a coordinator-owned combine over all complete emitted regions plus that
submission's grid-cell outputs, so adding one area does not replace the other
areas in the current map contract.

**Map layers & status**, below the navigation controls, combines the area-status
legend and map controls. The area-status checkbox hides or shows the map's
localities; its coloured entries filter individual states in both the map and
the list. **Partial-build grid cells** shows cells for a split locality while
it is being built; they disappear after the whole locality is built.
Expand the source and derived dataset sections to inspect caches and outputs.
Source entries put selected and downloaded tiles first, then council and
regional inputs, with the shared national terrain DEM last. Solar analysis
layers are on **Rooftop solar**, not this page.
Basemap selection switches between the existing Esri/LINZ aerial combination
and OpenStreetMap without resetting overlays.

For **Local**, the dataset catalogue checks actual files in the checkout,
including shared cached sources and available intermediate outputs. The source
inventory remains complete when a cache is empty: unavailable categories are
listed as disabled entries with Details explaining why they may be absent.
This includes building outlines, raw point cloud, regional DSM, aerial and
reference imagery, and the 8 m national DEM. The regional bare-earth DEM is
discovered in survey metadata but is not fetched, so it is not listed. Source
and derived entries are functional layers rather than a
checkbox for every region or run. Build-region extents, council source
coverage, LiDAR, DSM, aerial imagery,
reference imagery and the 8 m national DEM have separate source entries when
available. Council source coverage uses the simplified territorial-authority
crop polygon cached with the export; older exports without that geometry retain
a clearly labelled GeoPackage metadata extent. It is not a display of the
individual cached building features.

Build data lists source layers that can be acquired or prepared through its own
workflow. Separate council building-outline display caches are not listed; the
underlying council GeoPackages remain the source and calculation cache.

Asset extents are still rectangles because they describe tile or file headers,
not feature coverage. A cached extent is drawn as a faint fill with a dashed
boundary; it is not a claim that every pixel contains usable data. Missing
requested LiDAR tiles are not shown as cached. Layer data is loaded on demand
when enabled.
The experimental native raster cache defaults to `data/raster_cache`. If
`SOLAR_RASTER_CACHE_POLICY` is set, its resolved cache directory takes
precedence; otherwise `SOLAR_RASTER_CACHE_DIR` overrides the display default.
Both the local panel and preview server use this precedence. The panel's local
national DSM builds use the same location; the preview server only displays it. The
**Native raster cache tiles** layer is on by default and separate from regional DSM, imagery and
terrain mosaics. It shows managed tile header rectangles only; neither
valid-data coverage, content integrity nor source freshness is checked by the
catalogue. Tiles being replaced or needing recovery, and incomplete entries,
are omitted with a warning.

Imagery has its own pink overlays in **Map layers & status → Source datasets**:

- **Selected imagery: awaiting download** (light pink) shows imagery and
  reference tiles pinned to the latest build estimate in this page.
- **Selected imagery: downloaded locally** (bright pink) shows selected tiles
  also present in the local cache catalogue.
- **Imagery tiles: downloaded locally** (dark pink) shows all managed public
  LINZ RGB imagery tiles found in the native cache, including earlier builds.
  These tiles are excluded from the orange generic native-raster overlay.
- **Aerial imagery rasters** uses dark pink for prepared regional photo
  extents; preserved `previous_imagery/` copies are not shown as current inputs.

The tile overlays are enabled by default when data exists. Use **Query** and
click a rectangle for tile/collection identity; selected tiles also show LINZ
layer IDs, input roles and areas. These are footprint overlays, not a display of
the downloaded photo pixels. Downloaded status is header-based presence, not a
new integrity/freshness check or valid-pixel guarantee. The selected overlay
lasts until another estimate or a page reload; the downloaded overlay is
reconstructed from disk and survives reloads. Local queue transitions refresh
the catalogue automatically, as do running-job polls at roughly 15-second
intervals, so newly downloaded tiles appear without a manual metadata refresh.

On the Local map, zoom to level 9 or closer to automatically inspect national
LINZ DSM tiles intersecting the view, independently of area selection. The
background worker indexes public STAC metadata under ignored
`data/pipeline_web/cache/` and refreshes it after 24 hours or with **Refresh DSM
metadata**. Initial discovery can take time; raster payloads are not downloaded.
Up to 150 intersecting tiles are inspected in batches of eight; zoom in when
the view exceeds that limit. The map shows separate cached-and-validated,
missing and attention layers as batches finish. Select **Query** for a layer
and click a rectangle for its tile, state and size. Layer checkboxes remain
available to hide them. A failed refresh or inspection is reported, not treated
as an empty map.

The national DSM viewport is not a list of tiles required by the selected
areas and may differ from the build's pinned source. Rectangles are not proof
of valid-pixel coverage; cache states are snapshots, not reservations. The
separate header-only cache layer indicates presence, not validation.

Prepared/built region and locality-selection boundaries are separate **Build
areas** overlays. Their status colours are not evidence that all sources were
downloaded. **Refresh**, area-status refreshes and completed jobs refresh
the catalogue; existing dataset visibility is retained where the dataset
still exists.

**Developer** and **Published** never inherit this computer's cached-source
overlays. Until remote source catalogues are supplied, the legend explicitly
reports that those dataset layers are unavailable; their existing area listings
and preview links remain usable.

Jobs run in two lanes: the **local** lane on this computer and the **cloud**
lane on the shared VM. A submitted job waits behind other jobs in its lane;
within a selected parallel local batch, the job's areas use the manually
chosen worker count. The lanes are independent, so a local build and a cloud
build can run together.

Local builds:

- The web selector defaults to one worker. With two or more selected, different
  areas run as `tools/pipeline.py <region> --regional-only` tasks in parallel.
  The worker count is not a hardware recommendation. The paid referee flag
  follows your choice.
- A failed area does not stop the rest of the batch.
- Regional-only runs emit independently. The panel serially runs
  `src/combine_regions.py` once over every region with
  `data/out/<region>/summary.json`. That puts all built areas back on one
  map; the terrain tiles stay the last region's.
- Duplicate work for one region is locked; a different region may run at the
  same time. Shared combine and validation remain serial. The panel also waits
  for legacy command-line checkout locks at `data/pipeline-workspace.lock`.
- Stopped queue-owned region locks are checked against both their worker PID
  and process group. The Build data health check and the next conflicting job
  remove the lock only after all recorded consumers have stopped; live,
  incomplete or reservation-backed owners that cannot be verified remain
  blocked for inspection.
- If the panel is stopped mid-build, that job shows as `interrupted` next time.
  A locality or grid cell is treated as incomplete until it is resubmitted and
  finishes successfully; a killed attempt is never accepted as partial
  completion.

## Cloud builds

- **Cost.** The estimate shows an upper Google Cloud cost in NZD, its
  basis and the VM. VM hours are the estimated build time × 1.5, between 8
  and 40 (the spot VM stops itself 40 hours after starting). Unit prices
  come from `config.CLOUD_SHARED_BUILD`. The figure is an estimate, not a
  spending cap; actual charges can be higher. Starting needs the unchecked
  cost-acknowledgment box to be selected, and the server checks that the start
  request carries the same cost the estimate showed.
- **Code.** The VM builds `main` as pushed to GitHub, not uncommitted or
  unpushed changes in this checkout. If the VM is already building, its
  code sync refuses and the job stops before building anything.
- **Publish blockers.** `remote_build.sh --publish` commits and pushes
  `site-config.js` on `main` from this checkout. A Published estimate is
  blocked, and the start is checked again, unless this checkout is on
  `main`, `site-config.js` has no local changes, and there are no unpushed
  commits.
- **Results.** A developer job links its preview. A published job shows the
  gate result and, when it passed, the published data version.

Each area's run directory is `data/pipeline_runs/<run-id>/`, the same as a
command-line run. It holds `report.md`, `run.log` and `status.json` (see
[Pipeline reference](pipeline-reference.md)). The panel keeps its own
records under `data/pipeline_web/`, which is ignored by Git:

- `jobs/<id>/job.json` and `stdout.log`
- `estimates/`
- `cache/` (LINZ locality polygons for 7 days, and building counts)

The run directory also holds `acquisition_timings.json`. Each dataset record
has its source/layer, UTC start, outcome, numeric elapsed seconds, and elapsed
`hh:mm:ss`; transfer seconds and `hh:mm:ss` are separate where measurable.
Each record is one dataset acquisition attempt, so a failed attempt and a
later retry remain separately visible.
Total acquisition time includes export queue/polling, transfer and local
preparation; transfer time measures byte-transfer work only, not waiting or
mosaicking. Where export polling or local preparation takes at least a minute,
the log also gives a compact `export_wait` or `local_prepare` phase. Multipart
exports and LiDAR tiles are summarized per dataset. The shared 8 m terrain DEM
keeps disjoint selection footprints, each with the normal 30 km terrain
buffer, rather than downloading the enclosing rectangle.
Unavailable and failed acquisitions are recorded too; failure records contain
the exception type, not a potentially sensitive URL or error message. Grid
outline preparation happens during Estimate, before the pipeline run, and its
timing is stored in
`data/regions/<parent>/grid-<16-hex-id>/acquisition_timings.json`.

## Security

- The panel listens on `127.0.0.1` only and answers only a localhost
  `Host` header. It never serves dotfiles such as `.env`.
- Every API call needs the per-launch token in the printed link. Anyone
  with that link can start builds on this computer, so do not share it.
- Build requests must come from the panel's own page as JSON.
- The LINZ key stays on the server. Locality requests go through it, and
  errors name only the failure type.
- Anyone with the link can also start paid builds on the shared VM; each
  still needs the cost-acknowledgment checkbox against the shown estimate.

The panel is not a hosted service; it runs on your computer with your
`gcloud` credentials.

## Troubleshooting

| Symptom | Fix |
| --- | --- |
| "Read-only: the panel server is not running" | Start `tools/pipeline_web.py` and open the link it prints. |
| "Cannot listen on 127.0.0.1:8766 (Address already in use)" | If the message names an earlier pipeline panel, run the `kill <pid>` it prints ([Start it](#start-it)). If another program holds the port, start the panel with `--port N` or `--port 0`. |
| "This link's token is out of date" | The panel was restarted; open the new link. |
| "No LINZ API key found" | Set `LINZ_API_KEY` as in [local setup](local-setup.md). |
| "Could not load grid" | Check the LINZ locality and API key, then retry. |
| "No LINZ building outlines were found in the selected grid cells" | Some grid cells contain no mapped buildings; select cells that cover buildings. |
| "zoom in" when choosing areas | The view is wider than 1°; zoom in. |
| "a CLI build is running in this checkout" | Wait for it, or stop it and see [Local task queue](pipeline-reference.md#local-task-queue) before removing a stale lock. |
| An area failed | Open its report from the Jobs section and follow [Troubleshooting](troubleshooting.md). |
| macOS "Python quit unexpectedly" after Estimate | The panel process loaded PROJ before starting a child process; on macOS, PROJ's SQLite fork handler can crash that child. Stop an older panel and restart it on current code to clear the loaded library state. Area calculations and local layer-catalogue generation run in a separate process (`tools/pipeline_webui/geo_worker.py`). |
| VM status `UNKNOWN` | The message shows gcloud's error; usually `gcloud auth login` or missing access to the project ([team access](team-access.md)). |
| "cannot publish: … unpushed commit(s)" | Push or reset those commits, then estimate again. |
| A cloud job stopped at the code sync | The VM was busy with another build; wait for it, then start again. |
