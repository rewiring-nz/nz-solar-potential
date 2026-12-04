#!/usr/bin/env python3
"""Watchdog: scheduled jobs that did not run or failed, stale data, a stale site.

GitHub drops or delays scheduled runs without telling anyone. On 4 Dec 2026
the monthly wholesale refresh was 12 hours overdue with no run at all, the
10-minute reports job had run on its schedule zero times in its first three
hours, and the wholesale page's prices were a month old. This reads every
workflow's cron schedule from .github/workflows, asks GitHub when each last
ran, and reports:

  - overdue:  no run (any trigger) since the schedule's last due time, once a
              grace allowance for GitHub's own delays has passed;
  - failing:  the newest finished run of a scheduled workflow failed;
  - stale data: published files older than their limit (DATA_LIMITS);
  - stale site: the live site's commit far behind main's newest.

    python tools/schedule_watchdog.py [--report FILE]

Reads GITHUB_TOKEN (or GH_TOKEN, or `gh auth token`). Exit 1 when anything is
reported, 0 when all is well.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPO = os.environ.get("GITHUB_REPOSITORY", "rewiring-nz/nz-solar-potential")
SITE = "https://rewiring-nz.github.io/nz-solar-potential/"
UTC = dt.timezone.utc

# GitHub starts scheduled runs late under load: the regional prices job ran
# 4 h 24 min after its time on 11 Nov 2026. A run is overdue only past this.
GRACE_FREQUENT = dt.timedelta(hours=2)    # schedules that fire hourly or more often
GRACE_PERIODIC = dt.timedelta(hours=8)    # daily, monthly
# Published data and how old its newest day may be. wholesale_prices.json is
# refreshed on the 3rd of each month with the days to the 2nd, so 45 days
# allows one missed month.
DATA_LIMITS = [
    ("wholesale_prices.json", "newest wholesale price day", 45),
]
SITE_LAG = dt.timedelta(hours=6)          # live site's commit behind main's newest
# The monitors fail on purpose when they find something, and each keeps its
# own issue for that; the watchdog checks only that they run.
MONITORS = {"watchdog.yml", "live-site-checks.yml"}


# ---- cron ----------------------------------------------------------------
def _field(spec: str, lo: int, hi: int) -> set[int]:
    values: set[int] = set()
    for part in spec.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/")
            step = int(s)
        if part == "*":
            a, b = lo, hi
        elif "-" in part:
            a, b = (int(x) for x in part.split("-"))
        else:
            a = b = int(part)
            if step > 1:
                b = hi
        values.update(range(a, b + 1, step))
    return values


def parse_cron(expr: str) -> tuple:
    minute, hour, dom, month, dow = expr.split()
    return (_field(minute, 0, 59), _field(hour, 0, 23), _field(dom, 1, 31), _field(month, 1, 12),
            {d % 7 for d in _field(dow, 0, 7)}, dom != "*", dow != "*")


def matches(cron: tuple, t: dt.datetime) -> bool:
    minutes, hours, doms, months, dows, dom_set, dow_set = cron
    if t.minute not in minutes or t.hour not in hours or t.month not in months:
        return False
    in_dom, in_dow = t.day in doms, (t.isoweekday() % 7) in dows
    # cron: when both day fields are restricted, either may match
    return (in_dom or in_dow) if (dom_set and dow_set) else (in_dom and in_dow)


def previous_fire(expr: str, before: dt.datetime) -> dt.datetime | None:
    """The last time at or before `before` (UTC) the cron fires; None if not within 62 days."""
    cron = parse_cron(expr)
    t = before.astimezone(UTC).replace(second=0, microsecond=0)
    for _ in range(62 * 24 * 60):
        if matches(cron, t):
            return t
        t -= dt.timedelta(minutes=1)
    return None


def grace_for(expr: str) -> dt.timedelta:
    cron = parse_cron(expr)
    return GRACE_FREQUENT if len(cron[1]) == 24 else GRACE_PERIODIC


# ---- the rules -------------------------------------------------------------
def overdue(expr: str, now: dt.datetime, workflow_created: dt.datetime,
            run_times: list[dt.datetime]) -> dt.datetime | None:
    """The due time a workflow missed, or None. Any run (scheduled or manual)
    since the due time counts; a due time before the workflow existed does not."""
    due = previous_fire(expr, now - grace_for(expr))
    if due is None or due < workflow_created:
        return None
    return None if any(t >= due for t in run_times) else due


def schedules(root: Path = ROOT) -> list[dict]:
    found = []
    for path in sorted((root / ".github" / "workflows").glob("*.y*ml")):
        text = path.read_text(encoding="utf-8")
        name = re.search(r"^name:\s*(.+)$", text, re.M)
        for expr in re.findall(r"""^\s*-\s*cron:\s*["']([^"']+)["']""", text, re.M):
            found.append({"file": path.name, "name": name.group(1).strip().strip('"') if name else path.name,
                          "cron": expr})
    return found


# ---- GitHub and the site ---------------------------------------------------
def _token() -> str:
    for key in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(key):
            return os.environ[key]
    return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, check=True).stdout.strip()


def _get(url: str, token: str | None = None):
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                               "User-Agent": "schedule-watchdog",
                                               **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def _time(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def newest_day(data: dict) -> str | None:
    """The newest ISO day anywhere in a {nodes: {...: [[day, ...], ...]}} file."""
    best = None
    def walk(o):
        nonlocal best
        if isinstance(o, list) and o and isinstance(o[0], list) and o[0] and isinstance(o[0][0], str) \
                and re.fullmatch(r"\d{4}-\d\d-\d\d", o[0][0]):
            best = max(best or "", o[-1][0])
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
    walk(data)
    return best


def check(now: dt.datetime | None = None) -> list[str]:
    now = now or dt.datetime.now(UTC)
    token = _token()
    api = f"https://api.github.com/repos/{REPO}"
    problems = []
    for s in schedules():
        try:
            info = _get(f"{api}/actions/workflows/{s['file']}", token)
            runs = _get(f"{api}/actions/workflows/{s['file']}/runs?per_page=50", token)["workflow_runs"]
        except urllib.error.HTTPError as exc:
            if exc.code == 404:   # on this branch only: GitHub registers it when it reaches main
                print(f"skipped {s['file']}: not on GitHub's default branch yet")
                continue
            problems.append(f"**{s['name']}**: GitHub's run list could not be read ({exc}).")
            continue
        missed = overdue(s["cron"], now, _time(info["created_at"]), [_time(r["created_at"]) for r in runs])
        if missed:
            problems.append(f"**{s['name']}** (`{s['file']}`, `{s['cron']}`) was due "
                            f"{missed:%d %b %H:%M} UTC and has not run since.")
        # a pull request's run checks code that is not live yet, so it says
        # nothing about the job: only scheduled, manual and triggered runs count
        done = [r for r in runs if r["status"] == "completed" and r["event"] != "pull_request"
                and r["conclusion"] not in ("skipped", "cancelled")]
        if done and done[0]["conclusion"] != "success" and s["file"] not in MONITORS:
            problems.append(f"**{s['name']}**: its newest run ({_time(done[0]['created_at']):%d %b %H:%M} UTC, "
                            f"{done[0]['event']}) ended `{done[0]['conclusion']}`: {done[0]['html_url']}")
    for file, what, days in DATA_LIMITS:
        try:
            day = newest_day(_get(f"{SITE}{file}?watchdog={int(now.timestamp())}"))
        except Exception as exc:   # noqa: BLE001 - any failure to read it is the finding
            problems.append(f"`{file}` could not be read from the live site: {exc}")
            continue
        age = (now.date() - dt.date.fromisoformat(day)).days if day else None
        if age is None or age > days:
            problems.append(f"`{file}`: {what} is {day or 'missing'}"
                            f"{f', {age} days old' if age is not None else ''} (limit {days}).")
    try:
        live = _get(f"{SITE}site_version.json?watchdog={int(now.timestamp())}")
        head = _get(f"{api}/commits/main", token)
        head_time = _time(head["commit"]["committer"]["date"])
        if live.get("commit") != head["sha"] and now - head_time > SITE_LAG \
                and head_time - _time(live["committed"]) > SITE_LAG:
            problems.append(f"The live site is on {live['commit'][:8]} ({live['committed']}); main's newest "
                            f"commit {head['sha'][:8]} ({head_time:%d %b %H:%M} UTC) has not been published.")
    except Exception as exc:   # noqa: BLE001
        problems.append(f"Could not compare the live site with main: {exc}")
    return problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--report", type=Path)
    a = ap.parse_args()
    problems = check()
    report = ("Watchdog: scheduled jobs, data and the live site.\n\n" +
              ("\n".join(f"- {p}" for p in problems) if problems else "All scheduled jobs ran and the data is fresh."))
    print(report)
    if a.report:
        a.report.write_text(report + "\n", encoding="utf-8")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
