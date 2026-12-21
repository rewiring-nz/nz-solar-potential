#!/usr/bin/env node
// Every browser check for rooftop-solar.html, in one command.
//
//   node tools/browser_checks.js [--roof <building id>] [--keep-going]
//
// The six checks (tools/contrast_check.js, overflow_check.js, econ_check.js,
// text_check.js, money_check.js, card_check.js) are each written to be pasted
// into the browser console with the page in a particular state, so before a
// front-end release they were run by hand, or not. This serves the checkout
// on a loopback port, opens the page in headless Chromium with a roof open,
// and runs all six at desktop and at phone width, with Individual panel
// economics switched on for the check that needs it. It also fails on a
// script error, and on the page's own "[money]" log (a roof's pill and its
// card disagreeing), which fired three times on every change of roof until
// 29 Nov and so was never read.
//
// Needs the playwright package and a Chromium it can launch, and reads the
// published data named in site-config.js, so it needs the network. A run is
// about three minutes. Exit status 1 when any check fails.
const fs = require("fs");
const http = require("http");
const path = require("path");

const ROOT = path.resolve(__dirname, "..");
const args = process.argv.slice(2);
const flag = n => args.includes(n);
const opt = (n, d) => (args.includes(n) ? args[args.indexOf(n) + 1] : d);
// 24 Beach Street: a roof under the confidence gate that carries a layout,
// the case tools/card_check.js was written on
const ROOF = opt("--roof", "4735237");
const SIZES = [["desktop", 1400, 900], ["phone", 390, 844]];
const TYPES = { ".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".json": "application/json",
                ".png": "image/png", ".svg": "image/svg+xml", ".jpg": "image/jpeg" };

// What each check prints when the page is right.
const PASS = {
  text: out => out.startsWith("ok"),
  card: out => /card faults 0/.test(out),
  money: out => out.startsWith("ok"),
  econ: out => out.startsWith("ok"),
  overflow: out => /overflow 0/.test(out) && /overlaps 0/.test(out),
  // only the AI banner's close glyph may be listed (an icon control: 3:1 applies)
  contrast: out => ["LIGHT", "DARK"].every(t => new RegExp(`${t} [01]\\b`).test(out)),
};

function serve() {
  const server = http.createServer((req, res) => {
    const rel = decodeURIComponent(req.url.split("?")[0]).replace(/^\/+/, "") || "index.html";
    const file = path.resolve(ROOT, rel);
    // the checkout's top-level site files only: nothing outside it, no dotfiles
    if (!file.startsWith(ROOT + path.sep) || rel.split("/").some(s => s.startsWith("."))
        || !fs.existsSync(file) || !fs.statSync(file).isFile()) {
      res.writeHead(404); res.end(); return;
    }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise(ok => server.listen(0, "127.0.0.1", () => ok(server)));
}

async function runSize(browser, base, [label, width, height]) {
  const page = await browser.newPage({ viewport: { width, height } });
  const faults = [];
  page.on("pageerror", e => faults.push(`script error: ${String(e).slice(0, 200)}`));
  page.on("console", m => { if (m.type() === "error" && m.text().includes("[money]")) faults.push(m.text().slice(0, 120)); });
  await page.goto(`${base}rooftop-solar.html?b=${ROOF}`, { waitUntil: "load", timeout: 90000 });
  await page.waitForFunction(() => window.__map && window.__map.loaded() && window.solarOpenBuilding, null, { timeout: 90000 });
  await page.evaluate(id => window.solarOpenBuilding(id), Number(ROOF));
  // the roof's panel tiles and sunlight table arrive after the card opens
  await page.waitForFunction(() => window.__roofMoney && document.getElementById("bill-tool"), null, { timeout: 60000 });
  await page.waitForTimeout(8000);
  const results = [];
  for (const name of ["text", "card", "money", "overflow", "contrast", "econ"]) {
    if (name === "econ") {
      await page.evaluate(() => document.getElementById("toggle-panel-econ").click());
      await page.waitForFunction(() => window.__econMeritFor, null, { timeout: 30000 });
      await page.waitForTimeout(4000);
    }
    let out;
    try {
      out = String(await page.evaluate(fs.readFileSync(path.join(ROOT, "tools", `${name}_check.js`), "utf8")));
    } catch (e) {
      out = `the check threw: ${String(e).slice(0, 300)}`;
    }
    results.push({ name, ok: PASS[name](out), out: out.replace(/\n{2,}/g, "\n").trim() });
    await page.waitForTimeout(1000);
  }
  await page.close();
  return { label, results, faults: [...new Set(faults)] };
}

(async () => {
  let chromium;
  try { ({ chromium } = require("playwright")); } catch (e) {
    console.error("playwright is not installed: npm install playwright && npx playwright install chromium");
    process.exit(2);
  }
  const server = await serve();
  const base = `http://127.0.0.1:${server.address().port}/`;
  // software WebGL: the map must draw on a machine with no GPU
  const browser = await chromium.launch({ args: ["--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] });
  let failed = 0;
  try {
    for (const size of SIZES) {
      const r = await runSize(browser, base, size);
      console.log(`\n${r.label} (${size[1]} x ${size[2]}), roof #${ROOF}`);
      for (const c of r.results) {
        console.log(`  ${c.ok ? "pass" : "FAIL"}  ${c.name}_check: ${c.out.split("\n")[0]}`);
        if (!c.ok) { failed++; c.out.split("\n").slice(1, 12).forEach(l => console.log(`          ${l}`)); }
      }
      for (const f of r.faults) { failed++; console.log(`  FAIL  ${f}`); }
      if (failed && !flag("--keep-going")) break;
    }
  } finally {
    await browser.close();
    server.close();
  }
  console.log(failed ? `\n${failed} browser check(s) failed` : "\nall browser checks passed");
  process.exit(failed ? 1 : 0);
})();
