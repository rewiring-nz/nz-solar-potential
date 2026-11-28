// Building-card state check for rooftop-solar.html, run in the browser
// console (or a browser automation tool) with a building open in Panel
// Layout, like tools/overflow_check.js.
//
// Drives the open card through the sizes a reader can reach (as opened, the
// card's System size slider at 0 and at half, the density slider at 0) and
// in each state lists:
//   - a box in the card whose content is clipped (overflow hidden and taller
//     content than box): the yellow box was crushed to 22px this way;
//   - the yellow box's panel count disagreeing with "N of M panels";
//   - "No layout for this roof" on a roof whose tiles hold panels;
//   - a saving shown beside 0 panels.
// Each was live on 24 Beach Street (29 Nov), a roof under the confidence gate
// that carries a layout. Run it on one such roof (?b=4735237) and on an
// ordinary home.
// Expected output: "card faults 0". The sliders are put back afterwards.
(async () => {
  const $ = id => document.getElementById(id);
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const set = async (el, v) => { el.value = v; el.dispatchEvent(new Event("input", { bubbles: true }));
    el.dispatchEvent(new Event("change", { bubbles: true })); await wait(700); };
  const card = document.querySelector(".popup");
  if (!card || !$("bldg-sys-slider")) return "open a building in Panel Layout first";
  const out = [];
  const look = state => {
    for (const el of card.querySelectorAll("*")) {
      const cs = getComputedStyle(el);
      if (cs.display === "none" || el.offsetParent === null) continue;
      if (/hidden|clip/.test(cs.overflowY) && el.scrollHeight > el.clientHeight + 1 && !el.closest("svg, .live-view"))
        out.push(`${state}: clipped by ${el.scrollHeight - el.clientHeight}px: ${el.id || el.className}`);
    }
    const m = /^([\d,]+) of ([\d,]+)/.exec($("bldg-sys-val").textContent || "");
    const shown = parseInt(($("bldg-fitted-panels").textContent || "").replace(/,/g, ""), 10);
    if (!$("bldg-sys").hidden && m) {
      const k = parseInt(m[1].replace(/,/g, ""), 10), all = parseInt(m[2].replace(/,/g, ""), 10);
      if (shown !== k) out.push(`${state}: yellow box says ${shown} panels, slider says ${k}`);
      if (all > 0 && /No layout for this roof/.test($("bldg-unmodelled").textContent) && $("bldg-unmodelled").style.display !== "none")
        out.push(`${state}: "No layout" on a roof with ${all} panels`);
      if (k === 0 && !$("bldg-saving").hidden) out.push(`${state}: a saving is shown for 0 panels`);
    }
  };
  const sl = $("bldg-sys-slider"), v = $("vslider"), k0 = sl.value, wasAuto = $("vslider-auto").hidden, v0 = v.value;
  look("as opened");
  await set(sl, 0); look("card slider 0");
  await set(sl, Math.round(sl.max / 2)); look("card slider half");
  if ($("bldg-sys-auto")) { $("bldg-sys-auto").click(); await wait(700); }
  await set(v, 0); look("density 0");
  if (wasAuto) $("vslider-auto").click(); else await set(v, v0);
  await wait(700);
  if ($("bldg-sys-slider") && !wasAuto) await set($("bldg-sys-slider"), k0);
  return `card faults ${out.length}\n${out.join("\n")}`;
})();
