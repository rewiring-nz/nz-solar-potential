"""Validation and safety tests for local cloud profiles and command setup."""

from __future__ import annotations

import base64
import json
import importlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import tools.pipeline as cloud_pipeline
from cloud_profile import load_profile


def _profile_values() -> dict[str, object]:
    return {
        "project": "solar-demo-12345",
        "region": "australia-southeast1",
        "zone": "australia-southeast1-b",
        "instance_name": "solar-quickstart",
        "machine_type": "e2-standard-4",
        "disk_gb": 100,
        "image_project": "debian-cloud",
        "image_family": "debian-12",
        "service_account": None,
        "network": "default",
        "ssh_source_ranges": ["192.0.2.40/32"],
        "bucket": None,
        "build_prefix": None,
        "tiles_bucket": None,
        "preview_port": 8765,
        "cost_estimate_nzd": "3.00",
        "cost_estimate_basis": "small region, up to 8 VM-hours",
    }


class CloudProfileTests(unittest.TestCase):
    def test_vm_start_requires_readable_uptime_and_enforces_cap(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)
            calls = path / "calls"
            gcloud = path / "gcloud"
            gcloud.write_text(
                '#!/bin/sh\n'
                'echo "$*" >> "$TEST_CALLS"\n'
                'if [ "$1 $2" = "auth print-access-token" ]; then echo test-token; fi\n')
            gcloud.chmod(0o755)
            curl = path / "curl"
            curl.write_text(
                '#!/bin/sh\n'
                'if [ "$TEST_MONITORING" = fail ]; then exit 1; fi\n'
                'if [ "$TEST_MONITORING" = paginated ]; then echo \'{ "nextPageToken": "more", "timeSeries": [] }\'; exit 0; fi\n'
                'if [ "$TEST_MONITORING" = invalid ]; then echo \'{ "timeSeries": [{"points": [{"value": {}}]}] }\'; exit 0; fi\n'
                'printf \'{"timeSeries":[{"points":[{"value":{"doubleValue":%s}}]}]}\' "$TEST_MONITORING"\n')
            curl.chmod(0o755)
            env = {**os.environ, "PATH": f"{path}{os.pathsep}{os.environ['PATH']}",
                   "TEST_CALLS": str(calls)}
            for value, expected_start in (("fail", False), ("paginated", False), ("invalid", False),
                                          ("999999999", False), ("0", True)):
                calls.write_text("")
                result = subprocess.run(["bash", str(ROOT / "tools/vm_start.sh")], cwd=ROOT,
                                        env={**env, "TEST_MONITORING": value},
                                        text=True, capture_output=True, check=False)
                self.assertEqual(result.returncode == 0, expected_start, result.stderr)
                self.assertEqual("compute instances start" in calls.read_text(), expected_start)

    def _write(self, profiles: dict[str, object], directory: str) -> Path:
        path = Path(directory) / "cloud-profiles.json"
        path.write_text(json.dumps({"profiles": profiles}), encoding="utf-8")
        return path

    def test_loads_safe_profile_and_builds_exact_target(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": _profile_values()}, directory)
            profile = load_profile("test", path)
        self.assertEqual(profile.target, "solar-demo-12345/australia-southeast1-b/solar-quickstart")
        self.assertEqual(profile.values["ssh_source_ranges"], ["192.0.2.40/32"])

    def test_quickstart_has_no_manual_preview_identity_or_cost_flags(self) -> None:
        for removed_option in (
            "--estimate-nzd", "--estimate-basis", "--share-preview", "--preview-user",
        ):
            with patch.object(sys, "stderr", io.StringIO()):
                with self.assertRaises(SystemExit):
                    cloud_pipeline._argument_parser("frankton_arm_lake").parse_args(
                        [removed_option, "test"]
                    )

    def test_rejects_zone_region_mismatch(self) -> None:
        values = _profile_values()
        values["zone"] = "us-central1-a"
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": values}, directory)
            with self.assertRaisesRegex(ValueError, "not in region"):
                load_profile("test", path)

    def test_rejects_invalid_ssh_cidr(self) -> None:
        values = _profile_values()
        values["ssh_source_ranges"] = ["0.0.0.0/33"]
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": values}, directory)
            with self.assertRaisesRegex(ValueError, "invalid ssh source CIDR"):
                load_profile("test", path)

    def test_rejects_global_ssh_source_range(self) -> None:
        values = _profile_values()
        values["ssh_source_ranges"] = ["0.0.0.0/0"]
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": values}, directory)
            with self.assertRaisesRegex(ValueError, "global SSH source ranges"):
                load_profile("test", path)

    def test_rejects_unknown_profile_fields(self) -> None:
        values = _profile_values()
        values["password"] = "not allowed"
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": values}, directory)
            with self.assertRaisesRegex(ValueError, "unknown field"):
                load_profile("test", path)

    def test_cost_estimate_and_basis_must_be_valid_and_paired(self) -> None:
        values = _profile_values()
        values.pop("cost_estimate_basis")
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": values}, directory)
            with self.assertRaisesRegex(ValueError, "must be set together"):
                load_profile("test", path)
        values = _profile_values()
        values["cost_estimate_nzd"] = "-1"
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": values}, directory)
            with self.assertRaisesRegex(ValueError, "non-negative amount"):
                load_profile("test", path)

    def test_vm_creation_has_no_attached_service_account_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": _profile_values()}, directory)
            profile = load_profile("test", path)
        options = cloud_pipeline._profile_options(profile)
        self.assertIn("--no-service-account", options)
        self.assertIn("--boot-disk-auto-delete", options)
        self.assertNotIn("--scopes=https://www.googleapis.com/auth/cloud-platform", options)

    def test_firewall_rule_must_match_the_profile_before_reuse_or_delete(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": _profile_values()}, directory)
            profile = load_profile("test", path)
        rule = {
            "description": f"{cloud_pipeline.FIREWALL_MARKER}: test",
            "direction": "INGRESS",
            "disabled": False,
            "network": "https://compute.googleapis.com/compute/v1/projects/solar-demo-12345/global/networks/default",
            "sourceRanges": ["192.0.2.40/32"],
            "targetTags": [cloud_pipeline._target_tag(profile)],
            "allowed": [{"IPProtocol": "tcp", "ports": ["22"]}],
        }
        self.assertTrue(cloud_pipeline._firewall_matches_profile(profile, rule))
        rule["sourceRanges"] = ["0.0.0.0/0"]
        self.assertFalse(cloud_pipeline._firewall_matches_profile(profile, rule))

    def test_wrong_confirmation_fails_before_cloud_calls(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": _profile_values()}, directory)
            profile = load_profile("test", path)
        with patch.object(cloud_pipeline, "_cloud_preflight") as preflight:
            with self.assertRaisesRegex(RuntimeError, "requires --confirm"):
                cloud_pipeline._create(profile, "another/project/vm")
        preflight.assert_not_called()

    def test_cost_confirmation_decline_blocks_cloud_dispatch(self) -> None:
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as log_dir:
            path = self._write({"test": _profile_values()}, directory)
            with (
                patch.object(sys, "argv", [
                    "pipeline.py", "frankton_arm_lake", "--mode", "cloud",
                    "--profile", "test", "--profiles-file", str(path),
                ]),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", return_value="/usr/bin/git"),
                patch.object(cloud_pipeline, "_gcloud", return_value="/usr/bin/gcloud"),
                patch.object(cloud_pipeline, "_cloud_preflight", return_value="verified"),
                patch.object(sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value=""),
                patch.object(cloud_pipeline, "_cloud_action_preflight") as action_preflight,
                patch.object(cloud_pipeline, "_dispatch_cloud_action") as dispatch,
            ):
                self.assertEqual(cloud_pipeline.main(), 2)
            log = next(Path(log_dir).glob("*.log")).read_text(encoding="utf-8")
        self.assertIn("[QS-01] PASS Check local checkout and cloud profile", log)
        self.assertIn("[QS-02] PASS Check or install Google Cloud CLI", log)
        self.assertIn("[QS-03] PASS Check Google authentication and cloud target", log)
        self.assertIn("[QS-04] DECLINED Confirm estimated cloud cost", log)
        action_preflight.assert_not_called()
        dispatch.assert_not_called()

    def test_cost_confirmation_approval_dispatches_cloud_action(self) -> None:
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as log_dir:
            path = self._write({"test": _profile_values()}, directory)
            with (
                patch.object(sys, "argv", [
                    "pipeline.py", "frankton_arm_lake", "--mode", "cloud",
                    "--profile", "test", "--profiles-file", str(path),
                ]),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", return_value="/usr/bin/git"),
                patch.object(cloud_pipeline, "_gcloud", return_value="/usr/bin/gcloud"),
                patch.object(cloud_pipeline, "_cloud_preflight", return_value="verified"),
                patch.object(cloud_pipeline, "_cloud_action_preflight", return_value="ready"),
                patch.object(sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value="yes"),
                patch.object(cloud_pipeline, "_dispatch_cloud_action", return_value=0) as dispatch,
            ):
                self.assertEqual(cloud_pipeline.main(), 0)
            log = next(Path(log_dir).glob("*.log")).read_text(encoding="utf-8")
        self.assertIn("[QS-04] PASS Confirm estimated cloud cost", log)
        self.assertIn("[QS-05] PASS Check VM state and SSH readiness", log)
        self.assertIn("[QS-06] PASS Run cloud action: run", log)
        dispatch.assert_called_once()
        self.assertTrue(dispatch.call_args.kwargs["paid_referee"])

    def test_cloud_preflight_does_not_request_cost_approval(self) -> None:
        with tempfile.TemporaryDirectory() as directory, tempfile.TemporaryDirectory() as log_dir:
            path = self._write({"test": _profile_values()}, directory)
            with (
                patch.object(sys, "argv", [
                    "pipeline.py", "frankton_arm_lake", "--mode", "cloud",
                    "--profile", "test", "--profiles-file", str(path), "--cloud", "preflight",
                ]),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", return_value="/usr/bin/git"),
                patch.object(cloud_pipeline, "_gcloud", return_value="/usr/bin/gcloud"),
                patch.object(cloud_pipeline, "_cloud_preflight", return_value="verified"),
                patch.object(cloud_pipeline, "_confirm_cloud_cost") as confirm,
                patch.object(cloud_pipeline, "_cloud_action_preflight", return_value="not needed"),
                patch.object(cloud_pipeline, "_dispatch_cloud_action", return_value=0) as dispatch,
            ):
                self.assertEqual(cloud_pipeline.main(), 0)
            log = next(Path(log_dir).glob("*.log")).read_text(encoding="utf-8")
        confirm.assert_not_called()
        dispatch.assert_called_once()
        self.assertIn("[QS-04] PASS Confirm estimated cloud cost: This action does not", log)

    def test_missing_gcloud_can_be_installed_from_homebrew(self) -> None:
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(cloud_pipeline.platform, "system", return_value="Darwin"),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", side_effect=[None, "/brew", "/gcloud"]),
                patch.object(sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value="yes"),
                patch.object(
                    cloud_pipeline.subprocess,
                    "run",
                    return_value=cloud_pipeline.subprocess.CompletedProcess(
                        args=["/brew", "install", "--cask", "gcloud-cli"],
                        returncode=0, stdout="", stderr="",
                    ),
                ) as install,
            ):
                log = cloud_pipeline.CloudQuickstartLog()
                self.assertEqual(cloud_pipeline._gcloud(log), "/gcloud")
            install.assert_called_once_with(
                ["/brew", "install", "--cask", "gcloud-cli"],
                cwd=cloud_pipeline.ROOT,
                check=False,
                text=True,
                capture_output=True,
            )
            text = log.path.read_text(encoding="utf-8")
        self.assertIn("[QS-02] gcloud is missing; supported package manager available (Homebrew", text)
        self.assertIn("[QS-02] Installing Google Cloud CLI: Homebrew", text)

    def test_missing_gcloud_can_be_installed_with_apt_in_wsl_ubuntu(self) -> None:
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(cloud_pipeline.platform, "system", return_value="Linux"),
                patch.object(cloud_pipeline, "_linux_environment", return_value=("ubuntu", True)),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", side_effect=[None, "/usr/bin/apt-get", "/usr/bin/gcloud"]),
                patch.object(sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value="yes"),
                patch.object(
                    cloud_pipeline.subprocess,
                    "run",
                    return_value=cloud_pipeline.subprocess.CompletedProcess(
                        args=["bash", "-c", "installer"],
                        returncode=0, stdout="installed", stderr="",
                    ),
                ) as install,
            ):
                log = cloud_pipeline.CloudQuickstartLog()
                self.assertEqual(cloud_pipeline._gcloud(log), "/usr/bin/gcloud")
            install_args = install.call_args.args[0]
            self.assertEqual(install_args[:2], ["bash", "-c"])
            self.assertIn("packages.cloud.google.com/apt", install_args[2])
            self.assertIn("google-cloud-cli", install_args[2])
            self.assertTrue(install_args[2].startswith("set -euo pipefail"))
            text = log.path.read_text(encoding="utf-8")
        self.assertIn("[QS-02] Installing Google Cloud CLI: Ubuntu in WSL", text)
        self.assertIn("[QS-02] installed", text)

    def test_cloud_mode_without_profile_uses_configured_shared_build_defaults(self) -> None:
        defaults = cloud_pipeline._load_shared_cloud_config()
        preview_url = (
            "https://storage.googleapis.com/rewiring-solar-previews/"
            "devel/alice/rooftop-solar.html"
        )
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(sys, "argv", ["pipeline.py", "--mode", "cloud"]),
                patch.dict(os.environ, {"SOLAR_CLOUD_PROFILE": ""}),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", return_value="/usr/bin/git"),
                patch.object(cloud_pipeline, "_load_shared_cloud_config", return_value=defaults),
                patch.object(cloud_pipeline, "_gcloud", return_value="/usr/bin/gcloud"),
                patch.object(cloud_pipeline, "_shared_cloud_preflight", return_value="target verified"),
                patch.object(cloud_pipeline, "_shared_vm_readiness", return_value="ready"),
                patch.object(cloud_pipeline, "_github_alias", return_value="alice"),
                patch.object(
                    cloud_pipeline, "_run_shared_cloud_build",
                    return_value=("build and preview completed", preview_url),
                ) as run_build,
                patch.object(sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value="yes"),
                patch.object(cloud_pipeline.webbrowser, "open", return_value=True) as open_browser,
            ):
                self.assertEqual(cloud_pipeline.main(), 0)
            log = next(Path(log_dir).glob("*.log")).read_text(encoding="utf-8")
        run_args = run_build.call_args.args
        self.assertEqual(run_args[0]["project"], defaults["project"])
        self.assertEqual(run_args[0]["preview_user"], "alice")
        self.assertEqual(run_args[1], "queenstown-lakes-district/queenstown/sunshine-bay")
        self.assertIsInstance(run_args[2], cloud_pipeline.CloudQuickstartLog)
        self.assertIn("[QS-01] PASS Check local checkout and shared cloud defaults", log)
        self.assertIn("preview alias alice", log)
        self.assertIn("[QS-04] PASS Confirm estimated cloud cost: Human approval received;", log)
        self.assertIn("paid demolition referee approved", log)
        self.assertTrue(run_args[0]["paid_referee"])
        self.assertIn("[QS-06] PASS Build and publish developer preview", log)
        open_browser.assert_called_once_with(preview_url)

    def test_shared_build_publishes_and_opens_preview_by_default(self) -> None:
        preview_url = (
            "https://storage.googleapis.com/rewiring-solar-previews/"
            "devel/alice/rooftop-solar.html"
        )
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(
                    sys,
                    "argv",
                    ["pipeline.py", "--mode", "cloud"],
                ),
                patch.dict(os.environ, {"SOLAR_CLOUD_PROFILE": ""}),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", return_value="/usr/bin/git"),
                patch.object(
                    cloud_pipeline, "_load_shared_cloud_config",
                    return_value=cloud_pipeline._load_shared_cloud_config(),
                ),
                patch.object(cloud_pipeline, "_gcloud", return_value="/usr/bin/gcloud"),
                patch.object(cloud_pipeline, "_shared_cloud_preflight", return_value="verified"),
                patch.object(cloud_pipeline, "_shared_vm_readiness", return_value="ready"),
                patch.object(cloud_pipeline, "_github_alias", return_value="alice"),
                patch.object(
                    cloud_pipeline, "_run_shared_cloud_build",
                    return_value=("build and preview completed", preview_url),
                ) as run_build,
                patch.object(sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value="yes"),
                patch.object(cloud_pipeline.webbrowser, "open", return_value=True) as open_browser,
            ):
                self.assertEqual(cloud_pipeline.main(), 0)
        self.assertEqual(run_build.call_args.args[0]["preview_user"], "alice")
        open_browser.assert_called_once_with(preview_url)

    def test_shared_build_with_yes_runs_unattended_and_reports_gate_warning(self) -> None:
        preview_url = "https://storage.googleapis.com/rewiring-solar-previews/devel/alice/rooftop-solar.html"
        warning = f"{cloud_pipeline.GATE_WARNING_PREFIX} the deploy gate flagged items (flagged)"
        stderr = io.StringIO()
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(sys, "argv", ["pipeline.py", "--mode", "cloud", "--yes"]),
                patch.dict(os.environ, {"SOLAR_CLOUD_PROFILE": ""}),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", return_value="/usr/bin/git"),
                patch.object(cloud_pipeline, "_gcloud", return_value="/usr/bin/gcloud"),
                patch.object(cloud_pipeline, "_shared_cloud_preflight", return_value="verified"),
                patch.object(cloud_pipeline, "_shared_vm_readiness", return_value="ready"),
                patch.object(cloud_pipeline, "_github_alias", return_value="alice"),
                patch.object(cloud_pipeline, "_run_shared_cloud_build",
                             return_value=(warning, preview_url)) as run_build,
                patch.object(sys.stdin, "isatty", return_value=False),
                patch("builtins.input", side_effect=AssertionError("prompted")),
                patch.object(sys, "stderr", stderr),
                patch.object(cloud_pipeline.webbrowser, "open", return_value=True),
            ):
                self.assertEqual(cloud_pipeline.main(), 0)
            log = next(Path(log_dir).glob("*.log")).read_text(encoding="utf-8")
        self.assertIn("[QS-04] PASS Confirm estimated cloud cost: Approved without a prompt by --yes", log)
        self.assertIn("paid demolition referee skipped", log)
        self.assertFalse(run_build.call_args.args[0]["paid_referee"])
        self.assertFalse(run_build.call_args.args[0]["interactive"])
        self.assertIn(warning, stderr.getvalue())

    def test_shared_build_passes_github_alias_to_remote_publisher(self) -> None:
        config = cloud_pipeline._load_shared_cloud_config()
        config["preview_user"] = "alice"
        expected_url = (
            "https://storage.googleapis.com/rewiring-solar-previews/"
            "devel/alice/rooftop-solar.html"
        )
        process = MagicMock()
        process.stdout = io.StringIO(f"GATE_RESULT=not-run\nPREVIEW_URL={expected_url}\n")
        process.wait.return_value = 0
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.subprocess, "Popen", return_value=process) as popen,
            ):
                log = cloud_pipeline.CloudQuickstartLog()
                result = cloud_pipeline._run_shared_cloud_build(
                    config, config["regions"], log,
                )
        command = popen.call_args.args[0]
        self.assertIn("--preview-user", command)
        self.assertEqual(command[command.index("--preview-user") + 1], "alice")
        self.assertEqual(result[1], expected_url)
        self.assertIn("production comparison was not run", result[0])

    def test_developer_command_forwards_pinned_sources_to_remote_build(self) -> None:
        from tools.pipeline_webui.cloud import cloud_command

        regions = ["christchurch-city/christchurch/edgeware", "christchurch-city/christchurch/papanui"]
        pins = {region: {"dsm_layer": 123194, "pointcloud_bulk_url": None}
                for region in regions}
        encoded = base64.b64encode(json.dumps(pins).encode()).decode()
        command = cloud_command("developer", sys.executable, regions, False, "selection-123")
        command.extend(["--survey-overrides-b64", encoded, "--no-pointcloud"])
        process = MagicMock()
        process.stdout = io.StringIO(
            "GATE_RESULT=not-run\n"
            "PREVIEW_URL=https://storage.googleapis.com/rewiring-solar-previews/"
            "devel/alice/rooftop-solar.html\n")
        process.wait.return_value = 0
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(sys, "argv", command[1:]),
                patch.dict(os.environ, {"SOLAR_CLOUD_PROFILE": ""}),
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.shutil, "which", return_value="/usr/bin/git"),
                patch.object(cloud_pipeline.subprocess, "run",
                             return_value=MagicMock(stdout=str(ROOT))),
                patch.object(cloud_pipeline.subprocess, "Popen", return_value=process) as popen,
                patch.object(cloud_pipeline, "_gcloud", return_value="/usr/bin/gcloud"),
                patch.object(cloud_pipeline, "_shared_cloud_preflight", return_value="verified"),
                patch.object(cloud_pipeline, "_shared_vm_readiness", return_value="ready"),
                patch.object(cloud_pipeline, "_github_alias", return_value="alice"),
            ):
                self.assertEqual(cloud_pipeline.main(), 0)
        remote_command = popen.call_args.args[0]
        self.assertEqual(remote_command[remote_command.index("--survey-overrides-b64") + 1], encoded)
        self.assertIn("--no-pointcloud", remote_command)
        self.assertIn("--fetch", remote_command)
        self.assertEqual(remote_command[remote_command.index("--candidate-selection-id") + 1],
                         "selection-123")

    def test_shared_build_rejects_bad_source_handoff_before_cloud_access(self) -> None:
        invalid = [
            ("--survey-overrides-b64", "not-base64"),
            ("--survey-overrides-b64", base64.b64encode(b'{"other": {}}').decode()),
            ("--survey-overrides-b64", base64.b64encode(b'{"pilot": null}').decode()),
        ]
        for option, value in invalid:
            with (
                self.subTest(value=value),
                patch.object(sys, "argv", ["pipeline.py", "pilot", "--mode", "cloud", option, value]),
                patch.dict(os.environ, {"SOLAR_CLOUD_PROFILE": ""}),
                patch.object(cloud_pipeline, "_gcloud") as gcloud,
                patch.object(sys, "stderr", io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as result:
                    cloud_pipeline.main()
                self.assertEqual(result.exception.code, 2)
                gcloud.assert_not_called()

    def test_source_handoff_options_are_rejected_outside_shared_build(self) -> None:
        for args in (["pilot", "--no-pointcloud"],
                     ["pilot", "--mode", "cloud", "--cloud", "preflight", "--no-pointcloud"],
                     ["pilot", "--mode", "cloud", "--profile", "test", "--no-pointcloud"]):
            with (
                self.subTest(args=args),
                patch.object(sys, "argv", ["pipeline.py", *args]),
                patch.dict(os.environ, {"SOLAR_CLOUD_PROFILE": ""}),
                patch.object(sys, "stderr", io.StringIO()),
            ):
                with self.assertRaises(SystemExit) as result:
                    cloud_pipeline.main()
                self.assertEqual(result.exception.code, 2)

    def test_shared_cloud_config_has_expected_project_vm_and_calculated_cost(self) -> None:
        values = cloud_pipeline._load_shared_cloud_config()
        self.assertEqual(values["project"], "solar-potential-map-512020")
        self.assertEqual(values["vm"], "claude-doing-things")
        self.assertEqual(values["zone"], "australia-southeast1-b")
        self.assertEqual(values["ssh_user"], "j")
        self.assertEqual(values["regions"], "queenstown-lakes-district/queenstown/sunshine-bay")
        import config as project_config
        self.assertEqual(project_config.CLOUD_SHARED_BUILD["local_region"],
                         "queenstown-lakes-district/queenstown/sunshine-bay")
        self.assertEqual(values["ref"], "main")
        estimate, basis = cloud_pipeline._shared_preview_cost(values)
        self.assertEqual(estimate, Decimal("5.00"))
        self.assertIn("compute NZD $1.92 (8 hours)", basis)
        self.assertIn("estimated public downloads NZD $2.40 (20 GB)", basis)

    def test_shared_cost_confirmation_shows_calculated_estimate(self) -> None:
        config = cloud_pipeline._load_shared_cloud_config()
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(sys.stdin, "isatty", return_value=True),
                patch("builtins.input", return_value="yes"),
            ):
                log = cloud_pipeline.CloudQuickstartLog()
                cloud_pipeline._confirm_shared_cloud_cost(config, log)
            content = log.path.read_text(encoding="utf-8")
        self.assertIn("Calculated estimate: NZD $5.00", content)
        self.assertIn("publish a public preview", content)
        self.assertIn("not a spending cap", content)

    def test_yes_accepts_logged_estimate_without_prompt_or_terminal(self) -> None:
        config = cloud_pipeline._load_shared_cloud_config()
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(sys.stdin, "isatty", return_value=False),
                patch("builtins.input", side_effect=AssertionError("prompted")),
            ):
                log = cloud_pipeline.CloudQuickstartLog()
                approval = cloud_pipeline._confirm_shared_cloud_cost(config, log, assume_yes=True)
            content = log.path.read_text(encoding="utf-8")
        self.assertEqual(approval, cloud_pipeline.COST_APPROVED_BY_FLAG)
        self.assertIn("Calculated estimate: NZD $5.00", content)
        self.assertIn("accepted by --yes", content)

    def test_cost_without_terminal_or_yes_declines_with_hint(self) -> None:
        config = cloud_pipeline._load_shared_cloud_config()
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(sys.stdin, "isatty", return_value=False),
            ):
                log = cloud_pipeline.CloudQuickstartLog()
                with self.assertRaisesRegex(RuntimeError, "pass --yes"):
                    cloud_pipeline._confirm_shared_cloud_cost(config, log)
                content = log.path.read_text(encoding="utf-8")
        self.assertIn("Calculated estimate: NZD $5.00", content)

    def test_yes_does_not_approve_paid_referee(self) -> None:
        parser = cloud_pipeline._argument_parser("frankton_arm_lake")
        with patch.object(cloud_pipeline.build_plan, "confirm_paid",
                          side_effect=AssertionError("asked")):
            self.assertFalse(cloud_pipeline._decide_paid_referee(parser.parse_args(["--yes"]), 1))
        self.assertTrue(cloud_pipeline._decide_paid_referee(
            parser.parse_args(["--yes", "--paid-referee"]), 1))

    def test_yes_and_interactive_are_exclusive(self) -> None:
        parser = cloud_pipeline._argument_parser("frankton_arm_lake")
        with patch.object(sys, "stderr", io.StringIO()), self.assertRaises(SystemExit):
            parser.parse_args(["--yes", "--interactive"])

    def test_yes_never_installs_missing_gcloud(self) -> None:
        with (
            patch.object(cloud_pipeline.platform, "system", return_value="Darwin"),
            patch.object(cloud_pipeline.shutil, "which", side_effect=[None, "/brew"]),
            patch.object(sys.stdin, "isatty", return_value=True),
            patch("builtins.input", side_effect=AssertionError("prompted")),
        ):
            with self.assertRaisesRegex(RuntimeError, "brew install --cask gcloud-cli"):
                cloud_pipeline._gcloud(None, allow_prompt=False)

    def _shared_build(self, output: str, **config_values: object) -> tuple[list[str], tuple[str, str | None]]:
        config = cloud_pipeline._load_shared_cloud_config()
        config["preview_user"] = "alice"
        config.update(config_values)
        process = MagicMock()
        process.stdout = io.StringIO(output)
        process.wait.return_value = 0
        with tempfile.TemporaryDirectory() as log_dir:
            with (
                patch.object(cloud_pipeline, "CLOUD_RUNS", Path(log_dir)),
                patch.object(cloud_pipeline.subprocess, "Popen", return_value=process) as popen,
            ):
                log = cloud_pipeline.CloudQuickstartLog()
                result = cloud_pipeline._run_shared_cloud_build(config, config["regions"], log)
        return popen.call_args.args[0], result

    def test_flagged_gate_warns_and_still_returns_preview(self) -> None:
        url = "https://storage.googleapis.com/rewiring-solar-previews/devel/alice/rooftop-solar.html"
        command, result = self._shared_build(f"GATE_RESULT=flagged\nPREVIEW_URL={url}\n")
        self.assertNotIn("--interactive", command)
        self.assertEqual(result[1], url)
        self.assertTrue(result[0].startswith(cloud_pipeline.GATE_WARNING_PREFIX))
        self.assertIn("without review", result[0])

    def test_interactive_is_passed_to_remote_build(self) -> None:
        url = "https://storage.googleapis.com/rewiring-solar-previews/devel/alice/rooftop-solar.html"
        command, result = self._shared_build(
            f"GATE_RESULT=pass\nPREVIEW_URL={url}\n", interactive=True)
        self.assertIn("--interactive", command)
        self.assertIn("preview was published", result[0])

    def test_developer_upload_launcher_does_not_require_preview(self) -> None:
        command, result = self._shared_build(
            "DEV_STAGE_RESULT_END=" + "a" * 64 + "\n",
            developer_upload="/tmp/approved.json", developer_upload_sha256="b" * 64)
        self.assertIn("--developer-upload", command)
        self.assertIn("--developer-upload-sha256", command)
        self.assertNotIn("--paid-referee", command)
        self.assertIsNone(result[1])
        self.assertIn("no preview or production release was changed", result[0])

    def test_github_alias_uses_authenticated_cli_login(self) -> None:
        completed = cloud_pipeline.subprocess.CompletedProcess(
            args=["gh", "api", "user"], returncode=0, stdout="Alice\n", stderr="",
        )
        with (
            patch.object(
                cloud_pipeline.shutil, "which",
                side_effect=[None, "/usr/bin/gh"],
            ),
            patch.object(cloud_pipeline.subprocess, "run", return_value=completed) as run,
        ):
            self.assertEqual(cloud_pipeline._github_alias(), "alice")
        self.assertEqual(run.call_args.args[0], [
            "/usr/bin/gh", "api", "user", "--jq", ".login",
        ])

    def test_github_alias_uses_existing_ssh_authentication_without_cli(self) -> None:
        completed = cloud_pipeline.subprocess.CompletedProcess(
            args=["ssh", "-T", "git@github.com"],
            returncode=1,
            stdout="",
            stderr="Hi Cameron-Shorter! You've successfully authenticated, but GitHub does not provide shell access.",
        )
        with (
            patch.object(
                cloud_pipeline.shutil, "which",
                side_effect=["/usr/bin/ssh", None],
            ),
            patch.object(cloud_pipeline.subprocess, "run", return_value=completed) as run,
        ):
            self.assertEqual(cloud_pipeline._github_alias(), "cameron-shorter")
        self.assertEqual(run.call_args.args[0], [
            "/usr/bin/ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10",
            "git@github.com",
        ])

    def test_github_alias_reports_setup_when_ssh_and_cli_are_unavailable(self) -> None:
        with patch.object(cloud_pipeline.shutil, "which", return_value=None):
            with self.assertRaisesRegex(RuntimeError, "Configure a GitHub SSH key"):
                cloud_pipeline._github_alias()

    def test_unsupported_linux_gcloud_error_has_official_install_instructions(self) -> None:
        with (
            patch.object(cloud_pipeline.platform, "system", return_value="Linux"),
            patch.object(cloud_pipeline, "_linux_environment", return_value=("fedora", False)),
            patch.object(cloud_pipeline.shutil, "which", side_effect=[None, None]),
        ):
            with self.assertRaisesRegex(
                RuntimeError,
                "Google Cloud CLI.*https://cloud.google.com/sdk/docs/install-sdk",
            ):
                cloud_pipeline._gcloud()

    def test_cleanup_refuses_unowned_instance(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": _profile_values()}, directory)
            profile = load_profile("test", path)
        instance = {
            "labels": {
                "purpose": "solar-quickstart",
                "created-by": "nz-solar-potential",
                "cloud-profile": "another-profile",
            }
        }
        with patch.object(cloud_pipeline, "_existing_instance", return_value=instance):
            with self.assertRaisesRegex(RuntimeError, "refusing to delete"):
                cloud_pipeline._delete(profile, profile.target)

    def test_queue_and_publisher_use_selected_profile_buckets(self) -> None:
        values = _profile_values()
        values["bucket"] = "gs://solar-test-data"
        values["build_prefix"] = "quickstart/build"
        values["tiles_bucket"] = "gs://solar-test-tiles"
        with tempfile.TemporaryDirectory() as directory:
            path = self._write({"test": values}, directory)
            with patch.dict(os.environ, {
                "SOLAR_CLOUD_PROFILE": "test",
                "SOLAR_CLOUD_PROFILES_FILE": str(path),
            }, clear=True):
                queue = importlib.import_module("src.gcs_queue")
                publisher = importlib.import_module("tools.publish_served")
                queue = importlib.reload(queue)
                publisher = importlib.reload(publisher)
                self.assertEqual(queue.BUCKET, "gs://solar-test-data")
                self.assertEqual(queue.PREFIX, "quickstart/build")
                self.assertEqual(publisher.BUCKET, "gs://solar-test-tiles")
                self.assertEqual(publisher.PUBLIC_BASE,
                                 "https://storage.googleapis.com/solar-test-tiles")


if __name__ == "__main__":
    unittest.main()
