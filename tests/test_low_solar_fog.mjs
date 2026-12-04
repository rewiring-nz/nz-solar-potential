/**
 * MODIS fog in low_solar.js (index.json "fog", tools/research/fog_modis/fog_qmap.py):
 * a day whose bit is set has its clearness capped at fog.cap; a fog_cell qmap
 * applies only on days the mask does not cover; a cell under a station qmap
 * takes no fog.
 *
 * Run:  node tests/test_low_solar_fog.mjs
 */

import { createRequire } from "node:module";
import assert from "node:assert/strict";
const require = createRequire(import.meta.url);
const LS = require("../low_solar.js");

const SEASONS = ["summer", "autumn", "winter", "spring"];
const day = Array.from({ length: 24 }, (_, h) => (h >= 7 && h < 17 ? 2 : 0));
const curve = { seasons: SEASONS, gen: SEASONS.map(() => day.slice()) };
const LAT = -45.0;

// three years of days at clearness 0.6, from 1999-01-01
const t0 = Date.UTC(1999, 0, 1), n = 365 * 3;
const mj = new Float32Array(n), month = new Uint8Array(n), year = new Uint16Array(n);
for (let i = 0; i < n; i++) {
  const d = new Date(t0 + i * 86400000);
  month[i] = d.getUTCMonth(); year[i] = d.getUTCFullYear();
  const doy = Math.floor((t0 + i * 86400000 - Date.UTC(year[i], 0, 1)) / 86400000) + 1;
  mj[i] = 0.6 * LS.h0(LAT, doy).h;
}

// fog mask from 2000-01-01 for 366 days, fog on 2000-07-01 to 2000-07-05
const start = "2000-01-01", days = 366;
const bits = new Uint8Array(Math.ceil(days / 8));
const fogDays = [];
for (let k = 182; k < 187; k++) { bits[k >> 3] |= 1 << (k & 7); fogDays.push(365 + k); }
const b64 = Buffer.from(bits).toString("base64");
const ident = [0, 0.5, 1, 1.5, 2, 10];
const halve = Array.from({ length: 12 }, () => ({ level: 0.5, era5: ident, station: ident }));
const ix = { fog: { start, days, cap: 0.2, cells: { c: b64 } },
             qmaps: [{ fog_cell: "c", cells: ["c"], months: halve }] };

// a station map in force: no fog
assert.equal(LS.fogMask(ix, "c", { cells: ["c"], months: halve }, t0), null, "station-mapped cell takes no fog");
const fog = LS.fogMask(ix, "c", ix.qmaps[0], t0);
assert.equal(fog.from, 365, "mask starts at 2000-01-01");

const cell = { name: "c", lat: LAT, lon: 169, t0, mj, month, year, qmap: ix.qmaps[0], fog };
const plain = { ...cell, qmap: null, fog: null };
const g = LS.dailyGen(cell, curve).gen;
const p = LS.dailyGen(plain, curve).gen;

// fogged days: a fifth of a cloudless day against 0.6 of one
const july = i => year[i] === 2000 && month[i] === 6 && !fogDays.includes(i);
const clearJuly = [...Array(n).keys()].filter(july);
const avgClear = clearJuly.reduce((s, i) => s + g[i], 0) / clearJuly.length;
for (const i of fogDays) assert.ok(g[i] < 0.5 * avgClear, `fog day ${i} is dark: ${g[i].toFixed(2)} vs ${avgClear.toFixed(2)}`);
// inside the mask, a day without fog keeps ERA5's sunlight (no qmap)
const i2000 = 365 + 100;
assert.ok(Math.abs(g[i2000] / p[i2000] - g[i2000 + 1] / p[i2000 + 1]) < 1e-9, "unfogged mask days scale alike");
// outside the mask the fog qmap applies: 1999 days relative to 2000 days at the same date are halved
const r1999 = (g[100] / g[i2000]) / (p[100] / p[i2000]);
assert.ok(Math.abs(r1999 - 0.5) < 0.02, `qmap halves days before the mask: ${r1999.toFixed(3)}`);
console.log("low_solar fog: ok");
