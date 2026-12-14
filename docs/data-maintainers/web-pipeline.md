# Build data

The local **Build data** workspace is one list of areas beside a map. Tick
areas, build them, follow tasks and stage the results without leaving
the list: each row's status updates in place. Advanced, rarely used settings
(the national area catalogue and production readiness) are on
the **⚙ Config** page. A target toggle at the top picks where the work
applies:

| Target | Shows | A build runs | Costs |
| --- | --- | --- | --- |
| **Local** | Prepared and built areas in this checkout, plus its cached datasets | `tools/pipeline.py <region>` on this computer, as the [quickstart](quickstart.md) does | Nothing in the cloud |
| **Developer** | The selected locality set in one immutable developer candidate | `tools/pipeline.py "<regions>" --mode cloud --cloud build` on the shared build VM, assembling and publishing only that selection under your `devel/<alias>/` preview, as the [cloud quickstart](quickstart-cloud.md) does | Google Cloud, shown before you start |
| **Published** | Built areas in the live map data version | `tools/remote_build.sh --regions "<regions>" --publish` on the shared build VM; it publishes only if the [deploy gate](../../tools/predeploy_check.py) passes | Google Cloud, shown before you start |

**Staging** uses the locality tree and map to browse committed submissions in
the private cloud staging bucket. It is not a build target. Entering Staging
automatically refreshes the cloud inventory; listing and retrieval may incur
charges, but no VM is started. Progress is shown while manifests are read.
Expand a locality to choose a submission version. Shared-VM assembly and
production promotion are not yet available from the panel.

The panel never publishes past a failed gate: `--reviewed` is left to the
command line, after someone has rendered and judged the gate's list.
The local panel coordinates cloud jobs and passes estimated survey selections
and point-cloud availability to the shared VM; the regional build runs there.
Restart the panel after updating its local launcher. The VM pulls the configured
Git ref, so code needed on the VM must also be pushed before the build.

The current council/town/locality selection in this page is the input to the
workflow. There is no separate candidate area picker: tick localities in the
tree, select them on the map or use the filters and **Select all matching**.
Every successful Local locality is frozen into an immutable one-locality
**preview candidate** as soon as its regional work succeeds. Open that
candidate to see the locality's heatmap and panel layout in `rooftop-solar.html`
without waiting for other queued areas. A normal locality job does not scan or
combine unrelated directories under `data/out`.

After every selected locality succeeds, the workflow creates an immutable
**combined map** (a selected-set candidate). It combines only that explicit selection; it does
not imply that every other locality in the council was included. Grid-cell
submissions retain their explicit final combine so the cells can become one
complete locality.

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
the rooftop map by default. Follow **Advanced > Tools & docs > Build data
(local server)** in the same tab to open Build data with the server's token. Opening either printed link saves the
token in browser local storage and removes it from the address bar. Other tabs
in the same browser profile and exact origin (host and port) can then open
Build data without the link. A different profile, private session, host or
port needs its own link. Local storage retains the token until it is replaced
or cleared; the server rejects it after a restart. Starting the wrapper again
opens a new link and replaces it; with `--no-open-browser`, open the new printed
link yourself. Open Build data tabs reconnect when the token changes. Selections
stay in place, but an open build plan must be estimated again; it is not
automatically submitted.

Anyone with either printed link, access to that browser storage or scripts
running on the local server's origin can use the panel, including starting
chargeable cloud builds after the panel's approval. Keep the links private and
use a trusted browser profile.

The root rooftop map reads the existing combined local outputs, not the
published data. Normal queue jobs open an immutable locality candidate instead,
so the root map is not their preview target. The launcher warns if its
combined building, cell or layout tiles or heatmap metadata are missing; build
and explicitly combine regions to populate that legacy working map. Build data
lists available local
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

`Ctrl+C` stops the panel. Local running builds are cancelled; accepted Developer
requests stay on the VM and the panel closes only their local observers.
Published builds and staging uploads retain their launcher cancellation rules:
the VM is stopped only if that operation started it.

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
  building state. Several filters must all pass.
- **Sort**: *Geographic (tree)* keeps the hierarchy; the others (last
  completed, last attempt, status, buildings, name) list matching localities
  flat, with their council and town shown beneath.
- **Select all matching** ticks every area that passes the search and filters.
- Ticking a council or town ticks every locality inside it; untick
  individual localities afterwards. A partly ticked parent shows a dash.
- Clicking an area's name zooms the map to it. Clicking an area on the map at
  zoom 10 or closer ticks or unticks it.

Status colours are shared by the list dots, the map fill and the legend:
*Not built*, *Building*, *Built*, *Staged*, *Live* and *Failed*.
Click a legend entry to hide or show areas in that state.
**Building** includes queued work, regional processing and preparation of the
locality preview. **Built** stays green once that preview is ready, even if a
later combined map is still processing or fails. Regional or locality-preview
failures show **Failed**. Older jobs without a recorded locality preview retain
their job failure or fall back to their existing built status after completion.
Locality details and History retain the separate phase results and errors;
older jobs without recorded error details still link to their job log.
The **Building**, **Built** and **Failed** filters follow these same states.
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
- Every whole-locality selection automatically finishes as one immutable
  selected-set candidate when all selected locality tasks succeed. Grid cells
  are build pieces and must be combined into a whole locality first.
- **Push to cloud staging** uploads selected local builds or frozen Developer
  candidate regions after confirmation; see [Cloud staging and local recovery](#cloud-staging-and-local-recovery).
  Every selected region must be eligible.
- **Cancel queued** removes the selection's waiting jobs.
- **Clear** unticks everything.

### Combined maps (selected-set candidates)

The council/town/locality tick-box selection remains the only input to candidate
creation. A successful Local or Developer submission creates a self-contained
candidate for exactly those selected localities; it does not infer that the
selection covers an entire council.

Local candidates are stored under ignored
`data/council_candidates/candidates/<candidate-id>/`. Developer candidates use
the same format on the shared VM. Each candidate contains frozen regional
inputs, the selected-region manifest and staging IDs, combined PMTiles/detail/
address/cell data, selected building markup and both 3D terrain layers, and a
copied frontend with a relative data URL.

Candidate cleanup is not automatic. Candidates include a full preview, so
review its local disk use before retaining many versions.

`complete_selection: true` means every named locality succeeded and verified.
It does not mean every locality belonging to the council was selected. A
failed, cancelled or blocked locality prevents candidate creation.

Local preview and selected-set candidate creation never depend on a
checkout-wide working-map combine. A candidate still rejects incompatible
assumptions within its own explicit selection; no map compatibility or
production gate is bypassed. The working `rooftop-solar.html` at the local
server is not the completion target for queue jobs. Use the pinned locality or
combined map link from Tasks, History or the locality row.

Tasks tracks each locality through regional work and its own frozen preview,
then tracks the whole selection through explicit combine, terrain, verification
and selected-set preview. The 25-region estimate limit is an internal
planning chunk; it does not create unrelated candidates. A Developer selection
persists one task per locality in the isolated shared-VM worktree. The VM owns
the queue and uses the same regional coordinator, source admission and worker
as Local. Tasks shows each area's state and offers per-area cancellation.
An area failure or cancellation does not stop later queued areas, but prevents
that selection's preview. One successful complete selection produces one candidate.
The isolated selection does not run the live
production comparison; it reports `GATE_RESULT=not-run`.

#### Developer queue ownership and recovery

Accepted requests and task state live in `~/solar-developer/data/developer_queue/`
on the single Developer VM, not on the computer displaying the panel.
The service runs one regional worker, then exits after idle time so normal VM
idle shutdown remains effective. Later approved selections can join it while
work runs, provided they use the same pushed code revision and do not overlap
areas already being built or finalized. Changing code requires draining the
queue first. This is not a multi-VM scheduler.

Before using the VM, the launcher fetches and pins the pushed branch revision
and refuses code without the Developer queue entry point. Local uncommitted or
unpushed queue changes cannot be run remotely: commit and push them first.
The VM source must match the pinned revision before submission.

If submission fails before the VM accepts the request, later unstarted areas
are cancelled, not left queued. Their attempt details point to the failed batch
log. Reopening the panel repairs older terminal batch records with stranded
queued areas; the area history also interprets these records consistently.
This does not cancel or retry accepted VM tasks.

Closing the panel or losing its connection does not cancel accepted VM work
or power off that VM. Reopening the same checkout reconnects to its stored
request ID and replays the preview handoff. Reconnect only observes: it never
starts a stopped VM, syncs code, resubmits tasks or grants new spending approval.
The panel marks disconnected results as last-known, not live success or cancellation.
Explicit Cancel sends a durable VM request; a running area stops its process
group before releasing its disk reservation and region lock. Finished areas stay.

A stopped VM or crashed service is different from a disconnected observer.
Pending tasks remain recorded, while interrupted running tasks are not
automatically retried. Before recovery, stop and inspect every recorded consumer.
Escaped process-group descendants cannot be detected. After separately approving
any VM use/start cost, run through an IAP session in `~/solar-developer`:

```bash
.venv/bin/python tools/developer_queue.py recover
bash tools/developer_workspace.sh --serve
```

Recovery refuses live recorded consumers and unsafe region locks. It does not
retry failed/interrupted areas; submit a new, estimated and approved selection
for those. An interrupted preview is uncertain: inspect the request's
`preview.log` and the preview pointer before deciding what to submit next.
Request records and per-area attempt logs are retained; there is no automatic
queue-record cleanup. These paths have offline tests, not a real VM rehearsal.

Local candidates open through an immutable loopback URL:

```text
/council-candidates/<candidate-id>/rooftop-solar.html
```

Developer candidates publish as an immutable run behind the alias's stable
`devel/<alias>/rooftop-solar.html` pointer. Building a candidate does not move
it to private cloud staging, assemble a production release or activate one.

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

The **Existing regional rasters** choice applies at acquisition on either
machine; Local planning also checks the local files. Its default, **Reuse valid caches; rebuild corrupt or
uncovered files**, reuses a DSM whose GeoTIFF can be read, checksums successfully,
and covers every planned footprint, even when it predates the source-provenance
sidecar. A selected imagery source still replaces an unverified old photo. Invalid
or partial files are moved under `previous_rasters/` and rebuilt from approved
native tiles. **Preserve and rebuild** refreshes every selected mapped raster;
**Require verified source provenance** retains the strict blocker. Planning is
read-only: preservation happens only when the admitted job acquires the input.

For Local and Developer builds, each area's **Build imagery** dropdown is single-select and
controls the imagery actually acquired. The first, preselected recommendation
prefers full survey-footprint coverage, then finer ground resolution, then more
recent capture. Alternatives stay in that order. Changing the selection
re-estimates the build; the selected layer, tile-index identity and STAC plan are
pinned through queue admission and fetching. If no survey fully covers the
requested footprints, the best partial survey is selected with a prominent
**PARTIAL IMAGERY** warning; uncovered pixels remain invalid, not invented photos.
Reference imagery associated with the LiDAR survey remains a separate input
unless it is the same layer. If mapped reference tile bounds do not cover every
reference footprint, the local planner omits that reference layer, keeps the
selected build imagery and warns that photo-to-photo alignment and survey-photo
demolition checks will not run. Roof drawings may be offset from the displayed
photo. Tile bounds do not prove valid-pixel coverage, even when they cover every
footprint.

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
Local and Developer estimates prefer the experimental LINZ national DSM
native-tile source for LiDAR areas. Synthetic areas stay synthetic and explicit
raster overrides take precedence. Set `SOLAR_PREFER_NATIONAL_DSM=0` before
starting the panel to retain regional exports by default. Published builds and
the CLI retain their existing defaults.

The Developer estimate pins the same source and footprint plan as Local without
claiming the local cache is present on the VM. The approved plan is transferred
through IAP as a digest-checked file, not embedded in a command line. The VM
computes its own cache policy and disk estimates and admits each area through
the local queue. Source and footprint drift fails the job rather than selecting
a different source. Unresolved areas and unsupported legacy raster inputs block
Developer submission. CLI Developer builds without a panel estimate retain
their existing source-selection path. This handoff has offline tests only; it
has not yet been validated on the VM.

The panel can submit a Local or Developer mapped job using automatic disk estimates.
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
In strict mode DSM mosaics without provenance block the mapped build; move
them aside deliberately before retrying. A mosaic with provenance is verified
against the approved plan.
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
cache-policy JSON file before starting the panel, or write the policy to
`data/raster-cache-policy.json`, which the panel and preview server read by
default when it exists (see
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
  and run sequentially in the Local lane or VM-owned Developer queue. Developer
  tasks retain one enclosing request for selected-set finalization. Each task has independent progress,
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
  Regional outputs, immutable locality previews and selected-set candidates are
  shown separately. Explicit grid combines and legacy jobs retain their combine,
  terrain and validation phase details. Recorded map failures include the
  failing phase, validation locality when applicable, and a bounded command
  output excerpt; the full output remains in the job log.

If map finalisation reports different PV assumptions, update the affected
regions' yields and re-emit them under common assumptions before combining again.
Use a yield-only update only when the stored panel shading remains valid; a
sun-model or calibration change needs a full rebuild. Never edit summaries to
hide the mismatch. Successful regional geometry need not be rerun solely for
an unrelated shared-map failure. This change does not automatically retry old
jobs or create previews for them.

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

- **Production baseline readiness** reads the live site's configuration and
  complete region list, checks local emitted outputs against the local release
  contract, and verifies the integrity and contract of staged copies, including
  imported copies. Neither is proven to match the published version, so areas
  with these inputs are marked unverified. Queued or running local
  builds prevent their mutable outputs from being inspected, but do not prevent
  inspection of frozen staged copies. The check does not
  inspect remote staging or the build VM, assemble a candidate, or block the
  existing production workflow. Missing areas can be selected for replacement;
  optionally select areas with unverified inputs as well. Areas absent from the
  tree or already queued are skipped and reported. Choose Local or Developer
  before building.
  The check warns when the checkout's configuration differs from the live
  GitHub Pages deployment. It retries only on request if the live configuration
  changes while the baseline is read; the result is a snapshot, not a deployment lock.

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

### Cloud staging and local recovery

For Developer, select up to 100 whole regions in the same successful Developer
candidate and choose **Push to cloud staging**. The newest saved matching
candidate among the latest 50 jobs is shown with its ID, snapshot time, verified byte count and private
destination. Older jobs without a snapshot cannot be uploaded from the panel;
build a new candidate. The snapshot can be stale: the VM verifies the
candidate, each frozen copy and the confirmed destination and byte counts again
before upload. The dialog shows a VM estimate using the full spot-VM lifetime
allowance; it is not a spending cap. Type `yes` to approve VM use and select
**Upload** to confirm the storage and transfer charge warning. The upload runs
in the shared cloud queue and does not build, change the preview or publish.
Results and source-manifest hashes are in the job record. This path has offline
tests only; no real VM upload has been verified. Cancelling stops the local
monitor and stops the VM only if the launcher started it. If the VM was already
running, its upload can continue; check the VM and cloud staging before retrying.

Select up to 100 whole local regions whose latest local build succeeded and
which have no queued or running local job covering them or their grid cells.
**Push to cloud staging** checks the emitted files and shows their byte count,
the private bucket destination and a storage/transfer charge warning. Confirm
**Upload** to proceed. No VM is started. The files are rechecked against the
confirmed checksums, copied into temporary local storage, verified, uploaded
create-only and checked remotely before each manifest is written. The temporary
copy needs additional disk space. Changes during copying fail the operation.
Region locks prevent coordinated builds during copying; active uploads also
prevent queueing those regions in this panel.

Tasks and History show this checkout's upload results, not a bucket inventory.
Partial uploads may remain and incur charges. A Local retry creates new
objects; a Developer retry reuses and verifies the candidate's submission IDs.
Cloud cleanup is not implemented. A crash can leave `cloud-upload-*` temporary
directories under `data/pipeline_web/artifact_operations/`; after confirming
the owning operation and process have stopped, remove only the abandoned
directory. Inspect regional and lifecycle lock owners before recovering stale
locks. Uploading does not build, assemble a candidate or publish. Cloud-hosted
candidate assembly and production promotion are not implemented.

An operator can submit frozen staging copies from either machine with
`tools/cloud_staging_cli.py upload <staging-id> [<staging-id> ...]`.
For a Developer candidate the IDs are in its `manifest.json` under
`region_builds`. Alternatively, run `tools/cloud_staging_cli.py
upload-candidate <candidate-id> [--regions <region> ...]` on the machine
holding the candidate and its staged copies. It verifies the complete
candidate and binds each chosen copy to its recorded manifest hash; omit
`--regions` to select the whole candidate (at most 100 regions). Both upload
commands print verified bytes, destination and a cost estimate, then require
`Upload` at a terminal. They do not start the VM; obtain separate VM-cost
approval before using one. Storage continues to incur charges, and the
estimate is not a spending cap.

The upload result records `staging_id` and `source_manifest_sha256`. On another
machine, `tools/cloud_staging_cli.py import <staging-id> <source-manifest-sha256>`
requires `Import` at a terminal and warns about retrieval and transfer charges.
It verifies the committed cloud inventory and original manifest, then places
the immutable copy in local staging without changing its current selection.
Existing submissions without the original manifest embedded cannot be imported;
make a fresh staging copy and submit it. Import supports schema-two staged
copies.

**Staging** automatically reads committed submissions when opened and colours
their localities on the map. Listing and retrieval can incur charges; no VM is
started. Use **Refresh cloud inventory** to see later uploads; a progress bar
shows manifest checks, or waits while the bucket is listed. Expand a locality to select a version
(the latest staged version is selected initially). Its geometry and yield
fingerprints and PV assumptions are compared with this checkout at the stated
time. A differing fingerprint or assumptions is shown as **differs from
checkout**; otherwise freshness is **unknown** because source data is not
rechecked. Missing evidence is unknown, not current. These comparisons do not
prove that a different commit changed the output or that matching inputs are
fresh. Select one or more areas and choose **Review local candidate plan** to
use their chosen versions in the local preview workflow described below.
Areas outside the national
catalogue appear under Other; their map boundaries may be unavailable. Older
submissions without original manifests appear with unknown freshness, but
cannot be selected or imported; upload a fresh staging copy instead. Manifest
metadata is checked, but artifact payloads are not verified until import.
Listing errors are shown; when the inventory is incomplete, absence is
unknown rather than not staged. A failed refresh retains the last results with
a stale warning.

**Config → Mixed-source local candidate** can also import a pinned submission
after a separate Import confirmation. It can capture completed Local areas
selected in the area tree, list frozen copies, and assemble selected copies
using the local-release contract. The list includes older copies and is not
an integrity check; assembly verifies them. An active local release is carried
forward; conflicting ownership, mixed assumptions or invalid inputs block
assembly. Assembly combines the served solar outputs, then adds hand-drawn
markup filtered to the candidate buildings; its image-shift alignment comes
from the checkout and may not match frozen staged outputs. It builds both
terrain layers from the checkout's regional DSMs and wide DEM when available.
Otherwise it reuses a complete local terrain pair with a stale-source warning,
or produces a clearly marked 2D-only candidate if no pair is available.
The rebuilt terrain is not pinned to frozen staged outputs; reused or missing
terrain is also unverified. These conditions are recorded as warnings and can
be accepted at the production gate with a non-empty review reason. Structural
map-contract and production-coverage failures remain blockers.

For a production-coverage local preview, select copies in Config and choose
**Review production plan**. The panel checks coverage against the live
production region list and shows every unverified replacement. Type `Replace`
to assemble the candidate on this machine, open its pinned preview, and run or
recheck the production gate. 3D is enabled only when the terrain pair is
available. Use **Load asset warnings** to see candidate-wide warnings and
locality-specific warnings. Select each flagged locality (or **Select all
flagged localities**), check the separate candidate-wide approval when shown,
and enter a reason before running the gate. The gate records the reviewed
locality IDs, global approval and reason. Structural and coverage failures
still block it. This workflow does not publish.

Under **Config → Experimental local preview from cloud submissions**, select
remote submissions and choose **Review local candidate plan**. Selected submissions replace their matching live regions;
untouched regions are carried forward only when emitted outputs in this
checkout match the published summary exactly. The plan shows a conservative
transfer estimate for downloading the selected submissions; it is not a
spending cap, and retrieval requests, taxes or price changes may add cost. Type
`Import and Replace` to approve the download and listed replacements, then
assemble and gate the local preview candidate. It is not a cloud-hosted
candidate and cannot be promoted through the panel. The same plan can be
opened from ticked localities in the Staging tree. Selecting versions alone
does not create a candidate or publish.

To prepare a candidate covering the current production region list from
already-imported staging copies, run `tools/cloud_release.py assemble
<staging-id> [<staging-id> ...]` on the assembly machine. It refuses missing production
regions and asks for explicit approval to replace every live region: the
existing live dataset does not identify its original regional staging copies.
It rechecks the live baseline and staged hashes before and after assembly.
The result is a frozen local candidate, not a cloud release or a production
promotion. Terrain is built from available checkout DSMs and the wide DEM;
otherwise a local terrain pair is reused with a stale-source warning, or the
candidate is explicitly 2D-only. This assembly does not fetch or refresh LINZ
rasters, and checkout-built terrain is not bound to the frozen staged outputs.
For CLI review, use `tools/cloud_release.py gate <release-id>
--reviewed "<reason>"`, repeat `--reviewed-region <region-id>` for every
flagged locality, and add `--reviewed-global` when candidate-wide warnings are
shown. The command requires complete approval coverage for the flagged scopes.
It still runs the production gate, which can fail on structural or coverage
issues; the review does not override those failures. The gate records candidate
hashes, reviewed scopes and reason, and does not publish.
`tools/cloud_release.py verify-gate <release-id>` rechecks the recorded gate,
candidate hashes, staged inputs and live baseline; it does not approve or
promote a release.
Alternatively, on the assembly machine run `tools/cloud_release.py plan-cloud
--submission <staging-id>:<source-manifest-sha256>` (repeat `--submission` for
up to 100 copies) and save its JSON output. Then run
`tools/cloud_release.py assemble-cloud --plan <plan.json>` with one
`--confirm-replacement <region>` per listed replacement. It requires terminal
`Import` and `Replace` confirmations, verifies each imported copy, and assembles
against matching emitted outputs in that machine's checkout. It does not start
a VM or publish to production; obtain separate VM-cost approval before using
an assembly VM. Partial imports can remain after a failure.

For recovery, use
`tools/regional_staging.py --help` and `tools/local_releases.py --help` with
the original data, staging and release roots. These CLI operations do not
check the web build queue; ensure their regions are idle first. Local cleanup
remains explicit and does not remove cloud objects. Candidates without
verified terrain or markup remain reviewable as local previews; the production
gate requires an explicit reason to accept those warnings, while structural
and coverage failures still block it.

## What a build does

### Map layers

The **Rooftop solar** page link retains the map's current geographic extent,
and its **Build data** link retains the extent in the opposite direction.
The root loopback rooftop page uses the latest combined local `data/` outputs;
it no longer reads the published bucket by default. Queue jobs open immutable
locality candidates instead, so their previews do not depend on that working
map. Developer/Published target links use `?data=published` to retain
configured-deployment access. Immutable local releases keep their pinned
dataset. Grid-cell jobs explicitly combine only their submitted cells.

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
This includes building outlines, raw point cloud, regional DSM, imagery
and the 8 m national DEM. The regional bare-earth DEM is
discovered in survey metadata but is not fetched, so it is not listed. Source
and derived entries are functional layers rather than a
checkbox for every region or run. Cached build-region bounding boxes are distinct
from the locality boundaries in Area status. Council source coverage uses the simplified territorial-authority
crop polygon cached with the export; older exports without that geometry retain
a clearly labelled GeoPackage metadata extent. It is not a display of the
individual cached building features.
The LiDAR colour key distinguishes full cached tiles from packed subsets.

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
precedence; otherwise an existing `data/raster-cache-policy.json` is read, then
`SOLAR_RASTER_CACHE_DIR` overrides the display default.
Both the local panel and preview server use this precedence. The panel's local
national DSM builds use the same location; the preview server only displays it. The
**Native raster cache tiles** layer is on by default and separate from regional DSM, imagery and
terrain mosaics. It shows managed tile header rectangles only; neither
valid-data coverage, content integrity nor source freshness is checked by the
catalogue. Tiles being replaced or needing recovery, and incomplete entries,
are omitted with a warning.

**Imagery** is one selectable layer for imagery and reference photos from any
survey. Its colour key distinguishes selected tiles not shown in the cache
catalogue, selected tiles present locally, other downloaded native tiles,
prepared regional aerial rasters and prepared reference rasters. A selected
downloaded tile appears once; prepared raster extents are separate features,
not native tiles. Preserved `previous_rasters/` and `previous_imagery/` copies
are not shown as current inputs. Native imagery tiles are excluded from the
orange generic native-raster overlay.

The imagery layer is enabled by default when selected or downloaded tiles exist;
prepared rasters alone remain off by default. Use **Query** and click a rectangle
for its attributes, including overlapping features; selected tiles also show
LINZ layer IDs, input roles and areas. These are footprint overlays, not the
downloaded photo pixels. Presence is based on cache headers, not a new
integrity/freshness check or valid-pixel guarantee; absence from the catalogue
does not prove a tile is missing, since busy or incomplete entries are omitted.
Selection reflects the latest estimate on this page, not all queued jobs, and
lasts until another estimate or a page reload. Downloaded tiles are reconstructed
from disk. Local queue transitions refresh the catalogue automatically, as do
running-job polls at roughly 15-second intervals.

On the Local map, zoom to level 9 or closer to automatically inspect national
LINZ DSM tiles intersecting the view, independently of area selection. The
background worker indexes public STAC metadata under ignored
`data/pipeline_web/cache/` and refreshes it after 24 hours or with **Refresh DSM
metadata**. Initial discovery can take time; raster payloads are not downloaded.
Up to 150 intersecting tiles are inspected in batches of eight; zoom in when
the view exceeds that limit. One **National DSM tiles in view** layer uses a
colour key for cached-and-validated, missing and attention states as batches
finish. Select **Query** and click a rectangle for its tile, state and size.
The checkbox hides or shows the whole layer. A failed refresh or inspection is reported, not treated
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
overlays. A successful Developer build captures source metadata and inline
footprints from the VM into a local snapshot, refreshed on job transitions.
Its capture time is shown with the catalogue. It may be stale or incomplete,
and does not verify valid-pixel coverage, integrity or freshness. A failed
capture leaves the previous snapshot in place and warns in the job log.
Viewing the snapshot never starts or connects to the VM. Published source
layers remain unavailable; area listings and preview links remain usable.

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
- Regional-only runs emit independently. After each successful complete
  locality, the panel freezes one candidate for heatmap and panel-layout
  viewing. The panel does not infer a working-map region set from `data/out`.
  A complete selected set is combined later into its own candidate. Grid-cell
  jobs still run their explicit combine phase.
- Duplicate work for one region is locked; a different region may run at the
  same time. Locality preview capture and selected-set finalization remain
  serial within the job lane. The panel also waits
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
  with that link or access to the browser's local-origin storage can start
  builds on this computer, so do not share it. The token remains readable by
  scripts on that origin until replaced or storage is cleared, though it
  stops working when the server restarts.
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
| "Browser storage is unavailable" | Allow browser storage for the local server's origin and reopen its printed link. |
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
