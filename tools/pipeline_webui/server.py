"""Local control server for the pipeline web panel (issue #12).

Serves the repository like tools/pipeline_serve.py (loopback only, byte
ranges for PMTiles, no dotfiles) and adds a JSON API under /api/. Every API
call except /api/health needs the per-launch token printed at start-up, sent
as the X-Pipeline-Token header (EventSource streams send it as ?token=,
because browsers cannot set headers there). POSTs must be JSON from this
server's own origin, so another page in the browser cannot start a build.

Three targets: local (this checkout), developer (shared VM, published to the
preview bucket under devel/<alias>/) and published (shared VM, then the deploy
gate, then the live site). Viewing developer and published regions reads
public bucket JSON; starting a cloud job needs an explicit cost-acknowledgment
checkbox plus the estimate's cloud cost echoed back, so a job can only start
against the cost shown.
"""

from __future__ import annotations

import argparse
import hmac
import http.server
import json
import threading
import secrets
import signal
import sys
import time
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Callable

from src import map_layer_catalog as MLC
from tools.pipeline_serve import RangeHandler
from tools.render_docs import render_docs
from tools.pipeline_webui import cloud as C
from tools import cloud_staging as CS
from tools.pipeline_webui import estimate as E
from tools.pipeline_webui import geo_worker as GW
from tools.pipeline_webui import grid_proxy as GP
from tools.pipeline_webui import locality_proxy as LP
from tools.pipeline_webui import national_catalog as NC
from tools.pipeline_webui import region_status as RS
from tools.pipeline_webui import region_catalog as RC
from tools.pipeline_webui import remote_catalog as RM
from tools.pipeline_webui import remote_source_catalog as RSC
from tools.pipeline_webui.artifacts import Artifacts
from tools.artifact_common import ArtifactError, artifact_id
from tools.regional_staging import StagingStore
from src.region_ids import is_grid_selection_id, validate
from tools.pipeline_webui.common import DATA, ROOT, git_short
from tools.pipeline_webui.jobs import JobError, JobManager, TERMINAL

DEFAULT_PORT = 8766
PUBLISHED_URL = "https://rewiring-nz.github.io/nz-solar-potential/"
MAX_BODY = 64 * 1024
STREAM_POLL_S = 0.5
STREAM_MAX_S = 6 * 3600


def covers(region: str, other: str) -> bool:
    """True when `other` is `region` or one of its grid cells."""
    return other == region or other.startswith(region + "/grid-")


def stage_refusal(app: "App", region: str) -> str | None:
    """Why `region` cannot be staged now, or None.

    Staging copies data/out/<region>, which only local builds write, so only
    the local lane's queued and running jobs block it. Cloud builds never
    change local outputs."""
    if is_grid_selection_id(region):
        return "Grid cells are local build pieces; stage whole regions only"
    if not (app.data / "out" / region / "summary.json").is_file():
        return f"{region} is not built"
    for job in app.jobs.queue()["local"]["jobs"]:
        if any(covers(region, r) for r in job.get("regions") or []):
            return f"{region} is in the build queue; stage it once its job finishes or is removed"
    row = RS.status(app.data, app.artifacts, use_cache=False)["regions"].get(region) or {}
    latest = row.get("latest_local_status")
    if latest not in (None, "succeeded"):
        return f"{region}'s latest local build {latest}; rebuild it first"
    if region in app.artifacts.staging_regions():
        return f"{region} is already being staged"
    return None


class App:
    """Everything a request handler needs, injectable for tests."""

    def __init__(self, token: str, data: Path = DATA, root: Path = ROOT, python: str = sys.executable,
                 api_key_fn: Callable[[], str] | None = None, http_get: Callable | None = None,
                 estimates: E.EstimateStore | None = None, jobs: JobManager | None = None,
                 cloud: C.Cloud | None = None, remote: RM.RemoteCatalog | None = None,
                 staging_root: Path | None = None,
                 release_root: Path | None = None):
        self.token = token
        self.data = Path(data)
        self.root = Path(root)
        self.python = python
        if api_key_fn is None:
            from tools.pipeline import _linz_key_value
            api_key_fn = _linz_key_value
        self.api_key_fn = api_key_fn
        self.http_get = http_get
        self.cloud = cloud or C.Cloud()
        self.remote = remote or RM.RemoteCatalog()
        self.estimates = estimates or E.EstimateStore(
            self.data, E.linz_size_lookup(api_key_fn),
            grid_lookup=lambda region, linz_id, grid_size: GP.grid_cells(
                region, linz_id, self.api_key(), self.http_get, grid_size),
            api_key_fn=self.api_key, cloud=self.cloud, web_native_default=True)

        def plan_default(region: str) -> dict:
            identifier = self.estimates.start([region], "local", background=False)
            return self.estimates.get(identifier)
        self.git = git_short(self.root)
        cloud_config = self.cloud.config()
        cloud_staging = CS.CloudStaging(
            StagingStore(self.data, staging_root), cloud_config["artifact_staging_bucket"],
            cloud_config["preview_cost_model"], gcloud=self.cloud.gcloud())
        self.artifacts = Artifacts(self.data, staging_root, release_root, self.root, python,
                                   cloud_staging=cloud_staging, remote=self.remote)
        self.jobs = jobs or JobManager(
            self.data, self.root, python,
            cloud_builder=C.cloud_command,
            cloud_env=lambda: C.cloud_env(self.cloud),
            candidate_store=self.artifacts.candidates)
        self.jobs.default_planner = plan_default
        # Held while checking and starting a staging copy or queueing a build,
        # so a region cannot be queued and staged at the same time.
        self.stage_gate = threading.Lock()
        self.catalog_refresher = NC.Refresher(self.data, self.api_key_fn, self.http_get)

    def api_key(self) -> str:
        key = self.api_key_fn()
        if not key:
            raise LP.LocalityError("LINZ_API_KEY is not set (environment, .env or Secret Manager)", 503)
        return key


class HttpError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


class WebHandler(RangeHandler):
    app: App  # set on the subclass made by make_server

    quiet = False
    # Local caches are listed only through the token-checked /api/layers here.
    local_catalog = False

    def log_message(self, fmt, *args):
        if self.quiet:
            return
        # Query strings can carry the token (?token= on streams); log paths only.
        if args and isinstance(args[0], str):
            args = (args[0].split("?", 1)[0],) + args[1:]
        super().log_message(fmt, *args)

    # Page code changes between reloads while developing; make browsers
    # revalidate it (a cheap 304 when unchanged) instead of guessing freshness.
    _REVALIDATE = (".html", ".js", ".css")

    def send_header(self, keyword, value):
        if keyword.lower() == "cache-control":
            self._cache_header_sent = True
        super().send_header(keyword, value)

    def end_headers(self) -> None:
        path = urllib.parse.urlsplit(self.path).path
        if not getattr(self, "_cache_header_sent", False) and path.endswith(self._REVALIDATE):
            self.send_header("Cache-Control", "no-cache")
        self._cache_header_sent = False
        super().end_headers()

    # ---- plumbing ------------------------------------------------------
    def _send_json(self, status: int, obj) -> None:
        body = json.dumps(obj, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if status >= 400:
            # A refused POST's body may be unread; close rather than parse it as a request.
            self.close_connection = True
            self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def _send_file_json(self, path: Path) -> None:
        if not path.is_file():
            raise HttpError(404, "no locality boundaries yet; refresh the national catalogue from Config")
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "application/geo+json")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authorised(self, query: dict) -> bool:
        sent = self.headers.get("X-Pipeline-Token") or (query.get("token") or [""])[0]
        return hmac.compare_digest(sent.encode(), self.app.token.encode())

    def _same_origin(self) -> bool:
        origin = self.headers.get("Origin")
        if not origin:
            return True
        host = self.headers.get("Host") or ""
        return origin in (f"http://{host}",)

    def _body(self) -> dict:
        ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if ctype != "application/json":
            raise HttpError(415, "send application/json")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise HttpError(400, "bad Content-Length") from None
        limit = (256 * 1024 if urllib.parse.urlsplit(self.path).path in {
            "/api/production-candidates/plan", "/api/production-candidates/cloud-plan"}
                 else MAX_BODY)
        if length > limit:
            raise HttpError(413, "request body too large")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except ValueError:
            raise HttpError(400, "body is not JSON") from None
        if not isinstance(body, dict):
            raise HttpError(400, "body must be a JSON object")
        return body

    def _api(self, method: str) -> None:
        url = urllib.parse.urlsplit(self.path)
        query = urllib.parse.parse_qs(url.query)
        parts = [urllib.parse.unquote(p) for p in url.path.split("/")[2:] if p]
        try:
            if parts == ["health"] and method == "GET":
                return self._send_json(200, self._health())
            if not self._authorised(query):
                raise HttpError(403, "missing or wrong token; open the link printed by tools/pipeline_web.py")
            if method == "POST" and not self._same_origin():
                raise HttpError(403, "cross-origin request refused")
            body = self._body() if method == "POST" else {}
            status, payload = self._route(method, parts, query, body)
            if payload is not None:
                self._send_json(status, payload)
        except HttpError as exc:
            self._send_json(exc.status, {"error": str(exc)})
        except (E.EstimateError, LP.LocalityError, JobError, ArtifactError, NC.CatalogError) as exc:
            self._send_json(exc.status, {"error": str(exc)})
        except Exception as exc:  # never echo text that could carry a keyed URL
            self._send_json(500, {"error": f"server error ({type(exc).__name__})"})

    # ---- routes --------------------------------------------------------
    def _health(self) -> dict:
        jobs = self.app.jobs
        lock_errors = jobs.recover_stale_workspace_locks()
        return {"ok": True, "git": self.app.git, "active_job": jobs.active,
                "active_jobs": jobs.active_jobs(),
                "workspace_lock": jobs.workspace_owner(recover=False) is not None
                                  and jobs.active is None,
                "workspace_lock_errors": lock_errors,
                "linz_key": bool(self.app.api_key_fn()), "max_regions": E.MAX_REGIONS}

    def _route(self, method: str, parts: list[str], query: dict, body: dict):
        app = self.app
        head = parts[0] if parts else ""
        if head == "catalog":
            if parts == ["catalog"] and method == "GET":
                catalog = NC.load(app.data)
                if catalog is None:
                    raise HttpError(404, "no national catalogue yet; refresh it from Config")
                return 200, catalog
            if parts == ["catalog", "geometry"] and method == "GET":
                self._send_file_json(NC.geometry_path(app.data))
                return 200, None
            if parts == ["catalog", "refresh"]:
                if method == "POST":
                    return 202, app.catalog_refresher.start()
                if method == "GET":
                    return 200, app.catalog_refresher.status()
            if parts == ["catalog", "status"] and method == "GET":
                return 200, RS.status(app.data, app.artifacts)
        if head == "releases":
            if len(parts) == 1 and method == "GET":
                return 200, app.artifacts.releases.list()
            if parts == ["releases", "readiness"] and method == "GET":
                try:
                    return 200, RS.release_readiness(app.data, app.artifacts, app.jobs, app.remote)
                except (OSError, ValueError) as exc:
                    raise HttpError(503, f"Production baseline unavailable: {type(exc).__name__}") from exc
            if len(parts) == 4 and parts[1] == "incomplete" and parts[3] == "log" and method == "GET":
                return 200, app.artifacts.releases.incomplete_log(parts[2])
            actions = {"create", "verify", "compare", "approve", "activate", "publish", "rollback", "policy", "cleanup"}
            if len(parts) == 2 and parts[1] in actions and method == "POST":
                return 202, app.artifacts.start(f"release_{parts[1]}", body)
        if head == "production-candidates" and len(parts) == 2 and method == "POST":
            actions = {"cloud-plan": "production_cloud_plan",
                       "cloud-assemble": "production_cloud_assemble",
                       "plan": "production_plan", "assemble": "production_assemble",
                       "review": "production_review",
                       "gate": "production_gate", "verify": "production_verify"}
            if parts[1] in actions:
                return 202, app.artifacts.start(actions[parts[1]], body)
        if head == "candidates":
            if parts == ["candidates"] and method == "GET":
                return 200, {"candidates": app.artifacts.candidates.list()}
            if len(parts) == 2 and method == "GET":
                identifier = artifact_id(parts[1])
                return 200, {"candidate": app.artifacts.candidates.manifest(identifier),
                             "preview_url":
                                 f"/council-candidates/{identifier}/rooftop-solar.html"}
            if (len(parts) == 4 and parts[1] == "incomplete"
                    and parts[3] == "log" and method == "GET"):
                return 200, app.artifacts.candidates.incomplete_log(parts[2])
        if head == "staging":
            if parts == ["staging"] and method == "GET":
                return 200, {"staged": app.artifacts.current_staging(),
                             "generation": app.artifacts.staging.current()["generation"]}
            if parts == ["staging", "copies"] and method == "GET":
                return 200, {"copies": app.artifacts.staging.list(),
                             "cloud_destination": app.artifacts.cloud_staging.root}
            if parts == ["staging", "cloud-import"] and method == "POST":
                return 202, app.artifacts.start("cloud_import", body)
            if parts == ["staging", "cloud-catalog"] and method == "POST":
                return 202, app.artifacts.start("cloud_catalog", body)
            if parts in (["staging", "developer-summary"], ["staging", "developer-submit"]) and method == "POST":
                selected = app.jobs.developer_staging_summary(body.get("regions"))
                cost = app.cloud.cost("developer-staging", None)
                blockers, _ = app.cloud.developer_blockers()
                if blockers:
                    raise HttpError(409, " ".join(blockers))
                if parts[-1] == "developer-summary":
                    return 200, {**selected, "cloud": cost}
                if body.get("upload_confirmed") is not True:
                    raise HttpError(400, "Confirm the upload in the batch summary")
                if body.get("vm_cost_confirmation") != "yes":
                    raise HttpError(400, "Type yes to approve the displayed VM cost")
                if body.get("selection") != selected or body.get("cloud") != cost:
                    raise HttpError(409, "The candidate or VM estimate changed; review the upload again")
                job_id = app.jobs.start_developer_staging(selected["summary"], cost)
                return 202, {"job_id": job_id, "status": "queued"}
            if parts in (["staging", "build-summary"], ["staging", "build-submit"]) and method == "POST":
                regions = body.get("regions")
                try:
                    summary = app.artifacts.cloud_staging.build_upload_summary(regions)
                    with app.stage_gate:
                        for region in regions:
                            refusal = stage_refusal(app, region)
                            if refusal:
                                raise ArtifactError(refusal, 409)
                        if parts[-1] == "build-summary":
                            return 200, summary
                        if body.get("upload_confirmed") is not True:
                            raise ArtifactError("Confirm the upload in the batch summary", 400)
                        if body.get("upload_summary") != summary:
                            raise ArtifactError("Build outputs changed after confirmation; review the upload again", 409)
                        return 202, app.artifacts.start("cloud_submit_builds", {
                            "regions": regions, "upload_confirmed": True, "upload_summary": summary})
                except ArtifactError as exc:
                    raise HttpError(exc.status, str(exc)) from exc
            if parts == ["staging", "cloud-summary"] and method == "POST":
                try:
                    return 200, app.artifacts.cloud_staging.upload_summary(body.get("staging_ids"))
                except ArtifactError as exc:
                    raise HttpError(exc.status, str(exc)) from exc
            if parts == ["staging", "cloud-estimate"] and method == "POST":
                try:
                    return 200, app.artifacts.cloud_staging.estimate(body.get("staging_ids"))
                except ArtifactError as exc:
                    raise HttpError(exc.status, str(exc)) from exc
            if parts == ["staging", "cloud-submit"] and method == "POST":
                if body.get("upload_confirmed") is not True:
                    raise HttpError(400, "confirm the upload in the batch summary")
                try:
                    summary = app.artifacts.cloud_staging.upload_summary(body.get("staging_ids"))
                    value = {"staging_ids": [item["staging_id"] for item in summary["staging"]],
                             "upload_confirmed": True, "upload_summary": summary}
                    return 202, app.artifacts.start("cloud_submit", value)
                except (ArtifactError, KeyError) as exc:
                    status = exc.status if isinstance(exc, ArtifactError) else 400
                    raise HttpError(status, str(exc)) from exc
            if parts == ["staging"] and method == "POST":
                regions = body.get("regions")
                single = regions is None
                if single:
                    regions = [body.get("region")]
                if not isinstance(regions, list) or not regions or len(regions) > 100:
                    raise HttpError(400, "select between one and 100 regions")
                if any(not isinstance(region, str) for region in regions):
                    raise HttpError(400, "region IDs must be text")
                if len(set(regions)) != len(regions):
                    raise HttpError(400, "a region was selected more than once")
                for region in regions:
                    try:
                        validate(region)
                    except (TypeError, ValueError) as exc:
                        raise HttpError(400, str(exc)) from exc
                with app.stage_gate:
                    for region in regions:
                        refusal = stage_refusal(app, region)
                        if refusal:
                            raise HttpError(409, refusal)
                    if single:
                        return 202, app.artifacts.start("stage", regions[0])
                    return 202, app.artifacts.start("stage_batch", {"regions": regions})
            if len(parts) == 3 and parts[2] == "verify" and method == "POST":
                return 202, app.artifacts.start("verify_staged", artifact_id(parts[1]))
        if head == "operations" and method == "GET":
            if len(parts) == 1:
                if (query.get("view") or [""])[0] == "tasks":
                    return 200, {"operations": app.artifacts.task_operations()}
                return 200, {"operations": app.artifacts.cloud_operations()}
            if len(parts) == 2:
                return 200, app.artifacts.get(parts[1])
        if head == "layers" and method == "GET" and len(parts) == 1:
            source = (query.get("source") or ["local"])[0]
            if source == "local":
                return 200, GW.run(["catalog", str(app.data)])
            if source == "developer":
                try:
                    return 200, RSC.load(app.data) or MLC.unavailable_catalog(source)
                except ValueError as exc:
                    catalog = MLC.unavailable_catalog(source)
                    catalog["warnings"].append(str(exc))
                    return 200, catalog
            if source == "published":
                return 200, MLC.unavailable_catalog(source)
            raise HttpError(400, "source must be local, developer or published")
        if head == "regions" and method == "GET":
            source = (query.get("source") or ["local"])[0]
            if source != "local":
                if len(parts) != 1 or source not in RM.SOURCES:
                    raise HttpError(400, "source must be local, developer or published")
                return 200, app.remote.get(source, refresh=(query.get("refresh") or [""])[0] == "1")
            if len(parts) == 1:
                return 200, RC.catalog(app.data)
            detail = RC.region_detail("/".join(parts[1:]), app.data)
            if detail is None:
                raise HttpError(404, "unknown region")
            return 200, detail
        if head == "localities" and method == "GET":
            if parts[1:] == ["search"]:
                return 200, {"results": LP.search((query.get("q") or [""])[0], app.api_key(),
                                                  app.http_get)}
            if parts[1:] == ["feature"]:
                return 200, LP.feature_for_region((query.get("region") or [""])[0],
                                                  app.api_key(), app.data, app.http_get)
            if len(parts) == 1:
                bbox = LP.parse_bbox((query.get("bbox") or [""])[0])
                return 200, LP.localities_in_bbox(bbox, app.api_key(), app.data, app.http_get)
        if head == "grid-cells" and method == "GET" and len(parts) == 1:
            region = (query.get("region") or [""])[0]
            linz_id = (query.get("linz_id") or [""])[0]
            grid_size = (query.get("grid_size") or ["4"])[0]
            return 200, GP.grid_cells(region, linz_id, app.api_key(), app.http_get,
                                      grid_size, app.data)
        if head == "estimate":
            if method == "POST" and len(parts) == 1:
                estimate_id = app.estimates.start(
                    body.get("regions"), body.get("target", "local"),
                    selection=body.get("selection"),
                    include_imagery=body.get("include_imagery", True),
                    paid_referee=body.get("paid_referee", False),
                    existing_raster_policy=body.get("existing_raster_policy", "reuse_valid"),
                    imagery_choices=body.get("imagery_choices"))
                return 202, {"estimate_id": estimate_id, "status": "pending"}
            if method == "GET" and len(parts) == 2:
                return 200, app.estimates.get(parts[1])
        if parts == ["raster-preview"] and method == "POST":
            preview_id = app.estimates.start_dsm_preview(body.get("estimate_ids"))
            return 202, {"estimate_id": preview_id, "status": "pending"}
        if parts == ["imagery-preview"] and method == "POST":
            preview_id = app.estimates.start_imagery_preview(
                body.get("estimate_ids"), body.get("refresh", False))
            return 202, {"estimate_id": preview_id, "status": "pending"}
        if parts == ["dsm-view"] and method == "POST":
            preview_id = app.estimates.start_dsm_view(body.get("bbox"), body.get("refresh", False),
                                                      body.get("offset", 0))
            return 202, {"estimate_id": preview_id, "status": "pending"}
        if head == "dsm-view" and len(parts) == 2 and method == "GET":
            return 200, app.estimates.get_dsm_view(parts[1])
        if head == "queue" and method == "GET" and len(parts) == 1:
            return 200, {"lanes": app.jobs.queue()}
        if parts == ["cloud", "status"] and method == "GET":
            # gcloud describe only: free, and never starts the VM.
            status = app.cloud.vm_status(refresh=(query.get("refresh") or [""])[0] == "1")
            cfg = app.cloud.config()
            return 200, {**status, "ref": cfg["ref"],
                         "preview_bucket": cfg["preview_bucket"],
                         "busy_with": app.jobs.active_jobs().get("cloud")}
        if head == "jobs":
            if parts == ["jobs", "selection"] and method == "POST":
                return 202, self._start_selection_job(body)
            if parts == ["jobs", "defaults"] and method == "POST":
                allowed = {
                    "regions", "candidate_selection_id",
                    "candidate_regions", "candidate_finalizer",
                }
                if not set(body).issubset(allowed):
                    raise HttpError(400, "default local jobs received an unsupported field")
                regions = body.get("regions")
                if not isinstance(regions, list) or not regions or len(regions) > 100:
                    raise HttpError(400, "select between one and 100 areas")
                if len({region for region in regions if isinstance(region, str)}) != len(regions):
                    raise HttpError(400, "area IDs must be unique text")
                for region in regions:
                    try:
                        validate(region)
                    except ValueError as exc:
                        raise HttpError(400, str(exc)) from exc
                with app.stage_gate:
                    staging = app.artifacts.staging_regions()
                    eligible = [region for region in regions
                                if not any(covers(area, region) for area in staging)]
                    skipped = [region for region in regions if region not in eligible]
                    selection = None
                    if body.get("candidate_selection_id"):
                        candidate_regions = body.get("candidate_regions")
                        if not candidate_regions and not body.get("candidate_finalizer"):
                            candidate_regions = list(regions)
                        if type(body.get("candidate_finalizer", False)) is not bool:
                            raise HttpError(400, "candidate finalizer must be true or false")
                        selection = {
                            "candidate_selection_id": body["candidate_selection_id"],
                            "candidate_regions": candidate_regions,
                            "candidate_finalizer": bool(body.get("candidate_finalizer")),
                        }
                        if (not isinstance(body["candidate_selection_id"], str)
                                or not isinstance(candidate_regions, list)):
                            raise HttpError(400, "candidate selection metadata is invalid")
                    result = (
                        app.jobs.start_defaults(eligible, selection)
                        if eligible else {"job_ids": [], "skipped": []}
                    )
                    result["skipped"].extend(skipped)
                RS.invalidate()
                return 202, result
            if len(parts) == 1 and method == "GET":
                return 200, {"jobs": app.jobs.list(), "active_job": app.jobs.active,
                             "active_jobs": app.jobs.active_jobs()}
            if len(parts) == 1 and method == "POST":
                return 202, self._start_job(body)
            if len(parts) == 2 and method == "GET":
                return 200, app.jobs.view(parts[1])
            if len(parts) == 3 and parts[2] == "log" and method == "GET":
                try:
                    offset = int((query.get("offset") or ["0"])[0])
                except ValueError:
                    raise HttpError(400, "offset must be an integer") from None
                return 200, app.jobs.log(parts[1], offset)
            if len(parts) == 3 and parts[2] == "stream" and method == "GET":
                self._stream(parts[1])
                return 200, None
            if len(parts) == 3 and parts[2] == "cancel" and method == "POST":
                region = body.get("region")
                if region is not None and not isinstance(region, str):
                    raise HttpError(400, "region must be a string")
                app.jobs.cancel(parts[1], region)
                return 202, {"job_id": parts[1], "status": "cancelling"}
        raise HttpError(404, "no such API route")

    def _start_job(self, body: dict) -> dict:
        supplied = body.get("estimate_record")
        record = (dict(supplied) if isinstance(supplied, dict)
                  else dict(self.app.estimates.usable(str(body.get("estimate_id") or ""))))
        for key in ("candidate_selection_id", "candidate_regions", "candidate_finalizer"):
            if key in body:
                record[key] = body[key]
        if record.get("candidate_selection_id"):
            if record.get("target") not in {"local", "developer"}:
                raise HttpError(400, "candidate generation is available for Local and Developer builds")
            candidate_regions = record.get("candidate_regions")
            if not candidate_regions and not record.get("candidate_finalizer"):
                candidate_regions = [row.get("region") for row in record.get("regions") or []]
                record["candidate_regions"] = candidate_regions
            if not isinstance(candidate_regions, list) or not candidate_regions:
                raise HttpError(400, "candidate selection regions are required")
            if type(record.get("candidate_finalizer", False)) is not bool:
                raise HttpError(400, "candidate finalizer must be true or false")
            estimate_regions = {row.get("region") for row in record.get("regions") or []}
            if not estimate_regions.issubset(set(candidate_regions)):
                raise HttpError(409, "candidate selection does not contain this estimate")
        target = record.get("target", "local")
        if body.get("target", target) != target:
            raise HttpError(409, "the estimate was made for another target; estimate again")
        options = record.get("options") or {}
        paid = body.get("paid_referee", False)
        if not isinstance(paid, bool) or paid != options.get("paid_referee", False):
            raise HttpError(409, "the estimate's paid-extra choice changed; estimate again")
        if not isinstance(body.get("include_imagery", options.get("include_imagery", True)), bool) \
                or body.get("include_imagery", options.get("include_imagery", True)) != \
                options.get("include_imagery", True):
            raise HttpError(409, "the estimate's source choices changed; estimate again")
        if target != "local":
            cloud = record.get("cloud") or {}
            if body.get("cloud_cost_acknowledged") is not True:
                raise HttpError(400, "acknowledge the cloud cost shown in the estimate")
            if not cloud.get("cost_nzd") or str(body.get("cost_nzd")) != str(cloud["cost_nzd"]):
                raise HttpError(400, "confirm the cloud cost shown in the estimate")
        if target == "developer" and record.get("raster_plan") is None and not record.get("developer_plans"):
            raise HttpError(409, "the Developer estimate has no approved source plan; estimate again")
        if target == "published":
            # The checkout can change after the estimate; remote_build.sh commits and pushes main.
            blockers = self.app.cloud.publish_blockers()
            if blockers:
                raise HttpError(409, "cannot publish: " + " ".join(blockers))
        with self.app.stage_gate:
            if target == "local":
                staging = self.app.artifacts.staging_regions()
                busy = [r["region"] for r in record.get("regions") or []
                        if any(covers(s, r["region"]) for s in staging)]
                if busy:
                    raise HttpError(409, f"{busy[0]} is being staged; queue it once staging finishes")
            workers = body.get("workers", 1)
            if type(workers) is not int or not 1 <= workers <= 32:
                raise HttpError(400, "workers must be between 1 and 32")
            if target != "local" and workers != 1:
                raise HttpError(400, "concurrent workers are available for local builds only")
            job_ids = self.app.jobs.start_batch(
                record, paid_referee=paid, workers=workers,
                cloud_cost_acknowledged=(target == "local"
                                         or body.get("cloud_cost_acknowledged") is True))
        RC.invalidate()
        RS.invalidate()
        return {"job_id": job_ids[0], "job_ids": job_ids, "status": "queued"}

    def _start_selection_job(self, body: dict) -> dict:
        identifiers = body.get("estimate_ids")
        if (not isinstance(identifiers, list) or not identifiers
                or any(not isinstance(item, str) for item in identifiers)):
            raise HttpError(400, "provide estimate IDs for the selected set")
        estimates = [self.app.estimates.usable(item) for item in identifiers]
        targets = {item.get("target") for item in estimates}
        if targets != {"developer"}:
            raise HttpError(400, "aggregate selection jobs currently support Developer builds")
        options = [item.get("options") or {} for item in estimates]
        if any(option != options[0] for option in options):
            raise HttpError(409, "the selected estimates use different build options; estimate again")
        rows = [row for item in estimates for row in (item.get("regions") or [])]
        if not rows:
            raise HttpError(409, "the selected set has no startable regions")
        regions = [validate(row["region"]) for row in rows]
        if len(set(regions)) != len(regions):
            raise HttpError(409, "the selected set contains a duplicate region")
        from src.raster_plan_handoff import plan_for_regions
        try:
            developer_plans = {
                row["region"]: plan_for_regions(item["raster_plan"], [row["region"]])
                for item in estimates for row in item["regions"]
            }
        except (KeyError, TypeError, ValueError) as exc:
            raise HttpError(409, f"the selected source plans are invalid; estimate again: {exc}") from exc
        candidate_selection_id = body.get("candidate_selection_id")
        candidate_regions = body.get("candidate_regions") or regions
        if not isinstance(candidate_selection_id, str) or not candidate_selection_id:
            raise HttpError(400, "candidate selection ID is required")
        if set(validate(region) for region in candidate_regions) != set(regions):
            raise HttpError(409, "candidate regions no longer match the estimates; estimate again")
        cost_nzd = sum(float((item.get("cloud") or {}).get("cost_nzd") or 0) for item in estimates)
        cloud = dict(estimates[0].get("cloud") or {})
        cloud["cost_nzd"] = f"{cost_nzd:.2f}"
        cloud["cost_text"] = (
            f"Estimated Google Cloud cost: up to NZD {cost_nzd:.2f} for the selected "
            f"Developer candidate across {len(estimates)} estimate batch(es). "
            "This is an estimate, not a spending cap; actual charges can be higher.")
        cloud["cost_basis"] = (
            "Conservative sum of the displayed per-batch Developer estimates; "
            "the selected locality set runs as one shared-VM operation.")
        aggregate = {
            **dict(estimates[0]),
            "regions": rows,
            "options": options[0],
            "totals": {
                key: sum(float((item.get("totals") or {}).get(key) or 0) for item in estimates)
                for key in ("buildings", "download_gb", "download_s",
                            "compute_s", "total_s", "disk_gb")
            },
            "cloud": cloud,
            "candidate_selection_id": candidate_selection_id,
            "candidate_regions": list(candidate_regions),
            "candidate_finalizer": True,
            "developer_plans": developer_plans,
        }
        return self._start_job({
            **body,
            "estimate_record": aggregate,
            "target": "developer",
            "workers": 1,
            "include_imagery": options[0].get("include_imagery", True),
            "paid_referee": options[0].get("paid_referee", False),
            "cost_nzd": cloud["cost_nzd"],
        })

    def _stream(self, job_id: str) -> None:
        """Server-sent events: `log` chunks, then `status` when anything changes."""
        jobs = self.app.jobs
        jobs.load(job_id)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            offset = int(self.headers.get("Last-Event-ID") or 0)
        except ValueError:
            offset = 0
        last_status = None
        deadline = time.monotonic() + STREAM_MAX_S
        try:
            while time.monotonic() < deadline:
                chunk = jobs.log(job_id, offset)
                if chunk["text"]:
                    offset = chunk["next_offset"]
                    data = "\n".join("data: " + line for line in chunk["text"].split("\n"))
                    self.wfile.write(f"id: {offset}\nevent: log\n{data}\n\n".encode("utf-8"))
                view = jobs.view(job_id)
                summary = json.dumps({k: view.get(k) for k in
                                      ("status", "progress", "progress_known", "eta_s", "eta_overdue",
                                       "elapsed_s", "last_activity_at", "current_stage",
                                       "current_region", "area_number", "current_index", "runs",
                                       "final_combine", "waiting", "queue_position",
                                       "preview_url", "candidate", "candidate_preview_url",
                                       "gate_result", "published_version", "error",
                                       "reports")},
                                     default=str)
                if summary != last_status:
                    last_status = summary
                    self.wfile.write(f"event: status\ndata: {summary}\n\n".encode("utf-8"))
                self.wfile.flush()
                if chunk["eof"] and view.get("status") in TERMINAL:
                    self.wfile.write(b"event: end\ndata: {}\n\n")
                    self.wfile.flush()
                    RC.invalidate()
                    RS.invalidate()
                    return
                if not chunk["text"]:
                    time.sleep(STREAM_POLL_S)
        except (BrokenPipeError, ConnectionResetError):
            return

    # ---- verbs ---------------------------------------------------------
    def _local_release(self, head_only: bool = False) -> bool:
        path = urllib.parse.urlsplit(self.path).path
        if (path not in ("/local-deploy", "/local-deploy/") and not path.startswith("/local-releases/")
                and not path.startswith("/production-candidates/")):
            return False
        if self._refused():
            return True
        try:
            if path in ("/local-deploy", "/local-deploy/"):
                active = self.app.artifacts.releases.state()["active"]
                if not active:
                    raise HttpError(404, "No local release has been activated")
                self.send_response(302)
                self.send_header("Location", f"/local-releases/{active}/rooftop-solar.html")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return True
            parts = urllib.parse.unquote(path).split("/")
            identifier = artifact_id(parts[2])
            store = (self.app.artifacts.production.releases if parts[1] == "production-candidates"
                     else self.app.artifacts.releases)
            manifest = store.manifest(identifier)
            relative = "/".join(parts[3:]) or "rooftop-solar.html"
            if relative not in {item["path"] for item in manifest["site_inventory"]}:
                raise HttpError(404, "File is not part of this release")
            site = store.path(identifier) / "site"
            target = site / relative
            if any(p.is_symlink() for p in (target, *target.parents)) or not target.resolve().is_relative_to(site):
                raise HttpError(404, "Invalid release file")
            # A request handler is per connection, so changing its static root
            # cannot affect another client's release-pinned reads.
            previous_directory, previous_path = self.directory, self.path
            try:
                self.directory = str(site)
                self.path = "/" + relative
                if head_only:
                    super().do_HEAD()
                else:
                    super().do_GET()
            finally:
                self.directory, self.path = previous_directory, previous_path
        except (ArtifactError, HttpError, OSError, ValueError) as exc:
            self.send_error(getattr(exc, "status", 404), str(exc))
        return True

    def _local_candidate(self, head_only: bool = False) -> bool:
        path = urllib.parse.urlsplit(self.path).path
        if not path.startswith("/council-candidates/"):
            return False
        if self._refused():
            return True
        try:
            parts = urllib.parse.unquote(path).split("/")
            identifier = artifact_id(parts[2])
            manifest = self.app.artifacts.candidates.manifest(identifier)
            relative = "/".join(parts[3:]) or "rooftop-solar.html"
            if relative not in {item["path"] for item in manifest["site_inventory"]}:
                raise HttpError(404, "File is not part of this candidate")
            site = self.app.artifacts.candidates.path(identifier) / "site"
            target = site / relative
            if any(item.is_symlink() for item in (target, *target.parents)):
                raise HttpError(404, "Invalid candidate file")
            if not target.resolve().is_relative_to(site.resolve()):
                raise HttpError(404, "Invalid candidate file")
            previous_directory, previous_path = self.directory, self.path
            try:
                self.directory = str(site)
                self.path = "/" + relative
                if head_only:
                    super().do_HEAD()
                else:
                    super().do_GET()
            finally:
                self.directory, self.path = previous_directory, previous_path
        except (ArtifactError, HttpError, OSError, ValueError) as exc:
            self.send_error(getattr(exc, "status", 404), str(exc))
        return True

    def do_HEAD(self) -> None:
        if not self._local_candidate(head_only=True) and not self._local_release(head_only=True):
            super().do_HEAD()

    def do_GET(self) -> None:
        if self._local_candidate() or self._local_release():
            return
        if urllib.parse.urlsplit(self.path).path.startswith("/api/"):
            if not self._refused():
                self._api("GET")
            return
        super().do_GET()

    def do_POST(self) -> None:
        if self._refused():
            return
        if urllib.parse.urlsplit(self.path).path.startswith("/api/"):
            self._api("POST")
            return
        self.send_error(405)


def make_server(app: App, port: int = DEFAULT_PORT,
                quiet: bool = False) -> http.server.ThreadingHTTPServer:
    handler_cls = type("BoundWebHandler", (WebHandler,), {"app": app, "quiet": quiet})
    handler = lambda *a, **kw: handler_cls(*a, directory=str(app.root), **kw)
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    server.app = app
    return server


def port_owner(port: int) -> tuple[int, str] | None:
    """(pid, command line) of the process listening on a TCP port, if lsof can tell."""
    import subprocess
    try:
        found = subprocess.run(["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
                               capture_output=True, text=True, timeout=10, check=False)
        pid = int(found.stdout.split()[0])
        command = subprocess.run(["ps", "-o", "command=", "-p", str(pid)],
                                 capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None
    return pid, command.stdout.strip()


def port_in_use_message(port: int, exc: OSError, owner_fn=port_owner) -> str:
    lines = [f"Cannot listen on 127.0.0.1:{port} ({exc.strerror})."]
    owner = owner_fn(port) if port else None
    if owner:
        pid, command = owner
        if "pipeline_web" in command:
            lines += [f"An earlier pipeline panel is still running (process {pid}).",
                      "Stop it with Ctrl+C in its terminal, or from here with:",
                      f"  kill {pid}",
                      "Either way it cancels its running builds before it exits."]
        else:
            lines.append(f"Process {pid} holds the port: {command or 'unknown command'}")
    lines.append(f"Or start this panel on another port: --port {port + 1} (or --port 0 for any free port).")
    return "\n".join(lines)


def _interrupt(signum, frame):
    raise KeyboardInterrupt


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    pages = parser.add_mutually_exclusive_group()
    pages.add_argument("--rooftop", dest="page", action="store_const", const="rooftop",
                       help="open the local rooftop map (default)")
    pages.add_argument("--build-map", dest="page", action="store_const", const="build-map",
                       help="open the local Build data page")
    pages.add_argument("--published", dest="page", action="store_const", const="published",
                       help="open the published site without starting a local server")
    parser.set_defaults(page="rooftop")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT,
                        help=f"loopback port (default {DEFAULT_PORT}; 0 picks a free one)")
    parser.add_argument("--python", default=sys.executable,
                        help="interpreter for pipeline runs (default: this one)")
    parser.add_argument("--no-open-browser", action="store_true",
                        help="print the link instead of opening it")
    parser.add_argument("--staging-root", type=Path,
                        help="local staging storage (default: data/regional_staging)")
    parser.add_argument("--release-root", type=Path,
                        help="local release storage (default: data/local_releases)")
    args = parser.parse_args(argv)
    if args.page == "published":
        print(f"Published site: {PUBLISHED_URL}", flush=True)
        if not args.no_open_browser and not webbrowser.open(PUBLISHED_URL):
            print("Could not open a browser; open the link above.", file=sys.stderr)
            return 1
        return 0
    render_docs(ROOT)
    app = App(secrets.token_urlsafe(24), python=args.python,
              staging_root=args.staging_root, release_root=args.release_root)
    try:
        server = make_server(app, args.port)
    except OSError as exc:
        print(port_in_use_message(args.port, exc), file=sys.stderr)
        return 1
    port = server.server_address[1]
    base = f"http://127.0.0.1:{port}"
    build_url = f"{base}/build-maps.html#token={app.token}"
    rooftop_url = f"{base}/rooftop-solar.html#token={app.token}"
    url = build_url if args.page == "build-map" else rooftop_url
    print(f"Local rooftop map: {rooftop_url}", flush=True)
    print(f"Pipeline web panel: {build_url}", flush=True)
    print("Anyone with this link can start builds on this computer and on the shared VM.",
          "Ctrl+C stops the panel; running builds are cancelled first and queued ones dropped.",
          flush=True)
    missing = [name for name in ("buildings.pmtiles", "building_cells.pmtiles",
                                 "panel_layouts.pmtiles", "heatmap_tiles/meta.json")
               if not (app.data / name).is_file()]
    if missing:
        print("Local combined map data missing: " + ", ".join(missing) +
              ". Build and combine regions to show these layers.", flush=True)
    if not args.no_open_browser and not webbrowser.open(url):
        print("Could not open a browser; open a link above.", file=sys.stderr, flush=True)
    # A panel started in the background ignores SIGINT; make `kill` and Ctrl+C both
    # take the shutdown path below, which cancels running builds.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    signal.signal(signal.SIGTERM, _interrupt)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        for job_id in [j for j in app.jobs.active_jobs().values() if j]:
            print(f"Cancelling job {job_id} ...", flush=True)
            try:
                if app.jobs.load(job_id).get("developer_queue"):
                    app.jobs.detach_developer(job_id)
                else:
                    app.jobs.cancel(job_id)
            except JobError:
                pass
        if any(app.jobs.active_jobs().values()):
            app.jobs.wait(app.jobs.cancel_grace_s + 20)
    return 0
