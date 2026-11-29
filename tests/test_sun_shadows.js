// Sun simulation (sun_shadows.js): the shadow sweep checked against geometry
// worked by hand, and the sun's position against the solstice noon altitude.
const assert = require("assert");
const { SunCore, sunPosition, nzToUtc } = require("../sun_shadows.js");

const core = SunCore(null);
const { T, W, NONE } = core;
let n = 0;
const t = (name, fn) => { try { fn(); n++; } catch (e) { e.message = name + ": " + e.message; throw e; } };

// A 768 x 768 block at 1 m a pixel, flat ground at 100 m, with boxes on it.
// Box coordinates are block pixels; the centre tile is 256..511 both ways.
function block(boxes) {
  const H = new Float32Array(W * W).fill(100);
  for (const b of boxes) for (let y = b.y0; y < b.y1; y++) for (let x = b.x0; x < b.x1; x++) H[y * W + x] = 100 + b.h;
  return H;
}
const at = (F, x, y) => F[(y - T) * T + (x - T)];          // a centre-tile field at block pixel (x, y)
const none = () => NONE;
const run = (H, az, alt, edge) => core.sweep(H, 0, 0, 1, az, Math.tan(alt * Math.PI / 180), edge || none, true);

t("a 10 m box at 30 degrees casts 17.3 m", () => {
  // sun due north: the shadow falls south (+y)
  const H = block([{ x0: 370, x1: 390, y0: 300, y1: 320, h: 10 }]);
  const { E } = run(H, 0, 30);
  let len = 0;
  for (let y = 320; y < 360; y++) { if (at(E, 380, y) > 0) len = y - 320 + 1; else break; }
  assert.ok(Math.abs(len - 10 / Math.tan(Math.PI / 6)) <= 1, "shadow " + len + " m");
  assert.ok(!(at(E, 380, 298) > 0), "lit on the sun side");
  assert.ok(!(at(E, 380, 310) > 0), "its own roof is lit");
});

t("the shadow turns with the sun", () => {
  // sun due west at 45 degrees: a 10 m box shades 10 m to its east
  const H = block([{ x0: 370, x1: 390, y0: 370, y1: 390, h: 10 }]);
  const { E } = run(H, 270, 45);
  assert.ok(at(E, 395, 380) > 0 && at(E, 398, 380) > 0, "east side shaded");
  assert.ok(!(at(E, 402, 380) > 0), "ends near 10 m");
  assert.ok(!(at(E, 380, 395) > 0), "south side lit");
});

t("a tall building shades the roof and wall of a low one behind it", () => {
  // 20 m tower, then a 4 m house 6 m south of it; sun north at 25 degrees
  const H = block([{ x0: 360, x1: 400, y0: 300, y1: 320, h: 20 },
                   { x0: 370, x1: 390, y0: 326, y1: 340, h: 4 }]);
  const { E, I } = run(H, 0, 25);
  // shadow height arriving at the house's near edge: 20 - 6 tan 25 = 17.2 m
  assert.ok(at(E, 380, 330) > 0, "house roof in shade");
  assert.ok(Math.abs(at(I, 380, 326) - 100 - (20 - 7 * Math.tan(25 * Math.PI / 180))) < 0.6, "incoming height");
  // the 3D rule: a wall point at height z is shaded when the incoming height is above it
  assert.ok(at(I, 380, 325) > 100 + 3, "north wall shaded at 3 m");
  // with the house alone, its roof is in sun
  const alone = run(block([{ x0: 370, x1: 390, y0: 326, y1: 340, h: 4 }]), 0, 25);
  assert.ok(!(at(alone.E, 380, 330) > 0), "lit without the tower");
});

t("a lower building beyond the shadow's reach stays lit", () => {
  // 10 m box, sun 45 degrees: shade reaches 10 m; a 2 m shed 12 m away is clear
  const H = block([{ x0: 370, x1: 390, y0: 300, y1: 320, h: 10 },
                   { x0: 370, x1: 390, y0: 332, y1: 340, h: 2 }]);
  const { E } = run(H, 0, 45);
  assert.ok(!(at(E, 380, 334) > 0), "shed roof lit");
});

t("hills beyond the block shade through the edge", () => {
  // the coarser level says the shadow arriving from the north is 300 m up
  const H = block([]);
  const { E } = run(H, 0, 10, () => 400);
  assert.ok(at(E, 300, 300) > 0 && at(E, 500, 500) > 0, "whole tile in the hill's shade");
  const clear = run(H, 0, 10, () => 90);
  assert.ok(!(clear.E[0] > 0), "a low edge casts nothing");
});

t("solstice noon altitude in Queenstown", () => {
  // 90 - 45.03 - 23.44 = 21.5 degrees at 21 June solar noon; 68.4 at 21 December
  let maxJun = 0, maxDec = 0;
  for (let m = 11 * 60; m <= 15 * 60; m += 2) {
    maxJun = Math.max(maxJun, sunPosition(nzToUtc("2026-06-21", m), -45.03, 168.66).altitude);
    maxDec = Math.max(maxDec, sunPosition(nzToUtc("2026-12-21", m), -45.03, 168.66).altitude);
  }
  assert.ok(Math.abs(maxJun - 21.53) < 0.3, "June " + maxJun);
  assert.ok(Math.abs(maxDec - 68.4) < 0.3, "December " + maxDec);
  // afternoon sun is in the north-west: azimuth between 270 and 360
  const pm = sunPosition(nzToUtc("2026-06-21", 15 * 60), -45.03, 168.66);
  assert.ok(pm.azimuth > 300 && pm.azimuth < 345, "3 pm azimuth " + pm.azimuth);
});

console.log(`sun shadows: ${n} checks passed`);
