// Shared, side-effect-free progress presentation for the queue and job details.
(function (root) {
  "use strict";
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const terminal = (job) => ["succeeded", "failed", "cancelled", "interrupted"].includes(job.status);
  const fmtDur = (s) => {
    s = Math.max(0, Math.round(s));
    if (s < 90) return s + " s";
    if (s < 5400) return Math.round(s / 60) + " min";
    return (s / 3600).toFixed(1) + " h";
  };
  const fmtGb = (g) => {
    if (!Number.isFinite(g)) return null;
    return g < 1 ? Math.round(g * 1000) + " MB" : g.toFixed(1) + " GB";
  };
  const estimateSummary = (job) => {
    const totals = job.approved && job.approved.estimate_totals;
    if (!totals) return "";
    const parts = [];
    if (Number.isFinite(totals.buildings)) parts.push(Number(totals.buildings).toLocaleString() + " buildings");
    const download = fmtGb(totals.download_gb);
    const disk = fmtGb(totals.disk_gb);
    if (download) parts.push(download + " download");
    if (disk) parts.push(disk + " disk");
    return parts.join(" · ");
  };
  function regionTitle(region) {
    const parts = String(region).split("/");
    const grid = /^grid-/.test(parts[parts.length - 1]);
    if (grid) parts.pop();
    const pretty = (part) => part.replace(/-/g, " ").replace(/\b[a-z]/g, c => c.toUpperCase());
    const name = parts.slice(-2).reverse().map(pretty).join(", ");
    return name + (grid ? " (grid selection)" : "");
  }
  function jobTitle(job) {
    const regions = job.regions || [];
    return regions.length ? regionTitle(regions[0]) +
      (regions.length > 1 ? " + " + (regions.length - 1) + " more" : "") : "Build";
  }
  function renderAreaTitles(job) {
    const regions = job.regions || [];
    if (!regions.length) return esc(jobTitle(job));
    return regions.map((region) =>
      `<button class="job-title" data-map-region="${esc(region)}"
        aria-label="Show ${esc(regionTitle(region))} on map">${esc(regionTitle(region))}</button>`
    ).join("<span class=\"muted\"> · </span>");
  }
  function renderFinalisation(job) {
    const previews = Object.values(job.local_previews || {}).map((preview) =>
      ["Locality preview", preview]);
    if (!previews.length && job.preview) previews.push(["Locality preview", job.preview]);
    return [...previews, ["Map finalisation", job.final_combine], ["Selected-set candidate", job.candidate]]
      .filter(([, phase]) => phase && phase.status && phase.status !== "not needed")
      .map(([label, phase]) => `<div class="muted">${label}: ${esc(phase.status)}${
        phase.phase ? ` · ${esc(phase.phase)}` : ""}${
        phase.region ? ` · ${esc(regionTitle(phase.region))}` : ""}${
        phase.candidate_id ? ` · ${esc(phase.candidate_id)}` : ""}</div>${
        phase.error ? `<div class="block">${esc(phase.error)}</div>` : ""}`).join("");
  }
  function matchingJobsForRegion(jobs, recent, region, target) {
    const matches = (job) => (job.target || "local") === target &&
      (job.regions || []).some((jobRegion) =>
        jobRegion === region || jobRegion.startsWith(region + "/grid-"));
    const active = jobs.filter(matches)
      .sort((a, b) => (a.status === "running" ? 0 : 1) - (b.status === "running" ? 0 : 1));
    return active.length ? active : recent.filter(matches).slice(0, 1);
  }
  function renderProgress(job, now = Date.now() / 1000) {
    if (job.status === "queued") {
      return `<div class="muted">Queued${job.queue_position ? " #" + esc(job.queue_position) : ""} · ${
        esc(job.waiting || "Waiting for the " + (job.target === "local" || !job.target ? "local" : "cloud") + " lane")
      }${job.estimated_total_s != null ? "<br>Estimated runtime " + fmtDur(job.estimated_total_s) : ""}</div>`;
    }
    const done = terminal(job);
    const known = job.progress_known && Number.isFinite(job.progress);
    const percent = job.status === "succeeded" ? 100 : Math.min(99, Math.max(0, Math.round((job.progress || 0) * 100)));
    const label = "Build progress for " + jobTitle(job);
    const bar = done && job.status !== "succeeded" || job.waiting ? "" :
      `<progress max="100"${known || job.status === "succeeded" ? ` value="${percent}"` : ""}
        aria-label="${esc(label)}"></progress>`;
    const stage = done ? job.status.charAt(0).toUpperCase() + job.status.slice(1) :
      job.operation === "developer_staging" ? "Uploading to cloud staging" :
      job.current_stage || "Preparing build";
    const area = job.area_number && (job.regions || []).length > 1 ?
      ` · Area ${esc(job.area_number)} of ${job.regions.length}` : "";
    const region = job.current_region && (job.regions || []).length > 1 ?
      `<div class="muted">${esc(regionTitle(job.current_region))}</div>` : "";
    const fraction = job.status === "succeeded" ? "100%" :
      known ? (done ? "Stopped at approximately " : "Approximately ") + percent + "%" :
      done ? "" : "Progress not yet measurable";
    const timing = [];
    if (job.elapsed_s != null) timing.push((done ? "Duration " : "Elapsed ") + fmtDur(job.elapsed_s));
    if (!done && !job.waiting) {
      if (job.eta_overdue || job.eta_s === 0) timing.push("Taking longer than estimated");
      else if (job.eta_s != null) timing.push("About " + fmtDur(job.eta_s) + " remaining (estimate)");
    }
    const activity = !done && job.last_activity_at != null ?
      `<div class="muted">Last activity ${fmtDur(now - job.last_activity_at)} ago</div>` : "";
    return `<div class="job-progress ${esc(job.status)}">
      <div>${esc(stage)}${area}</div>${region}${bar}
      <div class="muted">${fraction}</div>
      ${job.waiting ? `<div class="warn">${esc(job.waiting)}</div>` : ""}
      <div class="muted">${timing.join(" · ")}</div>${activity}</div>`;
  }
  function safeLink(url) {
    return typeof url === "string" && (/^https?:\/\//.test(url) || /^\/(?!\/)/.test(url)) ? esc(url) : null;
  }
  // One-line summary for a collapsed queue row: progress or position, and time.
  function queueSummary(job) {
    if (job.status === "queued") {
      return "Queued" + (job.queue_position ? " #" + job.queue_position : "") +
        (job.estimated_total_s != null ? " · ≈ " + fmtDur(job.estimated_total_s) : "");
    }
    if (terminal(job)) {
      return job.status.charAt(0).toUpperCase() + job.status.slice(1) +
        (job.elapsed_s != null ? " · " + fmtDur(job.elapsed_s) : "");
    }
    if (job.waiting) return "Waiting";
    const parts = [job.progress_known && Number.isFinite(job.progress)
      ? Math.min(99, Math.max(0, Math.round(job.progress * 100))) + "%" : (job.current_stage || "Preparing")];
    if (job.eta_overdue || job.eta_s === 0) parts.push("overdue");
    else if (job.eta_s != null) parts.push(fmtDur(job.eta_s) + " left");
    return parts.join(" · ");
  }
  // Short local finish time for collapsed history rows, e.g. "14 Nov 20:41".
  function finishedLabel(job) {
    const when = job.finished || job.created;
    const d = when ? new Date(typeof when === "number" ? when * 1000 : when) : null;
    if (!d || isNaN(d)) return "";
    return d.toLocaleDateString("en-NZ", { day: "numeric", month: "short" }) + " " +
      d.toLocaleTimeString("en-NZ", { hour: "2-digit", minute: "2-digit", hour12: false });
  }
  function renderQueueCard(job, active, writable, now, open) {
    const done = terminal(job);
    const when = done ? finishedLabel(job) : "";
    const estimate = estimateSummary(job);
    const download = job.approved && job.approved.estimate_totals &&
      fmtGb(job.approved.estimate_totals.download_gb);
    const summary = done ? (job.elapsed_s != null ? fmtDur(job.elapsed_s) : "") : queueSummary(job);
    const cost = job.approved && job.approved.cloud_cost_nzd && job.approved.cloud_cost_nzd !== "0" ?
      "Approved estimate: up to NZD " + esc(job.approved.cloud_cost_nzd) : "";
    const candidate = safeLink(job.candidate_preview_url);
    const preview = candidate || safeLink(job.preview_url) ||
      Object.values(job.local_previews || {}).map((item) => safeLink(item.preview_url)).find(Boolean);
    const targetName = job.target || "local";
    const batchNote = job.batch_size > 1
      ? `<span class="muted"> · batch ${esc((job.run_index || 0) + 1)} of ${esc(job.batch_size)}</span>` : "";
    return `<details class="qrow ${esc(job.status)}" data-qjob="${esc(job.job_id)}"${open ? " open" : ""}>
      <summary title="${esc(jobTitle(job))}">
        <span class="qname">${esc(jobTitle(job))}</span>
        <span class="qsum">${esc(summary + (download && !done ? " · " + download : ""))}</span>
        ${when ? `<span class="qsum" title="${esc(job.finished || job.created)}">${esc(when)}</span>` : ""}
        ${targetName !== "local" ? `<span class="pill ${esc(targetName)}">${esc(targetName)}</span>` : ""}
        <span class="pill ${esc(job.status)}">${esc(job.status)}</span>
        ${writable && !done ? `<button class="small" data-q="${esc(job.job_id)}"
          ${job.cancel_region ? `data-region="${esc(job.cancel_region)}"` : ""}
          data-running="${active}">${active ? "Cancel" : "Remove"}</button>` : ""}
      </summary>
      <div class="qbody">
      <h3 class="job-area-titles">${renderAreaTitles(job)}</h3>
      <div class="muted job-id">${esc(targetName)}${job.operation === "developer_staging" ? " · cloud staging upload" : ""}${batchNote} · ${esc(job.job_id)}</div>
      ${renderProgress(job, now)}
      ${estimate ? `<div class="muted">${esc(estimate)}</div>` : ""}
      ${cost ? `<div class="muted">${cost}</div>` : ""}
      ${(job.target || "local") === "local" && (job.runs || []).length &&
        job.runs.every((run) => run.status === "succeeded") ? '<div class="muted">Regional outputs: built</div>' : ""}
      ${renderFinalisation(job)}
      ${job.error ? `<div class="block">${esc(job.error)}</div>` : ""}
      <div class="links">
        <button class="job-title small" data-job="${esc(job.job_id)}">${done && job.status !== "succeeded" ? "View error / log" : "Details / log"}</button>
        ${preview ? `<a href="${preview}" target="_blank" rel="noopener">${candidate ? "Open candidate map" : "Open locality preview"}</a>` : ""}
        ${(job.reports || []).filter(r => safeLink(r.url)).map(r =>
          `<a href="${safeLink(r.url)}" target="_blank" rel="noopener">${esc(regionTitle(r.region))} report</a>`).join("")}
      </div></div></details>`;
  }
  function renderStagingCard(operation, open) {
    const direct = operation.action === "cloud_submit_builds";
    const cloud = direct || operation.action === "cloud_submit";
    const importing = operation.action === "cloud_import";
    const title = importing ? "Import from cloud staging" : cloud ? "Push to cloud staging" : "Local staging";
    const value = operation.value || {};
    const staged = (value.upload_summary && value.upload_summary.staging) || [];
    const regions = cloud
      ? staged.map(item => item.region_id).filter(Boolean)
      : operation.action === "stage" ? [value] : (value.regions || []);
    const currentIndex = cloud ? staged.findIndex(item => item.staging_id === operation.staging_id) : -1;
    const current = currentIndex >= 0 ? staged[currentIndex] : null;
    let detail = "Preparing";
    let count = null;
    let total = null;
    if (operation.phase === "staging") {
      detail = "Copying and verifying local builds";
      count = operation.completed_regions;
      total = operation.region_count;
    } else if (operation.phase === "verifying_local") {
      detail = "Verifying upload copy";
    } else if (operation.phase === "importing") {
      detail = "Importing and verifying cloud artifacts";
    } else if (operation.phase === "uploading") {
      detail = "Uploading artifacts for this area";
      count = operation.uploaded_artifacts;
      total = operation.artifact_count;
    } else if (operation.phase === "verifying_remote") {
      detail = operation.verification_step === "before_manifest"
        ? "Checking remote artifacts before manifest" : "Final remote artifact check";
      count = operation.verified_artifacts;
      total = operation.artifact_count;
    }
    const measurable = Number.isFinite(count) && Number.isFinite(total) && total > 0 && count >= 0 && count <= total;
    const running = operation.status === "running";
    const bar = running ? `<progress max="${measurable ? total : 100}"${measurable ? ` value="${count}"` : ""}
      aria-label="${esc(detail)}"></progress>` : "";
    const phaseCount = measurable ? ` · ${count} of ${total} ${operation.phase === "staging" ? "areas" : "artifacts"}` : "";
    const currentRegion = current ? current.region_id : operation.region_id;
    const size = cloud && value.upload_summary && fmtGb(value.upload_summary.bytes / 1e9);
    const done = operation.status === "succeeded"
      ? importing ? "Imported and verified; not selected or deployed."
      : cloud ? "Verified in remote staging; not approved or deployed." : "Local staging set updated; not deployed."
      : operation.error || (running ? "" : "Operation did not complete.");
    const when = finishedLabel({ finished: operation.finished_at, created: operation.started_at });
    return `<details class="qrow ${esc(operation.status)}" data-staging-task="${esc(operation.operation_id)}"${open ? " open" : ""}>
      <summary><span class="qname">${esc(title)}</span>
        <span class="qsum">${esc(running ? detail + phaseCount : when)}</span>
        <span class="pill ${esc(operation.status)}">${esc(operation.status)}</span></summary>
      <div class="qbody">
        ${regions.length ? `<div>${esc(regions.join(", "))}</div>` : ""}
        ${size ? `<div class="muted">Selected files: ${esc(size)}</div>` : ""}
        ${running ? `<div class="job-progress"><div>${esc(detail + phaseCount)}</div>
          ${currentRegion ? `<div class="muted">Current area${currentIndex >= 0 ? ` ${currentIndex + 1} of ${staged.length}` : ""}: ${esc(currentRegion)}</div>` : ""}
          ${bar}<div class="muted">${measurable ? "Progress for this phase, not the whole task." : "Progress not yet measurable."}</div></div>` : ""}
        ${done ? `<div class="${operation.status === "succeeded" ? "muted" : "block"}">${esc(done)}</div>` : ""}
        ${cloud && !running && operation.status !== "succeeded" ? `<div class="muted">${direct ? "Partial cloud objects may remain and incur charges; a retry creates new objects." : "Resolve the error and retry the same staged version; matching uploaded objects are reused."}</div>` : ""}
        <div class="muted">Last update: ${esc(operation.finished_at || operation.progress_at || operation.started_at || "unknown")}</div>
      </div></details>`;
  }
  function renderStagingLane(active, collapsed) {
    return `<div class="lane"><h3>Staging <span class="muted">· ${active.length ? "running separately" : "idle"}</span></h3>${
      active.map((task) => renderStagingCard(task, !collapsed.has(task.operation_id))).join("")
    }</div>`;
  }
  const api = { finishedLabel, jobTitle, matchingJobsForRegion, queueSummary, renderAreaTitles, renderFinalisation, renderProgress, renderQueueCard, renderStagingCard, renderStagingLane };
  if (typeof module === "object" && module.exports) module.exports = api;
  else root.PipelineProgress = api;
})(globalThis);
