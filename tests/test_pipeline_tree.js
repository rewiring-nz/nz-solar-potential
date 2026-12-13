"use strict";
// Region tree for the Build data page: run with `node tests/test_pipeline_tree.js`.
const assert = require("node:assert/strict");
const T = require("../pipeline_tree.js");

const catalog = [
  { region: "qldc/queenstown/fernhill", linz_id: 2, name: "Fernhill", type: "Suburb", town: "Queenstown",
    council: "Queenstown-Lakes District", ta_slug: "qldc", town_slug: "queenstown", buildings: 1200,
    bbox: [168.62, -45.05, 168.63, -45.04], area_km2: 1.2 },
  { region: "qldc/queenstown/sunshine-bay", linz_id: 1, name: "Sunshine Bay", type: "Suburb", town: "Queenstown",
    council: "Queenstown-Lakes District", ta_slug: "qldc", town_slug: "queenstown", buildings: 249,
    bbox: [168.61, -45.05, 168.62, -45.04], area_km2: 0.8 },
  { region: "akl/auckland/ponsonby", linz_id: 9, name: "Ponsonby", type: "Suburb", town: "Auckland",
    council: "Auckland", ta_slug: "akl", town_slug: "auckland", buildings: 4000,
    bbox: [174.74, -36.86, 174.75, -36.85], area_km2: 2 },
];
const cell = "qldc/queenstown/fernhill/grid-0123456789abcdef";
const grids = {
  "qldc/queenstown/fernhill": { grid_size: 2, parent_linz_id: 2, built_cells: 1, active_cells: 0,
    cells: { r00c00: { region: cell, buildings: 600, built: true } } },
};

const tree = T.buildTree(catalog, ["pilot", "qldc/queenstown/sunshine-bay", cell], grids);
assert.deepEqual(tree.nodes.map((n) => n.name), ["Auckland", "Queenstown-Lakes District", "Other local areas"]);
assert.equal(tree.nodes[2].id, T.OTHER_ID);
assert.deepEqual(tree.nodes[2].children.map((c) => c.id), ["pilot"], "grid ids and catalogue ids are not 'other'");
assert.equal(T.breadcrumb(tree, "qldc/queenstown/sunshine-bay"), "Queenstown-Lakes District › Queenstown");
const fernhill = tree.leaves.get("qldc/queenstown/fernhill");
assert.equal(fernhill.children.length, 1);
assert.equal(tree.leaves.get(cell).kind, "cell");
assert.equal(tree.leaves.get(cell).grid_id, "r00c00");
assert.equal(T.breadcrumb(tree, cell), "Queenstown-Lakes District › Queenstown › Fernhill");
assert.deepEqual(T.leavesOf(tree.nodes[1]).map((l) => l.id), [cell, "qldc/queenstown/sunshine-bay"],
  "a gridded locality selects through its cells");

const all = () => true;
assert.equal(T.checkState(tree.nodes[1], new Set(), all), "none");
assert.equal(T.checkState(tree.nodes[1], new Set([cell]), all), "some");
assert.equal(T.checkState(tree.nodes[1], new Set([cell, "qldc/queenstown/sunshine-bay"]), all), "all");
assert.equal(T.checkState(tree.nodes[1], new Set([cell]), (l) => l.id === cell), "all", "only visible leaves count");

assert.ok(T.matchesQuery(tree, tree.leaves.get("akl/auckland/ponsonby"), "auck pons"));
assert.ok(!T.matchesQuery(tree, tree.leaves.get("akl/auckland/ponsonby"), "queenstown"));
assert.ok(T.matchesQuery(tree, tree.leaves.get("qldc/queenstown/sunshine-bay"), "lakes"));

assert.equal(T.autoGridSize(5000), null);
assert.equal(T.autoGridSize(12001), 2);
assert.equal(T.autoGridSize(100000), 3);
assert.equal(T.autoGridSize(5e6), 10);
assert.equal(T.roughSeconds(100, { fixed_overhead_s: 60, seconds_per_building: 2 }), 260);
assert.equal(T.roughSeconds(null, { fixed_overhead_s: 60, seconds_per_building: 2 }), null);

const ok = { status: "succeeded", target: "local", include_imagery: true, at: "2026-10-01" };
const base = { built: true, built_at: "2026-10-01", history: [ok], options: { include_imagery: true } };
const view = (status, target = "local", remote) => T.rowView(status, remote, target);
assert.equal(T.lifecycle(view({})), "none");
assert.equal(T.lifecycle(view(base)), "built");
assert.equal(T.lifecycle(view({ ...base, history: [{ ...ok, job_status: "succeeded",
  final_combine: { status: "not needed" },
  preview: { status: "succeeded", preview_url: "/preview" } }] })), "built");
assert.equal(T.lifecycle(view({ ...base, history: [{ ...ok, job_status: "failed",
  preview: { status: "failed", error: "candidate assembly failed" } }] })), "failed");
const preparing = { ...ok, job_status: "running", preview: { status: "running" } };
const legacyFailure = { ...ok, job_status: "failed",
  final_combine: { status: "failed", error: "different PV assumptions" } };
assert.equal(T.lifecycle(view({ ...base, history: [preparing] })), "building");
assert.equal(T.lifecycle(view({ ...base, history: [legacyFailure] })), "failed",
  "historical jobs without a ready locality preview retain their failure");
assert.equal(T.lifecycle(view({ ...base, history: [{ ...ok, job_status: "running" }] })), "building",
  "regional success waits for locality preview preparation to begin");
for (const status of ["running", "failed", "cancelled", "interrupted"]) {
  const ready = view({ ...base, history: [{ ...ok, job_status: status,
    finalisation_status: status, final_combine: { status },
    candidate: { status }, preview: { status: "succeeded", preview_url: "/preview" } }] });
  assert.equal(T.lifecycle(ready), "built",
    "combined map progress or failure does not downgrade a ready locality");
}
for (const status of ["failed", "cancelled", "interrupted"]) {
  assert.equal(T.lifecycle(view({ ...base, history: [{ ...ok, job_status: "failed",
    preview: { status } }] })), "failed", "an unsuccessful locality preview is failed");
}
assert.equal(T.lifecycle(view({ ...base, history: [{ ...ok, job_status: "succeeded",
  final_combine: { status: "succeeded" }, candidate: { status: "succeeded" } }] })), "built");
assert.equal(T.lifecycle(view({ ...base, history: [{ ...legacyFailure, status: "failed" }] })), "failed",
  "a regional failure is not a finalisation failure");
assert.equal(T.lifecycle(view({ ...base, history: [{ ...legacyFailure, target: "developer" }] })), "built");
assert.equal(T.lifecycle(view({ ...base, history: [{ ...ok, job_status: "succeeded",
  finalisation_status: "failed", candidate: { status: "blocked" } }] })), "built",
  "another job's selection failure does not downgrade this locality");
assert.equal(T.lifecycle(view({ ...base, history: [{ ...ok, job_status: "failed",
  finalisation_status: "succeeded", candidate: { status: "succeeded" } }] })), "failed",
  "without a ready locality preview, later selection success does not erase this job's failure");
assert.equal(T.lifecycle(view({ ...base, history: [{ status: "running" }, ok] })), "building");
assert.equal(T.lifecycle(view({ ...base, history: [{ status: "queued", target: "local" }, ok] })), "building");
assert.equal(T.lifecycle(view({ ...base, history: [{ status: "failed" }, ok] })), "failed");
assert.equal(T.lifecycle(view({ ...base, history: [{ status: "cancelled" }, ok] })), "built");
assert.equal(T.lifecycle(view({ ...base, staged: { built_at: "2026-10-01" } })), "built", "legacy local copies are not cloud staging");
assert.equal(T.lifecycle(view({ ...base, staged: { built_at: "2026-09-01" } })), "built", "a newer build is not staged yet");
assert.equal(T.lifecycle(view({ ...base, live: "r3" })), "built", "a local release is not production");
assert.equal(T.lifecycle(view({ ...base, history: [{ status: "running", target: "developer" }] })), "built",
  "attempts on another target do not move the local state");
assert.equal(T.lifecycle(view({ history: [{ status: "running", target: "developer" }] }, "developer", {})), "building");
assert.equal(T.lifecycle(view({}, "developer", { state: "built" })), "built");
assert.equal(T.lifecycle(view({}, "published", { state: "built", data_version: 7 })), "published");

const staged = [
  { region_id: "pilot", staging_id: "old", staged_at: "2026-01-01", summary: { n: 1 } },
  { region_id: "pilot", staging_id: "new", staged_at: "2026-02-01", summary: { n: 2 } },
  { region_id: "other", staging_id: "other", staged_at: null },
];
let staging = T.stagingRegions(staged);
assert.deepEqual(staging.get("pilot").versions.map((v) => v.staging_id), ["new", "old"]);
assert.equal(T.lifecycle(view({}, "staging", staging.get("pilot"))), "staged");
assert.equal(view({}, "staging", staging.get("pilot")).n, 2);
assert.equal(T.lifecycle(view({}, "staging")), "none");
staging = T.stagingRegions(staged, new Map([["pilot", "old"]]));
assert.equal(view({}, "staging", staging.get("pilot")).selected_id, "old");
assert.equal(view({}, "staging", staging.get("pilot")).n, 1);
staging = T.stagingRegions(staged.filter((v) => v.staging_id !== "old"), new Map([["pilot", "old"]]));
assert.equal(view({}, "staging", staging.get("pilot")).selected_id, "new", "removed version is not selected");
assert.equal(T.lifecycle(view({}, "developer", staging.get("pilot"))), "none",
  "cloud staging does not change Developer status");
assert.equal(T.stagingClass(view({}, "staging", staging.get("pilot"))), "staged-unknown");
const staleStaging = T.stagingRegions([{region_id: "pilot", staging_id: "s",
  freshness: {code: "stale", assumptions: "current", sources: "unknown"}}]);
assert.equal(T.stagingClass(view({}, "staging", staleStaging.get("pilot"))), "staged-stale");
assert.equal(T.stagingClass(view({}, "staging")), "none");
const pinned = [{region_id: "pilot", staging_id: "a", source_manifest_sha256: "sha-a", staged_at: "2026-01-01"},
  {region_id: "pilot", staging_id: "b", source_manifest_sha256: "sha-b", staged_at: "2026-02-01"}];
assert.deepEqual(T.stagingSelection(pinned, new Map([["pilot", "a"]]), new Set(["pilot"])),
  [{staging_id: "a", source_manifest_sha256: "sha-a"}]);
assert.throws(() => T.stagingSelection(pinned, new Map(), new Set(["missing"])), /refresh the inventory/);
const legacy = [{region_id: "pilot", staging_id: "legacy", importable: false}];
assert.equal(T.lifecycle(view({}, "staging", T.stagingRegions(legacy).get("pilot"))), "staged");
assert.equal(view({}, "staging", T.stagingRegions(legacy).get("pilot")).importable, false);
assert.throws(() => T.stagingSelection(legacy, new Map(), new Set(["pilot"])), /upload it again/);

const pass = (key, v) => T.passesFilters(v, T.lifecycle(v), new Set([key]));
assert.ok(pass("built", view(base)));
assert.ok(!pass("built", view({ ...base, history: [legacyFailure] })));
assert.ok(pass("failed", view({ ...base, history: [legacyFailure] })));
assert.ok(pass("active", view({ ...base, history: [preparing] })));
assert.ok(!pass("built", view({ ...base, history: [preparing] })));
assert.ok(!pass("built", view({})));
assert.ok(pass("never", view({})));
assert.ok(pass("with-imagery", view(base)));
assert.ok(!pass("no-imagery", view(base)));
assert.ok(pass("stale", view({ ...base, stale: true })));
assert.ok(T.passesFilters(view(base), "built", new Set()), "no filter passes everything");

const items = catalog.map((c) => ({ leaf: c, view: { built_at: c.buildings === 249 ? "2026-10-02" : null, latest: null },
  state: "none" }));
assert.equal(items.slice().sort(T.SORTS.completed)[0].leaf.name, "Sunshine Bay");
assert.equal(items.slice().sort(T.SORTS.buildings)[0].leaf.name, "Ponsonby");
assert.equal(T.STATES.every((s) => T.STATE_COLOURS[s] && T.STATE_LABELS[s]), true);

console.log("pipeline tree tests passed");
