#!/usr/bin/env bash
# One open GitHub issue per failing monitor, so a failure is seen instead of
# sitting in a workflow log nobody opens.
#   tools/ci_issue.sh LABEL "TITLE" REPORT_FILE fail|pass RUN_URL
# fail: comment on the open issue with LABEL, or open one with the report.
# pass: close the open issue with LABEL, saying which run passed.
# Needs GH_TOKEN with issues: write (the workflow's GITHUB_TOKEN).
set -euo pipefail
label="$1" title="$2" report="$3" state="$4" run_url="$5"
open=$(gh issue list --state open --label "$label" --limit 1 --json number --jq '.[0].number // empty')
if [ "$state" = fail ]; then
  gh label create "$label" --color d73a4a --description "Opened by a monitoring workflow" >/dev/null 2>&1 || true
  body=$(printf '%s\n\nRun: %s\n' "$(cat "$report")" "$run_url")
  if [ -n "$open" ]; then
    gh issue comment "$open" --body "$body"
  else
    gh issue create --title "$title" --label "$label" --body "$body"
  fi
elif [ -n "$open" ]; then
  gh issue close "$open" --comment "Passing again: $run_url"
fi
