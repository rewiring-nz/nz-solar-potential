// Money-mode check for rooftop-solar.html, run in the browser console (or a
// browser automation tool) in Panel Layout at zoom 16+.
//
// A roof's money pill on the map must equal the net saving its card shows
// when it is opened: 43 Ballarat St read $1,600/yr on the map and $1,700/yr
// on its card until 7 Nov, because the map priced closed roofs another way.
// This opens up to N roofs in view, one after another, and compares the
// card's figure with the figure the map prices that roof at (roofMoney).
//
// Expected output: "ok: map and card agree on N roofs".
(async (N = 12) => {
  const map = window.__map;
  if (!map || !window.__roofMoney) return "FAIL: page hooks missing";
  const ids = [...new Set(map.queryRenderedFeatures({ layers: ["buildings-fill"] })
    .map(f => f.properties.building_id))];
  const before = Object.fromEntries(ids.map(id => [id, window.__roofMoney(id)]));
  const priced = ids.filter(id => before[id] != null).slice(0, N);
  if (!priced.length) return "FAIL: no roof priced (zoom in, Panel Layout)";
  const bad = [];
  let skipped = 0;   // roofs with no point on screen that a click reaches
  for (const id of priced) {
    const f = map.queryRenderedFeatures({ layers: ["buildings-fill"] }).find(x => x.properties.building_id === id);
    if (!f) continue;
    window.__moneyCheck = null;
    // click a point that is on this roof, as a reader would. The middle of
    // the outline is off the roof for an L or U shape, and can be on a
    // neighbour drawn over it: that click opened nothing, and the check
    // reported "card did not open" for 1 to 3 roofs in 12 on every run. Try
    // the middle first, then points between pairs of corners.
    const ring = f.geometry.type === "Polygon" ? f.geometry.coordinates[0] : f.geometry.coordinates[0][0];
    const mid = ring.reduce((a, [x, y]) => [a[0] + x / ring.length, a[1] + y / ring.length], [0, 0]);
    const tries = [mid];
    for (let i = 0; i < ring.length; i++) for (let j = i + 2; j < ring.length; j++)
      tries.push([(ring[i][0] + ring[j][0]) / 2, (ring[i][1] + ring[j][1]) / 2]);
    const hits = p => { const q = map.queryRenderedFeatures(map.project(p), { layers: ["buildings-fill"] })[0]; return q && q.properties.building_id === id; };
    const at = tries.find(hits);
    if (!at) { skipped++; continue; }
    const lngLat = new maplibregl.LngLat(at[0], at[1]);
    map.fire("click", { point: map.project(lngLat), lngLat, originalEvent: {} });
    // up to 20 s: the check is about agreement, not speed, and a runner that
    // draws the map in software opened some cards after the 6 s once allowed
    for (let i = 0; i < 100 && !(window.__moneyCheck && window.__moneyCheck.buildingId === id); i++) {
      await new Promise(r => setTimeout(r, 200));
    }
    const c = window.__moneyCheck;
    if (!c) { bad.push(`#${id}: card did not open within 20 s`); continue; }
    if (c.buildingId !== id) { bad.push(`#${id}: the click opened #${c.buildingId} instead`); continue; }
    if (Math.abs(c.card - before[id]) > 0.5) bad.push(`#${id}: map ${before[id]} before opening, card ${c.card}`);
    if (c.pill != null && Math.abs(c.card - c.pill) > 0.5) bad.push(`#${id}: map ${c.pill} while open, card ${c.card}`);
  }
  const tested = priced.length - skipped;
  if (tested < Math.min(3, priced.length)) return `FAIL: only ${tested} of ${priced.length} roofs could be clicked`;
  return bad.length ? `FAIL: ${bad.length} of ${tested} roofs differ: ${bad.slice(0, 5).join("; ")}`
                    : `ok: map and card agree on ${tested} roofs`;
})();
