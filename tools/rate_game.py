#!/usr/bin/env python3
"""The public "rate a roof" page: anyone looks at roofs as the map draws them,
says whether each is right, and pins comments on the picture.

    python tools/rate_game.py sample --homes 200 --business 100 --out ~/rate/manifest.json   # build VM
    python tools/rate_game.py render ~/rate/manifest.json --tiles ~/rate/img                 # build VM
    python tools/rate_game.py page   ~/rate/manifest.json --img-base <url>/ --out rate_roofs.html
    python tools/rate_game.py fetch  --out ~/rate/answers                                    # stored answers, from the bucket
    python tools/rate_game.py tally  answers.json [more.json ...]                            # what came back

THE RULE. One roof at a time, drawn as the live map draws it (faces red,
panels blue, obstructions orange), with the plain photo one tap away. One tap
answers a roof (looks right / small faults / wrong); a click on the picture
adds a numbered pin with a kind and a comment. Ten roofs earn confetti.

THE REASON. The owner's review of 30 homes (3-4 Dec 2026) set the placement
warning's threshold and named seven faults in one sitting, but one reviewer
cannot look at 44,000 roofs. Pins say WHERE a roof is wrong, which a verdict
cannot, and a pinned roof is a case to fix (tools/cases.py).

WHAT IT IS NOT. Not a blind review (one drawing, no versions: the blind-review
skill is for judging a change) and not markup (mark_roofs.html draws the
lines). Answers are the public's opinion, weighed against the markup and the
owner's verdicts before they decide anything.

THE SAMPLE is seeded and random over every built region, homes and other
buildings separately, and never includes a held-back roof
(data/roof_set.json `holdout`). No address is shown: a roof is named by its
suburb only.

ANSWERS are kept in the reader's browser and can be copied out. Where the page
is built with --store, each answer is also sent there as one small JSON file.
The store is gs://solar-potential-map-answers (STORE below): anyone may add an
object and nobody but the project may read, list, replace or delete one
(allUsers holds roles/storage.objectCreator only; tested 4 Dec 2026: write
200, overwrite 401, read 403, list 401, delete 401). Its CORS admits POST from
the site's own origin. Nothing limits how much a stranger can write, so the
bucket holds nothing else and its size is worth a look now and then.
"""
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

STORE_BUCKET = "gs://solar-potential-map-answers"
STORE = "https://storage.googleapis.com/upload/storage/v1/b/solar-potential-map-answers/o"
VERDICTS = [("right", "Looks right"), ("minor", "Small faults"), ("wrong", "Wrong")]
POINT_KINDS = [
    ("missing_line", "A roof line is missing here"),
    ("wrong_line", "This line is wrong"),
    ("outline", "The roof edge is wrong here"),
    ("missed_obstruction", "Something is in the way here"),
    ("false_obstruction", "Nothing is in the way here"),
    ("panels", "Panels are wrong here"),
    ("other", "Something else"),
]
MIN_AREA_M2 = 40.0
PAD_M = 5.0
PX = 640


# The first district's regions are named for the build, not for a place
# ("pilot" is central Queenstown): each maps to the town a reader would know.
_OLD_TOWNS = (("arrowtown", "Arrowtown"), ("wanaka", "Wanaka"), ("hawea", "Lake Hawea"), ("cromwell", "Cromwell"),
              ("bannockburn", "Bannockburn"), ("glenorchy", "Glenorchy"), ("kinloch", "Glenorchy"), ("kingston", "Kingston"))


def _place(region):
    """A roof's public label: its suburb or town, never its address."""
    if "/" in region:
        return region.split("/")[-1].replace("_", " ").replace("-", " ").title()
    return next((town for prefix, town in _OLD_TOWNS if region.startswith(prefix)), "Queenstown")


def sample(homes, business, seed=11):
    """[{key, id, region, kind, place, lon, lat}], homes then others, shuffled within each."""
    from src import region_ids
    from src.region_build import DATA_DIR
    import config
    hold = {int(x["id"]) for x in json.loads((ROOT / "data" / "roof_set.json").read_text()).get("holdout", [])}
    skip = getattr(config, "SERVED_EXCLUDE", set())
    pool = {"home": [], "business": []}
    for region in region_ids.list_regions(DATA_DIR / "out", sentinel="summary.json"):
        if region in skip:
            continue
        p = DATA_DIR / "out" / region / "solar_potential.geojson"
        if not p.exists():
            continue
        for f in json.loads(p.read_text())["features"]:
            q = f["properties"]
            bid = int(q["building_id"])
            if bid in hold or not (q.get("panel_count") or 0) or (q.get("facet_area_m2") or 0) < MIN_AREA_M2:
                continue
            from shapely.geometry import shape
            c = shape(f["geometry"]).centroid
            kind = "home" if (q.get("btype") or "home") == "home" else "business"
            pool[kind].append({"id": bid, "region": region, "kind": kind, "place": _place(region),
                               "lon": round(c.x, 6), "lat": round(c.y, 6)})
    rng = random.Random(seed)
    out = []
    for kind, n in (("home", homes), ("business", business)):
        rows = sorted(pool[kind], key=lambda r: r["id"])
        rng.shuffle(rows)
        out += rows[:n]
    for i, r in enumerate(out):
        r["key"] = f"{'h' if r['kind'] == 'home' else 'b'}{i + 1:03d}"
    return out


def render(manifest, tiles):
    """Two pictures a roof: <key>_p.jpg the photo, <key>_d.jpg the drawing over it."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import render_built as RB
    lay = RB.load_layouts(RB.REGIONS)
    tiles = Path(tiles).expanduser()
    tiles.mkdir(parents=True, exist_ok=True)
    kept = []
    for r in manifest:
        feats = lay.get(r["region"], {}).get(r["id"], [])
        bounds = RB.extent([feats])
        if bounds is None:
            continue
        try:
            for tag, fs in (("p", []), ("d", feats)):
                fig, ax = plt.subplots(figsize=(PX / 100, PX / 100))
                RB.draw(ax, fs, r["region"], bounds)
                fig.subplots_adjust(0, 0, 1, 1)
                fig.savefig(tiles / f"{r['key']}_{tag}.jpg", dpi=100, pil_kwargs={"quality": 82})
                plt.close(fig)
        except Exception as e:                      # one roof never stops the set
            print(f"  {r['key']} #{r['id']}: {type(e).__name__}: {e}")
            continue
        kept.append(r)
    return kept


PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>Rate a roof: help check New Zealand's rooftop solar map</title>
<style>
  :root { --ink:#1c2027; --ink2:#566070; --line:#dfe3ea; --bg:#f5f6f8; --card:#fff; --accent:#e08a00;
          --good:#17803a; --mid:#b97700; --bad:#c0392b; }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  body { margin:0; font: 16px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; color:var(--ink); background:var(--bg); }
  main { max-width: 720px; margin: 0 auto; padding: 14px 14px 60px; }
  h1 { font-size: 24px; margin: 6px 0 4px; }
  p { margin: 6px 0; }
  .muted { color: var(--ink2); font-size: 14px; }
  .card { background: var(--card); border:1px solid var(--line); border-radius: 14px; padding: 16px; margin-top: 12px; }
  .choices { display:grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap:10px; margin-top: 12px; }
  button { font: inherit; cursor: pointer; border-radius: 10px; border:1px solid var(--line); background:#fff; color:var(--ink); padding: 11px 12px; }
  button:focus-visible, .stage:focus-visible { outline: 3px solid #2b6cff; outline-offset: 2px; }
  .choices button { font-weight: 600; padding: 16px 12px; }
  .choices button small { display:block; font-weight:400; color:var(--ink2); }
  .key { display:flex; flex-wrap:wrap; gap:6px 16px; font-size: 14px; color: var(--ink2); margin: 8px 0 0; }
  .key i { display:inline-block; width:14px; height:14px; border-radius:3px; vertical-align:-2px; margin-right:5px; }
  .top { display:flex; align-items:center; justify-content:space-between; gap:10px; }
  .bar { height: 8px; background: var(--line); border-radius: 99px; overflow: hidden; margin-top: 8px; }
  .bar > div { height: 100%; width: 0; background: var(--accent); transition: width .3s; }
  .stage { position: relative; margin: 12px auto 0; width: min(100%, 60vh); border-radius: 12px; overflow: hidden; background:#111; aspect-ratio: 1 / 1; cursor: crosshair; touch-action: manipulation; }
  .stage img { position:absolute; inset:0; width:100%; height:100%; object-fit: cover; user-select:none; -webkit-user-drag:none; }
  .pin { position:absolute; width:26px; height:26px; margin:-13px 0 0 -13px; border-radius:50%; background:#fff; color:#111; border:2px solid #111;
         font-size:13px; font-weight:700; display:flex; align-items:center; justify-content:center; padding:0; }
  .pin.on { background: var(--accent); color:#fff; border-color:#fff; }
  .tools { display:flex; gap:8px; flex-wrap:wrap; margin-top:10px; align-items:center; }
  .tools button { padding: 8px 12px; font-size: 14px; }
  .pinbox { margin-top: 10px; border:1px solid var(--line); border-radius: 12px; padding: 12px; }
  .chips { display:flex; flex-wrap:wrap; gap:6px; margin: 8px 0; }
  .chips button { padding: 7px 10px; font-size: 14px; border-radius: 99px; }
  .chips button[aria-pressed="true"] { background: var(--ink); color:#fff; border-color: var(--ink); }
  textarea { width:100%; font: inherit; border:1px solid var(--line); border-radius: 10px; padding: 9px; min-height: 58px; resize: vertical; }
  .verdicts { display:grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin-top: 14px; }
  .verdicts button { font-weight: 700; padding: 15px 6px; color:#fff; border:0; }
  .v-right { background: var(--good); } .v-minor { background: var(--mid); } .v-wrong { background: var(--bad); }
  .row { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:10px; }
  .link { background:none; border:0; padding:4px 0; color:#2456c9; text-decoration: underline; font-size:14px; }
  a { color:#2456c9; }
  #confetti { position: fixed; inset: 0; pointer-events: none; z-index: 20; }
  .cheer { text-align:center; font-size: 20px; font-weight: 700; }
  @media (prefers-color-scheme: dark) {
    :root { --ink:#eef0f4; --ink2:#a9b1bf; --line:#343a46; --bg:#14171c; --card:#1c2027; }
    button { background:#232831; color:var(--ink); } .pinbox, textarea { background:#232831; color:var(--ink); }
    .chips button[aria-pressed="true"] { background:#eef0f4; color:#14171c; border-color:#eef0f4; }
    a, .link { color:#8fb1ff; }
  }
</style></head><body>
<canvas id="confetti" aria-hidden="true"></canvas>
<main>
  <h1>Rate a roof</h1>
  <p class="muted">Help check <a href="rooftop-solar.html">New Zealand's rooftop solar map</a>. A computer drew these roofs. You say where it got them wrong.</p>

  <section class="card" id="start">
    <p><b>Which roofs would you like to check?</b></p>
    <div class="choices" id="kinds"></div>
    <div class="key">
      <span><i style="background:#e02020"></i>Red lines: the roof's edge and the lines between its faces</span>
      <span><i style="background:#1f4fff"></i>Blue: where solar panels would go</span>
      <span><i style="background:orange"></i>Orange: things in the way (chimneys, skylights)</span>
    </div>
    <p class="muted" style="margin-top:10px">Tap one of three answers for each roof. If you can see what is wrong, tap that spot on the picture and say what it is. No sign-up. Your answers carry no name.</p>
    <p class="muted" id="resume" hidden></p>
  </section>

  <section id="play" hidden>
    <div class="card">
      <div class="top"><b id="count"></b><span class="muted" id="place"></span></div>
      <div class="bar" aria-hidden="true"><div id="barfill"></div></div>
      <div class="stage" id="stage" tabindex="0" role="group" aria-label="The roof. Click a spot to add a comment there.">
        <img id="img-photo" alt="Aerial photo of the roof"><img id="img-draw" alt="The same photo with the drawn roof faces, panels and obstructions">
      </div>
      <div class="tools">
        <button type="button" id="toggle" aria-pressed="false">Show the photo only</button>
        <span class="muted" id="hint">Tap the picture to pin a comment.</span>
      </div>
      <div class="pinbox" id="pinbox" hidden>
        <b id="pin-title"></b>
        <div class="chips" id="pin-kinds"></div>
        <label class="muted" for="pin-text">Anything to add? (optional)</label>
        <textarea id="pin-text" maxlength="300"></textarea>
        <div class="row"><button type="button" class="link" id="pin-remove">Remove this pin</button><button type="button" id="pin-done">Done</button></div>
      </div>
      <div class="verdicts" id="verdicts"></div>
      <div class="row"><button type="button" class="link" id="skip">Skip this roof</button><a id="onmap" target="_blank" rel="noopener" class="muted">See it on the map</a></div>
    </div>
  </section>

  <section class="card" id="cheer" hidden>
    <p class="cheer" id="cheer-text"></p>
    <p class="muted" style="text-align:center" id="cheer-sub"></p>
    <div class="choices"><button type="button" id="more">Keep going</button><button type="button" id="copy">Copy my answers</button></div>
    <p class="muted" id="copied" hidden style="text-align:center">Copied. Paste it into an email or message to the map's makers.</p>
  </section>

  <p class="muted" style="margin-top:18px"><button type="button" class="link" id="copy2">Copy my answers</button> &middot; <button type="button" class="link" id="switch">Change roof type</button></p>
</main>
<script>
const ITEMS = __ITEMS__;
const VERDICTS = __VERDICTS__;
const POINT_KINDS = __POINT_KINDS__;
const IMG = "__IMG_BASE__";
const STORE = "__STORE__";          // "" = answers stay in this browser
const SET = "__SET__";
const KEY = "rate-roofs-" + SET;
const el = id => document.getElementById(id);

// --- what this browser has answered ---
let state = { who: "", kind: "", answers: {}, order: {} };
try { state = Object.assign(state, JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (e) {}
if (!state.who) state.who = Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} };
const done = () => Object.values(state.answers).filter(a => a.verdict !== "skip").length;

function send(key, answer) {
  if (!STORE) return;
  const body = JSON.stringify({ set: SET, who: state.who, key, id: answer.id, verdict: answer.verdict, points: answer.points, at: answer.at });
  const name = encodeURIComponent(`answers/${SET}/${state.who}/${key}-${Date.now()}.json`);
  fetch(`${STORE}?uploadType=media&name=${name}`, { method: "POST", headers: { "Content-Type": "application/json" }, body })
    .then(r => { if (r.ok) { answer.sent = true; save(); } }).catch(() => {});
}

// --- the deck: this browser's own shuffle of the chosen kind, unanswered roofs first ---
function deck(kind) {
  const rows = ITEMS.filter(r => kind === "all" || r.kind === kind);
  if (!state.order[kind] || state.order[kind].length !== rows.length) {
    const keys = rows.map(r => r.key);
    for (let i = keys.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [keys[i], keys[j]] = [keys[j], keys[i]]; }
    state.order[kind] = keys; save();
  }
  const by = Object.fromEntries(rows.map(r => [r.key, r]));
  return state.order[kind].map(k => by[k]).filter(r => r && !state.answers[r.key]);
}

let queue = [], cur = null, pins = [], sel = -1;

function start(kind) {
  state.kind = kind; save();
  queue = deck(kind);
  el("start").hidden = true; el("cheer").hidden = true; el("play").hidden = false;
  next();
}

function next() {
  cur = queue.shift();
  if (!cur) return finish();
  pins = []; sel = -1;
  el("img-photo").src = IMG + cur.key + "_p.jpg";
  el("img-draw").src = IMG + cur.key + "_d.jpg";
  el("img-draw").hidden = false; el("toggle").setAttribute("aria-pressed", "false"); el("toggle").textContent = "Show the photo only";
  el("place").textContent = (cur.kind === "home" ? "A home in " : "A building in ") + cur.place;
  el("onmap").href = `rooftop-solar.html?lat=${cur.lat}&lng=${cur.lon}&z=19&b=${cur.id}`;
  const n = done();
  el("count").textContent = n === 0 ? "Your first roof" : `${n} roof${n === 1 ? "" : "s"} checked`;
  el("barfill").style.width = (10 * (n % 10)) + "%";
  if (queue[0]) { new Image().src = IMG + queue[0].key + "_d.jpg"; new Image().src = IMG + queue[0].key + "_p.jpg"; }
  drawPins();
}

function answer(verdict) {
  if (!cur) return;
  const a = { id: cur.id, verdict, points: pins.map(p => ({ x: p.x, y: p.y, kind: p.kind, text: p.text })), at: new Date().toISOString() };
  state.answers[cur.key] = a; save();
  if (verdict !== "skip") send(cur.key, a);
  const n = done();
  if (verdict !== "skip" && n > 0 && n % 10 === 0) return celebrate(n);
  next();
}

function finish() {
  el("play").hidden = true; el("cheer").hidden = false;
  el("cheer-text").textContent = "That's every roof in this set. Thank you!";
  el("cheer-sub").textContent = `You checked ${done()} roofs.`;
  el("more").hidden = true;
}

function celebrate(n) {
  el("play").hidden = true; el("cheer").hidden = false; el("more").hidden = false;
  el("cheer-text").textContent = `${n} roofs checked!`;
  el("cheer-sub").textContent = n === 10 ? "Every one of these helps fix the map. Ten more?" : "You are on a roll.";
  confetti();
  el("more").focus();
}

// --- pins ---
function drawPins() {
  const stage = el("stage");
  stage.querySelectorAll(".pin").forEach(p => p.remove());
  pins.forEach((p, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "pin" + (i === sel ? " on" : ""); b.textContent = String(i + 1);
    b.style.left = (100 * p.x) + "%"; b.style.top = (100 * p.y) + "%";
    b.setAttribute("aria-label", `Pin ${i + 1}`);
    b.addEventListener("click", e => { e.stopPropagation(); sel = i; drawPins(); });
    stage.appendChild(b);
  });
  const box = el("pinbox");
  box.hidden = sel < 0;
  el("hint").hidden = pins.length > 0;
  if (sel < 0) return;
  el("pin-title").textContent = `Pin ${sel + 1}: what is wrong here?`;
  const chips = el("pin-kinds"); chips.textContent = "";
  POINT_KINDS.forEach(([k, label]) => {
    const b = document.createElement("button");
    b.type = "button"; b.textContent = label; b.setAttribute("aria-pressed", String(pins[sel].kind === k));
    b.addEventListener("click", () => { pins[sel].kind = k; drawPins(); });
    chips.appendChild(b);
  });
  el("pin-text").value = pins[sel].text || "";
}
el("stage").addEventListener("click", e => {
  const r = el("stage").getBoundingClientRect();
  pins.push({ x: +((e.clientX - r.left) / r.width).toFixed(4), y: +((e.clientY - r.top) / r.height).toFixed(4), kind: "other", text: "" });
  sel = pins.length - 1; drawPins();
});
el("stage").addEventListener("keydown", e => {            // keyboard: a pin in the middle of the picture
  if (e.target !== el("stage") || (e.key !== "Enter" && e.key !== " ")) return;
  e.preventDefault(); pins.push({ x: 0.5, y: 0.5, kind: "other", text: "" }); sel = pins.length - 1; drawPins();
});
el("pin-text").addEventListener("input", e => { if (sel >= 0) pins[sel].text = e.target.value.slice(0, 300); });
el("pin-done").addEventListener("click", () => { sel = -1; drawPins(); });
el("pin-remove").addEventListener("click", () => { pins.splice(sel, 1); sel = -1; drawPins(); });
el("toggle").addEventListener("click", () => {
  const on = el("toggle").getAttribute("aria-pressed") !== "true";
  el("toggle").setAttribute("aria-pressed", String(on));
  el("toggle").textContent = on ? "Show the drawing" : "Show the photo only";
  el("img-draw").hidden = on;
});

// --- buttons ---
VERDICTS.forEach(([k, label]) => {
  const b = document.createElement("button");
  b.type = "button"; b.className = "v-" + k; b.textContent = label;
  b.addEventListener("click", () => answer(k));
  el("verdicts").appendChild(b);
});
el("skip").addEventListener("click", () => answer("skip"));
el("more").addEventListener("click", () => { el("cheer").hidden = true; el("play").hidden = false; next(); });
el("switch").addEventListener("click", () => { el("play").hidden = true; el("cheer").hidden = true; el("start").hidden = false; intro(); });
function copyOut() {
  const text = "Roof answers (" + SET + "): " + JSON.stringify({ who: state.who, answers: state.answers });
  const ok = () => { el("copied").hidden = false; el("cheer").hidden = false; };
  if (navigator.clipboard) navigator.clipboard.writeText(text).then(ok, () => window.prompt("Copy this:", text));
  else window.prompt("Copy this:", text);
}
el("copy").addEventListener("click", copyOut);
el("copy2").addEventListener("click", copyOut);

function intro() {
  const kinds = [["home", "Homes", ITEMS.filter(r => r.kind === "home").length],
                 ["business", "Businesses and other buildings", ITEMS.filter(r => r.kind === "business").length],
                 ["all", "A mix of both", ITEMS.length]];
  const box = el("kinds"); box.textContent = "";
  kinds.forEach(([k, label, n]) => {
    if (!n) return;
    const b = document.createElement("button");
    b.type = "button"; b.textContent = label;
    const s = document.createElement("small"); s.textContent = `${n} roofs`; b.appendChild(s);
    b.addEventListener("click", () => start(k));
    box.appendChild(b);
  });
  const n = done();
  el("resume").hidden = n === 0;
  el("resume").textContent = n ? `Welcome back: you have checked ${n} roof${n === 1 ? "" : "s"} so far.` : "";
}
intro();

// --- confetti: a second and a half of paper, none for people who ask for less motion ---
function confetti() {
  if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const c = el("confetti"), g = c.getContext("2d");
  c.width = innerWidth; c.height = innerHeight;
  const cols = ["#e08a00", "#1f4fff", "#17803a", "#e02020", "#ffd23f", "#8e44ad"];
  const bits = Array.from({ length: 140 }, () => ({ x: Math.random() * c.width, y: -20 - Math.random() * c.height * 0.4,
    vx: (Math.random() - 0.5) * 3, vy: 2 + Math.random() * 4, s: 5 + Math.random() * 7, r: Math.random() * 6.3, vr: (Math.random() - 0.5) * 0.3,
    col: cols[Math.floor(Math.random() * cols.length)] }));
  const t0 = performance.now();
  (function tick(t) {
    g.clearRect(0, 0, c.width, c.height);
    bits.forEach(b => { b.x += b.vx; b.y += b.vy; b.r += b.vr; g.save(); g.translate(b.x, b.y); g.rotate(b.r); g.fillStyle = b.col; g.fillRect(-b.s / 2, -b.s / 4, b.s, b.s / 2); g.restore(); });
    if (t - t0 < 2600) requestAnimationFrame(tick); else g.clearRect(0, 0, c.width, c.height);
  })(t0);
}
</script>
</body></html>
"""


def page(manifest, img_base, store="", set_name="roofs1"):
    items = [{k: r[k] for k in ("key", "id", "kind", "place", "lon", "lat")} for r in manifest]
    return (PAGE.replace("__ITEMS__", json.dumps(items, separators=(",", ":")).replace("<", "\\u003c"))
            .replace("__VERDICTS__", json.dumps(VERDICTS))
            .replace("__POINT_KINDS__", json.dumps(POINT_KINDS))
            .replace("__IMG_BASE__", img_base)
            .replace("__STORE__", store)
            .replace("__SET__", set_name))


def tally(docs):
    """{roof key: {"right": n, "minor": n, "wrong": n, "points": [...]}} from copied-out or stored answers.

    A doc is either one stored answer ({"key", "verdict", "points", ...}) or a
    reader's copied text ({"who", "answers": {key: {...}}}).
    """
    out = {}
    for d in docs:
        rows = [dict(a, key=k) for k, a in d["answers"].items()] if "answers" in d else [d]
        for a in rows:
            if a.get("verdict") not in dict(VERDICTS):
                continue
            t = out.setdefault(a["key"], {"id": a.get("id"), "right": 0, "minor": 0, "wrong": 0, "points": []})
            t[a["verdict"]] += 1
            t["points"] += [p for p in a.get("points", []) if isinstance(p, dict)]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample")
    s.add_argument("--homes", type=int, default=200)
    s.add_argument("--business", type=int, default=100)
    s.add_argument("--seed", type=int, default=11)
    s.add_argument("--out", required=True)
    r = sub.add_parser("render")
    r.add_argument("manifest")
    r.add_argument("--tiles", required=True)
    p = sub.add_parser("page")
    p.add_argument("manifest")
    p.add_argument("--img-base", required=True, help="URL folder of the pictures, ending in /")
    p.add_argument("--store", default="", help=f"upload URL each answer is POSTed to (default: none; the project's is {STORE})")
    p.add_argument("--set", default="roofs1")
    p.add_argument("--out", required=True)
    f = sub.add_parser("fetch")
    f.add_argument("--set", default="roofs1")
    f.add_argument("--out", required=True)
    t = sub.add_parser("tally")
    t.add_argument("files", nargs="+")
    a = ap.parse_args(argv)
    if a.cmd == "sample":
        rows = sample(a.homes, a.business, a.seed)
        Path(a.out).expanduser().parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).expanduser().write_text(json.dumps(rows, indent=1))
        print(f"{sum(r['kind'] == 'home' for r in rows)} homes and {sum(r['kind'] != 'home' for r in rows)} other buildings -> {a.out}")
    elif a.cmd == "render":
        path = Path(a.manifest).expanduser()
        kept = render(json.loads(path.read_text()), a.tiles)
        path.write_text(json.dumps(kept, indent=1))
        print(f"{len(kept)} roofs drawn -> {a.tiles}")
    elif a.cmd == "page":
        rows = json.loads(Path(a.manifest).expanduser().read_text())
        Path(a.out).write_text(page(rows, a.img_base, a.store, a.set))
        print(f"{len(rows)} roofs -> {a.out}")
    elif a.cmd == "fetch":
        import subprocess
        out = Path(a.out).expanduser()
        out.mkdir(parents=True, exist_ok=True)
        subprocess.run(["gcloud", "storage", "rsync", "-r", "-q", f"{STORE_BUCKET}/answers/{a.set}", str(out)], check=True)
        files = sorted(out.rglob("*.json"))
        print(f"{len(files)} answers from {len({p.parent.name for p in files})} readers -> {out}")
        print(f"then: python tools/rate_game.py tally {out}/*/*.json")
    else:
        docs = []
        for f in a.files:
            text = Path(f).read_text()
            docs.append(json.loads(text[text.index("{"):]))
        res = tally(docs)
        for k, v in sorted(res.items(), key=lambda kv: -(kv[1]["wrong"] * 2 + kv[1]["minor"])):
            print(f"{k} #{v['id']}: right {v['right']}, small faults {v['minor']}, wrong {v['wrong']}, pins {len(v['points'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
