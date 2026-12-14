/* Shared MapLibre layer legend. Dataset layers are loaded only when enabled. */
(function (root) {
  "use strict";
  const GROUPS = ["analysis", "derived", "source", "operations", "basemap"];
  const LABELS = {
    analysis: "Rooftop solar analysis", derived: "Derived datasets",
    source: "Source datasets", operations: "Build areas", basemap: "Basemap",
  };
  const FACET_ASPECT_STOPS = [
    [0, "#40afee"], [45, "#a99ce7"], [90, "#e38aba"], [135, "#ed8b82"],
    [180, "#ce9d5c"], [225, "#97af62"], [270, "#4cb891"], [315, "#00b9ca"],
    [360, "#40afee"],
  ];
  const FACET_FLAT = "#92979e";
  const FACET_INVALID = "#d64a8a";
  const FACET_FILL_OPACITY = 0.42;
  function facetValidExpression() {
    const aspect = ["get", "aspect_deg"];
    const slope = ["get", "slope_deg"];
    return ["all", ["==", ["typeof", aspect], "number"], [">=", aspect, 0], ["<=", aspect, 360],
      ["==", ["typeof", slope], "number"], [">=", slope, 0], ["<=", slope, 90]];
  }
  function facetColorExpression() {
    const aspect = ["%", ["get", "aspect_deg"], 360];
    const slope = ["min", ["get", "slope_deg"], 45];
    const directional = ["interpolate-hcl", ["linear"], aspect,
      ...FACET_ASPECT_STOPS.flatMap(([angle, colour]) => [angle, colour])];
    return ["case", facetValidExpression(),
      ["interpolate", ["linear"], slope, 0, FACET_FLAT, 45, directional],
      FACET_INVALID];
  }
  function facetOutlineExpression() {
    return ["case", facetValidExpression(), "#f7f8fa", "#391326"];
  }
  function blendColour(hex, fraction) {
    const value = hex.slice(1).match(/.{2}/g).map(part => parseInt(part, 16));
    const flat = FACET_FLAT.slice(1).match(/.{2}/g).map(part => parseInt(part, 16));
    return "#" + value.map((channel, index) =>
      Math.round(flat[index] + (channel - flat[index]) * fraction).toString(16).padStart(2, "0")).join("");
  }
  function facetLegendElement() {
    if (!root.document) return null;
    const legend = root.document.createElement("section");
    legend.className = "facet-geometry-legend";
    legend.setAttribute("aria-label", "Roof geometry colour legend");
    const title = root.document.createElement("strong");
    title.className = "facet-geometry-title";
    title.textContent = "Roof geometry, not solar yield";
    legend.append(title);
    const compassRow = root.document.createElement("div");
    compassRow.className = "facet-compass-row";
    const wheel = root.document.createElement("div");
    wheel.className = "facet-compass-wheel";
    wheel.setAttribute("role", "img");
    wheel.setAttribute("aria-label", "Compass colour wheel: north, east, south, west");
    wheel.style.background = `conic-gradient(from 0deg, ${FACET_ASPECT_STOPS.map(
      ([angle, colour]) => `${colour} ${angle}deg`).join(", ")})`;
    for (const [direction, position] of [["N", "north"], ["E", "east"], ["S", "south"], ["W", "west"]]) {
      const label = root.document.createElement("span");
      label.className = `facet-compass-${position}`;
      label.textContent = direction;
      wheel.append(label);
    }
    const aspectText = root.document.createElement("span");
    aspectText.textContent = "Facing direction (clockwise from north)";
    compassRow.append(wheel, aspectText);
    legend.append(compassRow);
    const slopeTitle = root.document.createElement("span");
    slopeTitle.className = "facet-slope-title";
    slopeTitle.textContent = "Pitch: saturation increases to 45°";
    legend.append(slopeTitle);
    const samples = root.document.createElement("div");
    samples.className = "facet-slope-samples";
    for (const [label, slope] of [["Flat 0°", 0], ["20°", 20], ["Steep ≥45°", 45]]) {
      const sample = root.document.createElement("span");
      sample.className = "facet-slope-sample";
      const swatch = root.document.createElement("i");
      swatch.style.backgroundColor = blendColour(FACET_ASPECT_STOPS[0][1], slope / 45);
      sample.append(swatch, root.document.createTextNode(label));
      samples.append(sample);
    }
    legend.append(samples);
    const invalid = root.document.createElement("div");
    invalid.className = "facet-invalid-sample";
    const invalidSwatch = root.document.createElement("i");
    invalidSwatch.style.backgroundColor = FACET_INVALID;
    invalid.append(invalidSwatch, root.document.createTextNode("Missing or invalid direction/pitch"));
    legend.append(invalid);
    return legend;
  }
  function order(entry) {
    if (entry.group !== "analysis") return entry.order || 0;
    if (entry.kind === "panel" || entry.id === "analysis-panels") return 30;
    if (entry.kind === "building" || entry.id === "analysis-outlines") return 20;
    return entry.order == null ? 10 : entry.order;
  }
  function aerialStyle() {
    return { version: 8, sources: {
      satellite: { type: "raster",
        tiles: ["https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}"],
        tileSize: 256, attribution: "Esri World Imagery" },
      "linz-aerial": { type: "raster",
        tiles: ["https://basemaps.linz.govt.nz/v1/tiles/aerial/WebMercatorQuad/{z}/{x}/{y}.webp?api=c01m0keqqjx0anrxjrt7grvtqxh"],
        tileSize: 256, minzoom: 14, maxzoom: 21, attribution: "LINZ Basemaps" },
    }, layers: [
      { id: "satellite", type: "raster", source: "satellite" },
      { id: "linz-aerial", type: "raster", source: "linz-aerial" },
    ] };
  }
  function sorted(entries, groups = GROUPS, displayOrder = order) {
    return [...entries].sort((a, b) =>
      groups.indexOf(a.group) - groups.indexOf(b.group) ||
      displayOrder(b) - displayOrder(a) || a.label.localeCompare(b.label));
  }
  function safeURL(path, base) {
    if (typeof path !== "string" || !path || /^(?:[a-z]+:|\/|\\)/i.test(path) ||
        path.split(/[\\/]/).some(p => decodeURIComponent(p).startsWith("."))) {
      throw new Error("Dataset URL must be a safe relative path");
    }
    return new URL(path, base).href.replace(/%7B/gi, "{").replace(/%7D/gi, "}");
  }
  function validCatalogue(catalogue) {
    if (!catalogue || catalogue.version !== 1 || !Array.isArray(catalogue.layers)) {
      throw new Error("Unsupported map-layer catalogue");
    }
    const ids = new Set();
    for (const layer of catalogue.layers) {
      const endpointCount = ["data", "url", "urls", "tiles"].filter(key => layer[key] != null).length;
      const metadata = layer.representation === "metadata";
      const categories = layer.categories;
      const validCategories = categories == null ||
        (typeof categories.property === "string" && categories.property.length > 0 &&
          Array.isArray(categories.values) && categories.values.length > 0 &&
          categories.values.every(item => item && typeof item.value === "string" &&
            typeof item.label === "string" && typeof item.colour === "string") &&
          new Set(categories.values.map(item => item.value)).size === categories.values.length);
      if (!layer.id || ids.has(layer.id) || typeof layer.label !== "string" ||
          !["analysis", "source", "derived"].includes(layer.group) ||
          !["metadata", "footprint", "vector", "vector-tiles", "raster-tiles"].includes(layer.representation) ||
          !validCategories ||
          endpointCount !== (metadata ? 0 : 1) ||
          (metadata && layer.group !== "source") ||
          (layer.urls && (!Array.isArray(layer.urls) || !layer.urls.length ||
            !layer.urls.every(url => typeof url === "string")))) {
        throw new Error("Invalid map-layer catalogue entry");
      }
      ids.add(layer.id);
    }
    return catalogue;
  }
  class Interaction {
    constructor(map) {
      this.map = map;
      this.active = null;
      this.escapeHandler = event => {
        if (event.key !== "Escape" || !this.active) return;
        const target = event.target;
        if (target && (target.isContentEditable ||
            target.tagName === "TEXTAREA" ||
            (target.tagName === "INPUT" && !["checkbox", "radio", "button"].includes(target.type)))) return;
        if (this.active.onEscape && this.active.onEscape() !== false) {
          event.preventDefault();
          return;
        }
        event.preventDefault();
        this.deactivate();
      };
      if (root.document) root.document.addEventListener("keydown", this.escapeHandler);
    }
    bind(map) {
      this.map = this.map || map;
      return this;
    }
    is(id) { return Boolean(this.active && this.active.id === id); }
    activate(id, options = {}) {
      if (this.active && this.active.id !== id) {
        const previous = this.active;
        this.active = null;
        this.applyCursor("");
        if (previous.onDeactivate) previous.onDeactivate();
      }
      this.active = { id, ...options };
      this.applyCursor(options.cursor || "");
    }
    deactivate(id) {
      if (!this.active || (id && this.active.id !== id)) return;
      const previous = this.active;
      this.active = null;
      this.applyCursor("");
      if (previous.onDeactivate) previous.onDeactivate();
    }
    applyCursor(cursor) {
      if (this.map && typeof this.map.getCanvas === "function") {
        this.map.getCanvas().style.cursor = cursor;
      }
    }
  }

  class Legend {
    constructor(options = {}) {
      this.options = options;
      this.interaction = options.interaction || new Interaction();
      this.entries = [];
      this.catalogueMetadata = [];
      this.datasets = new Map();
      this.visibilityPreferences = new Map();
      this.messages = [];
      this.generation = 0;
      this.queryId = null;
    }
    onAdd(map) {
      this.map = map;
      this.interaction.bind(map);
      this.container = document.createElement("div");
      this.container.className = "maplibregl-ctrl map-layer-legend";
      const details = document.createElement("details");
      details.open = Boolean(this.options.open);
      const summary = document.createElement("summary");
      summary.textContent = this.options.label || "Layers";
      details.append(summary);
      this.body = document.createElement("div");
      this.body.className = "map-layer-body";
      details.append(this.body);
      this.container.append(details);
      this.errorHandler = event => {
        if ([...this.datasets.values()].some(d => d.source === event.sourceId)) {
          this.setMessages([...this.messages, `Dataset tiles: ${event.error?.message || "failed to load"}`]);
        }
      };
      map.on("error", this.errorHandler);
      this.clickHandler = event => this.inspect(event);
      map.on("click", this.clickHandler);
      this.render();
      return this.container;
    }
    onRemove() {
      this.clearDatasets();
      this.map.off("error", this.errorHandler);
      this.map.off("click", this.clickHandler);
      this.container.remove();
    }
    setEntries(entries) {
      this.entries = entries;
      this.render();
    }
    setMessages(messages) {
      this.messages = [...new Set(messages)];
      this.render();
    }
    render() {
      if (!this.body) return;
      const openGroups = new Map([...this.body.querySelectorAll("details[data-group]")]
        .map(element => [element.dataset.group, element.open]));
      const focus = this.body.contains(document.activeElement) ? document.activeElement.dataset.layer : null;
      this.body.replaceChildren();
      const groups = this.options.groups || GROUPS;
      const entries = sorted([
        ...this.entries, ...this.catalogueMetadata,
        ...[...this.datasets.values()].map(d => d.entry),
      ], groups, this.options.displayOrder || order);
      for (const group of groups) {
        const members = entries.filter(e => e.group === group);
        if (!members.length) continue;
        const section = document.createElement("details");
        section.dataset.group = group;
        section.open = openGroups.get(group) ??
          (this.options.openGroups ? this.options.openGroups.includes(group) : true);
        const heading = document.createElement("summary");
        heading.textContent = LABELS[group];
        section.append(heading);
        for (const entry of members) {
          const row = document.createElement("div");
          row.className = "map-layer-row";
          const label = document.createElement("label");
          const input = document.createElement("input");
          input.type = group === "basemap" ? "radio" : "checkbox";
          if (group === "basemap") input.name = "map-basemap";
          input.checked = Boolean(entry.getVisible());
          input.dataset.layer = entry.id;
          input.disabled = Boolean(entry.disabled || entry.pending);
          const swatch = document.createElement("span");
          swatch.className = "map-layer-swatch" + (entry.gradient ? " gradient" : "");
          swatch.style.setProperty("--layer-colour", entry.colour || "#90caf9");
          swatch.setAttribute("aria-hidden", "true");
          label.append(input, swatch, document.createTextNode(entry.label));
          input.addEventListener("change", async () => {
            entry.pending = true;
            this.render();
            try {
              await entry.setVisible(input.checked);
            } catch (error) {
              this.setMessages([...this.messages, `${entry.label}: ${error.message}`]);
            } finally {
              entry.pending = false;
              this.render();
            }
          });
          row.append(label);
          if (entry.queryLayers || (entry.representation && entry.representation !== "raster-tiles")) {
            const queryLabel = document.createElement("label");
            queryLabel.className = "map-layer-query";
            const query = document.createElement("input");
            query.type = "checkbox";
            query.checked = this.queryId === entry.id;
            query.disabled = Boolean(entry.pending);
            query.setAttribute("aria-label", `Query ${entry.label}`);
            query.addEventListener("change", async () => {
              try {
                if (query.checked) await this.selectQuery(entry.id);
                else this.clearQuery();
              } catch (error) {
                this.setMessages([...this.messages, `${entry.label}: ${error.message}`]);
              }
            });
            queryLabel.append(query, document.createTextNode("Query"));
            row.append(queryLabel);
          }
          if (entry.bounds) {
            const zoom = document.createElement("button");
            zoom.type = "button";
            zoom.textContent = "Zoom";
            zoom.title = `Zoom to ${entry.label}`;
            zoom.addEventListener("click", () =>
              this.map.fitBounds([[entry.bounds[0], entry.bounds[1]], [entry.bounds[2], entry.bounds[3]]],
                { padding: 50, maxZoom: 17 }));
            row.append(zoom);
          }
          section.append(row);
          if (entry.description) {
            const info = document.createElement("details");
            info.className = "map-layer-info";
            const title = document.createElement("summary");
            title.textContent = "Details";
            const text = document.createElement("p");
            text.textContent = entry.description;
            info.append(title, text);
            section.append(info);
          }
          if (entry.categories) {
            const key = document.createElement("div");
            key.className = "map-layer-categories";
            key.setAttribute("aria-label", `${entry.label} colour key`);
            for (const category of entry.categories.values) {
              const item = document.createElement("div");
              const swatch = document.createElement("span");
              swatch.className = "map-layer-swatch";
              swatch.style.setProperty("--layer-colour", category.colour);
              swatch.setAttribute("aria-hidden", "true");
              item.append(swatch, document.createTextNode(category.label));
              key.append(item);
            }
            section.append(key);
          }
          if (entry.content) section.append(entry.content);
        }
        if (members.some(entry => entry.kind === "facet")) {
          section.append(facetLegendElement());
        }
        this.body.append(section);
      }
      for (const message of this.messages) {
        const warning = document.createElement("p");
        warning.className = "map-layer-warning";
        warning.setAttribute("role", "status");
        warning.textContent = message;
        this.body.append(warning);
      }
      if (this.queryId) {
        const clear = document.createElement("button");
        clear.type = "button";
        clear.className = "map-layer-clear-query";
        clear.textContent = `Return to ${this.options.browseLabel || "map browsing"} (Esc)`;
        clear.addEventListener("click", () => this.clearQuery());
        this.body.append(clear);
      }
      if (focus) {
        [...this.body.querySelectorAll("input")].find(input => input.dataset.layer === focus)?.focus();
      }
    }
    refresh() {
      this.render();
    }
    clearDatasets() {
      this.clearQuery();
      this.catalogueMetadata = [];
      this.generation++;
      for (const dataset of this.datasets.values()) {
        for (const id of [...dataset.layers].reverse()) {
          if (this.map.getLayer(id)) this.map.removeLayer(id);
        }
        if (this.map.getSource(dataset.source)) this.map.removeSource(dataset.source);
      }
      this.datasets.clear();
    }
    allEntries() {
      return [
        ...this.entries, ...this.catalogueMetadata,
        ...[...this.datasets.values()].map(dataset => dataset.entry),
      ];
    }
    clearQueryState() {
      const changed = Boolean(this.queryId);
      this.queryId = null;
      if (this.popup) this.popup.remove();
      this.popup = null;
      if (changed && this.options.onQuery) this.options.onQuery(null);
      this.render();
    }
    clearQuery() {
      this.clearQueryState();
      this.interaction.deactivate("query");
    }
    async selectQuery(id) {
      const entry = this.allEntries().find(item => item.id === id);
      if (!entry || (!entry.queryLayers &&
          (!entry.representation || entry.representation === "raster-tiles"))) {
        throw new Error("This layer has no feature attributes");
      }
      await entry.setVisible(true);
      if (!this.allEntries().includes(entry)) return;
      this.queryId = id;
      this.interaction.activate("query", {
        cursor: "crosshair",
        onDeactivate: () => this.clearQueryState(),
      });
      if (this.options.onQuery) this.options.onQuery(entry);
      this.render();
    }
    inspect(event) {
      if (!this.queryId) return;
      const entry = this.allEntries().find(item => item.id === this.queryId);
      if (!entry) return;
      const layers = entry.queryLayers || this.datasets.get(entry.id)?.layers;
      const active = entry.getVisible() && layers ? layers.filter(id => this.map.getLayer(id)) : [];
      const point = event.point;
      const features = active.length ? this.map.queryRenderedFeatures(
        [[point.x - 4, point.y - 4], [point.x + 4, point.y + 4]], { layers: active }) : [];
      const content = attributeContent(entry, features, event.lngLat, !entry.getVisible());
      if (this.popup) this.popup.remove();
      this.popup = new maplibregl.Popup({ maxWidth: "420px" })
        .setLngLat(event.lngLat).setDOMContent(content).addTo(this.map);
    }
    setCatalogue(catalogue, base, { skipAnalysis = false, skipKinds = [], skipIds = [] } = {}) {
      validCatalogue(catalogue);
      const visible = new Set([...this.datasets.values()].filter(d => d.visible).map(d => d.entry.id));
      const queryId = this.queryId;
      this.clearDatasets();
      this.catalogueMetadata = [];
      const generation = this.generation;
      for (const spec of catalogue.layers) {
        if ((skipAnalysis && spec.group === "analysis") || skipKinds.includes(spec.kind) ||
            skipIds.includes(spec.id)) continue;
        if (spec.representation === "metadata") {
          this.catalogueMetadata.push(Object.assign({}, spec, {
            disabled: true, getVisible: () => false, setVisible: async () => {},
          }));
          continue;
        }
        const source = "dataset-" + spec.id;
        const dataset = { source, layers: [], visible: false };
        dataset.entry = Object.assign({}, spec, {
          getVisible: () => dataset.visible,
          setVisible: async on => {
            if (on && !dataset.layers.length) {
              await this.loadDataset(dataset, spec, base, generation);
            }
            if (generation !== this.generation) return;
            dataset.visible = on;
            this.visibilityPreferences.set(spec.id, on);
            dataset.layers.forEach(id => this.map.setLayoutProperty(id, "visibility", on ? "visible" : "none"));
          },
        });
        this.datasets.set(spec.id, dataset);
      }
      this.setMessages(catalogue.warnings || []);
      // Refreshes preserve visibility without keeping stale geometry or URLs.
      for (const dataset of this.datasets.values()) {
        const enabled = this.visibilityPreferences.has(dataset.entry.id)
          ? this.visibilityPreferences.get(dataset.entry.id)
          : visible.has(dataset.entry.id) || dataset.entry.defaultVisible;
        if (enabled) {
          dataset.entry.setVisible(true).then(() => this.refresh()).catch(error =>
            this.setMessages([...this.messages, `${dataset.entry.label}: ${error.message}`]));
        }
      }
      if (queryId && this.datasets.has(queryId)) {
        this.queryId = queryId;
        this.interaction.activate("query", {
          cursor: "crosshair",
          onDeactivate: () => this.clearQueryState(),
        });
        if (this.options.onQuery) this.options.onQuery(this.datasets.get(queryId).entry);
        this.render();
      }
    }
    async loadDataset(dataset, spec, base, generation) {
      let source;
      if (spec.representation === "vector-tiles") {
        source = { type: "vector", url: "pmtiles://" + safeURL(spec.url, base) };
        if (spec.minzoom != null) source.minzoom = spec.minzoom;
        if (spec.maxzoom != null) source.maxzoom = spec.maxzoom;
      } else if (spec.representation === "raster-tiles") {
        source = { type: "raster", tiles: [safeURL(spec.tiles, base)], tileSize: spec.tileSize || 256 };
        if (spec.minzoom != null) source.minzoom = spec.minzoom;
        if (spec.maxzoom != null) source.maxzoom = spec.maxzoom;
      } else {
        let data = spec.data;
        if (!data && spec.urls) {
          const collections = await Promise.all(spec.urls.map(async url => {
            const response = await fetch(safeURL(url, base));
            if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
            const collection = await response.json();
            if (!collection || collection.type !== "FeatureCollection" ||
                !Array.isArray(collection.features)) {
              throw new Error(`${url}: expected GeoJSON FeatureCollection`);
            }
            return collection;
          }));
          data = { type: "FeatureCollection", features: collections.flatMap(item => item.features) };
        } else if (!data) {
          const response = await fetch(safeURL(spec.url, base));
          if (!response.ok) throw new Error(`HTTP ${response.status}`);
          data = await response.json();
        }
        if (!data || data.type !== "FeatureCollection" || !Array.isArray(data.features)) {
          throw new Error("Expected GeoJSON FeatureCollection");
        }
        source = { type: "geojson", data };
      }
      if (generation !== this.generation) return;
      this.map.addSource(dataset.source, source);
      const colour = spec.colour || "#90caf9";
      const common = { source: dataset.source, layout: { visibility: "none" } };
      if (spec.sourceLayer) common["source-layer"] = spec.sourceLayer;
      if (spec.minzoom != null) common.minzoom = spec.minzoom;
      if (spec.maxzoom != null) common.maxzoom = spec.maxzoom;
      if (spec.kind && spec.kind !== "building") common.filter = ["==", ["get", "kind"], spec.kind];
      const facet = spec.kind === "facet";
      const categoryColour = spec.categories
        ? ["match", ["get", spec.categories.property],
          ...spec.categories.values.flatMap(category => [category.value, category.colour]), colour]
        : colour;
      const layers = source.type === "raster" ? [
        { id: dataset.source + "-raster", type: "raster", paint: { "raster-opacity": 0.78 } },
      ] : [
        { id: dataset.source + "-fill", type: "fill",
          paint: { "fill-color": facet ? facetColorExpression() : categoryColour,
            "fill-opacity": facet ? FACET_FILL_OPACITY : spec.kind === "panel" ? 0.8 : 0.08 } },
        { id: dataset.source + "-line", type: "line",
          paint: { "line-color": facet ? facetOutlineExpression() : categoryColour,
            "line-width": facet ? 1 : 1.5,
            ...(spec.representation === "footprint" ? { "line-dasharray": [3, 2] } : {}) } },
      ];
      if (spec.kind === "building") {
        // An invisible polygon supports clicks inside an outline, not just on its edge.
        layers[0].paint["fill-opacity"] = 0;
      }
      try {
        for (const layer of layers) {
          this.map.addLayer(Object.assign({}, common, layer));
          dataset.layers.push(layer.id);
        }
        this.restack();
      } catch (error) {
        dataset.layers.forEach(id => this.map.removeLayer(id));
        dataset.layers = [];
        this.map.removeSource(dataset.source);
        throw error;
      }
    }
    restack() {
      const before = this.options.beforeId;
      // Bottom-up moves enforce the same stack regardless of enable order.
      for (const entry of sorted([...this.datasets.values()].map(d => d.entry)).reverse()) {
        for (const id of this.datasets.get(entry.id).layers) {
          this.map.moveLayer(id, before && this.map.getLayer(before) ? before : undefined);
        }
      }
    }
  }
  function uniqueFeatures(features) {
          const seen = new Set();
          return features.filter(feature => {
            const key = feature.id != null ? `${feature.source}/${feature.sourceLayer}/${feature.id}` :
              JSON.stringify([feature.properties, feature.geometry]);
            if (seen.has(key)) return false;
            seen.add(key);
            return true;
          });
        }
        function attributeContent(entry, features, lngLat, hidden = false) {
          const content = document.createElement("div");
          content.className = "map-feature-attributes";
          const title = document.createElement("h3");
          title.textContent = entry.label;
          const location = document.createElement("p");
          location.textContent = `${lngLat.lng.toFixed(6)}, ${lngLat.lat.toFixed(6)}`;
          content.append(title, location);
          const unique = uniqueFeatures(features);
          if (!unique.length) {
            const message = document.createElement("p");
            message.textContent = hidden ? "This query layer is hidden. Enable it to inspect features." :
              "No feature at this point in the query layer. Zoom in if detailed tiles are not visible yet.";
            content.append(message);
          }
          for (const [index, feature] of unique.slice(0, 20).entries()) {
            const heading = document.createElement("h4");
            heading.textContent = `Feature ${index + 1}` + (feature.id != null ? ` (${feature.id})` : "");
            content.append(heading);
            const table = document.createElement("table");
            for (const [key, value] of Object.entries(feature.properties || {})) {
              const row = document.createElement("tr");
              const name = document.createElement("th");
              const cell = document.createElement("td");
              name.textContent = key;
              cell.textContent = value !== null && typeof value === "object" ? JSON.stringify(value) : String(value);
              row.append(name, cell);
              table.append(row);
            }
            if (!table.children.length) {
              const message = document.createElement("p");
              message.textContent = "This feature has no attributes.";
              content.append(message);
            } else content.append(table);
          }
          if (unique.length > 20) {
            const message = document.createElement("p");
            message.textContent = `Showing 20 of ${unique.length} overlapping features. Zoom in to narrow the query.`;
            content.append(message);
          }
          return content;
        }
  function basemaps(map) {
    let selected = "aerial";
    if (!map.getSource("osm")) {
      map.addSource("osm", { type: "raster", tiles: ["https://tile.openstreetmap.org/{z}/{x}/{y}.png"],
        tileSize: 256, maxzoom: 19, attribution: "&copy; OpenStreetMap contributors" });
      map.addLayer({ id: "osm", type: "raster", source: "osm", layout: { visibility: "none" } }, "satellite");
    }
    return [
      { id: "aerial", label: "Aerial (Esri / LINZ)", group: "basemap", colour: "#719568",
        description: "Esri World Imagery; LINZ aerial imagery takes over at zoom 14. Internet required." },
      { id: "osm", label: "OpenStreetMap", group: "basemap", colour: "#d5cdb5",
        description: "OpenStreetMap street tiles. Internet required; standard provider attribution and usage policy apply." },
    ].map(entry => Object.assign(entry, {
      getVisible: () => selected === entry.id,
      setVisible: on => {
        if (!on) return;
        selected = entry.id;
        ["satellite", "linz-aerial", "osm"].forEach(id =>
          map.setLayoutProperty(id, "visibility",
            (selected === "aerial" ? id !== "osm" : id === "osm") ? "visible" : "none"));
      },
    }));
  }
  // LAYERS DRAPED ON 3D TERRAIN, REDRAWN WHEN THEIR TILES CHANGE. With terrain
  // on, MapLibre paints every draped layer into a texture per terrain tile and
  // reuses it until a source tile under it reloads (a filter or data change).
  // Its own test for "under it" (5.24.0 freeRtt) compares overscaled zooms, so
  // a source tile shown past its maxzoom (overscaled z19, real z15) never
  // matches a terrain tile at the same overscaled zoom (real z19): the old
  // paint stays. Measured at 3 Poole Lane, Queenstown, z19.7 in 3D: selecting
  // the house next door left the first house's selection outline on the
  // ground until the view moved to another zoom; 23 of 23 terrain tiles kept
  // their texture. Here the test is on the tiles' real positions: one covers
  // the other. Returns how many terrain tiles were marked for repainting.
  function tilesOverlap(a, b) {
    const d = b.z - a.z;
    return d >= 0 ? (b.x >> d) === a.x && (b.y >> d) === a.y
      : (a.x >> -d) === b.x && (a.y >> -d) === b.y;
  }
  function refreshDraped(terrain, tileID) {
    const manager = terrain && (terrain.tileManager || terrain.sourceCache);
    const tiles = manager && manager._tiles;
    const source = tileID && tileID.canonical;
    if (!tiles || !source) return 0;
    let n = 0;
    for (const key in tiles) {
      const tile = tiles[key], own = tile && tile.tileID && tile.tileID.canonical;
      if (!own || !tile.rtt || !tile.rtt.length || !tilesOverlap(source, own)) continue;
      tile.rtt = [];
      n++;
    }
    return n;
  }
  // every source tile that (re)loads repaints the draped ground over it
  function keepDrapedFresh(map) {
    map.on("data", e => {
      if (e.dataType !== "source" || !e.tile || !map.terrain) return;
      if (refreshDraped(map.terrain, e.tile.tileID)) map.triggerRepaint();
    });
  }
  const api = { Interaction, Legend, basemaps, aerialStyle, sorted, safeURL, validCatalogue, uniqueFeatures,
    tilesOverlap, refreshDraped, keepDrapedFresh,
    attributeContent, facetColorExpression, facetOutlineExpression, facetValidExpression,
    facetLegendElement, facetFillOpacity: FACET_FILL_OPACITY };
  root.MapLayers = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window === "undefined" ? globalThis : window);
