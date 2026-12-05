#!/usr/bin/env python3
"""Open the local rooftop map or pipeline web panel, or the published site.

    python3 tools/pipeline_web.py [--rooftop | --build-map | --published]

See docs/data-maintainers/web-pipeline.md.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.pipeline_webui.server import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
