#!/usr/bin/env python3
"""The public Roof Improvement Game (rate_roofs.html): anyone looks at roofs as the map draws them,
says whether each is right, and pins comments on the picture.

    python tools/rate_game.py sample --homes 200 --business 100 --out ~/rate/manifest.json   # build VM
    python tools/rate_game.py render ~/rate/manifest.json --tiles ~/rate/img                 # build VM
    python tools/rate_game.py page   ~/rate/manifest.json --img-base <url>/ --out rate_roofs.html
    python tools/rate_game.py fetch  --out ~/rate/answers                                    # stored answers, from the bucket
    python tools/rate_game.py tally  answers.json [more.json ...]                            # what came back

THE RULE. Ten roofs a round, of the kind the reader picks, one at a time, drawn
as the live map draws it (faces red, panels blue, obstructions orange) with
the plain photo one tap away. Four answers: "Near perfect" throws streamers
and moves on; "Good(ish)", "Small faults" and "Wrong" open an "Any comments?"
box with a Next button and ask for clicks on the picture: each click drops a
numbered pin and opens a comment box at that spot (points: x, y, text).
The picture zooms (pinch, trackpad, double tap, the + and - buttons) and takes
a double-size picture when it does (<key>_p2.jpg, <key>_d2.jpg).
The tenth roof earns confetti and the offer of another ten.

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

ANSWERS are sent to the store as they are given, one small JSON file each
(--store), and kept in the reader's browser so one that failed to send goes
again the next time the page opens. There is no copy-out step.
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
# (key, label, emoji, whether it opens the comment box). "Near perfect" asks
# nothing: streamers, then the next roof. The other three open "Any comments?"
# with a Next button, because a roof that is not near perfect is one the
# reader can say something about.
VERDICTS = [("perfect", "Near perfect", "\U0001F31F", False), ("good", "Good(ish)", "\U0001F44D", True),
            ("minor", "Small faults", "\U0001F914", True), ("wrong", "Wrong", "\u274C", True)]
VERDICT_KEYS = [v[0] for v in VERDICTS]
# What the robot says when an answer is tapped, one at random, never the same
# twice running. The first of "wrong" (two) and of "perfect" (one) are the
# owner's own lines; the rest are in their voice and are his to replace.
PHRASES = {
    "perfect": ["I knocked that bad boy out of the park, love it", "Nailed it. I'm framing this one", "Chef's kiss. Next roof!",
                "That's what peak robot performance looks like"],
    "good": ["Good(ish)? I'll take it", "Not bad for a robot, right?", "Close enough to brag about. What would you fix?"],
    "minor": ["So close. What did I miss?", "A few loose tiles. Show me where", "Nearly had it. Tell me the small stuff"],
    "wrong": ["I tried my best, but I am only robot", "I will get better, your human wisdom feeds me", "Ouch. Fair. Tell me where I went wrong",
              "Back to robot school for me"],
}
OLD_VERDICTS = {"right": "perfect"}      # the first version's three buttons: looks right / small faults / wrong
ROUND = 10                               # roofs a round: ten, confetti, then a new ten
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
<title>Roof Improvement Game: help fix New Zealand's rooftop solar map</title>
<meta name="theme-color" content="#fff3d6">
<style>
  :root { --ink:#18202b; --ink2:#5b6676; --line:#e1e6ee; --bg:#f3f5f9; --card:#fff; --accent:#f59e0b; --accent2:#fbbf24;
          --perfect:#0e9f6e; --good:#3b82f6; --minor:#d97706; --wrong:#dc2626; --shadow: 0 10px 30px rgba(20,30,50,.10), 0 2px 6px rgba(20,30,50,.06); }
  * { box-sizing: border-box; }
  [hidden] { display: none !important; }
  html { -webkit-text-size-adjust: 100%; }
  body { margin:0; font: 16px/1.45 system-ui, -apple-system, "Segoe UI", sans-serif; color:var(--ink);
         background: radial-gradient(1200px 500px at 50% -200px, #ffe9b8 0%, transparent 70%), var(--bg); min-height: 100vh; }
  main { max-width: 640px; margin: 0 auto; padding: 18px max(14px, env(safe-area-inset-left)) calc(40px + env(safe-area-inset-bottom)) max(14px, env(safe-area-inset-right)); }
  header { text-align:center; margin: 4px 0 14px; }
  .badge { position: relative; width: 64px; height: 64px; margin: 2px auto 8px; border-radius: 20px; display:flex; align-items:center; justify-content:center; font-size: 34px;
           background: linear-gradient(135deg, #fde68a, #f59e0b); box-shadow: 0 10px 24px rgba(245,158,11,.35), inset 0 -4px 0 rgba(0,0,0,.08); animation: float 4s ease-in-out infinite; }
  .badge i { position:absolute; right:-8px; top:-8px; font-style: normal; font-size: 20px; animation: twinkle 1.8s ease-in-out infinite; }
  @keyframes float { 0%,100% { transform: translateY(0) rotate(-2deg); } 50% { transform: translateY(-5px) rotate(2deg); } }
  @keyframes twinkle { 0%,100% { transform: scale(.7) rotate(0); opacity:.6; } 50% { transform: scale(1.15) rotate(20deg); opacity:1; } }
  h1 { font-size: 31px; letter-spacing: -.03em; margin: 0; font-weight: 800; }
  h1 span { background: linear-gradient(90deg, #f59e0b, #ef4444, #f59e0b); background-size: 200% 100%; -webkit-background-clip: text; background-clip: text; color: transparent; animation: shine 6s linear infinite; }
  @keyframes shine { to { background-position: 200% 0; } }
  .level { display:inline-flex; gap:8px; align-items:center; margin-top: 10px; padding: 6px 14px; border-radius: 99px; font-size: 14px; font-weight: 700;
           background: var(--card); border: 1px solid var(--line); box-shadow: 0 2px 8px rgba(20,30,50,.06); }
  .level b { color: #b45309; }
  body.playing .badge { display:none; } body.playing .level { margin-top: 4px; padding: 3px 10px; font-size: 12.5px; }
  .sub { color: var(--ink2); font-size: 15px; margin: 4px 0 0; }
  /* while a roof is on screen the header steps back, so picture and buttons fit a phone */
  body.playing header { margin: 0 0 8px; } body.playing h1 { font-size: 20px; } body.playing .sub { display: none; }
  header, h1 { transition: all .25s ease; }
  a { color:#2456c9; }
  .card { background: var(--card); border:1px solid var(--line); border-radius: 20px; padding: 18px; box-shadow: var(--shadow); animation: rise .35s cubic-bezier(.2,.8,.2,1) both; }
  @keyframes rise { from { opacity:0; transform: translateY(14px) scale(.985); } to { opacity:1; transform:none; } }
  button { font: inherit; cursor: pointer; border-radius: 14px; border:1px solid var(--line); background:#fff; color:var(--ink); padding: 11px 12px;
           transition: transform .12s ease, box-shadow .15s ease, background .15s ease, border-color .15s ease, opacity .15s ease; }
  button { touch-action: manipulation; -webkit-tap-highlight-color: transparent; }
  @media (hover: hover) { button:hover { transform: translateY(-2px); box-shadow: 0 6px 16px rgba(20,30,50,.12); } }   /* a phone keeps :hover after a tap */
  button:active { transform: translateY(0) scale(.96); box-shadow: none; }
  button:focus-visible, .stage:focus-visible, textarea:focus-visible { outline: 3px solid #2b6cff; outline-offset: 2px; }
  /* start */
  .kinds { display:grid; gap:10px; margin-top: 12px; }
  .kind { display:flex; align-items:center; gap:14px; text-align:left; padding: 14px 16px; border-radius: 16px; }
  .kind .ico { font-size: 28px; width: 46px; height: 46px; border-radius: 12px; display:flex; align-items:center; justify-content:center; background: #fff5dc; flex: 0 0 auto; }
  .kind b { display:block; font-size: 17px; } .kind small { color:var(--ink2); }
  .kind .go { margin-left:auto; color: var(--ink2); font-size: 22px; transition: transform .15s ease; }
  @media (hover: hover) { .kind:hover .go { transform: translateX(4px); color: var(--ink); } }
  .kind .ico { box-shadow: inset 0 -3px 0 rgba(0,0,0,.06); }
  .key { display:grid; gap:6px; font-size: 14px; color: var(--ink2); margin: 14px 0 0; }
  .key i { display:inline-block; width:14px; height:14px; border-radius:4px; vertical-align:-2px; margin-right:6px; }
  .muted { color: var(--ink2); font-size: 14px; }
  /* play */
  .top { display:flex; align-items:center; justify-content:space-between; gap:10px; }
  .dots { display:flex; gap:6px; }
  .dots i { width: 18px; height: 8px; border-radius: 99px; background: var(--line); transition: background .3s ease, transform .3s ease; }
  .dots i.done { background: linear-gradient(90deg, var(--accent), var(--accent2)); }
  .dots i.now { background: #c9d1dd; transform: scaleY(1.5); }
  .stage { position: relative; margin: 14px auto 0; width: min(100%, 56vh); border-radius: 16px; overflow: hidden; background:#111; aspect-ratio: 1 / 1;
           cursor: crosshair; touch-action: manipulation; box-shadow: 0 8px 22px rgba(0,0,0,.18); }
  .stage { touch-action: pan-y; -webkit-user-select: none; user-select: none; -webkit-touch-callout: none; }   /* one finger scrolls the page; two fingers and the trackpad zoom the roof */
  .stage.zoomed { touch-action: none; cursor: grab; }
  .zoomer { position:absolute; inset:0; transform-origin: 0 0; will-change: transform; }
  .zoomer.anim { transition: transform .28s cubic-bezier(.2,.8,.2,1); }
  .stage img { position:absolute; inset:0; width:100%; height:100%; object-fit: cover; user-select:none; -webkit-user-drag:none; pointer-events:none; transition: opacity .25s ease; }
  .zoomctl { position:absolute; right:8px; bottom:8px; display:flex; gap:6px; z-index:2; }
  .zoomctl button { width:42px; height:42px; padding:0; border-radius: 50%; font-size: 21px; font-weight: 700; line-height:1; background: rgba(255,255,255,.92); color:#111; border:0; box-shadow: 0 2px 8px rgba(0,0,0,.3); }
  .zoomctl button:disabled { opacity:.45; }
  .ztip { position:absolute; left:8px; bottom:10px; z-index:2; font-size: 12.5px; font-weight:600; color:#fff; background: rgba(17,24,39,.72); padding: 5px 10px; border-radius: 99px; pointer-events:none; transition: opacity .4s ease; }
  .stage.swap { animation: swap .38s cubic-bezier(.2,.8,.2,1); }
  @keyframes swap { from { opacity:0; transform: translateX(26px) scale(.98); } to { opacity:1; transform:none; } }
  .stage.leave { animation: leave .22s ease forwards; }
  @keyframes leave { to { opacity:0; transform: translateX(-26px) scale(.98); } }
  .pin { scale: var(--inv, 1); position:absolute; width:28px; height:28px; margin:-14px 0 0 -14px; border-radius:50%; background:#fff; color:#111; border:2px solid #111;
         font-size:13px; font-weight:700; display:flex; align-items:center; justify-content:center; padding:0; animation: drop .28s cubic-bezier(.3,1.6,.5,1) both; }
  @keyframes drop { from { transform: translateY(-18px) scale(.4); opacity:0; } to { transform:none; opacity:1; } }
  .pin.on { background: var(--accent); color:#fff; border-color:#fff; }
  .tools { display:flex; gap:10px; flex-wrap:wrap; margin-top:10px; align-items:center; justify-content:space-between; }
  .pill { padding: 7px 12px; font-size: 14px; border-radius: 99px; }
  /* the comment box of a spot, at the spot */
  .pop { position:absolute; z-index: 4; width: min(264px, calc(100% - 12px)); background: var(--card); color: var(--ink); border-radius: 14px; padding: 10px;
         box-shadow: 0 10px 28px rgba(0,0,0,.4); cursor: default; animation: popin .2s cubic-bezier(.2,1.3,.4,1) both; }
  @keyframes popin { from { opacity:0; transform: scale(.9); } to { opacity:1; transform:none; } }
  .pop::before { content:""; position:absolute; left: var(--tip, 50%); top:-7px; margin-left:-7px; border: 7px solid transparent; border-top: 0; border-bottom-color: var(--card); }
  .pop.above::before { top:auto; bottom:-7px; border: 7px solid transparent; border-bottom: 0; border-top-color: var(--card); }
  .pop label { display:block; font-weight: 700; font-size: 13.5px; margin-bottom: 6px; }
  .pop textarea { min-height: 54px; padding: 8px 10px; border-radius: 10px; font-size: 16px; }
  .pill.dark { background: var(--ink); color: var(--card); border-color: var(--ink); font-weight: 700; }
  .prompt { margin: 0 0 8px; padding: 10px 12px; border-radius: 12px; background: #fff5dc; color: #7a4b00; font-weight: 700; font-size: 15px; line-height: 1.35; animation: nudge 1.6s ease 2; }
  .prompt.done { animation: none; background: transparent; padding: 0 2px; color: var(--ink2); font-weight: 600; font-size: 13.5px; }
  @keyframes nudge { 0%,100% { transform: none; } 50% { transform: translateY(-3px); } }
  .pinlist { list-style: none; margin: 0 0 8px; padding: 0; display:grid; gap: 6px; }
  .pinrow { width:100%; display:flex; align-items:flex-start; gap: 9px; text-align:left; padding: 8px 10px; border-radius: 12px; font-size: 14.5px; line-height: 1.35; }
  .pinrow i { flex: 0 0 auto; width: 22px; height: 22px; border-radius: 50%; background: var(--accent); color:#fff; font-style: normal; font-weight: 700; font-size: 12.5px; display:flex; align-items:center; justify-content:center; }
  .pinrow.on { border-color: var(--accent); box-shadow: 0 0 0 3px rgba(245,158,11,.18); }
  .pinbox { margin-top: 10px; border:1px solid var(--line); border-radius: 14px; padding: 12px; animation: open .25s ease both; }
  .chips { display:flex; flex-wrap:wrap; gap:6px; margin: 8px 0 2px; }
  .chips button { padding: 7px 11px; font-size: 14px; border-radius: 99px; }
  .chips button[aria-pressed="true"] { background: var(--ink); color:#fff; border-color: var(--ink); }
  .q { text-align:center; font-weight:600; margin: 16px 0 10px; }
  .verdicts { display:grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
  .verdicts button { font-weight: 700; padding: 14px 8px; color:#fff; border:0; border-radius: 16px; display:flex; flex-direction:column; align-items:center; gap:2px; font-size: 16px; }
  .verdicts button .e { font-size: 24px; line-height: 1; transition: transform .2s cubic-bezier(.3,1.6,.5,1); }
  .verdicts button:hover .e { transform: scale(1.25) rotate(-6deg); }
  .v-perfect { background: linear-gradient(135deg, #10b981, #059669); } .v-good { background: linear-gradient(135deg, #60a5fa, #2563eb); }
  .v-minor { background: linear-gradient(135deg, #fbbf24, #d97706); } .v-wrong { background: linear-gradient(135deg, #f87171, #dc2626); }
  .verdicts.chosen button:not(.picked) { opacity: .55; filter: saturate(.7); }
  .verdicts button.picked { transform: scale(1.03); box-shadow: 0 0 0 3px #fff, 0 0 0 6px rgba(24,32,43,.25); }
  .comment { margin-top: 12px; animation: open .3s cubic-bezier(.2,.8,.2,1) both; }
  @keyframes open { from { opacity:0; transform: translateY(-8px); } to { opacity:1; transform:none; } }
  textarea { width:100%; font: inherit; border:1.5px solid var(--line); border-radius: 14px; padding: 12px; min-height: 84px; resize: vertical; background:#fff; color:var(--ink); transition: border-color .15s ease, box-shadow .15s ease; }
  textarea:focus { border-color: var(--accent); box-shadow: 0 0 0 4px rgba(245,158,11,.18); outline: none; }
  .next { width:100%; margin-top: 10px; padding: 15px; font-weight: 800; font-size: 17px; border:0; color:#fff; background: linear-gradient(135deg, #1f2937, #111827); border-radius: 16px; }
  .next span { display:inline-block; transition: transform .15s ease; } .next:hover span { transform: translateX(5px); }
  .row { display:flex; justify-content:space-between; align-items:center; gap:10px; margin-top:12px; }
  .link { background:none; border:0; padding:4px 0; color:#2456c9; text-decoration: underline; font-size:14px; box-shadow:none !important; transform:none !important; }
  .toast { position: absolute; left:50%; top: 42%; transform: translate(-50%,-50%); font-size: 30px; font-weight: 900; color:#fff; text-shadow: 0 3px 16px rgba(0,0,0,.6);
           pointer-events:none; animation: pop .9s cubic-bezier(.2,1.4,.4,1) both; white-space: nowrap; }
  @keyframes pop { 0% { opacity:0; transform: translate(-50%,-30%) scale(.5); } 25% { opacity:1; transform: translate(-50%,-50%) scale(1.1); } 80% { opacity:1; } 100% { opacity:0; transform: translate(-50%,-70%) scale(1); } }
  /* fixed to the screen, not the picture: on a phone the page scrolls down to the comment box and the picture leaves the screen */
  .say { position:fixed; left:50%; top: calc(12px + env(safe-area-inset-top)); transform: translateX(-50%); width: max-content; max-width: min(92vw, 520px); background: rgba(17,24,39,.92); color:#fff; padding: 9px 14px 9px 10px;
         border-radius: 16px; font-weight: 600; font-size: 15px; line-height: 1.3; display:flex; gap:8px; align-items:center; pointer-events:none;
         box-shadow: 0 8px 20px rgba(0,0,0,.35); animation: sayin .45s cubic-bezier(.2,1.5,.4,1) both; z-index: 25; }
  .say .bot { font-size: 22px; animation: wiggle .7s ease .15s both; }
  .say.out { animation: sayout .25s ease forwards; }
  @keyframes sayin { from { opacity:0; transform: translate(-50%,-16px) scale(.85); } to { opacity:1; transform: translate(-50%,0) scale(1); } }
  @keyframes sayout { to { opacity:0; transform: translate(-50%,-10px) scale(.95); } }
  @keyframes wiggle { 0%,100% { transform: rotate(0); } 25% { transform: rotate(-14deg); } 60% { transform: rotate(12deg); } }
  .exbtn { width:100%; margin-top: 14px; padding: 15px; font-weight: 800; font-size: 17px; border: 2px dashed #f0c36a; background: #fff8e6; color: #7a4b00; border-radius: 16px; }
  .sheet { position: fixed; inset: 0; background: rgba(15,20,30,.55); z-index: 30; display:flex; align-items:flex-end; justify-content:center; animation: fade .2s ease both; overflow:auto; }
  @keyframes fade { from { opacity:0; } to { opacity:1; } }
  .sheet-card { background: var(--card); width: min(100%, 680px); max-height: 92vh; max-height: 92dvh; overflow:auto; overscroll-behavior: contain; padding-bottom: calc(18px + env(safe-area-inset-bottom)) !important; border-radius: 22px 22px 0 0; padding: 18px; animation: up .32s cubic-bezier(.2,.8,.2,1) both; }
  @media (min-width: 720px) { .sheet { align-items:center; } .sheet-card { border-radius: 22px; } }
  @keyframes up { from { transform: translateY(40px); opacity:0; } to { transform:none; opacity:1; } }
  .ex-h { display:flex; align-items:center; gap:8px; margin: 18px 0 8px; font-weight: 800; font-size: 17px; }
  .ex-h .tag { color:#fff; border-radius: 99px; padding: 4px 12px; font-size: 15px; }
  .ex-grid { display:grid; grid-template-columns: repeat(2, 1fr); gap: 10px; }
  .ex-grid figure { margin:0; } .ex-grid img { width:100%; aspect-ratio:1/1; object-fit:cover; border-radius: 12px; display:block; }
  .ex-grid figcaption { font-size: 13.5px; color: var(--ink2); margin-top: 5px; line-height: 1.35; }
  /* round end */
  .cheer { text-align:center; padding: 28px 18px; }
  .trophy { font-size: 64px; animation: bounce 1s cubic-bezier(.3,1.6,.5,1) both; display:inline-block; }
  @keyframes bounce { 0% { transform: scale(0) rotate(-30deg); } 60% { transform: scale(1.2) rotate(8deg); } 100% { transform:none; } }
  .cheer h2 { font-size: 26px; margin: 6px 0 2px; } .cheer .big { display:block; width:100%; margin-top: 16px; padding: 16px; font-weight:800; font-size:17px; color:#fff; border:0;
           background: linear-gradient(135deg, #f59e0b, #ef4444); border-radius: 16px; }
  #fx { position: fixed; inset: 0; pointer-events: none; z-index: 20; }
  @media (max-width: 420px) { h1 { font-size: 26px; } .card { padding: 14px; border-radius: 18px; } }
  @media (prefers-reduced-motion: reduce) { *, *::before, *::after { animation-duration: .01ms !important; transition-duration: .01ms !important; } }
  @media (prefers-color-scheme: dark) {
    :root { --ink:#eef1f6; --ink2:#a7b0bf; --line:#313846; --bg:#11151b; --card:#1a2029; --shadow: 0 10px 30px rgba(0,0,0,.4); }
    body { background: radial-gradient(1200px 500px at 50% -200px, #4a3410 0%, transparent 70%), var(--bg); }
    button { background:#232a35; color:var(--ink); } textarea { background:#232a35; } .prompt { background:#3a2c10; color:#fcd98a; }
    .kind .ico { background:#3a2c10; } .chips button[aria-pressed="true"] { background:#eef1f6; color:#11151b; border-color:#eef1f6; }
    .next { background: linear-gradient(135deg, #f3f4f6, #d1d5db); color:#111827; } a, .link { color:#8fb1ff; } .dots i.now { background:#566070; }
  }
  /* the two layouts come last, so they win over the rules above */
  /* A LAPTOP SHOWS THE ROOF AND ITS BUTTONS SIDE BY SIDE, with the picture sized to the window's height, so nothing is below the fold */
  @media (min-width: 880px) {
    main { max-width: 1120px; }
    body.playing main { padding-top: 10px; }
    .play-grid { display:grid; grid-template-columns: minmax(0, 1fr) minmax(320px, 400px); gap: 24px; align-items: start; }
    .play-grid .stage { width: min(100%, calc(100vh - 204px)); width: min(100%, calc(100dvh - 204px)); margin-top: 10px; }
    .play-grid .q { margin-top: 2px; text-align:left; font-size: 18px; }
    .play-grid .right { position: sticky; top: 10px; }
    #start, #cheer { max-width: 640px; margin-left:auto; margin-right:auto; }
  }
  /* A PHONE SHOWS THE WHOLE TURN ON ONE SCREEN: a smaller picture with the photo switch on it, the four answers in one row, and tighter spacing */
  @media (max-width: 879px) {
    main { padding-top: 8px; }
    body.playing header { margin-bottom: 6px; } body.playing h1 { font-size: 17px; } body.playing .level { display: none; }
    .play-grid { padding: 12px; }
    .play-grid .stage { width: min(100%, 41vh); width: min(100%, 41dvh); margin-top: 8px; }
    .play-grid .tools { position: relative; margin: 0; height: 0; }
    .play-grid #hint { display:none; }
    .play-grid #toggle { position:absolute; left: max(8px, calc(50% - 20.5dvh + 8px)); bottom: 10px; z-index: 3; font-size: 12.5px; padding: 5px 10px; background: rgba(255,255,255,.92); color:#111; border:0; box-shadow: 0 2px 8px rgba(0,0,0,.3); }
    .play-grid .ztip { display:none; }
    .q { margin: 10px 0 8px; font-size: 15px; }
    .verdicts { grid-template-columns: repeat(4, 1fr); gap: 6px; }
    .verdicts button { padding: 9px 2px; font-size: 12.5px; border-radius: 13px; line-height: 1.15; }
    .verdicts button .e { font-size: 21px; }
    .comment { margin-top: 8px; }
    .prompt { padding: 7px 10px; font-size: 13.5px; margin-bottom: 6px; }
    .comment > textarea { min-height: 46px; padding: 9px 11px; }
    .next { margin-top: 6px; padding: 12px; font-size: 16px; }
    .play-grid .right > .row { margin-top: 8px; }
    main { padding-bottom: calc(12px + env(safe-area-inset-bottom)); }
    .pinlist { max-height: 64px; overflow:auto; }
  }
</style></head><body>
<canvas id="fx" aria-hidden="true"></canvas>
<main>
  <header>
    <div class="badge" aria-hidden="true"><span>&#127968;</span><i>&#10024;</i></div>
    <h1>Roof <span>Improvement</span> Game</h1>
    <p class="sub">A robot drew these roofs for <a href="rooftop-solar.html">New Zealand's rooftop solar map</a>. Rate its work and make it better.</p>
    <div class="level" id="level" hidden></div>
  </header>

  <section class="card" id="start">
    <b style="font-size:18px">Pick ten roofs to improve</b>
    <div class="kinds" id="kinds"></div>
    <div class="key">
      <span><i style="background:#e02020"></i>Red lines: the roof's edge and the lines between its faces</span>
      <span><i style="background:#1f4fff"></i>Blue: where solar panels would go</span>
      <span><i style="background:orange"></i>Orange: things in the way, like chimneys and skylights</span>
    </div>
    <button type="button" class="exbtn" id="open-examples" hidden>&#128161; See examples of ratings</button>
    <p class="muted" style="margin:12px 0 0">No sign-up, and your answers carry no name. <span id="resume"></span></p>
  </section>

  <section id="play" hidden>
    <div class="card play-grid">
      <div class="left">
        <div class="top"><div class="dots" id="dots" role="img"></div><span class="muted" id="place"></span></div>
        <div class="stage" id="stage" tabindex="0" role="group" aria-label="The roof. Tap a spot to say what is wrong there.">
          <div class="zoomer" id="zoomer"><img id="img-photo" alt="Aerial photo of the roof"><img id="img-draw" alt="The same photo with the drawn roof faces, panels and obstructions"></div>
          <span class="ztip" id="ztip">Pinch or double-tap to zoom</span>
          <div class="zoomctl"><button type="button" id="zout" aria-label="Zoom out">&minus;</button><button type="button" id="zin" aria-label="Zoom in">+</button></div>
          <div class="pop" id="pop" hidden>
            <label for="pop-text" id="pop-label">What's wrong here?</label>
            <textarea id="pop-text" maxlength="300" rows="2" placeholder="What's wrong here?"></textarea>
            <div class="row" style="margin-top:6px"><button type="button" class="link" id="pop-remove">Remove</button><button type="button" class="pill dark" id="pop-done">Done</button></div>
          </div>
        </div>
        <div class="tools">
          <button type="button" class="pill" id="toggle" aria-pressed="false">&#128065; Show the photo only</button>
          <span class="muted" id="hint">Click the picture to comment on a spot</span>
        </div>
      </div>
      <div class="right">
        <p class="q">How well is this roof drawn?</p>
        <div class="verdicts" id="verdicts"></div>
        <div class="comment" id="comment" hidden>
          <p class="prompt" id="prompt"><span aria-hidden="true">&#128070;</span> Click on the image and tell me what's wrong in a comment</p>
          <ol class="pinlist" id="pinlist"></ol>
          <label for="comment-text" class="muted" style="position:absolute;left:-9999px">Any other comments?</label>
          <textarea id="comment-text" maxlength="500" placeholder="Any other comments?"></textarea>
          <button type="button" class="next" id="next">Next <span>&rarr;</span></button>
        </div>
        <div class="row"><button type="button" class="link" id="skip">Skip this roof</button><button type="button" class="link" id="open-examples2" hidden>Examples</button><a id="onmap" target="_blank" rel="noopener" class="muted">On the map</a></div>
      </div>
    </div>
  </section>

  <section class="card cheer" id="cheer" hidden>
    <span class="trophy" id="trophy">&#127942;</span>
    <h2 id="cheer-text"></h2>
    <p class="muted" id="cheer-sub"></p>
    <button type="button" class="big" id="more">Improve another ten &rarr;</button>
    <p style="margin:12px 0 0"><button type="button" class="link" id="switch">Choose a different kind of roof</button></p>
  </section>
</main>
<div class="sheet" id="examples" hidden role="dialog" aria-modal="true" aria-labelledby="ex-title">
  <div class="sheet-card">
    <div class="top"><b id="ex-title" style="font-size:19px">Examples of each rating</b><button type="button" class="pill" id="close-examples">Close &times;</button></div>
    <p class="muted" style="margin:4px 0 0">Real roofs, rated by the person who runs the map.</p>
    <div id="ex-body"></div>
  </div>
</div>
<script>
const ITEMS = __ITEMS__;
const VERDICTS = __VERDICTS__;          // [key, label, emoji, opens the comment box]
const IMG = "__IMG_BASE__";
const STORE = "__STORE__";              // "" = answers stay in this browser
const SET = "__SET__";
const ROUND = __ROUND__;
const PHRASES = __PHRASES__;
const EXAMPLES = __EXAMPLES__;          // [{verdict, img, caption}]: roofs the owner rated
const EX_BASE = "__EX_BASE__";
const KEY = "rate-roofs-" + SET;
const el = id => document.getElementById(id);
const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

// --- what this browser has answered ---
let state = { who: "", kind: "", answers: {}, order: {} };
try { state = Object.assign(state, JSON.parse(localStorage.getItem(KEY) || "{}")); } catch (e) {}
if (!state.who) state.who = Math.random().toString(36).slice(2, 10) + Date.now().toString(36);
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} };
const rated = () => Object.values(state.answers).filter(a => a.verdict !== "skip").length;

// Every answer goes to the store as its own small file. One that did not get
// there (offline, a dropped connection) is sent again the next time the page opens.
function send(key, a) {
  if (!STORE || a.sent || a.verdict === "skip") return;
  const body = JSON.stringify({ set: SET, who: state.who, key, id: a.id, verdict: a.verdict, comment: a.comment || "", points: a.points, at: a.at });
  const name = encodeURIComponent(`answers/${SET}/${state.who}/${key}-${Date.parse(a.at) || Date.now()}.json`);
  fetch(`${STORE}?uploadType=media&name=${name}`, { method: "POST", headers: { "Content-Type": "application/json" }, body })
    .then(r => { if (r.ok || r.status === 401 || r.status === 412) { a.sent = true; save(); } }).catch(() => {});
}
Object.entries(state.answers).forEach(([k, a]) => send(k, a));

// --- a round: the next ROUND roofs of this browser's own shuffle of the chosen kind ---
function remaining(kind) {
  const rows = ITEMS.filter(r => kind === "all" || r.kind === kind);
  if (!state.order[kind] || state.order[kind].length !== rows.length) {
    const keys = rows.map(r => r.key);
    for (let i = keys.length - 1; i > 0; i--) { const j = Math.floor(Math.random() * (i + 1)); [keys[i], keys[j]] = [keys[j], keys[i]]; }
    state.order[kind] = keys; save();
  }
  const by = Object.fromEntries(rows.map(r => [r.key, r]));
  return state.order[kind].map(k => by[k]).filter(r => r && !state.answers[r.key]);
}

let queue = [], cur = null, pins = [], sel = -1, picked = null, done = 0, size = ROUND, busy = false;

function start(kind) {
  state.kind = kind; save();
  queue = remaining(kind).slice(0, ROUND);
  if (!queue.length) return roundEnd(true);
  size = queue.length; done = 0;
  el("start").hidden = true; el("cheer").hidden = true; el("play").hidden = false;
  document.body.classList.add("playing"); scrollTo(0, 0);
  show();
}

function dots() {
  const box = el("dots"); box.textContent = "";
  for (let i = 0; i < size; i++) { const d = document.createElement("i"); d.className = i < done ? "done" : i === done ? "now" : ""; box.appendChild(d); }
  box.setAttribute("aria-label", `Roof ${Math.min(done + 1, size)} of ${size}`);
}

function show() {
  cur = queue.shift();
  if (!cur) return roundEnd(false);
  pins = []; sel = -1; picked = null; busy = false;
  el("pop").hidden = true; el("pop-text").value = "";
  clearTimeout(tapTimer); lastTap = null; ptrs.clear(); pinch = drag = null;
  Z.s = 1; Z.x = 0; Z.y = 0; applyZoom(); el("ztip").style.opacity = rated() < 3 ? 1 : 0;
  el("img-photo").src = IMG + cur.key + "_p.jpg";
  el("img-draw").src = IMG + cur.key + "_d.jpg";
  el("img-draw").style.opacity = 1; el("toggle").setAttribute("aria-pressed", "false"); el("toggle").innerHTML = "&#128065; Show the photo only";
  el("place").textContent = (cur.kind === "home" ? "A home in " : "A building in ") + cur.place;
  el("onmap").href = `rooftop-solar.html?lat=${cur.lat}&lng=${cur.lon}&z=19&b=${cur.id}`;
  el("comment").hidden = true; el("comment-text").value = "";
  el("verdicts").classList.remove("chosen");
  el("verdicts").querySelectorAll("button").forEach(b => b.classList.remove("picked"));
  const st = el("stage"); st.classList.remove("leave", "swap"); void st.offsetWidth; st.classList.add("swap");
  document.querySelectorAll(".say").forEach(o => { o.classList.add("out"); setTimeout(() => o.remove(), 240); });
  if (scrollY > st.offsetTop) scrollTo({ top: 0, behavior: calm ? "auto" : "smooth" });      // the next roof starts at its picture
  if (queue[0]) { new Image().src = IMG + queue[0].key + "_d.jpg"; new Image().src = IMG + queue[0].key + "_p.jpg"; }
  dots(); drawPins(); showLevel();
}

function record(verdict) {
  const a = { id: cur.id, verdict, comment: verdict === "skip" ? "" : el("comment-text").value.trim().slice(0, 500),
              points: pins.map(p => ({ x: p.x, y: p.y, text: (p.text || "").trim() })), at: new Date().toISOString() };
  state.answers[cur.key] = a; save(); send(cur.key, a);
  if (verdict !== "skip") done++;
}
function advance(delay) {
  dots();
  setTimeout(() => { el("stage").classList.add("leave"); setTimeout(show, calm ? 0 : 200); }, delay);
}

// the robot's line: one of the answer's phrases, never the same twice running
const lastSaid = {};
function say(key) {
  const list = PHRASES[key] || [];
  if (!list.length) return;
  let i = Math.floor(Math.random() * list.length);
  if (list.length > 1 && i === lastSaid[key]) i = (i + 1) % list.length;
  lastSaid[key] = i;
  document.querySelectorAll(".say").forEach(o => { o.classList.add("out"); setTimeout(() => o.remove(), 240); });
  const b = document.createElement("div"); b.className = "say"; b.setAttribute("role", "status");
  const bot = document.createElement("span"); bot.className = "bot"; bot.textContent = "\u{1F916}"; bot.setAttribute("aria-hidden", "true");
  const t = document.createElement("span"); t.textContent = list[i];
  b.append(bot, t); document.body.appendChild(b);
}

function choose(v) {
  if (busy) return;
  const [key, label, emoji, asks] = v;
  if (picked !== key) say(key);
  picked = key;
  el("verdicts").classList.add("chosen");
  el("verdicts").querySelectorAll("button").forEach(b => b.classList.toggle("picked", b.dataset.v === key));
  if (!asks) {                       // near perfect: streamers, then the next roof
    busy = true; el("comment").hidden = true;
    record(key); streamers();
    return advance(calm ? 900 : 1700);            // long enough to read the robot's line
  }
  const box = el("comment");
  if (box.hidden) { box.hidden = false; }
  el("comment-text").focus({ preventScroll: true });
  // once the box has opened: bring its Next button onto the screen (on a phone it opens below the fold)
  setTimeout(() => el("next").scrollIntoView({ block: "nearest", behavior: calm ? "auto" : "smooth" }), calm ? 0 : 320);
}
el("next").addEventListener("click", () => { if (!picked || busy) return; busy = true; record(picked); advance(0); });
el("comment-text").addEventListener("keydown", e => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) el("next").click(); });
el("skip").addEventListener("click", () => {
  if (busy) return; busy = true; record("skip");
  const more = remaining(state.kind).filter(r => !queue.includes(r))[0];      // a skipped roof is replaced, so a round is still ten
  if (more) queue.push(more);
  advance(0);
});

function roundEnd(none) {
  el("play").hidden = true; el("start").hidden = true; el("cheer").hidden = false;
  document.body.classList.remove("playing"); scrollTo(0, 0);
  const left = remaining(state.kind).length, n = rated();
  if (none || (left === 0 && done === 0)) {
    el("trophy").innerHTML = "&#127775;"; el("cheer-text").textContent = "You've checked every roof of this kind";
    el("cheer-sub").textContent = `That's ${n} roofs in all. Thank you!`; el("more").hidden = true; return;
  }
  el("trophy").innerHTML = "&#127942;"; el("trophy").style.animation = "none"; void el("trophy").offsetWidth; el("trophy").style.animation = "";
  const up = levelOf(n)[0] > 0 && levelOf(n)[0] !== levelOf(n - done)[0];
  el("cheer-text").textContent = up ? `Level up: ${levelOf(n)[1]}!` : `${done} roofs improved!`;
  el("cheer-sub").textContent = n > done ? `That's ${n} in all. Every one helps the robot learn.` : "Every one helps the robot learn.";
  showLevel();
  el("more").hidden = left === 0;
  confetti();
  if (!el("more").hidden) el("more").focus();
}
el("more").addEventListener("click", () => start(state.kind));
el("switch").addEventListener("click", () => { document.body.classList.remove("playing"); el("cheer").hidden = true; el("play").hidden = true; el("start").hidden = false; intro(); });

// --- pins: a click on the picture drops a numbered pin and opens a comment box at that spot ---
function placePop() {
  const pop = el("pop");
  if (sel < 0 || !pins[sel]) { pop.hidden = true; return; }
  const w = el("stage").clientWidth, h = el("stage").clientHeight;
  const px = Z.x + pins[sel].x * w * Z.s, py = Z.y + pins[sel].y * h * Z.s;
  if (px < -4 || py < -4 || px > w + 4 || py > h + 4) { pop.hidden = true; return; }     // its pin has been panned off the picture
  pop.hidden = false;
  const pw = pop.offsetWidth, ph = pop.offsetHeight;
  pop.style.left = Math.max(6, Math.min(w - pw - 6, px - pw / 2)) + "px";
  const below = py + 20 + ph <= h - 4 || py - 20 - ph < 4;
  pop.style.top = (below ? Math.min(h - ph - 4, py + 20) : py - 20 - ph) + "px";
  pop.classList.toggle("above", !below);
  pop.style.setProperty("--tip", Math.max(14, Math.min(pw - 14, px - parseFloat(pop.style.left))) + "px");
}
function drawPins() {
  const zm = el("zoomer");
  zm.querySelectorAll(".pin").forEach(p => p.remove());
  pins.forEach((p, i) => {
    const b = document.createElement("button");
    b.type = "button"; b.className = "pin" + (i === sel ? " on" : ""); b.textContent = String(i + 1);
    b.style.left = (100 * p.x) + "%"; b.style.top = (100 * p.y) + "%";
    if (!p.fresh) b.style.animation = "none";
    p.fresh = false;
    b.setAttribute("aria-label", `Comment ${i + 1}` + (p.text ? ": " + p.text : ""));
    b.addEventListener("pointerdown", e => e.stopPropagation());
    b.addEventListener("click", e => { e.stopPropagation(); openPin(i); });
    zm.appendChild(b);
  });
  el("hint").textContent = pins.length ? `${pins.length} comment${pins.length === 1 ? "" : "s"} on the picture` : "Click the picture to comment on a spot";
  const list = el("pinlist"); list.textContent = "";
  pins.forEach((p, i) => {
    const li = document.createElement("li");
    const b = document.createElement("button"); b.type = "button"; b.className = "pinrow" + (i === sel ? " on" : "");
    const n = document.createElement("i"); n.textContent = String(i + 1);
    const t = document.createElement("span"); t.textContent = p.text || "No comment yet"; if (!p.text) t.className = "muted";
    b.append(n, t); b.addEventListener("click", () => openPin(i));
    li.appendChild(b); list.appendChild(li);
  });
  el("prompt").classList.toggle("done", pins.length > 0);
  if (sel >= 0) { el("pop-label").textContent = `Comment ${sel + 1}: what's wrong here?`; if (el("pop-text").value !== (pins[sel].text || "")) el("pop-text").value = pins[sel].text || ""; }
  placePop();
}
function openPin(i) { sel = i; drawPins(); el("pop-text").focus({ preventScroll: true }); }
function closePin() { sel = -1; drawPins(); }
function addPin(x, y) { if (busy) return; pins.push({ x, y, text: "", fresh: true }); openPin(pins.length - 1); }
el("stage").addEventListener("keydown", e => {            // keyboard: a comment in the middle of the picture
  if (e.target !== el("stage") || (e.key !== "Enter" && e.key !== " ")) return;
  e.preventDefault(); addPin(0.5, 0.5);
});
["pointerdown", "pointerup", "click", "wheel", "dblclick"].forEach(t => el("pop").addEventListener(t, e => e.stopPropagation()));
el("pop-text").addEventListener("input", e => {
  if (sel < 0) return;
  pins[sel].text = e.target.value.slice(0, 300);
  const row = el("pinlist").children[sel]; if (row) { const t = row.querySelector("span"); t.textContent = pins[sel].text || "No comment yet"; t.className = pins[sel].text ? "" : "muted"; }
});
el("pop-text").addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); closePin(); } else if (e.key === "Escape") closePin(); });
el("pop-done").addEventListener("click", closePin);
el("pop-remove").addEventListener("click", () => { pins.splice(sel, 1); closePin(); });
el("toggle").addEventListener("click", () => {
  const on = el("toggle").getAttribute("aria-pressed") !== "true";
  el("toggle").setAttribute("aria-pressed", String(on));
  el("toggle").innerHTML = on ? "&#128065; Show the drawing" : "&#128065; Show the photo only";
  el("img-draw").style.opacity = on ? 0 : 1;
});

// --- zoom: two fingers pinch, a trackpad pinches or scrolls, a double tap zooms in and out, one finger drags a zoomed roof.
// A tap that is none of those drops a pin. Pins are placed in the picture's own frame, so they hold their roof when it is zoomed.
const Z = { s: 1, x: 0, y: 0, max: 6 };
function applyZoom(anim) {
  const w = el("stage").clientWidth, h = el("stage").clientHeight;
  Z.s = Math.max(1, Math.min(Z.max, Z.s));
  Z.x = Math.min(0, Math.max(w * (1 - Z.s), Z.x)); Z.y = Math.min(0, Math.max(h * (1 - Z.s), Z.y));
  const zm = el("zoomer");
  zm.classList.toggle("anim", !!anim && !calm);
  zm.style.transform = `translate(${Z.x}px, ${Z.y}px) scale(${Z.s})`;
  zm.style.setProperty("--inv", String(1 / Z.s));
  el("stage").classList.toggle("zoomed", Z.s > 1.01);
  el("zout").disabled = Z.s <= 1.01; el("zin").disabled = Z.s >= Z.max - 0.01;
  if (Z.s > 1.01) el("ztip").style.opacity = 0;
  if (Z.s > 1.25) sharpen();
  placePop();
}
function zoomAt(cx, cy, ns, anim) {          // keep the point under (cx, cy), in stage pixels, where it is
  ns = Math.max(1, Math.min(Z.max, ns));
  Z.x = cx - (cx - Z.x) * (ns / Z.s); Z.y = cy - (cy - Z.y) * (ns / Z.s); Z.s = ns;
  applyZoom(anim);
}
function sharpen() {                         // the double-size pictures, fetched the first time a roof is zoomed
  if (!cur || cur.sharp) return;
  cur.sharp = true; const mine = cur;
  [["img-photo", "_p2.jpg"], ["img-draw", "_d2.jpg"]].forEach(([id, tail]) => {
    const im = new Image();
    im.onload = () => { if (cur === mine) el(id).src = im.src; };
    im.src = IMG + mine.key + tail;
  });
}
const stageXY = e => { const r = el("stage").getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
const ptrs = new Map(); let pinch = null, drag = null, lastTap = null, tapTimer = 0;
el("stage").addEventListener("pointerdown", e => {
  if (e.target.closest(".zoomctl, .pin, .pop") || (e.pointerType === "mouse" && e.button !== 0)) return;
  el("stage").setPointerCapture(e.pointerId);
  ptrs.set(e.pointerId, stageXY(e));
  if (ptrs.size === 2) {
    const [a, b] = [...ptrs.values()];
    pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, s: Z.s, mx: (a[0] + b[0]) / 2, my: (a[1] + b[1]) / 2 };
    drag = null; clearTimeout(tapTimer);
  } else if (ptrs.size === 1) {
    drag = { x0: e.clientX, y0: e.clientY, px: e.clientX, py: e.clientY, moved: false, t: performance.now() };
  }
});
el("stage").addEventListener("pointermove", e => {
  if (!ptrs.has(e.pointerId)) return;
  ptrs.set(e.pointerId, stageXY(e));
  if (pinch && ptrs.size >= 2) {
    const [a, b] = [...ptrs.values()];
    const d = Math.hypot(a[0] - b[0], a[1] - b[1]) || 1, mx = (a[0] + b[0]) / 2, my = (a[1] + b[1]) / 2;
    Z.x += mx - pinch.mx; Z.y += my - pinch.my; pinch.mx = mx; pinch.my = my;      // two fingers also carry the roof
    zoomAt(mx, my, pinch.s * d / pinch.d); pinch.s = Z.s; pinch.d = d;
    e.preventDefault();
  } else if (drag) {
    if (Math.hypot(e.clientX - drag.x0, e.clientY - drag.y0) > 7) drag.moved = true;
    if (Z.s > 1.01 && drag.moved) { Z.x += e.clientX - drag.px; Z.y += e.clientY - drag.py; applyZoom(); }
    drag.px = e.clientX; drag.py = e.clientY;
  }
});
function pointerEnd(e) {
  if (!ptrs.has(e.pointerId)) return;
  ptrs.delete(e.pointerId);
  if (pinch) { if (ptrs.size < 2) pinch = null; drag = null; return; }
  const d = drag; drag = null;
  if (!d || d.moved || e.type === "pointercancel" || performance.now() - d.t > 700) return;
  const [cx, cy] = stageXY(e);
  if (lastTap && performance.now() - lastTap.t < 320 && Math.hypot(cx - lastTap.x, cy - lastTap.y) < 34) {      // double tap
    clearTimeout(tapTimer); lastTap = null;
    return Z.s > 1.01 ? (Z.s = 1, Z.x = 0, Z.y = 0, applyZoom(true)) : zoomAt(cx, cy, 2.6, true);
  }
  lastTap = { t: performance.now(), x: cx, y: cy };
  const r = el("zoomer").getBoundingClientRect();
  const fx = +((e.clientX - r.left) / r.width).toFixed(4), fy = +((e.clientY - r.top) / r.height).toFixed(4);
  clearTimeout(tapTimer);
  tapTimer = setTimeout(() => addPin(fx, fy), 300);          // a single tap, once it is clear no second one follows
}
el("stage").addEventListener("pointerup", pointerEnd);
el("stage").addEventListener("pointercancel", pointerEnd);
el("stage").addEventListener("wheel", e => {                  // a trackpad pinch arrives as a wheel with ctrl held; two fingers scroll a zoomed roof
  if (e.ctrlKey || e.metaKey) { e.preventDefault(); const [cx, cy] = stageXY(e); zoomAt(cx, cy, Z.s * Math.exp(-e.deltaY * 0.012)); }
  else if (Z.s > 1.01) { e.preventDefault(); Z.x -= e.deltaX; Z.y -= e.deltaY; applyZoom(); }
}, { passive: false });
let gest = 1;                                                 // Safari on a Mac reports a trackpad pinch as gesture events
el("stage").addEventListener("gesturestart", e => { e.preventDefault(); gest = Z.s; });
el("stage").addEventListener("gesturechange", e => { e.preventDefault(); const [cx, cy] = stageXY(e); zoomAt(cx, cy, gest * e.scale); });
const midZoom = f => { const w = el("stage").clientWidth; zoomAt(w / 2, w / 2, Z.s * f, true); };
el("zin").addEventListener("click", e => { e.stopPropagation(); midZoom(1.6); });
el("zout").addEventListener("click", e => { e.stopPropagation(); midZoom(1 / 1.6); });
addEventListener("resize", () => applyZoom());
VERDICTS.forEach(v => {
  const b = document.createElement("button");
  b.type = "button"; b.className = "v-" + v[0]; b.dataset.v = v[0];
  const e = document.createElement("span"); e.className = "e"; e.textContent = v[2]; e.setAttribute("aria-hidden", "true");
  const t = document.createElement("span"); t.textContent = v[1];
  b.append(e, t);
  b.addEventListener("click", () => choose(v));
  el("verdicts").appendChild(b);
});

// --- examples of each rating: roofs the owner rated himself ---
function openExamples() {
  const body = el("ex-body"); body.textContent = "";
  VERDICTS.forEach(([key, label, emoji]) => {
    const rows = EXAMPLES.filter(e => e.verdict === key);
    if (!rows.length) return;
    const h = document.createElement("div"); h.className = "ex-h";
    const tag = document.createElement("span"); tag.className = "tag v-" + key; tag.textContent = emoji + " " + label;
    h.appendChild(tag); body.appendChild(h);
    const grid = document.createElement("div"); grid.className = "ex-grid";
    rows.forEach(e => {
      const f = document.createElement("figure");
      const im = document.createElement("img"); im.loading = "lazy"; im.src = EX_BASE + e.img; im.alt = "A roof rated " + label;
      const c = document.createElement("figcaption"); c.textContent = e.caption || "";
      f.append(im, c); grid.appendChild(f);
    });
    body.appendChild(grid);
  });
  el("examples").hidden = false; el("close-examples").focus();
}
function closeExamples() { el("examples").hidden = true; }
if (EXAMPLES.length) {
  ["open-examples", "open-examples2"].forEach(id => { el(id).hidden = false; el(id).addEventListener("click", openExamples); });
  el("close-examples").addEventListener("click", closeExamples);
  el("examples").addEventListener("click", e => { if (e.target === el("examples")) closeExamples(); });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !el("examples").hidden) closeExamples(); });
}

// --- the reader's level: a title for the roofs they have rated
const LEVELS = [[0, "New recruit"], [10, "Roof spotter"], [30, "Ridge ranger"], [60, "Gutter guru"], [100, "Solar sage"], [200, "Master of roofs"]];
const levelOf = n => LEVELS.filter(l => n >= l[0]).pop();
function showLevel() {
  const n = rated(), box = el("level");
  box.hidden = n === 0; box.textContent = "";
  if (!n) return;
  const b = document.createElement("b"); b.textContent = levelOf(n)[1];
  box.append(b, document.createTextNode(`${n} roof${n === 1 ? "" : "s"} improved`));
}

function intro() {
  showLevel();
  const kinds = [["home", "Homes", "\u{1F3E0}"], ["business", "Businesses and other buildings", "\u{1F3E2}"], ["all", "A mix of both", "\u{1F3B2}"]];
  const box = el("kinds"); box.textContent = "";
  kinds.forEach(([k, label, ico]) => {
    const left = remaining(k).length;
    if (!ITEMS.some(r => k === "all" || r.kind === k)) return;
    const b = document.createElement("button");
    b.type = "button"; b.className = "kind"; b.disabled = left === 0;
    const i = document.createElement("span"); i.className = "ico"; i.textContent = ico; i.setAttribute("aria-hidden", "true");
    const t = document.createElement("span");
    const h = document.createElement("b"); h.textContent = label;
    const s = document.createElement("small"); s.textContent = left === 0 ? "All checked. Thank you!" : `${Math.min(ROUND, left)} roofs, about two minutes`;
    t.append(h, s);
    const g = document.createElement("span"); g.className = "go"; g.textContent = "→"; g.setAttribute("aria-hidden", "true");
    b.append(i, t, g);
    b.addEventListener("click", () => start(k));
    box.appendChild(b);
  });
  const n = rated();
  el("resume").textContent = n ? `Welcome back: ${n} roof${n === 1 ? "" : "s"} checked so far.` : "";
}
intro();

// --- streamers (one roof) and confetti (a round): drawn on one canvas, none for people who ask for less motion ---
function burst(bits, ms) {
  if (calm) return;
  const c = el("fx"), g = c.getContext("2d");
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  c.width = innerWidth * dpr; c.height = innerHeight * dpr; c.style.width = innerWidth + "px"; c.style.height = innerHeight + "px";
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  const t0 = performance.now(); let last = t0;
  (function tick(t) {
    const dt = Math.min(40, t - last) / 16.7; last = t;
    g.clearRect(0, 0, innerWidth, innerHeight);
    const fade = Math.max(0, Math.min(1, (ms - (t - t0)) / 400));
    bits.forEach(b => {
      b.vy += b.g * dt; b.vx *= Math.pow(b.drag, dt); b.x += b.vx * dt; b.y += b.vy * dt; b.r += b.vr * dt; b.w += 0.25 * dt;
      g.save(); g.globalAlpha = fade; g.translate(b.x, b.y); g.rotate(b.r); g.fillStyle = b.col;
      if (b.ribbon) { g.beginPath(); for (let i = 0; i <= 8; i++) g.lineTo(Math.sin(b.w + i * 0.8) * 5, i * b.s / 8); g.strokeStyle = b.col; g.lineWidth = 4; g.lineCap = "round"; g.stroke(); }
      else g.fillRect(-b.s / 2, -b.s / 4, b.s, b.s / 2);
      g.restore();
    });
    if (t - t0 < ms) requestAnimationFrame(tick); else g.clearRect(0, 0, innerWidth, innerHeight);
  })(t0);
}
const COLS = ["#f59e0b", "#ef4444", "#10b981", "#3b82f6", "#fbbf24", "#a855f7", "#ec4899"];
const pickc = () => COLS[Math.floor(Math.random() * COLS.length)];
function streamers() {          // ribbons thrown up from both bottom corners
  const bits = [];
  [[0, 1], [innerWidth, -1]].forEach(([x, dir]) => {
    for (let i = 0; i < 34; i++) bits.push({ x, y: innerHeight, vx: dir * (4 + Math.random() * 9), vy: -(13 + Math.random() * 12), g: 0.5, drag: 0.985,
      s: 26 + Math.random() * 26, r: Math.random() * 6.3, vr: (Math.random() - 0.5) * 0.12, w: Math.random() * 6, col: pickc(), ribbon: true });
  });
  burst(bits, 1500);
}
function confetti() {           // paper from the top, with ribbons among it
  const bits = Array.from({ length: 170 }, (_, i) => ({ x: Math.random() * innerWidth, y: -20 - Math.random() * innerHeight * 0.5, vx: (Math.random() - 0.5) * 3,
    vy: 2 + Math.random() * 3, g: 0.06, drag: 0.995, s: i % 6 === 0 ? 30 : 6 + Math.random() * 7, r: Math.random() * 6.3, vr: (Math.random() - 0.5) * 0.3,
    w: Math.random() * 6, col: pickc(), ribbon: i % 6 === 0 }));
  burst(bits, 3200);
}
</script>
</body></html>
"""


def page(manifest, img_base, store="", set_name="roofs1", examples=None, examples_base=""):
    """`examples`: [{"verdict", "img", "caption"}], roofs the owner has rated
    himself, shown behind "See examples of ratings"; `examples_base` their URL folder."""
    items = [{k: r[k] for k in ("key", "id", "kind", "place", "lon", "lat")} for r in manifest]
    return (PAGE.replace("__ITEMS__", json.dumps(items, separators=(",", ":")).replace("<", "\\u003c"))
            .replace("__VERDICTS__", json.dumps(VERDICTS))
            .replace("__ROUND__", str(ROUND))
            .replace("__PHRASES__", json.dumps(PHRASES))
            .replace("__EXAMPLES__", json.dumps(examples or [], separators=(",", ":")).replace("<", "\\u003c"))
            .replace("__EX_BASE__", examples_base)
            .replace("__IMG_BASE__", img_base)
            .replace("__STORE__", store)
            .replace("__SET__", set_name))


def tally(docs):
    """{roof key: {"perfect": n, "good": n, "minor": n, "wrong": n, "comments": [...], "points": [...]}}.

    A doc is one stored answer ({"key", "verdict", "comment", "points", ...})
    or a reader's whole saved state ({"who", "answers": {key: {...}}}).
    """
    out = {}
    for d in docs:
        rows = [dict(a, key=k) for k, a in d["answers"].items()] if "answers" in d else [d]
        for a in rows:
            v = OLD_VERDICTS.get(a.get("verdict"), a.get("verdict"))
            if v not in VERDICT_KEYS:
                continue
            t = out.setdefault(a["key"], dict({"id": a.get("id"), "comments": [], "points": []}, **{k: 0 for k in VERDICT_KEYS}))
            t[v] += 1
            if (a.get("comment") or "").strip():
                t["comments"].append(a["comment"].strip())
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
    p.add_argument("--examples", help="JSON list of {verdict, img, caption}: roofs the owner rated, for the examples sheet")
    p.add_argument("--examples-base", default="", help="URL folder of the example pictures, ending in /")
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
        ex = json.loads(Path(a.examples).read_text()) if a.examples else None
        Path(a.out).write_text(page(rows, a.img_base, a.store, a.set, ex, a.examples_base))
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
        for k, v in sorted(res.items(), key=lambda kv: -(kv[1]["wrong"] * 3 + kv[1]["minor"] * 2 + kv[1]["good"])):
            print(f"{k} #{v['id']}: near perfect {v['perfect']}, good(ish) {v['good']}, small faults {v['minor']}, wrong {v['wrong']}, pins {len(v['points'])}")
            for c in v["comments"]:
                print(f"    \u201c{c[:200]}\u201d")
            for q in v["points"]:
                if (q.get("text") or "").strip():
                    print(f"    at {q.get('x', 0):.2f}, {q.get('y', 0):.2f}: \u201c{q['text'].strip()[:200]}\u201d")
    return 0


if __name__ == "__main__":
    sys.exit(main())
