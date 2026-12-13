// Build data panel (build-maps.html). Talks to tools/pipeline_web.py on
// loopback. The per-launch token arrives in the URL fragment, is kept in
// localStorage for this browser origin and removed from the address bar.
//
// One area tree (council > town > locality, plus grid cells while a gridded
// build is open) whose rows update in place; a selection bar acts on the
// ticked rows; the map colours each locality by its state for the target.
(function () {
  "use strict";

  const T = PipelineTree;
  const LOG_MAX_LINES = 5000;
  const ESTIMATE_POLL_MS = 1000;
  const QUEUE_POLL_MS = 5000;
  const VM_POLL_MS = 60000;
  const FLAT_ROW_LIMIT = 500;
  const AUTO_EXPAND_LIMIT = 300;
  const TARGETS = {
    local: { label: "Local", start: "Build" },
    developer: { label: "Developer", start: "Build on VM" },
    published: { label: "Published", start: "Build, gate and publish" },
    staging: { label: "Staging", start: "Push to production" },
  };

  let storageError = false;
  function stored(key) {
    try { return localStorage.getItem(key); }
    catch (error) { storageError = true; console.error("Browser storage unavailable:", error); return null; }
  }
  function store(key, value) {
    try { localStorage.setItem(key, value); }
    catch (error) { storageError = true; console.error("Browser storage unavailable:", error); }
  }
  try { MapNavigation.capturePipelineToken(location, { setItem: (key, value) => localStorage.setItem(key, value) }, history); }
  catch (error) { storageError = true; console.error("Could not save the local Build data session:", error); }
  let token = stored("pipelineToken") || "";
  let authVersion = 0;
  let pollingStarted = false;
  window.addEventListener("hashchange", () => {
    if (/^#token=[A-Za-z0-9_-]+$/.test(location.hash)) {
      try { MapNavigation.capturePipelineToken(location, { setItem: (key, value) => localStorage.setItem(key, value) }, history); }
      catch (error) { storageError = true; console.error("Could not save the local Build data session:", error); }
      reconnect(stored("pipelineToken") || "");
    }
    showView();
  });

  const $ = (id) => document.getElementById(id);
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const fmtInt = (n) => (n == null ? "?" : Number(n).toLocaleString());
  const fmtDur = (s) => {
    if (s == null) return "?";
    s = Math.round(s);
    if (s < 90) return s + " s";
    if (s < 5400) return Math.round(s / 60) + " min";
    return (s / 3600).toFixed(1) + " h";
  };
  const fmtGb = (g) => (g == null ? "?" : g < 1 ? Math.round(g * 1000) + " MB" : g.toFixed(1) + " GB");
  const fmtArea = (km2) => (km2 == null ? "?" : Number(km2).toFixed(2) + " km²");
  const fmtDate = (s) => (s ? String(s).replace("T", " ").slice(0, 16) : "");
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  let writable = false;
  let maxRegions = 25;
  let target = TARGETS[stored("pipelineTarget")] ? stored("pipelineTarget") : "local";
  let catalog = null;           // national catalogue, or null when not built yet
  let status = { regions: {}, grids: {}, calibration: null };
  let statusSignature = "";
  const remote = new Map();     // region id -> developer/published area record
  const stagingVersions = new Map();
  let stagingInventoryLoaded = false;
  let stagingInventoryIncomplete = false;
  let stagingCheckedAt = null;
  let remoteMeta = "";
  let tree = T.buildTree([], [], {});
  const byLinz = new Map();     // LINZ locality id -> locality leaf
  const views = new Map();      // leaf id -> {view, state}
  const selected = new Set();
  const expanded = new Set();
  const openDetail = new Set();
  const activeFilters = new Set();
  const hiddenStates = new Set();
  let query = "";
  let highlighted = null;
  let queueJobs = [];
  let recentQueueJobs = [];
  let developerLayerSignature = null;
  let stream = null;
  let shownJob = null;
  let jobRequest = 0;
  let queueLoading = false;
  let queueInitialized = false;
  let queueUpdatedAt = null;

  async function api(path, opts = {}) {
    if (opts.method === "POST" && !writable) throw new Error("Not connected; the request was not sent.");
    const requestToken = token;
    const headers = { "X-Pipeline-Token": requestToken };
    if (opts.body !== undefined) headers["Content-Type"] = "application/json";
    const res = await fetch("/api/" + path, {
      method: opts.method || "GET", headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
    });
    let data = null;
    try { data = await res.json(); } catch (e) { /* non-JSON */ }
    if (!res.ok) {
      const err = new Error((data && data.error) || res.status + " " + res.statusText);
      err.status = res.status;
      if (res.status === 403 && requestToken === token &&
          data && data.error && data.error.startsWith("missing or wrong token")) {
        invalidateAuth();
      }
      throw err;
    }
    return data;
  }

  function banner(html) {
    const b = $("banner");
    b.innerHTML = html || "";
    b.classList.toggle("show", !!html);
  }

  function showView() {
    const config = location.hash === "#config";
    if (location.hash === "#staging" && target !== "staging") setTarget("staging");
    document.body.classList.toggle("config", config);
    document.querySelectorAll("#targets button").forEach((button) => {
      button.classList.toggle("active", button.dataset.target === target);
    });
    if (config) { loadCatalogInfo(); loadStagingTasks(); }
    else setTimeout(() => map.resize(), 0);
  }

  let artifactBusy = false;
  let cloudRunning = false;
  let stagingTasksLoading = false;
  let stagingTasksRevision = 0;
  let stagingTasks = [];
  let stagingTasksInitialized = false;
  let stagingUpdatedAt = null;
  const collapsedStagingTasks = new Set();
  const openHistoryTasks = new Set();
  let historyJobs = [];
  let stagingRenderSignature = null;
  let cloudUploadSummary = null;
  let defaultsQueueing = false;
  let readiness = null;
  function readinessSelection() {
    if (!readiness) return [];
    return readiness.regions.filter((row) => row.status === "missing" ||
      ($("readiness-replace-unverified").checked && row.status === "unverified"));
  }
  function updateReadinessSelection() {
    $("readiness-select-all").disabled = !writable || !readinessSelection().length;
  }
  $("readiness-replace-unverified").addEventListener("change", updateReadinessSelection);
  $("readiness-refresh").addEventListener("click", async () => {
    $("readiness-refresh").disabled = true;
    $("readiness-select-all").disabled = true;
    $("readiness-status").textContent = "Checking deployed production and local artifacts…";
    try {
      readiness = await api("releases/readiness");
      const rows = readiness.regions;
      $("readiness-status").textContent = `Deployed production ${readiness.data_version || "(version unknown)"}: ` +
        `${rows.length} regions. Local artifacts are not proven to match production.` +
        (readiness.checkout_matches_live ? "" : " This checkout's configuration differs from the live site.") +
        (readiness.warnings || []).map((warning) => ` ${warning}`).join("");
      $("readiness-list").innerHTML = rows.map((row) => {
        const detail = row.candidates.map((candidate) => candidate.source +
          (candidate.staging_id ? ` ${candidate.staging_id}` : "")).join(", ");
        const busy = row.building.length ? ` · queued or running: ${row.building.join(", ")}` : "";
        return `<div><b>${esc(row.region)}</b> · ${esc(row.status)}${esc(busy)}` +
          `${detail ? ` · ${esc(detail)}` : ""}` +
          `${row.errors.map((error) => `<div class="warn">${esc(error)}</div>`).join("")}</div>`;
      }).join("");
      updateReadinessSelection();
    } catch (error) {
      readiness = null;
      $("readiness-list").textContent = "";
      $("readiness-status").textContent = `Readiness unavailable: ${error.message}`;
    } finally {
      $("readiness-refresh").disabled = false;
    }
  });
  $("readiness-select-all").addEventListener("click", async () => {
    if (!readiness || !writable) return;
    $("readiness-select-all").disabled = true;
    try {
      const {lanes} = await api("queue");
      const active = Object.values(lanes).flatMap((lane) => lane.work_items || lane.jobs || [])
        .filter((job) => job.status === "queued" || job.status === "running" || job.status === "pending");
      const requested = readinessSelection();
      const available = requested.filter((row) => tree.leaves.has(row.region) &&
        !active.some((job) => (job.regions || []).some((id) =>
          id === row.region || id.startsWith(row.region + "/grid-"))));
      available.forEach((row) => selected.add(row.region));
      render();
      location.hash = "";
      $("act-notes").textContent = `${available.length} area(s) selected for replacement. ` +
        `${requested.length - available.length} unavailable in the area tree or already queued; check readiness again. ` +
        "Choose Local or Developer, then Build to review the grouped estimate.";
    } catch (error) {
      $("readiness-status").textContent = `Could not check the queue: ${error.message}`;
    } finally {
      updateReadinessSelection();
    }
  });
  async function loadStagingTasks() {
    if (!writable || stagingTasksLoading) return;
    stagingTasksLoading = true;
    const revision = stagingTasksRevision;
    try {
      const {operations} = await api("operations?view=tasks");
      if (revision !== stagingTasksRevision) return;
      stagingTasks = operations;
      const cloud = operations.filter((operation) => ["cloud_submit", "cloud_submit_builds"].includes(operation.action));
      cloudRunning = cloud.some((operation) => operation.status === "running");
      stagingUpdatedAt = new Date().toLocaleTimeString();
      $("task-updates").textContent = "";
      $("task-list").dataset.stale = "false";
      renderStagingTasks();
      renderHistory();
    } catch (error) {
      if (revision !== stagingTasksRevision) return;
      $("task-updates").textContent = `Staging updates disconnected. ${stagingUpdatedAt ? `Showing last known state from ${stagingUpdatedAt}. ` : ""}${error.message}`;
      $("task-list").dataset.stale = "true";
    } finally {
      stagingTasksLoading = false;
      cloudPushButtons();
      if (revision !== stagingTasksRevision) loadStagingTasks();
    }
  }

  function updateTaskCount() {
    const active = stagingTasks.filter((task) => task.status === "running").length;
    const total = queueJobs.length + active;
    $("queue-count").textContent = total ? `(${total})` : "";
  }

  function renderStagingTasks() {
    const active = stagingTasks.filter((task) => task.status === "running");
    const container = $("task-list");
    const signature = JSON.stringify(active);
    if (signature === stagingRenderSignature) { updateTaskCount(); return; }
    stagingRenderSignature = signature;
    const focused = document.activeElement;
    const focusedRow = focused && container.contains(focused) && focused.closest("[data-staging-task]");
    const focusedId = focusedRow && focusedRow.dataset.stagingTask;
    container.innerHTML = PipelineProgress.renderStagingLane(active, collapsedStagingTasks);
    if (focusedId) {
      const replacement = [...container.querySelectorAll("[data-staging-task]")]
        .find((row) => row.dataset.stagingTask === focusedId);
      if (replacement) replacement.querySelector("summary").focus({preventScroll: true});
    }
    if (!stagingTasksInitialized && active.length) $("stage-queue").open = true;
    stagingTasksInitialized = true;
    updateTaskCount();
  }
  $("task-list").addEventListener("toggle", (event) => {
    const row = event.target.closest && event.target.closest("[data-staging-task]");
    if (!row || row !== event.target) return;
    if (row.open) collapsedStagingTasks.delete(row.dataset.stagingTask);
    else collapsedStagingTasks.add(row.dataset.stagingTask);
  }, true);

  function showStartedStagingTask(operation) {
    stagingTasksRevision++;
    collapsedStagingTasks.delete(operation.operation_id);
    stagingTasks = [operation, ...stagingTasks.filter((task) => task.operation_id !== operation.operation_id)];
    $("stage-queue").open = true;
    renderStagingTasks();
    loadStagingTasks();
  }

  function cloudPushButtons() {
    const leaves = selectedLeaves();
    const refused = target === "local"
      ? leaves.map((leaf) => [leaf, stageRefusal(leaf)]).find(([, reason]) => reason)
      : leaves.map((leaf) => [leaf, leaf.kind === "cell" ? "grid cell" : null]).find(([, reason]) => reason);
    $("act-cloud-stage").disabled = !writable || artifactBusy || cloudRunning ||
      !["local", "developer"].includes(target) || !leaves.length || leaves.length > 100 || !!refused;
    $("act-cloud-stage").title = target === "published"
      ? "Select Local or Developer builds to upload to private staging."
      : leaves.length > 100 ? "Select at most 100 areas."
      : refused ? `${refused[0].name}: ${refused[1]}.`
      : target === "developer" ? "Upload frozen regions from a Developer candidate."
      : "Upload selected completed local builds to private cloud staging.";
  }

  let cloudUploadTarget = null;
  $("act-cloud-stage").addEventListener("click", async () => {
    if ($("act-cloud-stage").disabled) return;
    artifactBusy = true;
    cloudPushButtons();
    try {
      const regions = selectedLeaves().map((leaf) => leaf.id);
      const requestedTarget = target;
      const response = await api(requestedTarget === "developer" ? "staging/developer-summary" : "staging/build-summary",
                                     {method: "POST", body: {regions}});
      if (target !== requestedTarget) throw new Error("Target changed; review the upload again.");
      cloudUploadTarget = requestedTarget;
      cloudUploadSummary = response;
      const summary = requestedTarget === "developer" ? cloudUploadSummary.summary : cloudUploadSummary;
      $("cloud-confirm-summary").innerHTML =
        (requestedTarget === "developer" ? `<p>Developer candidate <code>${esc(summary.candidate_id)}</code> · snapshot from ${esc(cloudUploadSummary.captured_at || "unknown time")} (rechecked on the VM before upload)</p>` : "") +
        `<p>${esc(fmtInt(summary.staging.length))} areas · ${esc(fmtInt(summary.artifact_count))} files · ${esc(fmtInt(summary.bytes))} bytes</p>` +
        `<p>Destination: <code>${esc(summary.destination)}</code></p>` +
        summary.staging.map((row) => `<div>${esc(row.region_id)} · ${esc(fmtInt(row.bytes))} bytes</div>`).join("");
      $("cloud-confirm-warning").textContent = (requestedTarget === "local" ? "A temporary local copy requires additional disk space. " : "") +
        "Remote objects, including partial uploads, are retained and may incur storage and transfer charges. " +
        (requestedTarget === "local" ? "A retry creates new objects. " : "A retry reuses and verifies the candidate's submission IDs. ") +
        "This does not publish or activate anything." +
        (requestedTarget === "developer" ? " Cancelling may not stop an upload on an already-running VM." : "");
      $("cloud-confirm-vm").hidden = requestedTarget !== "developer";
      $("cloud-confirm-yes").value = "";
      $("cloud-confirm-cost").textContent = requestedTarget === "developer" ? cloudUploadSummary.cloud.cost_text : "";
      $("cloud-confirm-cost-basis").textContent = requestedTarget === "developer" ? cloudUploadSummary.cloud.cost_basis : "";
      $("cloud-confirm-dialog").showModal();
    } catch (error) {
      $("act-cloud-status").textContent = `Cannot prepare upload: ${error.message}`;
    } finally {
      artifactBusy = false;
      cloudPushButtons();
    }
  });
  $("cloud-confirm-cancel").addEventListener("click", () => $("cloud-confirm-dialog").close());
  $("cloud-confirm-upload").addEventListener("click", async () => {
    if (!cloudUploadSummary || artifactBusy || cloudRunning) return;
    artifactBusy = true;
    $("cloud-confirm-upload").disabled = true;
    try {
      let operation;
      if (cloudUploadTarget === "developer") {
        const {cloud, ...selection} = cloudUploadSummary;
        operation = await api("staging/developer-submit", {method: "POST", body: {
          regions: selection.summary.staging.map((row) => row.region_id),
          selection, cloud, vm_cost_confirmation: $("cloud-confirm-yes").value,
          upload_confirmed: true,
        }});
      } else {
        operation = await api("staging/build-submit", {method: "POST", body: {
          regions: cloudUploadSummary.staging.map((row) => row.region_id),
          upload_summary: cloudUploadSummary, upload_confirmed: true,
        }});
        cloudRunning = true;
      }
      $("cloud-confirm-dialog").close();
      $("act-cloud-status").textContent = "Cloud staging queued; follow progress in Queue.";
      if (cloudUploadTarget === "developer") { loadQueue(); showJob(operation.job_id); }
      else showStartedStagingTask(operation);
    } catch (error) {
      $("cloud-confirm-summary").textContent = `Upload not started: ${error.message}`;
    } finally {
      artifactBusy = false;
      $("cloud-confirm-upload").disabled = false;
      cloudPushButtons();
    }
  });

  let mixedBusy = false;
  let mixedDestination = "";
  let mixedImport = null;
  let mixedCloudSubmissions = [];
  let productionPlan = null;
  let productionPlanOperation = null;
  let stagingSubmissions = [];
  let productionPlanCloud = false;
  let stagingRefreshing = false;
  let stagingRefreshPending = false;
  function mixedButtons() {
    for (const id of ["mixed-capture", "mixed-refresh", "mixed-import", "mixed-assemble", "mixed-cloud-catalog",
                      "production-plan", "production-review-load", "production-gate", "production-verify",
                      "staging-catalog", "staging-plan", "staging-review-load", "staging-gate", "staging-verify"])
      $(id).disabled = !writable || mixedBusy;
    $("staging-tree-catalog").disabled = !writable || mixedBusy;
    $("staging-tree-plan").disabled = !writable || mixedBusy || target !== "staging" || !selected.size;
    const selectedRemote = $("staging-submissions").querySelectorAll("input:checked").length;
    $("staging-plan").disabled = !writable || mixedBusy || !selectedRemote;
    if (!mixedBusy && writable && stagingRefreshPending && target === "staging") {
      stagingRefreshPending = false;
      refreshStagingInventory(true);
    }
  }
  async function mixedWait(operation, onProgress) {
    if (operation.action !== "release_create" && operation.action !== "cloud_catalog" &&
        !operation.action.startsWith("production_")) showStartedStagingTask(operation);
    while (operation.status === "running") {
      if (onProgress) onProgress(operation);
      await sleep(1000);
      try { operation = await api(`operations/${operation.operation_id}`); }
      catch (error) { throw new Error(`Status unavailable; check Tasks, History or refresh candidates before retrying. ${error.message}`); }
    }
    if (operation.status !== "succeeded")
      throw new Error(operation.error || "Operation did not complete.");
    return operation.result;
  }
  function renderAssetReview(container, review) {
    const scope = review.scope || {global: [], regions: {}};
    const globalWarnings = scope.global || [];
    const regions = Object.entries(scope.regions || {});
    const grouped = new Map();
    for (const [region, warnings] of regions) {
      const parts = region.split("/");
      const group = parts.length >= 3 ? parts.slice(0, 2).join(" › ") : "Other localities";
      if (!grouped.has(group)) grouped.set(group, []);
      grouped.get(group).push({region, label: parts.length >= 3 ? parts.slice(2).join("/") : region, warnings});
    }
    const global = globalWarnings.length
      ? `<section><label><input type="checkbox" data-review-global> Accept candidate-wide warnings</label>` +
        `<ul>${globalWarnings.map((warning) => `<li>${esc(warning)}</li>`).join("")}</ul></section>`
      : "";
    const localities = [...grouped].map(([group, entries]) =>
      `<details><summary>${esc(group)} (${entries.length})</summary>` +
      entries.map(({region, label, warnings}) =>
        `<label><input type="checkbox" data-review-region value="${esc(region)}"> ${esc(label)}` +
        ` <span class="muted">(${esc(warnings.join("; "))})</span></label><br>`).join("") +
      `</details>`).join("");
    const selectionControls = regions.length
      ? `<button type="button" class="small" data-review-select-all>Select all flagged localities</button> ` +
        `<button type="button" class="small" data-review-clear>Clear locality selections</button>`
      : "";
    container.innerHTML = global || localities
      ? `<p>Review every flagged scope before running the gate. One reason is recorded for the selected approvals.</p>` +
        global + selectionControls + localities
      : "<p>No terrain or markup warnings are recorded for this candidate.</p>";
    container.querySelector("[data-review-select-all]")?.addEventListener("click", () => {
      container.querySelectorAll("input[data-review-region]").forEach((input) => { input.checked = true; });
    });
    container.querySelector("[data-review-clear]")?.addEventListener("click", () => {
      container.querySelectorAll("input[data-review-region]").forEach((input) => { input.checked = false; });
    });
  }
  async function loadAssetReview(releaseId, container, status) {
    if (!/^[a-f0-9]{32}$/.test(releaseId)) throw new Error("Enter a valid candidate ID.");
    status.textContent = "Loading candidate asset warnings…";
    const operation = await api("production-candidates/review", {
      method: "POST", body: {release_id: releaseId},
    });
    const review = await mixedWait(operation);
    renderAssetReview(container, review);
    status.textContent = "Review the flagged localities and candidate-wide warnings before gating.";
    return review;
  }
  async function mixedRefresh() {
    const checked = new Set([...$("mixed-copies").querySelectorAll("input:checked")].map((item) => item.value));
    const [staging, releases] = await Promise.all([api("staging/copies"), api("releases")]);
    mixedDestination = staging.cloud_destination;
    $("mixed-copies").innerHTML = staging.copies.length
      ? staging.copies.map((item) => item.error
        ? `<div class="warn">${esc(item.staging_id)}: ${esc(item.error)}</div>`
        : `<label><input type="checkbox" value="${esc(item.staging_id)}"${checked.has(item.staging_id) ? " checked" : ""}>
            ${esc(item.region_id)} · <code>${esc(item.staging_id)}</code> · ${esc(fmtInt(item.bytes))} bytes</label><br>`).join("")
      : "<p>No frozen copies on this machine.</p>";
    const active = releases.state.active;
    $("mixed-copies").insertAdjacentHTML("beforeend", `<p class="muted">${
      active ? `Active local release ${esc(active)} will be carried forward.` : "No active local release."}</p>`);
    $("mixed-candidates").innerHTML = releases.releases.length
      ? [...releases.releases].reverse().map((item) =>
        `<p><a href="/local-releases/${esc(item.release_id)}/rooftop-solar.html">Open ${esc(item.release_id)}</a>` +
        ` · ${esc(fmtDate(item.created_at))}${item.release_id === active ? " · active" : ""}</p>`).join("")
      : "<p>No local candidates.</p>";
  }
  function renderStagingSubmissions(catalog) {
    stagingSubmissions = catalog.submissions || [];
    stagingInventoryLoaded = true;
    stagingCheckedAt = catalog.freshness_checked_at || null;
    const groups = T.stagingRegions(stagingSubmissions, stagingVersions);
    const changedSelection = [];
    for (const region of target === "staging" ? selected : []) {
      const previous = stagingVersions.get(region);
      if (previous && (!groups.has(region) || groups.get(region).selected_id !== previous)) {
        selected.delete(region);
        changedSelection.push(region);
      }
    }
    stagingVersions.clear();
    for (const [region, entry] of groups) stagingVersions.set(region, entry.selected_id);
    const errors = catalog.errors || [];
    stagingInventoryIncomplete = errors.length > 0;
    $("staging-tree-status").textContent =
      `${fmtInt(stagingSubmissions.length)} committed submissions across ${fmtInt(groups.size)} areas. ` +
      `Checked ${fmtDate(stagingCheckedAt) || "at an unknown time"} UTC against this checkout; source freshness is unknown. Manifest metadata checked; payloads are not verified. ${changedSelection.length
        ? `Selection cleared because a chosen version disappeared: ${changedSelection.join(", ")}. ` : ""}${errors.length
        ? `${errors.length} submission(s) could not be read: ${errors.map((item) => `${item.staging_id}: ${item.error}`).join("; ")}`
        : ""}`;
    if (target === "staging") rebuildTree();
    $("staging-catalog-status").textContent =
      `${fmtInt(stagingSubmissions.length)} committed submission(s) · ${catalog.verification}`;
    $("staging-submissions").innerHTML =
      stagingSubmissions.map((item, index) => {
        const summary = item.summary || {};
        const metrics = [
          summary.n == null ? null : `${fmtInt(summary.n)} buildings`,
          summary.panel_count == null ? null : `${fmtInt(summary.panel_count)} panels`,
          summary.kwh == null || !Number.isFinite(Number(summary.kwh))
            ? null : `${(Number(summary.kwh) / 1000).toFixed(1)} MWh/yr`,
          summary.built_at ? `built ${fmtDate(summary.built_at)}` : null,
        ].filter(Boolean).join(" · ");
        return `<div class="submission">
          <input type="checkbox" value="${esc(item.staging_id)}" aria-label="Select ${esc(item.region_id)}" ${item.importable === false ? "disabled" : ""}>
          <div><b>${esc(item.region_id)}</b><div class="submission-meta">
            ${esc(fmtInt(item.bytes))} bytes · ${esc(fmtInt(item.artifact_count))} files · ${esc(metrics || "No summary metrics")}
          </div><div class="submission-meta">Submission <code>${esc(item.staging_id)}</code> · source SHA-256 <code>${esc(item.source_manifest_sha256)}</code>${item.importable === false ? " · original manifest missing; upload again to import" : ""}</div></div>
          <button class="small" type="button" data-focus-submission="${index}">Locate</button>
        </div>`;
      }).join("") || "<p>No committed submissions found.</p>";
    if (catalog.errors && catalog.errors.length) {
      $("staging-submissions").insertAdjacentHTML("beforeend", catalog.errors.map((item) =>
        `<p class="warn">${esc(item.staging_id)}: ${esc(item.error)}</p>`).join(""));
    }
    mixedButtons();
  }
  $("staging-submissions").addEventListener("change", mixedButtons);
  $("staging-submissions").addEventListener("click", (event) => {
    const button = event.target.closest("[data-focus-submission]");
    if (!button) return;
    const summary = (stagingSubmissions[Number(button.dataset.focusSubmission)] || {}).summary || {};
    const center = summary.centroid;
    if (Array.isArray(center) && center.length === 2 && center.every(Number.isFinite)) {
      map.flyTo({center, zoom: 13});
    } else {
      $("staging-catalog-status").textContent = "This submission has no valid centroid to locate.";
    }
  });
  $("mixed-refresh").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try { await mixedRefresh(); $("mixed-status").textContent = "Copies refreshed; they will be verified during assembly."; }
    catch (error) { $("mixed-status").textContent = `Cannot load copies: ${error.message}`; }
    finally { mixedBusy = false; mixedButtons(); }
  });
  $("mixed-capture").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try {
      const regions = selectedLeaves().map((leaf) => leaf.id);
      if (target !== "local" || !regions.length) throw new Error("Select completed areas and choose Local first.");
      const operation = await api("staging", {method: "POST", body: {regions}});
      $("mixed-status").textContent = "Capturing local areas…";
      await mixedWait(operation);
      await mixedRefresh();
      $("mixed-status").textContent = "Local copies captured; select them below.";
    } catch (error) { $("mixed-status").textContent = `Capture not confirmed complete: ${error.message}`; }
    finally { mixedBusy = false; mixedButtons(); }
  });
  $("mixed-cloud-catalog").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try {
      if (!mixedDestination) await mixedRefresh();
      $("mixed-catalog-destination").textContent = `Destination: ${mixedDestination}/`;
      $("mixed-catalog-dialog").showModal();
    } catch (error) { $("mixed-status").textContent = `Cannot review inventory: ${error.message}`; }
    finally { mixedBusy = false; mixedButtons(); }
  });
  $("staging-catalog").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try {
      if (!mixedDestination) await mixedRefresh();
      $("mixed-catalog-destination").textContent = `Destination: ${mixedDestination}/`;
      $("mixed-catalog-dialog").showModal();
    } catch (error) { $("staging-catalog-status").textContent = `Cannot review inventory: ${error.message}`; }
    finally { mixedBusy = false; mixedButtons(); }
  });
  function requestStagingInventory() {
    if (!writable || stagingRefreshing) return;
    stagingRefreshPending = true;
    if (mixedBusy) $("staging-tree-status").textContent =
      "Waiting for the current staging operation before refreshing cloud inventory. Listing can incur charges.";
    mixedButtons();
  }
  $("staging-tree-catalog").addEventListener("click", requestStagingInventory);
  $("mixed-catalog-cancel").addEventListener("click", () => $("mixed-catalog-dialog").close());
  $("mixed-catalog-confirm").addEventListener("click", () => {
    $("mixed-catalog-dialog").close();
    refreshStagingInventory(false);
  });
  async function refreshStagingInventory(automatic) {
    if (mixedBusy) return;
    const version = authVersion;
    stagingRefreshing = true;
    mixedBusy = true; mixedButtons();
    $("mixed-catalog-confirm").disabled = true;
    const bar = $("staging-progress");
    bar.hidden = false;
    bar.removeAttribute("value");
    stagingInventoryIncomplete = true;
    $("staging-tree-status").textContent = "Refreshing cloud inventory; listing and retrieval may incur charges. " +
      (stagingInventoryLoaded ? "Showing the last inventory until refresh completes." : "Staging status is unknown while loading.");
    if (target === "staging") render();
    try {
      const operation = await api("staging/cloud-catalog", {method: "POST", body: automatic
        ? {automatic: true} : {catalog_confirmed: true}});
      $("mixed-status").textContent = "Reading cloud submission manifests…";
      $("staging-catalog-status").textContent = "Reading remote submission manifests…";
      const catalog = await mixedWait(operation, (state) => {
        if (version !== authVersion) return;
        const progress = state.progress;
        if (progress && Number.isInteger(progress.total) && progress.total > 0) {
          bar.max = progress.total;
          bar.value = progress.completed;
          $("staging-tree-status").textContent =
            `Refreshing cloud inventory: ${fmtInt(progress.completed)} of ${fmtInt(progress.total)} manifests checked. ` +
            (stagingInventoryLoaded ? "Showing the last inventory until refresh completes." : "Staging status is unknown while loading.");
        }
      });
      if (version !== authVersion) return;
      mixedCloudSubmissions = catalog.submissions;
      renderStagingSubmissions(catalog);
      $("mixed-cloud-submissions").innerHTML =
        `<p class="muted">${esc(catalog.verification)}</p>` +
        (catalog.submissions.map((item, index) =>
          `<p>${esc(item.region_id)} · <code>${esc(item.staging_id)}</code> · ${esc(fmtInt(item.bytes))} bytes ` +
          (item.importable === false ? "Original manifest missing; upload again to import." :
            `<button class="small" type="button" data-cloud-submission="${index}">Select for import</button>`) + `</p>`).join("") ||
          "<p>No committed submissions found.</p>") +
        catalog.errors.map((item) => `<p class="warn">${esc(item.staging_id)}: ${esc(item.error)}</p>`).join("");
      $("mixed-status").textContent = "Cloud inventory read; select a submission to review its import.";
      $("staging-catalog-status").textContent =
        `Cloud inventory read from ${catalog.bucket}; select submissions for a production candidate.`;
    } catch (error) {
      if (version !== authVersion) return;
      $("mixed-status").textContent = `Cloud inventory unavailable: ${error.message}`;
      $("staging-catalog-status").textContent = `Cloud inventory unavailable: ${error.message}`;
      stagingInventoryIncomplete = true;
      $("staging-tree-status").textContent =
        `Cloud inventory unavailable: ${error.message}. ${stagingInventoryLoaded ? "Showing the last successful inventory; it may be stale." : "Staging status is unknown."}`;
      if (target === "staging") render();
    }
    finally {
      bar.hidden = true;
      stagingRefreshing = false;
      mixedBusy = false;
      $("mixed-catalog-confirm").disabled = false;
      if (version !== authVersion && target === "staging") stagingRefreshPending = true;
      mixedButtons();
    }
  }
  $("mixed-cloud-submissions").addEventListener("click", (event) => {
    const button = event.target.closest("[data-cloud-submission]");
    if (!button) return;
    const item = mixedCloudSubmissions[Number(button.dataset.cloudSubmission)];
    if (!item) return;
    $("mixed-import-id").value = item.staging_id;
    $("mixed-import-sha").value = item.source_manifest_sha256;
    $("mixed-status").textContent = `Selected ${item.region_id}; choose Review import.`;
  });
  $("mixed-import").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try {
      const stagingId = $("mixed-import-id").value.trim();
      const sha256 = $("mixed-import-sha").value.trim();
      if (!/^[a-f0-9]{32}$/.test(stagingId) || !/^[a-f0-9]{64}$/.test(sha256))
        throw new Error("Enter a 32-character staging ID and a 64-character source manifest SHA-256.");
      if (!mixedDestination) await mixedRefresh();
      mixedImport = {staging_id: stagingId, source_manifest_sha256: sha256};
      $("mixed-import-summary").innerHTML =
        `<p>Source: <code>${esc(mixedDestination)}/${esc(stagingId)}/</code></p>` +
        `<p>Source manifest SHA-256: <code>${esc(sha256)}</code></p>`;
      $("mixed-import-dialog").showModal();
    } catch (error) { $("mixed-status").textContent = `Cannot review import: ${error.message}`; }
    finally { mixedBusy = false; mixedButtons(); }
  });
  $("mixed-import-cancel").addEventListener("click", () => $("mixed-import-dialog").close());
  $("mixed-import-confirm").addEventListener("click", async () => {
    if (!mixedImport || mixedBusy) return;
    mixedBusy = true; mixedButtons();
    $("mixed-import-confirm").disabled = true;
    try {
      const operation = await api("staging/cloud-import", {method: "POST", body: {
        ...mixedImport, import_confirmed: true,
      }});
      $("mixed-import-dialog").close();
      $("mixed-status").textContent = "Importing and verifying…";
      const result = await mixedWait(operation);
      await mixedRefresh();
      $("mixed-status").textContent = `Imported ${result.region_id}; select its copy below.`;
    } catch (error) { $("mixed-status").textContent = `Import not confirmed complete: ${error.message}`; }
    finally { mixedBusy = false; $("mixed-import-confirm").disabled = false; mixedButtons(); }
  });
  $("mixed-assemble").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try {
      const staging_ids = [...$("mixed-copies").querySelectorAll("input:checked")].map((item) => item.value);
      if (!staging_ids.length) throw new Error("Select at least one frozen copy.");
      const releases = await api("releases");
      const operation = await api("releases/create", {method: "POST", body: {
        staging_ids, generation: releases.state.generation,
      }});
      $("mixed-status").textContent = "Assembling and validating local candidate…";
      const result = await mixedWait(operation);
      await mixedRefresh();
      $("mixed-status").innerHTML = `Local candidate created; production was not compared or published. ` +
        `<a href="/local-releases/${esc(result.release_id)}/rooftop-solar.html">Open candidate</a>`;
    } catch (error) { $("mixed-status").textContent = `Assembly not confirmed complete: ${error.message}`; }
    finally { mixedBusy = false; mixedButtons(); }
  });
  $("production-plan").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try {
      const staging_ids = [...$("mixed-copies").querySelectorAll("input:checked")].map((item) => item.value);
      if (!staging_ids.length) throw new Error("Select frozen copies first.");
      $("production-status").textContent = "Checking staged copies and live production…";
      const operation = await api("production-candidates/plan", {
        method: "POST", body: {staging_ids},
      });
      productionPlan = await mixedWait(operation);
      productionPlanOperation = operation.operation_id;
      productionPlanCloud = false;
      $("production-plan-title").textContent = "Confirm unverified replacements";
      $("production-plan-copy").textContent =
        "These staged inputs are not proven identical to production. Every listed live region will be replaced. The candidate is assembled locally; 3D depends on terrain availability, and asset warnings need an explicit reason at the gate. It is not published.";
      $("production-confirm-label").textContent = "Type Replace to approve the listed replacements:";
      $("production-plan-confirm").textContent = "Assemble candidate";
      $("production-plan-summary").innerHTML =
        `<p>Live baseline: ${esc(productionPlan.baseline.data_base)} · version ${esc(productionPlan.baseline.data_version)}</p>` +
        `<p>Selected staged copies:</p>` +
        Object.entries(productionPlan.region_builds).map(([region, copy]) =>
          `<div>${esc(region)} · <code>${esc(copy.staging_id)}</code> · SHA-256 <code>${esc(copy.manifest_sha256)}</code></div>`
        ).join("") +
        `<p>Unverified replacements:</p>` +
        productionPlan.unverified_replacements.map((region) => `<div>${esc(region)}</div>`).join("");
      $("production-confirm-text").value = "";
      $("production-plan-dialog").showModal();
      $("production-status").textContent = "Review every unverified replacement.";
    } catch (error) { $("production-status").textContent = `Cannot prepare plan: ${error.message}`; }
    finally { mixedBusy = false; mixedButtons(); }
  });
  async function reviewCloudCandidate(submissions) {
    mixedBusy = true; mixedButtons();
    try {
      if (!submissions.length) throw new Error("Select at least one remote submission.");
      $("staging-candidate-status").textContent = "Checking selected submissions and live production…";
      if (target === "staging") $("staging-tree-status").textContent = "Checking selected submissions and live production…";
      const operation = await api("production-candidates/cloud-plan", {
        method: "POST", body: {submissions},
      });
      productionPlan = await mixedWait(operation);
      productionPlanOperation = operation.operation_id;
      productionPlanCloud = true;
      $("production-plan-title").textContent = "Confirm cloud production candidate";
      const importEstimate = productionPlan.import_estimate;
      $("production-plan-copy").textContent =
        `Selected remote submissions will be downloaded for local candidate assembly. Estimated transfer cost: NZD ${importEstimate.cost_nzd} (not a spending cap). They replace their regions. Untouched regions are carried forward only when this checkout's emitted outputs match the published summary. Freshness comparisons below are advisory and do not approve publication. This creates a local preview candidate only; it does not promote or publish production.`;
      $("production-confirm-label").textContent =
        "Type Import and Replace to approve cloud retrieval and the listed replacements:";
      $("production-plan-confirm").textContent = "Import and assemble";
      $("production-plan-summary").innerHTML =
        `<p>Live baseline: ${esc(productionPlan.baseline.data_base)} · version ${esc(productionPlan.baseline.data_version)}</p>` +
        `<p>Estimated transfer: NZD ${esc(importEstimate.cost_nzd)} for ${esc(fmtInt(importEstimate.bytes))} bytes. ${esc(importEstimate.cost_basis)} ${esc(importEstimate.cost_warning)}</p>` +
        `<p>Selected versions' freshness against this checkout (checked ${esc(fmtDate(stagingCheckedAt) || "at an unknown time")} UTC; source data is not checked):</p>` +
        submissions.map(({staging_id}) => {
          const item = stagingSubmissions.find((entry) => entry.staging_id === staging_id);
          const f = (item || {}).freshness || {};
          return `<div>${esc((item || {}).region_id || staging_id)} · code ${esc(f.code || "unknown")} · assumptions ${esc(f.assumptions || "unknown")} · sources unknown</div>`;
        }).join("") +
        `<p>Candidate region sources:</p>` +
        Object.entries(productionPlan.regions).map(([region, source]) =>
          `<div>${esc(region)} · ${source.kind === "submission"
            ? `remote submission <code>${esc(source.staging_id)}</code> · ${esc(fmtInt(source.bytes))} bytes`
            : `carry forward · local output matches published summary · ${esc(fmtInt(source.bytes))} bytes`}</div>`
        ).join("") +
        `<p>Unverified replacements:</p>` +
        (productionPlan.unverified_replacements.map((region) => `<div>${esc(region)}</div>`).join("") ||
          "<div>None; all selected submissions add new regions.</div>") +
        (productionPlan.warnings || []).map((warning) => `<p class="warn">${esc(warning)}</p>`).join("");
      $("production-confirm-text").value = "";
      $("production-plan-dialog").showModal();
      $("staging-candidate-status").textContent = "Review the replacement list and warnings.";
      if (target === "staging") $("staging-tree-status").textContent = "Review the candidate plan and warnings; production will not be published.";
    } catch (error) {
      $("staging-candidate-status").textContent = `Cannot prepare candidate plan: ${error.message}`;
      if (target === "staging") $("staging-tree-status").textContent = `Cannot prepare candidate plan: ${error.message}`;
    } finally { mixedBusy = false; mixedButtons(); }
  }
  $("staging-plan").addEventListener("click", () => {
    const selectedIds = new Set([...$("staging-submissions").querySelectorAll("input:checked")]
      .map((input) => input.value));
    reviewCloudCandidate(stagingSubmissions.filter((item) => selectedIds.has(item.staging_id))
      .map(({staging_id, source_manifest_sha256}) => ({staging_id, source_manifest_sha256})));
  });
  $("staging-tree-plan").addEventListener("click", () => {
    try {
      reviewCloudCandidate(T.stagingSelection(stagingSubmissions, stagingVersions, selected));
    } catch (error) {
      $("staging-tree-status").textContent = error.message;
    }
  });
  $("production-plan-cancel").addEventListener("click", () => $("production-plan-dialog").close());
  $("production-plan-confirm").addEventListener("click", async () => {
    if (!productionPlan || !productionPlanOperation || mixedBusy) return;
    mixedBusy = true; mixedButtons();
    $("production-plan-confirm").disabled = true;
    try {
      const operation = await api(productionPlanCloud
        ? "production-candidates/cloud-assemble" : "production-candidates/assemble", {method: "POST", body: {
        plan_operation_id: productionPlanOperation,
        replacement_confirmation: $("production-confirm-text").value,
      }});
      $("production-plan-dialog").close();
      const status = productionPlanCloud ? $("staging-candidate-status") : $("production-status");
      status.textContent = productionPlanCloud
        ? "Assembling cloud production candidate…"
        : "Assembling production-coverage candidate locally…";
      if (productionPlanCloud && target === "staging")
        $("staging-tree-status").textContent = "Importing and assembling the local candidate; production will not be published.";
      const result = await mixedWait(operation);
      const idInput = productionPlanCloud ? $("staging-candidate-id") : $("production-id");
      idInput.value = result.release_id;
      const reviewContainer = productionPlanCloud ? $("staging-review") : $("production-review");
      reviewContainer.replaceChildren();
      $(productionPlanCloud ? "staging-review-reason" : "production-review-reason").value = "";
      let reviewLoadError = "";
      try {
        await loadAssetReview(
          result.release_id,
          reviewContainer,
          status);
      } catch (error) {
        reviewLoadError = error.message;
      }
      status.innerHTML = `Candidate assembled; not published.` +
        (reviewLoadError
          ? ` Asset warnings could not be loaded: ${esc(reviewLoadError)}.`
          : " Asset warnings are loaded for review.") +
        ` <a href="/production-candidates/${esc(result.release_id)}/rooftop-solar.html">Open candidate</a>`;
      if (productionPlanCloud && target === "staging") {
        $("staging-tree-status").innerHTML = `Candidate assembled; not published. ` +
          `<a href="/production-candidates/${esc(result.release_id)}/rooftop-solar.html">Open candidate</a> · ` +
          `<a href="#config">Review warnings and run the gate in Config</a>.`;
      }
    } catch (error) {
      const status = productionPlanCloud ? $("staging-candidate-status") : $("production-status");
      status.textContent = `Assembly not confirmed complete: ${error.message}`;
      if (productionPlanCloud && target === "staging")
        $("staging-tree-status").textContent = `Assembly not confirmed complete: ${error.message}`;
    }
    finally { mixedBusy = false; $("production-plan-confirm").disabled = false; mixedButtons(); }
  });
  $("production-review-load").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try {
      await loadAssetReview(
        $("production-id").value.trim(), $("production-review"), $("production-status"));
    } catch (error) {
      $("production-status").textContent = `Cannot load asset warnings: ${error.message}`;
    } finally { mixedBusy = false; mixedButtons(); }
  });
  $("staging-review-load").addEventListener("click", async () => {
    mixedBusy = true; mixedButtons();
    try {
      await loadAssetReview(
        $("staging-candidate-id").value.trim(), $("staging-review"), $("staging-candidate-status"));
    } catch (error) {
      $("staging-candidate-status").textContent = `Cannot load asset warnings: ${error.message}`;
    } finally { mixedBusy = false; mixedButtons(); }
  });
  for (const action of ["gate", "verify"]) {
    $(`production-${action}`).addEventListener("click", async () => {
      mixedBusy = true; mixedButtons();
      try {
        const release_id = $("production-id").value.trim();
        if (!/^[a-f0-9]{32}$/.test(release_id)) throw new Error("Enter a valid candidate ID.");
        $("production-status").textContent = action === "gate" ? "Running production gate…" : "Rechecking gate and baseline…";
        const body = {release_id};
        if (action === "gate") {
          body.review_reason = $("production-review-reason").value.trim();
          body.reviewed_regions = [...$("production-review").querySelectorAll(
            "input[data-review-region]:checked")].map((input) => input.value);
          body.reviewed_global = $("production-review").querySelector(
            "input[data-review-global]")?.checked || false;
        }
        const result = await mixedWait(await api(`production-candidates/${action}`, {method: "POST", body}));
        $("production-status").textContent = action === "gate"
          ? `Production gate passed; ${result.reviewed_regions.length} locality reviews and ${result.reviewed_global ? "global" : "no global"} review recorded; nothing was published.`
          : "Gate, candidate and live baseline still match; nothing was published.";
      } catch (error) { $("production-status").textContent = `Check failed: ${error.message}`; }
      finally { mixedBusy = false; mixedButtons(); }
    });
  }
  for (const action of ["gate", "verify"]) {
    $(`staging-${action}`).addEventListener("click", async () => {
      mixedBusy = true; mixedButtons();
      try {
        const release_id = $("staging-candidate-id").value.trim();
        if (!/^[a-f0-9]{32}$/.test(release_id)) throw new Error("Enter a valid candidate ID.");
        $("staging-candidate-status").textContent =
          action === "gate" ? "Running production gate on candidate…" : "Rechecking gate and baseline…";
        const body = {release_id};
        if (action === "gate") {
          body.review_reason = $("staging-review-reason").value.trim();
          body.reviewed_regions = [...$("staging-review").querySelectorAll(
            "input[data-review-region]:checked")].map((input) => input.value);
          body.reviewed_global = $("staging-review").querySelector(
            "input[data-review-global]")?.checked || false;
        }
        const result = await mixedWait(await api(`production-candidates/${action}`, {
          method: "POST", body,
        }));
        $("staging-candidate-status").textContent = action === "gate"
          ? `Production gate passed; ${result.reviewed_regions.length} locality reviews and ${result.reviewed_global ? "global" : "no global"} review recorded; nothing was published.`
          : "Gate, candidate and live baseline still match; nothing was published.";
      } catch (error) {
        $("staging-candidate-status").textContent = `Check failed: ${error.message}`;
      } finally { mixedBusy = false; mixedButtons(); }
    });
  }
  $("mixed-copies").textContent = "Choose Refresh copies to load the list.";
  $("staging-promote").title = "Production promotion is not implemented; this candidate remains a local preview.";

  // ---- national catalogue (Config) -------------------------------------
  let catalogPoll = null;
  async function loadCatalogInfo() {
    if (!writable) return;
    try {
      const refresh = await api("catalog/refresh");
      renderCatalogRefresh(refresh);
    } catch (e) { /* the refresh status is optional */ }
    $("catalog-info").innerHTML = catalog
      ? `<p>${fmtInt(catalog.regions.length)} localities with buildings · built ${esc(fmtDate(catalog.built_at))} UTC
          in ${esc(Math.round(catalog.build_seconds || 0))} s.</p>`
      : `<p class="warn">No catalogue yet: the area list shows only areas already built in this checkout.</p>`;
  }

  function renderCatalogRefresh(state) {
    const el = $("catalog-progress");
    $("catalog-refresh").disabled = !writable || state.status === "running";
    if (state.status === "running") {
      el.innerHTML = `Refreshing: ${esc(state.stage || "starting")}${state.total
        ? ` (${fmtInt(state.done)} of ${fmtInt(state.total)})` : ""}…
        <progress ${state.total ? `value="${state.done}" max="${state.total}"` : ""}></progress>`;
    } else if (state.status === "failed") {
      el.innerHTML = `<span class="block">Refresh failed: ${esc(state.error)}</span>`;
    } else if (state.status === "succeeded") {
      el.textContent = `Refreshed: ${fmtInt(state.regions)} localities.`;
    } else {
      el.textContent = "";
    }
    return state.status;
  }

  async function followCatalogRefresh() {
    clearTimeout(catalogPoll);
    let state;
    try { state = await api("catalog/refresh"); } catch (e) {
      $("catalog-progress").innerHTML = `<span class="block">${esc(e.message)}</span>`;
      return;
    }
    if (renderCatalogRefresh(state) === "running") {
      catalogPoll = setTimeout(followCatalogRefresh, 1500);
      return;
    }
    if (state.status === "succeeded") {
      await loadCatalog();
      loadGeometry();
      loadCatalogInfo();
    }
  }

  $("catalog-refresh").addEventListener("click", async () => {
    $("catalog-refresh").disabled = true;
    try {
      renderCatalogRefresh(await api("catalog/refresh", { method: "POST", body: {} }));
      followCatalogRefresh();
    } catch (e) {
      $("catalog-progress").innerHTML = `<span class="block">${esc(e.message)}</span>`;
      $("catalog-refresh").disabled = false;
    }
  });

  // ---- target toggle ---------------------------------------------------
  document.querySelectorAll("#targets button").forEach((b) => b.addEventListener("click", () => {
    if (location.hash === "#staging" || location.hash === "#config") location.hash = "";
    setTarget(b.dataset.target);
  }));
  function setTarget(name) {
    const previous = target;
    const changed = name !== target;
    target = name;
    store("pipelineTarget", name);
    document.querySelectorAll("#targets button").forEach((b) => b.classList.toggle("active", b.dataset.target === name));
    Object.keys(TARGETS).forEach((t) => document.body.classList.toggle("target-" + t, t === name));
    if (changed) {
      if (build) closeBuild();
      if (previous === "staging" || name === "staging") selected.clear();
      if (previous === "staging" || name === "staging") {
        activeFilters.clear();
        hiddenStates.clear();
        document.querySelectorAll("#filters .chip").forEach((chip) => {
          chip.classList.remove("on"); chip.setAttribute("aria-pressed", "false");
        });
      }
      remote.clear();
      remoteMeta = "";
      if (name !== "local") {
        for (const id of [...selected]) if ((tree.leaves.get(id) || {}).kind === "cell") selected.delete(id);
      }
      rebuildTree();
    }
    if (name !== "staging") stagingRefreshPending = false;
    else if (writable && (changed || !stagingInventoryLoaded)) requestStagingInventory();
    loadRemote(false);
    loadLayers();
    scheduleDsmView();
    loadVm(false);
  }

  async function loadVm(refresh) {
    if (target === "local" || target === "staging" || !writable) { $("vm-info").textContent = ""; return; }
    try {
      const vm = await api("cloud/status" + (refresh ? "?refresh=1" : ""));
      $("vm-info").innerHTML = `VM ${esc(vm.vm)} <span class="pill ${esc(vm.status)}">${esc(vm.status || "unknown")}</span>
        ${vm.error ? `<span class="block">${esc(vm.error)}</span>` : ""}
        ${vm.busy_with ? " · panel job " + esc(vm.busy_with) + " using it" : ""} · builds ${esc(vm.ref)}`;
    } catch (e) {
      $("vm-info").innerHTML = `<span class="block">VM status: ${esc(e.message)}</span>`;
    }
  }

  // Developer and published states come from the VM or live site.
  async function loadRemote(refresh) {
    if (target === "local" || target === "staging" || !writable) return;
    const source = target;
    try {
      const fc = await api("regions?source=" + source + (refresh ? "&refresh=1" : ""));
      if (source !== target) return;
      remote.clear();
      fc.features.forEach((f) => remote.set(f.properties.region, f.properties));
      const warnings = fc.warnings || [];
      remoteMeta = (fc.source === "published"
        ? `Live data v${esc(fc.data_version || "?")}`
        : "Developer previews on the shared VM") +
        (warnings.length ? ` · <span class="warn" title="${esc(warnings.join("\n"))}">${warnings.length} warning(s)</span>` : "");
    } catch (e) {
      if (source !== target) return;
      remote.clear();
      remoteMeta = `<span class="block">${esc(TARGETS[source].label)} area states unavailable: ${esc(e.message)}</span>`;
    }
    rebuildTree();
  }

  // ---- map -------------------------------------------------------------
  const empty = { type: "FeatureCollection", features: [] };
  const tileProtocol = new pmtiles.Protocol();
  maplibregl.addProtocol("pmtiles", tileProtocol.tile);
  const map = new maplibregl.Map({
    container: "map", style: MapLayers.aerialStyle(),
    center: [172.5, -41.5], zoom: 5,
    ...(MapNavigation.viewFromURL(location.href) || {}),
  });
  MapNavigation.bindLinks(map, document.querySelectorAll("[data-map-page]"),
    () => target === "local" ? "local" : "published");
  map.addControl(new maplibregl.NavigationControl(), "top-right");
  const mapInteraction = new MapLayers.Interaction(map);
  const layerLegend = new MapLayers.Legend({
    beforeId: "localities-fill", interaction: mapInteraction,
    browseLabel: "selecting areas",
    label: "Map layers & status", open: true, openGroups: ["operations"],
    groups: ["operations", "source", "derived", "analysis", "basemap"],
    displayOrder: PipelineRasterPreview.sourceLayerOrder,
  });
  map.addControl(layerLegend, "top-right");
  let layerRequest = 0;
  let layersTarget = null;
  let dsmLayers = [];
  let selectedImageryAssets = [];
  let rasterQueueSignature = null;
  let rasterLayersCheckedAt = 0;
  let baseCatalogue = null;
  function applyLayers() {
    if (baseCatalogue && layersTarget === target) {
      layerLegend.setCatalogue({ ...baseCatalogue,
        layers: [...PipelineRasterPreview.catalogueLayers(baseCatalogue,
          target === "local" ? selectedImageryAssets : []), ...(target === "local" ? dsmLayers : [])] }, location.href, {
        skipAnalysis: true, skipIds: ["derived-solar-potential", "source-regional-dem"],
      });
    }
  }
  async function loadLayers() {
    if (!writable) return;
    const source = target;
    const request = ++layerRequest;
    if (layersTarget !== source) {
      layerLegend.clearDatasets();
      layerLegend.setMessages([]);
      layersTarget = source;
      baseCatalogue = null;
    }
    if (source === "staging") return;
    try {
      const catalogue = await api("layers?source=" + source);
      if (request !== layerRequest || source !== target) return;
      baseCatalogue = catalogue;
      applyLayers();
    } catch (error) {
      if (request !== layerRequest || source !== target) return;
      layerLegend.clearDatasets();
      layerLegend.setMessages(["Dataset catalogue: " + error.message]);
    }
  }

  const stateColour = ["match", ["coalesce", ["feature-state", "state"], "none"],
    ...[...T.STATES, ...T.STAGING_STATES.filter((s) => s !== "none")].flatMap((s) => [s, T.STATE_COLOURS[s]]), T.STATE_COLOURS.none];
  const isOn = (key) => ["boolean", ["feature-state", key], false];
  let mapReady = false;
  let dsmRevision = 0, dsmRunning = false, dsmTimer = null, dsmForceRefresh = false;
  function scheduleDsmView(refresh = false) {
    dsmRevision++;
    dsmForceRefresh = dsmForceRefresh || refresh;
    clearTimeout(dsmTimer);
    dsmLayers = [];
    applyLayers();
    $("dsm-status-box").hidden = target !== "local" || !writable;
    if (target !== "local" || !writable || !mapReady) return;
    if (map.getZoom() < 9) {
      $("dsm-status").textContent = "Zoom in to inspect national DSM tiles. Cached tile outlines remain visible.";
      return;
    }
    $("dsm-status").textContent = "Checking DSM tiles for this map view…";
    dsmTimer = setTimeout(runDsmView, 400);
  }
  async function runDsmView() {
    if (dsmRunning || !mapReady || target !== "local" || map.getZoom() < 9) return;
    const revision = dsmRevision;
    const bounds = map.getBounds();
    const bbox = [Math.max(-180, bounds.getWest()), Math.max(-90, bounds.getSouth()),
      Math.min(180, bounds.getEast()), Math.min(90, bounds.getNorth())];
    if (bbox[0] >= bbox[2] || bbox[1] >= bbox[3]) {
      $("dsm-status").textContent = "DSM tiles unavailable for this map extent.";
      return;
    }
    const refresh = dsmForceRefresh;
    dsmForceRefresh = false;
    dsmRunning = true;
    try {
      let offset = 0, checkedAt = null;
      const assets = [];
      for (;;) {
        const request = await api("dsm-view", { method: "POST",
          body: { bbox, refresh: refresh && offset === 0, offset } });
        let result;
        const deadline = Date.now() + 920000;
        do {
          await sleep(ESTIMATE_POLL_MS);
          result = await api("dsm-view/" + request.estimate_id);
          if (Date.now() > deadline) throw new Error("inspection timed out");
        } while (result.status === "pending");
        if (revision !== dsmRevision || target !== "local") return;
        if (result.status !== "ready") throw new Error(result.error || "inspection failed");
        if (checkedAt !== null && checkedAt !== result.metadata_checked_at) {
          scheduleDsmView();
          return;
        }
        checkedAt = result.metadata_checked_at;
        if (result.total > result.limit) {
          $("dsm-status").textContent = `${result.total} tiles in view; zoom in to inspect at most ${result.limit}.`;
          return;
        }
        assets.push(...result.assets);
        dsmLayers = PipelineRasterPreview.mapLayers(assets);
        applyLayers();
        offset += result.assets.length;
        $("dsm-status").textContent = `${offset} of ${result.total} national DSM tile(s) inspected. Metadata checked ${new Date(checkedAt * 1000).toLocaleString()}. ` +
          "Snapshot only; outlines are not valid-pixel coverage or necessarily the build source. Use Layers to query.";
        if (offset >= result.total) break;
        if (!result.assets.length) throw new Error("inspection returned an incomplete batch");
      }
    } catch (error) {
      if (revision === dsmRevision && target === "local") {
        $("dsm-status").textContent = "DSM tiles unavailable: " + error.message + ". Use Refresh DSM metadata to retry.";
      }
    } finally {
      dsmRunning = false;
      if (revision !== dsmRevision) scheduleDsmView();
    }
  }
  $("dsm-refresh").addEventListener("click", () => scheduleDsmView(true));
  map.on("moveend", () => scheduleDsmView());

  map.on("load", () => {
    map.addSource("localities", { type: "geojson", data: empty, promoteId: "linz_id" });
    map.addSource("grid-cells", { type: "geojson", data: empty, promoteId: "grid_id" });
    map.addSource("job-focus", { type: "geojson", data: empty });
    map.addLayer({ id: "localities-fill", type: "fill", source: "localities",
      paint: { "fill-color": stateColour,
               "fill-opacity": ["case", isOn("hidden"), 0,
                 isOn("selected"), 0.6,
                 ["==", ["coalesce", ["feature-state", "state"], "none"], "none"], 0.08, 0.45] } });
    map.addLayer({ id: "localities-line", type: "line", source: "localities",
      paint: { "line-color": ["case", isOn("selected"), "#111", stateColour],
               "line-opacity": ["case", isOn("hidden"), 0, 1],
               "line-width": ["case", isOn("selected"), 2.5, 0.6] } });
    map.addLayer({ id: "grid-cells-fill", type: "fill", source: "grid-cells",
      paint: { "fill-color": stateColour,
               "fill-opacity": ["case", isOn("selected"), 0.6, 0.3] } });
    map.addLayer({ id: "grid-cells-line", type: "line", source: "grid-cells",
      paint: { "line-color": ["case", isOn("selected"), "#111", "#ffffff"],
               "line-width": ["case", isOn("selected"), 2.5, 1] } });
    map.addLayer({ id: "grid-cells-label", type: "symbol", source: "grid-cells", minzoom: 11,
      layout: { "text-field": ["get", "grid_id"], "text-size": 10 },
      paint: { "text-color": "#fff", "text-halo-color": "#000", "text-halo-width": 1 } });
    map.addLayer({ id: "job-focus-fill", type: "fill", source: "job-focus",
      paint: { "fill-color": "#ffeb3b", "fill-opacity": 0.12 } });
    map.addLayer({ id: "job-focus-line", type: "line", source: "job-focus",
      paint: { "line-color": "#ffeb3b", "line-width": 5 } });
    map.addLayer({ id: "job-focus-point", type: "circle", source: "job-focus",
      filter: ["==", ["geometry-type"], "Point"],
      paint: { "circle-color": "#ffeb3b", "circle-radius": 11, "circle-stroke-color": "#212121", "circle-stroke-width": 2 } });
    layerLegend.setEntries([
      ...MapLayers.basemaps(map),
      ...[
        { id: "localities", label: "Area status", ids: ["localities-fill", "localities-line"],
          colour: T.STATE_COLOURS.built, content: $("status-legend") },
        { id: "grid-cells", label: "Partial-build grid cells", ids: ["grid-cells-fill", "grid-cells-line", "grid-cells-label"],
          colour: "#ffffff", description: "Cells appear when a locality is split for a partial local build. They show progress until the locality is built whole." },
      ].map(entry => Object.assign(entry, {
        group: "operations",
        getVisible: () => map.getLayoutProperty(entry.ids[0], "visibility") !== "none",
        queryLayers: entry.ids.filter(id => !id.endsWith("-label")),
        setVisible: on => entry.ids.forEach(id => map.setLayoutProperty(id, "visibility", on ? "visible" : "none")),
      })),
    ]);

    map.on("click", "localities-fill", (e) => {
      if (mapInteraction.active || !e.features.length) return;
      if (map.queryRenderedFeatures(e.point, { layers: ["grid-cells-fill"] }).length) return;
      const leaf = byLinz.get(e.features[0].id);
      if (!leaf || e.features[0].state.hidden) return;
      toggleLeaves(T.leavesOf(leaf));
      revealRow(leaf.id);
    });
    map.on("click", "grid-cells-fill", (e) => {
      if (mapInteraction.active || !e.features.length) return;
      const leaf = gridShown && tree.leaves.get(gridShown.cells.get(e.features[0].properties.grid_id));
      if (!leaf) return;
      toggleLeaves([leaf]);
      revealRow(leaf.id);
    });
    ["localities-fill", "grid-cells-fill"].forEach((id) => {
      map.on("mouseenter", id, () => {
        if (!mapInteraction.active) map.getCanvas().style.cursor = "pointer";
      });
      map.on("mouseleave", id, () => {
        map.getCanvas().style.cursor = mapInteraction.active?.cursor || "";
      });
    });
    mapReady = true;
    scheduleDsmView();
    loadGeometry();
  });

  async function loadGeometry() {
    if (!mapReady || !writable) return;
    try {
      const res = await fetch("/api/catalog/geometry", { headers: { "X-Pipeline-Token": token } });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      map.getSource("localities").setData(await res.json());
      $("staging-map-status").textContent = "";
      mapStates.clear();
      syncMap();
    } catch (e) {
      $("staging-map-status").textContent = `Locality boundaries unavailable: ${e.message}. The tree remains usable.`;
    }
  }

  // Feature-state changes only where a locality's colour or selection moved.
  const mapStates = new Map();
  function syncMap() {
    if (!mapReady) return;
    for (const [linz, leaf] of byLinz) {
      const s = mapState(leaf);
      const key = s.state + (s.selected ? "+" : "") + (s.hidden ? "-" : "");
      if (mapStates.get(linz) === key) continue;
      mapStates.set(linz, key);
      map.setFeatureState({ source: "localities", id: linz }, s);
    }
    if (gridShown) {
      for (const [gridId, id] of gridShown.cells) {
        const v = views.get(id);
        map.setFeatureState({ source: "grid-cells", id: gridId },
          { state: v ? v.state : "none", selected: selected.has(id) });
      }
    }
  }

  // A gridded locality shows its cells' progress until they are combined.
  function mapState(leaf) {
    const cells = leaf.children && leaf.children.length ? leaf.children : null;
    let state = (views.get(leaf.id) || {}).state || "none";
    if (cells) {
      const states = cells.map((c) => (views.get(c.id) || {}).state);
      state = states.includes("building") ? "building"
        : states.includes("failed") ? "failed" : state === "none" && states.some((s) => s === "built") ? "built" : state;
    }
    if (target === "staging") state = T.stagingClass((views.get(leaf.id) || {}).view || {});
    const sel = T.leavesOf(leaf).some((l) => selected.has(l.id));
    return { state, selected: sel, hidden: hiddenStates.has(state) };
  }

  function extend(bounds, geom) {
    if (!geom) return;
    const walk = (c) => (typeof c[0] === "number" ? bounds.extend(c) : c.forEach(walk));
    walk(geom.coordinates);
  }

  function flyTo(feature) {
    if (!feature || !feature.geometry) return;
    const bounds = new maplibregl.LngLatBounds();
    extend(bounds, feature.geometry);
    map.fitBounds(bounds, { padding: 60, maxZoom: 16 });
  }

  function zoomToNode(node) {
    const boxes = (node.bbox ? [node] : T.leavesOf(node.kind === "cell" ? node : node))
      .map((l) => l.bbox || (l.kind === "cell" && tree.leaves.get(l.parent_region) || {}).bbox).filter(Boolean);
    if (node.kind === "locality" && node.grid) showGrid(node);
    if (!boxes.length || node.kind === "cell" || node.legacy) {
      if (node.kind === "cell" || node.kind === "locality") showAreaOnMap(node.id);
      return;
    }
    const b = boxes.reduce((a, x) => [Math.min(a[0], x[0]), Math.min(a[1], x[1]), Math.max(a[2], x[2]), Math.max(a[3], x[3])]);
    map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: 50, maxZoom: 15 });
  }

  // Grid cells of one locality, drawn while its row is in use.
  let gridShown = null;
  async function showGrid(locality) {
    const grid = locality.grid;
    if (!grid || !mapReady || (gridShown && gridShown.id === locality.id)) return;
    try {
      const fc = await api(`grid-cells?region=${encodeURIComponent(locality.id)}&linz_id=${encodeURIComponent(
        grid.parent_linz_id || locality.linz_id)}&grid_size=${grid.grid_size}`);
      const cells = new Map();
      for (const [gridId, cell] of Object.entries(grid.cells)) cells.set(gridId, cell.region);
      fc.features = fc.features.filter((f) => cells.has(f.properties.grid_id));
      gridShown = { id: locality.id, cells };
      map.getSource("grid-cells").setData(fc);
      syncMap();
    } catch (e) {
      $("map-action-status").textContent = `Grid cells unavailable: ${e.message}`;
    }
  }

  let jobFocusTimer = null;
  async function showAreaOnMap(region) {
    const parentId = region.replace(/\/grid-[0-9a-f]{16}$/, "");
    const leaf = tree.leaves.get(region) || tree.leaves.get(parentId);
    if (leaf && leaf.kind === "locality" && leaf.bbox && region === parentId) {
      const b = leaf.bbox;
      map.fitBounds([[b[0], b[1]], [b[2], b[3]]], { padding: 50, maxZoom: 15 });
      revealRow(leaf.id);
      return;
    }
    let feature;
    try {
      feature = await api("localities/feature?region=" + encodeURIComponent(region));
    } catch (error) {
      $("map-action-status").textContent = `Area boundary unavailable: ${error.message}`;
      return;
    }
    if (!feature || !feature.geometry) {
      $("map-action-status").textContent = "No map boundary is available for this build area.";
      return;
    }
    $("map-action-status").textContent = "";
    const source = map.getSource("job-focus");
    if (!source) return;
    source.setData({ type: "FeatureCollection", features: [feature] });
    clearTimeout(jobFocusTimer);
    jobFocusTimer = setTimeout(() => source.setData(empty), 8000);
    flyTo(feature);
    if (tree.leaves.has(region)) revealRow(region);
  }

  // ---- tree data -------------------------------------------------------
  async function loadCatalog() {
    const version = authVersion;
    try {
      const next = await api("catalog");
      if (version !== authVersion) return;
      catalog = next;
      $("catalog-meta").textContent = `${fmtInt(catalog.regions.length)} localities`;
      $("catalog-meta").title = "National catalogue built " + fmtDate(catalog.built_at) + " UTC";
      if ($("banner").dataset.catalog) { banner(""); delete $("banner").dataset.catalog; }
    } catch (e) {
      if (version !== authVersion || e.status === 403) return;
      catalog = null;
      $("catalog-meta").textContent = "";
      if (e.status === 404) {
        banner(`No national area catalogue yet, so only areas already built here are listed.
          <a href="#config">Build it in Config</a> (about a minute and a half).`);
        $("banner").dataset.catalog = "1";
      }
    }
    rebuildTree();
  }

  async function loadStatus() {
    if (!writable) return;
    const version = authVersion;
    let next;
    try { next = await api("catalog/status"); } catch (e) { return; }
    if (version !== authVersion) return;
    const signature = JSON.stringify(next);
    if (signature === statusSignature) return;
    statusSignature = signature;
    status = next;
    const gridsChanged = Object.keys(next.grids || {}).sort().join() !==
      [...tree.leaves.values()].filter((l) => l.grid).map((l) => l.id).sort().join();
    if (gridsChanged) rebuildTree();
    else { computeViews(); render(); }
  }

  function rebuildTree() {
    const ids = new Set(Object.keys(status.regions || {}));
    remote.forEach((_, id) => ids.add(id));
    if (target === "staging") stagingSubmissions.forEach((item) => ids.add(item.region_id));
    tree = T.buildTree(catalog ? catalog.regions : [], [...ids], target === "staging" ? {} : status.grids || {});
    byLinz.clear();
    for (const leaf of tree.leaves.values()) {
      if (leaf.kind === "locality" && leaf.linz_id != null) byLinz.set(leaf.linz_id, leaf);
    }
    for (const id of [...selected]) if (!tree.leaves.has(id)) selected.delete(id);
    if (gridShown && !(tree.leaves.get(gridShown.id) || {}).grid) {
      gridShown = null;
      if (mapReady) map.getSource("grid-cells").setData(empty);
    }
    computeViews();
    if (target === "staging") {
      for (const id of [...selected]) if (!selectable(tree.leaves.get(id))) selected.delete(id);
    }
    render();
  }

  function computeViews() {
    views.clear();
    const staging = target === "staging" ? T.stagingRegions(stagingSubmissions, stagingVersions) : null;
    for (const leaf of tree.leaves.values()) {
      const view = T.rowView(status.regions[leaf.id], staging ? staging.get(leaf.id) : remote.get(leaf.id), target);
      views.set(leaf.id, { view, state: T.lifecycle(view) });
    }
  }

  // ---- tree rendering --------------------------------------------------
  const filtering = () => !!query || activeFilters.size > 0 || hiddenStates.size > 0;
  function visible(leaf) {
    const v = views.get(leaf.id);
    if (!v || hiddenStates.has(target === "staging" ? T.stagingClass(v.view) : v.state)) return false;
    return T.matchesQuery(tree, leaf, query) && T.passesFilters(v.view, v.state, activeFilters);
  }

  function rollup(leaves) {
    const counts = {};
    leaves.forEach((l) => { const s = views.get(l.id).state; counts[s] = (counts[s] || 0) + 1; });
    const bar = T.STATES.filter((s) => counts[s]).map((s) =>
      `<span style="flex:${counts[s]};background:${T.STATE_COLOURS[s]}"></span>`).join("");
    const title = T.STATES.filter((s) => counts[s]).map((s) => `${stateLabel(s)}: ${counts[s]}`).join(", ");
    const built = target === "staging" ? counts.staged || 0 : (counts.built || 0) + (counts.published || 0);
    const result = target !== "staging" ? `${fmtInt(built)} built`
      : !stagingInventoryLoaded ? "staging unknown"
        : stagingInventoryIncomplete ? `${fmtInt(built)} known staged` : `${fmtInt(built)} staged`;
    return `<span class="meta"><span class="rollup" title="${esc(title)}">${bar}</span> ${fmtInt(leaves.length)} · ${result}</span>`;
  }

  function stateLabel(state) {
    if (target === "staging" && state === "none") return stagingInventoryLoaded && !stagingInventoryIncomplete ? "Not staged" : "Unknown";
    if (target === "staging" && T.STAGING_LABELS[state]) return T.STAGING_LABELS[state];
    return T.STATE_LABELS[state];
  }
  function stateHtml(state) {
    return `<span class="state"><span class="dot ${state}" style="background:${T.STATE_COLOURS[state]}"></span>${esc(stateLabel(state))}</span>`;
  }

  function tagsHtml(leaf, v) {
    const tags = [];
    if (target === "staging" && v.view.staged) {
      const state = T.stagingClass(v.view);
      tags.push(`<span class="tag${state === "staged-stale" ? " stale" : ""}">${esc(stateLabel(state))}</span>`);
    }
    if (v.view.stale && target !== "staging") tags.push('<span class="tag stale" title="Built with an older solar model">stale</span>');
    if (v.view.options && v.view.options.include_imagery === false) tags.push('<span class="tag" title="Built without aerial imagery">no imagery</span>');
    if (leaf.grid) tags.push(`<span class="tag" title="Building as grid cells">grid ${leaf.grid.built_cells}/${Object.keys(leaf.grid.cells).length}</span>`);
    if (leaf.legacy) tags.push(target === "staging"
      ? '<span class="tag" title="Not in the national catalogue; a locality boundary may be unavailable">other</span>'
      : '<span class="tag" title="Not in the national catalogue">local</span>');
    return tags.join("");
  }

  function groupRow(node, depth, leaves, open) {
    const all = T.leavesOf(node).filter((leaf) => visible(leaf) && selectable(leaf));
    const check = T.checkState(node, selected, (leaf) => visible(leaf) && selectable(leaf));
    const total = T.leavesOf(node).reduce((n, l) => n + (l.buildings || 0), 0);
    return `<div class="row lvl-${Math.min(depth, 2)}" style="--depth:${depth}" data-id="${esc(node.id)}" role="treeitem" aria-expanded="${open}">
      <span class="twisty" data-twisty="${esc(node.id)}" aria-label="${open ? "Collapse" : "Expand"}">${open ? "▾" : "▸"}</span>
      <input type="checkbox" data-group="${esc(node.id)}" ${check === "all" ? "checked" : ""} ${check === "some" ? "data-indet" : ""}
        ${writable && all.length ? "" : "disabled"} aria-label="Select ${esc(node.name)}">
      <span class="name" data-zoom="${esc(node.id)}" title="Zoom to ${esc(node.name)}">${esc(node.name)}${node.grid ? tagsHtml(node, views.get(node.id)) : ""}</span>
      ${rollup(leaves)}
      <span class="meta">${total ? fmtInt(total) : ""}</span></div>`;
  }

  function leafRow(leaf, depth, crumb) {
    const v = views.get(leaf.id);
    const open = openDetail.has(leaf.id);
    return `<div class="row lvl-3${highlighted === leaf.id ? " hl" : ""}" style="--depth:${depth}" data-id="${esc(leaf.id)}" role="treeitem">
      <span class="twisty" data-twisty="${esc(leaf.id)}" aria-label="Details">${open ? "▾" : "▸"}</span>
      <input type="checkbox" data-leaf="${esc(leaf.id)}" ${selected.has(leaf.id) ? "checked" : ""} ${writable && selectable(leaf) ? "" : "disabled"}
        aria-label="Select ${esc(leaf.name)}">
      <span class="name" data-zoom="${esc(leaf.id)}" title="${esc(leaf.id)}">${esc(leaf.name)}${tagsHtml(leaf, v)}
        ${crumb ? `<div class="crumb">${esc(T.breadcrumb(tree, leaf.id))}</div>` : ""}</span>
      ${stateHtml(v.state)}
      <span class="meta">${leaf.buildings != null ? fmtInt(leaf.buildings) : ""}</span></div>
      ${open ? detailHtml(leaf, depth) : ""}`;
  }

  function optionsText(o) {
    if (!o) return "";
    return [o.include_imagery === false ? "no imagery" : o.include_imagery ? "imagery" : null,
            o.paid_referee ? "paid referee" : null,
            o.existing_raster_policy === "strict" ? "strict raster provenance" :
              o.existing_raster_policy === "refresh" ? "refresh rasters" : null].filter(Boolean).join(", ");
  }

  function detailHtml(leaf, depth) {
    const { view, state } = views.get(leaf.id);
    if (target === "staging") {
      const versions = view.versions || [];
      return `<div class="detail" style="--depth:${depth}">
        ${versions.length ? `<label>Submission version
          <select data-staging-version="${esc(leaf.id)}" aria-label="Submission version for ${esc(leaf.name)}">
          ${versions.map((item) => `<option value="${esc(item.staging_id)}" ${item.staging_id === view.selected_id ? "selected" : ""}>${esc(fmtDate(item.staged_at) || "Date unknown")} · ${esc(item.staging_id)}${item.importable === false ? " · original manifest missing" : ""}</option>`).join("")}
          </select></label>
          ${versions.map((item) => item.staging_id === view.selected_id
            ? `<div>${esc(fmtInt(item.bytes))} bytes · ${esc(fmtInt(item.artifact_count))} files · source SHA-256 <code>${esc(item.source_manifest_sha256)}</code></div>`
            : "").join("")}
          <div>Compared with this checkout: code ${esc((view.freshness || {}).code || "unknown")} · PV assumptions ${esc((view.freshness || {}).assumptions || "unknown")} · source data unknown.</div>
          <div class="muted">Code compares geometry and yield fingerprints, not every code change. Source data has not been compared. Checked ${esc(fmtDate(stagingCheckedAt) || "at an unknown time")} UTC.</div>
          <div class="muted">${view.importable ? "Manifest metadata checked; artifact payloads are not verified." : "Original source manifest missing; this version cannot be imported or selected. Upload it again."}</div>`
        : `<div class="muted">${!stagingInventoryLoaded ? "Cloud inventory has not been loaded." : stagingInventoryIncomplete
          ? "This area may be among submissions that could not be read." : "No committed submission found in the last inventory."}</div>`}
      </div>`;
    }
    const rough = T.roughSeconds(leaf.buildings, status.calibration);
    const facts = [];
    if (leaf.buildings != null) facts.push(["Buildings", fmtInt(leaf.buildings) + (leaf.area_km2 != null ? ` · ${fmtArea(leaf.area_km2)}` : "")]);
    if (rough != null && target === "local") facts.push(["Rough build time", "≈ " + fmtDur(rough) + " (estimate gives the real figure)"]);
    facts.push(["Status", stateHtml(state)]);
    if (view.built_at) facts.push(["Last built", esc(fmtDate(view.built_at)) + (view.options ? ` · ${esc(optionsText(view.options))}` : "")]);
    if (view.n != null) facts.push(["Result", `${fmtInt(view.n)} buildings${view.kwp != null ? ` · ${fmtInt(Math.round(view.kwp))} kWp` : ""}`]);
    if (view.stale) facts.push(["Model", '<span class="warn">Built with an older solar model; rebuild with Yield only to refresh.</span>']);
    if (view.live) facts.push(["Live", esc(view.live)]);
    if (view.latest && view.latest.job_error) facts.push(["Finalisation error", esc(view.latest.job_error)]);
    if (leaf.grid) {
      const g = leaf.grid;
      const n = Object.keys(g.cells).length;
      const ready = g.built_cells === n && !g.active_cells;
      facts.push(["Grid", `${g.grid_size} × ${g.grid_size}: ${fmtInt(g.built_cells)} of ${fmtInt(n)} estimated cells built
        ${g.active_cells ? ` · ${g.active_cells} active` : ""}
        <button class="small" data-combine="${esc(leaf.id)}" ${writable && ready && target === "local" ? "" : "disabled"}
          title="${ready ? "Build the locality whole; it reuses the cells' downloads" : "Available when every estimated cell has built"}">Combine</button>`]);
    }
    const links = [];
    if (view.latest && view.latest.finalisation_job_id &&
        view.latest.finalisation_job_id !== view.latest.job_id) {
      links.push(`<button class="small job-title" data-job="${esc(view.latest.finalisation_job_id)}">Selection finalisation / log</button>`);
    }
    if (view.preview_url) links.push(`<a href="${esc(view.preview_url)}" target="_blank" rel="noopener">${target === "published" ? "Open live map" : "Open preview"}</a>`);
    const history = view.history.slice(0, 8).map((h) => `<tr>
        <td>${esc(fmtDate(h.at))}</td><td><span class="pill ${esc(h.status)}">${esc(h.status)}</span>
          ${PipelineProgress.renderFinalisation(h)}</td>
        <td>${esc(optionsText(h))}</td><td>${esc(h.git || "")}</td>
        <td>${h.report_url ? `<a href="${esc(h.report_url)}" target="_blank" rel="noopener">report</a>` : ""}
          ${h.job_id ? `<button class="small job-title" data-job="${esc(h.job_id)}">job</button>` : ""}</td></tr>`).join("");
    return `<div class="detail" style="--depth:${depth}">
      <dl>${facts.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("")}</dl>
      ${links.length ? `<div class="links">${links.join(" ")}</div>` : ""}
      ${history ? `<table><tr><th>Attempt</th><th>Status</th><th>Options</th><th>Code</th><th></th></tr>${history}</table>
        ${view.history.length > 8 ? `<div class="muted">${view.history.length - 8} older attempt(s) not shown.</div>` : ""}`
        : `<div class="muted">No ${esc(TARGETS[target].label.toLowerCase())} attempts recorded.</div>`}</div>`;
  }

  function renderNode(node, depth, out, autoOpen) {
    const isGroup = node.kind !== "locality" && node.kind !== "cell" || (node.children && node.children.length);
    if (!isGroup) {
      if (visible(node)) out.push(leafRow(node, depth, false));
      return;
    }
    const leaves = T.leavesOf(node).filter(visible);
    if (!leaves.length) return;
    const open = expanded.has(node.id) || autoOpen;
    out.push(groupRow(node, depth, leaves, open));
    if (!open) return;
    if (node.kind === "locality") out.push(detailHtml(node, depth + 1));
    node.children.forEach((child) => renderNode(child, depth + 1, out, autoOpen));
  }

  function render() {
    const sort = $("sort").value;
    const out = [];
    const all = [...tree.leaves.values()].filter((l) => !(l.children && l.children.length));
    const shown = all.filter(visible);
    if (sort === "geo") {
      const autoOpen = filtering() && shown.length <= AUTO_EXPAND_LIMIT;
      tree.nodes.forEach((n) => renderNode(n, 0, out, autoOpen));
    } else {
      const items = shown.map((leaf) => Object.assign({ leaf }, views.get(leaf.id)));
      items.sort((a, b) => T.SORTS[sort](a, b) || String(a.leaf.name).localeCompare(String(b.leaf.name)));
      items.slice(0, FLAT_ROW_LIMIT).forEach((i) => out.push(leafRow(i.leaf, 0, true)));
      if (items.length > FLAT_ROW_LIMIT) {
        out.push(`<p class="muted" style="padding:6px 10px">Showing the first ${FLAT_ROW_LIMIT} of ${fmtInt(items.length)};
          search or filter to narrow the list.</p>`);
      }
    }
    if (!out.length) {
      out.push(`<p class="muted" style="padding:10px">${tree.leaves.size ? "No areas match the search and filters."
        : writable ? "Loading areas…" : "Open the link printed by tools/pipeline_web.py to list areas."}</p>`);
    }
    const box = $("tree");
    const focused = document.activeElement;
    const focusKey = focused && box.contains(focused)
      ? ["data-leaf", "data-group", "data-zoom", "data-twisty"].find((a) => focused.hasAttribute(a)) : null;
    const focusValue = focusKey && focused.getAttribute(focusKey);
    box.innerHTML = out.join("");
    box.querySelectorAll("[data-indet]").forEach((cb) => { cb.indeterminate = true; });
    if (focusKey) {
      const again = box.querySelector(`[${focusKey}="${CSS.escape(focusValue)}"]`);
      if (again) again.focus({ preventScroll: true });
    }
    renderLegend(all);
    renderActions();
    syncMap();
  }

  function renderLegend(all) {
    const counts = {};
    all.forEach((l) => { const v = views.get(l.id); const s = target === "staging" ? T.stagingClass(v.view) : v.state; counts[s] = (counts[s] || 0) + 1; });
    const states = target === "staging" ? T.STAGING_STATES : T.STATES.filter((s) => s !== "staged");
    $("status-legend").innerHTML = `<b>${esc(TARGETS[target].label)} status</b>` + states.map((s) =>
      `<button class="item${hiddenStates.has(s) ? " off" : ""}" data-state="${s}" aria-pressed="${!hiddenStates.has(s)}"
         title="Show or hide ${esc(stateLabel(s).toLowerCase())} areas in the list and map">
        <span class="dot" style="background:${T.STATE_COLOURS[s]}"></span>${esc(stateLabel(s))}
        <span class="muted" style="margin-left:auto">${fmtInt(counts[s] || 0)}</span></button>`).join("") +
      (remoteMeta ? `<div class="muted">${remoteMeta}</div>` : "");
  }

  $("status-legend").addEventListener("click", (e) => {
    const b = e.target.closest("[data-state]");
    if (!b) return;
    const s = b.dataset.state;
    if (hiddenStates.has(s)) hiddenStates.delete(s); else hiddenStates.add(s);
    render();
  });

  function revealRow(id) {
    (tree.parents.get(id) || []).forEach((p) => expanded.add(p.id));
    highlighted = id;
    if (hiddenStates.size || activeFilters.size || query) {
      const leaf = tree.leaves.get(id);
      if (leaf && !visible(leaf)) $("act-notes").textContent = "That area is hidden by the current search or filters.";
    }
    render();
    const row = $("tree").querySelector(`[data-id="${CSS.escape(id)}"]`);
    if (row) row.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  function selectable(leaf) {
    const row = views.get(leaf.id) || {};
    return target !== "staging" || (row.state === "staged" && row.view.importable);
  }
  function toggleLeaves(leaves) {
    if (!writable) return;
    leaves = leaves.filter(selectable);
    if (!leaves.length) return;
    const on = !leaves.every((l) => selected.has(l.id));
    leaves.forEach((l) => (on ? selected.add(l.id) : selected.delete(l.id)));
    if (on && target !== "local") leaves.filter((l) => l.kind === "cell").forEach((l) => selected.delete(l.id));
  }

  const findNode = (id) => tree.leaves.get(id) || (function search(nodes) {
    for (const n of nodes) {
      if (n.id === id) return n;
      if (n.children && n.kind !== "locality") { const hit = search(n.children); if (hit) return hit; }
    }
    return null;
  })(tree.nodes);

  $("tree").addEventListener("click", (e) => {
    const el = e.target.closest("[data-twisty], [data-zoom], [data-combine], [data-job]");
    if (!el) return;
    if (el.dataset.twisty) {
      const node = findNode(el.dataset.twisty);
      const set = node && (node.kind === "cell" || (node.kind === "locality" && !(node.children && node.children.length)))
        ? openDetail : expanded;
      const id = el.dataset.twisty;
      if (set.has(id)) set.delete(id); else set.add(id);
      if (node && node.grid && set.has(id)) showGrid(node);
      render();
    } else if (el.dataset.zoom) {
      const node = findNode(el.dataset.zoom);
      if (node) { highlighted = node.id; zoomToNode(node); render(); }
    } else if (el.dataset.combine) {
      openBuild([el.dataset.combine], { combine: true });
    } else if (el.dataset.job) {
      showJob(el.dataset.job);
    }
  });

  $("tree").addEventListener("change", (e) => {
    const el = e.target;
    if (el.dataset.stagingVersion) {
      stagingVersions.set(el.dataset.stagingVersion, el.value);
      computeViews();
      if (!selectable(tree.leaves.get(el.dataset.stagingVersion))) selected.delete(el.dataset.stagingVersion);
    } else if (el.dataset.leaf) {
      if (el.checked) selected.add(el.dataset.leaf); else selected.delete(el.dataset.leaf);
    } else if (el.dataset.group) {
      const node = findNode(el.dataset.group);
      if (!node) return;
      const leaves = T.leavesOf(node).filter((leaf) => visible(leaf) && selectable(leaf));
      if (T.checkState(node, selected, (leaf) => visible(leaf) && selectable(leaf)) === "all") leaves.forEach((l) => selected.delete(l.id));
      else toggleLeaves(leaves.filter((l) => !selected.has(l.id)));
    }
    render();
  });

  // ---- tools: search, filters, sort ------------------------------------
  $("filters").innerHTML = T.FILTERS.map(([key, label]) =>
    `<button class="chip" data-filter="${key}" aria-pressed="false">${esc(label)}</button>`).join("");
  $("filters").addEventListener("click", (e) => {
    const b = e.target.closest("[data-filter]");
    if (!b) return;
    const key = b.dataset.filter;
    if (activeFilters.has(key)) activeFilters.delete(key); else activeFilters.add(key);
    b.classList.toggle("on", activeFilters.has(key));
    b.setAttribute("aria-pressed", activeFilters.has(key));
    render();
  });
  let searchTimer = null;
  $("q").addEventListener("input", () => {
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => { query = $("q").value.trim(); render(); }, 150);
  });
  $("sort").value = stored("pipelineSort") || "geo";
  $("sort").addEventListener("change", () => { store("pipelineSort", $("sort").value); render(); });
  $("collapse-all").addEventListener("click", () => { expanded.clear(); openDetail.clear(); render(); });
  $("select-matching").addEventListener("click", () => {
    const leaves = [...tree.leaves.values()].filter((l) => !(l.children && l.children.length) && visible(l))
      .filter((l) => (target === "local" || l.kind !== "cell") && selectable(l));
    if (leaves.length > 200 && !confirm(`Select all ${fmtInt(leaves.length)} matching areas?`)) return;
    leaves.forEach((l) => selected.add(l.id));
    render();
  });

  // ---- selection bar ---------------------------------------------------
  const selectedLeaves = () => [...selected].map((id) => tree.leaves.get(id)).filter(Boolean);
  function activeJobsFor(id) {
    return PipelineProgress.matchingJobsForRegion(queueJobs, [], id, target)
      .filter((j) => j.status === "queued" || j.status === "running");
  }
  let selListOpen = false;
  let selSumHtml = null;
  $("sel-sum").addEventListener("toggle", (e) => {
    if (e.target.tagName === "DETAILS") selListOpen = e.target.open;
  }, true);
  // Mirrors the server rule (stage_refusal in tools/pipeline_webui/server.py):
  // a whole region, built, whose latest local build succeeded and which no
  // queued or running local job includes.
  function stageRefusal(leaf) {
    if (leaf.kind === "cell") return "grid cell";
    const view = status.regions[leaf.id] || {};
    if (view.staging_now) return "being staged";
    if (!view.built) return "not built";
    if (view.latest_local_status && view.latest_local_status !== "succeeded") return "last build " + view.latest_local_status;
    if (PipelineProgress.matchingJobsForRegion(queueJobs, [], leaf.id, "local")
      .some((j) => j.status === "queued" || j.status === "running")) return "in queue";
    return null;
  }
  function renderActions() {
    const leaves = selectedLeaves();
    const buildings = leaves.reduce((n, l) => n + (l.buildings || 0), 0);
    const rough = leaves.reduce((n, l) => n + (T.roughSeconds(l.buildings, status.calibration) || 0), 0);
    const counts = {};
    leaves.forEach((l) => { const s = views.get(l.id).state; counts[s] = (counts[s] || 0) + 1; });
    const active = leaves.filter((l) => activeJobsFor(l.id).length);
    const cancellable = active;
    const html = leaves.length
      ? `<details><summary><b>${fmtInt(leaves.length)} selected</b> · ${fmtInt(buildings)} buildings
          ${target === "local" && rough ? ` · <span title="Processing time only; Build… adds download time and size">≈ ${fmtDur(rough)} compute</span>` : ""}
          · ${T.STATES.filter((s) => counts[s]).map((s) => `${counts[s]} ${T.STATE_LABELS[s].toLowerCase()}`).join(", ")}</summary>
          <div style="max-height:140px;overflow:auto">${leaves.map((l) => `<div>
            <button class="small" data-unselect="${esc(l.id)}" aria-label="Remove ${esc(l.name)}">✕</button>
            <span class="name" data-zoom-sel="${esc(l.id)}">${esc(l.name)}</span>
            <span class="crumb">${esc(T.breadcrumb(tree, l.id))}</span> ${stateHtml(views.get(l.id).state)}</div>`).join("")}</div></details>`
      : '<span class="muted">Tick areas in the list or click them on the map.</span>';
    // Status and queue polls call this every few seconds; rewriting identical
    // HTML would reset the list's scroll position.
    if (html !== selSumHtml) {
      $("sel-sum").innerHTML = html;
      selSumHtml = html;
      const list = $("sel-sum").querySelector("details");
      if (list) list.open = selListOpen;
    }
    const defaultLocal = target === "local" && leaves.every((leaf) => leaf.kind !== "cell");
    $("act-build").disabled = !writable || !leaves.length || defaultsQueueing || (!defaultLocal && !!active.length);
    $("act-build").title = active.length && !defaultLocal
      ? `${fmtInt(active.length)} selected area(s) are already queued or running; remove them from the selection or cancel their job(s).`
      : defaultLocal ? "Queue selected areas with defaults; existing work is skipped."
        : "Build the selected areas.";
    $("act-data-plan").disabled = !writable || !leaves.length;
    $("act-cancel").disabled = !writable || !cancellable.length;
    $("act-clear").disabled = !leaves.length;
    cloudPushButtons();
    mixedButtons();
  }

  $("sel-sum").addEventListener("click", (e) => {
    const rm = e.target.closest("[data-unselect]");
    const zoom = e.target.closest("[data-zoom-sel]");
    if (rm) { selected.delete(rm.dataset.unselect); render(); }
    else if (zoom) { const leaf = tree.leaves.get(zoom.dataset.zoomSel); if (leaf) { zoomToNode(leaf); revealRow(leaf.id); } }
  });
  $("act-clear").addEventListener("click", () => { selected.clear(); render(); });
  $("act-data-plan").addEventListener("click", () => openBuild([...selected], { plan: true }));
  $("act-build").addEventListener("click", async () => {
    const leaves = selectedLeaves();
    if (target !== "local" || leaves.some((leaf) => leaf.kind === "cell")) {
      openBuild([...selected], { autoQueue: true });
      return;
    }
    if (!writable || !leaves.length || defaultsQueueing) return;
    defaultsQueueing = true;
    $("act-build").disabled = true;
    let queued = 0;
    const skipped = [], errors = [];
    const selectionId = (window.crypto && crypto.randomUUID)
      ? crypto.randomUUID().replaceAll("-", "")
      : `${Date.now().toString(16)}${Math.random().toString(16).slice(2)}`;
    const candidateRegions = leaves.map((leaf) => leaf.id);
    for (let i = 0; i < leaves.length; i += 100) {
      try {
        const result = await api("jobs/defaults", {method: "POST",
          body: {
            regions: leaves.slice(i, i + 100).map((leaf) => leaf.id),
            candidate_selection_id: selectionId,
            candidate_regions: i + 100 >= leaves.length ? candidateRegions : undefined,
            candidate_finalizer: i + 100 >= leaves.length,
          }});
        queued += result.job_ids.length;
        skipped.push(...result.skipped);
        leaves.slice(i, i + 100).forEach((leaf) => selected.delete(leaf.id));
      } catch (error) {
        errors.push(error.message);
      }
    }
    defaultsQueueing = false;
    $("act-notes").textContent = `Queued ${queued} job(s).` +
      (skipped.length ? ` Already building or being staged: ${skipped.join(", ")}.` : "") +
      (errors.length ? ` Could not queue ${errors.length} batch(es): ${errors.join("; ")}.` : "");
    if (queued) $("stage-queue").open = true;
    render();
    loadQueue();
    loadStatus();
  });
  $("act-cancel").addEventListener("click", async () => {
    const jobs = new Map();
    selectedLeaves().forEach((l) => activeJobsFor(l.id).forEach((j) => jobs.set(j.job_id, j)));
    const running = [...jobs.values()].filter((j) => j.status === "running").length;
    if (!confirm(`Cancel ${jobs.size} job(s)${running ? `, including ${running} running (finished regions are kept)` : ""}?`)) return;
    let failed = 0;
    for (const id of jobs.keys()) {
      try { await api(`jobs/${encodeURIComponent(id)}/cancel`, { method: "POST", body: {} }); } catch (e) { failed++; }
    }
    $("act-notes").textContent = failed ? `${failed} job(s) could not be cancelled.` : `Cancelled ${jobs.size} job(s).`;
    loadQueue();
    loadStatus();
  });

  // ---- build card in the queue -----------------------------------------
  let build = null;  // {ids, combine, imageryChoices, target, estimates, autoQueue, queueing}
  let buildRevision = 0;
  async function refreshImageryIndex() {
    if (!build || !build.estimates || target === "published") return;
    const revision = ++buildRevision;
    const estimateIds = build.estimates.map((est) => est.estimate_id);
    $("start-btn").disabled = true;
    $("imagery-preview-refresh").disabled = true;
    $("estimate").innerHTML = "<p class='muted'>Refreshing imagery survey index…</p><progress></progress>";
    $("build-summary").textContent = "Refreshing imagery…";
    try {
      const started = await api("imagery-preview", { method: "POST",
        body: { estimate_ids: estimateIds, refresh: true } });
      let result;
      const deadline = Date.now() + 920000;
      do {
        await sleep(ESTIMATE_POLL_MS);
        if (!build || revision !== buildRevision) return;
        result = await api("estimate/" + started.estimate_id);
        if (Date.now() > deadline) throw new Error("imagery index refresh timed out");
      } while (result.status === "pending");
      if (!build || revision !== buildRevision) return;
      if (result.status !== "ready") throw new Error(result.error || "imagery index refresh failed");
      await estimateBuild();
    } catch (error) {
      if (build && revision === buildRevision) {
        $("estimate").innerHTML = `<div class="block">Imagery index refresh failed: ${esc(error.message)}.</div>`;
        $("imagery-preview-refresh").disabled = false;
      }
    }
  }

  function syncBuildLayout() {
    const panel = $("build-dialog");
    $("activity").classList.toggle("build-expanded", !panel.hidden && panel.open);
  }

  function closeBuild() {
    buildRevision++;
    build = null;
    $("build-dialog").open = false;
    $("build-dialog").hidden = true;
    syncBuildLayout();
  }

  function openBuild(ids, { combine, plan = false, autoQueue = false } = {}) {
    if (!writable || !ids.length) return;
    build = {
      ids,
      combine: !!combine,
      imageryChoices: {},
      target,
      autoQueue: !!autoQueue,
      queueing: false,
      selectionId: (window.crypto && crypto.randomUUID) ? crypto.randomUUID().replaceAll("-", "") :
        `${Date.now().toString(16)}${Math.random().toString(16).slice(2)}`,
    };
    $("imagery-options").hidden = target === "published";
    $("opt-workers").disabled = target !== "local";
    $("opt-workers").value = "1";
    $("opt-existing-raster").disabled = target === "published";
    $("build-title").textContent = combine
      ? `Combine ${tree.leaves.get(ids[0]).name}: build it whole`
      : plan ? `Plan datasets for ${ids.length} selected area(s)`
        : `Build ${ids.length} selected area(s)`;
    $("build-summary").textContent = "Planning…";
    $("build-target").textContent = TARGETS[target].label;
    $("build-target").className = "pill " + target;
    $("build-grid").hidden = target !== "local" || combine || !ids.some((id) => (tree.leaves.get(id) || {}).kind === "locality");
    if (combine) $("opt-grid").value = "off";
    // Paid options start off every time the build card opens; browsers may restore old form state.
    $("opt-referee").checked = false;
    $("opt-referee").disabled = !$("opt-imagery").checked;
    $("build-dialog").hidden = false;
    $("build-dialog").open = true;
    $("stage-queue").open = true;
    syncBuildLayout();
    estimateBuild();
  }

  ["opt-imagery", "opt-referee", "opt-grid", "opt-existing-raster"].forEach((id) => $(id).addEventListener("change", () => {
    if (!$("opt-imagery").checked) $("opt-referee").checked = false;
    $("opt-referee").disabled = !$("opt-imagery").checked;
    if (build) estimateBuild();
  }));
  $("build-cancel").addEventListener("click", closeBuild);
  $("build-dialog").addEventListener("toggle", syncBuildLayout);
  $("imagery-preview-refresh").addEventListener("click", refreshImageryIndex);
  $("estimate").addEventListener("change", (event) => {
    const input = event.target.closest("select[data-imagery-region]");
    if (!input || !build) return;
    build.imageryChoices[input.dataset.imageryRegion] = Number(input.value);
    estimateBuild();
  });

  // Batches for /api/estimate: whole regions by up to max_regions, and one
  // grid selection per locality (new grids list every cell).
  async function planBatches(ids, gridChoice) {
    const regions = [];
    const selections = new Map();
    for (const id of ids) {
      const leaf = tree.leaves.get(id);
      if (!leaf) continue;
      if (leaf.kind === "cell") {
        const parent = tree.leaves.get(leaf.parent_region);
        const key = leaf.parent_region + "@" + parent.grid.grid_size;
        if (!selections.has(key)) {
          selections.set(key, { parent_region: leaf.parent_region, parent_linz_id: parent.grid.parent_linz_id || parent.linz_id,
                                grid_size: parent.grid.grid_size, grid_ids: [] });
        }
        selections.get(key).grid_ids.push(leaf.grid_id);
        continue;
      }
      const size = target !== "local" || gridChoice === "off" || leaf.linz_id == null ? null
        : gridChoice === "auto" ? T.autoGridSize(leaf.buildings) : Number(gridChoice);
      if (!size) { regions.push(id); continue; }
      const fc = await api(`grid-cells?region=${encodeURIComponent(id)}&linz_id=${leaf.linz_id}&grid_size=${size}`);
      selections.set(id + "@" + size, { parent_region: id, parent_linz_id: leaf.linz_id, grid_size: fc.grid_size || size,
                                        grid_ids: fc.features.map((f) => f.properties.grid_id) });
    }
    const batches = [];
    for (let i = 0; i < regions.length; i += maxRegions) batches.push({ regions: regions.slice(i, i + maxRegions) });
    selections.forEach((selection) => batches.push({ selection }));
    return batches;
  }

  async function estimateBuild() {
    if (!writable) return;
    build.sessionChanged = false;
    const revision = ++buildRevision;
    const current = () => revision === buildRevision && build;
    $("start-btn").disabled = true;
    selectedImageryAssets = [];
    applyLayers();
    $("imagery-preview-refresh").disabled = true;
    $("build-foot-note").textContent = "";
    const options = { target, include_imagery: $("opt-imagery").checked,
      paid_referee: $("opt-referee").checked,
      existing_raster_policy: $("opt-existing-raster").value };
    if (target !== "published" && options.include_imagery) options.imagery_choices = build.imageryChoices;
    const progress = (text) => {
      $("estimate").innerHTML = `<p class="muted">${esc(text)}</p><progress></progress>`;
      $("build-summary").textContent = "Planning…";
    };
    progress("Planning…");
    const estimates = [];
    const errors = [];
    try {
      const batches = await planBatches(build.ids, build.combine ? "off" : $("opt-grid").value);
      build.candidateRegions = batches.every((batch) => batch.regions)
        ? batches.flatMap((batch) => batch.regions) : null;
      for (const [i, batch] of batches.entries()) {
        if (!current()) return;
        progress(`Estimating batch ${i + 1} of ${batches.length}… (reusing council outlines, then checking raster tiles, imagery metadata and cache state; a first council export may take longer)`);
        try {
          const { estimate_id } = await api("estimate", { method: "POST", body: Object.assign({}, batch, options) });
          let est;
          for (;;) {
            est = await api("estimate/" + estimate_id);
            if (est.status !== "pending") break;
            await sleep(ESTIMATE_POLL_MS);
            if (!current()) return;
          }
          if (est.status === "error") throw new Error(est.error);
          estimates.push(est);
        } catch (e) {
          errors.push(`Batch ${i + 1}: ${e.message}`);
        }
      }
    } catch (e) {
      errors.push(e.message);
    }
    if (!current()) return;
    build.estimates = estimates;
    selectedImageryAssets = estimates.flatMap(est => est.raster_plan?.batch?.assets || []);
    applyLayers();
    renderEstimates(estimates, errors);
    $("imagery-preview-refresh").disabled = !estimates.length;
  }

  function rowLabel(r) {
    if (r.grid_size) {
      const parent = tree.leaves.get(r.parent_region);
      return `${parent ? parent.name : r.parent_region} · cell ${(r.grid_ids || []).join(", ")} (${r.grid_size}×${r.grid_size})`;
    }
    const leaf = tree.leaves.get(r.region);
    return leaf ? `${leaf.name} <span class="crumb">${esc(T.breadcrumb(tree, r.region))}</span>` : esc(r.region);
  }

  function renderEstimates(estimates, errors) {
    const ok = estimates.filter((e) => !(e.blockers || []).length);
    const blocked = estimates.length - ok.length;
    const rows = estimates.flatMap((est) => est.regions.map((r) => `<tr>
        <td>${r.grid_size ? esc(rowLabel(r)) : rowLabel(r)}${r.elevation === "synthetic" ? " <span class='warn'>(no LiDAR)</span>" : ""}
          ${r.imagery_selected ? `<label>Build imagery
            <select data-imagery-region="${esc(r.region)}" aria-label="Build imagery for ${esc(r.region)}">
              ${(r.imagery_candidates || []).map((s, i) => `<option value="${s.imagery_id}" ${s.imagery_id === r.imagery_selected.imagery_id ? "selected" : ""}>${i === 0 ? "Recommended: " : ""}${esc(s.name)} · ${s.resolution_m} m · ${esc(s.flown_to)} · ${Math.round(s.coverage_fraction * 100)}% coverage</option>`).join("")}
            </select></label>
            <div class="muted">Selected imagery is pinned to this estimate and acquired through the native tile cache; processed at 0.1 m. Reference imagery remains a separate input when needed.</div>` : ""}
          ${(r.raster_sources || []).map((s) => `<div class="muted">${esc(s.role)}: ${esc(s.state === "mapped" ? "native tile cache" : s.state === "exports_fallback" ? "LINZ export" : s.state)}${s.layer_id ? ` (LINZ layer ${esc(s.layer_id)})` : ""}</div>`).join("")}
          ${(r.warnings || []).map((w) => `<div class="warn">${esc(w)}</div>`).join("")}
          ${(r.blockers || []).map((w) => `<div class="block">${esc(w)}</div>`).join("")}
          ${Number.isFinite(r.raster_metadata_checked_at) && Math.abs(r.raster_metadata_checked_at) <= 8.64e12 ? `<div class="muted">STAC metadata checked: ${esc(new Date(r.raster_metadata_checked_at * 1000).toISOString())}; rechecked at admission if overdue.</div>` : ""}
          ${r.raster_plan_sha256 ? `<div class="muted">Approved raster plan SHA-256: <code>${esc(r.raster_plan_sha256)}</code></div>` : ""}</td>
        <td class="num">${fmtInt(r.buildings)}</td><td class="num">${fmtArea(r.bbox_km2)}</td>
        <td class="num">${fmtGb(r.download_gb)}</td><td class="num">${fmtDur(r.total_s)}</td></tr>`)).join("");
    const sum = (f) => ok.reduce((n, e) => n + (f(e) || 0), 0);
    const jobs = sum((e) => e.regions.length);
    const totals = { buildings: sum((e) => e.totals.buildings), download: sum((e) => e.totals.download_gb),
                     time: sum((e) => e.totals.total_s), disk: sum((e) => e.totals.disk_gb) };
    const cost = Math.round(sum((e) => e.cloud && e.cloud.cost_nzd) * 100) / 100;
    const first = estimates[0];
    const referee = sum((e) => e.paid_referee && e.paid_referee.usd_upper);
    const empty = estimates.flatMap((e) => (e.selection && e.selection.empty_grid_ids) || []);
    const cacheOverviews = estimates.flatMap((e) => e.raster_cache_overview ? [e.raster_cache_overview.cache] : []);
    const cacheDetails = cacheOverviews.map((cache) => `<div class="muted">
      Native tile cache snapshot: ${fmtGb(cache.usage_bytes / 1e9)} of ${fmtGb(cache.budget_bytes / 1e9)};
      ${fmtGb(cache.leased_bytes / 1e9)} leased, ${fmtGb(cache.reclaimable_bytes / 1e9)} currently eligible,
      ${fmtGb(cache.unmanaged_bytes / 1e9)} unmanaged or awaiting recovery.
      These are logical bytes at inspection, not a reservation.
    </div>`).join("");
    const tileDetails = estimates.flatMap((e) => e.raster_tile_preview ? [e.raster_tile_preview] : [])
      .map((tiles) => `<div class="muted">
        Native tile plan: ${fmtInt(tiles.required_count)} unique required;
        ${fmtInt(tiles.cached_count)} cached, ${fmtInt(tiles.missing_count)} requiring transfer or recovery.
        Known missing: ${fmtGb(tiles.known_missing_bytes == null ? null : tiles.known_missing_bytes / 1e9)};
        unknown-size missing: ${fmtInt(tiles.unknown_missing_count)}.
        ${tiles.unknown_missing_count ? `Unknown-size transfer limit: ${fmtGb(tiles.unknown_asset_estimate_bytes / 1e9)} each.` : ""}
        ${tiles.cached_count == null ? "Regional download totals above remain export-based because no cache policy is configured." :
          "Regional download totals include each missing tile once per estimate; unknown sizes use the configured transfer limit."}
      </div>`).join("");
    const tileLists = estimates.map((estimate, index) =>
      PipelineRasterPreview.renderAssetList(
        estimate.raster_plan && estimate.raster_plan.batch && estimate.raster_plan.batch.assets,
        index + 1)).join("");
    const automatic = ok.flatMap((e) => e.regions.filter((r) => r.raster_auto_estimate));
    const autoDetails = automatic.map((r) => {
      const a = r.raster_auto_estimate;
      return `<div class="warn">Estimated allocations for ${esc(r.region)}: mosaics ${fmtGb(a.mosaic_bytes / 1e9)},
        scratch ${fmtGb(a.scratch_bytes / 1e9)}, output ${fmtGb(a.output_bytes / 1e9)},
        each export ${fmtGb(a.export_bytes / 1e9)}, other inputs ${fmtGb(a.other_bytes / 1e9)},
        temporary files ${fmtGb(a.scratch_bytes / 1e9)}.
        Cache: ${esc(a.cache_policy.directory)} (budget ${fmtGb(a.cache_policy.max_bytes / 1e9)},
        free-space reserve ${fmtGb(a.cache_policy.min_free_bytes / 1e9)});
        work/output: ${esc(a.work_dir)}; temporary: ${esc(a.temp_dir)}.</div>`;
    }).join("");
    let costBlock = "";
    if (first && target === "local") {
      costBlock = `<div class="muted">Disk about ${fmtGb(totals.disk)} (${esc(first.machine.disk_free_gb)} GB free). Cloud cost: $0 (runs on this computer).</div>`;
    } else if (first) {
      const c = first.cloud || {};
      costBlock = `<div class="cost"><b>Cloud cost estimate: up to NZD ${esc(cost)}</b> for ${fmtInt(ok.length)} batch(es)
        <div>${esc(c.cost_text)}</div><div class="muted">${esc(c.cost_basis)}</div>
        <div class="muted">VM ${esc(c.project)}/${esc(c.zone)}/${esc(c.vm)} is <b>${esc(c.vm_status || "unknown")}</b>; it builds <b>${esc(c.ref)}</b> as pushed.
          ${target === "published" ? "<b>Publishes to the live map if the deploy gate passes.</b>" : ""}</div>
        <p><b>This is an estimate, not a spending cap; actual charges can be higher.</b></p>
        <label>Type <b>yes</b> to accept the cost: <input type="text" id="cost-yes" autocomplete="off" size="5"></label></div>`;
    }
    $("estimate").innerHTML = `
      ${errors.map((e) => `<div class="block">${esc(e)}</div>`).join("")}
      ${estimates.length ? `<table><tr><th>Area / cell</th><th class="num">Buildings</th><th class="num">Footprint</th><th class="num">Download</th><th class="num">Time</th></tr>
        ${rows}<tr><th>Total (startable)</th><th class="num">${fmtInt(totals.buildings)}</th><th></th>
        <th class="num">${fmtGb(totals.download)}</th><th class="num">${fmtDur(totals.time)}</th></tr></table>` : ""}
      ${empty.length ? `<div class="muted">${empty.length} empty grid cell(s) skipped.</div>` : ""}
      ${referee ? `<div class="muted">Paid referee: up to US$${esc(Math.round(referee * 100) / 100)}.</div>` : ""}
      ${costBlock}
      ${cacheDetails}
      ${tileDetails}
      ${tileLists}
      ${autoDetails}
      ${first ? `<div class="muted">Rate ${esc(first.calibration.seconds_per_building)} s/building from ${first.calibration.source === "history"
        ? esc(first.calibration.runs_used) + " recent runs" : "defaults"}. ${esc(first.disclaimer)}</div>` : ""}
      ${estimates.flatMap((e) => e.warnings || []).map((w) => `<div class="warn">${esc(w)}</div>`).join("")}
      ${estimates.flatMap((e) => e.blockers || []).map((w) => `<div class="block">${esc(w)}</div>`).join("")}
      ${blocked ? `<p class="block">${blocked} batch(es) are blocked and will not be queued.</p>` : ""}`;
    $("build-foot-note").textContent = jobs ? `${fmtInt(jobs)} job(s), run one after another; each can be cancelled.` : "";
    $("build-summary").textContent = jobs ? `${fmtInt(jobs)} job(s) ready` :
      (errors.length || blocked ? "Blocked" : "No startable jobs");
    $("start-btn").textContent = TARGETS[target].start;
    const yes = $("cost-yes");
    const update = () => { $("start-btn").disabled = !writable || !build || build.sessionChanged || !jobs ||
      (target !== "local" && (!yes || yes.value.trim().toLowerCase() !== "yes")); };
    if (yes) yes.addEventListener("input", update);
    update();
    if (build && build.autoQueue && jobs && !errors.length && !blocked && target === "local") {
      build.autoQueue = false;
      queueBuild();
    } else if (build && build.autoQueue && target !== "local") {
      build.autoQueue = false;
      $("build-foot-note").textContent = "Review and acknowledge the cloud cost, then build.";
    }
  }

  async function queueBuild() {
    if (!writable || !build || build.sessionChanged || !build.estimates || build.queueing) return;
    const queueAuthVersion = authVersion;
    const ok = build.estimates.filter((e) => !(e.blockers || []).length);
    const accepted = (($("cost-yes") || {}).value || "").trim().toLowerCase() === "yes";
    if (!ok.length || (target !== "local" && !accepted)) return;
    const combine = build.combine;
    const candidateEligible = target !== "published" && build.candidateRegions &&
      ok.length === build.estimates.length && !ok.some((est) => (est.blockers || []).length);
    build.queueing = true;
    $("start-btn").disabled = true;
    const errors = [];
    const failed = [];
    let queued = 0;
    if (target === "developer" && candidateEligible) {
      try {
        const res = await api("jobs/selection", { method: "POST", body: {
          estimate_ids: ok.map((est) => est.estimate_id),
          include_imagery: ok[0].options.include_imagery,
          paid_referee: ok[0].options.paid_referee,
          cloud_cost_acknowledged: accepted,
          candidate_selection_id: candidateEligible ? build.selectionId : null,
          cost_nzd: Math.round(ok.reduce(
            (total, est) => total + Number((est.cloud || {}).cost_nzd || 0), 0) * 100) / 100,
        } });
        queued += (res.job_ids || []).length;
      } catch (e) {
        errors.push(e.message);
        failed.push(...ok);
      }
    }
    for (const [index, est] of (target === "developer" && candidateEligible ? [] : ok.entries())) {
      try {
        if (queueAuthVersion !== authVersion) throw new Error("Session changed; review and estimate again before building.");
        const res = await api("jobs", { method: "POST", body: {
          estimate_id: est.estimate_id,
          include_imagery: est.options.include_imagery,
          paid_referee: est.options.paid_referee,
          workers: target === "local" ? Number($("opt-workers").value) : 1,
          cloud_cost_acknowledged: est.target === "local" || accepted,
          target: est.target,
          candidate_selection_id: candidateEligible ? build.selectionId : undefined,
          candidate_regions: candidateEligible && index === ok.length - 1
            ? build.candidateRegions : undefined,
          candidate_finalizer: candidateEligible && index === ok.length - 1,
          cost_nzd: est.cloud ? est.cloud.cost_nzd : undefined } });
        queued += (res.job_ids || []).length;
      } catch (e) {
        errors.push(e.message);
        failed.push(est);
      }
    }
    if (errors.length) {
      if (build) {
        build.queueing = false;
        build.estimates = failed;
      }
      $("estimate").insertAdjacentHTML("beforeend", errors.map((e) => `<p class="block">${esc(e)}</p>`).join(""));
      $("start-btn").disabled = !!(build && build.sessionChanged);
    } else {
      closeBuild();
    }
    if (queued) {
      $("act-notes").textContent = `Queued ${queued} job(s)${errors.length ? `; ${errors.length} batch(es) failed` : ""}.`;
      if (!combine && !errors.length) selected.clear();
      $("stage-queue").open = true;
      statusSignature = "";
      loadQueue();
      loadStatus();
    }
  }

  $("start-btn").addEventListener("click", queueBuild);

  // ---- queue ----------------------------------------------------------
  // Polling re-renders the queue; remember which rows the user expanded.
  const openQueueJobs = new Set();
  $("queue-list").addEventListener("toggle", (e) => {
    const row = e.target.closest && e.target.closest("[data-qjob]");
    if (!row || row !== e.target) return;
    if (row.open) openQueueJobs.add(row.dataset.qjob); else openQueueJobs.delete(row.dataset.qjob);
  }, true);
  async function loadQueue() {
    if (queueLoading) return;
    queueLoading = true;
    let res;
    try { res = await api("queue"); } catch (e) {
      $("queue-updates").textContent = "Updates disconnected. " +
        (queueUpdatedAt ? "Showing last known state from " + queueUpdatedAt + ". " : "") + e.message;
      $("queue-list").dataset.stale = "true";
      return;
    } finally {
      queueLoading = false;
    }
    queueUpdatedAt = new Date().toLocaleTimeString();
    $("queue-updates").textContent = "";
    $("queue-list").dataset.stale = "false";
    const lanes = res.lanes || {};
    queueJobs = Object.values(lanes).flatMap((lane) => lane.work_items || lane.jobs || []);
    recentQueueJobs = Object.values(lanes).flatMap((lane) => lane.recent || []);
    const localJobs = [...queueJobs, ...recentQueueJobs].filter(job => (job.target || "local") === "local");
    const rasterSignature = JSON.stringify(localJobs.map(job => [job.job_id, job.status]));
    if (target === "local" && (rasterSignature !== rasterQueueSignature ||
        (localJobs.some(job => job.status === "running") && Date.now() - rasterLayersCheckedAt > 15000))) {
      rasterQueueSignature = rasterSignature;
      rasterLayersCheckedAt = Date.now();
      loadLayers();
    }
    const developerSignature = JSON.stringify([...queueJobs, ...recentQueueJobs]
      .filter(job => job.target === "developer").map(job => [job.job_id, job.status]));
    if (target === "developer" && developerSignature !== developerLayerSignature) {
      developerLayerSignature = developerSignature;
      loadLayers();
    }
    const total = queueJobs.length + stagingTasks.filter((task) => task.status === "running").length;
    updateTaskCount();
    if (!queueInitialized) {
      $("stage-queue").open = total > 0;
      queueInitialized = true;
    }
    const focused = document.activeElement;
    const focusKey = focused && $("queue-list").contains(focused) && (focused.dataset.q ? ["q", focused.dataset.q] :
      focused.dataset.job ? ["job", focused.dataset.job] : null);
    const focusLabel = focused && focused.textContent;
    $("queue-list").innerHTML = Object.entries(lanes).map(([name, lane]) => {
      const items = lane.work_items || lane.jobs || [];
      const running = items.filter(item => item.status === "running").length;
      const queued = items.filter(item => item.status === "queued").length;
      const summary = items.length ? `${running} running · ${queued} queued` : "idle";
      return `
        <div class="lane"><h3>${name === "local" ? "Local lane (this computer)" : "Cloud lane (shared VM)"}
          <span class="muted">· ${summary}</span></h3>
          ${items.map(j => PipelineProgress.renderQueueCard(j, j.status === "running" || j.job_id === lane.active, writable,
            undefined, openQueueJobs.has(j.job_id))).join("")}
        </div>`;
    }).join("");
    $("queue-list").querySelectorAll("[data-job]").forEach((el) => el.addEventListener("click", () => showJob(el.dataset.job)));
    $("queue-list").querySelectorAll("[data-map-region]").forEach((button) =>
      button.addEventListener("click", () => showAreaOnMap(button.dataset.mapRegion)));
    $("queue-list").querySelectorAll("[data-q]").forEach((b) => b.addEventListener("click", (e) => {
      e.preventDefault();  // the button sits in the row summary; don't toggle the row
      cancelJob(b.dataset.q, b.dataset.running === "true", b, b.dataset.region).then(loadQueue);
    }));
    if ($("stage-jobs").open) loadJobs();
    renderActions();
    if (focusKey) {
      const replacement = [...$("queue-list").querySelectorAll("[data-q], [data-job]")]
        .find(el => el.dataset[focusKey[0]] === focusKey[1] && el.textContent === focusLabel);
      if (replacement) replacement.focus({ preventScroll: true });
    }
  }

  async function cancelJob(jobId, running, btn, region) {
    const msg = region
      ? "Cancel this area on the Developer VM? Other areas continue; finished outputs are kept. The selected-set preview requires every area to succeed."
      : running
      ? "Cancel this running build? Finished regions are kept. Accepted Developer work is cancelled on the VM; the VM remains on for other queued work."
      : "Remove this job from the queue?";
    if (!confirm(msg)) return;
    if (btn) btn.disabled = true;
    try { await api(`jobs/${encodeURIComponent(jobId)}/cancel`, { method: "POST", body: region ? { region } : {} }); }
    catch (e) { alert(e.message); if (btn) btn.disabled = false; }
    loadStatus();
  }

  // ---- job history and detail ----------------------------------------
  const openHistoryJobs = new Set();
  let historyRenderSignature = null;
  async function loadJobs() {
    let res;
    try { res = await api("jobs"); } catch (e) {
      $("history-updates").textContent = `Build history unavailable; showing last known results: ${e.message}`;
      return;
    }
    $("history-updates").textContent = "";
    historyJobs = res.jobs
      .filter((j) => ["succeeded", "failed", "cancelled", "interrupted"].includes(j.status))
      .sort((a, b) => String(b.finished || b.created || "").localeCompare(String(a.finished || a.created || "")));
    renderHistory();
  }
  function renderHistory() {
    const tasks = stagingTasks.filter((task) => task.status !== "running");
    const signature = JSON.stringify([historyJobs, tasks]);
    if (signature === historyRenderSignature) return;
    historyRenderSignature = signature;
    const history = [
      ...historyJobs.map((job) => ({time: job.finished || job.created || "", job})),
      ...tasks.map((task) => ({time: task.finished_at || task.started_at || "", task})),
    ].sort((a, b) => String(b.time).localeCompare(String(a.time)));
    $("job-count").textContent = history.length ? `(${history.length})` : "";
    $("job-list").innerHTML = history.slice(0, 50).map((entry) => entry.job
      ? PipelineProgress.renderQueueCard(entry.job, false, false, undefined, openHistoryJobs.has(entry.job.job_id))
      : PipelineProgress.renderStagingCard(entry.task, openHistoryTasks.has(entry.task.operation_id))
    ).join("") || "<p class='muted'>No completed tasks yet.</p>";
    $("job-list").querySelectorAll("[data-job]").forEach((el) => el.addEventListener("click", () => showJob(el.dataset.job)));
    $("job-list").querySelectorAll("[data-map-region]").forEach((button) =>
      button.addEventListener("click", () => showAreaOnMap(button.dataset.mapRegion)));
  }
  $("job-list").addEventListener("toggle", (e) => {
    const row = e.target.closest && e.target.closest("[data-qjob]");
    if (row && row === e.target) {
      if (row.open) openHistoryJobs.add(row.dataset.qjob); else openHistoryJobs.delete(row.dataset.qjob);
    }
    const task = e.target.closest && e.target.closest("[data-staging-task]");
    if (task && task === e.target) {
      if (task.open) openHistoryTasks.add(task.dataset.stagingTask); else openHistoryTasks.delete(task.dataset.stagingTask);
    }
  }, true);
  $("stage-jobs").addEventListener("toggle", () => {
    if ($("stage-jobs").open) loadJobs();
  });

  async function showJob(jobId) {
    const request = ++jobRequest;
    $("stage-jobs").open = true;
    $("stage-jobs").scrollIntoView({ behavior: "smooth", block: "nearest" });
    shownJob = jobId;
    if (stream) { stream.close(); stream = null; }
    $("job-detail").innerHTML = `<div id="job-updates" class="warn" role="status"></div><div id="job-summary"></div><div id="log"></div>`;
    let job;
    try { job = await api("jobs/" + encodeURIComponent(jobId)); } catch (e) {
      if (shownJob === jobId && request === jobRequest) $("job-summary").innerHTML = `<p class="block">${esc(e.message)}</p>`;
      return;
    }
    if (shownJob !== jobId || request !== jobRequest) return;
    renderJob(job);
    const log = $("log");
    let lines = [];
    const append = (text) => {
      const atBottom = log.scrollTop + log.clientHeight >= log.scrollHeight - 20;
      lines = lines.concat(text.split("\n"));
      if (lines.length > LOG_MAX_LINES) lines = lines.slice(-LOG_MAX_LINES);
      log.textContent = lines.join("\n");
      if (atBottom) log.scrollTop = log.scrollHeight;
    };
    const source = new EventSource(`/api/jobs/${encodeURIComponent(jobId)}/stream?token=${encodeURIComponent(token)}`);
    stream = source;
    source.addEventListener("open", () => {
      if (stream !== source) return;
      $("job-updates").textContent = "";
      $("job-summary").dataset.stale = "false";
    });
    source.addEventListener("error", () => {
      if (stream !== source) return;
      $("job-updates").textContent = "Updates disconnected. Showing last known state; reconnecting…";
      $("job-summary").dataset.stale = "true";
    });
    source.addEventListener("log", (e) => { if (stream === source) append(e.data); });
    source.addEventListener("status", (e) => {
      if (stream === source) renderJob(Object.assign(job, JSON.parse(e.data)));
    });
    source.addEventListener("end", async () => {
      source.close();
      if (stream !== source) return;
      stream = null;
      try {
        const final = await api("jobs/" + encodeURIComponent(jobId));
        if (shownJob === jobId) renderJob(final);
      } catch (e) {
        if (shownJob === jobId) {
          $("job-updates").textContent = "Could not refresh final status: " + e.message;
          $("job-summary").dataset.stale = "true";
        }
      }
      loadRemote(false);
      loadStatus();
      loadJobs();
      loadQueue();
      loadLayers();
    });
  }

  function renderJob(job) {
    const el = $("job-summary");
    if (!el) return;
    const running = job.status === "running" || job.status === "queued";
    const runs = (job.runs || []).map((r) => {
      const st = r.status_json || {};
      const step = (st.steps || []).find((s) => s.status === "RUNNING");
      const report = r.report_url;
      return `<tr><td>${esc(r.region)}${step ? `<div class="muted">${esc(step.label || step.key)}</div>` : ""}</td>
        <td><span class="pill ${esc(r.status)}">${esc(r.status)}</span></td>
        <td>${report ? `<a href="${esc(report)}" target="_blank" rel="noopener">report</a>` : ""}</td></tr>`;
    }).join("");
    const candidate = job.candidate || {};
    el.innerHTML = `
      <h3 class="job-area-titles">${PipelineProgress.renderAreaTitles(job)}
        <span class="pill ${esc(job.target || "local")}">${esc(job.target || "local")}</span>
        <span class="pill ${esc(job.status)}">${esc(job.status)}</span></h3>
      <div class="muted job-id">Job ${esc(job.job_id)}</div>
      ${job.approved && job.approved.cloud_cost_text ? `<div class="muted">Approved: ${esc(job.approved.cloud_cost_text)}</div>` : ""}
      ${job.gate_result ? `<div>Deploy gate: <span class="pill ${job.gate_result === "pass" ? "PASS" : "FAIL"}">${esc(job.gate_result)}</span></div>` : ""}
      ${job.published_version ? `<div><b>Published data v${esc(job.published_version)}</b></div>` : ""}
      ${PipelineProgress.renderProgress(job)}
      ${(job.target || "local") === "local" ? `<div class="muted">Concurrent workers: ${esc(job.workers || 1)}</div>` : ""}
      ${job.paid_referee ? '<div class="muted">Paid referee on</div>' : ""}
      <table>${runs}</table>
      ${PipelineProgress.renderFinalisation(job)}
      ${candidate.selection_id ? `<div class="muted">Selection ${esc(candidate.selection_id)}</div>` : ""}
      ${job.error ? `<div class="block">${esc(job.error)}</div>` : ""}
      ${job.developer_staging_warning ? `<div class="warn">Developer staging unavailable: ${esc(job.developer_staging_warning)}</div>` : ""}
      ${job.operation === "developer_staging" ? `<div>Developer staging upload · candidate ${esc(job.developer_staging_summary.candidate_id)}</div>` : ""}
      ${job.staging_result ? job.staging_result.submissions.map((item) => `<div>${esc(item.region_id)} · submission ${esc(item.submission_id)} · ${esc(item.status)}</div>`).join("") : ""}
      ${(job.planning_warnings || []).map((warning) => `<div class="warn">${esc(warning)}</div>`).join("")}
      ${running && writable ? `<button class="small" id="cancel-btn">${job.status === "queued" ? "Remove from queue" : "Cancel"}</button>` : ""}
      ${(job.runs || []).filter((run) => run.preview && run.preview.preview_url &&
        run.preview.preview_url !== job.candidate_preview_url).map((run) =>
        `<p><a href="${esc(run.preview.preview_url)}" target="_blank" rel="noopener">Open ${esc(run.region)} locality preview</a></p>`).join("")}
      ${job.candidate_preview_url ? `<p><a href="${esc(job.candidate_preview_url)}" target="_blank" rel="noopener">Open combined map</a></p>` : ""}
      ${!job.candidate_preview_url && job.preview_url && (job.target || "local") !== "local"
        ? `<p><a href="${esc(job.preview_url)}" target="_blank" rel="noopener">Open the developer preview</a></p>` : ""}`;
    const cancel = $("cancel-btn");
    if (cancel) cancel.addEventListener("click", () => cancelJob(job.job_id, job.status === "running", cancel));
    el.querySelectorAll("[data-map-region]").forEach((button) =>
      button.addEventListener("click", () => showAreaOnMap(button.dataset.mapRegion)));
  }

  // ---- start-up --------------------------------------------------------
  function interruptBuild() {
    if (!build) return;
    buildRevision++;
    build.autoQueue = false;
    build.sessionChanged = true;
    $("start-btn").disabled = true;
    $("imagery-preview-refresh").disabled = true;
    $("build-foot-note").textContent = "Session changed. Close and reopen Build to estimate again.";
  }

  function invalidateAuth() {
    authVersion++;
    writable = false;
    stagingInventoryIncomplete = true;
    $("staging-tree-status").textContent = "Session disconnected. The last cloud inventory may be stale; reconnect and review it again.";
    mixedButtons();
    jobRequest++;
    if (stream) { stream.close(); stream = null; }
    interruptBuild();
    banner("This session's token is out of date. Open the new link printed by <code>python3 tools/pipeline_web.py</code>.");
    $("server-info").textContent = "Not connected";
    render();
  }

  window.addEventListener("storage", (event) => {
    if (event.key !== "pipelineToken" && event.key !== null) return;
    reconnect(stored("pipelineToken") || "");
  });

  function reconnect(next) {
    if (next === token && !storageError) return;
    token = next;
    authVersion++;
    writable = false;
    stagingInventoryIncomplete = true;
    $("staging-tree-status").textContent = "Session changed. The last cloud inventory may be stale; review it again.";
    mixedButtons();
    jobRequest++;
    if (stream) { stream.close(); stream = null; }
    interruptBuild();
    render();
    init(authVersion);
  }

  async function init(version = authVersion) {
    try {
      const health = await fetch("/api/health").then((r) => r.json());
      if (version !== authVersion) return;
      maxRegions = health.max_regions || maxRegions;
      if (storageError) {
        banner("Browser storage is unavailable. Allow storage for this local site and reopen the server's link.");
      } else if (!token) {
        banner("Read-only: open the link printed by <code>python3 tools/pipeline_web.py</code> to list areas and start builds.");
      } else {
        await api("jobs");  // verifies the token
        if (version !== authVersion) return;
        writable = true;
        if (!health.linz_key) banner("No LINZ API key found (environment, .env or Secret Manager): estimates for new areas will fail.");
        else if (Object.keys(health.workspace_lock_errors || {}).length) banner(
          "A build lock could not be verified safely. Inspect the running processes and lock owner before restarting this area.");
        else if (health.workspace_lock) banner("Another build owns a lock in this checkout; conflicting area builds wait until it ends.");
        else banner("");
      }
      const lanes = health.active_jobs || {};
      $("server-info").textContent = `Local server · code ${health.git || "?"}` +
        (lanes.local ? " · local job running" : "") + (lanes.cloud ? " · cloud job running" : "");
    } catch (e) {
      if (version !== authVersion) return;
      banner(e.status === 403
        ? "This link's token is out of date (the server was restarted). Open the new link it printed."
        : "Read-only: the panel server is not running. Start it with <code>python3 tools/pipeline_web.py</code>.");
      $("server-info").textContent = "Not connected";
    }
    setTarget(target);
    mixedButtons();
    showView();
    if (writable) {
      await loadStatus();
      if (version !== authVersion || !writable) return;
      await loadCatalog();
      if (version !== authVersion || !writable) return;
      loadGeometry();
      loadStagingTasks();
      loadJobs();
      loadQueue();
      if (shownJob) showJob(shownJob);
      if (!pollingStarted) {
        pollingStarted = true;
        setInterval(loadStagingTasks, QUEUE_POLL_MS);
        setInterval(() => { if (writable) { loadQueue(); loadStatus(); } }, QUEUE_POLL_MS);
        setInterval(() => { loadVm(false); loadRemote(false); }, VM_POLL_MS);
      }
    } else {
      render();
    }
  }
  init();
})();
