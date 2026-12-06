#!/bin/bash
# Run Developer builds in a separate worktree while sharing the VM's Python environment.
set -eu

source="$HOME/solar-map"
workspace="$HOME/solar-developer"
exec 9>"$HOME/.solar-developer.lock"
if [ "${1:-}" = "--serve" ]; then
  flock -n 9 || exit 0
  cd "$workspace"
  exec .venv/bin/python tools/developer_queue.py serve
fi
if [ "${1:-}" = "--queue" ]; then
  shift
  if flock -n 9; then
    queue_submit=1
  else
    [ "$(git -C "$workspace" rev-parse HEAD)" = "$(git -C "$source" rev-parse HEAD)" ] || {
      echo "Developer queue is running another revision; drain it before syncing." >&2; exit 1;
    }
    cd "$workspace"
    exec .venv/bin/python tools/developer_queue.py "$@"
  fi
else
  flock -n 9 || { echo "Developer workspace is busy; wait for its current build." >&2; exit 1; }
fi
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
if [ "${queue_submit:-0}" = 1 ]; then
  exec .venv/bin/python tools/developer_queue.py "$@" --workspace-lock-fd 9
fi
if [ "${1:-}" = "--upload" ]; then
  shift
  exec .venv/bin/python tools/developer_staging.py "$@"
fi
exec .venv/bin/python tools/developer_build.py "$@"
