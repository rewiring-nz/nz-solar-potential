"use strict";
const assert = typeof require === "function" ? require("node:assert/strict") : {
  match(value, pattern) { if (!pattern.test(value)) throw new Error("Missing " + pattern + " in " + value); },
  doesNotMatch(value, pattern) { if (pattern.test(value)) throw new Error("Unexpected " + pattern + " in " + value); },
  equal(value, expected) { if (value !== expected) throw new Error(value + " !== " + expected); },
};
const P = typeof require === "function" ? require("../pipeline_progress.js") : globalThis.PipelineProgress;

const job = {
  job_id: "abc", target: "local", status: "running",
  regions: ["christchurch-city/christchurch/christchurch-central", "x/y/riccarton"],
  current_stage: "Building panel layouts", area_number: 1,
  current_region: "christchurch-city/christchurch/christchurch-central",
  progress: 0.42, progress_known: true, elapsed_s: 1080, eta_s: 1500,
  last_activity_at: 195,
  approved: { estimate_totals: { buildings: 420, download_gb: 1.25, disk_gb: 3.5 } },
};
let html = P.renderProgress(job, 200);
assert.match(html, /value="42"/);
assert.match(html, /aria-label="Build progress for Christchurch Central, Christchurch \+ 1 more"/);
assert.match(html, /Approximately 42%/);
assert.match(html, /Building panel layouts · Area 1 of 2/);
assert.match(html, /Elapsed 18 min · About 25 min remaining \(estimate\)/);
assert.match(html, /Last activity 5 s ago/);

html = P.renderProgress({ ...job, status: "queued", queue_position: 2, estimated_total_s: 720 });
assert.doesNotMatch(html, /<progress|Elapsed|remaining/);
assert.match(html, /Queued #2 · Waiting for the local lane/);
assert.match(html, /Estimated runtime 12 min/);
assert.match(P.renderProgress({ ...job, target: "developer", status: "queued" }), /cloud lane/);

html = P.renderProgress({ ...job, progress_known: false });
assert.match(html, /<progress/);
assert.doesNotMatch(html, /value=|Approximately|42%/);
assert.match(html, /Progress not yet measurable/);
html = P.renderProgress({ ...job, waiting: "CLI lock", current_stage: "Waiting for workspace" });
assert.doesNotMatch(html, /<progress|remaining/);
assert.match(html, /CLI lock/);

html = P.renderProgress({ ...job, eta_s: 0, eta_overdue: true });
assert.match(html, /Taking longer than estimated/);
assert.doesNotMatch(html, /0 s remaining/);
html = P.renderProgress({ ...job, progress: 1, current_stage: "Combining map outputs" });
assert.match(html, /value="99"/);
assert.doesNotMatch(html, /100%/);
for (const status of ["failed", "cancelled", "interrupted"]) {
  html = P.renderProgress({ ...job, status, progress: 1 });
  assert.doesNotMatch(html, /<progress|100%|remaining|Last activity/);
  assert.match(html, /Stopped at approximately 99%/);
  html = P.renderQueueCard({ ...job, status }, false, true, 200);
  assert.match(html, /View error \/ log/);
  assert.doesNotMatch(html, /data-q=|Open preview/);
}
html = P.renderProgress({ ...job, status: "succeeded", progress: 1 });
assert.match(html, /value="100"/);
assert.match(html, /Duration 18 min/);
assert.doesNotMatch(html, /remaining|Last activity/);
assert.doesNotMatch(P.renderQueueCard({ ...job, status: "succeeded" }, false, true),
  /Open locality preview/, "historical jobs without a frozen preview do not open the mutable map");
html = P.renderQueueCard({
  ...job, status: "succeeded",
  local_previews: {
    "x/y/one": { region: "x/y/one", status: "succeeded",
      preview_url: "/council-candidates/one/rooftop-solar.html" },
  },
}, false, true);
assert.match(html, /Open locality preview/);
assert.match(html, /\/council-candidates\/one\/rooftop-solar\.html/);
assert.match(html, /Locality preview: succeeded · One, Y/);
html = P.renderQueueCard({
  ...job,
  status: "succeeded",
  candidate_preview_url: "/council-candidates/candidate/rooftop-solar.html",
  candidate: { status: "succeeded", candidate_id: "candidate" },
}, false, true);
assert.match(html, /Selected-set candidate:/);
assert.match(html, /Open candidate map/);
assert.match(html, /\/council-candidates\/candidate\/rooftop-solar\.html/);
html = P.renderQueueCard({
  ...job, status: "failed", runs: [{ status: "succeeded" }],
  final_combine: { status: "failed", phase: "combine", error: "different PV assumptions <test>" },
  candidate: { status: "succeeded", candidate_id: "candidate" },
  candidate_preview_url: "/council-candidates/candidate/rooftop-solar.html",
}, false, true);
assert.match(html, /Regional outputs: built/);
assert.match(html, /Map finalisation: failed · combine/);
assert.match(html, /different PV assumptions &lt;test&gt;/);
assert.doesNotMatch(html, /<test>/);
assert.match(html, /Open candidate map/);
html = P.renderFinalisation({ final_combine: { status: "succeeded" },
  candidate: { status: "failed", error: "candidate terrain unavailable" } });
assert.match(html, /Map finalisation: succeeded/);
assert.match(html, /Selected-set candidate: failed/);
assert.match(html, /candidate terrain unavailable/);
assert.match(P.renderQueueCard(job, true, true), /data-map-region="christchurch-city\/christchurch\/christchurch-central"/);
assert.match(P.renderQueueCard(job, true, true), /aria-label="Show Christchurch Central, Christchurch on map"/);
assert.doesNotMatch(P.renderQueueCard(job, true, true), />Map:/);
assert.match(P.renderQueueCard(job, true, true), /data-map-region="x\/y\/riccarton"/);
assert.match(P.renderQueueCard(job, true, true), /data-running="true">Cancel/);
assert.doesNotMatch(P.renderQueueCard(job, true, false), /data-q=/);
html = P.renderQueueCard(job, true, true);
assert.match(html, /^<details class="qrow running" data-qjob="abc">/);
assert.match(P.renderQueueCard(job, true, true, 200, true), /data-qjob="abc" open>/);
assert.match(html, /<summary[^]*data-running="true">Cancel[^]*<\/summary>/);
assert.match(html, /420 buildings · 1\.3 GB download · 3\.5 GB disk/);
assert.match(P.renderQueueCard({ ...job, status: "queued" }, false, true), /Queued · 1\.3 GB/);
assert.equal(P.queueSummary(job), "42% · 25 min left");
assert.equal(P.queueSummary({ ...job, status: "queued", queue_position: 2, estimated_total_s: 720 }), "Queued #2 · ≈ 12 min");
assert.equal(P.queueSummary({ ...job, status: "failed" }), "Failed · 18 min");
assert.equal(P.queueSummary({ ...job, progress_known: false, eta_s: null }), "Building panel layouts");
// Finished jobs render as the same one-line history rows, with a finish time and no Remove button.
const finished = { ...job, status: "succeeded", finished: "2026-11-14T07:41:00Z" };
assert.match(P.finishedLabel(finished), /^\d{1,2} \w+ \d\d:\d\d$/);
assert.equal(P.finishedLabel({}), "");
html = P.renderQueueCard(finished, false, false);
assert.match(html, /<summary[^]*title="2026-11-14T07:41:00Z"[^]*<\/summary>/);
assert.doesNotMatch(html, /data-q=/);
assert.doesNotMatch(html, /<span class="qsum">Succeeded/);
assert.match(html, /data-job="abc"/);
assert.doesNotMatch(P.renderQueueCard(job, true, true), /title="2026/);
assert.match(P.renderAreaTitles(job), /Christchurch Central, Christchurch/);
assert.match(P.renderAreaTitles(job), /data-map-region="x\/y\/riccarton"/);
assert.equal(P.jobTitle({ regions: ["x/queenstown/sunshine-bay/grid-abcdef"] }),
  "Sunshine Bay, Queenstown (grid selection)");
const areaJobs = [
  { job_id: "queued", target: "local", status: "queued",
    regions: ["queenstown-lakes-district/queenstown/sunshine-bay/grid-0123456789abcdef"] },
  { job_id: "running-other-target", target: "developer", status: "running",
    regions: ["queenstown-lakes-district/queenstown/sunshine-bay"] },
];
assert.equal(P.matchingJobsForRegion(areaJobs, [
  { job_id: "recent", target: "local", status: "succeeded",
    regions: ["queenstown-lakes-district/queenstown/sunshine-bay"] },
], "queenstown-lakes-district/queenstown/sunshine-bay", "local")[0].job_id, "queued");
assert.equal(P.matchingJobsForRegion([], [
  { job_id: "recent", target: "local", status: "succeeded",
    regions: ["queenstown-lakes-district/queenstown/sunshine-bay"] },
], "queenstown-lakes-district/queenstown/sunshine-bay", "local")[0].job_id, "recent");

html = P.renderQueueCard({ ...job, regions: ["<script>"], current_stage: "<img>",
  preview_url: "javascript:alert(1)", reports: [{ region: "<img>", url: "//evil.test" }] }, true, true);
assert.doesNotMatch(html, /<script>|<img>|javascript:|href="\/\/evil/);
assert.match(html, /&lt;img&gt;/);

const staging = { operation_id: "local", action: "stage_batch", status: "running",
  value: { regions: ["x/y/one", "x/y/two"] }, phase: "staging",
  region_id: "x/y/two", completed_regions: 1, region_count: 2 };
assert.match(P.renderStagingLane([], new Set()), /Staging <span class="muted">· idle<\/span>/);
html = P.renderStagingLane([staging], new Set());
assert.match(html, /Staging <span class="muted">· running separately<\/span>/);
assert.match(html, /data-staging-task="local" open>/);
assert.doesNotMatch(P.renderStagingLane([staging], new Set(["local"])), /data-staging-task="local" open>/);
html = P.renderStagingCard(staging, true);
assert.match(html, /Local staging/);
assert.match(html, /1 of 2 areas/);
assert.match(html, /<progress max="2" value="1"/);
assert.match(html, /Progress for this phase, not the whole task/);
assert.match(html, /Current area: x\/y\/two/);
html = P.renderStagingCard({ ...staging, completed_regions: 2 }, true);
assert.match(html, /value="2"/);
assert.doesNotMatch(html, /Local staging set updated/);

const upload = { operation_id: "remote", action: "cloud_submit", status: "running",
  value: { upload_summary: { staging: [{ staging_id: "id", region_id: "x/y/one" }] } },
  staging_id: "id", phase: "uploading", uploaded_artifacts: 2, artifact_count: 5 };
html = P.renderStagingCard(upload, true);
assert.match(html, /Uploading artifacts for this area · 2 of 5 artifacts/);
assert.match(html, /<progress max="5" value="2"/);
assert.match(html, /Current area 1 of 1: x\/y\/one/);
html = P.renderStagingCard({ ...upload, phase: "verifying_remote", verification_step: "final",
  verified_artifacts: 1 }, true);
assert.match(html, /Final remote artifact check · 1 of 5 artifacts/);
assert.match(html, /<progress max="5" value="1"/);
html = P.renderStagingCard({ ...upload, phase: "verifying_local" }, true);
assert.match(html, /<progress max="100"\s+aria-label/);
assert.doesNotMatch(html, / value=/);
html = P.renderStagingCard({ ...upload, status: "succeeded" }, false);
assert.match(html, /not approved or deployed/);
assert.doesNotMatch(html, /<progress/);
html = P.renderStagingCard({ ...upload, status: "failed", error: "<img>" }, false);
assert.match(html, /&lt;img&gt;/);
assert.match(html, /retry the same staged version/);
html = P.renderStagingCard({ ...upload, action: "cloud_submit_builds", status: "failed" }, true);
assert.match(html, /retry creates new objects/);
assert.doesNotMatch(html, /<img>|<progress/);
const cloudImport = { operation_id: "import", action: "cloud_import", status: "running",
  phase: "importing", value: { staging_id: "abc" } };
html = P.renderStagingCard(cloudImport, true);
assert.match(html, /Import from cloud staging/);
assert.match(html, /Importing and verifying cloud artifacts/);
assert.match(P.renderStagingCard({ ...cloudImport, status: "succeeded" }, false),
  /Imported and verified; not selected or deployed/);
console.log("pipeline progress presentation tests passed");
globalThis.pipelineProgressTestsPassed = true;
