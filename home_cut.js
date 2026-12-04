// THE HOUSEHOLD CAP ENDS ON A WHOLE BLOCK, NOT ON A SCRAP.
//
// A home under the cap shows its first `cap` panels in fill order (14 kW, 28
// panels of 500 W). Fill order finishes one block of panels before starting
// the next, so the cut at panel `cap` often lands one to three panels into
// the next block: on 24 Panorama Terrace the two sunny faces hold 27 and the
// 28th was a lone panel on the shady face. Measured on the local layouts, the
// cut left a partial block of 1-3 panels on 1,654 of the 8,834 roofs over 28
// panels.
//
// Rule: when the run of panels that ends at the cap shares one array_id, is
// shorter than MIN_BLOCK, and the same array continues past the cap, the
// cut stops before that run. Nothing else moves: a roof whose cut ends a
// block, or whose run is MIN_BLOCK or longer, keeps the cap.
//
// orders: Map fill_order -> array_id for one building's panels (as many as
// are loaded). Returns the trimmed cap, or null when the cap stands or the
// panels needed to decide are not all loaded yet (the caller then uses cap).
(function (root) {
  const MIN_BLOCK = 4;   // panel_fitting.MIN_CLUSTER_PANELS: under this a group is confetti

  function trimHomeCut(orders, cap) {
    if (!orders || !orders.has(cap) || !orders.has(cap + 1)) return null;
    const arr = orders.get(cap);
    if (orders.get(cap + 1) !== arr) return null;      // the cut ends a block
    let run = 0;
    for (let o = cap; o > cap - MIN_BLOCK; o--) {
      if (o < 1) break;
      if (!orders.has(o)) return null;                  // not loaded: decide later
      if (orders.get(o) !== arr) break;
      run++;
    }
    if (run >= MIN_BLOCK || run >= cap) return null;
    return cap - run;
  }

  const api = { trimHomeCut, MIN_BLOCK };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.HomeCut = api;
})(globalThis);
