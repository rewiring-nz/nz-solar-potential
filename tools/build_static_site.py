"""Build an allowlisted GitHub Pages site; data stays in its configured bucket."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.site_assets import FRONTEND_FILES
from tools.render_docs import _safe_file, render_docs


def build_site(root: Path = ROOT) -> Path:
    root = Path(root).resolve()
    output = root / "site-build"
    if output.is_symlink():
        raise ValueError("site-build must not be a symlink")
    files = tuple(dict.fromkeys((*FRONTEND_FILES, "index.html",
                                "site-config.js", *render_docs(root))))
    for name in files:
        if not _safe_file(root / name, root):
            raise ValueError(f"missing or unsafe public site file: {name}")
    if output.exists():
        shutil.rmtree(output)
    output.mkdir()
    for name in files:
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / name, target)
    (output / ".nojekyll").write_text("", encoding="utf-8")
    stamp_asset_links(output)
    # The Status tab (methodology.js) shows which commit of the code is live.
    (output / "site_version.json").write_text(json.dumps(site_version(root)), encoding="utf-8")
    return output


# A local script or stylesheet link in a built page: src="x.js" or
# href="css/y.css", relative, with no query, fragment or scheme.
_ASSET_LINK = re.compile(r'\b(src|href)="([^"?#:${}]+\.(?:js|css))"')


def stamp_asset_links(output: Path) -> None:
    """Add ?v=<content hash> to every local .js and .css link in the built
    pages. GitHub Pages lets a browser keep each file for 10 minutes
    (max-age=600), so straight after a deploy a returning visitor got the new
    page with the old methodology.js and saw its controls unstyled. A stamped
    link names the exact file the page was built with: a page and its assets
    always match, and a file that did not change keeps its cached copy. The
    source pages in git stay unstamped."""
    output = output.resolve()
    hashes: dict[Path, str] = {}

    def stamp(page: Path, m: re.Match) -> str:
        target = (page.parent / m.group(2)).resolve()
        if not target.is_file() or output not in target.parents:
            return m.group(0)
        if target not in hashes:
            hashes[target] = hashlib.sha256(target.read_bytes()).hexdigest()[:10]
        return f'{m.group(1)}="{m.group(2)}?v={hashes[target]}"'

    for page in output.rglob("*.html"):
        text = page.read_text(encoding="utf-8")
        new = _ASSET_LINK.sub(lambda m: stamp(page, m), text)
        if new != text:
            page.write_text(new, encoding="utf-8")


def site_version(root: Path) -> dict:
    """The commit the site is built from: the checked-out HEAD, which in
    Actions can differ from GITHUB_SHA (the deploy checks out main's newest
    passing commit). GITHUB_SHA only when git is unavailable."""
    sha, when = "", ""
    try:
        sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=root, capture_output=True,
                             text=True, check=True).stdout.strip()
        when = subprocess.run(["git", "show", "-s", "--format=%cI", sha], cwd=root, capture_output=True,
                              text=True, check=True).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        sha = os.environ.get("GITHUB_SHA", "")
    return {"commit": sha, "committed": when,
            "built": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    args = parser.parse_args()
    print(f"Static site: {build_site(args.root)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
