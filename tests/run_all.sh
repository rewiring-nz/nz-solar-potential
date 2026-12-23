#!/bin/bash
# Every check this repo has, in one command. Run before a push.
#
#   ./tests/run_all.sh          # everything
#   ./tests/run_all.sh --fast   # skip the synthetic-region build and the
#                               # golden tests (a minute or more each)
#
# Exit status is non-zero if any check fails, so it works as a pre-push hook.
#
# What each one is for:
#   pure         arithmetic you cannot see -- aspect conventions, the horizon
#                codec, lookup binning, the derate. Mutation-checked.
#   economics    the money maths: self-consumption split, savings, payback.
#                Untestable until 1 Sep, when it was pulled out of preview.html
#                -- which is how a 2.4x error in the yearly figure survived
#                long enough to be spotted on the map.
#   deprecations the class that nearly removed shapely.vectorized from under
#                the geometry core on a routine dependency upgrade.
#   imports      every src module imports, and every positional call matches
#                the def it resolves to. On 22 Sep a signature change left a
#                caller passing four arguments to a two-argument function.
#   ridge snap   the shared-ridge snap on synthetic gables and hips.
#   roof levels  lower roof levels become faces; decks and clutter do not.
#   small obj    vents read as crisp contrast, stains do not; edge-drop width.
#   xref         every import of a repo name, including inside functions and
#                in tools/, still resolves -- what a deletion breaks first.
#   region ids   LINZ locality ids <council>/<town>/<suburb>, nested region
#                directories, and the outline filter. Offline.
#   cloud        profile validation, target confirmation, and profile routing.
#   synthetic    the whole district build on a made-up eight-roof region,
#                fingerprinted against tests/synthetic/reference.json. Runs
#                anywhere (no LiDAR needed); about a minute.
#   diagram      the architecture page names 78 functions and constants. This
#                fails if any has moved or changed value, because a diagram
#                that drifts is worse than none -- a reviewer trusts it.
#   golden       pins what segmentation currently produces for the 28
#                ground-truth buildings, so a refactor cannot move geometry
#                unnoticed. Needs local region data; skips without it.
set -u
cd "$(dirname "$0")/.."
PY=.venv/bin/python
FAST=0
[ "${1:-}" = "--fast" ] && FAST=1

fail=0
run() {
  echo ""
  echo "=== $1 ==="
  shift
  "$@" || fail=1
}

run "pure functions"        $PY tests/test_pure.py
if command -v node >/dev/null 2>&1; then
  for t in economics workings generation bill_tool bill_inputs low_solar_battery low_solar_fog reference_cases wholesale; do
    run "$t (js)"           node tests/test_$t.mjs
  done
  run "map layer legend (js)" node tests/test_map_layers.js
  run "map page navigation (js)" node tests/test_map_navigation.js
  run "pipeline progress (js)" node tests/test_pipeline_progress.js
  run "pipeline raster preview (js)" node tests/test_pipeline_raster_preview.js
  run "pipeline area tree (js)" node tests/test_pipeline_tree.js
  run "address search (js)" node tests/test_address_search.js
  run "household cap ends on a block (js)" node tests/test_home_cut.js
  run "sun shadows (js)" node tests/test_sun_shadows.js
else
  echo ""; echo "=== economics: SKIPPED (no node) ==="
fi
run "deprecated APIs"       $PY tests/test_no_deprecations.py
run "imports and arity"     $PY tests/test_imports_and_arity.py
run "cloud profiles"        $PY tests/test_cloud_profiles.py
run "production gate coverage" $PY tests/test_predeploy_check.py
run "cloud preview publishing" $PY tests/test_publish_preview.py
run "version pruning keeps milestones" $PY tests/test_publish_prune.py
run "static documentation"  $PY tests/test_render_docs.py
run "canonical map links"   $PY tests/test_canonical_map_links.py
run "ridge snap"            $PY tests/test_ridge_snap.py
run "terrain ground"        $PY tests/test_terrain_ground.py
run "seam steps"            $PY tests/test_seam_steps.py
run "seam fixes"            $PY tests/test_seam_fixes.py
run "roof levels"           $PY tests/test_roof_levels.py
run "small obstructions"    $PY tests/test_small_obstructions.py
run "geometry stages"       $PY tests/test_geometry_stage.py
run "image lean"            $PY tests/test_register_imagery.py
run "reading drawing frame" $PY tests/test_reading_shift_frame.py
run "demolished buildings"  $PY tests/test_demolished.py
run "money groups"          $PY tests/test_money_groups.py
run "identical roofs, outline fit" $PY tests/test_repeat_roofs.py
run "reading referee switch" $PY tests/test_reading_referee.py
run "drawn outline"         $PY tests/test_hand_outline.py
run "drawn existing solar"  $PY tests/test_drawn_solar.py
run "ingest keeps outlines" $PY tests/test_ingest_outline.py
run "plane refresh"         $PY tests/test_plane_refresh.py
run "face weld"             $PY tests/test_face_weld.py
run "combine assumptions"   $PY tests/test_combine_assumptions.py
run "map layer catalogue"   $PY tests/test_map_layer_catalog.py
run "sunken regions"        $PY tests/test_sunken.py
run "staircases"            $PY tests/test_staircase.py
run "plant decks"           $PY tests/test_plant_decks.py
run "no-LiDAR surface"      $PY tests/test_synthesize_dsm.py
run "installer rules"       $PY tests/test_installer_rules.py
run "shading split"         $PY tests/test_shading_split.py
run "photo roof shape"      $PY tests/test_photo_shape.py
run "structured roofs"       $PY tests/test_structured_roof.py
run "face straighten"        $PY tests/test_face_straighten.py
run "face rectify"           $PY tests/test_face_rectify.py
run "face steps"             $PY tests/test_face_steps.py
run "trim keeps courtyards"  $PY tests/test_trim_keeps_holes.py
run "fill order by orientation" $PY tests/test_order_by_orientation.py
run "obstruction planes"     $PY tests/test_obstruction_planarity.py
run "racking"                $PY tests/test_racking.py
run "project secrets"       $PY tests/test_project_secrets.py
run "xref"                  $PY tests/test_xref.py
run "output contract"       $PY tests/test_output_contract.py
run "deploy gate"           $PY tests/test_predeploy_gate.py
run "markup benchmark sets" $PY tests/test_markup_benchmark.py
run "case register"         $PY tests/test_cases.py
run "case sheets"           $PY tests/test_cases_sheet.py
run "roof edge straightening" $PY tests/test_line_graph.py
run "quickstart reporting"   $PY tests/test_quickstart_reporting.py
run "local task queue"       $PY tests/test_local_queue.py
run "region ids, LINZ localities" $PY tests/test_region_ids.py
run "LINZ council GeoPackages, locality defaults" $PY tests/test_linz_exports.py
run "national area catalogue" $PY tests/test_list_areas.py
run "blind review scoring"  $PY tests/test_score_review.py
run "roof benchmark fetch"  $PY tests/test_roof_benchmark.py
run "LERC raster dependencies" $PY tests/test_s3_rasters.py
run "WFS reply at the cap is split" $PY tests/test_wfs_split.py
run "acquisition geometry" $PY -m unittest tests.test_acquisition_geometry
run "raster acquisition planning" $PY -m unittest tests.test_raster_acquisition_plan
run "raster metadata freshness" $PY -m unittest tests.test_raster_freshness
run "raster source selection" $PY -m unittest tests.test_raster_source_selection
run "imagery survey index" $PY -m unittest tests.test_imagery_survey_index
run "indexed native imagery" $PY -m unittest tests.test_imagery_tiles
run "raster job handoff"   $PY -m unittest tests.test_raster_plan_handoff
run "raster region planning" $PY -m unittest tests.test_raster_region_plan
run "raster planning CLI" $PY -m unittest tests.test_raster_plan_cli
run "regional fetch selection" $PY -m unittest tests.test_fetch_region_selection
run "regional raster merge" $PY -m unittest tests.test_fetch_raster_merge
run "survey run pinning" $PY -m unittest tests.test_survey_run_pinning
run "raster cached preparation" $PY -m unittest tests.test_raster_prepare
run "regional raster execution" $PY -m unittest tests.test_raster_regional_execution
run "packed raster provenance" $PY -m unittest tests.test_pack_raster_provenance
run "raster build invalidation" $PY -m unittest tests.test_raster_invalidation
run "raster cache"          $PY -m unittest tests.test_raster_cache
run "raster cache configuration" $PY -m unittest tests.test_raster_cache_config
run "national DSM map preview" $PY -m unittest tests.test_national_dsm_preview
run "raster disk forecast"  $PY -m unittest tests.test_raster_disk_plan
run "raster disk reservations" $PY -m unittest tests.test_raster_reservations
run "raster job supervision" $PY -m unittest tests.test_raster_job_supervisor
run "quickstart map preview" $PY tests/test_quickstart_map.py
run "shared build plan"     $PY tests/test_build_plan.py
run "pipeline web panel data" $PY tests/test_pipeline_web_data.py
run "pipeline web panel jobs" $PY tests/test_pipeline_web_jobs.py
run "council candidates"      $PY tests/test_council_candidates.py
run "pipeline per-area queue" $PY tests/test_pipeline_web_batch.py
run "pipeline web panel server" $PY tests/test_pipeline_web_server.py
run "pipeline area catalogue, status" $PY tests/test_pipeline_web_catalog.py
run "regional staging"       $PY tests/test_regional_staging.py
run "cloud staging"          $PY tests/test_cloud_staging.py
run "local releases"         $PY tests/test_local_releases.py
run "local release HTTP"     $PY tests/test_local_release_web.py
run "pipeline web panel cloud" $PY tests/test_pipeline_web_cloud.py
run "dynamic LINZ source discovery" $PY tests/test_surveys.py
run "per-region pinned sources"   $PY tests/test_region_pins.py
run "two-survey surface merge"     $PY tests/test_merge_surfaces.py
run "clone scripts, locality ids"  $PY tests/test_split_scripts.py
run "source planner"               $PY tests/test_plan_sources.py
run "array order, equal sun"       $PY tests/test_array_sun_band.py
run "finer near-field shade"       $PY tests/test_near_shade_fine.py
run "wide DEM holds terrain"       $PY tests/test_dem_wide_terrain.py
run "stage warnings are kept"      $PY tests/test_stage_warning.py
run "roof fit against the survey"  $PY tests/test_roof_fit.py
run "a prism roof read from its section"  $PY tests/test_prism_roof.py
run "the LiDAR moved onto the photo after a read"  $PY tests/test_lidar_move.py
run "the public rate-a-roof page"  $PY tests/test_rate_game.py
run "diagram vs code"       $PY tools/check_diagram.py
run "methodology vs code"   $PY tests/test_methodology.py
run "roadmap vs code"       $PY tests/test_roadmap.py
run "reference cases"        $PY tests/test_reference_cases.py
run "wholesale prices"       $PY tests/test_wholesale.py
run "the public rate-a-roof page"  $PY tests/test_rate_game.py
run "map reports become safe public issues"  $PY tests/test_reports_to_issues.py
if [ $FAST -eq 0 ]; then
  run "synthetic region"    $PY tests/synthetic/run.py
  run "golden buildings"    $PY -W ignore tests/test_golden.py
else
  echo ""
  echo "=== synthetic region + golden buildings: SKIPPED (--fast) ==="
fi

echo ""
if [ $fail -eq 0 ]; then
  echo "all checks passed"
else
  echo "SOME CHECKS FAILED -- see above"
fi
exit $fail
