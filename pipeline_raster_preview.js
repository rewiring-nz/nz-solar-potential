// Presentation of the inspected raster assets in an estimate.
(function (root) {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const states = {
    cached: "Cached and validated",
    missing: "Missing",
    invalid: "Invalid cached copy",
    superseded: "Source changed",
    unversioned: "Unversioned; requires transfer",
    recovery_required: "Recovery required",
    unknown: "Not inspected",
  };
  function sourceLayerOrder(entry) {
    if (entry.group !== "source") return entry.order || 0;
    if (entry.id === "source-imagery-all") return 100;
    if (entry.id === "dsm-preview") return 90;
    if (entry.id === "source-dsm-selected") return 85;
    if (entry.id === "source-native-raster") return 80;
    if (entry.id === "source-council-outlines") return 70;
    if (entry.id === "source-council-areas") return 60;
    if (entry.id === "source-dsm" || entry.id === "source-imagery") return 50;
    if (entry.id === "source-reference-imagery") return 40;
    if (entry.id === "source-lidar") return 20;
    if (entry.id === "source-terrain-dem-requested") return -5;
    if (entry.id === "source-terrain-dem") return -10;
    return 0;
  }
  function renderAssetList(assets, batchNumber) {
    if (!Array.isArray(assets) || !assets.length) return "";
    const rows = assets.map((asset) => {
      const state = states[asset.cache_state] || "Unknown state";
      const bytes = Number.isSafeInteger(asset.size_bytes) && asset.size_bytes > 0
        ? `${asset.size_bytes.toLocaleString()} bytes` : "Unknown";
      const regions = Array.isArray(asset.regions) ? asset.regions.join(", ") : "";
      return `<tr><td>${esc(asset.item_id)}</td><td>${esc(asset.collection_id)} / ${esc(asset.asset_key)}</td>
        <td>${esc(state)}</td><td>${esc(bytes)}</td><td>${esc(regions)}</td></tr>`;
    }).join("");
    return `<details><summary>Inspect ${assets.length} native tile(s) in estimate ${esc(batchNumber)}</summary>
      <p class="muted">Snapshot only; cached tiles are not reserved. Tile bounds do not establish valid-pixel coverage.
      Different estimates may list the same tile.</p>
      <table><tr><th>Tile</th><th>Collection / asset</th><th>Cache state</th><th>Source size</th><th>Areas</th></tr>
      ${rows}</table></details>`;
  }
  function mapLayers(assets) {
    const categories = [
      { value: "cached", label: "Cached and validated", colour: "#15803d" },
      { value: "missing", label: "Missing", colour: "#dc2626" },
      { value: "attention", label: "Attention", colour: "#d97706" },
    ];
    const features = (assets || []).map((asset) => {
      const [west, south, east, north] = asset.bbox_wgs84;
      return {
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [[[west, south], [east, south],
          [east, north], [west, north], [west, south]]] },
        properties: { name: asset.item_id, layer_id: "dsm-preview",
          collection: asset.collection_id, asset: asset.asset_key, state: asset.cache_state,
          display_state: asset.cache_state === "cached" ? "cached" :
            asset.cache_state === "missing" ? "missing" : "attention",
          size_bytes: asset.size_bytes, regions: (asset.regions || []).join(", ") },
      };
    });
    return features.length ? [{
      id: "dsm-preview", label: "National DSM tiles in view", group: "source",
      representation: "footprint", colour: "#d97706", defaultVisible: true,
      categories: { property: "display_state", values: categories },
      description: "National DSM tiles intersecting the map view, not necessarily required by a build. Rectangles are item extents, not valid-pixel coverage. Cache state is a snapshot, not a reservation. Select Query and click a tile for details.",
      data: { type: "FeatureCollection", features },
    }] : [];
  }
  function imageryMapLayers(assets, catalogue) {
    const sourceLayers = (catalogue?.layers || []).filter(layer =>
      ["source-native-imagery", "source-imagery", "source-reference-imagery"].includes(layer.id));
    const downloaded = new Map(sourceLayers.filter(layer => layer.id === "source-native-imagery")
      .flatMap(layer => layer.data.features)
      .map(feature => [JSON.stringify([feature.properties.collection_id,
        feature.properties.name, feature.properties.asset_key]), feature]));
    const unique = new Map();
    for (const asset of assets || []) {
      const uses = (asset.uses || []).filter(use => ["imagery", "reference_imagery"].includes(use.role));
      if (!uses.length) continue;
      const key = JSON.stringify([asset.collection_id, asset.item_id, asset.asset_key]);
      const existing = unique.get(key);
      unique.set(key, { ...asset, uses: [...(existing?.uses || []), ...uses] });
    }
    const features = [];
    for (const layer of sourceLayers) {
      if (layer.representation === "metadata") continue;
      for (const feature of layer.data.features) {
        const key = JSON.stringify([feature.properties.collection_id,
          feature.properties.name, feature.properties.asset_key]);
        if (layer.id === "source-native-imagery" && unique.has(key)) continue;
        const category = layer.id === "source-native-imagery" ? "other" :
          layer.id === "source-reference-imagery" ? "reference" : "mosaic";
        features.push({ ...feature, properties: { ...feature.properties,
          layer_id: "source-imagery-all", display_state: category } });
      }
    }
    for (const [key, asset] of unique) {
      const [w, s, e, n] = asset.bbox_wgs84;
      const cached = downloaded.get(key);
      const present = catalogue ? Boolean(cached) : asset.cache_state === "cached";
      features.push({ type: "Feature", geometry: { type: "Polygon",
        coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]] },
      properties: { ...cached?.properties, name: asset.item_id, layer_id: "source-imagery-all",
        collection_id: asset.collection_id, asset_key: asset.asset_key,
        extent_kind: "stac_item_extent", bounds: asset.bbox_wgs84,
        ...(cached ? { cached_header_bounds: cached.properties.bounds } : {}),
        display_state: present ? "selected-present" : "selected-not-shown",
        estimate_cache_state: asset.cache_state, size_bytes: asset.size_bytes,
        regions: [...new Set(asset.uses.map(use => use.region))].join(", "),
        roles: [...new Set(asset.uses.map(use => use.role))].join(", "),
        imagery_layers: [...new Set(asset.uses.map(use => use.layer_id))].join(", ") } });
    }
    const description = "Imagery and reference photo extents, including tiles pinned to the latest estimate " +
      "in this page and prepared regional rasters. Rectangles are not photos or valid-pixel coverage. " +
      "Local tile presence is based on cache headers, not an integrity or freshness check.";
    if (!features.length) return [{
      id: "source-imagery-all", label: "Imagery", group: "source", representation: "metadata",
      description: description + " No imagery extents are currently available.", colour: "#be185d",
    }];
    const priority = { mosaic: 0, reference: 0, other: 1, "selected-not-shown": 2, "selected-present": 2 };
    features.sort((a, b) => priority[a.properties.display_state] - priority[b.properties.display_state]);
    const bounds = features.reduce((extent, feature) => {
      const box = feature.properties.bounds;
      return [Math.min(extent[0], box[0]), Math.min(extent[1], box[1]),
        Math.max(extent[2], box[2]), Math.max(extent[3], box[3])];
    }, [Infinity, Infinity, -Infinity, -Infinity]);
    return [{
      id: "source-imagery-all", label: "Imagery", group: "source",
      representation: "footprint", colour: "#be185d",
      defaultVisible: unique.size > 0 || downloaded.size > 0, description, bounds,
      categories: { property: "display_state", values: [
        { value: "selected-not-shown", label: "Selected: not shown in local cache", colour: "#f9a8d4" },
        { value: "selected-present", label: "Selected: present locally", colour: "#db2777" },
        { value: "other", label: "Other downloaded tiles", colour: "#be185d" },
        { value: "mosaic", label: "Prepared aerial raster", colour: "#a78bfa" },
        { value: "reference", label: "Prepared reference raster", colour: "#38bdf8" },
      ] },
      data: { type: "FeatureCollection", features },
    }];
  }
  function dsmMapLayers(assets, catalogue) {
    const downloaded = new Map(
      (catalogue?.layers || []).filter(layer => layer.id === "source-native-raster")
        .flatMap(layer => layer.representation === "footprint" ? layer.data.features : [])
        .map(feature => [JSON.stringify([feature.properties.collection_id,
          feature.properties.name, feature.properties.asset_key]), feature]));
    const selected = new Map();
    for (const asset of assets || []) {
      const uses = (asset.uses || []).filter(use => use.role === "dsm");
      if (!uses.length) continue;
      const key = JSON.stringify([asset.collection_id, asset.item_id, asset.asset_key]);
      selected.set(key, { ...asset, uses: [...(selected.get(key)?.uses || []), ...uses] });
    }
    const features = [...selected].map(([key, asset]) => {
      const cached = downloaded.get(key);
      const [west, south, east, north] = asset.bbox_wgs84;
      return {
        type: "Feature",
        geometry: { type: "Polygon", coordinates: [[[west, south], [east, south],
          [east, north], [west, north], [west, south]]] },
        properties: {
          ...cached?.properties,
          name: asset.item_id,
          layer_id: "source-dsm-selected",
          collection_id: asset.collection_id,
          asset_key: asset.asset_key,
          extent_kind: "stac_item_extent",
          bounds: asset.bbox_wgs84,
          display_state: asset.cache_state === "missing" ? "missing" :
            cached || asset.cache_state === "cached" ? "present" : "attention",
          estimate_cache_state: asset.cache_state,
          size_bytes: asset.size_bytes,
          regions: [...new Set(asset.uses.map(use => use.region))].join(", "),
          dsm_layers: [...new Set(asset.uses.map(use => use.layer_id))].join(", "),
        },
      };
    });
    return features.length ? [{
      id: "source-dsm-selected", label: "DSM tiles selected by estimate", group: "source",
      representation: "footprint", colour: "#d97706", defaultVisible: true,
      description: "National DSM tiles selected by the latest build estimate. " +
        "Cache state is a snapshot and item rectangles are not valid-pixel coverage. " +
        "Use Query to compare source and locality details.",
      categories: { property: "display_state", values: [
        { value: "missing", label: "Selected: missing locally", colour: "#dc2626" },
        { value: "attention", label: "Selected: inspect cache state", colour: "#f59e0b" },
        { value: "present", label: "Selected: present locally", colour: "#0ea5e9" },
      ] },
      data: { type: "FeatureCollection", features },
    }] : [];
  }
  function catalogueLayers(catalogue, assets) {
    return [
      ...catalogue.layers.filter(layer =>
        !["source-native-imagery", "source-imagery", "source-reference-imagery"].includes(layer.id))
        .map(layer => layer.id === "source-council-areas" ? {
          ...layer, label: "Cached build-region bounding boxes",
          description: layer.representation === "metadata"
            ? "No cached build-region bounding boxes are available in this catalogue. Area status shows locality boundaries separately."
            : layer.description + " Area status shows locality boundaries separately.",
        } : layer.id !== "source-lidar" || layer.representation === "metadata" ? layer : {
          ...layer, categories: { property: "status", values: [
            { value: "cached", label: "Full cached tile", colour: "#7c3aed" },
            { value: "cached_subset", label: "Packed subset", colour: "#c4b5fd" },
          ] },
        }),
      ...dsmMapLayers(assets, catalogue),
      ...imageryMapLayers(assets, catalogue),
    ];
  }
  const api = { renderAssetList, mapLayers, dsmMapLayers, imageryMapLayers, catalogueLayers, sourceLayerOrder };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.PipelineRasterPreview = api;
})(globalThis);
