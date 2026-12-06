#!/bin/bash
# Run Developer builds in a separate worktree while sharing the VM's Python environment.
set -eu

exec 9>"$HOME/.solar-developer.lock"
flock -n 9 || { echo "Developer workspace is busy; wait for its current build." >&2; exit 1; }
source="$HOME/solar-map"
workspace="$HOME/solar-developer"
revision=$(git -C "$source" rev-parse HEAD)
printf 'DEVELOPER_GIT_COMMIT=%s\n' "$revision"
if [ ! -e "$workspace" ]; then
  git -C "$source" worktree add --detach "$workspace" "$revision"
elif [ ! -f "$workspace/.git" ]; then
  echo "Developer workspace exists but is not a git worktree: $workspace" >&2
  exit 1
fi
git -C "$workspace" checkout --detach "$revision"
if [ ! -e "$workspace/.venv" ]; then
  ln -s "$source/.venv" "$workspace/.venv"
fi
if [ -f "$source/.env" ] && [ ! -e "$workspace/.env" ]; then
  ln -s "$source/.env" "$workspace/.env"
fi
cd "$workspace"
if [ "${1:-}" = "--upload" ]; then
  shift
  exec .venv/bin/python tools/developer_staging.py "$@"
fi
exec .venv/bin/python tools/developer_build.py "$@"
