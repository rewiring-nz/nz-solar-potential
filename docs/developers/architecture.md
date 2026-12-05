# Architecture

Data flow and module responsibilities for developers. For command delegation,
machine boundaries and build-engine differences, use
[tooling and execution](tooling-execution.md). For validation tools and review
rules, use the [reviewer's guide](reviewers-guide.md).

## What it is

A Python geospatial pipeline and a static MapLibre map. The pipeline turns
LINZ building outlines, LiDAR, elevation models and aerial imagery into
per-building roof faces, panel layouts and yields. The map (`preview.html`)
reads the published tiles and does the money maths in the browser.

## Data flow

This is a conceptual producer/consumer view, not a launcher call graph or
an exact stage schedule. Vision is optional in the local pipeline and a
separate preparation step for district builds.

```mermaid
flowchart TB
  LINZ[(LINZ source datasets)] --> Fetch[[fetch_data / fetch_regions]]
  Fetch --> Inputs[(data/regions/name)]
  Inputs --> Vision[[predict_faces: SAM / line detector / LiDAR candidates + scorer]]
  Vision --> Selected[(data/selected_faces/id.json)]
  Selected --> Segment
  Inputs --> OutlineFit[[outline_fit: district pre-plan]]
  OutlineFit --> Fitted[(outline_fit.json)]
  Fitted --> Segment
  Inputs --> Repeat[[repeat_roofs: district pre-plan]]
  Selected --> Repeat
  Repeat --> Repeated[(data/repeat_faces/id.json)]
  Repeated --> Segment
  Labels[(data/roof_labels.json - hand-drawn markup)] --> Segment
  Inputs --> Segment[[roof segmentation: markup > repeat/selected faces > LiDAR partition/skeleton]]
  Segment --> Detect[[obstruction detection]]
  Detect --> Fit[[panel fitting and gates]]
  Fit --> Layouts[(per-region panel_layouts.geojson)]
  Layouts --> Demolished[[demolished: district photo screen and optional API referee]]
  Demolished --> Derive[[derive_solar_potential]]
  Layouts --> Derive
  Derive --> Horizon[[confidence and building horizons]]
  Horizon --> Heat[[build_heatmap_raster]]
  Heat --> Emit[[emit_region: per-region tiles, cells, detail, summary]]
  Derive --> Emit
  Emit --> Combine[[combine_regions]]
  Combine --> Outputs[(served set: PMTiles, cells, detail, heat-map tiles)]
  Outputs --> Map([preview.html])
```

Cylinders are data, subroutine boxes are scripts or stages, the rounded node
is the map. Per-region intermediates stay separate from the combined served
set; no root-level merged solar-potential GeoJSON is required by the map.
Outline-fit/repeated-roof precomputation and demolition screening are
district-path additions; local and worker orchestration do not run them.
Those builds can still read existing outline-fit/repeated-roof sidecars.
The direct layout-to-derive edge represents paths without demolition screening.

## Module boundaries

Local publication is separate from build execution. `tools/regional_staging.py`
copies a built region's emitted output into an independently verified, frozen
staged copy. `tools/council_candidates.py` consumes an explicit Build data
locality selection and freezes, combines and verifies a self-contained
selected-set candidate, including terrain and candidate-scoped markup. The same
candidate contract runs locally and on the shared Developer VM. A candidate is
selection-complete, not council-complete. `tools/local_releases.py` assembles an isolated site
using the frozen-input combine mode, records comparisons/approvals and atomically
switches local state. The authenticated web panel exposes the same operations.
Complete-region replacements carry forward unrelated active regions. Staging and
release stores do not mutate working outputs or cloud deployments.
`tools/cloud_staging.py` separately submits verified local staging copies to a
private, immutable cloud prefix. It does not assemble, approve or activate a
cloud release; the submission manifest is written only after remote object
verification.
See [Build data](../data-maintainers/web-pipeline.md) for generation checks,
retention, capability limits and recovery.

- `config.py`: model constants, source layer IDs, regions, exclusions, and
  the PV assumptions shown in the UI (`PV_ASSUMPTIONS`).
- `src/fetch_data.py`, `src/fetch_regions.py`: fetch inputs.
- `src/region_ids.py`: region id rules. An id is its path under
  `data/regions/` and `data/out/`: a LINZ locality
  `<council>/<town>/<suburb>` or a legacy `config.REGIONS` name.
  `list_regions` walks both shapes; `file_slug` flattens an id for markers
  and logs.
- `src/localities.py`, `tools/find_area.py`: LINZ NZ Suburbs and Localities
  lookup. `prepare` writes a locality's attribute-matched building outlines
  and `locality.json` (LINZ attributes, bbox) into `data/regions/<id>/`.
- `src/region_build.py`: region paths, and assigns each outline to exactly
  one region; a locality owns the buildings LINZ assigns to it. Region-aware
  tools use its path helpers.
- The pilot is special: its inputs start in `data/`, but
  `area_paths("pilot")` resolves to `data/regions/pilot/`. A fresh checkout
  needs the pilot inputs prepared there.
- `src/roof_segmentation.py`, `src/roof_partition.py`, `src/roof_skeleton.py`:
  roof faces. Hand-drawn markup takes precedence over repeated/selected faces
  and the LiDAR fallback; review gates are in the
  [reviewer's guide](reviewers-guide.md#roof-geometry-two-paths).
- `src/preflight.py` declares stage inputs; `src/run_stage.py` records
  completion and checks freshness for callers requesting marker-based skips.
- `src/build_layout_geojson.py`, `src/gate_panels.py`,
  `src/rerank_layouts.py`: fit, gate and rank panels.
- `src/derive_solar_potential.py`: building totals are summed from the
  layouts, never recomputed.
- `src/building_horizon.py`, `src/bake_building_horizons.py`: 72-bin
  horizon per building (`horizon_b64`, `horizon_beam_pct`) from the 8 m DEM
  and the 1 m DSM.
- `src/emit_region.py` writes each region's tiles, cells, detail, heat-map
  tiles, addresses and summary under `data/out/<region>/`.
  `src/combine_regions.py` joins regions into the served set without
  loading the district into memory. `src/output_contract.py` fixes the
  names the map reads. It also writes `data/map_layers.json` from the exact
  selected emitted regions and PMTiles in that served set. Local source-cache
  footprints are provided by `src/map_layer_catalog.py` through the
  token-authenticated pipeline API, or by the loopback preview server
  (`tools/pipeline_serve.py`) at `GET /data/local_map_layers.json`, which is
  computed per request and never written to `data/`. Local council GeoPackages
  remain source/calculation caches. Council crop polygons are small GeoJSON
  source-coverage shapes; there are no separate council building-outline display
  caches. Build data lists source layers that its own workflow can acquire or
  prepare. Raster tile/header extents remain
  rectangular because they describe assets rather than vector geometry. Neither
  local source catalogue is published with map data; `tools/deploy_from_vm.sh`
  pulls `map_layers.json` only when the VM's served set has one. Footprint
  features carry `layer_id`, `status`
  (`cached`, `cached_subset`, `built`, `emitted`), source/format fields and
  data-relative `cached_path` values for attribute popups; never absolute paths.
  `src/merge_regions.py` is retired; nothing ships from it.
- `src/outline_fit.py`, `src/repeat_roofs.py`: fitted footprints and consensus
  readings for matching roof surfaces. `src/demolished.py` screens changed
  roofs, with an optional paid API; [authorization and limits](../data-maintainers/dataset-operations.md#demolition-screening).
- `src/run_district_build.sh`: district orchestration and per-building
  incremental planning (`src/build_keys.py`).
- `tools/pipeline.py`: local single-region orchestration and cloud
  dispatch; `quickstart.sh` is its compatibility wrapper.
- `tools/pipeline_webui/server.py`: token-authenticated local control API.
  `GET /api/layers?source=local` describes only cached local source footprints
  and available regional vectors; developer and published targets explicitly
  report that local cache data is unavailable without fetching remote data.
- `src/local_queue.py`, `tools/pipeline_queue.py`: loopback coordination,
  JSON task persistence and subprocess workers for that local executor.
  One worker is the default. Different regional tasks can run concurrently in
  one checkout, while duplicate-region claims and shared map fan-in remain
  serialised. The existing GCS fleet queue is not yet migrated to this protocol.
- `tools/remote_build.sh`: shared-VM sync, district build, gate and optional
  publication; also called directly by the GitHub build workflow.
- `src/build_region.sh`, `src/worker.sh`, `src/gcs_queue.py`: regional worker
  build, queue ownership and regional publication. See
  [scale architecture](../maintainers/scale-architecture.md).
- `src/render_building_debug.py`, `src/render_top_movers.py`: debug cards
  and build-over-build diffs.
- `preview.html`: the map. `src/live_server.py` adds a local-only refit
  endpoint; keep it in step with the static build.
- `site-config.js`: per-deployment settings (data version and URL, default
  view, site name, towns in search).
- `bill_tool.js` prices every roof (household load, time-of-use prices,
  savings, payback). `economics.js` holds cost tiers, rates and the battery
  day simulation. `generation.js` and `workings.js` build each displayed
  figure and its breakdown. Each has a Node test in `tests/`.

## Principles

- Build from versioned code, config and source data.
- Metres in NZTM2000 (EPSG:2193); WGS84 (EPSG:4326) only for map output.
- Keep regions independent during heavy processing, to bound memory and
  allow resume.
- Generated data is a contract: change producer and consumer together.
- Make randomness deterministic, so a building's output does not depend on
  build order.
- Judge layouts by renders against the photo as well as by geometry checks.
