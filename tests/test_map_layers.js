(async function () {
  "use strict";
  const M = typeof require === "function" ? require("../map_layers.js") : globalThis.MapLayers;
  const P = typeof require === "function" ? require("../pipeline_raster_preview.js") : globalThis.PipelineRasterPreview;
  let passed = 0;
  const failures = [];
  function assert(condition, message) { if (!condition) throw new Error(message); }
  async function test(name, run) {
    try { await run(); passed++; console.log("PASS " + name); }
    catch (error) { failures.push(name + ": " + error.message); console.error("FAIL " + name, error); }
  }
  class MapStub {
    constructor() {
      this.sources = new Map();
      this.layers = [
        { id: "satellite" }, { id: "linz-aerial" },
        { id: "analysis-anchor" }, { id: "selection" },
      ];
    }
    getSource(id) { return this.sources.get(id); }
    addSource(id, source) { assert(!this.sources.has(id), "duplicate source"); this.sources.set(id, source); }
    removeSource(id) { this.sources.delete(id); }
    getLayer(id) { return this.layers.find(layer => layer.id === id); }
    addLayer(layer, before) {
      assert(!this.getLayer(layer.id), "duplicate layer");
      this.layers.push(layer);
      if (before) this.moveLayer(layer.id, before);
    }
    removeLayer(id) { this.layers = this.layers.filter(layer => layer.id !== id); }
    moveLayer(id, before) {
      const layer = this.getLayer(id);
      this.removeLayer(id);
      const at = before ? this.layers.findIndex(layer => layer.id === before) : this.layers.length;
      assert(at >= 0, "missing anchor");
      this.layers.splice(at, 0, layer);
    }
    setLayoutProperty(id, key, value) {
      const layer = this.getLayer(id);
      layer.layout = Object.assign(layer.layout || {}, { [key]: value });
    }
  }
  const fc = { type: "FeatureCollection", features: [] };
  const footprint = (id, group) => ({ id, group, label: id, representation: "footprint", data: fc });
  const catalogue = layers => ({ version: 1, layers, warnings: [] });
  const legend = () => {
    const control = new M.Legend({ beforeId: "analysis-anchor" });
    control.map = new MapStub();
    return control;
  };
  await test("legend orders panels above outlines above heatmap", () => {
    const entries = M.sorted([
      { id: "heatmap", group: "analysis", label: "Heat map" },
      { id: "outlines", group: "analysis", kind: "building", label: "Outlines" },
      { id: "panels", group: "analysis", kind: "panel", label: "Panels" },
      { id: "source", group: "source", label: "Source" },
      { id: "basemap", group: "basemap", label: "Basemap" },
      { id: "derived", group: "derived", label: "Derived" },
    ]);
    assert(entries.map(e => e.id).join() === "panels,outlines,heatmap,derived,source,basemap", "incorrect stack");
  });
  await test("build legend prioritises area status and changing sources without changing paint order", () => {
    const entries = [
      { id: "source-terrain-dem", label: "Terrain", group: "source" },
      { id: "source-council-outlines", label: "Council", group: "source" },
      { id: "source-imagery-all", label: "Selected", group: "source" },
      { id: "source-native-raster", label: "Cached", group: "source" },
      { id: "dsm-preview", label: "DSM view", group: "source" },
      { id: "localities", label: "Area status", group: "operations" },
    ];
    const display = M.sorted(entries, ["operations", "source", "derived", "analysis", "basemap"], P.sourceLayerOrder);
    assert(display.map(e => e.id).join() ===
      "localities,source-imagery-all,dsm-preview,source-native-raster,source-council-outlines,source-terrain-dem",
    "build legend source priority is wrong");
    assert(M.sorted(entries)[0].group === "source", "build display priority changed the shared paint order");
  });
  await test("safe URLs retain tile placeholders and deployment prefix", () => {
    assert(M.safeURL("data/tiles/{z}/{x}/{y}.png", "https://example.org/v2/") ===
      "https://example.org/v2/data/tiles/{z}/{x}/{y}.png", "bad tile URL");
    for (const url of ["../secret", "%2e%2e/secret", "/absolute", "https://elsewhere/a", "//elsewhere/a", "\\secret"]) {
      let rejected = false;
      try { M.safeURL(url, "https://example.org/"); } catch (error) { rejected = true; }
      assert(rejected, "accepted unsafe URL " + url);
    }
  });
  await test("catalogue validation accepts source metadata and rejects unknown schema and duplicate IDs", () => {
    const metadata = catalogue([{ id: "source-dem", label: "Regional DEM", group: "source",
      representation: "metadata", description: "Not cached." }]);
    M.validCatalogue(metadata);
    for (const data of [{}, { version: 2, layers: [] },
      catalogue([footprint("same", "source"), footprint("same", "source")]),
      catalogue([{ ...footprint("bad", "source"), categories: { property: "status", values: [
        { value: "same", label: "One", colour: "#123" },
        { value: "same", label: "Two", colour: "#456" },
      ] } }])]) {
      let rejected = false;
      try { M.validCatalogue(data); } catch (error) { rejected = true; }
      assert(rejected, "accepted invalid catalogue");
    }
  });
  await test("datasets are lazy and stack remains correct in reverse toggle order", async () => {
    const control = legend();
    control.setCatalogue(catalogue([footprint("source", "source"), footprint("derived", "derived")]), "https://example.org/");
    assert(control.map.sources.size === 0, "loaded hidden data");
    await control.datasets.get("derived").entry.setVisible(true);
    await control.datasets.get("source").entry.setVisible(true);
    const ids = control.map.layers.map(layer => layer.id);
    assert(ids.indexOf("dataset-source-line") < ids.indexOf("dataset-derived-fill"), "source above derived");
    assert(ids.indexOf("dataset-derived-line") < ids.indexOf("analysis-anchor"), "derived above analysis");
    assert(ids.indexOf("satellite") < ids.indexOf("dataset-source-fill"), "source below basemap");
    await control.datasets.get("source").entry.setVisible(false);
    assert(control.map.getLayer("dataset-source-line").layout.visibility === "none", "not hidden");
    assert(control.map.getLayer("selection"), "removed selection");
  });
  await test("default-visible layers remain disabled across refresh and absence", async () => {
    const control = legend();
    const layer = { ...footprint("dsm", "source"), defaultVisible: true };
    control.setCatalogue(catalogue([layer]), "https://example.org/");
    await Promise.resolve();
    await control.datasets.get("dsm").entry.setVisible(false);
    control.setCatalogue(catalogue([]), "https://example.org/");
    control.setCatalogue(catalogue([layer]), "https://example.org/");
    await Promise.resolve();
    assert(!control.datasets.get("dsm").visible, "user choice was overwritten");
  });
  await test("category styles colour features together under one toggle", async () => {
    const control = legend();
    const layer = { ...footprint("categorised", "source"), defaultVisible: true,
      colour: "#333333", categories: { property: "state", values: [
        { value: "cached", label: "Cached", colour: "#111111" },
        { value: "missing", label: "Missing", colour: "#222222" },
      ] } };
    control.setCatalogue(catalogue([layer]), "https://example.org/");
    await Promise.resolve();
    const expected = ["match", ["get", "state"], "cached", "#111111", "missing", "#222222", "#333333"];
    assert(JSON.stringify(control.map.getLayer("dataset-categorised-fill").paint["fill-color"]) === JSON.stringify(expected),
      "fill is not categorised");
    assert(JSON.stringify(control.map.getLayer("dataset-categorised-line").paint["line-color"]) === JSON.stringify(expected),
      "outline is not categorised");
    await control.datasets.get("categorised").entry.setVisible(false);
    control.setCatalogue(catalogue([layer]), "https://example.org/");
    assert(!control.datasets.get("categorised").visible, "refresh reset the grouped toggle");
  });
  await test("source metadata stays visible without loading a map dataset", async () => {
    const control = legend();
    control.setCatalogue(catalogue([{ id: "source-dem", label: "Regional DEM", group: "source",
      representation: "metadata", description: "Discovered but not currently cached." }]), "https://example.org/");
    assert(control.catalogueMetadata.length === 1, "source metadata was omitted");
    assert(control.catalogueMetadata[0].disabled, "source metadata should be unavailable");
    assert(control.datasets.size === 0 && control.map.sources.size === 0, "metadata created a dataset");
  });
  await test("tile catalogue paints panels above outlines above raster regardless of enable order", async () => {
    const control = legend();
    control.setCatalogue(catalogue([
      { id: "p", label: "Panels", group: "analysis", kind: "panel", representation: "vector-tiles", url: "data/p.pmtiles", sourceLayer: "layout" },
      { id: "b", label: "Outlines", group: "analysis", kind: "building", representation: "vector-tiles", url: "data/b.pmtiles", sourceLayer: "buildings", minzoom: 13, maxzoom: 16 },
      { id: "h", label: "Heat map", group: "analysis", representation: "raster-tiles", tiles: "data/h/{z}/{x}/{y}.png" },
    ]), "https://example.org/");
    for (const id of ["p", "b", "h"]) await control.datasets.get(id).entry.setVisible(true);
    const ids = control.map.layers.map(layer => layer.id);
    assert(ids.indexOf("dataset-h-raster") < ids.indexOf("dataset-b-line") &&
      ids.indexOf("dataset-b-line") < ids.indexOf("dataset-p-fill"), "incorrect analysis paint order");
    assert(control.map.getLayer("dataset-b-fill").paint["fill-opacity"] === 0,
      "outline hit area must stay invisible over the heat map");
    assert(control.map.getLayer("dataset-b-line").minzoom === 13 &&
      control.map.sources.get("dataset-b").minzoom === 13,
      "vector render-cache zoom bounds were not applied");
    assert(control.map.getLayer("dataset-p-fill").filter[2] === "panel", "missing kind filter");
  });
  await test("facet paint wraps aspect, caps pitch and marks invalid data", () => {
    const colour = M.facetColorExpression();
    assert(colour[0] === "case" && colour[1][0] === "all", "facet data validity is not checked");
    assert(colour[2][0] === "interpolate" && colour[2][3] === 0 &&
      colour[2][4] === "#92979e" && colour[2][5] === 45, "slope does not run from grey to the 45-degree cap");
    assert(colour[3] === "#d64a8a", "invalid geometry lacks a distinct colour");
    const wheel = colour[2][6];
    assert(wheel[0] === "interpolate-hcl" && wheel[2][0] === "%" &&
      wheel.at(-2) === 360 && wheel.at(-1) === wheel[4], "aspect wheel does not wrap at north");
    const directions = [wheel[4], wheel[8], wheel[12], wheel[16]];
    assert(new Set(directions).size === 4, "cardinal directions do not have distinct colours");
    assert(colour[1].some(part => Array.isArray(part[1]) && part[1][0] === "typeof"),
      "missing or non-numeric geometry is not validated");
    assert(M.facetFillOpacity === 0.42, "facet opacity is not fixed and moderate");
    assert(M.facetOutlineExpression()[0] === "case", "invalid data is not distinguishable in outlines");
  });
  await test("facet catalogue toggle styles fill and outline together below panels and obstructions", async () => {
    const control = legend();
    control.setCatalogue(catalogue([
      { ...footprint("facet", "analysis"), kind: "facet", order: 15 },
      { ...footprint("obstruction", "analysis"), kind: "obstruction", order: 24 },
      { ...footprint("panel", "analysis"), kind: "panel", order: 30 },
    ]), "https://example.org/");
    const facets = control.datasets.get("facet");
    await facets.entry.setVisible(true);
    await control.datasets.get("obstruction").entry.setVisible(true);
    await control.datasets.get("panel").entry.setVisible(true);
    const fill = control.map.getLayer("dataset-facet-fill");
    const line = control.map.getLayer("dataset-facet-line");
    assert(JSON.stringify(fill.paint["fill-color"]) === JSON.stringify(M.facetColorExpression()),
      "catalogue fill does not use shared expression");
    assert(fill.paint["fill-opacity"] === M.facetFillOpacity, "facet opacity changed with data");
    assert(JSON.stringify(line.paint["line-color"]) === JSON.stringify(M.facetOutlineExpression()),
      "facet outline does not distinguish invalid data");
    assert(control.map.layers.indexOf(fill) < control.map.layers.indexOf(control.map.getLayer("dataset-obstruction-fill")) &&
      control.map.layers.indexOf(fill) < control.map.layers.indexOf(control.map.getLayer("dataset-panel-fill")),
    "facet fill is above an obstruction or panel");
    await facets.entry.setVisible(false);
    assert(fill.layout.visibility === "none" && line.layout.visibility === "none", "facet toggle split fill and outline visibility");
  });
  await test("preview excludes unavailable analysis and duplicate derived kinds", () => {
    const control = legend();
    control.setCatalogue(catalogue([
      footprint("cache", "source"),
      { ...footprint("p", "analysis"), kind: "panel" },
      { ...footprint("f", "derived"), kind: "facet" },
    ]), "https://example.org/", { skipAnalysis: true, skipKinds: ["facet"] });
    assert([...control.datasets.keys()].join() === "cache", "incorrect preview layers");
  });
  await test("build catalogue excludes solar results but keeps source and output coverage", () => {
    const control = legend();
    control.setCatalogue(catalogue([
      footprint("cache", "source"),
      footprint("coverage", "derived"),
      footprint("derived-solar-potential", "derived"),
      footprint("panels", "analysis"),
    ]), "https://example.org/", { skipAnalysis: true, skipIds: ["derived-solar-potential"] });
    assert([...control.datasets.keys()].join() === "cache,coverage", "incorrect build catalogue layers");
  });
  await test("changing target clears local sources and old async loads cannot return", async () => {
    const control = legend();
    const fetch0 = globalThis.fetch;
    let finish;
    globalThis.fetch = () => new Promise(resolve => { finish = resolve; });
    try {
      control.setCatalogue(catalogue([{ id: "local", label: "Local", group: "source", representation: "vector", url: "data/local.geojson" }]), "https://example.org/");
      const loading = control.datasets.get("local").entry.setVisible(true);
      control.setCatalogue(catalogue([]), "https://example.org/");
      finish({ ok: true, json: async () => fc });
      await loading;
      assert(control.map.sources.size === 0 && control.datasets.size === 0, "local data leaked into remote target");
    } finally { globalThis.fetch = fetch0; }
  });
  await test("failed vector loads report failure and remain off", async () => {
    const control = legend();
    const fetch0 = globalThis.fetch;
    globalThis.fetch = async () => ({ ok: false, status: 503 });
    try {
      control.setCatalogue(catalogue([{ id: "bad", label: "Bad", group: "source", representation: "vector", url: "data/bad.geojson" }]), "https://example.org/");
      let failed = false;
      try { await control.datasets.get("bad").entry.setVisible(true); } catch (error) { failed = error.message === "HTTP 503"; }
      assert(failed && !control.datasets.get("bad").visible && !control.map.sources.size, "failure appeared successful");
    } finally { globalThis.fetch = fetch0; }
  });
  await test("one functional vector layer combines regional GeoJSON files", async () => {
    const control = legend();
    const fetch0 = globalThis.fetch;
    const requested = [];
    globalThis.fetch = async url => {
      requested.push(url);
      const id = url.endsWith("one.geojson") ? "one" : "two";
      return { ok: true, json: async () => ({ type: "FeatureCollection", features: [
        { type: "Feature", id, properties: {}, geometry: null },
      ] }) };
    };
    try {
      control.setCatalogue(catalogue([{ id: "derived", label: "Derived", group: "derived",
        representation: "vector", colour: "#111111", urls: ["data/one.geojson", "data/two.geojson"] }]),
        "https://example.org/");
      await control.datasets.get("derived").entry.setVisible(true);
      const data = control.map.sources.get("dataset-derived").data;
      assert(data.features.map(feature => feature.id).join() === "one,two", "regional features were not combined");
      assert(requested.length === 2, "not every regional file was loaded");
    } finally { globalThis.fetch = fetch0; }
  });
  await test("map interaction manager gives one tool ownership and Escape exits", () => {
    const canvas = { style: {} };
    const map = { getCanvas: () => canvas };
    const interaction = new M.Interaction(map);
    let editorStopped = 0;
    interaction.activate("edit-panels", {
      cursor: "crosshair", onDeactivate: () => editorStopped++,
      onEscape: () => false,
    });
    assert(interaction.is("edit-panels") && map.getCanvas().style.cursor === "crosshair",
      "editor did not own map interaction");
    interaction.activate("query", { cursor: "crosshair" });
    assert(!interaction.is("edit-panels") && interaction.is("query") && editorStopped === 1,
      "switching tools did not stop the editor");
    interaction.escapeHandler({ key: "Escape", target: {}, preventDefault() {} });
    assert(!interaction.active && map.getCanvas().style.cursor === "", "Escape did not restore browsing");
  });
  await test("basemap radio switching preserves overlays and aerial composite", async () => {
    const map = new MapStub();
    const entries = M.basemaps(map);
    await entries[1].setVisible(true);
    assert(map.getLayer("satellite").layout.visibility === "none" &&
      map.getLayer("linz-aerial").layout.visibility === "none" &&
      map.getLayer("osm").layout.visibility === "visible", "OSM switch wrong");
    await entries[0].setVisible(true);
    assert(map.getLayer("satellite").layout.visibility === "visible" &&
      map.getLayer("linz-aerial").layout.visibility === "visible" &&
      map.getLayer("osm").layout.visibility === "none", "aerial switch wrong");
    assert(map.getLayer("selection") && entries.filter(e => e.getVisible()).length === 1, "lost overlays or radio state");
  });
  if (typeof maplibregl !== "undefined") {
    await test("status content stays in the combined control across catalogue refreshes", async () => {
      const container = document.createElement("div");
      container.style.cssText = "height:200px;width:300px";
      document.body.append(container);
      const map = new maplibregl.Map({ container, style: { version: 8, sources: {}, layers: [] } });
      try {
        await new Promise(resolve => map.on("load", resolve));
        const status = document.createElement("div");
        const button = document.createElement("button");
        button.textContent = "Built";
        let clicks = 0;
        button.addEventListener("click", () => clicks++);
        status.append(button);
        const control = new M.Legend({ label: "Map layers & status", open: true, openGroups: ["operations"] });
        map.addControl(control);
        control.setEntries([{ id: "areas", label: "Area status", group: "operations",
          getVisible: () => true, setVisible: async () => {}, content: status }]);
        control.setCatalogue(catalogue([footprint("cache", "source"),
          footprint("panels", "analysis")]), location.href, { skipAnalysis: true });
        assert(control.container.querySelector("details").open, "combined control is closed");
        assert(control.body.querySelector('details[data-group="operations"]').open, "status is hidden");
        assert(!control.body.querySelector('details[data-group="source"]').open, "sources should start collapsed");
        assert(!control.datasets.has("panels") && control.datasets.has("cache"), "wrong catalogue layers");
        button.click();
        control.refresh();
        button.click();
        assert(clicks === 2 && control.body.contains(status), "status content or its handler was lost");
      } finally { map.remove(); container.remove(); }
    });
    await test("actual MapLibre control and catalogue paint order", async () => {
      const map = new maplibregl.Map({
        container: "map", center: [168.66, -45.03], zoom: 14,
        style: { version: 8, sources: {}, layers: [
          { id: "satellite", type: "background", paint: { "background-color": "#293544" } },
          { id: "linz-aerial", type: "background", paint: { "background-color": "#293544" } },
          { id: "analysis-anchor", type: "background", paint: { "background-opacity": 0 } },
        ] },
      });
      await new Promise(resolve => map.on("load", resolve));
      const control = new M.Legend({ beforeId: "analysis-anchor" });
      map.addControl(control, "top-right");
      control.setEntries(M.basemaps(map));
      const data = { type: "FeatureCollection", features: [{ type: "Feature", properties: {},
        geometry: { type: "Polygon", coordinates: [[[168.65, -45.04], [168.67, -45.04],
          [168.67, -45.02], [168.65, -45.02], [168.65, -45.04]]] } }] };
      control.setCatalogue(catalogue([
        { ...footprint("imagery", "source"), label: "Cached imagery", data, bounds: [168.65, -45.04, 168.67, -45.02] },
        { ...footprint("fitted", "derived"), label: "Fitted outlines", data },
        { ...footprint("facets", "analysis"), kind: "facet", order: 15,
          data: { type: "FeatureCollection", features: [{ type: "Feature", properties: {
            kind: "facet", aspect_deg: 359, slope_deg: 45,
          }, geometry: data.features[0].geometry }] } },
      ]), location.href);
      await control.datasets.get("fitted").entry.setVisible(true);
      await control.datasets.get("imagery").entry.setVisible(true);
      await control.datasets.get("facets").entry.setVisible(true);
      control.refresh();
      const ids = map.getStyle().layers.map(layer => layer.id);
      assert(ids.indexOf("dataset-imagery-line") < ids.indexOf("dataset-fitted-fill") &&
        ids.indexOf("dataset-fitted-line") < ids.indexOf("analysis-anchor"), "wrong real MapLibre order");
      const facetStyle = map.getStyle().layers.find(layer => layer.id === "dataset-facets-fill");
      assert(facetStyle.paint["fill-color"][0] === "case" &&
        facetStyle.paint["fill-opacity"] === M.facetFillOpacity,
      "actual MapLibre rejected or changed the facet expression");
      globalThis.layerTestMap = map;
      globalThis.layerTestControl = control;
    });
    await test("map navigation retains extent across differently sized map containers", async () => {
      const source = globalThis.layerTestMap;
      source.jumpTo({ center: [172.695, -43.51], zoom: 14, bearing: 0, pitch: 0 });
      const href = MapNavigation.linkFor("http://localhost:8765/rooftop-solar.html", source, "local");
      const view = MapNavigation.viewFromURL(href);
      const container = document.createElement("div");
      container.style.cssText = "height:300px;width:700px";
      document.body.append(container);
      const destination = new maplibregl.Map({ container,
        style: { version: 8, sources: {}, layers: [] }, ...view });
      try {
        await new Promise(resolve => destination.on("load", resolve));
        const original = source.getBounds();
        const restored = destination.getBounds();
        assert(Math.abs(destination.getCenter().lng - source.getCenter().lng) < .000001 &&
          Math.abs(destination.getCenter().lat - source.getCenter().lat) < .000001,
        "map centre did not survive navigation");
        assert(restored.getWest() <= original.getWest() + .000001 &&
          restored.getEast() >= original.getEast() - .000001 &&
          restored.getSouth() <= original.getSouth() + .000001 &&
          restored.getNorth() >= original.getNorth() - .000001,
        "new viewport clipped the original map extent");
        const link = document.createElement("a");
        link.href = "http://localhost:8765/build-maps.html";
        MapNavigation.bindLinks(destination, [link], null, href);
        assert(new URL(link.href).searchParams.get("mapbbox") ===
          new URL(href).searchParams.get("mapbbox"),
        "unmoved return link accumulated extra viewport margins");
        const rotated = new URL(href);
        rotated.searchParams.set("bearing", "12");
        rotated.searchParams.set("pitch", "20");
        destination.fitBounds(view.bounds, {
          ...MapNavigation.viewFromURL(rotated.href).fitBoundsOptions, duration: 0,
        });
        assert(destination.getBearing() === 12 && destination.getPitch() === 20,
        "fitting the shared extent reset camera rotation or pitch");
      } finally { destination.remove(); container.remove(); }
    });
    await test("actual imagery legend paints pink and updates downloaded selection", async () => {
      const map = globalThis.layerTestMap;
      const control = globalThis.layerTestControl;
      const asset = { item_id: "photo-tile", collection_id: "photos", asset_key: "visual",
        bbox_wgs84: [168.65, -45.04, 168.67, -45.02], cache_state: "missing",
        uses: [{ region: "area", role: "imagery", layer_id: 123118 }] };
      const pending = PipelineRasterPreview.imageryMapLayers([asset], catalogue([]));
      control.setCatalogue(catalogue(pending), location.href);
      await control.datasets.get("source-imagery-all").entry.setVisible(true);
      assert(pending[0].data.features[0].properties.display_state === "selected-not-shown",
        "selected missing imagery has wrong category");
      const downloaded = { id: "source-native-imagery", representation: "footprint",
        data: { type: "FeatureCollection", features: [{
          ...pending[0].data.features[0],
          properties: { name: "photo-tile", collection_id: "photos", asset_key: "visual",
            bounds: asset.bbox_wgs84 },
        }] } };
      const mosaic = { id: "source-imagery", representation: "footprint",
        data: { type: "FeatureCollection", features: [{
          ...pending[0].data.features[0], id: "mosaic",
          properties: { name: "mosaic", bounds: asset.bbox_wgs84 },
        }] } };
      const refreshed = PipelineRasterPreview.catalogueLayers(catalogue([downloaded, mosaic]), [asset]);
      control.setCatalogue(catalogue(refreshed), location.href);
      await control.datasets.get("source-imagery-all").entry.setVisible(true);
      assert(refreshed[0].data.features.length === 2 &&
        refreshed[0].data.features[1].properties.display_state === "selected-present",
        "downloaded selection was not deduplicated and reclassified");
      assert(map.getPaintProperty("dataset-source-imagery-all-line", "line-color")[0] === "match",
        "imagery categories are not coloured by attribute");
      assert(control.body.textContent.includes("Selected: present locally"),
        "imagery key is missing");
      await control.selectQuery("source-imagery-all");
      assert(control.queryId === "source-imagery-all", "selected tile cannot be queried");
      assert(control.interaction.is("query"), "query did not own map interaction");
      map.jumpTo({ center: [168.66, -45.03], zoom: 14 });
      await new Promise(resolve => map.once("idle", resolve));
      const lngLat = new maplibregl.LngLat(168.66, -45.03);
      control.inspect({ point: map.project(lngLat), lngLat });
      assert(control.popup.getElement().textContent.includes("photo-tile") &&
        control.popup.getElement().textContent.includes("mosaic"), "overlapping imagery cannot be queried together");
      const queryInput = control.body.querySelector('[aria-label="Query Imagery"]');
      assert(queryInput && queryInput.checked, "query control is not visibly active");
      queryInput.click();
      assert(!control.queryId && !control.interaction.active, "clicking active query did not restore selection");
    });
  }
  await test("a reloaded source tile repaints the draped terrain tiles it covers", () => {
    // 3 Poole Lane, Queenstown at z19.7: the buildings tile is real z15 shown
    // at overscaled z19; the terrain tiles over it are real z16 to z20.
    const id = (oz, z, x, y) => ({ overscaledZ: oz, canonical: { z, x, y } });
    const source = id(19, 15, 31736, 20984);
    const under = (z, dx = 0) => id(z, z, (31736 << (z - 15)) + dx, 20984 << (z - 15));
    const tiles = {
      same19: { tileID: under(19), rtt: [1] },        // MapLibre 5.24.0 keeps this one
      deeper20: { tileID: under(20), rtt: [1] },
      shallower16: { tileID: under(16), rtt: [1] },
      parent14: { tileID: id(14, 14, 31736 >> 1, 20984 >> 1), rtt: [1] },
      neighbour19: { tileID: under(19, 16), rtt: [1] },
      unpainted19: { tileID: under(19, 1), rtt: [] },
    };
    // MapLibre's own rule on this case: the fault this function exists for
    const libreMatches = t => t.tileID.overscaledZ > source.overscaledZ || source.overscaledZ > t.tileID.overscaledZ;
    assert(!libreMatches(tiles.same19), "fixture no longer shows the overscaled-zoom miss");
    const n = M.refreshDraped({ tileManager: { _tiles: tiles } }, source);
    assert(n === 4, "expected 4 terrain tiles repainted, got " + n);
    for (const k of ["same19", "deeper20", "shallower16", "parent14"])
      assert(tiles[k].rtt.length === 0, k + " kept its stale texture");
    assert(tiles.neighbour19.rtt.length === 1, "a tile beside the source tile was repainted");
    assert(M.refreshDraped(null, source) === 0 && M.refreshDraped({}, source) === 0 &&
      M.refreshDraped({ tileManager: { _tiles: tiles } }, null) === 0, "missing terrain or tile not tolerated");
    let handler, repaints = 0;
    const map = { terrain: { tileManager: { _tiles: { t: { tileID: under(19), rtt: [1] } } } },
      on: (ev, fn) => { assert(ev === "data", "wrong event"); handler = fn; }, triggerRepaint: () => repaints++ };
    M.keepDrapedFresh(map);
    handler({ dataType: "style" });
    handler({ dataType: "source", tile: { tileID: id(19, 15, 1, 1) } });
    assert(repaints === 0, "repainted for a tile elsewhere");
    handler({ dataType: "source", tile: { tileID: source } });
    assert(repaints === 1 && map.terrain.tileManager._tiles.t.rtt.length === 0, "source tile reload did not repaint the ground");
    map.terrain = null;
    handler({ dataType: "source", tile: { tileID: source } });
    assert(repaints === 1, "repainted with terrain off");
  });
  globalThis.mapLayersTestResult = { passed, failures };
  if (typeof process !== "undefined") process.exitCode = failures.length ? 1 : 0;
  if (typeof document !== "undefined") {
    document.getElementById("result").textContent = JSON.stringify(globalThis.mapLayersTestResult, null, 2);
  }
})();
