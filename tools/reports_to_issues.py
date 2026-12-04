#!/usr/bin/env python3
"""File the map's reports as GitHub issues.

The map's report buttons (Report an issue, Report a wrong layout and its
reasons, Edit panels > Send; `sendReport` in rooftop-solar.html) each add one
JSON file under reports/new/ in the write-only bucket STORE: anyone may add a
file, nobody outside the project may read, list, replace or delete one. This
script, run every 10 minutes by .github/workflows/reports-to-issues.yml, opens
one issue per new file and then moves the file to reports/filed/. A file that
is not a report (bad JSON, empty note, too big) goes to reports/rejected/.

Every issue carries the label "reported" and one kind label (KIND_LABEL). The
first line of its body is a comment the map reads back for How the map is
made > Reported issues (methodology.js `reportMeta`):
    <!-- report {"kind": ..., "building": ..., "address": ..., "link": ...} -->

What a stranger typed is public once filed, so it is quoted inside a code
fence (no links, images or markup render) and @mentions and #references are
broken, so a report cannot notify anyone or link itself to another issue.
At most MAX_PER_RUN files are filed a run; the rest wait for the next run, so
a flood of junk costs at most that many issues every 10 minutes.

    python tools/reports_to_issues.py            # file what is waiting
    python tools/reports_to_issues.py --dry-run  # print the issues, change nothing

Needs gcloud with read and move rights on the bucket, and gh with GH_TOKEN
able to create issues on the repo.
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

STORE = "gs://solar-potential-map-answers"
NEW, FILED, REJECTED = "reports/new/", "reports/filed/", "reports/rejected/"
MAX_PER_RUN = 25
MAX_BYTES = 16_000          # the page caps a note at 4,000 and context at 8,000 characters
TITLE_CHARS = 80
LABELS = {"reported": ("d93f0b", "Sent from the map's report buttons")}
KIND_LABEL = {
    "note": ("report: note", "c5def5", "Report an issue box on the map"),
    "layout": ("report: wrong layout", "fbca04", "Report a wrong layout on a roof card"),
    "edit": ("report: panel edit", "0e8a16", "Panel correction sent from Edit panels"),
}
MAP_HOST = "https://rewiring-nz.github.io/"


def defuse(text):
    """Break @mentions and #123 references, and any run of backticks that
    could close the fence the text is quoted in."""
    text = re.sub(r"@(?=\w)", "@​", text)
    text = re.sub(r"#(?=\d)", "#​", text)
    return re.sub(r"`{3,}", lambda m: "'" * len(m.group()), text)


def one_line(text):
    return re.sub(r"\s+", " ", text).strip()


def build_issue(report):
    """(title, body, labels) for one report dict, or raise ValueError."""
    if not isinstance(report, dict):
        raise ValueError("not an object")
    kind = report.get("kind") if report.get("kind") in KIND_LABEL else "note"
    note = str(report.get("note") or "").strip()
    if not note:
        raise ValueError("empty note")
    context = str(report.get("context") or "").strip()
    building = report.get("building")
    building = int(building) if isinstance(building, (int, float)) and building > 0 else None
    address = one_line(str(report.get("address") or ""))[:120] or None
    link = str(report.get("link") or "")
    link = link if link.startswith(MAP_HOST) and len(link) < 600 and not re.search(r"\s", link) else None
    at = str(report.get("at") or "")[:30]

    words = one_line(defuse(note))
    title = words if len(words) <= TITLE_CHARS else words[:TITLE_CHARS - 1].rstrip() + "…"
    meta = {"kind": kind, "building": building, "address": address, "link": link}
    rows = [f"**Kind:** {KIND_LABEL[kind][0].split(': ')[1]}"]
    if building:
        rows.append(f"**Building:** {building}" + (f" ({defuse(address)})" if address else ""))
    if link:
        rows.append(f"**On the map:** [open this view]({link})")
    if at:
        rows.append(f"**Sent:** {defuse(at)}")
    body = (
        f"<!-- report {json.dumps(meta)} -->\n"
        "Sent from the map's report button. The words below are the sender's, unedited.\n\n"
        "```text\n" + defuse(note) + "\n```\n\n"
        + "  \n".join(rows) + "\n\n"
        + ("<details><summary>Map context</summary>\n\n```text\n" + defuse(context) + "\n```\n</details>\n"
           if context else "")
    )
    return title, body, ["reported", KIND_LABEL[kind][0]]


def run(args, **kw):
    try:
        return subprocess.run(args, check=True, text=True, capture_output=True, **kw).stdout
    except subprocess.CalledProcessError as e:
        if "matched no objects" not in (e.stderr or ""):
            print(f"{' '.join(args[:3])} failed: {(e.stderr or '').strip()}", file=sys.stderr)
        raise


def list_new():
    try:
        out = run(["gcloud", "storage", "ls", f"{STORE}/{NEW}"])
    except subprocess.CalledProcessError as e:
        if "matched no objects" in (e.stderr or "") or "One or more URLs matched no objects" in (e.stderr or ""):
            return []
        raise
    return sorted(u for u in out.split() if u.endswith(".json"))


def move(url, to_prefix):
    run(["gcloud", "storage", "mv", url, url.replace(f"/{NEW}", f"/{to_prefix}", 1)])


def ensure_labels():
    have = set(run(["gh", "label", "list", "--limit", "200", "--json", "name", "--jq", ".[].name"]).split("\n"))
    wanted = [(n, c, d) for n, (c, d) in LABELS.items()] + list(KIND_LABEL.values())
    for name, color, desc in wanted:
        if name not in have:
            run(["gh", "label", "create", name, "--color", color, "--description", desc])


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true", help="print the issues; file and move nothing")
    a = ap.parse_args()

    urls = list_new()
    print(f"{len(urls)} new report(s); filing up to {MAX_PER_RUN}")
    if not urls:
        return 0
    if not a.dry_run:
        ensure_labels()
    filed = rejected = 0
    for url in urls[:MAX_PER_RUN]:
        raw = run(["gcloud", "storage", "cat", url])
        try:
            if len(raw.encode()) > MAX_BYTES:
                raise ValueError(f"{len(raw.encode())} bytes")
            title, body, labels = build_issue(json.loads(raw))
        except (ValueError, TypeError) as e:
            print(f"reject {url}: {e}")
            if not a.dry_run:
                move(url, REJECTED)
            rejected += 1
            continue
        if a.dry_run:
            print(f"--- {url}\n{title}\n{labels}\n{body}")
            continue
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write(body)
        issue = run(["gh", "issue", "create", "--title", title, "--body-file", f.name,
                     *sum((["--label", l] for l in labels), [])]).strip()
        Path(f.name).unlink()
        # Moved straight after filing: a failure between the two files the
        # report again next run, which is better than losing it.
        move(url, FILED)
        print(f"filed {url} -> {issue}")
        filed += 1
    print(f"filed {filed}, rejected {rejected}, waiting {max(0, len(urls) - MAX_PER_RUN)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
