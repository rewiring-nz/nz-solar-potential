#!/bin/bash
# Build on the VM, gate it against the live site, and publish -- from anywhere gcloud runs.
#
#   tools/remote_build.sh --regions "glenorchy kinloch"            # build + gate, no publish
#   tools/remote_build.sh --regions "glenorchy kinloch" --publish  # ...and publish if the gate passes
#   tools/remote_build.sh --fetch --regions "newtown" --publish    # fetch LiDAR/photos first
#   tools/remote_build.sh --publish --reviewed "why"               # override reviewable gate flags
#   tools/remote_build.sh --yield-only --publish                   # the sun changed, not the roofs
#   tools/remote_build.sh --regions queenstown-lakes-district/queenstown/sunshine-bay --fetch --preview-user alice
#   tools/remote_build.sh --regions newtown --paid-referee       # approve the paid referee
#   tools/remote_build.sh --regions newtown --interactive         # ask at a failed district gate
#
# GATE: a failed gate never blocks a build-only run; --interactive stops and
# asks instead. Isolated developer selections do not run the live gate.
# Production --publish needs a passing gate or --reviewed "why" for reviewable flags.
# Missing published regions or a gate that could not run block production.
# The script prints
# GATE_RESULT=pass|flagged|not-run for callers (tools/pipeline.py).
#
# PAID STEP: the build's demolished stage can ask a paid vision referee
# (src/build_plan.py). This script asks at the start, before the VM starts;
# the answer defaults to no, and a run with no terminal declines unless
# --paid-referee (the explicit approval the GitHub workflow passes) is given.
#
# No --regions: an incremental build of every region (stale ones only).
#
# This is what the build-and-publish GitHub Action runs, and it works the same
# from a laptop. Everything is computed on the VM: it pulls the pushed code
# (tools/sync_vm.sh), builds (src/run_district_build.sh), gates against the
# live site (tools/predeploy_check.py) and publishes the served set to a new
# gs://solar-potential-map-tiles/v<N>/ itself (tools/publish_served.py). This
# machine then switches site-config.js to it and pushes that one-line change.
#
# The VM is started if it is stopped, and stopped again at the end if this
# script started it (--keep-running to leave it up). A cut-off build resumes:
# run the same command again.
#
# Needs: gcloud signed in as someone who can start the VM and tunnel to it
# (the team's Google Group can), and push access to the repo for --publish.
set -u
cd "$(dirname "$0")/.."
if ! DEFAULTS=$(python3 -c '
import config
values = config.CLOUD_SHARED_BUILD
print("\t".join(values[key] for key in ("project", "vm", "zone", "ssh_user")))
'); then
  echo "ERROR: could not read shared cloud defaults from config.py."
  exit 1
fi
IFS=$'\t' read -r DEFAULT_PROJECT DEFAULT_VM DEFAULT_ZONE DEFAULT_VM_USER <<< "$DEFAULTS"
VM="${CLOUD_VM:-$DEFAULT_VM}"
ZONE="${CLOUD_ZONE:-$DEFAULT_ZONE}"
PROJECT="${CLOUD_PROJECT:-$DEFAULT_PROJECT}"
# The checkout lives in j's home; name the user so a runner or a teammate
# lands in the same place.
TARGET="${VM_USER:-$DEFAULT_VM_USER}@$VM"
SSH() {
  local output rc
  if output=$(gcloud compute ssh --tunnel-through-iap "$TARGET" --project="$PROJECT" --zone="$ZONE" \
    --ssh-flag="-o ConnectTimeout=60" --command "$1" </dev/null 2>&1); then
    printf '%s\n' "$output" \
      | grep -v "^Warning\|^WARNING\|NumPy\|please see\|^Updating\|^Existing\|^$" || true
  else
    rc=$?
    printf '%s\n' "$output" \
      | grep -v "^Warning\|^WARNING\|NumPy\|please see\|^Updating\|^Existing\|^$" >&2 || true
    return "$rc"
  fi
}

if ! command -v gcloud >/dev/null 2>&1; then
  echo "ERROR: gcloud is not installed or not on PATH. Install the Google Cloud CLI, run 'gcloud auth login', then retry."
  exit 1
fi

REGIONS=""; FETCH=0; PUBLISH=0; REVIEWED=""; KEEP=0; MODE=""; REF=main; PREVIEW_USER=""; REFEREE=""; INTERACTIVE=0; INCLUDE_IMAGERY=1; SURVEY_OVERRIDES_B64=""; DISABLE_POINTCLOUD=0; CANDIDATE_SELECTION_ID=""; DEVELOPER_HANDOFF=""; DEVELOPER_HANDOFF_SHA256=""; DEVELOPER_UPLOAD=""; DEVELOPER_UPLOAD_SHA256=""; DEVELOPER_REQUEST_ID=""
while [ $# -gt 0 ]; do
  case "$1" in
    --regions)      REGIONS="$2"; shift 2 ;;
    --fetch)        FETCH=1; shift ;;
    --publish)      PUBLISH=1; shift ;;
    --reviewed)     REVIEWED="$2"; shift 2 ;;
    --interactive)  INTERACTIVE=1; shift ;;
    --yield-only)   MODE="--yield-only"; shift ;;
    --force)        MODE="--force"; shift ;;
    --keep-running) KEEP=1; shift ;;
    --ref)          REF="$2"; shift 2 ;;
    --preview-user) PREVIEW_USER="$2"; shift 2 ;;
    --candidate-selection-id) CANDIDATE_SELECTION_ID="$2"; shift 2 ;;
    --developer-request-id) DEVELOPER_REQUEST_ID="$2"; shift 2 ;;
    --paid-referee)    REFEREE=1; shift ;;
    --no-paid-referee) REFEREE=0; shift ;;
    --no-imagery)      INCLUDE_IMAGERY=0; shift ;;
    --survey-overrides-b64) SURVEY_OVERRIDES_B64="$2"; shift 2 ;;
    --developer-handoff) DEVELOPER_HANDOFF="$2"; shift 2 ;;
    --developer-handoff-sha256) DEVELOPER_HANDOFF_SHA256="$2"; shift 2 ;;
    --developer-upload) DEVELOPER_UPLOAD="$2"; shift 2 ;;
    --developer-upload-sha256) DEVELOPER_UPLOAD_SHA256="$2"; shift 2 ;;
    --no-pointcloud)   DISABLE_POINTCLOUD=1; shift ;;
    *) echo "unknown argument: $1"; exit 2 ;;
  esac
done
[ -n "$DEVELOPER_REQUEST_ID" ] && {
  [ -n "$PREVIEW_USER" ] && [ -z "$DEVELOPER_UPLOAD" ] &&
    printf '%s' "$DEVELOPER_REQUEST_ID" | grep -Eq '^[a-f0-9]{32}$' || {
    echo "Developer request ID requires a Developer build and a 32-hex ID"; exit 2;
  }
}
[ $FETCH -eq 1 ] && [ -z "$REGIONS" ] && { echo "--fetch needs --regions"; exit 2; }
[ $PUBLISH -eq 1 ] && [ "$REF" != main ] && { echo "only main is published; drop --publish to test a branch"; exit 2; }
[ $PUBLISH -eq 1 ] && [ -n "$PREVIEW_USER" ] && { echo "developer preview and production publish are separate actions"; exit 2; }
[ -n "$CANDIDATE_SELECTION_ID" ] && [ -z "$PREVIEW_USER" ] && { echo "--candidate-selection-id needs --preview-user"; exit 2; }
[ -n "$CANDIDATE_SELECTION_ID" ] && [ -z "$REGIONS" ] && { echo "--candidate-selection-id needs --regions"; exit 2; }
[ -n "$CANDIDATE_SELECTION_ID" ] && ! printf '%s' "$CANDIDATE_SELECTION_ID" | grep -Eq '^[A-Za-z0-9-]{1,128}$' && {
  echo "--candidate-selection-id must use letters, digits and hyphens"; exit 2;
}
[ -n "$PREVIEW_USER" ] && ! printf '%s' "$PREVIEW_USER" | grep -Eq '^[A-Za-z0-9]([A-Za-z0-9-]{0,37}[A-Za-z0-9])?$' && {
  echo "--preview-user must be a 1-39 character alphanumeric/hyphen alias"; exit 2;
}
[ -n "$PREVIEW_USER" ] && [ "$INTERACTIVE" -eq 1 ] && {
  echo "--interactive requires a live production comparison; isolated developer builds do not run that gate."; exit 2;
}
[ -n "$PREVIEW_USER" ] && [ -n "$MODE" ] && {
  echo "--force and --yield-only are not supported for isolated developer builds."; exit 2;
}
if [ -n "$DEVELOPER_HANDOFF" ] || [ -n "$DEVELOPER_HANDOFF_SHA256" ]; then
  [ -n "$PREVIEW_USER" ] && [ -f "$DEVELOPER_HANDOFF" ] \
    && printf '%s' "$DEVELOPER_HANDOFF_SHA256" | grep -Eq '^[a-f0-9]{64}$' || {
    echo "Developer handoff requires a preview, a file and its SHA-256 digest."; exit 2;
  }
fi
if [ -n "$DEVELOPER_UPLOAD" ] || [ -n "$DEVELOPER_UPLOAD_SHA256" ]; then
  [ -n "$PREVIEW_USER" ] && [ -z "$DEVELOPER_HANDOFF" ] && [ "$PUBLISH" -eq 0 ] \
    && [ -f "$DEVELOPER_UPLOAD" ] \
    && printf '%s' "$DEVELOPER_UPLOAD_SHA256" | grep -Eq '^[a-f0-9]{64}$' || {
    echo "Developer upload requires a preview user, a file and its SHA-256 digest."; exit 2;
  }
fi
case "$REGIONS" in *[!a-z0-9_/\ -]*) echo "region ids are LINZ locality ids <council>/<town>/<suburb> (lower-case letters, digits, - and /) or legacy names (lower-case letters, digits and _)"; exit 2 ;; esac

if [ -n "$PREVIEW_USER" ] && [ -z "$DEVELOPER_UPLOAD" ]; then
  git fetch --quiet origin "$REF" || { echo "Cannot fetch pushed Developer code"; exit 1; }
  revision=$(git rev-parse FETCH_HEAD) || { echo "Cannot pin pushed Developer code"; exit 1; }
  case "$revision" in *[!a-f0-9]*|"") echo "Invalid pushed revision"; exit 1 ;; esac
  git cat-file -e "$revision:tools/developer_queue.py" 2>/dev/null || {
    echo "Pushed Developer revision $revision does not support the queue launcher. Commit and push the queue code before retrying."
    exit 1
  }
  echo "Developer pinned pushed revision: $revision"
fi

# Decide the paid referee here, before any cloud call: the build on the VM runs
# without a terminal and so could only decline.
if [ "$MODE" = "--yield-only" ]; then
  REFEREE=0
elif [ -z "$REFEREE" ]; then
  if [ -n "$REGIONS" ]; then scope=(--regions "$REGIONS")
  else scope=(--region-count "$(python3 -c 'import config; print(len(config.REGIONS))')"); fi
  REFEREE=$(python3 src/build_plan.py confirm-paid "${scope[@]}") || REFEREE=0
fi

STARTED=0
finish() {
  if [ $STARTED -eq 1 ] && [ $KEEP -eq 0 ]; then
    echo "=== stopping the VM ==="
    gcloud compute instances stop $VM --zone $ZONE --project $PROJECT --async -q >/dev/null 2>&1
  fi
}
trap finish EXIT

echo "=== VM ==="
if ! status=$(gcloud compute instances describe "$VM" --zone "$ZONE" --project "$PROJECT" \
  --format="value(status)" 2>&1); then
  echo "ERROR: could not inspect VM $VM in project $PROJECT, zone $ZONE."
  echo "$status"
  echo "Check group membership and Compute Engine access, then retry."
  exit 1
fi
if [ "$status" != RUNNING ]; then
  echo "VM is $status; starting it may incur compute charges."
  # through the monthly hour cap (data/vm_budget.json), never a bare start
  if ! VM="$VM" ZONE="$ZONE" PROJECT="$PROJECT" "$(dirname "$0")/vm_start.sh"; then
    echo "ERROR: VM $VM not started (monthly hour cap, permissions or VM status; see above)."
    exit 1
  fi
  STARTED=1
fi
READY=0
for i in $(seq 1 20); do
  if SSH "echo up" | grep -q up; then
    READY=1
    break
  fi
  echo "IAP/SSH is not ready yet (attempt $i/20); retrying in 15 seconds."
  sleep 15
done
[ "$READY" -eq 1 ] || {
  echo "ERROR: VM did not become reachable through IAP/SSH after 5 minutes."
  echo "Check IAP tunnel and OS Login permissions, then retry."
  exit 1
}
echo "  running"

skip_sync=0
if [ -n "$PREVIEW_USER" ] && [ -z "$DEVELOPER_UPLOAD" ]; then
  current=$(SSH "git -C ~/solar-developer rev-parse HEAD 2>/dev/null")
  [ "$current" = "$revision" ] && skip_sync=1
fi
if [ "$skip_sync" -eq 0 ]; then
  VM_USER="${VM_USER:-j}" SYNC_VM="$VM" SYNC_ZONE="$ZONE" SYNC_PROJECT="$PROJECT" \
    tools/sync_vm.sh --ref "$REF" || exit 1
fi
if [ -n "$PREVIEW_USER" ] && [ -z "$DEVELOPER_UPLOAD" ]; then
  source_revision=$(SSH "git -C ~/solar-map rev-parse HEAD") || exit 1
  [ "$source_revision" = "$revision" ] || {
    echo "VM source revision differs from pinned Developer code; retry after the queue drains and code is synced."
    exit 1
  }
fi

REMOTE_HANDOFF=""
if [ -n "$DEVELOPER_HANDOFF" ] || [ -n "$DEVELOPER_UPLOAD" ]; then
  TRANSFER_FILE="$DEVELOPER_HANDOFF"
  [ -n "$DEVELOPER_UPLOAD" ] && TRANSFER_FILE="$DEVELOPER_UPLOAD"
  REMOTE_HANDOFF="/tmp/solar-developer-handoff-$(python3 -c 'import uuid; print(uuid.uuid4().hex)').json"
  gcloud compute scp --tunnel-through-iap --project="$PROJECT" --zone="$ZONE" \
    "$TRANSFER_FILE" "$TARGET:$REMOTE_HANDOFF" || {
    echo "ERROR: could not transfer the approved Developer source plan."; exit 1;
  }
fi

echo "=== build on the VM ==="
if [ -n "$PREVIEW_USER" ] && [ -z "$DEVELOPER_UPLOAD" ]; then
  [ -n "$DEVELOPER_REQUEST_ID" ] || DEVELOPER_REQUEST_ID=$(python3 -c 'import uuid; print(uuid.uuid4().hex)')
  # The VM owns accepted tasks. Neither a disconnected observer nor its EXIT
  # trap may power off a VM with durable queued work.
  KEEP=1
  cancel_developer() {
    SSH "cd ~/solar-developer && .venv/bin/python tools/developer_queue.py cancel --request-id $DEVELOPER_REQUEST_ID" || {
      echo "Cancellation not confirmed; inspect Developer queue $DEVELOPER_REQUEST_ID on the VM." >&2;
    }
    exit 130
  }
  trap cancel_developer INT TERM
  command="cd ~/solar-map && bash tools/developer_workspace.sh --queue submit --request-id $DEVELOPER_REQUEST_ID --commit $revision --regions \"$REGIONS\" --user \"$PREVIEW_USER\""
  [ -n "$REMOTE_HANDOFF" ] && command="$command --handoff \"$REMOTE_HANDOFF\" --handoff-sha256 \"$DEVELOPER_HANDOFF_SHA256\""
  [ -n "$CANDIDATE_SELECTION_ID" ] && command="$command --selection-id \"$CANDIDATE_SELECTION_ID\""
  [ "$REFEREE" -eq 1 ] && command="$command --paid-referee"
  [ "$INCLUDE_IMAGERY" -eq 0 ] && command="$command --no-imagery"
  SSH "$command" || { echo "Developer submission outcome uncertain; inspect request $DEVELOPER_REQUEST_ID before retrying"; exit 1; }
  [ -n "$REMOTE_HANDOFF" ] && SSH "rm -f -- \"$REMOTE_HANDOFF\""
  offset=0
  while :; do
    if ! output=$(SSH "cd ~/solar-developer && .venv/bin/python tools/developer_queue.py status --request-id $DEVELOPER_REQUEST_ID --offset $offset"); then
      echo "Developer status unavailable; VM work is retained. Retrying."
      sleep 5
      continue
    fi
    printf '%s\n' "$output"
    if printf '%s\n' "$output" | grep -q '^DEVELOPER_SERVICE_UNAVAILABLE='; then
      echo "Developer service stopped; request retained. Recover on the VM before reconnecting."
      exit 1
    fi
    next=$(printf '%s\n' "$output" | sed -n 's/^DEVELOPER_LOG_OFFSET=//p' | tail -1)
    [ -n "$next" ] && offset="$next"
    status=$(printf '%s\n' "$output" | sed -n 's/^DEVELOPER_QUEUE_STATUS=//p' | tail -1)
    case "$status" in
      succeeded) exit 0 ;;
      failed|cancelled|interrupted) echo "Developer selection $status; completed areas retained"; exit 1 ;;
    esac
    sleep 5
  done
fi
steps="cd ~/solar-map && export SOLAR_DEMOLISHED_REFEREE=$REFEREE SOLAR_INCLUDE_IMAGERY=$INCLUDE_IMAGERY"
if [ -n "$SURVEY_OVERRIDES_B64" ]; then
  case "$SURVEY_OVERRIDES_B64" in *[!A-Za-z0-9+/=]*) echo "invalid encoded survey overrides"; exit 2 ;; esac
  steps="$steps SOLAR_SURVEY_OVERRIDES_B64=$SURVEY_OVERRIDES_B64"
fi
if [ "$DISABLE_POINTCLOUD" -eq 1 ]; then
  steps="$steps SOLAR_DISABLE_POINTCLOUD=1"
fi
if [ "$INCLUDE_IMAGERY" -eq 0 ]; then
  steps="$steps SOLAR_DEMOLISHED=0 SOLAR_SELECTED_FACES=0"
fi
REMOTE_LOG=remote_build.log
if [ -n "$DEVELOPER_UPLOAD" ]; then
  REMOTE_LOG="remote_developer_upload.$(python3 -c 'import uuid; print(uuid.uuid4().hex)').log"
  steps="$steps && bash tools/developer_workspace.sh --upload --handoff \"$REMOTE_HANDOFF\" --sha256 \"$DEVELOPER_UPLOAD_SHA256\""
elif [ -n "$PREVIEW_USER" ]; then
  [ -n "$REGIONS" ] || { echo "Developer builds require explicit regions"; exit 2; }
  REMOTE_LOG="remote_developer_build.$(python3 -c 'import uuid; print(uuid.uuid4().hex)').log"
  steps="$steps && bash tools/developer_workspace.sh --regions \"$REGIONS\" --user \"$PREVIEW_USER\""
  [ -n "$REMOTE_HANDOFF" ] && steps="$steps --handoff \"$REMOTE_HANDOFF\" --handoff-sha256 \"$DEVELOPER_HANDOFF_SHA256\""
  [ -n "$CANDIDATE_SELECTION_ID" ] && steps="$steps --selection-id \"$CANDIDATE_SELECTION_ID\""
  [ "$REFEREE" -eq 1 ] && steps="$steps --paid-referee"
  [ "$INCLUDE_IMAGERY" -eq 0 ] && steps="$steps --no-imagery"
else
  [ $FETCH -eq 1 ] && steps="$steps && .venv/bin/python src/fetch_regions.py $REGIONS"
  steps="$steps && bash src/run_district_build.sh $MODE${REGIONS:+ --regions \"$REGIONS\"}"
fi
cleanup=""
[ -n "$REMOTE_HANDOFF" ] && cleanup="; rm -f -- \"$REMOTE_HANDOFF\""
SSH "rm -f ~/$REMOTE_LOG; nohup bash -c '($steps) >> ~/$REMOTE_LOG 2>&1; rc=\$?$cleanup; echo REMOTE_BUILD_RC=\$rc >> ~/$REMOTE_LOG' >/dev/null 2>&1 &"
echo "  started: $steps"
seen=0
while :; do
  sleep 120
  s=$(gcloud compute instances describe $VM --zone $ZONE --project $PROJECT --format="value(status)")
  # An empty status is a failed describe call, not a stopped VM: exiting here
  # would run the EXIT trap and stop a healthy build.
  [ -z "$s" ] && { echo "  (could not read VM status; retrying)"; continue; }
  [ "$s" = RUNNING ] || { echo "VM is $s -- preempted or stopped mid-build; run the same command again to resume"; exit 1; }
  n=$(SSH "wc -l < ~/$REMOTE_LOG" | tr -dc 0-9); n=${n:-0}
  if [ "$n" -gt "$seen" ]; then SSH "sed -n '$((seen+1)),${n}p' ~/$REMOTE_LOG" | cut -c1-220; seen=$n; fi
  SSH "grep -q '^REMOTE_BUILD_RC=' ~/$REMOTE_LOG && echo done" | grep -q done && break
done
n=$(SSH "wc -l < ~/$REMOTE_LOG" | tr -dc 0-9); n=${n:-0}
if [ "$n" -gt "$seen" ]; then SSH "sed -n '$((seen+1)),${n}p' ~/$REMOTE_LOG" | cut -c1-220; fi
rc=$(SSH "grep '^REMOTE_BUILD_RC=' ~/$REMOTE_LOG | tail -1 | cut -d= -f2" | tr -dc 0-9)
[ "${rc:-1}" = 0 ] || { echo "BUILD FAILED (rc=$rc) -- nothing published"; exit 1; }
if [ -n "$DEVELOPER_UPLOAD" ]; then
  marker=$(SSH "grep -q '^DEV_STAGE_RESULT_END=' ~/$REMOTE_LOG && echo verified")
  [ "$marker" = verified ] || { echo "UPLOAD FAILED -- missing verified submission result"; exit 1; }
  exit 0
fi
if [ -n "$PREVIEW_USER" ]; then
  gate_marker=$(SSH "grep -q '^GATE_RESULT=not-run$' ~/$REMOTE_LOG && echo verified")
  [ "$gate_marker" = verified ] || { echo "PREVIEW FAILED -- missing production-comparison status"; exit 1; }
  preview_url=$(SSH "sed -n 's/^PREVIEW_URL=//p' ~/$REMOTE_LOG | tail -1")
  lower_user=$(printf '%s' "$PREVIEW_USER" | tr '[:upper:]' '[:lower:]')
  case "$preview_url" in
    https://storage.googleapis.com/*/devel/"$lower_user"/rooftop-solar.html) ;;
    *) echo "PREVIEW FAILED -- publisher returned an invalid preview URL"; exit 1 ;;
  esac
  exit 0
fi

if [ $PUBLISH -eq 1 ]; then
  lock=$(python3 tools/publication_guard.py acquire) || {
    echo "Production lock unavailable; inspect the lock before retrying."; exit 1;
  }
  read -r SOLAR_PUBLICATION_TOKEN SOLAR_PUBLICATION_GENERATION <<< "$lock"
  SOLAR_TILES_BUCKET=$(python3 -c 'from tools.publication_guard import tiles_bucket; print(tiles_bucket())') || exit 1
  export SOLAR_PUBLICATION_TOKEN SOLAR_PUBLICATION_GENERATION SOLAR_TILES_BUCKET
  git pull -q --ff-only origin main || { echo "could not update this checkout; production lock retained"; exit 1; }
  .venv/bin/python tools/publication_guard.py verify || exit 1
  .venv/bin/python -c 'from tools.pipeline_webui.remote_catalog import RemoteCatalog; import sys; sys.exit(0 if RemoteCatalog().live_published_regions()["checkout_matches_live"] else "Checkout and live production differ; wait for deployment or investigate")' || exit 1
fi

echo "=== gate against live ==="
SSH "cd ~/solar-map && .venv/bin/python tools/predeploy_check.py; echo GATE_RC=\$?" | tee /tmp/remote_gate.$$
gate=$(grep '^GATE_RC=' /tmp/remote_gate.$$ | cut -d= -f2 | tr -dc 0-9); rm -f /tmp/remote_gate.$$
# 0 pass, 1 reviewable flags, 2 check unavailable, 3 missing live regions.
# No GATE_RC means the SSH call itself failed.
case "$gate" in
  0) GATE_RESULT=pass ;;
  1) GATE_RESULT=flagged; gate_why="the gate flagged items listed above" ;;
  3) GATE_RESULT=flagged; gate_why="the build omits published regions" ;;
  *) GATE_RESULT=not-run; gate_why="the gate did not run (rc=${gate:-none}); nothing was compared" ;;
esac
if [ "$GATE_RESULT" != pass ]; then
  if [ $PUBLISH -eq 1 ]; then
    [ "$gate" = 1 ] || { echo "GATE FAILED -- $gate_why; production publication is blocked"; exit 1; }
    # Production stays gated: the live site changes only after a person has
    # judged the list and said why (--reviewed), whatever the mode.
    [ -n "$REVIEWED" ] || { echo "GATE FAILED -- $gate_why; not publishing to production without --reviewed \"why\""; exit 1; }
    echo "GATE FAILED -- publishing anyway, reviewed: $REVIEWED"
  elif [ $INTERACTIVE -eq 1 ]; then
    [ -t 0 ] || { echo "GATE FAILED -- $gate_why; --interactive needs a terminal to ask, stopping"; exit 1; }
    echo "GATE FAILED -- $gate_why."
    echo "Continue and publish the developer preview anyway? (yes/NO)"
    answer=""; read -r answer || answer=""
    [ "$answer" = yes ] || { echo "GATE FAILED -- stopped at the prompt; nothing published"; exit 1; }
    echo "GATE WARNING -- continuing after interactive approval"
  else
    echo "GATE WARNING -- $gate_why; continuing without review (pass --interactive to stop and ask)."
    echo "GATE WARNING -- review the list before any production publish; a drop is not automatically wrong."
  fi
fi
echo "GATE_RESULT=$GATE_RESULT"

[ $PUBLISH -eq 1 ] || { echo "built and gated; re-run with --publish to publish"; exit 0; }

echo "=== publish from the VM ==="
.venv/bin/python -c 'from tools.pipeline_webui.remote_catalog import RemoteCatalog; import sys; sys.exit(0 if RemoteCatalog().live_published_regions()["checkout_matches_live"] else "Checkout and live production differ; production lock retained")' || exit 1
v=$(grep -oE 'dataVersion: "[0-9]+"' site-config.js | grep -oE '[0-9]+'); nv=$((v+1))
out=$(SSH "cd ~/solar-map && SOLAR_TILES_BUCKET=$SOLAR_TILES_BUCKET SOLAR_PUBLICATION_TOKEN=$SOLAR_PUBLICATION_TOKEN SOLAR_PUBLICATION_GENERATION=$SOLAR_PUBLICATION_GENERATION .venv/bin/python tools/publish_served.py $nv --keep 3 --protect $v && echo PUBLISHED_OK")
echo "$out" | grep -v "^Removing\|^Copying\|^\.*$" | tail -5
echo "$out" | grep -q PUBLISHED_OK || { echo "PUBLISH FAILED -- site unchanged"; exit 1; }
.venv/bin/python -c 'from tools.pipeline_webui.remote_catalog import RemoteCatalog; import sys; sys.exit(0 if RemoteCatalog().live_published_regions()["checkout_matches_live"] else "Live production changed; production lock retained")' || exit 1
python3 tools/publication_guard.py verify || exit 1
perl -pi -e "s/dataVersion: \"$v\"/dataVersion: \"$nv\"/; s#(dataBase: \"https://storage.googleapis.com/solar-potential-map-tiles/)v[0-9]+/#\${1}v$nv/#" site-config.js
grep -q "solar-potential-map-tiles/v$nv/" site-config.js || { echo "site-config.js has no dataBase to switch -- set it by hand"; exit 1; }
summary=$(SSH "cd ~/solar-map && .venv/bin/python -c 'import json; s=json.load(open(\"data/build_summary.json\")); t=s[\"totals\"]; print(\"%d regions, %s panels, %.1f GWh\" % (len(s[\"regions\"]), format(int(t[\"panel_count\"]), \",\"), t[\"kwh\"] / 1e6))'" | tail -1)
note=""; [ -n "$REVIEWED" ] && note="
Gate failed and was reviewed: $REVIEWED"
git add site-config.js
git commit -q -m "District build v$nv: $summary

Data at https://storage.googleapis.com/solar-potential-map-tiles/v$nv/
Built on the VM by tools/remote_build.sh${REGIONS:+ (regions: $REGIONS)}.${COMMIT_NOTE:+
$COMMIT_NOTE}$note" && git push -q origin main || { echo "Production switch failed; production lock retained"; exit 1; }
python3 tools/publication_guard.py release || { echo "Published, but production lock release failed; inspect it before retrying"; exit 1; }
echo "PUSHED (data v$nv)"
