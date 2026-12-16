/**
 * Random buildings through bill_tool.js: whatever a reader types on a card,
 * the sums use it and the figures stay sane.
 *
 * The hand-written tests typed figures near the estimate, so a limit that
 * only bit far from it went unseen: 110,000 kWh a year typed on a building
 * estimated at 785,000 came back as 157,000. Here 300 buildings are drawn at
 * random (home or business, 20-20,000 m2, any household, battery, plan,
 * prices, money assumptions, system prices) and each is given a yearly use
 * 0.01-100x the estimate, or bills 0.05-50x, through the saved state the
 * card itself reads (btEvaluateFor). For every one:
 *   1. every headline figure is a finite number;
 *   2. the use, bill, price, system price, panel life and loan typed are the
 *      ones used;
 *   3. the parts of use add up, grid power is no more than use, and the
 *      bill is no less than its daily charges;
 *   4. the workings re-add (Wk.verify);
 *   5. more use never lowers the bill;
 *   6. solar never raises the bill.
 * Seeded, so a failure repeats. More: node tests/test_bill_inputs.mjs <seed> <n>
 *
 * Run:  node tests/test_bill_inputs.mjs
 */
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const E = require("../economics.js");
globalThis.Wk = require("../workings.js").Wk;
const store = {};
globalThis.localStorage = { getItem: k => (k in store ? store[k] : null), setItem: (k, v) => { store[k] = String(v); }, removeItem: k => { delete store[k]; } };
Object.assign(globalThis, { simulateDay: E.simulateDay, systemCost: E.systemCost, costPerKw: E.costPerKw, BATTERY_DEFAULTS: E.BATTERY_DEFAULTS, econ: E.getEcon() });
const B = require("../bill_tool.js");

let seed = +(process.argv[2] || 1);
const rnd = () => { seed = (seed * 1664525 + 1013904223) >>> 0; return seed / 4294967296; };
const pick = a => a[Math.floor(rnd() * a.length)];
const logU = (lo, hi) => Math.exp(Math.log(lo) + rnd() * (Math.log(hi) - Math.log(lo)));
const U = (lo, hi) => lo + rnd() * (hi - lo);
const maybe = (p, f) => rnd() < p ? f() : undefined;
const peak = { summer: 0.75, autumn: 0.55, winter: 0.35, spring: 0.6 };
const genFor = kwp => B.BT_SEASONS.map(s => Array.from({ length: 24 }, (_, h) => h >= 7 && h <= 19 ? kwp * peak[s] * Math.sin(Math.PI * (h - 7) / 12) : 0));

const N = +(process.argv[3] || 300);
const ran = { use: 0, bills: 0 };
const faults = {};
const fault = (kind, detail) => { (faults[kind] = faults[kind] || []).push(detail); };
const fin = v => typeof v === "number" && Number.isFinite(v);

for (let i = 0; i < N; i++) {
  const type = pick(["home", "business"]);
  const roofM2 = logU(20, 20000), kwp = logU(0.4, Math.max(1, roofM2 / 8));
  const prof = Object.assign({ type }, B.BT_DEFAULTS[type], {
    people: 1 + Math.floor(rnd() * 8), heating: pick(["heatpump", "electric", "gas", "none"]), water: pick(["electric", "heatpump", "gas"]),
    evs: pick([0, 0, 1, 2, 3]), evOnSun: rnd() < 0.5, battery: pick([0, 0, 5, 10, 27.5, 200]) });
  const own = {};
  const put = (k, p, f) => { if (rnd() < p) own[k] = f(); };
  const pf = type === "business" ? "biz" : "home";
  put(pf + "_peak_c", 0.4, () => +U(0, 90).toFixed(2)); put(pf + "_offpeak_c", 0.4, () => +U(0, 60).toFixed(2));
  put(pf + "_daily", 0.4, () => +U(0, 12).toFixed(2)); put(pf + "_buy_c", 0.3, () => +U(0, 80).toFixed(2));
  put(pf + "_peak_sell_c", 0.3, () => +U(0, 40).toFixed(2)); put(pf + "_offpeak_sell_c", 0.3, () => +U(0, 40).toFixed(2));
  put("plan", 0.4, () => pick(["flat", "tou"])); put("real_prices", 0.3, () => rnd() < 0.5);
  put("life_years", 0.3, () => 5 + Math.floor(rnd() * 36)); put("cpi_pct", 0.3, () => +U(-2, 9).toFixed(1));
  put("degradation_pct", 0.3, () => +U(0, 5).toFixed(1));
  for (const k of ["peak_change_pct", "offpeak_change_pct", "peak_sell_change_pct", "offpeak_sell_change_pct"]) put(k, 0.25, () => +U(-30, 25).toFixed(1));
  put("loan_rate_pct", 0.3, () => +U(0, 18).toFixed(2)); put("loan_years", 0.3, () => 1 + Math.floor(rnd() * 40));
  put("inverter_cost_pct", 0.2, () => +U(0, 60).toFixed(0)); put("battery_replace_cost_pct", 0.2, () => +U(0, 150).toFixed(0));
  put("peak_hours", 0.2, () => { const a = Math.floor(U(0, 11)), b = a + 1 + Math.floor(U(0, 5)), c = Math.floor(U(12, 22)), d = Math.min(24, c + 1 + Math.floor(U(0, 5))); return [[a, b], [c, d]]; });
  const sys = { solarPerKw: maybe(0.3, () => Math.round(logU(300, 9000))) || null, battPerKwh: maybe(0.3, () => Math.round(logU(100, 4000))) || null };
  const ctx = { lat: U(-47, -34.5), roofM2, kwp, gen: genFor(kwp), seasonDays: null, area: null };
  const tag = () => JSON.stringify({ i, type, roofM2: Math.round(roofM2), kwp: +kwp.toFixed(1), prof, own, sys, calib });
  let calib = null;
  try {
    const base = B.btWithOwn(own, () => B.btEvaluate(ctx, prof, null, B.btTariffFromEcon(type === "business", null), sys));
    const est = base.useKwh, bm0 = B.btBillMonths(base.run, prof.battery > 0);
    const mode = pick(["none", "total", "winter", "summer", "both"]);
    if (mode === "total") calib = { total: +(est * logU(0.01, 100)).toFixed(0) };
    else if (mode !== "none") { calib = {}; const f = logU(0.05, 50), g = f * logU(0.4, 2.5);
      if (mode !== "summer") calib.winter = Math.round(bm0.winter.now.value * f) || 1;
      if (mode !== "winter") calib.summer = Math.round(bm0.summer.now.value * g) || 1; }
    if (calib && calib.total === 0) calib.total = 1;
    const bid = 1000 + i;
    localStorage.setItem(B.btStoreKey(bid), JSON.stringify({ type, [type]: prof, calib, sys, econ: own }));
    const r = B.btEvaluateFor(bid, type === "business", ctx);
    B.btWithOwn(own, () => {
    const tariff = B.btWithOwn(own, () => B.btTariffFromEcon(type === "business", null));
    const Nn = r.nodes, Y = r.run.year;

    // 1. every headline is a finite number
    const heads = { useKwh: r.useKwh, genKwh: r.genKwh, nowBill: Y.nowBill, solarCost: r.solarCost, battCost: r.battCost,
      solarSave: r.solarSave, battSave: r.battSave, netYear: r.netYear, netShown: r.netShown,
      lifeRetail: r.solarRet.lifeRetail, lifeExport: r.solarRet.lifeExport, saveAvg: Nn.saveAvg.value, repAvg: Nn.repAvg.value };
    for (const [k, v] of Object.entries(heads)) if (!fin(v)) fault("1 not a number: " + k, tag());
    for (const ret of [r.solarRet, r.battRet].filter(Boolean)) {
      if (ret.irr != null && !fin(ret.irr)) fault("1 not a number: irr", tag());
      if (ret.payback != null && !(fin(ret.payback) && ret.payback >= 0)) fault("1 payback negative or not a number", tag());
      if (ret.rows.some(q => !fin(q.saving) || !fin(q.net))) fault("1 not a number: a year's row", tag());
    }
    // 2. what was typed is what is used
    if (calib && calib.total) ran.use++;
    if (calib && !calib.total) ran.bills++;
    if (calib && calib.total) { if (Math.abs(r.useKwh - calib.total) > 1e-6 * calib.total + 1e-6) fault("2 typed yearly use not used", tag() + ` got ${r.useKwh}`); }
    if (calib && !calib.total) {
      const bm = B.btBillMonths(r.run, prof.battery > 0);
      for (const s of Object.keys(calib)) {
        const floor = tariff.daily * 31;
        if (calib[s] > floor * 1.05 && Math.abs(bm[s].now.value - calib[s]) > 0.03 * calib[s])
          fault("2 typed bill not matched (card would warn)", `${s} typed ${calib[s]} got ${Math.round(bm[s].now.value)} ` + tag());
      }
    }
    if (sys.solarPerKw && Math.abs(r.solarCost - sys.solarPerKw * kwp) > 1e-6 * r.solarCost) fault("2 typed solar price not used", tag());
    if (sys.battPerKwh && prof.battery && Math.abs(r.battCost - sys.battPerKwh * prof.battery) > 1e-6 * r.battCost) fault("2 typed battery price not used", tag());
    for (const [k, key] of [["peak", "_peak_c"], ["offpeak", "_offpeak_c"]]) if (!tariff.flat && own[pf + key] != null && tariff[k] !== own[pf + key]) fault("2 typed price not used: " + k, tag());
    if (tariff.flat && own[pf + "_buy_c"] != null && tariff.peak !== own[pf + "_buy_c"]) fault("2 typed flat price not used", tag());
    if (own[pf + "_daily"] != null && tariff.daily !== own[pf + "_daily"]) fault("2 typed daily charge not used", tag());
    if (own.life_years && r.solarRet.rows.length !== own.life_years && r.solarRet.years !== own.life_years) fault("2 typed panel life not used", tag() + ` rows ${r.solarRet.rows.length} years ${r.solarRet.years}`);
    if (own.loan_years && Nn.loanYears.value !== own.loan_years) fault("2 typed loan term not used", tag() + ` got ${Nn.loanYears.value}`);
    if (own.loan_rate_pct != null && Math.abs(Nn.loanRate.value * (Nn.loanRate.unit === "share" ? 100 : 1) - own.loan_rate_pct) > 1e-9) fault("2 typed loan rate not used", tag() + ` got ${Nn.loanRate.value} ${Nn.loanRate.unit}`);
    // 3. things add up
    const parts = Object.values(r.yearParts).reduce((a, b) => a + b, 0);
    if (Math.abs(parts - r.useKwh) > 1e-6 * Math.max(1, r.useKwh)) fault("3 parts do not add up to the yearly use", tag());
    if (Y.solarImport > r.useKwh * (1 + 1e-9) + 1e-6) fault("3 grid power exceeds use", tag());
    if (Y.nowBill < tariff.daily * 365 * 0.999 - 1e-6) fault("3 bill under the daily charges", tag());
    // 4. the workings agree with themselves
    for (const k of ["useYear", "nowBill", "solarBill", "solarSave", "battSave", "saveAvg", "repAvg", "solarNet", "battNet", "allCost"]) {
      const n = Nn[k]; if (!n) continue;
      const v = Wk.verify(n);
      if (!v.ok) fault("4 workings do not verify: " + k, tag());
    }
    // 5. more use never lowers the bill
    if (calib && calib.total) {
      const more = B.btWithOwn(own, () => B.btEvaluate(ctx, prof, { total: calib.total * 1.5 }, tariff, sys));
      if (more.run.year.nowBill < Y.nowBill - 1e-6) fault("5 more use lowered the bill", tag());
    }
    // 6. solar never raises the first year's bill beyond today's
    if (Y.solarBill != null && Y.solarBill > Y.nowBill + 1e-6) fault("6 bill with solar above bill today", tag() + ` ${Y.solarBill} > ${Y.nowBill}`);
    });
  } catch (e) { fault("0 threw: " + String(e.message).slice(0, 90), tag()); }
}
const kinds = Object.keys(faults).sort();
for (const k of kinds) console.log(`  FAIL  ${k}: ${faults[k].length} of ${N} buildings\n        e.g. ${faults[k][0].slice(0, 700)}`);
// the draw must have typed a use and bills often enough to mean something
if (N >= 300 && !(ran.use > 30 && ran.bills > 90)) { console.log(`  FAIL  too few typed cases: ${ran.use} yearly uses, ${ran.bills} with bills`); kinds.push("coverage"); }
console.log(`\n${N} random buildings (${ran.use} with a typed yearly use, ${ran.bills} with typed bills): ${kinds.length ? kinds.length + " kinds of fault" : "no faults"}`);
process.exit(kinds.length ? 1 : 0);
