"""Every repo file the published pages load is itself published.

The site is built from tools/site_assets.FRONTEND_FILES alone. A file a page
loads but the list leaves out is a 404 on the live site and nowhere else:
rate_roofs.html, mark_roofs.html and climate/era5/ (the Resilience Analysis
data) were each missing this way. This scans the quoted paths in every
published page and script (comments removed) and fails on any that names a
file or folder tracked in git but not published.
"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.site_assets import CLIMATE_FILES, FRONTEND_FILES  # noqa: E402

# Added to the build by tools/build_static_site.py itself, not the list.
BUILD_ADDS = {"site-config.js", "index.html"}
QUOTED = re.compile(r"""(["'`])((?:\./)?[A-Za-z0-9_\-][A-Za-z0-9_\-./]*)\1""")


def _tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    files = set(out.stdout.split())
    folders = {"/".join(f.split("/")[:i]) + "/" for f in files for i in range(1, f.count("/") + 1)}
    return files, folders


def _code(text, html):
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    if html:
        text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    # a // comment starts a line or follows a space or bracket, never "https://"
    return re.sub(r"(^|[\s;{}(,])//[^\n]*", r"\1", text, flags=re.M)


def unpublished_references():
    files, folders = _tracked()
    published = set(FRONTEND_FILES) | BUILD_ADDS
    found = {}
    for name in FRONTEND_FILES:
        if not name.endswith((".js", ".html")):
            continue
        code = _code((ROOT / name).read_text(encoding="utf-8"), name.endswith(".html"))
        for m in QUOTED.finditer(code):
            # links to the file on GitHub (methodology.js fileUrl), not loads
            if code[max(0, m.start() - 8):m.start()].endswith("fileUrl("):
                continue
            path = m.group(2)[2:] if m.group(2).startswith("./") else m.group(2)
            if path not in files and path not in folders:
                continue
            if path in published or (path.endswith("/") and any(p.startswith(path) for p in published)):
                continue
            found.setdefault(path, set()).add(name)
    return found


class SiteAssetsTest(unittest.TestCase):
    def test_every_loaded_repo_file_is_published(self):
        found = unpublished_references()
        self.assertEqual(found, {}, "referenced by a published page but not in "
                         "tools/site_assets.FRONTEND_FILES: " +
                         "; ".join(f"{p} ({', '.join(sorted(n))})" for p, n in sorted(found.items())))

    def test_resilience_data_is_published(self):
        self.assertIn("climate/era5/index.json", CLIMATE_FILES)
        cells = [f for f in CLIMATE_FILES if f != "climate/era5/index.json"]
        self.assertGreater(len(cells), 0)
        for f in CLIMATE_FILES:
            self.assertIn(f, FRONTEND_FILES)
            self.assertTrue((ROOT / f).is_file(), f)

    def test_the_scan_catches_a_missing_file(self):
        # the scan itself must see a path built in code, as low_solar.js does
        code = _code('const BASE = "climate/era5/"; // "not/this.js"\n', False)
        self.assertEqual([m.group(2) for m in QUOTED.finditer(code)], ["climate/era5/"])


if __name__ == "__main__":
    unittest.main()
