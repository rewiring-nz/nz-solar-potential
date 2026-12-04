"""tools/reports_to_issues.py turns a map report into a safe public issue:
the sender's words are fenced and cannot ping anyone or link issues, the kind
label is one of the known ones, and the body's first line is the comment the
map's Reported issues view reads back (methodology.js reportMeta)."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import reports_to_issues as r  # noqa: E402

LINK = "https://rewiring-nz.github.io/nz-solar-potential/rooftop-solar.html?lat=-45.03&lng=168.66&z=18.0&b=5371147"


def t_layout_report():
    title, body, labels = r.build_issue({
        "v": 1, "kind": "layout", "note": "BAD LAYOUT on building 5371147: panels on the shady side",
        "context": "FLAGGED LAYOUT building 5371147 | view ...", "building": 5371147,
        "address": "25 Stanley Street", "link": LINK, "at": "2026-12-04T06:00:00Z"})
    assert labels == ["reported", "report: wrong layout"], labels
    assert title.startswith("BAD LAYOUT on building 5371147"), title
    meta = json.loads(re.match(r"<!-- report (\{.*?\}) -->", body).group(1))
    assert meta == {"kind": "layout", "building": 5371147, "address": "25 Stanley Street", "link": LINK}, meta
    assert f"[open this view]({LINK})" in body


def t_hostile_text_is_defused():
    title, body, _ = r.build_issue({
        "kind": "note", "note": "hey @octocat see #12 ```\n![x](https://evil.example/t.png)\n```",
        "context": "``` @someone"})
    assert "@octocat" not in body and "@octocat" not in title
    assert "#12" not in body and "#12" not in title
    # one opening and one closing fence for the note, two for the context
    assert body.count("```") == 4, body
    fenced = re.search(r"```text\n(.*?)\n```", body, re.S).group(1)
    assert "evil.example" in fenced    # kept, but inside the fence where nothing renders


def t_bad_link_dropped_and_unknown_kind():
    _, body, labels = r.build_issue({"kind": "spam", "note": "x", "link": "https://evil.example/"})
    assert labels == ["reported", "report: note"]
    assert "evil.example" not in body
    assert json.loads(re.match(r"<!-- report (\{.*?\}) -->", body).group(1))["link"] is None


def t_rejects():
    for bad in [{"note": "   "}, [], "x", {"kind": "note"}]:
        try:
            r.build_issue(bad)
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad!r}")


def t_long_title_clipped():
    title, _, _ = r.build_issue({"note": "word " * 100})
    assert len(title) <= r.TITLE_CHARS and title.endswith("…"), title


def t_page_posts_to_the_scripts_prefix():
    page = (ROOT / "rooftop-solar.html").read_text(encoding="utf-8")
    assert "reports/new/" in page and r.NEW == "reports/new/"
    assert r.STORE.split("/")[-1] in page
    assert "jotform" not in page.lower()


TESTS = [(n, f) for n, f in sorted(globals().items()) if n.startswith("t_")]

if __name__ == "__main__":
    for name, fn in TESTS:
        fn()
        print(f"ok  {name}")
