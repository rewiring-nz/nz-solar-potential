"use strict";
const assert = typeof require === "function" ? require("node:assert/strict") : {
  match(value, pattern) { if (!pattern.test(value)) throw new Error("Missing " + pattern + " in " + value); },
  doesNotMatch(value, pattern) { if (pattern.test(value)) throw new Error("Unexpected " + pattern + " in " + value); },
  equal(value, expected) { if (value !== expected) throw new Error(value + " !== " + expected); },
};
const R = typeof require === "function" ? require("../pipeline_raster_preview.js") : globalThis.PipelineRasterPreview;
const MapLayers = typeof require === "function" ? require("../map_layers.js") : globalThis.MapLayers;

const assets = [
  { item_id: "CC11", collection_id: "national", asset_key: "visual", cache_state: "cached",
    size_bytes: 432269026, regions: ["council/town/one", "council/town/two"] },
  { item_id: "<script>", collection_id: "other", asset_key: "visual", cache_state: "missing",
    size_bytes: null, regions: ["<img>"] },
  { item_id: "CC12", collection_id: "national", asset_key: "visual", cache_state: "unversioned" },
  { item_id: "CC13", collection_id: "national", asset_key: "visual", cache_state: "unknown" },
  { item_id: "CC14", collection_id: "national", asset_key: "visual", cache_state: "recovery_required" },
];
const html = R.renderAssetList(assets, 2);
assert.match(html, /5 native tile\(s\) in estimate 2/);
assert.match(html, /Cached and validated/);
assert.match(html, /Missing/);
assert.match(html, /Unversioned; requires transfer/);
assert.match(html, /Not inspected/);
assert.match(html, /Recovery required/);
assert.match(html, /council\/town\/one, council\/town\/two/);
assert.match(html, /different estimates may list the same tile/i);
assert.match(html, /&lt;script&gt;/);
assert.match(html, /&lt;img&gt;/);
assert.doesNotMatch(html, /<script>|<img>/);
assert.equal(R.renderAssetList([], 1), "");
const layers = R.mapLayers(assets.map((asset) => Object.assign({ bbox_wgs84: [170, -45, 171, -44] }, asset)));
assert.equal(layers.length, 1);
assert.equal(layers[0].data.features.length, 5);
assert.equal(layers[0].data.features[0].properties.regions, "council/town/one, council/town/two");
assert.equal(layers[0].data.features[4].properties.state, "recovery_required");
assert.equal(layers[0].data.features[4].properties.display_state, "attention");
assert.equal(layers[0].data.features[1].properties.display_state, "missing");
assert.equal(layers[0].group, "source");
assert.equal(layers[0].data.features[0].geometry.coordinates[0][0][0], 170);
assert.equal(MapLayers.validCatalogue({ version: 1, layers }).layers.length, 1);
const photo = { ...assets[0], bbox_wgs84: [170, -45, 171, -44],
  uses: [{ region: "one", role: "imagery", layer_id: 123118 }] };
const reference = { ...photo, item_id: "reference", cache_state: "missing",
  uses: [{ region: "one", role: "reference_imagery", layer_id: 999 }] };
const dsm = { ...photo, item_id: "dsm", uses: [{ region: "one", role: "dsm", layer_id: 122082 }] };
const selected = R.imageryMapLayers([photo, reference, dsm, photo]);
assert.equal(selected.length, 1);
assert.equal(selected[0].data.features.length, 2);
assert.equal(selected[0].data.features[1].properties.roles, "reference_imagery");
assert.equal(selected[0].data.features[0].properties.imagery_layers, "123118");
assert.equal(selected[0].data.features[0].properties.display_state, "selected-present");
assert.equal(MapLayers.validCatalogue({ version: 1, layers: selected }).layers.length, 1);
const selectedDsm = R.dsmMapLayers([dsm, photo]);
assert.equal(selectedDsm.length, 1);
assert.equal(selectedDsm[0].id, "source-dsm-selected");
assert.equal(selectedDsm[0].data.features.length, 1);
assert.equal(selectedDsm[0].data.features[0].properties.dsm_layers, "122082");
assert.equal(MapLayers.validCatalogue({ version: 1, layers: selectedDsm }).layers.length, 1);
const feature = (name, properties = {}) => ({ type: "Feature", geometry: selected[0].data.features[0].geometry,
  properties: { name, bounds: [170, -45, 171, -44], ...properties } });
const local = { layers: [
  { id: "source-native-imagery", representation: "footprint", data: { features: [
    feature("reference", { collection_id: reference.collection_id, asset_key: "visual", status: "cached" }),
    feature("old", { collection_id: "other", asset_key: "visual" }),
  ] } },
  { id: "source-imagery", representation: "footprint", data: { features: [feature("photo mosaic")] } },
  { id: "source-reference-imagery", representation: "footprint", data: { features: [feature("reference mosaic")] } },
  { id: "source-lidar", representation: "footprint", data: { features: [] } },
] };
const refreshed = R.imageryMapLayers([photo, reference], local);
assert.equal(refreshed[0].data.features.length, 5);
assert.equal(refreshed[0].data.features[0].properties.display_state, "mosaic");
assert.equal(refreshed[0].data.features[1].properties.display_state, "reference");
assert.equal(refreshed[0].data.features[2].properties.display_state, "other");
assert.equal(refreshed[0].data.features[3].properties.display_state, "selected-not-shown");
assert.equal(refreshed[0].data.features[4].properties.display_state, "selected-present");
assert.equal(refreshed[0].data.features[4].properties.status, "cached");
assert.equal(refreshed[0].data.features[4].properties.extent_kind, "stac_item_extent");
assert.equal(refreshed[0].bounds.join(","), "170,-45,171,-44");
const shared = R.imageryMapLayers([photo, { ...photo, uses: [
  { region: "two", role: "reference_imagery", layer_id: 999 },
] }, { ...photo, collection_id: "another-survey" }]);
assert.equal(shared[0].data.features.length, 2);
assert.equal(shared[0].data.features[0].properties.regions, "one, two");
assert.equal(shared[0].data.features[0].properties.roles, "imagery, reference_imagery");
const combined = R.catalogueLayers(local, [photo, reference]);
assert.equal(combined.length, 2);
assert.equal(combined[0].categories.property, "status");
assert.equal(combined[1].id, "source-imagery-all");
assert.equal(R.imageryMapLayers([dsm])[0].representation, "metadata");
assert.equal(R.imageryMapLayers([])[0].representation, "metadata");
assert.equal(R.imageryMapLayers([], { layers: [local.layers[1]] })[0].defaultVisible, false);
const combinedDsm = R.catalogueLayers(local, [dsm]);
assert.equal(combinedDsm.some(layer => layer.id === "source-dsm-selected"), true);
console.log("pipeline raster preview tests passed");
