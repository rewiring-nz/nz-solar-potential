// Typed-equals-used check for rooftop-solar.html, run in the browser console
// (or a browser automation tool) with a building open in Panel Layout, like
// tools/card_check.js.
//
// A figure typed on the card must be the figure the card then shows and
// prices, and a setting moved in Assumptions & pricing must be kept:
//   - 110,000 kWh a year typed on a large building came back as 157,000,
//     because the match to a typed use was held to 0.2-5x the estimate;
//   - a typed bill was held the same way while the field showed the bill typed;
//   - a refused price (blank, negative) stayed on screen while the sums used
//     the old one, and a panel life of 0 years was kept;
//   - a slider moved in Assumptions & pricing was not saved for the next visit.
// The check types a yearly use at 1/20 and 20 times the estimate, a bill at
// 1/4 and 6 times the estimate, good and refused prices and a panel life, and
// moves one Assumptions slider. Everything is put back afterwards.
//
// Expected output: "input faults 0".
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const q = sel => document.querySelector(sel);
  const num = sel => { const e = q(sel); return e ? parseFloat(e.value) : NaN; };
  const type = async (sel, v) => {
    const e = q(sel);
    if (!e) return false;
    e.value = v; e.dispatchEvent(new Event("change", { bubbles: true }));
    await wait(900);
    return true;
  };
  if (!q("input[data-total]")) return "open a building in Panel Layout first";
  const out = [];
  const keys = Object.keys(localStorage).filter(k => /^billtool:|^solar:user-assumptions/.test(k));
  const kept = Object.fromEntries(keys.map(k => [k, localStorage.getItem(k)]));
  const warn = () => [...document.querySelectorAll(".warn")].filter(e => e.offsetParent !== null).map(e => e.textContent).join(" ");

  // 1. yearly use
  const est = num("input[data-total]");
  if (!(est > 0)) out.push(`the yearly use field reads ${q("input[data-total]").value}`);
  for (const f of [0.05, 20]) {
    const v = Math.max(1, Math.round(est * f));
    await type("input[data-total]", v);
    if (num("input[data-total]") !== v) out.push(`yearly use: typed ${v} (${f}x the estimate), the card uses ${num("input[data-total]")}`);
  }
  await type("input[data-total]", "");
  if (Math.abs(num("input[data-total]") - est) > 0.001 * est) out.push(`yearly use cleared: ${num("input[data-total]")}, was ${est}`);

  // 2. bills: no warning for a bill a quarter or six times the estimate,
  // and the field keeps the bill typed
  for (const s of ["winter", "summer"]) {
    const sel = `input[data-bill="${s}"]`, e0 = num(sel);
    if (!(e0 > 0)) continue;   // no bill row (no panels on the roof)
    for (const f of [0.25, 6]) {
      const v = Math.round(e0 * f);
      // a home's bill a quarter of the estimate can sit under its daily charges
      const daily = num('input[data-econ$="_daily"]') || 0;
      if (v <= daily * 32) continue;
      await type(sel, v);
      if (num(sel) !== v) out.push(`${s} bill: typed ${v}, the field shows ${num(sel)}`);
      if (warn()) out.push(`${s} bill ${v} (${f}x the estimate) is not matched: ${warn().slice(0, 90)}`);
    }
    await type(sel, "");
  }

  // 3. prices and assumptions on the card
  const peak = 'input[data-econ$="_peak_c"], input[data-econ$="_buy_c"]';
  const p0 = num(peak);
  if (q(peak)) {
    await type(peak, 37.5);
    if (num(peak) !== 37.5) out.push(`price: typed 37.5, the field shows ${num(peak)}`);
    for (const bad of [-5, ""]) {
      await type(peak, bad);
      if (num(peak) !== 37.5) out.push(`price: "${bad}" refused, but the field shows ${q(peak).value} not the 37.5 in force`);
    }
  } else out.push("no price field on the card");
  const life = 'input[data-econ="life_years"]';
  if (q(life)) {
    const l0 = num(life);
    await type(life, 17);
    if (num(life) !== 17) out.push(`panel life: typed 17, the field shows ${num(life)}`);
    await type(life, 0);
    if (num(life) !== 17) out.push(`panel life: 0 refused, but the field shows ${q(life).value}`);
    void l0;
  }
  // every number on the card is a number
  for (const e of document.querySelectorAll(".sx-field input[type=number], .sx-pc input[type=number]"))
    if (!Number.isFinite(parseFloat(e.value))) out.push(`a card field reads "${e.value}" (${Object.keys(e.dataset).join(",")})`);
  // the card's own prices are put back
  const reset = q("[data-ownreset]");
  if (reset) { reset.click(); await wait(900); }
  if (q(peak) && Math.abs(num(peak) - p0) > 1e-9) out.push(`"Use the map's" left the price at ${num(peak)}, was ${p0}`);

  // 4. Assumptions & pricing: a slider moved is applied and kept
  const sl = document.getElementById("e-loanr"), lab = document.getElementById("e-loanr-val");
  if (sl && lab) {
    const v0 = sl.value, v1 = String(+v0 === 7.3 ? 8.3 : 7.3);
    const move = async v => { sl.value = v; sl.dispatchEvent(new Event("input", { bubbles: true })); await wait(600); };
    await move(v1);
    if (!lab.textContent.startsWith((+v1).toFixed(1))) out.push(`loan rate slider at ${v1}: the label reads ${lab.textContent}`);
    let saved = null;
    try { saved = JSON.parse(localStorage.getItem("solar:user-assumptions:v1") || "null"); } catch (e) { /* unreadable */ }
    if (!(saved && saved.econ && saved.econ.loan_rate_pct === +v1)) out.push(`loan rate slider at ${v1} was not saved for the next visit`);
    await move(v0);
  } else out.push("no loan rate slider in Assumptions & pricing");

  // put the saved state back as it was
  Object.keys(localStorage).filter(k => /^billtool:|^solar:user-assumptions/.test(k)).forEach(k => localStorage.removeItem(k));
  Object.entries(kept).forEach(([k, v]) => localStorage.setItem(k, v));
  return `input faults ${out.length}\n${out.join("\n")}`;
})();
