"""The clone scripts with a locality id, whose slashes must not become folders.

On 2 Dec 2026 three clones were launched on <council>/<town>/<suburb> ids for
the first time. tools/reader_build.sh wrote its build log to a path holding
the id, whose folder did not exist, so the build would not have run; the
upload wrote its tar the same way and would have failed, after which the
clone deletes itself. Both were caught while the clones were still reading.
"""
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGION = "some-council/some-town/some-suburb"


def _script(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/bash\n" + body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


class SplitScriptTests(unittest.TestCase):
    def test_reader_build_runs_a_locality_region(self):
        with tempfile.TemporaryDirectory() as d:
            repo, home = Path(d) / "repo", Path(d) / "home"
            (repo / "tools").mkdir(parents=True); home.mkdir()
            (repo / "tools" / "reader_build.sh").write_text((ROOT / "tools" / "reader_build.sh").read_text())
            _script(repo / ".venv" / "bin" / "python", "echo read\n")
            _script(repo / "src" / "run_district_build.sh", 'echo "=== complete ==="\n')
            (repo / "data" / "models").mkdir(parents=True)
            (repo / "data" / "models" / "L_all.pt").write_text("")
            _script(home / "after.sh", 'echo "$1" > "$HOME/uploaded"\n')
            env = dict(os.environ, HOME=str(home), READER_AFTER_REGION=str(home / "after.sh"))
            run = subprocess.run(["bash", str(repo / "tools" / "reader_build.sh"), REGION],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            flat = REGION.replace("/", "__")
            self.assertTrue((home / "dr_done" / flat).is_file())
            self.assertIn("=== complete", (home / f"dr_build_{flat}.out").read_text())
            self.assertEqual((home / "uploaded").read_text().strip(), REGION)

    def test_clone_upload_names_the_tar_by_the_flat_id(self):
        text = (ROOT / "tools" / "split_reader.sh").read_text()
        start = text.index("cat > ~/after_region.sh <<'EOA'\n") + len("cat > ~/after_region.sh <<'EOA'\n")
        body = text[start:text.index("\nEOA\n", start)]
        # the heredoc is written by an outer unquoted heredoc: undo its escapes
        body = body.replace("\\\\\n", "\\\n").replace("\\$", "$")
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            (home / "solar-map" / "data").mkdir(parents=True)
            (home / "region_start").write_text("")
            os.utime(home / "region_start", (1, 1))
            (home / "solar-map" / "data" / "new.txt").write_text("x")
            _script(home / "bin" / "gcloud", 'echo "$@" > "$HOME/gcloud_args"\n')
            _script(home / "after_region.sh", body.split("\n", 1)[1] if body.startswith("#!") else body)
            env = dict(os.environ, HOME=str(home), PATH=f"{home / 'bin'}:{os.environ['PATH']}",
                       SPLIT_DEST="gs://bucket/split_t/clone")
            run = subprocess.run(["bash", str(home / "after_region.sh"), REGION],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("gs://bucket/split_t/clone/some-council__some-town__some-suburb.tar",
                          (home / "gcloud_args").read_text())


if __name__ == "__main__":
    unittest.main()
