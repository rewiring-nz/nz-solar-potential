"""Production gate checks nested localities and protects published coverage."""

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import predeploy_check as gate
from tools.artifact_common import ArtifactError
from tools.publication_guard import PublicationGuard


class ProductionGuardTests(unittest.TestCase):
    def test_create_only_lock_and_generation_checked_release(self):
        state = {"body": None, "generation": 0}

        def runner(command, **_kwargs):
            args = command[2:]
            code, out, error = 0, "", ""
            if args[0] == "cp":
                if state["body"] is not None:
                    code, error = 1, "precondition failed"
                else:
                    state["generation"] += 1
                    state["body"] = Path(args[-2]).read_text()
            elif args[:2] == ["objects", "describe"]:
                out = str(state["generation"]) if state["body"] is not None else ""
            elif args[0] == "cat":
                if state["body"] is None or not args[-1].endswith("#" + str(state["generation"])):
                    code, error = 1, "missing generation"
                else:
                    out = state["body"]
            elif args[0] == "rm":
                if args[1] != "--if-generation-match=" + str(state["generation"]):
                    code, error = 1, "precondition failed"
                else:
                    state["body"] = None
            else:
                raise AssertionError(args)
            return subprocess.CompletedProcess(command, code, out, error)

        guard = PublicationGuard("gs://test-bucket", runner)
        token, generation = guard.acquire()
        with self.assertRaises(ArtifactError):
            guard.acquire()
        with self.assertRaises(ArtifactError):
            guard.release("b" * 32, generation)
        guard.release(token, generation)
        new_token, new_generation = guard.acquire()
        with self.assertRaises(ArtifactError):
            guard.release(token, generation)
        guard.release(new_token, new_generation)


class ProductionCoverageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root / "data").mkdir()
        (self.root / "data/roof_cases.json").write_text('{"cases":[]}')

    def summary(self, region, building):
        path = self.root / "data/summaries" / f"{region}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"region": region, "ladder": {str(building): [5, 100]},
                                    "workings": {"checked": 1},
                                    "panel_overlap": {"min_m2": 0.2, "pairs": 0, "worst": []}}))
        sun = self.root / "data/sun" / f"{region}.json"
        sun.parent.mkdir(parents=True, exist_ok=True)
        sun.write_text("{}")
        summary = self.root / "data/build_summary.json"
        regions = json.loads(summary.read_text())["regions"] if summary.exists() else []
        summary.write_text(json.dumps({"regions": regions + [region]}))

    def run_gate(self, live_regions, live_buildings, args=()):
        def live(_site):
            return {building: {"panel_count": 5, "fill_panels_100": 5}
                    for building in live_buildings}
        live.regions = live_regions
        output = io.StringIO()
        with patch.object(gate, "ROOT", self.root), \
                patch.object(gate, "_live_from_summaries", live), \
                patch.object(sys, "argv", ["predeploy_check.py", *args]), \
                contextlib.redirect_stdout(output):
            result = gate.main()
        return result, output.getvalue()

    def test_nested_locality_is_included_in_gate_and_sun_check(self):
        self.summary("council/town/locality", 10)
        result, output = self.run_gate(["council/town/locality"], [10])
        self.assertEqual(result, 0, output)
        self.assertIn("1 buildings compared", output)
        self.assertIn("WORKINGS THAT DO NOT ADD UP: 0", output)

    def test_missing_published_region_cannot_be_reviewed_away(self):
        self.summary("council/town/locality", 10)
        result, output = self.run_gate(["council/town/locality", "other/town/place"], [10, 11])
        self.assertEqual(result, 3, output)
        self.assertIn("REGIONS LIVE BUT NOT IN THIS BUILD: other/town/place", output)

    def test_missing_regions_are_reported_even_without_common_buildings(self):
        self.summary("new/town/place", 12)
        result, output = self.run_gate(["other/town/place"], [11])
        self.assertEqual(result, 3, output)
        self.assertIn("other/town/place", output)

    def test_build_summary_and_regional_files_must_agree(self):
        self.summary("council/town/locality", 10)
        (self.root / "data/build_summary.json").write_text('{"regions":["other"]}')
        result, output = self.run_gate(["council/town/locality"], [10])
        self.assertEqual(result, 2, output)
        self.assertIn("region list and per-region summaries differ", output)

    def test_summary_cannot_claim_another_regions_coverage(self):
        self.summary("council/town/locality", 10)
        path = self.root / "data/summaries/council/town/locality.json"
        summary = json.loads(path.read_text())
        summary["region"] = "other/town/place"
        path.write_text(json.dumps(summary))
        result, output = self.run_gate(["council/town/locality"], [10])
        self.assertEqual(result, 2, output)
        self.assertIn("wrong identity", output)

    def test_gate_compares_the_candidate_not_working_data(self):
        self.summary("pilot", 10)
        candidate = self.root / "candidate"
        data = candidate / "site/data"
        (data / "summaries").mkdir(parents=True)
        (data / "sun").mkdir()
        (data / "build_summary.json").write_text('{"regions":["pilot"]}')
        (data / "summaries/pilot.json").write_text(json.dumps({
            "region": "pilot", "ladder": {"22": [5, 100]}, "workings": {"checked": 1},
            "panel_overlap": {"min_m2": 0.2, "pairs": 0, "worst": []}}))
        (data / "sun/pilot.json").write_text("{}")
        result, output = self.run_gate(["pilot"], [22], ["--candidate-dir", str(candidate)])
        self.assertEqual(result, 0, output)
        self.assertIn("1 buildings compared", output)
        (data / "summaries/pilot.json").unlink()
        result, output = self.run_gate(["pilot"], [22], ["--candidate-dir", str(candidate)])
        self.assertEqual(result, 2, output)
        self.assertIn("candidate has no regional summaries", output)

    def test_live_nested_summary_and_invalid_region_list(self):
        site = "https://example.test/"
        base = "https://example.test/v1/"
        responses = {
            site + "site-config.js": f'dataBase: "{base}"'.encode(),
            base + "data/build_summary.json": b'{"regions":["council/town/locality"]}',
            base + "data/summaries/council/town/locality.json": b'{"ladder":{"10":[5,100]}}',
        }
        def urlopen(url, timeout):
            return io.BytesIO(responses[url])
        with patch.object(gate.urllib.request, "urlopen", urlopen):
            self.assertEqual(gate._live_from_summaries(site)[10]["panel_count"], 5)
            self.assertEqual(gate._live_from_summaries.regions, ["council/town/locality"])
            responses[base + "data/build_summary.json"] = b'{"regions":["pilot","pilot"]}'
            with self.assertRaisesRegex(ValueError, "invalid region list"):
                gate._live_from_summaries(site)


class LaptopDeployGateTests(unittest.TestCase):
    def test_reviewed_cannot_override_missing_or_unavailable_coverage(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "data").mkdir()
            (root / ".venv/bin").mkdir(parents=True)
            (root / "bin").mkdir()
            shutil.copyfile(ROOT / "tools/deploy_from_vm.sh", root / "tools/deploy_from_vm.sh")
            (root / "tools/cloud_profile.sh").write_text("")
            python = root / ".venv/bin/python"
            python.write_text(
                '#!/bin/sh\n'
                'echo "$*" >> "$FAKE_CALLS"\n'
                'if [ "$1" = tools/predeploy_check.py ]; then exit "$FAKE_GATE_RC"; fi\n'
                'if [ "$1" = tools/publish_served.py ]; then exit 17; fi\n'
                'echo fixture\n')
            python.chmod(0o755)
            (root / "bin/python3").write_text(
                '#!/bin/sh\n'
                'if [ "$2" = acquire ]; then echo "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 123"; fi\n'
                'exit 0\n')
            (root / "bin/python3").chmod(0o755)
            (root / "bin/git").write_text("#!/bin/sh\nexit 0\n")
            (root / "bin/git").chmod(0o755)
            gcloud = root / "bin/gcloud"
            gcloud.write_text(
                '#!/bin/bash\n'
                'last="${@: -1}"\n'
                'source="${@: -2:1}"\n'
                # the address index is pulled as a folder of shards: the script
                # refuses to go on with neither that nor addresses.json
                'if [[ "$last" == *.pull/ ]]; then mkdir -p "$last/${source##*/}"; touch "$last/${source##*/}/index.json"; fi\n'
                'exit 0\n')
            gcloud.chmod(0o755)
            calls = root / "calls"
            env = dict(os.environ, PATH=f"{root / 'bin'}:{os.environ['PATH']}",
                       FAKE_CALLS=str(calls))
            for code in (2, 3):
                env["FAKE_GATE_RC"] = str(code)
                result = subprocess.run(
                    ["bash", str(root / "tools/deploy_from_vm.sh"), "--push-reviewed", "inspected"],
                    cwd=root, env=env, text=True, capture_output=True)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("not pushing", result.stdout)
                self.assertNotIn("tools/publish_served.py", calls.read_text())
            env["FAKE_GATE_RC"] = "1"
            result = subprocess.run(
                ["bash", str(root / "tools/deploy_from_vm.sh"), "--push-reviewed", "inspected"],
                cwd=root, env=env, text=True, capture_output=True)
            self.assertIn("tools/publish_served.py", calls.read_text())
            self.assertIn("PUBLISH FAILED", result.stdout)


class RemoteDeployGateTests(unittest.TestCase):
    def test_developer_runs_isolated_workspace_and_reports_unrun_gate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "bin").mkdir()
            shutil.copyfile(ROOT / "tools/remote_build.sh", root / "tools/remote_build.sh")
            scripts = {
                "python3": """#!/bin/sh
case "$*" in *uuid*) echo 0123456789abcdef0123456789abcdef ;; *) printf 'project\\tvm\\tzone\\tuser\\n' ;; esac
""",
                "sleep": "#!/bin/sh\nexit 0\n",
                "git": "#!/bin/sh\necho aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa\n",
                "gcloud": """#!/bin/bash
printf '%s\\n' "$*" >> "$FAKE_CALLS"
if [[ "$*" == *"instances describe"* ]]; then echo RUNNING; exit 0; fi
cmd="${@: -1}"
case "$cmd" in
  *"rev-parse HEAD"*) echo aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa ;;
  *"--queue submit"*) echo DEVELOPER_REQUEST_ID=0123456789abcdef0123456789abcdef ;;
  *"developer_queue.py status"*) printf 'GATE_RESULT=not-run\\nPREVIEW_URL=https://storage.googleapis.com/test-bucket/devel/tester/rooftop-solar.html\\nDEVELOPER_QUEUE_STATUS=succeeded\\n' ;;
  "echo up") echo up ;;
  *"grep -q"*"REMOTE_BUILD_RC"*) echo done ;;
  *"grep -q"*"GATE_RESULT"*) echo verified ;;
  *"cut -d= -f2"*) echo 0 ;;
  *"wc -l"*) echo 3 ;;
  *"sed -n"*"PREVIEW_URL"*) echo "https://storage.googleapis.com/test-bucket/devel/tester/rooftop-solar.html" ;;
  *"sed -n"*) printf 'GATE_RESULT=not-run\\nPREVIEW_URL=https://storage.googleapis.com/test-bucket/devel/tester/rooftop-solar.html\\nREMOTE_BUILD_RC=0\\n' ;;
esac
exit 0
""",
            }
            for name, content in scripts.items():
                path = root / "bin" / name
                path.write_text(content)
                path.chmod(0o755)
            sync = root / "tools/sync_vm.sh"
            sync.write_text("#!/bin/sh\nexit 0\n")
            sync.chmod(0o755)
            calls = root / "calls"
            handoff = root / "approved-plan.json"
            handoff.write_text("{}")
            env = dict(os.environ, PATH=f"{root / 'bin'}:{os.environ['PATH']}",
                       FAKE_CALLS=str(calls))
            result = subprocess.run(
                ["bash", str(root / "tools/remote_build.sh"), "--regions", "pilot",
                 "--preview-user", "tester", "--candidate-selection-id", "selection-1",
                 "--no-paid-referee", "--no-imagery",
                 "--developer-handoff", str(handoff),
                 "--developer-handoff-sha256", "a" * 64],
                cwd=root, env=env, text=True, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("GATE_RESULT=not-run", result.stdout)
            self.assertIn("PREVIEW_URL=https://storage.googleapis.com/", result.stdout)
            commands = calls.read_text()
            self.assertIn("tools/developer_workspace.sh", commands)
            self.assertIn("--selection-id", commands)
            self.assertIn("--no-imagery", commands)
            self.assertIn("compute scp --tunnel-through-iap", commands)
            self.assertIn("--handoff-sha256", commands)
            self.assertIn("--queue submit", commands)
            self.assertIn("developer_queue.py status", commands)
            self.assertNotIn("instances stop", commands)
            self.assertNotIn("src/run_district_build.sh", commands)
            self.assertNotIn("tools/predeploy_check.py", commands)

    def test_coverage_blocks_production_but_not_build_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "tools").mkdir()
            (root / "bin").mkdir()
            (root / ".venv/bin").mkdir(parents=True)
            shutil.copyfile(ROOT / "tools/remote_build.sh", root / "tools/remote_build.sh")
            scripts = {
                "python3": ('#!/bin/sh\n'
                            'if [ "$1" = tools/publication_guard.py ]; then '
                            'echo "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa 123"; '
                            'else printf "project\\tvm\\tzone\\tuser\\n"; fi\n'),
                "sleep": "#!/bin/sh\nexit 0\n",
                "git": "#!/bin/sh\nexit 0\n",
                "gcloud": """#!/bin/bash
if [[ "$*" == *"instances describe"* ]]; then echo RUNNING; exit 0; fi
cmd="${@: -1}"
case "$cmd" in
  "echo up") echo up ;;
  *"grep -q"*"REMOTE_BUILD_RC"*) echo done ;;
  *"cut -d= -f2"*) echo 0 ;;
  *"tools/predeploy_check.py"*) echo "GATE_RC=$FAKE_GATE_RC" ;;
  *"wc -l"*) echo 0 ;;
esac
exit 0
""",
            }
            for name, content in scripts.items():
                path = root / "bin" / name
                path.write_text(content)
                path.chmod(0o755)
            python = root / ".venv/bin/python"
            python.write_text("#!/bin/sh\nexit 0\n")
            python.chmod(0o755)
            sync = root / "tools/sync_vm.sh"
            sync.write_text("#!/bin/sh\nexit 0\n")
            sync.chmod(0o755)
            env = dict(os.environ, PATH=f"{root / 'bin'}:{os.environ['PATH']}")
            command = ["bash", str(root / "tools/remote_build.sh"), "--regions", "pilot",
                       "--no-paid-referee"]
            for code in (2, 3):
                env["FAKE_GATE_RC"] = str(code)
                result = subprocess.run(command + ["--publish", "--reviewed", "inspected"],
                                        cwd=root, env=env, text=True, capture_output=True, timeout=15)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("production publication is blocked", result.stdout)
                self.assertNotIn("=== publish from the VM ===", result.stdout)
            env["FAKE_GATE_RC"] = "1"
            result = subprocess.run(command + ["--publish", "--reviewed", "inspected"],
                                    cwd=root, env=env, text=True, capture_output=True, timeout=15)
            self.assertIn("=== publish from the VM ===", result.stdout)
            env["FAKE_GATE_RC"] = "3"
            result = subprocess.run(command, cwd=root, env=env, text=True, capture_output=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn("GATE_RESULT=flagged", result.stdout)


if __name__ == "__main__":
    unittest.main()
