"""Private cloud staging: immutable, resumable uploads verified without GCS credentials."""

import json
import base64
import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools.artifact_common import ArtifactError
from tools.cloud_staging import CloudStaging
from tools.regional_staging import StagingStore


class FakeGcloud:
    def __init__(self):
        self.objects = {}
        self.calls = []
        self.fail_once = False

    def __call__(self, command, **kwargs):
        self.calls.append(command)
        args = command[1:]
        if args[:2] == ["storage", "cp"]:
            if args[-2].startswith("gs://"):
                item = self.objects.get(args[-2])
                if item is None:
                    return subprocess.CompletedProcess(command, 1, "", "not found")
                Path(args[-1]).write_bytes(item["bytes"])
                return subprocess.CompletedProcess(command, 0, "", "")
            uri = args[-1]
            if self.fail_once and uri.endswith("summary.json"):
                self.fail_once = False
                return subprocess.CompletedProcess(command, 1, "", "interrupted")
            if uri in self.objects:
                return subprocess.CompletedProcess(command, 1, "", "already exists")
            local = Path(args[-2])
            content = local.read_bytes()
            metadata = next(arg.split("=", 2)[2] for arg in args if arg.startswith("--custom-metadata="))
            self.objects[uri] = {"bytes": content, "metadata": {"sha256": metadata},
                                 "md5Hash": base64.b64encode(hashlib.md5(content).digest()).decode()}
            return subprocess.CompletedProcess(command, 0, "", "")
        if args[:3] == ["storage", "objects", "describe"]:
            assert "--raw" in args
            uri = args[-1]
            item = self.objects.get(uri)
            if item is None:
                return subprocess.CompletedProcess(command, 1, "", "not found")
            return subprocess.CompletedProcess(command, 0, json.dumps({
                "size": str(len(item["bytes"])), "metadata": item["metadata"],
                "md5Hash": item["md5Hash"]}), "")
        if args[:2] == ["storage", "ls"]:
            assert args[-1].endswith("/**")
            prefix = args[-1].removesuffix("**")
            rows = sorted(uri for uri in self.objects if uri.startswith(prefix))
            return subprocess.CompletedProcess(command, 0, "".join(row + "\n" for row in rows), "")
        if args[:2] == ["storage", "cat"]:
            item = self.objects.get(args[-1])
            if item is None:
                return subprocess.CompletedProcess(command, 1, "", "not found")
            return subprocess.CompletedProcess(command, 0, item["bytes"].decode(), "")
        return subprocess.CompletedProcess(command, 1, "", f"unexpected command: {command}")


def _fixture(tmp):
    data = Path(tmp) / "data"
    source = data / "out" / "pilot"
    source.mkdir(parents=True)
    (source / "summary.json").write_text('{"region":"pilot"}')
    (source / "panel.pmtiles").write_bytes(b"fixture tile bytes")
    staging = StagingStore(data)
    staged = staging.stage("pilot")
    runner = FakeGcloud()
    cloud = CloudStaging(staging, "gs://private-test-bucket", {
        "egress_per_gb_nzd": "0.12", "storage_monthly_per_gb_nzd": "0.03",
        "round_up_nzd": "0.50",
    }, runner=runner, gcloud="/fake/gcloud")
    return staging, staged["staging_id"], cloud, runner


def test_quote_is_bound_to_verified_staged_inputs_and_cost():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, _ = _fixture(tmp)
        quote = cloud.estimate([identifier])
        assert quote["bucket"] == "gs://private-test-bucket"
        assert quote["staging"][0]["region_id"] == "pilot"
        assert quote["bytes"] > 0 and quote["cost_nzd"] == "0.50"
        assert "first 30 days" in quote["cost_basis"]
        assert "not a spending cap" in quote["cost_warning"]
        cloud.verify_quote([identifier], quote["quote_id"], quote["cost_nzd"])
        try:
            cloud.verify_quote([identifier], quote["quote_id"], "9.99")
        except ArtifactError as exc:
            assert "estimate the cloud push again" in str(exc)
        else:
            raise AssertionError("a changed cost was accepted")


def test_upload_is_idempotent_and_manifest_is_commit_marker():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, runner = _fixture(tmp)
        quote = cloud.estimate([identifier])
        progress = []
        result = cloud.submit([identifier], lambda phase, **state: progress.append((phase, state)))
        for step in ("before_manifest", "final"):
            counts = [state["verified_artifacts"] for phase, state in progress
                      if phase == "verifying_remote" and state.get("verification_step") == step]
            assert counts[0] == 0 and counts[-1] == 2
        submission = result["submissions"][0]
        assert submission["status"] == "complete"
        manifest_uri = f"{cloud.root}/{identifier}/manifest.json"
        assert manifest_uri in runner.objects
        assert len(runner.objects) == 3
        uploads = sum(command[1:3] == ["storage", "cp"] for command in runner.calls)
        again = cloud.submit([identifier])
        assert again["submissions"][0]["submission_id"] == identifier
        assert sum(command[1:3] == ["storage", "cp"] for command in runner.calls) == uploads
        assert quote["staging"][0]["manifest_sha256"] == submission["source_manifest_sha256"]


def test_interrupted_upload_resumes_and_remote_mismatch_is_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, runner = _fixture(tmp)
        runner.fail_once = True
        try:
            cloud.submit([identifier])
        except ArtifactError as exc:
            assert "Cloud upload failed" in str(exc)
        else:
            raise AssertionError("interrupted upload unexpectedly completed")
        assert not any(uri.endswith("/manifest.json") for uri in runner.objects)
        assert len(runner.objects) == 1
        assert cloud.submit([identifier])["submissions"][0]["status"] == "complete"

        object_uri = next(uri for uri in runner.objects if uri.endswith("panel.pmtiles"))
        runner.objects[object_uri]["metadata"]["sha256"] = "0" * 64
        try:
            cloud.submit([identifier])
        except ArtifactError as exc:
            assert "SHA-256 or MD5 differs" in str(exc)
        else:
            raise AssertionError("remote checksum mismatch was accepted")


def test_local_corruption_prevents_any_upload():
    with tempfile.TemporaryDirectory() as tmp:
        staging, identifier, cloud, runner = _fixture(tmp)
        (staging.artifacts_path(identifier) / "panel.pmtiles").write_bytes(b"changed")
        try:
            cloud.submit([identifier])
        except ArtifactError as exc:
            assert "verification failed" in str(exc)
        else:
            raise AssertionError("corrupted local staging was submitted")
        assert runner.calls == []


def test_cloud_catalog_lists_committed_manifests_and_reports_corruption():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, runner = _fixture(tmp)
        submitted = cloud.submit([identifier])["submissions"][0]
        # A partial upload without a manifest must not appear as a submission.
        runner.objects[f"{cloud.root}/{'f' * 32}/artifacts/partial"] = {"bytes": b"x"}
        progress = []
        catalog = cloud.catalog(progress=lambda **state: progress.append(state))
        assert progress == [{"completed": 0, "total": 1}, {"completed": 1, "total": 1}]
        summary = cloud.staging.verify(identifier)["summary"]
        assert catalog["submissions"] == [{
            "staging_id": identifier, "region_id": "pilot",
            "source_manifest_sha256": submitted["source_manifest_sha256"],
            "importable": True,
            "staged_at": cloud.staging.verify(identifier)["staged_at"],
            "bytes": submitted["bytes"], "artifact_count": submitted["artifact_count"],
            "summary": {key: summary.get(key) for key in
                        ("n", "n_est", "panel_count", "kwh", "built_at", "git", "centroid", "elevation",
                         "model", "assumptions")},
        }]
        assert not catalog["errors"]
        runner.objects[f"{cloud.root}/{identifier}/manifest.json"]["metadata"]["sha256"] = "0" * 64
        progress = []
        broken = cloud.catalog(progress=lambda **state: progress.append(state))
        assert progress == [{"completed": 0, "total": 1}, {"completed": 1, "total": 1}]
        assert not broken["submissions"] and broken["errors"][0]["staging_id"] == identifier
        assert "verified on import" in broken["verification"]
        failed = CloudStaging(cloud.staging, cloud.bucket, cloud.cost_model,
                              runner=lambda command, **kwargs: subprocess.CompletedProcess(command, 1, "", "denied"),
                              gcloud="/fake/gcloud")
        try:
            failed.catalog()
        except ArtifactError:
            pass
        else:
            raise AssertionError("failed inventory request was reported as empty")


def test_production_candidate_imports_pinned_cloud_copies_only_after_confirmation():
    from tools.cloud_release import ProductionCandidates
    from tools.local_releases import LocalReleases
    from test_local_releases import emitted, fixture_assembler

    with tempfile.TemporaryDirectory() as tmp:
        source = StagingStore(Path(tmp) / "producer" / "data")
        emitted(source.data, "pilot", "1")
        identifier = source.stage("pilot")["staging_id"]
        runner = FakeGcloud()
        producer = CloudStaging(source, "gs://private-test-bucket", {
            "egress_per_gb_nzd": "0.12", "storage_monthly_per_gb_nzd": "0.03",
            "round_up_nzd": "0.50",
        }, runner=runner, gcloud="/fake/gcloud")
        submitted = producer.submit([identifier])["submissions"][0]
        staging = StagingStore(Path(tmp) / "assembly" / "data")
        staging.data.mkdir(parents=True)
        receiver = CloudStaging(staging, producer.bucket, producer.cost_model,
                                runner=runner, gcloud="/fake/gcloud")
        class Remote:
            def live_published_regions(self):
                return {"data_base": "https://example.test/v1/", "data_version": "1",
                        "regions": ["pilot"]}

        service = ProductionCandidates(staging, LocalReleases(staging, assembler=fixture_assembler), Remote())
        selection = [{"staging_id": identifier,
                      "source_manifest_sha256": submitted["source_manifest_sha256"]}]
        before = len(runner.calls)
        for rows, approved in ((selection, False), (selection * 2, True),
                               ([{**selection[0], "source_manifest_sha256": "bad"}], True)):
            try:
                service.import_cloud(receiver, rows, approved)
            except ArtifactError:
                pass
            else:
                raise AssertionError("invalid or unconfirmed cloud import was accepted")
        assert len(runner.calls) == before
        ids = service.import_cloud(receiver, selection, True)
        plan = service.plan(ids)
        record = service.assemble(plan, ["pilot"])
        assert service.releases.verify(record["release_id"])["region_builds"]["pilot"]["staging_id"] == identifier
        assert service.releases.state()["active"] is None


def test_cloud_candidate_overlays_submission_and_carries_verified_live_regions():
    from tools.cloud_release import ProductionCandidates
    from tools.local_releases import LocalReleases
    from test_local_releases import emitted, fixture_assembler

    with tempfile.TemporaryDirectory() as tmp:
        source = StagingStore(Path(tmp) / "producer" / "data")
        emitted(source.data, "pilot", "1")
        identifier = source.stage("pilot")["staging_id"]
        runner = FakeGcloud()
        cost_model = {"egress_per_gb_nzd": "0.12", "storage_monthly_per_gb_nzd": "0.03",
                      "round_up_nzd": "0.50"}
        producer = CloudStaging(source, "gs://private-test-bucket", cost_model,
                                runner=runner, gcloud="/fake/gcloud")
        submitted = producer.submit([identifier])["submissions"][0]

        data = Path(tmp) / "assembly" / "data"
        staging = StagingStore(data)
        emitted(data, "other", "2")
        class Remote:
            def live_published_regions(self):
                return {"data_base": "https://example.test/v1/", "data_version": "1",
                        "regions": ["pilot", "other"], "checkout_matches_live": True}

            def published_region_summary(self, _base, region):
                raw = (data / "out" / region / "summary.json").read_bytes()
                return raw, json.loads(raw)

        cloud = CloudStaging(staging, producer.bucket, cost_model,
                             runner=runner, gcloud="/fake/gcloud")
        releases = LocalReleases(staging, data / "cloud_release_candidates",
                                 assembler=fixture_assembler)
        service = ProductionCandidates(staging, releases, Remote(), cloud)
        selections = [{"staging_id": identifier,
                       "source_manifest_sha256": submitted["source_manifest_sha256"]}]
        plan = service.plan_cloud(selections)
        assert plan["regions"]["pilot"]["kind"] == "submission"
        assert plan["regions"]["other"]["kind"] == "live-carry"
        assert plan["unverified_replacements"] == ["pilot"]
        assert plan["import_estimate"]["bytes"] == submitted["bytes"]
        assert plan["import_estimate"]["cost_nzd"] == "0.50"
        assert "not a spending cap" in plan["import_estimate"]["cost_warning"]

        record = service.assemble_cloud(plan, ["pilot"])
        candidate = releases.verify(record["release_id"])
        assert set(candidate["region_builds"]) == {"pilot", "other"}
        assert candidate["region_builds"]["pilot"]["manifest_sha256"] == submitted["source_manifest_sha256"]
        assert candidate["summaries"]["other"] == json.loads(
            (data / "out" / "other" / "summary.json").read_text())
        assert releases.state()["active"] is None


def test_developer_candidate_upload_is_bound_to_frozen_staging():
    from tools.regional_staging import manifest_hash

    with tempfile.TemporaryDirectory() as tmp:
        staging, identifier, cloud, runner = _fixture(tmp)
        candidate_id = "a" * 32
        document = {"target": "developer", "regions": ["pilot"],
                    "region_builds": {"pilot": {
                        "staging_id": identifier,
                        "manifest_sha256": manifest_hash(staging.root / identifier)}}}

        class Candidate:
            def verify(self, value):
                assert value == candidate_id
                return document

        candidates = Candidate()
        approved = cloud.candidate_quote(candidates, candidate_id)
        assert approved["regions"] == ["pilot"]
        assert approved["quote"]["staging"][0]["staging_id"] == identifier
        document["region_builds"]["pilot"]["manifest_sha256"] = "0" * 64
        try:
            cloud.submit_candidate(candidates, approved)
        except ArtifactError as exc:
            assert "differs from the Developer candidate" in str(exc)
        else:
            raise AssertionError("altered candidate was accepted")
        assert runner.calls == []
        document["region_builds"]["pilot"]["manifest_sha256"] = manifest_hash(staging.root / identifier)
        assert cloud.submit_candidate(candidates, approved)["submissions"][0]["status"] == "complete"
        document["target"] = "local"
        try:
            cloud.candidate_quote(candidates, candidate_id)
        except ArtifactError as exc:
            assert "Developer candidate" in str(exc)
        else:
            raise AssertionError("a local candidate was accepted as Developer output")

def test_developer_panel_snapshot_and_upload_revalidate_the_confirmed_copy():
    from tools import developer_staging as ds
    from tools.pipeline_webui import remote_source_catalog as transfer
    from tools.regional_staging import manifest_hash

    with tempfile.TemporaryDirectory() as tmp:
        staging, identifier, cloud, runner = _fixture(tmp)
        candidate_id = "a" * 32
        document = {"target": "developer", "regions": ["pilot"],
                    "region_builds": {"pilot": {"staging_id": identifier,
                        "manifest_sha256": manifest_hash(staging.root / identifier)}}}

        class Candidate:
            def verify(self, value):
                assert value == candidate_id
                return document

        candidates = Candidate()
        snapshot = ds.snapshot(candidates, cloud, candidate_id)
        lines = transfer.encode(snapshot, ds.CHUNK, ds.END)
        collector = transfer.Collector(ds.CHUNK, ds.END, ds.validate_snapshot)
        for line in lines:
            collector.accept("[QS-06] " + line)
        assert collector.result() == snapshot
        selection = ds.selection(snapshot, ["pilot"])
        for change in ({"upload_confirmed": False, "summary": selection},
                       {"upload_confirmed": True, "summary": {**selection, "bytes": selection["bytes"] + 1}},
                       {"upload_confirmed": True, "summary": {**selection, "destination": "gs://other/"}}):
            try:
                ds.upload(change, candidates, cloud)
            except ArtifactError:
                pass
            else:
                raise AssertionError("unapproved or changed upload accepted")
        document["region_builds"]["pilot"]["manifest_sha256"] = "0" * 64
        try:
            ds.upload({"upload_confirmed": True, "summary": selection}, candidates, cloud)
        except ArtifactError:
            pass
        else:
            raise AssertionError("changed candidate accepted")
        assert runner.calls == []
        document["region_builds"]["pilot"]["manifest_sha256"] = selection["staging"][0]["manifest_sha256"]
        result = ds.upload({"upload_confirmed": True, "summary": selection}, candidates, cloud)
        assert result["submissions"][0]["status"] == "complete"
        broken = transfer.Collector(ds.CHUNK, ds.END, ds.validate_snapshot)
        broken.accept(lines[0])
        try:
            broken.result()
        except ValueError:
            pass
        else:
            raise AssertionError("incomplete staging snapshot accepted")


def test_server_checksum_and_unexpected_objects_are_rejected():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, runner = _fixture(tmp)
        cloud.submit([identifier])
        object_uri = next(uri for uri in runner.objects if uri.endswith("panel.pmtiles"))
        runner.objects[object_uri]["md5Hash"] = "different"
        try:
            cloud.submit([identifier])
        except ArtifactError as exc:
            assert "verification failed" in str(exc)
        else:
            raise AssertionError("server checksum mismatch was accepted")
        runner.objects[object_uri]["md5Hash"] = base64.b64encode(
            hashlib.md5(runner.objects[object_uri]["bytes"]).digest()).decode()
        runner.objects[f"{cloud.root}/{identifier}/unexpected"] = {"bytes": b"", "metadata": {}}
        try:
            cloud.submit([identifier])
        except ArtifactError as exc:
            assert "unexpected objects" in str(exc)
        else:
            raise AssertionError("unexpected cloud object was accepted")


def test_import_verified_submission_without_changing_current_selection():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, runner = _fixture(Path(tmp) / "producer")
        result = cloud.submit([identifier])["submissions"][0]
        consumer = StagingStore(Path(tmp) / "consumer" / "data")
        receiver = CloudStaging(consumer, cloud.bucket, cloud.cost_model,
                                runner=runner, gcloud="/fake/gcloud")
        digest = result["source_manifest_sha256"]
        imported = receiver.import_submission(identifier, digest)
        assert imported["region_id"] == "pilot"
        assert consumer.verify(identifier) == imported
        assert consumer.current()["regions"] == {}
        assert receiver.import_submission(identifier, digest) == imported
        try:
            receiver.import_submission(identifier, "0" * 64)
        except ArtifactError as exc:
            assert "different manifest" in str(exc)
        else:
            raise AssertionError("different pinned manifest was accepted")


def test_import_rejects_partial_or_corrupted_submission():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, runner = _fixture(Path(tmp) / "producer")
        result = cloud.submit([identifier])["submissions"][0]
        consumer = StagingStore(Path(tmp) / "consumer" / "data")
        receiver = CloudStaging(consumer, cloud.bucket, cloud.cost_model,
                                runner=runner, gcloud="/fake/gcloud")
        uri = next(uri for uri in runner.objects if uri.endswith("panel.pmtiles"))
        runner.objects[uri]["bytes"] = b"corrupted"
        try:
            receiver.import_submission(identifier, result["source_manifest_sha256"])
        except ArtifactError as exc:
            assert "checksum differs" in str(exc)
        else:
            raise AssertionError("corrupted cloud artifact was accepted")
        assert not (consumer.root / identifier).exists()
        assert consumer.current()["regions"] == {}


def test_import_rejects_unsafe_paths_before_downloading_artifacts():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, runner = _fixture(Path(tmp) / "producer")
        cloud.submit([identifier])
        uri = f"{cloud.root}/{identifier}/manifest.json"
        remote = runner.objects[uri]
        submission = json.loads(remote["bytes"])
        source = submission["source_manifest"]
        source["artifacts"][0]["path"] = "../escape"
        submission["artifacts"] = source["artifacts"]
        source_bytes = json.dumps(source, indent=2).encode()
        digest = hashlib.sha256(source_bytes).hexdigest()
        submission["source_manifest_sha256"] = digest
        submission["source_manifest_base64"] = base64.b64encode(source_bytes).decode()
        remote["bytes"] = (json.dumps(submission, indent=2, sort_keys=True) + "\n").encode()
        consumer = StagingStore(Path(tmp) / "consumer" / "data")
        receiver = CloudStaging(consumer, cloud.bucket, cloud.cost_model,
                                runner=runner, gcloud="/fake/gcloud")
        before = len(runner.calls)
        try:
            receiver.import_submission(identifier, digest)
        except ArtifactError as exc:
            assert "Invalid cloud artifact inventory" in str(exc)
        else:
            raise AssertionError("unsafe cloud artifact path was accepted")
        assert all(call[1:3] != ["storage", "cp"] for call in runner.calls[before:])
        assert not (consumer.root / identifier).exists()


def test_imported_and_local_regions_assemble_together():
    from test_local_releases import emitted, fixture_assembler
    from tools.local_releases import LocalReleases

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        producer = StagingStore(root / "producer" / "data")
        emitted(producer.data, "remote", "1")
        remote_id = producer.stage("remote")["staging_id"]
        runner = FakeGcloud()
        cloud = CloudStaging(producer, "gs://private-test-bucket", {
            "egress_per_gb_nzd": "0.12", "storage_monthly_per_gb_nzd": "0.03",
            "round_up_nzd": "0.50",
        }, runner=runner, gcloud="/fake/gcloud")
        result = cloud.submit([remote_id])["submissions"][0]
        consumer = StagingStore(root / "consumer" / "data")
        emitted(consumer.data, "local", "2")
        local_id = consumer.stage("local")["staging_id"]
        receiver = CloudStaging(consumer, cloud.bucket, cloud.cost_model,
                                runner=runner, gcloud="/fake/gcloud")
        receiver.import_submission(remote_id, result["source_manifest_sha256"])
        store = LocalReleases(consumer, assembler=fixture_assembler)
        candidate = store.create([local_id, remote_id], 0)
        assert set(candidate["region_builds"]) == {"local", "remote"}
        assert store.verify(candidate["release_id"]) == candidate
        assert store.state()["active"] is None


def test_existing_legacy_cloud_submission_can_be_retried():
    with tempfile.TemporaryDirectory() as tmp:
        _, identifier, cloud, runner = _fixture(tmp)
        cloud.submit([identifier])
        uri = f"{cloud.root}/{identifier}/manifest.json"
        remote = runner.objects[uri]
        manifest = json.loads(remote["bytes"])
        del manifest["source_manifest_base64"]
        raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        remote["bytes"] = raw
        remote["metadata"]["sha256"] = hashlib.sha256(raw).hexdigest()
        remote["md5Hash"] = base64.b64encode(hashlib.md5(raw).digest()).decode()
        assert cloud.submit([identifier])["submissions"][0]["status"] == "complete"
        catalog = cloud.catalog()
        assert not catalog["errors"]
        assert catalog["submissions"][0]["region_id"] == "pilot"
        assert catalog["submissions"][0]["importable"] is False
        from tools.cloud_release import ProductionCandidates
        try:
            ProductionCandidates(cloud.staging, None, None, cloud).plan_cloud([{
                "staging_id": identifier, "source_manifest_sha256": manifest["source_manifest_sha256"]}])
        except ArtifactError as exc:
            assert "no original source manifest" in str(exc)
        else:
            raise AssertionError("legacy submission was accepted for a production candidate")
        consumer = StagingStore(Path(tmp) / "consumer" / "data")
        receiver = CloudStaging(consumer, cloud.bucket, cloud.cost_model,
                                runner=runner, gcloud="/fake/gcloud")
        digest = cloud.estimate([identifier])["staging"][0]["manifest_sha256"]
        try:
            receiver.import_submission(identifier, digest)
        except ArtifactError as exc:
            assert "original source manifest" in str(exc)
        else:
            raise AssertionError("legacy submission without original manifest was imported")
        assert not (consumer.root / identifier).exists()
        manifest["source_manifest"]["schema_version"] = 1
        raw = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        remote["bytes"] = raw
        remote["metadata"]["sha256"] = hashlib.sha256(raw).hexdigest()
        remote["md5Hash"] = base64.b64encode(hashlib.md5(raw).digest()).decode()
        assert cloud.catalog()["submissions"][0]["importable"] is False


def test_cli_refuses_noninteractive_cloud_operations():
    from tools import cloud_staging_cli
    from tools.regional_staging import manifest_hash

    with tempfile.TemporaryDirectory() as tmp:
        staging, identifier, cloud, runner = _fixture(tmp)
        candidate_id = "a" * 32
        candidate = {"target": "developer", "regions": ["pilot"],
                     "region_builds": {"pilot": {"staging_id": identifier,
                         "manifest_sha256": manifest_hash(staging.root / identifier)}}}
        class Candidates:
            def verify(self, value):
                assert value == candidate_id
                return candidate

        with patch.object(cloud_staging_cli, "CloudStaging", return_value=cloud), \
                patch.object(cloud_staging_cli, "CouncilCandidateStore", return_value=Candidates()), \
                patch.object(cloud_staging_cli.sys.stdin, "isatty", return_value=False):
            assert cloud_staging_cli.main(["upload", identifier]) == 1
            assert cloud_staging_cli.main(["upload-candidate", candidate_id]) == 1
            assert cloud_staging_cli.main(["import", identifier, "0" * 64]) == 1
        assert runner.calls == []


if __name__ == "__main__":
    test_quote_is_bound_to_verified_staged_inputs_and_cost()
    test_upload_is_idempotent_and_manifest_is_commit_marker()
    test_interrupted_upload_resumes_and_remote_mismatch_is_rejected()
    test_local_corruption_prevents_any_upload()
    test_cloud_catalog_lists_committed_manifests_and_reports_corruption()
    test_production_candidate_imports_pinned_cloud_copies_only_after_confirmation()
    test_cloud_candidate_overlays_submission_and_carries_verified_live_regions()
    test_developer_candidate_upload_is_bound_to_frozen_staging()
    test_developer_panel_snapshot_and_upload_revalidate_the_confirmed_copy()
    test_server_checksum_and_unexpected_objects_are_rejected()
    test_import_verified_submission_without_changing_current_selection()
    test_import_rejects_partial_or_corrupted_submission()
    test_import_rejects_unsafe_paths_before_downloading_artifacts()
    test_imported_and_local_regions_assemble_together()
    test_existing_legacy_cloud_submission_can_be_retried()
    test_cli_refuses_noninteractive_cloud_operations()
    print("cloud staging tests passed")