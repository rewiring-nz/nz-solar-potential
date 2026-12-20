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


    def test_generated_clone_job_is_valid_shell(self):
        text = (ROOT / "tools" / "split_reader.sh").read_text()
        start = text.index("make_job() {")
        func = text[start:text.index("\n}\n", start) + 3]
        run = subprocess.run(["bash", "-c", func + '\nTAG=t DEST=gs://b/split_t COMMIT=abc make_job'],
                             capture_output=True, text=True)
        self.assertEqual(run.returncode, 0, run.stderr)
        job = run.stdout
        for needed in ("after_region.sh", "after_read.sh", "gs://b/split_t/faces/", "READER_FACES_DIR", "logs/"):
            self.assertIn(needed, job)
        check = subprocess.run(["bash", "-n"], input=job, capture_output=True, text=True)
        self.assertEqual(check.returncode, 0, check.stderr)

    def test_reader_build_skips_a_read_whose_faces_were_restored(self):
        with tempfile.TemporaryDirectory() as d:
            repo, home = Path(d) / "repo", Path(d) / "home"
            (repo / "tools").mkdir(parents=True); home.mkdir()
            (repo / "tools" / "reader_build.sh").write_text((ROOT / "tools" / "reader_build.sh").read_text())
            _script(repo / ".venv" / "bin" / "python", 'echo "$@" >> "$HOME/python_calls"\n')
            _script(repo / "src" / "run_district_build.sh",
                    'echo "  WARN: add_addresses failed for x -- patch later"; echo "=== complete ==="\n')
            (repo / "data" / "models").mkdir(parents=True)
            (repo / "data" / "models" / "L_all.pt").write_text("")
            flat = REGION.replace("/", "__")
            (home / "faces").mkdir(); (home / "faces" / flat).write_text("")
            env = dict(os.environ, HOME=str(home), READER_FACES_DIR=str(home / "faces"))
            run = subprocess.run(["bash", str(repo / "tools" / "reader_build.sh"), REGION],
                                 env=env, capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            calls = (home / "python_calls").read_text()
            self.assertNotIn("line_reader_faces", calls)          # the read was skipped
            self.assertIn("add_addresses", calls)                 # the failed step was tried again
            self.assertIn("emit_region", calls)
            self.assertIn("WARN: add_addresses failed", run.stdout)

    def test_collect_takes_a_build_log_from_the_clone_that_built_the_region(self):
        """Every clone's bundle holds a log for every region its image
        carried; only the builder's is that build's log (3 Dec 2026)."""
        text = (ROOT / "tools" / "split_reader.sh").read_text()
        start = text.index('    for r in $NEW; do\n      flat=')
        loop = text[start:text.index("\n    done\n", start) + len("\n    done\n")]
        with tempfile.TemporaryDirectory() as d:
            home, repo = Path(d) / "home", Path(d) / "repo"
            (repo / "data").mkdir(parents=True)
            for clone, note in (("c1", "mine"), ("c2", "stale")):
                work = Path(d) / clone / "build_logs"
                work.mkdir(parents=True)
                (work / "a__b__c.log").write_text(note)
                logs = home / "split_t" / clone / "logs"
                logs.mkdir(parents=True)
                subprocess.run(["tar", "-C", str(work.parent), "-cf", str(logs / "build_logs.tar"), "build_logs"], check=True)
            (home / "split_t" / "c1" / "a__b__c.tar").write_text("")      # c1 built the region
            run = subprocess.run(["bash", "-c", f'HOME="{home}" TAG=t REPO_ROOT="{repo}" NEW=" a/b/c"\n{loop}'],
                                 capture_output=True, text=True)
            self.assertEqual((repo / "data" / "build_logs" / "a__b__c.log").read_text(), "mine", run.stderr)

    def test_fetching_clone_job_fetches_audits_and_is_valid_shell(self):
        text = (ROOT / "tools" / "split_reader.sh").read_text()
        start = text.index("make_job() {")
        func = text[start:text.index("\n}\n", start) + 3]
        for fetch, expected in (("1", "export SPLIT_FETCH=1"), ("", "export SPLIT_FETCH=0")):
            run = subprocess.run(["bash", "-c", func + f'\nTAG=t DEST=gs://b/split_t COMMIT=abc SPLIT_FETCH={fetch} make_job'],
                                 capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            job = run.stdout
            self.assertIn(expected, job)
            for needed in ("src/fetch_regions.py $REGIONS", "tools/audit_region_inputs.py", "NOT BUILT", "REGIONS=$OK"):
                self.assertIn(needed, job)
            check = subprocess.run(["bash", "-n"], input=job, capture_output=True, text=True)
            self.assertEqual(check.returncode, 0, check.stderr)
        # the fetch comes before the read-and-build
        self.assertLess(job.index("src/fetch_regions.py"), job.index("tools/reader_build.sh"))


if __name__ == "__main__":
    unittest.main()
