// The pass rules of tools/site_checks.mjs: what each browser check prints
// when it passes and when it finds a fault, and which failed requests count.
import assert from "node:assert/strict";
import { verdict, unexpectedMisses, CHECKS } from "../tools/site_checks.mjs";

let n = 0;
const ok = (name, out) => { assert.equal(verdict(name, out), true, `${name} should pass on ${JSON.stringify(out)}`); n++; };
const bad = (name, out) => { assert.equal(verdict(name, out), false, `${name} should fail on ${JSON.stringify(out)}`); n++; };

ok("card_check", "card faults 0\n");
ok("input_check", "input faults 0\n");
bad("input_check", "input faults 1\nyearly use: typed 110000 (0.05x the estimate), the card uses 157000");
bad("input_check", "open a building in Panel Layout first");
bad("card_check", "card faults 1\nopened: yellow box says 3 panels, slider says 4");
ok("text_check", "ok: no broken text");
bad("text_check", "FAIL: 'undefined' in #bldg-energy");
ok("overflow_check", "overflow 0\n\n\noverlaps 0\n");
bad("overflow_check", "overflow 0\n\n\noverlaps 2\nbutton over card");
bad("overflow_check", "overflow 3\n\n\noverlaps 0\n");
ok("contrast_check", "LIGHT 0\n\n\nDARK 0\n");
// the dark-theme label found on 4 Dec 2026
bad("contrast_check", 'LIGHT 0\n\n\nDARK 1\n1.29 <span.> "Viewing configured deployment data" rgb(0, 0, 0)');
bad("contrast_check", "LIGHT 2\n...\n\nDARK 0\n");
ok("money_check", "ok: map and card agree on 12 roofs");
bad("money_check", "FAIL: page hooks missing");
ok("econ_check", "ok: pricing identical at 3 sizes for 175 roofs");
bad("econ_check", "FAIL: no roof priced (is panel economics on?)");
// a check that returned nothing, or threw, is a fault, never a pass
for (const name of Object.keys(CHECKS)) { bad(name, ""); bad(name, undefined); }
assert.throws(() => verdict("no_such_check", "ok"));

const misses = unexpectedMisses([
  { url: "https://x/data/addresses/index.json?v=97", status: 404 },      // optional shard index
  { url: "http://localhost:8015/api/refit", status: 404 },               // live-server probe
  { url: "https://x/climate/era5/index.json", status: 404 },             // the Resilience data
  { url: "https://x/favicon.ico", status: 404 },
  { url: "https://x/home_cut.js", status: 999, failure: "net::ERR_SOCKET_NOT_CONNECTED" },
  { url: "https://x/rooftop-solar.html", status: 200 },
]);
assert.deepEqual(misses.map(m => m.url),
  ["https://x/climate/era5/index.json", "https://x/favicon.ico", "https://x/home_cut.js"]); n++;

console.log(`site checks: ${n} pass rules checked`);
