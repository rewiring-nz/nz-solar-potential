/* The map's right-click menu (long-press on touch).
 *
 * Panel items act through the hand editor (panel_editor.js): each opens the
 * roof under the pointer in the editor and then removes or adds through the
 * editor's own paths, so every action is one Cmd/Ctrl-Z undo step, the edits
 * are kept per roof until the page reloads, and generation.js, the card and
 * the money pills reprice from the panels left. Nothing here computes a
 * figure.
 *
 * Toggle items click the existing button (3D, Individual panel economics,
 * the $ money button), so the button's own handler runs and its state stays
 * the one source of truth; the tick is read back from the button.
 *
 * The browser's own menu is suppressed only over the map: MapLibre already
 * prevents it on the canvas container and fires "contextmenu" there (on a Mac
 * after the right button comes up, so a right-drag that tilts the map is
 * told apart and opens nothing). Elsewhere the browser's menu is untouched.
 */
(function () {
  "use strict";

  const LONG_PRESS_MS = 550;    // a held finger becomes a right-click
  const MOVE_TOL_PX = 10;       // a finger or right button that moves this far is a pan/tilt
  const PANEL_LAYERS = ["live-panels-fill", "panels-fill"];

  let menu = null, openedAt = 0, rightDown = null;

  function close() {
    if (!menu) return;
    menu.remove();
    menu = null;
  }

  function buildingAt(point) {
    try {
      const f = map.queryRenderedFeatures([point.x, point.y], { layers: ["buildings-fill"] })[0];
      return f ? f.properties.building_id : null;
    } catch (e) { return null; }
  }

  function panelUnder(point, bid) {
    const layers = PANEL_LAYERS.filter(id => map.getLayer(id));
    if (!layers.length) return false;
    try {
      return map.queryRenderedFeatures([point.x, point.y], { layers })
        .some(f => f.properties.building_id === bid);
    } catch (e) { return false; }
  }

  const pressed = id => {
    const b = document.getElementById(id);
    return !!b && (b.classList.contains("active") || b.getAttribute("aria-pressed") === "true");
  };
  const clickButton = id => { const b = document.getElementById(id); if (b) b.click(); };

  function items(point) {
    const PE = window.PanelEditor;
    const bid = buildingAt(point);
    const out = [];
    if (PE && bid != null) {
      const editing = PE.isActive() && PE.buildingId() === bid;
      if (!editing) out.push({ label: "Edit this roof’s panels", run: () => PE.editAt(bid, point) });
      else if (PE.canUndo()) out.push({ label: "Reset this roof’s panels", hint: "the map’s layout", run: () => PE.resetAt(bid, point) });
      out.push({ label: "Remove panels from this face", run: () => PE.removeFaceAt(bid, point) });
      out.push({ label: "Remove panels in an area…", hint: "drag a box", run: () => PE.clearArea(bid, point) });
      const open = PE.isActive() && PE.buildingId() === bid;
      if (open ? PE.panelAt(bid, point) >= 0 : panelUnder(point, bid)) {
        out.push({ label: "Remove this panel", run: () => PE.removeAt(bid, point) });
      } else if (!open || PE.canAddAt(bid, point)) {
        out.push({ label: "Add a panel here", run: () => PE.addAt(bid, point) });
      }
      if (open && PE.hasSelection()) out.push({ label: "Remove selected panels", run: () => PE.deleteSelected() });
    }
    if (PE && PE.canUndo()) out.push({ label: "Undo", hint: "⌘/Ctrl-Z", run: () => PE.undo() });
    if (out.length) out.push({ sep: true });
    if (document.getElementById("btn-3d")) {
      out.push({ label: "3D view", check: pressed("btn-3d"), run: () => clickButton("btn-3d") });
    }
    out.push({ label: "Individual panel economics", check: pressed("toggle-panel-econ"),
               run: () => clickButton("toggle-panel-econ") });
    out.push({ label: "Savings on the map ($)", check: pressed("toggle-money"),
               run: () => clickButton("toggle-money") });
    return out;
  }

  function open(point) {
    close();
    openedAt = Date.now();
    menu = document.createElement("div");
    menu.id = "map-context-menu";
    menu.setAttribute("role", "menu");
    menu.setAttribute("aria-label", "Map actions");
    for (const it of items(point)) {
      if (it.sep) {
        const hr = document.createElement("div");
        hr.className = "mcm-sep"; hr.setAttribute("role", "separator");
        menu.appendChild(hr);
        continue;
      }
      const b = document.createElement("button");
      b.type = "button";
      b.setAttribute("role", it.check === undefined ? "menuitem" : "menuitemcheckbox");
      if (it.check !== undefined) b.setAttribute("aria-checked", it.check ? "true" : "false");
      b.innerHTML = `<span class="mcm-tick">${it.check ? "✓" : ""}</span>`
        + `<span class="mcm-label"></span>` + (it.hint ? `<span class="mcm-hint"></span>` : "");
      b.querySelector(".mcm-label").textContent = it.label;
      if (it.hint) b.querySelector(".mcm-hint").textContent = it.hint;
      b.addEventListener("click", ev => { ev.stopPropagation(); close(); it.run(); });
      menu.appendChild(b);
    }
    menu.addEventListener("contextmenu", ev => ev.preventDefault());
    menu.addEventListener("keydown", ev => {
      const bs = [...menu.querySelectorAll("button")], i = bs.indexOf(document.activeElement);
      if (ev.key === "ArrowDown") { ev.preventDefault(); bs[(i + 1) % bs.length].focus(); }
      if (ev.key === "ArrowUp") { ev.preventDefault(); bs[(i - 1 + bs.length) % bs.length].focus(); }
    });
    document.body.appendChild(menu);
    // placed at the pointer, flipped to stay on screen
    const rect = map.getCanvas().getBoundingClientRect();
    const x = rect.left + point.x, y = rect.top + point.y;
    const w = menu.offsetWidth, h = menu.offsetHeight;
    menu.style.left = Math.max(4, x + w > innerWidth - 4 ? x - w : x) + "px";
    menu.style.top = Math.max(4, y + h > innerHeight - 4 ? y - h : y) + "px";
    const first = menu.querySelector("button");
    if (first) first.focus({ preventScroll: true });
  }

  function wire() {
    map.on("contextmenu", ev => {
      const oe = ev.originalEvent || {};
      // a right-drag tilted or turned the map: no menu
      if (rightDown && Math.hypot(oe.clientX - rightDown.x, oe.clientY - rightDown.y) > MOVE_TOL_PX) return;
      // Android fires contextmenu after the same long-press the timer caught
      if (Date.now() - openedAt < 800) return;
      open(ev.point);
    });
    const cvs = map.getCanvasContainer();
    cvs.addEventListener("mousedown", e => { if (e.button === 2) rightDown = { x: e.clientX, y: e.clientY }; }, true);

    // long-press: one finger held still
    let timer = null, start = null;
    const cancel = () => { clearTimeout(timer); timer = null; };
    cvs.addEventListener("touchstart", e => {
      cancel();
      if (e.touches.length !== 1) return;
      const t = e.touches[0];
      start = { x: t.clientX, y: t.clientY };
      timer = setTimeout(() => {
        timer = null;
        if (Date.now() - openedAt < 800) return;
        const r = map.getCanvas().getBoundingClientRect();
        open({ x: start.x - r.left, y: start.y - r.top });
      }, LONG_PRESS_MS);
    }, { passive: true });
    cvs.addEventListener("touchmove", e => {
      const t = e.touches[0];
      if (!timer || !t || Math.hypot(t.clientX - start.x, t.clientY - start.y) > MOVE_TOL_PX) cancel();
    }, { passive: true });
    cvs.addEventListener("touchend", cancel);
    cvs.addEventListener("touchcancel", cancel);

    // close on Escape, an outside press, or the map moving under it
    document.addEventListener("keydown", e => { if (e.key === "Escape" && menu) { e.stopPropagation(); close(); } }, true);
    // the press that closes the menu does nothing else on the map (it would
    // otherwise add a panel in the editor, or open the roof under it)
    let swallowUntil = 0;
    document.addEventListener("pointerdown", e => {
      if (!menu || menu.contains(e.target)) return;
      close();
      if (cvs.contains(e.target)) swallowUntil = Date.now() + 600;
    }, true);
    cvs.addEventListener("click", e => { if (Date.now() < swallowUntil) { e.stopPropagation(); swallowUntil = 0; } }, true);
    map.on("movestart", () => { if (Date.now() - openedAt > 300) close(); });
    window.addEventListener("blur", close);
  }

  window.MapContextMenu = { _wire: wire, open, close, isOpen: () => !!menu };
})();
