#!/usr/bin/env node
// LIVE SITE CHECKS: the published map, driven in a real browser.
//
// The browser checks in tools/ (card, text, overflow, contrast, money, econ)
// were run by hand before a release, so a fault shipped whenever nobody ran
// them: on 4 Dec 2026 they found a dark-theme label at 1.3:1 contrast, and a
// load check found the Resilience Analysis data was never published (every
// roof's box said "No long-term daily sunlight record"). This runs them all,
// at desktop and phone size, against the live site, and fails on any fault,
// any failed request, or any uncaught script error.
//
// It drives Chrome over the DevTools protocol with Node's own WebSocket, so
// it needs no npm packages: GitHub's Ubuntu runners have Google Chrome, and
// a Mac has Chrome or Chrome for Testing.
//
//   node tools/site_checks.mjs [--base URL] [--chrome PATH] [--report FILE]
//                              [--only desktop|phone|pages] [--block URL-PATTERN]
//
// --block makes the browser refuse matching requests (Network.setBlockedURLs
// patterns, e.g. "*climate/era5*"): a way to prove a check fails when a file
// the page needs is missing, without breaking the site.
//
// Exit 0 when every check passes, 1 when any fails, 2 when the browser could
// not be driven at all.
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync, existsSync, rmSync } from "node:fs";
import { tmpdir, homedir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const DEFAULT_BASE = "https://rewiring-nz.github.io/nz-solar-potential/";
// A home in central Queenstown with panels, a card, money and a horizon.
// If a rebuild drops it, the first roof drawn in view is used instead.
const DEFAULT_ROOF = 4735073;
// Requests that fail by design: the sharded address index (the page falls
// back to addresses.json when a data version has none) and the live
// server's refit probe (only src/live_server.py has it).
const EXPECTED_MISSES = [/\/data\/addresses\/index\.json/, /\/api\/refit/];

// ---- what counts as a pass for each check script ------------------------
export const CHECKS = {
  card_check: out => /^card faults 0\b/m.test(out),
  input_check: out => /^input faults 0\b/m.test(out),
  text_check: out => /^ok:/.test(out),
  overflow_check: out => /^overflow 0\b/m.test(out) && /^overlaps 0\b/m.test(out),
  contrast_check: out => /^LIGHT 0\b/m.test(out) && /^DARK 0\b/m.test(out),
  money_check: out => /^ok:/.test(out),
  econ_check: out => /^ok:/.test(out),
};
export function verdict(name, out) {
  const judge = CHECKS[name];
  if (!judge) throw new Error(`no pass rule for ${name}`);
  return typeof out === "string" && judge(out.trim());
}
export function unexpectedMisses(responses) {
  return responses.filter(r => r.status >= 400 && !EXPECTED_MISSES.some(re => re.test(r.url)));
}

// ---- Chrome over the DevTools protocol ----------------------------------
function findChrome(given) {
  const candidates = [given, process.env.CHROME,
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"];
  const pw = join(homedir(), "Library/Caches/ms-playwright");
  if (existsSync(pw)) {
    for (const v of ["chromium-1243", "chromium-1200", "chromium-1194"])
      candidates.splice(2, 0, join(pw, v, "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing"));
  }
  return candidates.find(p => p && existsSync(p));
}

async function launch(chromePath) {
  const profile = mkdtempSync(join(tmpdir(), "site-checks-"));
  const proc = spawn(chromePath, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`,
    "--no-first-run", "--no-default-browser-check", "--disable-gpu", "--use-angle=swiftshader",
    "--enable-unsafe-swiftshader", "--window-size=1280,800", "about:blank"], { stdio: ["ignore", "ignore", "pipe"] });
  const port = await new Promise((resolve, reject) => {
    let buf = "";
    const t = setTimeout(() => reject(new Error("Chrome did not start within 30 s")), 30000);
    proc.stderr.on("data", d => {
      buf += d;
      const m = /DevTools listening on ws:\/\/[^:]+:(\d+)\//.exec(buf);
      if (m) { clearTimeout(t); resolve(+m[1]); }
    });
    proc.on("exit", code => reject(new Error(`Chrome exited (${code}) before it listened`)));
  });
  const close = () => { try { proc.kill("SIGKILL"); } catch (e) { /* gone */ } try { rmSync(profile, { recursive: true, force: true }); } catch (e) { /* busy */ } };
  return { port, close };
}

async function openTab(port) {
  const target = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: "PUT" })).json();
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = () => rej(new Error("DevTools socket failed")); });
  let next = 0;
  const waiting = new Map(), listeners = [];
  ws.onmessage = ev => {
    const msg = JSON.parse(ev.data);
    if (msg.id && waiting.has(msg.id)) {
      const { resolve, reject } = waiting.get(msg.id); waiting.delete(msg.id);
      msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
    } else if (msg.method) listeners.forEach(f => f(msg));
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = ++next; waiting.set(id, { resolve, reject }); ws.send(JSON.stringify({ id, method, params }));
  });
  const tab = {
    send, on: f => listeners.push(f), close: () => ws.close(),
    // evaluate an expression (awaiting a promise) in the page; returns its value
    async eval(expression, timeoutMs = 120000) {
      const r = await Promise.race([
        send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }),
        new Promise((_, rej) => setTimeout(() => rej(new Error(`page script timed out after ${timeoutMs / 1000} s`)), timeoutMs)),
      ]);
      if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception && r.exceptionDetails.exception.description) || r.exceptionDetails.text);
      return r.result.value;
    },
    async until(expression, timeoutMs = 60000, what = expression) {
      const t0 = Date.now();
      while (Date.now() - t0 < timeoutMs) {
        try { if (await tab.eval(expression, 10000)) return true; } catch (e) { /* page still loading */ }
        await new Promise(r => setTimeout(r, 500));
      }
      throw new Error(`timed out waiting for: ${what}`);
    },
    async goto(url) {
      await send("Page.navigate", { url });
      await tab.until("document.readyState === 'complete'", 60000, "page load");
    },
  };
  await send("Page.enable"); await send("Runtime.enable"); await send("Network.enable");
  return tab;
}

// ---- the run --------------------------------------------------------------
async function main() {
  const args = Object.fromEntries(process.argv.slice(2).reduce((a, v, i, all) =>
    (v.startsWith("--") ? a.concat([[v.slice(2), all[i + 1]]]) : a), []));
  const base = (args.base || process.env.SITE_BASE || DEFAULT_BASE).replace(/\/?$/, "/");
  const chrome = findChrome(args.chrome);
  if (!chrome) { console.error("No Chrome found: pass --chrome or set CHROME"); return 2; }
  const scripts = Object.fromEntries(Object.keys(CHECKS).map(n => [n, readFileSync(join(HERE, `${n}.js`), "utf8")]));

  const results = [];   // {scenario, check, ok, detail}
  const record = (scenario, check, ok, detail = "") => {
    results.push({ scenario, check, ok, detail });
    console.log(`${ok ? "ok  " : "FAIL"} ${scenario} :: ${check}${detail ? "\n       " + String(detail).trim().split("\n").join("\n       ") : ""}`);
  };

  const { port, close } = await launch(chrome);
  try {
    const tab = await openTab(port);
    if (args.block) await tab.send("Network.setBlockedURLs", { urls: [args.block] });
    const responses = [], errors = [], urls = new Map();
    tab.on(msg => {
      if (msg.method === "Network.requestWillBeSent") urls.set(msg.params.requestId, msg.params.request.url);
      if (msg.method === "Network.responseReceived")
        responses.push({ url: msg.params.response.url, status: msg.params.response.status });
      // a request that never got an answer (reset, blocked, DNS) has no status
      // at all, so it is counted here or it passes unseen
      if (msg.method === "Network.loadingFailed" && !msg.params.canceled)
        responses.push({ url: urls.get(msg.params.requestId) || msg.params.requestId, status: 999,
                         failure: msg.params.errorText });
      if (msg.method === "Runtime.exceptionThrown") {
        const d = msg.params.exceptionDetails;
        errors.push(((d.exception && d.exception.description) || d.text || "").split("\n")[0] + (d.url ? ` (${d.url}:${d.lineNumber})` : ""));
      }
    });

    // open a roof and wait for its card and its map tiles
    const openRoof = async (scenario) => {
      responses.length = 0; errors.length = 0;
      // a local copy of the site reads local build data unless asked otherwise
      const data = /^https?:\/\/(localhost|127\.0\.0\.1)[:/]/.test(base) ? "&data=published" : "";
      await tab.goto(`${base}rooftop-solar.html?b=${DEFAULT_ROOF}${data}`);
      await tab.until("!!window.__map && window.__map.loaded()", 90000, "map loaded");
      try {
        await tab.until("!!document.querySelector('.popup') && !!document.getElementById('bldg-sys-slider')", 45000, "roof card");
      } catch (e) {
        // the default roof is gone: open the first roof drawn in view
        const id = await tab.eval(`(() => { const f = window.__map.queryRenderedFeatures({ layers: ["buildings-fill"] })[0];
          if (f) window.solarOpenBuilding(f.properties.building_id); return f && f.properties.building_id; })()`);
        record(scenario, "default roof", false, `roof ${DEFAULT_ROOF} did not open; using ${id}`);
        await tab.until("!!document.querySelector('.popup') && !!document.getElementById('bldg-sys-slider')", 45000, "roof card");
      }
      await tab.until("window.__map.areTilesLoaded()", 60000, "tiles loaded");
      await new Promise(r => setTimeout(r, 3000));   // card figures, horizon, season chart
    };
    const runCheck = async (scenario, name) => {
      try {
        const out = String(await tab.eval(scripts[name]));
        record(scenario, name, verdict(name, out), verdict(name, out) ? out.split("\n")[0] : out);
      } catch (e) { record(scenario, name, false, `threw: ${e.message}`); }
    };
    const requestsAndErrors = (scenario) => {
      const bad = unexpectedMisses(responses);
      record(scenario, "requests", bad.length === 0,
        bad.slice(0, 10).map(r => `${r.status === 999 ? (r.failure || "failed") : r.status} ${r.url}`).join("\n"));
      record(scenario, "script errors", errors.length === 0, errors.slice(0, 10).join("\n"));
    };

    const want = part => !args.only || args.only === part;
    // DESKTOP
    if (want("desktop")) {
    await tab.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    await openRoof("desktop");
    for (const n of ["card_check", "text_check", "overflow_check", "contrast_check"]) await runCheck("desktop", n);
    // what is typed on the card is what it prices, and Assumptions are kept
    await runCheck("desktop", "input_check");
    // Resilience Analysis: its data loads and it shows a record, not the
    // "no record" message every roof showed while climate/ was unpublished
    try {
      const shown = await tab.eval(`(async () => {
        const b = document.querySelector('.sba-resilience');
        if (!b) return 'no Resilience Analysis button';
        b.click();
        for (let i = 0; i < 40; i++) {
          // the panel is a role="dialog" card in the lightbox (openResilience)
          const d = [...document.querySelectorAll('.rs-card[role="dialog"]')].find(x => x.offsetParent !== null);
          if (d && /low-solar days in a row/i.test(d.innerText)) {
            (d.querySelector('[aria-label="Close"]') || d.querySelector('button'))?.click(); return 'ok'; }
          if (d && /No long-term daily sunlight record/.test(d.innerText)) return 'it says: No long-term daily sunlight record';
          await new Promise(r => setTimeout(r, 500));
        }
        return 'no record shown within 20 s';
      })()`);
      record("desktop", "resilience analysis", shown === "ok", shown === "ok" ? "" : shown);
    } catch (e) { record("desktop", "resilience analysis", false, `threw: ${e.message}`); }
    // money and panel economics, at the roof's zoom with every roof's pill
    await tab.eval(`(async () => { window.__map.jumpTo({ zoom: 17 }); })()`);
    await tab.until("window.__map.areTilesLoaded()", 60000, "tiles loaded");
    await tab.eval(`document.getElementById('toggle-money').click()`);
    await new Promise(r => setTimeout(r, 4000));
    await runCheck("desktop", "money_check");
    await tab.eval(`document.getElementById('toggle-money').click()`);
    await tab.eval(`document.getElementById('toggle-panel-econ').click()`);
    await new Promise(r => setTimeout(r, 4000));
    await runCheck("desktop", "econ_check");
    await tab.eval(`document.getElementById('toggle-panel-econ').click()`);
    requestsAndErrors("desktop");
    }

    // PHONE: the bottom-sheet layout
    if (want("phone")) {
    await tab.send("Emulation.setDeviceMetricsOverride", { width: 375, height: 812, deviceScaleFactor: 2, mobile: true });
    await tab.send("Emulation.setTouchEmulationEnabled", { enabled: true, maxTouchPoints: 5 });
    await openRoof("phone");
    for (const n of ["card_check", "text_check", "overflow_check", "contrast_check"]) await runCheck("phone", n);
    requestsAndErrors("phone");
    await tab.send("Emulation.setTouchEmulationEnabled", { enabled: false });
    }

    // THE OTHER PAGES: they load, every request answers, no script throws
    if (want("pages")) {
    await tab.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
    // index.html only forwards to the map, which on a local copy would read
    // local build data (no ?data=published survives the redirect)
    const local = /^https?:\/\/(localhost|127\.0\.0\.1)[:/]/.test(base);
    for (const page of ["wholesale.html", "rate_roofs.html", "docs/index.html", ...(local ? [] : ["index.html"])]) {
      responses.length = 0; errors.length = 0;
      try {
        await tab.goto(base + page);
        await new Promise(r => setTimeout(r, 4000));
        const text = await tab.eval("document.body.innerText");
        record(page, "content", text.length > 200 && !/\bNaN\b|\bundefined\b/.test(text),
          text.length > 200 ? (text.match(/.{0,40}\b(NaN|undefined)\b.{0,40}/) || [""])[0] : "page is nearly empty");
      } catch (e) { record(page, "load", false, e.message); }
      requestsAndErrors(page);
    }
    }
    tab.close();
  } finally { close(); }

  const failed = results.filter(r => !r.ok);
  const report = [`Live site checks against ${base}`, "",
    `${results.length - failed.length} of ${results.length} passed.`, "",
    ...(failed.length ? ["| Where | Check | What failed |", "| --- | --- | --- |",
      ...failed.map(r => `| ${r.scenario} | ${r.check} | ${String(r.detail).replace(/\|/g, "\\|").replace(/\n/g, "<br>").slice(0, 600)} |`)] : [])].join("\n");
  if (args.report) writeFileSync(args.report, report + "\n");
  console.log(`\n${results.length - failed.length} of ${results.length} passed`);
  return failed.length ? 1 : 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  main().then(code => process.exit(code), e => { console.error(`site checks could not run: ${e.stack || e}`); process.exit(2); });
}
