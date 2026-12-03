#!/usr/bin/env python3
"""Decode a blind review's answers against its answer key.

tools/review_page.py shows each roof as two drawings with the versions
hidden and shuffled, and writes answer_key.json beside the page. A reviewer
presses "Copy my answers" and pastes the text. This turns those A/B picks
back into version names, so the tally is never decoded by hand.

    tools/score_review.py answer_key.json answers.txt
    tools/score_review.py answer_key.json answers.txt --json > verdict.json
    pbpaste | tools/score_review.py answer_key.json -

answers.txt is the pasted text ("Review answers (<store>): {...}") or the
bare JSON object, keyed by the page's roof key (r01, r02, ...). Each answer
holds a "choice" (overall pick), or "aspects" (one pick per aspect with
--aspects), or for a single drawing a "rating" per aspect (right, minor,
wrong, unsure), plus optional "score", "faults", "points" (spots marked on
a drawing, as fractions of its width and height) and "note".

Reported per aspect (or overall): how many roofs each version won, "same"
and "unsure". Where the key holds the agent's own call ("mine", recorded
before the reviewer judged), the agreement with the reviewer is reported
too: the agent's eye on a render is not a measurement, and this number is
how far it can be trusted (AGENTS.md, operating rules).
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

NEUTRAL = ("same", "unsure")


def parse_answers(text):
    """The answers object from pasted text or bare JSON."""
    m = re.search(r"\{.*\}", text, re.S)
    if not m:
        raise SystemExit("no answers found: paste the text from 'Copy my answers'")
    return json.loads(m.group(0))


def decode(pick, entry):
    """A page-side pick ('a'/'b'/'same'/'unsure') as a version name."""
    if pick in ("a", "b"):
        return entry.get(pick, pick)
    return pick


def score(key, answers):
    rows, tallies = [], {}
    agree = Counter()
    scores = {}
    faults = {}
    ratings, point_kinds = {}, Counter()
    for entry in key:
        v = answers.get(entry["key"])
        if not v:
            continue
        row = {"key": entry["key"], "id": entry["id"]}
        picks = dict(v.get("aspects") or {})
        if v.get("choice"):
            picks["overall"] = v["choice"]
        for aspect, pick in picks.items():
            name = decode(pick, entry)
            row[aspect] = name
            tallies.setdefault(aspect, Counter())[name] += 1
            mine = entry.get("mine")
            if mine and name != "unsure":
                agree[(aspect, name == mine)] += 1
        for side, n in (v.get("score") or {}).items():
            scores.setdefault(entry.get(side, side), []).append(n)
        for side, tags in (v.get("faults") or {}).items():
            faults.setdefault(entry.get(side, side), Counter()).update(tags)
        # one drawing: each aspect rated right / minor / wrong / unsure
        for aspect, r in (v.get("rating") or {}).items():
            row["rating_" + aspect] = r
            ratings.setdefault(aspect, Counter())[r] += 1
        pts = [{"side": entry.get(side, side), **pt} for side, ps in (v.get("points") or {}).items() for pt in ps]
        if pts:
            row["points"] = pts
            point_kinds.update(pt.get("kind", "other") for pt in pts)
        if v.get("note"):
            row["note"] = v["note"]
        if entry.get("mine"):
            row["mine"] = entry["mine"]
        rows.append(row)
    agreement = {a: {"agreed": agree[(a, True)], "of": agree[(a, True)] + agree[(a, False)]}
                 for a in tallies if agree[(a, True)] + agree[(a, False)]}
    return {
        "roofs_answered": len(rows),
        "roofs_in_key": len(key),
        "tally": {a: dict(c.most_common()) for a, c in tallies.items()},
        "mean_score": {s: round(sum(v) / len(v), 2) for s, v in scores.items()},
        "faults": {s: dict(c.most_common()) for s, c in faults.items()},
        "ratings": {a: dict(c.most_common()) for a, c in ratings.items()},
        "point_kinds": dict(point_kinds.most_common()),
        "agent_agreement": agreement,
        "picks": rows,
    }


def report(r):
    print(f"{r['roofs_answered']} of {r['roofs_in_key']} roofs answered\n")
    for aspect, t in r["tally"].items():
        parts = ", ".join(f"{k} {n}" for k, n in t.items())
        line = f"  {aspect:<13} {parts}"
        ag = r["agent_agreement"].get(aspect)
        if ag:
            line += f"   (agent's call agreed on {ag['agreed']} of {ag['of']})"
        print(line)
    for aspect, t in r.get("ratings", {}).items():
        print(f"  {aspect:<13} " + ", ".join(f"{k} {n}" for k, n in t.items()))
    if r.get("point_kinds"):
        print("\npoints marked: " + ", ".join(f"{k} {n}" for k, n in r["point_kinds"].items()))
        for p in r["picks"]:
            for pt in p.get("points", []):
                print(f"  {p['id']} at ({pt['x']}, {pt['y']}): {pt.get('kind')}" + (f" - {pt['text']}" if pt.get("text") else ""))
    if r["mean_score"]:
        print("\nmean score out of 10: " + ", ".join(f"{k} {v}" for k, v in r["mean_score"].items()))
    for s, c in r["faults"].items():
        print(f"faults on {s}: " + ", ".join(f"{k} {n}" for k, n in c.items()))
    notes = [p for p in r["picks"] if p.get("note")]
    if notes:
        print("\nnotes (sides decoded; the note's own 'A'/'B' are the page's sides):")
        for p in notes:
            print(f"  {p['id']}: {p['note']}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("key", help="answer_key.json written by tools/review_page.py")
    ap.add_argument("answers", help="pasted answers text or JSON file, or - for stdin")
    ap.add_argument("--json", action="store_true", help="print the decoded result as JSON")
    a = ap.parse_args()
    key = json.loads(Path(a.key).read_text())
    text = sys.stdin.read() if a.answers == "-" else Path(a.answers).read_text()
    r = score(key, parse_answers(text))
    if a.json:
        print(json.dumps(r, indent=1))
    else:
        report(r)


if __name__ == "__main__":
    main()
