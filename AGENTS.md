# Agent instructions for nz-solar-potential

Verified facts and rules for AI-assisted work on this repo. Code wins where
it disagrees with this file. Update this file in the same change that alters
a fact, rule or workflow.

## Keeping this file

- Keep here: verified decisions, limits, data facts, contracts, workflows,
  open questions. Not secrets, personal data, logs, chat, or walkthroughs
  that live in [docs/](docs).
- State the fact and where it lives. Replace old statements; don't append.
- No attribution ("X said", chat quotes, dates of conversations).

## Architecture

A Python geospatial pipeline (LINZ outlines, LiDAR, imagery → per-building
solar estimates and panel layouts) and a static MapLibre map. Module
boundaries: [docs/developers/architecture.md](docs/developers/architecture.md).
Entry points, delegation, machine boundaries and run ownership:
[docs/developers/tooling-execution.md](docs/developers/tooling-execution.md).
`tools/pipeline.py` is not yet a common front door for all operations:
local pipeline, district and worker builds maintain separate stage
sequences. Document current behaviour separately from the consolidation target.
Doc map: [docs/index.md](docs/index.md).
Write for the persona named there. Keep each procedure or detailed
explanation in one primary guide and link from summaries; repeat safety
warnings where a reader is about to act.
Keep Markdown guides in persona subdirectories matching the index, with
point-in-time notes under `docs/ai-agents/archive/`. When code is removed,
remove its obsolete documentation and diagram paths in the same change;
consolidate redundant explanations rather than preserving them as history.
The STAC source-selection adapter, planner, leased raster cache, local mosaic
preparation, disk forecast and cooperative reservations
(`src/raster_acquisition_plan.py`, `src/raster_cache.py`,
`src/raster_source_selection.py`, `src/raster_prepare.py`, `src/raster_disk_plan.py`,
`src/raster_reservations.py`, `src/raster_provenance.py`) are experimental.
Live regional fetching can use mapped cache tiles only with an approved plan
and an active, bound local queue reservation. Local web jobs default to the
national DSM mapping and use automatic disk estimates, not guaranteed bounds;
the CLI retains its operator-bounded opt-in. Queue jobs release reservations
and workspace locks after their recorded process group stops; a subsequent
submission or Build data health check recovers stopped plain and reservation-backed
region locks automatically. Detached
descendants are not detectable. Automatically estimated mapped web jobs can be
queued in batches and run sequentially, with per-job admission at launch;
operator-supplied bounds remain specific to one area per submission. Local web estimates
snapshot source selections in the geospatial worker; local web jobs pass those
snapshots to the fetcher for source and footprint revalidation. See
[pipeline reference](docs/data-maintainers/pipeline-reference.md).
When national DSM STAC items omit `file:size`, local web estimates obtain
selected tile sizes by HTTP `HEAD`; missing or invalid lengths block estimation.
Due metadata rechecks repeat the size lookup (`src/raster_freshness.py`).
The local dataset catalogue shows native cache tile header rectangles by default from
the configured cache policy (`SOLAR_RASTER_CACHE_POLICY`, else an existing
`data/raster-cache-policy.json`), then `SOLAR_RASTER_CACHE_DIR`, or by default
`data/raster_cache`. Its header-only display does not verify freshness or
integrity (`src/map_layer_catalog.py`). At zoom 9 or closer, the local panel
automatically inspects national DSM tiles in the map viewport, in batches of
eight and at most 150 per view, using a local metadata index refreshed after
24 hours or on request (`tools/pipeline_webui/geo_worker.py`). Neither display verifies
valid-pixel coverage, reserves tiles, enables cache acquisition or changes the
build's pinned sources.

## Build and test

Setup: [docs/data-maintainers/local-setup.md](docs/data-maintainers/local-setup.md).

- `bash src/run_dev_loop.sh pilot`: quick pilot-region check.
- `bash src/run_district_build.sh`: district build. Incremental by default;
  `--force` rebuilds everything; `--yield-only` only when each panel's
  stored `shading_factor` stays valid (a change to the system derate or the
  panel constants). A sun-model or calibration change alters the beam share
  baked into `shading_factor`, so it needs a full rebuild.
- `tools/pipeline.py [region]` (also run by `quickstart.sh`): builds one
  region, then emits and combines the map data under `data/`, replacing the
  current map data. `--workers` manually selects local queue concurrency
  (default 1); batch workers run `--regional-only` so final combine and
  validation stay serialised. Logs: `data/pipeline_runs/<run-id>/run.log` and
  `report.md`. Local by default. `--mode cloud` builds in an isolated
  worktree on the shared VM, then publishes a public developer preview after the user
  approves the cost; defaults in `config.CLOUD_SHARED_BUILD`, preview owner
  from the GitHub SSH identity (GitHub CLI fallback).
  `--mode cloud --profile <name>` uses a per-developer VM; `--cloud` runs a
  VM lifecycle action. See [docs/data-maintainers/quickstart-cloud.md](docs/data-maintainers/quickstart-cloud.md).
- `tools/pipeline_serve.py`: local preview server with PMTiles byte ranges.
- `solar-map.sh` wraps `tools/pipeline_web.py`: opens the local rooftop map
  by default (`--rooftop`), Build data with `--build-map`, or the live site
  without a server with `--published`. The local server prints both
  token-bearing links; either root page stores the token in browser local
  storage for tabs on the same origin. Scripts on that origin can read it.
  A restart invalidates the old token; opening the new link updates open tabs.
  It warns when combined map tiles or heatmap metadata are missing.
  The local web panel (#12) has a Local / Developer /
  Published target toggle plus a separate Staging workspace: choose LINZ
  localities, estimate (cloud targets add
  an NZD cost, not a spending cap), typed `yes`, queued builds in a local lane
  and a cloud lane (shared VM), live log, cancel. Developer runs
  `tools/pipeline.py --mode cloud --cloud build` (preview under `devel/<alias>/`);
  the local launcher forwards the estimated survey pins and point-cloud choice
  to the shared VM build.
  Published runs `tools/remote_build.sh --publish`, which publishes only when the
  deploy gate passes; the panel never passes `--reviewed`. Published is blocked
  unless the checkout is on a clean, pushed `main`. Loopback with a per-launch
  token; records under `data/pipeline_web/`. The server process never loads
  PROJ (pyproj, rasterio, fiona, GDAL, geopandas): once PROJ has opened
  `proj.db`, every later fork from the threaded server segfaults in the child on
  macOS ("Python quit unexpectedly"). Area calculations and local layer-catalogue
  generation run in `tools/pipeline_webui/geo_worker.py`; a test in
  `tests/test_pipeline_web_data.py` checks this.
  Package `tools/pipeline_webui/`; page `build-maps.html` (titled **Build data**).
  The page is one tick-box tree, council › town › locality (LINZ
  `territorial_authority`, locality `major_name`, `suburb_locality`), whose
  rows show each area's state in place for the selected target; status
  colours the map. Search, fixed filters and sorts are pure logic in
  `pipeline_tree.js` (`tests/test_pipeline_tree.js`); a sticky selection bar
  offers Build…, Push to cloud staging, Cancel queued and Clear; **Tasks** and
  **History** sit over the map. Catalogue refresh and readiness are on the
  **⚙ Config** view. The tree comes
  from a prebuilt national catalogue
  (`python -m tools.pipeline_webui.national_catalog`, about 80 s, 3,227
  localities with buildings; water types dropped) cached in ignored
  `data/pipeline_web/cache/`; per-area status joins runs, jobs,
  staging and selections in `tools/pipeline_webui/region_status.py`
  (`/api/catalog*`, `tests/test_pipeline_web_catalog.py`). The former
  `data-explorer.html` URL redirects to this page. See
  [docs/data-maintainers/web-pipeline.md](docs/data-maintainers/web-pipeline.md).
  Staging automatically refreshes its cloud inventory on entry and shows
  progress; listing and retrieval may incur charges but do not start a VM.
  The tree and map show committed remote submissions, including older entries
  without original manifests which cannot be selected or imported. A locality's
  details select one version; manifest metadata does not verify its payload. The inventory compares
  recorded geometry/yield fingerprints and PV assumptions to this checkout;
  source freshness remains unknown. The tree selection can open the same local
  overlay-candidate plan as Config. That workflow imports submissions and carries forward matching
  emitted outputs from this checkout; it creates a local preview only and does
  not provide shared-VM assembly or production promotion. Before import, the
  reviewed plan shows a conservative transfer estimate (not a spending cap) and
  requires `Import and Replace` confirmation.
- Developer Layers shows an advisory, timestamped source-footprint snapshot
  captured at the end of a successful Developer build and transferred in the
  job log (`tools/pipeline_webui/remote_source_catalog.py`). It may be stale or
  incomplete, and viewing it never starts or contacts the VM. Published source
  layers remain unavailable. This has not been validated on a real cloud build.
- Build data's Developer estimates use the same source planning as Local without
  inspecting the local cache. The approved per-area plans cross IAP as a
  digest-checked file; the Developer VM computes its own disk estimates and
  cache policy before queue admission (`tools/developer_build.py`). Unsupported
  or unresolved sources block submission. Existing-raster policy and imagery
  choice follow the estimate. The CLI without a panel plan retains its existing
  source path. The handoff has offline tests only, not a real VM build.
- A successful whole-locality Build data selection automatically creates one
  immutable selected-set candidate (`tools/council_candidates.py`) after every
  selected locality succeeds. The existing council/town/locality tree is the
  workflow input; candidates are selection-complete, not council-complete.
  Local candidates freeze into ignored `data/council_candidates/`, combine a
  standalone map with selected markup and both terrain layers, and open through
  `/council-candidates/<id>/rooftop-solar.html`. Each successful complete Local
  locality first receives its own immutable candidate preview; a normal locality
  job does not scan or combine unrelated `data/out` regions. A later complete
  selection can create one explicit selected-set candidate from those localities.
  Grid-cell batches combine only their submitted cells.
  Developer selections persist
  one task per area in the single VM's `data/developer_queue/`, using the shared
  regional coordinator and worker (`tools/developer_queue.py`,
  `tools/pipeline_queue.py`). The panel observes digest-bound snapshots and can
  cancel an area independently; failures do not stop other queued areas.
  Same-revision selections can join the running queue without a code checkout.
  `tools/sync_vm.sh` holds the Developer workspace lock during source sync and
  refuses an active queue even with its legacy `--force` option.
  Closing the panel leaves accepted work running; reopening observes the original
  request without VM startup, code sync or resubmission. Only a complete successful
  selection finalizes the shared candidate contract and alias preview.
  The service uses one regional worker and exits when idle. VM interruption needs
  explicit recovery after consumers stop; uncertain preview outcomes are not retried.
  This has offline tests only; multi-VM scheduling is not implemented.
  Candidate creation does not itself push to private
  cloud staging or publish production; there is no automatic candidate cleanup.
- **Push to cloud staging** submits selected completed local build outputs through
  `tools/cloud_staging.py` to the private bucket in
  `config.CLOUD_SHARED_BUILD["artifact_staging_bucket"]`, under the immutable
  `pipeline-staging/submissions/<staging-id>/` prefix. Upload confirmation
  shows verified bytes, destination and a charge warning. The server rechecks
  the confirmed inventory, captures checksummed temporary copies with regional
  locks, uploads create-only, verifies remote size/SHA metadata and server MD5,
  and writes manifests last. A retry creates new objects; incomplete cloud
  objects can incur charges. No cloud cleanup is implemented. Task history is
  not a bucket inventory. `tools/cloud_staging_cli.py` can manually upload
  immutable staging IDs on either machine and import a pinned submission on
  another machine without changing its current selection. The CLI asks for
  explicit terminal confirmation; it never starts a VM. Older cloud submissions
  without the original source manifest cannot be imported. Build data Config
  imports pinned cloud submissions after confirmation, captures selected local
  areas and assembles local mixed-source candidates from frozen copies. Its
  cloud inventory lists committed manifests and checks their metadata;
  original source identity and artifact payloads are verified only where available
  and during import respectively.
  The panel can also plan, assemble and preview a production-coverage
  candidate on this machine after explicit confirmation of unverified
  replacements; its production gate presents locality-specific warnings with
  per-locality approvals and candidate-wide warnings separately. All flagged
  scopes need an explicit reason; structural contract and coverage failures
  remain blockers. It cannot promote. `tools/cloud_release.py
  assemble-cloud` imports pinned cloud copies after terminal confirmation.
  For Developer, it selects up to 100 regions from the newest matching saved
  candidate snapshot. The user approves the full spot-VM lifetime cost estimate
  with typed `yes` and separately confirms Upload; the cloud lane serialises the
  operation. The VM rechecks the candidate, frozen copies and confirmed
  destination before upload. Cancelling may leave an upload running on an
  already-running VM. This path has offline tests only; cloud candidate
  promotion is not implemented. See the web-pipeline guide for recovery.
- The local staging and release interfaces remain available through
  `tools/regional_staging.py` and `tools/local_releases.py`, preserving existing
  files. Local releases assemble verified complete staged regions into ignored
  `data/local_releases/` (`--release-root`).
  Unchanged active regions are carried forward. The frozen-input combine mode
  validates the region contract without re-emitting mutable inputs; geometry and
  yields are not rerun. Candidates pin copied frontend/data and record source
  hashes. Comparison/review binds the manifest and active generation; activation
  atomically replaces local state. Automatic approval requires all-pass metrics;
  warnings/unknowns require a recorded manual reason. Grid selections, overlapping
  building ownership, mixed assumptions and incompatible contracts are blocked.
  Candidate assembly builds terrain from available checkout regional DSMs and
  the wide DEM, then falls back to a complete local terrain pair with a stale
  warning, then a 2D-only candidate; it does not fetch or refresh LINZ rasters.
  Checkout-built terrain is not pinned to frozen staged outputs, so it remains
  unverified. Markup is regenerated from repository labels using checkout image
  shifts, which may not match the frozen outputs. Build data presents
  locality-specific warnings for bulk approval and candidate-wide warnings
  separately; every flagged scope needs a recorded reason. Structural contract
  and coverage failures remain blockers. Local previews can still be assembled
  when these assets are incomplete.
  Default retention in `tools/local_releases.py` is 720 hours for rollback,
  candidates and unused staging, 168 hours for incomplete copies and 72 hours
  for cleanup grace. Current staging copies are protected. Rollback protects
  one previous release for the configured window. Cleanup requires
  configured lifetimes, a mark/grace phase and explicit apply; no scheduled purge
  or cloud action occurs. Capture/stage/release/cleanup share the process lock
  `data/.artifact-lifecycle-lock`. See the web-pipeline guide for recovery and CLI.
- Config's **Production baseline readiness** reads the deployed site's
  region list, reports when the checkout differs and checks local emitted artifacts
  and staged-copy integrity (`tools/pipeline_webui/region_status.py`). Neither
  is verified against production. The check does not inspect the VM or remote
  staging, and does not gate the existing publish path. Missing tree areas and,
  optionally, areas with unverified inputs can be selected for replacement builds.
- `tools/cloud_staging_cli.py upload-candidate` verifies a Developer candidate
  and uploads its pinned staging copies after a terminal confirmation, without
  starting a VM. `tools/cloud_release.py` assembles an offline, 3D-disabled
  candidate from imported copies only after all live regions are present and
  their unverified replacements are explicitly approved. Its `gate` action
  compares that exact candidate with live and rechecks the baseline and
  checksums; neither action publishes production.
- The web queue and job details share stage-weighted progress
  (`tools/pipeline_webui/jobs.py`, `pipeline_progress.js`). Only success
  reaches 100%; cloud runs without stage telemetry remain indeterminate.
  Polling is every five seconds. Tasks shows active and waiting builds in
  separate lanes and staging pushes separately, with an idle
  staging heading; starting a push opens its task card.
  History combines terminal builds and pushes newest first. Staging bars
  measure areas or artifacts within the current phase, not whole-task progress.
  Disconnected views retain last-known cards with a warning instead of
  displaying stale progress as live.
  Failed batches cancel unstarted child runs; startup repairs older terminal
  records with active child states. Interrupted accepted Developer requests
  retain VM task states for reconnect. Developer launches fetch and pin pushed
  code before VM use, require the queue entry point and verify the VM source
  revision before submitting (`tools/remote_build.sh`).
  Local area status separates locality readiness from enclosing-selection
  finalisation (`region_status.py`, `pipeline_tree.js`): Building covers queued
  work through locality-preview preparation; Built stays green once the preview
  succeeds; regional or preview failure shows Failed. A later combined-map
  failure does not downgrade a ready locality. Selected-set candidates are
  labelled Combined map in the UI. History and details show combine, terrain,
  validation and candidate outcomes; new map errors retain a bounded command
  excerpt and the full job log (`jobs.py`, `pipeline_progress.js`).
- The web pipeline's build dialog can split localities into a bounding-box
  grid (Off by default; Auto splits only localities over 12,000 buildings into
  N = ceil(sqrt(buildings/12,000)) per side, clamped 2-10; or fixed 2x2-10x10),
  local target only. Cells show as a fourth tree level until a whole-locality
  build (**Combine**, offered once every estimated cell has built) succeeds;
  cells are never staged. Web submissions enqueue one
  independently cancellable job per selected region or cell, sequentially in
  its target lane (`JobManager.start_batch`). Cells are materialised separately
  while retaining the whole grid for stable building ownership. Cloud estimates
  sum per-job allowances. Multi-area local submissions with one selected worker
  remain FIFO; selecting more workers groups the areas into one parallel batch
  and combines/validates existing emitted outputs once at the end.
  Grid selection uses the LINZ locality boundary and needs no additional API
  key or downloaded dataset. Selections have nested identities and outputs;
  acquisition timings are per-run in `data/pipeline_runs/` (outline preparation
  is recorded under the selection area). See
  [web pipeline guide](docs/data-maintainers/web-pipeline.md#use-it).
- The Local **Build** action queues whole areas immediately with defaults,
  skipping areas already queued or running in either lane and locally staged
  areas in progress. Each job plans sources and checks disk at launch; a
  planning failure is isolated, and warnings are shown in job details.
  Cancellation during a metadata calculation takes effect after it returns.
  Grid and explicitly reviewed builds still use the planner
  (`tools/pipeline_webui/jobs.py`, `tools/pipeline_webui/server.py`).
- Local pipeline execution uses `src/local_queue.py` and
  `tools/pipeline_queue.py`: loopback coordinator, JSON state and one worker
  process by default (`--workers` changes the pool size). Different regions in
  one checkout can run concurrently; locks serialize repeated work for the same
  region, and parallel web batches perform combine/validation once at the end.
  No GCS/cloud credentials are required for queue operation.
  GCS fleet tasks are not yet migrated. Recovery and locks:
  [pipeline reference](docs/data-maintainers/pipeline-reference.md#local-task-queue).
- CI (`.github/workflows/tests.yml`) runs every `tests/test_*` file;
  `tests/test_ci_coverage.py` fails on one it leaves out unless
  `NOT_IN_CI` in that file gives the reason (only `test_golden.py`, which
  needs the built synthetic region).
- `bash tests/run_all.sh`: all local checks (Python, economics, deprecated
  APIs, diagram, synthetic region in `tests/synthetic`). Add
  targeted tests under `tests/` when changing algorithms or data contracts.
- Change `src/output_contract.py` deliberately whenever what the map reads
  changes.

## Conventions

- Front-end pages follow [the design standard](docs/developers/design-standard.md)
  (`ui.css`): the brand gradient marks what is chosen, with dark
  `--on-brand` text in both themes; `--accent` is never a fill behind text.
- Comments and docs state the rule, the measurement and the reason.
- Processing CRS is EPSG:2193 (NZTM2000); web output is EPSG:4326. Don't mix
  them.
- Generated datasets are contracts. Each region emits its own artefacts and
  tiles; published data lives outside Git. The root
  `data/solar_potential.geojson` is a local build file, not tracked and not read by the map.
  Change producer and consumer together.
- `config.PV_ASSUMPTIONS` is the one source for PV assumptions shown in the
  UI. Don't hardcode them elsewhere.
- `config.ACQUISITION_BUFFER_M` is the one source for role-specific building
  acquisition buffers. Point-cloud, DSM, imagery and reference-imagery tile
  footprints are derived separately from building outlines; wide-DEM context
  remains intentionally broad for far-horizon calculations.
- Scripts, `config.py` and data contracts are the source of truth: link to
  them rather than copying values. Update the matching doc in `docs/` (including
  `docs/researchers/how-a-roof-estimate-is-made.md`, which is maintained by
  hand) in the same change as a command, output, limit or constant. Mark
  experiments and unverified cloud steps. Platform setup lives in
  [docs/data-maintainers/](docs/data-maintainers).

## Every number shows its workings

Every figure on the map must be traceable and must agree with every other
figure for the same thing. Code enforces this:

- **Show only Workings nodes.** A number on screen is `node.value` of a
  `workings.js` node; its breakdown is that node opened. Don't compute a
  displayed figure in view code or describe a sum beside it. Build sums
  from `Wk.input/product/sum/...`. Non-arithmetic steps are `Wk.table` (with
  a `rowCheck`) or `Wk.given` with a `check`.
- **One generation calculation.** `generation.js` prices the panels drawn on
  the roof from the build's own inputs (tile `sb`/`ab`/`sh`, and
  `data/sun/<region>.json` captured from `src/solar_model.py` by
  `src/workings_data.py`). The yellow box, curve chart, bills and savings all
  read the page's `GEN`. The curve is scaled so its year equals the annual
  figure.
- **One pricing model.** `bill_tool.js` prices every roof: the open one's
  card and every roof's panel colours (`btPanelEcon`; with a battery added
  its price is shared across the panels and the split comes from the
  battery run). `economicsFor` in
  `economics.js` is not used for map figures.
- **The deploy gate reads summaries only.** `emit_region` writes each
  building's `ladder` row, roof-face area (`face_m2`) and no-estimate reason
  (`withheld`) into the region summary; `tools/predeploy_check.py` compares
  live against new from those, finds nested locality summaries, and reads a
  checkout's `data/regions` reasons only for a summary emitted before
  `withheld` existed (`tests/test_predeploy_gate.py`).
- **Four locks:** (1) `emit_region` re-derives every panel's kWh from the
  shipped inputs and refuses to emit on a mismatch; (2) `predeploy_check`
  fails a release whose summaries lack that check or disagree; (3) CI runs
  `tests/test_workings.mjs`, `test_generation.mjs` (JavaScript vs Python on
  real panels, `tests/fixtures/workings_kinloch.json`), `test_economics.mjs`,
  `test_bill_tool.mjs`, `test_bill_inputs.mjs` (300 random buildings: a
  figure typed on a card is the one the sums use) and
  `test_low_solar_battery.mjs`; (4) the page runs
  `Wk.verify` on every breakdown it opens and marks a mismatch in red.
- **Changing the solar model or panel figures:** regenerate the fixture
  (`tools/export_workings_fixture.py kinloch`) and re-emit every region.

## Operating rules

- **Confirm cloud cost before any chargeable action.** Show a conservative,
  region-appropriate estimate and its assumptions before any call that could
  start or use a billable VM. Say it is not a spending cap. Require an
  explicit `yes`; Enter, anything else, or a non-interactive run declines.
  The one exception is the explicit `--yes` flag on `tools/pipeline.py`: it
  still prints and logs the estimate, then records that `--yes` (not a
  person at the prompt) approved it. No environment variable approves cost,
  and `--yes` never approves the paid referee, a gcloud install or a
  `--confirm` target.
  With no defensible default estimate, require one from the user. Keep
  no-cost checks separate. Single-VM profile actions live in
  `tools/pipeline.py` (via `quickstart.sh`); the shared-VM build and publish
  is `tools/remote_build.sh`. See [docs/data-maintainers/quickstart-cloud.md](docs/data-maintainers/quickstart-cloud.md)
  and [docs/data-maintainers/team-access.md](docs/data-maintainers/team-access.md).
  Exception: data-only uploads to private artifact staging use the explicit
  batch Upload confirmation described above, with verified bytes, destination
  and a charge warning instead of a separate cost estimate or typed `yes`.
- **Tasks** are GitHub Issues on the project board
  (https://github.com/orgs/rewiring-nz/projects/5). Link PRs with `Fixes #N`.
  Open work is also in BACKLOG.md.
- **Mark AI-written GitHub content.** Issues, comments and PRs written by an
  AI agent carry the `ai-generated` label and open with "Written by Claude
  (AI)"; commits carry a `Co-Authored-By:` trailer. A person removes the
  label after checking.
- **District builds run on the build VM**, `claude-doing-things`
  (australia-southeast1-b, project solar-potential-map-512020), never on a
  laptop. The VM fetches LiDAR and imagery from LINZ. Reach it only through
  Identity-Aware Proxy: pass `--tunnel-through-iap` to `gcloud compute ssh` /
  `scp` (the tools/ scripts do). It is a spot VM that stops itself 40 hours
  after starting (max-run-duration 144000 s); resume a cut-off build with
  `src/run_district_build.sh --force --regions "<the rest>"`.
- **VM spending limits.** October 2026: 376 VM hours, 151 of them idle,
  about $500 billed. Two limits in code:
  (1) `tools/vm_start.sh` is the only way to start a build VM. It sums the
  month's uptime of every build VM from Cloud Monitoring and refuses once it
  reaches `data/vm_budget.json` `hours_per_month`; only the owner raises it.
  If Monitoring is unavailable, invalid or paginated, starts refuse rather
  than bypassing or undercounting the cap.
  `tools/remote_build.sh` starts through it, and a Claude Code PreToolUse
  hook (`.claude/hooks/block_vm_start.py` in the parent folder) blocks a bare
  `gcloud compute instances start|resume|create`.
  `tools/vm_start.sh --gpu <name> <startup script>` makes the one GPU
  machine allowed at a time (spot g2-standard-8, one L4), deleted
  `gpu_max_hours` (default 12) after it starts and counted under the same
  monthly cap; `tools/gpu_reader_job.sh` is its startup script for training
  the roof-line reader on every fold, with results kept in
  `gs://solar-potential-map-data/gpu-runs/<run>/`. The project's
  GPUS_ALL_REGIONS quota was 0 on 24 Dec 2026: only the owner can request
  more.
  (2) `tools/vm_idle_stop.sh`, the VMs' `startup-script` metadata, powers a VM
  off after 30 minutes with load under 1.0 and no project process running
  (build, fetch, copy). A running job needs no keep-awake; do not touch it
  when launching one. `touch /tmp/keep-awake` holds an idle VM up for 12
  hours from the touch, then it is ignored and deleted. A change to the
  script reaches the VM only when the owner re-installs it as
  `startup-script` metadata and the VM next boots.
- **Never change code on the VM while it is building.** Each stage is a new
  process, so a mid-build change mixes code across regions without trace.
  The VM's `~/solar-map` is a git checkout: push, then `tools/sync_vm.sh` (or
  `--ref <branch>`) pulls it; it refuses while the VM is busy. With no
  `--ref` it checks out `main`: when the work is on a branch, pass the branch
  every time, or the VM silently goes back to `main` (2 Dec 2026).
- **A test build of live regions saves them first.** A build overwrites
  `data/regions/<r>` and `data/out/<r>`, and the combine publishes whatever
  is on disk. `tools/keep_regions.sh save <label> "<regions>"` before the
  test, `restore <label>` before the next combine that is to be published.
  Without it the 2 Dec 2026 basin test had to be undone by rebuilding 11
  regions.
- **Regions build in parallel on clones of the build VM**
  (`tools/split_reader.sh`, limits in `tools/vm_start.sh --clone`). The
  runbook for a region in a new city, from choosing its surveys to
  publishing, is
  [docs/data-maintainers/howto-new-city.md](docs/data-maintainers/howto-new-city.md).
  The unit is one region on one machine. `status` lists launched regions
  with no upload: with no clone alive, those were lost to a preemption and
  are launched again. A script that writes a file named after a region uses
  the id's flat form (`region_ids.file_slug`, `/` to `__`): a locality id
  holds slashes, and a path built from it names folders that do not exist
  (`tests/test_split_scripts.py`).
- **Publish through the deploy gate.** `tools/deploy_from_vm.sh` pulls the
  VM's served set and runs `tools/predeploy_check.py` against the live
  build. `--push` publishes a new version folder to
  `gs://solar-potential-map-tiles/v<N>/`, keeps the newest three and every fifth version (v85, v90, ...), never
  overwrites or prunes the served version, and commits only the
  `site-config.js` switch. `--push-reviewed "<why>"` publishes past reviewable
  gate flags whose list has been rendered and judged; missing published regions
  or an unavailable gate block production even with an override. The gate
  checks nested region summaries against the combined build's region list.
  It also fails when panels of two different buildings overlap: `emit_region`
  records `panel_overlap` in each summary (`src/panel_overlap.py`, pairs
  sharing over 0.2 m2), and a region with any pair, or emitted without the
  measure, fails. `tools/panel_overlap.py` counts pairs from a region's
  layouts without emitting.
  Updated legacy publishers hold a create-only cloud lock
  (`tools/publication_guard.py`) from before gating through the Git switch;
  failed or interrupted runs retain it. Recovery requires checking all local
  and VM publishers first. Older checkouts do not participate and must be
  stopped before rollout. The lock has offline tests only.
  Roll back by pointing
  `site-config.js` `dataBase`/`dataVersion` at an older folder.
- **Review gates block production.** A failed
  `tools/predeploy_check.py` gate in `tools/remote_build.sh` prints
  `GATE WARNING` and continues for build-only district runs,
  so unattended runs are not held up by human review; `--interactive` stops
  and asks instead. Isolated Developer selections do not run the live gate
  and report `GATE_RESULT=not-run`. Production `--publish` needs a passing gate or
  `--reviewed "<why>"` for reviewable flags; missing coverage and unavailable
  checks cannot be overridden.
- **Developer previews are separate from production.** The shared cloud
  quickstart publishes each verified selected-set candidate to the public preview
  bucket in `config.CLOUD_SHARED_BUILD["preview_bucket"]`, under immutable
  `devel/<alias>/runs/` paths, and updates only that alias's pointer. The
  bucket expires `devel/` objects after `preview_retention_days`. Never put
  private inputs or production releases there.
- **Judge a layout change before building.** Run the build's own code on a
  sample with the change off and on:
  `tools/layout_ab.py <region> --n 200 --sample-file s.json --out on.json`
  (each change has a `SOLAR_*` switch), score both with
  `tools/layout_health.py`, and render them side by side on the photo. After
  a build, run the deploy gate and render every roof it flags. The gate
  lists LOST ROOF-FACE AREA (a building should not lose roof-face area)
  from the `face_m2` each region summary carries; where the live or the new
  summaries predate `face_m2` it says so, and
  `tools/face_area_check.py` against saved layouts covers those.
- **The roof set.** `data/roof_set.json` (written by `tools/make_roof_set.py`)
  holds 100 development roofs (every roof in `data/roof_cases.json`, render
  review finds, new roofs of each failing kind, drawn roofs round-robin by
  region) and 30 held-back roofs drawn at random from the whole map. Fix
  rules against the 100, scored blind against the markup
  (`SOLAR_HIDE_LABELS=1`, `tools/markup_benchmark.py`). Never render or study
  the 30 while fixing; score them once, at the end. The benchmark's `--set`
  enforces it: `open` (default) is every drawn roof not held back, `dev` the
  100, `holdout` the 30, `all` a summary with no per-roof rows
  (`tests/test_markup_benchmark.py`). Figures recorded before `--set`
  ("195 drawn roofs") include 14 drawn held-back roofs.
- **Score a roof-method change by stage.** `tools/stage_scorecard.py run
  <label>` builds the marked roofs in `data/roof_split.json` blind (each read
  by its unseen fold model, `data/line_set/runs/J_fold<k>.pt`) and with
  markup, and reports which stage first fails each roof: outline, lines,
  faces, panels. `--given outline` hands the drawn outline to the blind build
  (`SOLAR_HIDE_LABELS=lines`), isolating the later stages; `diff <a> <b>`
  compares two runs roof by roof with a sign test. Tune on the `tune` 100; a
  change ships only if the `test` roofs improve. It needs every region's
  photo, so it runs on the VM. The scorecard's `LIVE_ENV` and
  `READER_ENV` are the twelve switches the live map was built with
  (`tools/reader_build.sh`); a run with fewer does not score the live method.
- **The LiDAR and the photo are in different frames.** Planes fitted to the
  returns under drawn faces meet 0.39 m from the drawn edges at the median;
  one move per roof (0.66 m at the median, 39 reference roofs) brings that
  to 0.11 m. Anything that sets LiDAR planes against lines read or drawn on
  the photo moves the LiDAR first. `tools/experiments/plane_lab/` finds the
  move from the outline and the reader's line map (0.15 m off the true
  move at the median) and tries roof faces from planes and lines together
  on saved maps and returns, on the Mac; it is an experiment, not a build
  step. `SOLAR_LIDAR_MOVE=1` (off) stores each reading with that move
  (`src/lidar_move.py`, found after the read in `tools/line_reader_faces.py`):
  the reader's lines do not change with it, the returns under its faces lie
  on their planes more often (better on 16 of 33 unseen roofs, worse on 5),
  and the scorecard shows no stage gained. The scorecard takes a reading's
  move off before comparing (`moved_back`), and its pitch and panel
  references come from a drawn build laid without the move, so it cannot
  say whether a changed tilt is nearer the roof.
- **An agent's reading of a render is not a measurement.** "Better" and
  "worse" come from the markup (scored blind) or from the owner's verdict
  in a blind side-by-side (both versions shuffled left/right, no counts or
  labels; the 2 Nov page and its answer key, `data/blind_check/`). The
  agent records its own calls before the owner judges, and its agreement
  with the owner is reported with every result. On 2 Nov none of the 64
  roofs judged for v69 and the fewer-faces rule had markup: every call was
  the agent's eye on a 0.3 m photo. A change whose movers have no markup
  ships only after the owner has judged them blind, or is labelled
  unverified in the release. The scored check (2 Nov): the owner backed
  the agent on 20 of 31 decided pairs, and on 5 of the 14 where the agent
  called the change worse.
  Build the page with `tools/render_built.py --tiles` and
  `tools/review_page.py`: each drawing gets a score out of 10 and fault
  tags (outline, roof lines, panels across a ridge, over obstructions, over
  empty area, racking direction, empty space unused), so a review says
  what is wrong as well as which side is better. A one-drawing review of
  a sample of the live map, repeated each release, gives the accuracy
  over time. Sample mostly homes (`zone_class == "home"`, seeded), because a
  "most different" sample skews commercial, and use `--aspects` (one pick
  each for outline, lines, obstructions, panels), because one side is often
  better on one aspect and worse on another. Decode answers with
  `tools/score_review.py`. A blind win says which side is less bad, not
  that either is good: report the faults and notes as well as the tally.
  When one of the agent's own measures decides in/out, send a blind set
  that includes what it dropped, and check the measure against the verdicts.
- **Prove roof-method changes small, then widen.** Get about three houses
  right first, looking at markup, LiDAR and 3D side by side, then the 100
  (`tools/roof_ledger.py`: no roof may regress), then the held-back 30.
  Aggregate scores over dozens of roofs hid a 2 m photo-vs-LiDAR frame
  offset that three houses showed at once. Compare versions roof by roof
  on continuous measures with a paired test, and try changes in
  combination. A 3-roof move in 35 is noise.
- **Priority order for roof work:** outline and faces/lines, then panel
  placement, then obstructions. The lowest score is not the priority.
- **The shipped method costs close to nothing per roof** (LiDAR, photo,
  local model). The paid photo reader (`src/vision_roof.py`, about US$0.175
  a roof) is for small label and evaluation batches only.
- **Log a reported roof before working on it:** `tools/cases.py add <id>
  "<their words>"`. With every version shown or published, send
  `tools/cases_sheet.py` before/after sheets of every case (one large image
  per roof), fixed or not, before asking about publishing.
- **The public roof benchmark** (`tools/roof_benchmark.py`, served from
  `gs://solar-potential-map-tiles/benchmark/roof-lines/<version>/`, outside
  the `v<N>/` folders that publishing prunes) holds the 168 hand-drawn
  line-set roofs as tiles, the folds, the rebuilt reference faces and the
  J reader's unseen-roof maps. `fetch` plus `SOLAR_LINE_STRAIGHT=1
  tools/roof_ledger.py round` reproduces round 0 (13 of 99 right), and
  `tools/roof_ledger.py ceiling` scores the maps-to-faces step on the drawn
  lines themselves (51 of 99). A drawn face flagged as never able to take a
  panel (balcony, canopy, wall) is not roof: the ledger leaves it out, as
  `tools/line_targets.py` does (`ROOF100_USABLE_ONLY=0` for the old rule).
  A round on the slid surveyed outline (`ROOF100_EDGE=regions_fit`) reads
  `data/regions/*/building_outlines.geojson`, then
  `data/line_set/survey_outlines.geojson` for any roof those lack (written
  by `roof_benchmark.py survey` where the regions are, with `--also <dir>`
  for region outline files copied from the VM: 9 of the 168 are Wanaka,
  Hawea and Kingston roofs; in the `core` part, not in v1), and stops when
  it has neither. It gives 18 of 99 right against 14 with the reader's own
  edge (outline 47 against 34); `tools/experiments/outline_causes.py` says
  why each remaining outline is wrong. Fitting each edge of the slid
  outline on its own (`SOLAR_LINE_EDGE_EACH`, off) gains nothing: the edge
  map's crest is 0.5 m or more off the drawn edge on up to 13% of its
  length (`tools/experiments/outline_crest.py`). A reader whose
  paid-reader roofs do not teach the edge (`SOLAR_LINES_VISION_EDGE=0`)
  halves that and moves no outline to right (32 of 69 on two folds); the
  surveyed outline as an input picture (`SOLAR_LINES_SURVEY=1`) gains
  nothing. Both are off. `pack`
  refuses an archive that holds a held-back roof. Re-pack as a new version
  when the line set, folds or reference faces change, and never overwrite
  a published version.
- **Contributor workflows** are Claude Code project skills in
  `.claude/skills/` (`onboard`, `mark-roofs`, `blind-review`, `roof-cases`,
  `roof-method-change`), summarised for people in `CONTRIBUTING.md`.
  Update a skill in the same change as the tool it describes.
- **Stop VM jobs by session; check for orphans.** Launch long jobs with
  `setsid nohup` and stop them with `pkill -s <session>`. Killing a Python
  parent by PID leaves its multiprocessing workers (~1.8 GB each) running.
  Before a build,
  `ps -eo pid=,ppid=,args= | awk '$2==1 && /multiprocessing\.spawn/'` must
  print nothing. Never `pkill -f` a pattern that is also in your own ssh
  command.
- **Keys** come from the environment or `.env`, else Google Secret Manager
  (`src/project_secrets.py`; secret `linz-api-key`). Never commit or print a
  key.
- **Hand-drawn markup governs** the roofs it covers (`data/roof_labels.json`).
  Judge geometry by renders against the photo and by measurement against the
  markup, not by panel counts. No per-building special cases.
- **Where there is no LiDAR**, a survey marked `"elevation": "synthetic"`
  builds on a modelled surface (`src/synthesize_dsm.py`) and every building
  carries `pitch_guessed`.
- **Keep status current** at every milestone (build launched, failed or
  finished, gate result, publish, infrastructure change, bug found): update
  BACKLOG.md, the owner's status page, and any doc the change makes wrong.

## Verified facts

### Pipeline
- Each region builds in its own Python process, because decoded point-cloud
  tiles stay in memory.
- Pipeline preflight and regional fetching check an approved raster snapshot's
  digest and structure before locality preparation; fetching revalidates source
  choices and footprints before raster acquisition (`tools/pipeline.py`,
  `src/fetch_regions.py`, `src/raster_plan_handoff.py`).
- The local queue retains its workspace lock and fails the task if its POSIX
  pipeline process group survives its leader or cannot be checked
  (`tools/pipeline_queue.py`). Queue-owned plain and reservation-backed locks
  are recovered after both the worker PID and process group stop; the Build
  data health check uses the same recovery. Descendants that leave the group
  are not detected; stop all consumers before manually recovering a retained
  lock.
- Layout workers close their DSM and imagery datasets through a multiprocessing
  finalizer before interpreter teardown, avoiding Rasterio callback errors
  during spawned-worker shutdown (`src/build_layout_geojson.py`).
- `src/build_plan.py` is the single per-region step plan (prepare:
  `outline_fit`, `repeat_roofs`; stages through `run_stage.py`; finish:
  `add_addresses`, `emit_region`). The local executor in `tools/pipeline.py`,
  `src/run_district_build.sh` and `src/build_region.sh` all read it, and
  `tests/test_build_plan.py` fails on drift. Input preparation, stage
  selection and combine scope still differ per engine
  ([tooling execution](docs/developers/tooling-execution.md#stage-plans-across-engines)).
- `src/run_district_build.sh` plans each region from per-building build keys
  (clean / patch / full), runs layout, gating, reranking, derivation,
  confidence, horizon and raster stages, then `emit_region.py` per region and
  `combine_regions.py` once. `src/merge_regions.py` is retired.
- `src/region_build.py` treats `pilot` as a region under
  `data/regions/pilot/`; pilot source inputs are fetched under `data/` and
  symlinked into the region tree.
- Per-region outputs: `data/regions/<area>/`. Emitted outputs:
  `data/out/<area>/`. Combined map data: `data/`.
- `src/run_stage.py` wraps each stage: preflight checks, completion markers
  under `data/build_state/`, and skips a stage only when its inputs are older
  than its marker.
- `config.CLOUD_SHARED_BUILD["local_region"]` (a locality id) is the default
  region for `tools/pipeline.py`, and `["regions"]` the shared-cloud default.
  Both sit inside the `CLOUD_SHARED_BUILD` block, which
  `build_keys._hashed_bytes` strips, so moving a default changes no build
  key. Any other `config.py` edit, comments included, changes every stage
  hash and marks every published region stale. `config.PIPELINE_REGION` is
  the deprecated fallback; `config.REGIONS` names still build, with a
  warning. The CLI takes any region id.
- Web-panel estimates resolve all uncached locality sizes in one worker batch.
  The worker reuses one council GeoPackage and process for the batch, creating
  the council export once when missing before falling back to locality WFS;
  exact outline bounds are retained for raster planning.
- For an unprepared locality, the web raster planner calculates role-specific
  footprints from the selected outlines before planning rather than using the
  area bbox (`tools/pipeline_webui/geo_worker.py`). The fetcher still compares
  the approved footprints against the prepared inputs and refuses drift.
- A region id is its path under `data/regions/` and `data/out/`
  (`src/region_ids.py`): a LINZ NZ Suburbs and Localities area
  `<council>/<town>/<suburb>` (layer `config.LINZ_SUBURBS_LOCALITIES_LAYER`,
  slugs of the LINZ ASCII names, `no-town` when LINZ gives none,
  `-<linz-id>` appended on a name collision), or a legacy `config.REGIONS`
  bbox name. `src/localities.py prepare` writes a locality's outlines,
  selected by the outlines' `suburb_locality`/`town_city`/
  `territorial_authority` attributes, and `locality.json` (bbox = outlines
  + 150 m). Dedupe gives a locality every building LINZ assigns to it.
  Flat per-region files use `region_ids.file_slug` (`/` -> `__`).
  `tools/find_area.py` and [choosing-an-area.md](docs/data-maintainers/choosing-an-area.md)
  are the maintainer entry points.
- `config.SERVED_EXCLUDE` keeps the Mt Eden regions and `akl_epsom_01` off
  the map; their builds stay on disk.
- Triage a failed pipeline run from its `report.md`, then the numbered step
  log. Guide: [docs/data-maintainers/troubleshooting.md](docs/data-maintainers/troubleshooting.md).

### Data, CRS and storage
- LINZ building outlines (layer 101290) are the source of truth for which
  buildings a locality holds. `src/linz_exports.py` downloads them once per
  territorial authority through the LINZ Exports API (GeoPackage, EPSG:2193,
  cropped by LINZ layer 3036) into
  `data/sources/linz/layer-101290/<council>/` with a `manifest.json`
  (layer version, export id); the cache is reused until the layer version
  changes. Exports are spatial only; the attribute selection runs locally.
  Selections from the GeoPackage and from WFS matched exactly (IDs,
  properties, geometry) on two Queenstown localities. Web build estimates and
  grid selections read an already-cached council GeoPackage without a network
  version check; uncached councils fall back to WFS. WFS is also the explicit
  source with `SOLAR_OUTLINE_SOURCE=wfs`, or the build fallback after an export
  failure, recorded in `locality.json` `outline_source`. Grid creation prefers
  the locally cached locality polygon. Raster planning persists public STAC
  documents under `data/pipeline_web/cache/raster-metadata/` and reuses the
  cached national DSM asset inventory, so WFS/STAC are not repeated on every
  estimate. WFS remains a first-use fallback for uncached boundaries and
  council exports, not the steady-state estimate path.
- Council exports additionally cache a simplified WGS84 crop polygon. The
  GeoPackage remains the source and calculation cache; the map shows its council
  coverage, not separate cached building-outline display tiles
  (`src/map_layer_catalog.py`). Build data source layers must be obtainable
  through the page's acquisition and preparation workflow.
- LINZ WFS fetches use WFS 1.0.0 with `typeName` and `maxFeatures`; 2.0.0
  returned empty results.
- Regional DSM, DEM, LiDAR-index and aerial-photo layers are discovered from
  LINZ metadata by `src/surveys.py`, not maintained as a registry in `config.py`.
  The local metadata cache is `data/sources/linz/survey_layer_catalog.json`
  (ignored by Git); web estimates pin selected layer IDs through local and
  cloud execution. Without a verified raw point-cloud bulk source, builds use
  the covering DSM and disable cached point-cloud tiles for that run.
- Missing aerial imagery does not stop a build: the fetcher warns and the
  build skips photo-based obstruction detection.
- **Photo currency** (`tools/photo_currency.py`, workflow
  `photo-currency.yml`, weekly): a served `config.REGIONS` region is behind
  when LINZ's open store holds a colour photo of 0.2 m or finer that covers
  90% of its box and was finished 180 days or more after the region's own
  photo. Each region's photo is recorded in tracked `data/photo_sources.json`
  (`--record <region> <collection>` after a region's photo is swapped); an
  unrecorded region is reported as unknown. A finding keeps one issue
  labelled `photo-currency` open. Locality regions outside `config.REGIONS`
  are not checked.
- `tools/detect_new_buildings.py <region> [--photo FILE] [--apply]` adds
  outlines for buildings in the photo that LINZ lacks (`photo_detected`, ids
  from 900,000,000) and gives an outline its building has outgrown the
  photo's shape under its LINZ id (`photo_reshaped`: one outline held, 1.4
  times its area, 40 m2 beyond it). A detected outline is cut clear of
  every LINZ outline and keeps its id when a later run finds it again. LINZ's file is kept as
  `building_outlines.linz.geojson`. Not a build stage: run it by hand before
  a region's build. The outgrown rule is judged by eye only.
- **A region's sources can be pinned** in
  `data/regions/<region>/survey_pins.json` (`src/surveys.py` `region_pins`;
  same keys as `SOLAR_SURVEY_OVERRIDES` for one region, which wins when
  set). The file is read by every process that resolves the survey, on the
  VM and on clones. `dsm_s3` and `imagery_s3` name LINZ's open S3
  collections, fetched with no key: the route while the LINZ key cannot
  create exports (it cannot, 2 Dec 2026; `session-check.sh` reports it).
  Pin when the automatic choice is wrong for the build: the newest survey
  with no public point cloud (the roof reader reads nothing without point
  returns), or rural photos chosen over urban ones.
- **Two surveys merge per building** (`src/merge_surfaces.py`, run by hand
  on a region whose pins name `newer_dsm_s3`). A building that changed
  between the surveys takes the newer 1 m surface in `dsm_mosaic.tif`, and
  the older returns over it are withheld from every reader of the point
  cloud (`data/pointcloud_superseded/`, read by `src/pointcloud_source.py`).
  The thresholds (30% of roof pixels over 1 m off, after removing the
  offset between the surveys) are first values, not yet checked on renders.
- `src/s3_rasters.py` probes LERC decoding with system GDAL and Rasterio;
  preflight runs the probe before fetching and falls back from `GTiff` to
  `LIBERTIFF`. `SOLAR_TIFF_READER` overrides it. Native GDAL tools are in
  `Brewfile`.
- `src/fetch_dem_wide.py [region ...]` acquires LINZ's open 8 m DEM
  (layer 51768) around requested regions with `ACQUISITION_BUFFER_M["wide_dem"]`.
  No arguments selects the configured district. Its existing `data/dem8m_tiles/`
  cache is separate from the managed raster cache; tiles are decoded and their
  NZTM headers checked against source footprints before reuse or replacement.
  `data/dem_wide_mosaic.tif` links to a cumulative, atomically replaced VRT:
  adding a region retains previously referenced tiles; warm reuse leaves the
  VRT unchanged, while replaced tiles refresh it to invalidate stage markers.
  Outer VRT bounds are not coverage. Acquisition and regional
  terrain-dependent preflight require valid ground at the regional model
  origin and within 24 m of each building centroid. Building horizons use the
  1 m DSM eave height, so an 8 m coastal centroid cell may be nodata while
  valid neighbouring terrain remains usable; sea nodata is allowed in far
  context. These checks do not certify every land pixel. Failed acquisition
  retains the previous VRT; open readers retain its source list. The regional
  fetcher owns DEM acquisition, without a second legacy-district fetch in the
  local pipeline.
  A corrected DEM requires a full regional rebuild, not `--yield-only`, because
  terrain is baked into panel shading. LINZ calls it cartographic, not precision
  terrain. Recovery: [dataset operations](docs/data-maintainers/dataset-operations.md#wide-terrain-dem).
- `data/` is not disposable: it holds tracked labels, benchmark and verdict
  files and trained models beside ignored inputs and build outputs.
  `git clean -fd` keeps ignored files; `rm -rf data` deletes tracked ones.
- `src/pack_region.py` records derivations when packing or restoring mosaics
  with verified experimental source sidecars; its DSM is re-encoded and its
  imagery is a building-area subset, not a native cache tile. Legacy packs
  stay untracked. Before deleting tracked inputs, `src/publish_region.py`
  checks the pack records their lineage; remote upload checking is size-based.
- `src/build_keys.py` and `src/run_stage.py` include verified raster sidecar
  content identities when present; legacy rasters remain untracked. Layout
  builds and stages compare tracked inputs before and after execution.
- `src/raster_prepare.py` can prepare declared batch-plan footprints from
  their selected assets with verified provenance, including a guarded merge
  requiring aligned grids and nodata or alpha without independent per-dataset
  masks. Non-EPSG:2193
  tiles can be reprojected to an explicit output resolution when they have
  common nodata and no alpha or per-dataset mask; the native cache is unchanged.
  Multi-footprint rasters with explicit resolution share an EPSG:2193
  resolution-aligned grid; verified older tracked mosaics without that grid
  identity are rebuilt under the reuse-valid policy.
  It does not run
  exports fallbacks or reserve disk for a complete build. Its experimental
  planned preparation requires item bounding boxes to cover each footprint,
  except explicitly pinned partial imagery with invalid uncovered pixels;
  that does not prove valid-data coverage. It checks declared native CRS
  against the tile header, records the header CRS, and requires at least one
  actual header extent to overlap the requested footprint. Planned reuse
  verifies existing mosaic content and source metadata, rejects unversioned
  assets; the admitted live fetcher uses the same preparation boundary.
- `src/raster_region_plan.py` builds an experimental batch from the regional
  fetcher's existing bbox, footprint and survey resolvers. The web estimate's
  geospatial worker uses it with selected surveys and optional explicit
  mappings. It rejects selected legacy S3 inputs. Mapped plans may be executed
  by the experimental admitted local queue path.
- `tools/raster_plan.py` exposes that experimental plan, optional cache
  inspection and a point-in-time disk forecast using caller-supplied bounds;
  the forecast does not reserve space. `src/raster_source_selection.py` loads
  explicit mapping assertions from JSON; standalone planning asserts no default
  LDS-to-STAC mappings. `tools/national-dsm-mapping.json` supplies the local
  web panel's default mapping for
  national DSM layer 122082, linked to its S3 collection by LINZ. The
  `raster_dsm_layer` survey override selects a raster without replacing the
  regional survey used to choose reference imagery and point-cloud metadata.
  The local web panel prefers this raster unless `SOLAR_PREFER_NATIONAL_DSM=0`;
  elsewhere `SOLAR_PREFER_NATIONAL_DSM=1` opts in. A pinned raster override
  takes precedence and synthetic areas are unchanged.
  Published capture geometry is advisory and does not prove valid-pixel coverage.
- Local web imagery choices are executable, not advisory:
  `src/imagery_survey_index.py` caches LINZ layer 95677 indefinitely and ranks
  full coverage, finer resolution, then recency; manual refresh is explicit.
  `src/imagery_tiles.py` caches per-survey indexes and filters public RGB
  EPSG:2193 STAC tiles. The estimate pins imagery/index IDs and the native raster
  plan; reference imagery remains separate. Regional photos use an aligned
  0.1 m RGBA grid without altering native cache payloads. If mapped reference
  tile bounds leave a footprint uncovered, the local web planner pins no reference
  layer and warns that photo-to-photo alignment and survey-photo demolition
  checks will not run; build imagery stays selected. Under queue admission,
  `src/fetch_regions.py` preserves replaced or legacy indexed photos in each
  area's `previous_rasters/` (`previous_imagery/` before 1 Dec 2026; the
  local catalogue hides both); corrupt provenance blocks replacement.
- `src/map_layer_catalog.py` separates downloaded public LINZ RGB imagery
  tiles and excludes preserved photos from current regional imagery. Build data's
  `pipeline_raster_preview.js` combines those tiles, latest-estimate selections,
  and prepared imagery/reference raster extents into one legend entry with a
  colour key; selected tiles are deduplicated against the header catalogue.
  The national DSM viewport and full/packed LiDAR also use colour keys. The
  panel refreshes local headers on queue transitions and about every 15 seconds
  while a local job runs; header presence is not integrity validation.
  The legend also shows exact wide-DEM acquisition buffers and selected DSM tiles
  from the latest estimate, so missing cache tiles can be distinguished from
  insufficient buffered coverage or invalid pixels.
- `src/raster_execution.py` executes an explicit plan inside a cooperative
  reservation held by its caller, with exports delegated to a callback.
  The live fetcher uses its mapped-input preparation under the queue reservation.
- `map_navigation.js` shares map extents through the links between
  `build-maps.html` and `rooftop-solar.html`, fitting to the destination viewport.
  The root loopback rooftop map uses local combined outputs by default;
  `?data=published` retains the configured deployment. Public pages and local
  release paths keep deployment-pinned data. The helper is a public frontend
  asset (`tools/site_assets.py`).
- `src/raster_regional_execution.py` experimentally revalidates an approved
 snapshot against current regional surveys, mappings and footprints before
 using that execution boundary and the regional exports fetcher. The caller
 may supply mappings or reconstruct explicit assertions from the verified
 snapshot without re-reading mapping files; conflicting assertions fail. The
 caller must verify approval, supply whole-job bounds and retain the context until
 all consumers stop; it is not connected to live builds.
- `src/raster_regional_job.py` experimentally verifies a snapshot digest and
 runs a supervised command in the same reservation as regional acquisition.
 Acquisition failure after admission leaves an orphan reservation. Process
 groups cannot detect escaped descendants, and the caller must supply
 whole-job bounds and ensure the command consumes the acquired rasters.
 It is not connected to live builds or the queue.
- `src/raster_cache.py` re-downloads assets without a nonempty source revision
  or published checksum instead of assuming unchanged URL and size mean fresh.
  It reads all bands and masks in bounded windows before committing a download,
  adding cold-download I/O in exchange for detecting unreadable raster blocks.
  Inspection classifies logical asset bytes as leased, reclaimable or unmanaged
  at that instant; it does not reserve space or guarantee later eviction.
- `src/raster_reservations.py` conservatively reserves a possible re-download
  for cached assets because cache inspection does not pin them. It can refuse
  warm-cache jobs that would fit. An orphaned
  record blocks admission until its consumers are stopped and that record is
  explicitly recovered with `tools/raster_reservation_recover.py`.
  Its opt-in cleanup admission rechecks capacity after reclaiming expired
  partials and unleased entries using bounded caller-supplied queue preferences;
  it does not reclaim assets for a shortfall on another filesystem. The
  experimental local queue runs this cleanup admission when the task froze a
  cleanup policy at submission, reporting reclaimed bytes in the queue log, and
  still fails when the emptied cache could not fit the job; tasks frozen without
  a cleanup policy admit or fail without deleting anything
  (`tools/pipeline_queue.py`).
- `src/raster_job_supervisor.py` experimentally holds an admission while a POSIX
 process group runs, signals it to stop on interruption, and leaves an orphan
 record if its consumers may survive.
  It cannot detect descendants that leave that group and is not wired to builds.
- `src/raster_cache_config.py` loads experimental per-deployment cache policy;
  `tools/raster_plan.py --cache-policy` reports effective values and their
  sources. The experimental admission helper supports best-effort high-water
  cleanup. The local queue rechecks due mapped STAC plans at admission and
  refuses changed sources; it does not refresh idle entries in the background.
  Configuration alone does not enable live cache use or build admission.
- `SOLAR_RASTER_JOB_BOUNDS` opts approved local queue jobs into
  experimental cooperative disk admission (`tools/pipeline_queue.py`).
  Its cache policy must explicitly set the maximum and free-space reserve.
  The local queue takes an exclusive reservation within the configured cache
  registry; other cooperating reservations in that registry cannot overlap.
  Operator bounds are not enforced caps; the task releases its reservation
  and workspace lock when its process group has stopped. Automatic stale-lock
  recovery cannot detect detached descendants and refuses incomplete or active ownership.
  Mapped jobs also need per-role processing choices and explicit reviewed
  mappings. Operator-bounded web jobs are submitted one area at a time;
  automatically estimated jobs can be queued in batches. See
  [the admission procedure](docs/data-maintainers/pipeline-reference.md#experimental-local-queue-admission).
- Local web estimates inspect the cache using the configured policy or display
  default. `SOLAR_RASTER_SOURCE_MAPPINGS` overrides the default national
  mapping. Mapped execution requires queue admission with operator bounds or
  automatic web estimates.
- `src/fetch_regions.py` reuses each area's first successful survey selection
  across its raster and point-cloud passes. It derives role-specific acquisition
  footprints from building outlines using `config.ACQUISITION_BUFFER_M`; it does
  not verify reused legacy regional rasters against that selection.
  Export-tile and multi-part merges use Rasterio's disk-backed merge, requiring
  Rasterio 1.4+.
  For surveys without legacy S3 fields it builds a per-area export-fallback
  plan, checks its footprints and uses its layer IDs. Local web jobs instead
  retain the estimated batch and reject source or footprint drift before raster
  acquisition. Admitted mapped jobs use the shared cache while fallbacks retain
  their existing export paths.
  `tools/pipeline.py` pins its preflight-selected source layers and point-cloud
  metadata for subsequent processes; layer bounding extents are revalidated. Local
  queue tasks retain source overrides, existing-raster policy and the approved plan path and digest
  independently of the claiming worker's environment; unrelated environment
  variables such as `LINZ_API_KEY` are not copied into tasks.
- `src/surveys.py` tests layer bounding extents, not verified valid-pixel or
  capture-area coverage. A matching extent can include areas with no survey
  data; review source coverage before relying on an automatic selection.
- Published data is a version folder in the tiles bucket; the site on
  GitHub Pages reads it through `site-config.js` (`dataBase`,
  `dataVersion`).

### Geometry, sunlight and front end
- Roof precedence: hand-drawn markup > photo reading > selected faces >
  LiDAR fallback. A photo reading (`SOLAR_VISION_ROOF=1`, the default;
  `src/vision_roof.py`) is a file per building in `data/vision_faces/` (a
  paid vision model's reading of the photo, kept when rated 0.5 or higher)
  or, failing that, `data/student_faces/` (a local model trained on those
  readings, `src/face_regions.py` `straight_faces`, written for homes by
  `tools/student_faces.py <region>` before the build; it slides with the
  outline fit, gives way to a selected reading that fits the returns
  clearly better, and skips roofs with almost no returns). Both folders are
  ignored by Git and are copied to the VM by hand; the model is
  `data/models/face_regions_v3.pt`. In the owner's blind check on 24 unseen
  homes the local model's raw regions beat the selected faces on lines
  13 to 6; the straightened version in the build is not yet judged, and
  the local model is untested outside central Queenstown.
  The roof-line reader writes the same files:
  `SOLAR_LINE_READER=graph SOLAR_LINE_READER_MODEL=<model.pt>
  tools/line_reader_faces.py <region> --out <dir>` (2.4 s a building on the
  16-core VM); `SOLAR_LINE_READER_SURVEY_EDGE=1` (off) hands it the surveyed
  outline as the edge instead of the edge fitted to the returns.
  A building outline drawn in `mark_roofs.html` (its outline tools; the
  label's `outline` ring) replaces the surveyed and the fitted outline in
  `outline_fit.fitted_outlines` (`roof_line_source.hand_outline`).
  Selected faces (`SOLAR_SELECTED_FACES=1`, the default): `tools/predict_faces.py`
  scores four readings per building (SAM vit_b, a U-Net line detector,
  normal-grown LiDAR regions, and the simplest roof form that fits) and
  writes the winner to
  `data/selected_faces/<id>.json`. A reading scored under 0.60 competes with
  the LiDAR path. Fallback: RANSAC plane partition and straight skeleton
  (`src/roof_skeleton.py`). Ridge snap and the plant-deck rule are off by
  default (`SOLAR_RIDGE_SNAP`, `SOLAR_PLANT_DECKS`), as are a plane per
  section on faces that curve in plan (`SOLAR_CURVED_SPLIT`) and refitting the
  tilt of an empty face its returns reject (`SOLAR_EMPTY_FACE_REFIT`), and a
  panel grid along a read face's own edges instead of the building's shared
  grid (`SOLAR_READ_FACE_GRID`). Arrays within `SOLAR_ARRAY_SUN_BAND` (off at 0; a share such as 0.03) of each other's yield fill largest first (`src/panel_fitting.py` `_larger_first_among_equals`). `SOLAR_NEAR_SHADE_FINE=1` (off) reads the near horizon from the face's own plane in 0.5 m steps, so a higher roof beside a low one shades it (`src/building_shading.py`). A
  drawn line end within 1 m of another drawn line is joined to it
  (`SOLAR_DANGLE_JOIN_M`, 0 turns it off). The
  3D view takes obstruction box tops from the DSM where `SITE.obstTopFromDsm`
  is set (on in this deployment) or with `?SOLAR_OBST_TOP_DSM=1`. It reads
  every height at the building's LiDAR position, taking off the photo lean
  (`img_dx`/`img_dy`) the geometry was moved by; `?SOLAR_LEAN_HEIGHTS=0` or
  `SITE.leanHeights = false` turns that off. A tile face is drawn as
  a plane in 3D only where 70% of the DSM samples under it lie within 0.3 m
  of the plane (`FIT` in `buildings3d.js`); a face that fails, any roof area
  no face covers and any building without faces is drawn as the denoised DSM
  surface. `?SOLAR_3D_ROOF=faces` draws every face regardless, `=lidar` draws
  the survey everywhere; `Buildings3D.fitAll()` reports each drawn roof's
  distance from the DSM. The camera button under 3D
  (`Buildings3D.setDrape`) drapes the LINZ aerial photo over the 3D roofs,
  for checking the drawn shape against the photo; the panels stay on unless
  the page's overlay is switched off.
  How 3D panels are drawn: `?SOLAR_PANEL_LOOK=real|flat`, `SITE.panelLook`
  or `Buildings3D.setPanelLook` (`PANEL_LOOK` in `buildings3d.js`, default
  `real`). `real` draws cells, frame, busbars and glass in the fragment
  shader from a per-vertex panel frame (no textures or extra geometry),
  fading detail under about 3 px; cells are near-black blue (`C.panelReal`)
  or the panel's economics band. `flat` keeps one navy colour per panel, as
  on the 2D map. Measured on a Mac at zoom 18.6: both looks hold
  the 60 fps cap (median 16.7 ms a frame).
- The 3D ground (`data/terrain_ground`, `tools/build_terrain_tiles.py
  --ground`) is the DSM with each building pressed flat to its ground under
  its surveyed outline and under where the map draws it (`drawn_outlines`:
  the emitted outline in `data/out/<region>/solar_potential.geojson`, with
  and without its photo lean), plus `FLAT_PAD_M`. Build it after emit.
  `MapLayers.keepDrapedFresh` (`map_layers.js`) repaints layers draped on
  terrain when a source tile under them reloads; MapLibre 5.24.0 misses
  tiles shown past their source's maxzoom. Re-check it when MapLibre is
  upgraded (it reads the terrain tile manager's private `_tiles` / `rtt`).
- Two prepare steps in `src/build_plan.py` (every engine), both on by default
  (`=0` turns either off). `SOLAR_OUTLINE_FIT`: `src/outline_fit.py` slides an outline that is
  clearly offset from the roof the LiDAR sees onto it (writes
  `data/regions/<r>/outline_fit.json`; layout, derive, horizons and heat map
  read it through `fitted_outlines`). `fitted_outlines` also keeps
  neighbours apart (`keep_apart`, `SOLAR_OUTLINES_APART`, on): an outline
  that replaces the surveyed one (photo reading, point-roof edge, slide)
  gives up ground inside another building's surveyed outline, ground still
  shared goes to the nearer surveyed outline, a hand-drawn outline is cut
  only by another hand-drawn one, and a building keeping under half the
  ground of its own it had is `outline_covered` (drawn as surveyed, no
  layout, reason `covered`). It needs the building's neighbours, so
  callers pass a region's whole outline file. Build keys do not follow a
  neighbour's reading: a changed reading next door does not mark this
  building stale. `SOLAR_REPEAT_ROOFS`:
  `src/repeat_roofs.py` finds sets of identical roofs by their LiDAR surfaces
  and gives every member the reading that explains the whole set best
  (`data/repeat_faces/<id>.json`, read before `data/selected_faces`; an agreed
  reading skips the per-building LiDAR competition). Both feed the build keys.
- Buildings demolished or replaced since the survey are withheld by the
  `demolished` stage (`src/demolished.py`, after `gate_panels`): a pixel
  screen on every outline (survey photo vs map photo), then a Claude vision
  referee on the screened few hundred; "gone" or "replaced" at confidence
  0.7+ replaces the layout with reason `demolished`. Answers are cached per
  building in `data/regions/<r>/demolished.json` (key: outline and lean);
  the key is the project secret `Claude-API`, and runs stop at
  `SOLAR_DEMOLISHED_MAX_USD` (default $5 a region). The referee is paid and
  runs only when `SOLAR_DEMOLISHED_REFEREE=1`; every entry point asks a
  yes/no question at the start (default no; non-interactive runs and
  `--yes` decline unless `--paid-referee` or the env is set), via `build_plan.confirm_paid`.
  `SOLAR_DEMOLISHED=0` turns the stage off. Drawn
  roofs are never withheld. `config.DEMOLISHED_BUILDING_IDS` still drops
  field-reported outlines from the build entirely.
- `src/derive_solar_potential.py` builds the building summary by adding up
  its layout, so totals and layouts match.
- Shading on each panel's kWh: a near-field scan of the 1 m DSM from the
  panel (every 4 degrees, out to 100 m, `src/building_shading.py`) and the
  building's 72-direction far horizon from the 8 m DEM seen from eave
  height (`src/building_horizon.py` far_profile), blended by the direct-beam
  share (`SolarModel.kept_sun`). The baked `horizon_b64` and
  `horizon_beam_pct` (near field to 300 m) are for display only.
- The methodology explorer ("How this map is made", `methodology.js`) is
  written from the code by `src/methodology.py` into `methodology.json`:
  steps, then parts, each with five sections (how it works, why this way,
  try instead, where it fails, change it). The page shows the steps as
  cards, the chosen step's parts as cards that show their first sentence,
  and the chosen part's detail below in three tabs: How it works (with
  why), Known problems (where it fails), For developers (try instead,
  change it, the data layers); old `#how=` tab names still open the right
  tab. Its styles are `methodology.css` on `ui.css`. Where it fails lists open roofs from
  `data/roof_cases.json` picked by words in their defect (`tools/cases.py`
  rewrites the file when it saves), GitHub labels (open counts fetched live)
  and known limits; "Show on map" opens a roof through the address index
  (`window.solarOpenBuilding`). Change it names the files, `SOLAR_*`
  switches, tests and a `JUDGES` entry (how a change is judged). Prose holds
  no typed digits. `tests/test_methodology.py` fails when the file is stale,
  a build stage is not in it, a cited name, switch, test file, label or
  judge is not real, a case word finds no open roof, or a LINZ layer config
  names is not described in `data/source_metadata.json`
  (`tools/fetch_source_metadata.py`). `#how=<step>.<part>.<tab>` opens it.
- The same button has three more tabs. **Status** reads the live build when
  opened: `build_summary.json` and `assumptions.json` at `SITE.dataBase`,
  `dataVersion` from `site-config.js`, the deployed commit from
  `site_version.json` (written by `tools/build_static_site.py`), open issues
  from GitHub, and measured accuracy from `roadmap.json` `measures`.
  **Roadmap** is `roadmap.json` `items` (status underway / next / later, in
  priority order). `tests/test_roadmap.py` fails when a file, switch or
  methodology part an entry names is gone, or an evidence quote is no longer
  in the file it cites. Update or remove an entry in the change that moves
  it, and re-quote a measure when its ledger figure changes. **Reported issues**
  lists GitHub issues labelled `reported` (newest 100, read live), each with
  Show on map from the building id in the issue body's first-line comment.
  `#status`, `#roadmap` and `#reported` open them.
- **Reports from the map become GitHub issues.** Report an issue, Report a
  wrong layout (and its reasons) and Edit panels > Send each add one JSON
  file under `reports/new/` in the write-only bucket
  `gs://solar-potential-map-answers` (`sendReport` in `rooftop-solar.html`).
  `.github/workflows/reports-to-issues.yml` runs `tools/reports_to_issues.py`
  every 10 minutes: one issue per file, labelled `reported` plus
  `report: note` / `report: wrong layout` / `report: panel edit`, opened with
  `GITHUB_TOKEN`; the file then moves to `reports/filed/` (or
  `reports/rejected/`). The sender's words are fenced, with @mentions and
  #references broken; at most 25 are filed a run
  (`tests/test_reports_to_issues.py`). Filed reports are public and are not
  AI-written, so they carry no `ai-generated` label. A reported roof worth
  fixing is still logged with `tools/cases.py add`. Public list:
  https://github.com/rewiring-nz/nz-solar-potential/issues?q=label%3Areported
- `tests/test_reference_cases.py` and `.mjs` are worked examples checkable
  by hand (panel kWh, packing, slope, loan, rounding, an hour of solar).
  Browser checks, run on the page before a front-end release:
  `tools/contrast_check.js`, `tools/overflow_check.js`, `tools/econ_check.js`,
  `tools/text_check.js` (no "undefined"/"NaN" or "Doesn't add up" on screen),
  `tools/money_check.js` (a roof's money pill equals its card's figure),
  `tools/card_check.js` (the open card at size 0, half and density 0: no
  clipped box, the yellow box's count equals the slider's, no "No layout"
  on a roof with panels, no saving for 0 panels),
  `tools/input_check.js` (a yearly use, bill, price or panel life typed on
  the card is the one it shows and prices; a refused figure puts the field
  back; a slider moved in Assumptions & pricing is saved).
  `tools/site_checks.mjs` runs all seven on the live site at desktop and phone
  size, with the Resilience Analysis record, every request (a failed one
  included) and every script error, and the other public pages; it drives
  Chrome over the DevTools protocol, no npm packages. `--block PATTERN`
  refuses matching requests to prove a check fails. The **Live site checks**
  workflow runs it after each site deploy (once the new build is live),
  daily and on request.
- **Watchdog** (`tools/schedule_watchdog.py`, workflow `watchdog.yml`,
  hourly and on every push to main): a scheduled workflow with no run since
  it was due (grace 2 h for hourly schedules, 8 h otherwise), a scheduled
  workflow whose newest run failed, `wholesale_prices.json` more than 45 days
  old, or the live site 6 h behind main. It also starts the map reports job
  (`reports-to-issues.yml`) on each run from main, because that job's
  10-minute schedule never fired; a report is filed within the hour. Both monitors keep one open issue
  each (labels `watchdog`, `site-check`, via `tools/ci_issue.sh`) while they
  fail and close it when they pass.
- The site is published from `tools/site_assets.FRONTEND_FILES` alone,
  including `climate/era5/*.json` (`CLIMATE_FILES`, the Resilience Analysis
  data `low_solar.js` fetches). `tests/test_site_assets.py` fails when a
  published page or script quotes a tracked repo file or folder the list
  leaves out; three such files were 404 on the live site before it.
- The card's green box and the money pills show the net saving of an
  average year over the loan, in today's dollars: the mean of btReturns'
  yearly savings, less the loan repayments deflated by `econ.cpi_pct`
  (`bill_tool.js` btEvaluate `avgOver`). The loan covers what is bought on
  day one (solar, battery); the inverter (year 16) and battery (year 15,
  `battery_replace_cost_pct` 70% of today's price) are added to it when
  due, at that year's prices, and repaid by the end of the term (one past
  the term is paid in cash). Paid upfront (btReturns) they are paid in cash
  in their year. Return on investment is the paid-upfront rate;
  with a loan the card gives the net a year instead. A closed roof is priced by
  `roofMoney` in `rooftop-solar.html`, the card's own calculation on the
  panels the map shows; a roof without loaded panel tiles gets no pill.
  From zoom 13 to 16 there are no pills and the area's total adds up
  `roofMoneyEstimate`: the same bill model at the roof's size on the map,
  from its baked kWh and panel count with the area's sunny-side day shape
  (sum within 0.4% of the cards' figures, measured on 397 roofs). Below zoom
  13 it prices cells with `cellMoneyEstimate`: each cell's `mg` money groups
  (its roofs summed by sun region, size band and, for non-homes, 1 m height
  band; `money_group` in src/emit_region.py) priced as their average roof
  (within 2% of the per-roof sum in Queenstown and Wanaka at every cell
  size). Cells built before the groups existed have no `mg`, and the total
  says to zoom in.
  The map's battery price is `BATTERY_DEFAULTS.cost_per_kwh` ($900/kWh).
- Each price has its own yearly change, shown and edited under the price on
  the card (`bill_tool.js` `btPriceChanges`; `econ.peak_change_pct`,
  `offpeak_change_pct`, `peak_sell_change_pct`, `offpeak_sell_change_pct`,
  % a year, negative falls). One left unset follows the general setting
  (`elec_inflation_pct` up, `export_decline_pct` down). `btReturns` grows the
  first year's power not bought and export income by the share of each earned
  at peak hours (`btRun` `split`). The daily charge has no change: it is the
  same with and without solar, so it never enters a saving.
- `wholesale.html` (script `wholesale.js`) shows historic wholesale prices
  at FKN0331 (Frankton), CML0331 (Cromwell) and BEN2201 (Benmore): averages
  over sunlight hours (sun above a flat horizon, pvlib), peak (`economics.js`
  peak hours), overnight (11pm-7am) and all hours, each half-hour weighted
  equally, real (Stats NZ CPI all groups, latest quarter) or nominal.
  `tools/fetch_wholesale_prices.py` writes `wholesale_prices.json` (per day:
  sum and count per group) from the Electricity Authority's final energy
  prices; trading periods count half-hours from local midnight (46/50 on
  clock-change days) and the build refuses a day without every half-hour.
  `.github/workflows/wholesale-prices.yml` refreshes it monthly, fetching
  only the newest two months (older days come from the published file;
  `--full` with the raw cache in `data/wholesale/raw/` rebuilds all).
  `tests/test_wholesale.py` and `.mjs` check it. It is a comparison
  for readers who want to dig in, never an input to the bill model:
  households and businesses pay retail prices, not wholesale.
- Sunlight is calibrated to NIWA SolarView GHI in the Wakatipu basin, else the
  nearest NIWA measured-radiation station, scaled by ERA5 spatial ratios
  (`src/solar_model.py` header).
- `config.py` holds shared non-secret defaults, including
  `CLOUD_SHARED_BUILD` and `PV_ASSUMPTIONS`. Secrets such as `LINZ_API_KEY`
  go in the ignored root `.env`. Cloud profiles live in
  `~/.config/nz-solar-potential/cloud-profiles.json`.
- `site-config.js` holds per-deployment front-end settings. `bill_tool.js`
  is the pricing model; `economics.js` holds cost tiers, prices and the
  battery simulation it uses.
- The refit API exists only in `src/live_server.py`; static hosting lacks it.
- The left dashboard splits the in-view total by building type, one box
  per group under the density slider, behind a closed "Building types" toggle (Homes, Businesses, Community
  buildings, Other; `BTYPE_GROUPS` in `rooftop-solar.html`, a display merge
  of the build's `btype`; regrouping needs no rebuild; a type no group lists
  counts under the last group). In money mode each box also shows its
  group's net saving a year: the in-view money total split by group, so the
  boxes add up to it. Advanced > Export video
  (`video_export.js`) renders an MP4 tour of one group, of all buildings,
  or of one building type on its own:
  a title screen over the current view, flights to well-covered areas drawn
  at random (homes and businesses in turn for all buildings), each area's
  panels added in fill order while that group's MW counts up top left, and
  a closing screen with every group's total for the starting view. A
  video fills every roof (density 100, no household cap) whatever the
  slider is on, so its MW figures are higher than the sidebar's on Auto.
  The zoomed-out heat map (the `cells-heat-*` density surface below the
  building zooms) is off everywhere (`SHOW_ZOOMED_OUT_HEAT` in
  `rooftop-solar.html`); the roof heat map from the building zooms up stays.
  It is rendered a frame at a time
  (`maplibregl.setNow`, `map.redraw`, WebCodecs H.264, `mp4-muxer` loaded
  from unpkg on demand), and every frame waits for its map tiles.
- Individual panel economics prices every roof in the loaded building tiles,
  not only those on screen (`priceRoof`, `econPreload` in
  `rooftop-solar.html`): on-screen roofs at once, the rest in the background
  from zoom 15, nearest the centre first, kept while the pricing inputs
  stand. A roof panned into view already has its colours (measured in
  Fernhill at zoom 18.5: 280 of 288 loaded roofs priced within 250 ms, 14 on
  screen; all 15 roofs entering after a one-screen pan already priced).
- Advanced > Edit panels (`panel_editor.js`) hand-edits one roof's panels
  in the browser: click empty roof to add a panel (snapped to the face's
  grid, or laid portrait down the slope on an empty face), click or
  shift-drag to select, drag to move, Delete or the bin to remove, Cmd/Ctrl-Z
  to undo. An added or moved panel takes `sb`/`ab` from the facet under its
  centre and `sh` from the nearest build panels on that face (else the
  face's `sh`), so `generation.js` prices it like any other. Edits are kept
  per roof until the page reloads and stay on the card while that roof is
  open; nothing is written back to the build. Each edited panel carries its
  own kWh a year (`window.__panelKwh`, the per-panel sum of `genFromPanels`)
  and its place in the sunniest-first order, so Individual panel economics
  colours it like any other panel, and the preview of a panel about to be
  placed takes the colour it would have. The card's System size slider stays
  on an edited roof: it sizes the edited set, sunniest first
  (`PanelEditor.setSize`; panels taken off are parked and come back when it
  is raised).
- The map's right-click menu (long-press on touch, `context_menu.js`) offers
  Remove panels from this face (every panel whose centre is on the face under
  the pointer, a face being the facets of one tilt/direction bin), Remove
  panels in an area (a dragged box), and add/remove one panel. Each opens the
  roof in the editor without zooming and acts through its delete/add paths
  (`PanelEditor.removeFaceAt` / `clearArea` / `removeAt` / `addAt`), so it is
  one Cmd/Ctrl-Z step and the card and pills reprice through `GEN`. Edit this
  roof's panels opens the editor (`PanelEditor.editAt`) and, once edited,
  Reset this roof's panels puts the map's layout back (`resetAt`). Its 3D,
  Individual panel economics and Savings ($) items click the existing
  buttons. MapLibre already suppresses the browser's menu over the map only.
- The search box matches with `address_search.js` (rules in its header;
  `tests/test_address_search.js`): normalised words in any order, street
  abbreviations and macrons folded, a town word optional on labels without
  one, numbers in numeric order, and spelling suggestions when nothing
  matches. Its index (`addresses.json`) is every LINZ address point, labelled
  with suburb and town: `src/add_addresses.py` writes
  `data/regions/<r>/address_points.json`, `emit_region` turns it into the
  region's index (building id 0 where no emitted building holds the point; the
  page then opens the outline under the point or says LINZ has none there),
  and `combine_regions` drops duplicates from overlapping regions. Builds
  before this indexed one title per building, which left out about 13,600 of
  34,900 addresses in v85 (10 Elspeth Street, Cromwell among them);
  `tools/refresh_address_index.py` rebuilds a published version's index from
  LINZ without a rebuild.
- Advanced > Sun simulation (`sun_shadows.js`) computes shade in the
  browser for any NZ date and time by sweeping the served height tiles from
  the sun's side: the 1 m DSM from z15 up (roofs, trees, every building) and
  the 8 m district DEM below (hills), each finer level fed by the coarser.
  In 2D the shade is drawn above roofs and panels. In 3D the same sweep hands
  `buildings3d.js` the incoming shadow height per pixel, and every roof,
  wall and panel fragment below it is shaded, as is any face turned from the
  sun. Shadow tiles go one zoom past the height tiles (`finerDSM`: the
  parent tile's quarter, interpolated), so edges are computed on a grid twice
  as fine as the 1 m survey. The roof card's horizon chart draws the
  simulation's sun; dragging it, its time slider or a season button sets the
  simulation (`SunShadows.set`, `onChange`) and switches it on.
  `tests/test_sun_shadows.js` checks shadow lengths, building-on-building
  shade, hill shade through the level edge and the solstice sun altitude.
- Phone layout (under 700 px wide, `rooftop-solar.html`): search across the
  top, the Heat Map / Panel Layout switch, panel density and More along the
  bottom, and the roof card as a bottom sheet resting at peek (address, kW,
  MWh/yr and the card's own saving figure), half or full height. The map
  moves so the selected roof stays above the sheet. More holds the corner
  buttons and the disclaimer; Edit panels and Export video are not offered.
  Controls are 42 px or more and text fields 16 px (iOS zooms the page on
  focus below that). The assumptions and report dialogs live in
  `.dashboard-stack`, so a phone hides its children, never the stack.
- The panel density slider hides panels through feature state, never a
  paint-expression change: the layout source promotes `fill_rank` to the
  feature id and `applyRankStates` in `rooftop-solar.html` sets `cut` per
  rank. A data-driven paint change, `global-state` or a visibility toggle
  makes MapLibre re-parse every loaded tile (measured: 350-600 ms a step on
  4 tiles; feature state about 2 ms, no reload). It relies on `fill_rank`
  never falling as `fill_order` rises within a roof (checked on 539 roofs).
- 2D panels match the 3D look (`rooftop-solar.html`, PANEL GRID): a
  near-black blue fill (`PANEL_BASE_COLOUR`, the 3D `C.panelReal`) at 0.9
  opacity, a frame line that turns from muted blue-grey at z17 to silver
  at z19.5 and reaches its real 35 mm width close up, and each panel's cell
  lines computed in the browser from the panels in view in the loaded layout
  tiles (`buildPanelGrid`, geojson source `panel-grid`, layers
  `panels-cells` and `panels-split` from z19.5 and `panels-rows` from z21).
  The lines carry their panel's properties and share its `cut` state, so the
  density slider, economics filters, building-type filters and the editor's
  exclusion treat them as the panel. Measured at z20 in Wānaka: 152 of 152
  panels on screen gridded, 44 of 44 at 20% density, a 16 ms rebuild on
  `moveend`.
- The map canvas is drawn at no more than 1.5 device pixels per CSS pixel on
  a tablet (touch screen, short side 600 CSS px or more) and 2 elsewhere
  (`MapNavigation.pixelRatio` in `map_navigation.js`, read by
  `mapPixelRatio` in `rooftop-solar.html` at load and on resize;
  `tests/test_map_navigation.js`). On a 1480 x 924 view at a device ratio of
  2 the canvas falls from 5.47 to 3.08 megapixels. Laptops and desktops at 2
  or under are unchanged. `?quality=full` draws every device pixel. Frame
  times on a tablet have not been measured: the Mac it was checked on is not
  limited by pixels drawn.
- On wide screens the roof card takes the all-buildings dashboard's place:
  opening a roof slides the dashboard out to the left and the card in where
  it was, and the search box and corner buttons move to the card's right edge
  (`body.panel-open`, `.side-panel.leaving` in `rooftop-solar.html`).
- The map zooms out no further than the view that fits New Zealand
  (`limitToNZ`). Zoomed out, cells holding built roofs glow yellow
  (`built-heat-*` on the cells' `cellpts`), fading out by zoom 12; a view
  holding nothing of the build says the area is not mapped yet (`#zoom-hint`).
  Advanced > Street names adds LINZ Basemaps' label style (text layers only).
- A plain visit opens on **Find your roof** (`#find-roof` in
  `rooftop-solar.html`): the map dimmed, the page's own search box mid-screen
  (`.addr-search.hero`), Browse the map and a close button. The first search
  ends it and the box slides to its corner. A link naming a place, roof or
  dialog (`?lat`, `?b`, `?mapbbox`, a hash) skips it, as does `?find=0`.
- The selection spotlight (the dimming around a selected building) fades
  out while every selected building is off screen and returns when one is
  back in view (`focusBox` in `rooftop-solar.html`).
- `map_layers.js` and `map_layers.css` provide the shared Build data legend,
  catalogue layer styling and aerial/OpenStreetMap switch. Build data combines
  area status and layer controls, orders source layers by relevance to area
  builds, and omits solar-analysis layers and the unfetched regional DEM; its source
  and derived catalogue layers toggle independently and support feature-attribute
  queries. `rooftop-solar.html` retains the simple map's analysis modes;
  `preview.html` redirects to it. Source and derived catalogue entries are
  grouped by function, not by region or run; one layer can combine several
  regional files. The source inventory includes council/build regions,
  building outlines, LiDAR, DSM, aerial/reference imagery and the 8 m DEM.
  The shared facet style encodes aspect as hue and slope as saturation, with a
  compass legend in both catalogue-based layers and the rooftop map.

Last checked against the code: 2026-10-28.

The national candidate-area snapshot is maintained in
[Areas](docs/data-maintainers/areas.md), regenerated by `tools/list_areas.py`
from LINZ locality attributes using the pipeline's region-id helpers.
It excludes lakes and inland bays, matching `tools/find_area.py` defaults;
it does not certify building presence or survey coverage.

**Roof fit and the placement warning.** `tools/roof_fit.py` scores each built
roof against the 1 m survey surface (a face fits when 70% of its samples are
within 0.3 m of its plane; a roof is flagged when over 20% of it is on
failing faces or under no face). The emit step writes the region's flagged
roofs to `data/out/<region>/roof_fit.json`, the combine joins them into the
served `data/roof_fit.json`, and the building panel warns that panel
placement may not be accurate. It is a caution to the reader and the agent's
measure, not a verdict: it changes no layout and decides nothing in a build.
Each roof is read from whichever region's `dsm_mosaic.tif` holds it, because
a region owns roofs its own raster does not reach; a roof no raster holds is
not scored. First served in v97 (4 Dec 2026): 7,327 of 44,716 roofs.

**Prism roofs read from their section (`SOLAR_PRISM_ROOF`, off by default).**
`src/prism_roof.py` projects a roof's returns onto the axis across the
building, fits the broken line that explains them, and makes one face per
piece; a roof is a prism when 85% of its returns lie within 0.25 m of that
line. The section's faces replace a reading only when they explain 10
points more of the returns than its faces do. Two entry points:
`tools/line_reader_faces.py` applies it to the reader's own faces at read
time, and `tools/prism_pass.py <region> --out <dir>` applies it to whichever
reading leads a roof already read (0.1 s a roof, no reader), writing a
readings folder for `SOLAR_STUDENT_FACES_DIR`. A doc marked `"prism":
{"prism": true}` leads every other reading, the paid reader's included
(`vision_roof.prism_leads`): the four places that encode which reading
leads (`roof_partition.selected_doc`, `register_imagery._reading_shifts`,
`vision_roof.reading_path`, `build_keys.reading_hash`) all ask it. Not
reviewed blind by the owner; not in `tools/reader_build.sh`.

**A page is on the live site only if `tools/site_assets.py` lists it.** The
"Publish static site" workflow replaces the whole-repository Pages build a few
minutes after each push to `main`, so a page checked straight after a push
can be gone ten minutes later: check after that workflow has finished.

**Roof Improvement Game.** `rate_roofs.html` is generated, not hand-edited
(answers, robot lines and round size are constants in the tool; the examples
sheet is `--examples`; zoom needs each roof's `_p2`/`_d2` pictures at 1280 px):
`tools/rate_game.py sample` and `render` run on the build VM (they read
`data/out` and `data/regions`), `page` writes the file, and the pictures go to
`gs://solar-potential-map-tiles/rate/<set>/`. A new set is a new set name:
answers in a browser are keyed by it. Answers arrive in the write-only
bucket `gs://solar-potential-map-answers` (`tools/rate_game.py fetch`). The public's answers are opinion, to be
weighed against the markup and the owner's verdicts
(`tools/rate_game.py tally`); a pinned roof worth fixing is logged with
`tools/cases.py add`.

## Open questions

- What provenance record should go with each published data version?
- Should containerisation follow local workflow measurements? See
  [ADR 0001](docs/maintainers/decisions/0001-containerisation-strategy.md).
- How are pilot root inputs created or symlinked into `data/regions/pilot/`
  on a fresh checkout?
- Should `src/live_server.py` support region outputs, or stay limited to the
  root pilot inputs?
