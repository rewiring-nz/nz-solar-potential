#!/bin/bash
# Start the local map server, or open the published site.
set -Eeuo pipefail
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then PY=.venv/bin/python
elif [ -x .venv/Scripts/python.exe ]; then PY=.venv/Scripts/python.exe
else
  echo "no .venv -- see docs/data-maintainers/local-setup.md first" >&2
  exit 2
fi
exec "$PY" tools/pipeline_web.py "$@"
