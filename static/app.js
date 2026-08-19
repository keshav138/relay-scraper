const REFRESH_INTERVAL_MS = 10000;

const LINK_ICON = `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>`;

function fmtRelative(iso) {
  if (!iso) return "—";
  const d = new Date(iso + "Z");
  const diffSec = Math.round((new Date() - d) / 1000);
  if (diffSec < 60) return `${diffSec}s ago`;
  if (diffSec < 3600) return `${Math.round(diffSec / 60)}m ago`;
  return `${Math.round(diffSec / 3600)}h ago`;
}

function fmtCountdown(iso, intervalSec) {
  if (!iso) return "—";
  const d = new Date(iso + "Z");
  const elapsed = Math.round((new Date() - d) / 1000);
  const remaining = Math.max(intervalSec - elapsed, 0);
  if (remaining === 0) return "due now";
  if (remaining < 60) return `${remaining}s`;
  return `${Math.round(remaining / 60)}m`;
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

function renderHealth(health) {
  const state = health.circuit_breaker?.state || "unknown";
  const pill = document.getElementById("breaker-pill");
  pill.textContent = state.replace("_", " ");
  pill.className = "pill pill-" + state;

  document.getElementById("last-success").textContent =
    "Last success: " + fmtRelative(health.last_successful_run?.finished_at);

  const limits = health.limits || {};
  const failures = health.circuit_breaker?.consecutive_failures ?? 0;

  const reqCount = limits.requests_in_window ?? 0;
  const reqMax = limits.max_requests_per_window ?? 1;
  document.getElementById("requests-value").textContent = `${reqCount} / ${reqMax}`;
  document.getElementById("requests-bar").style.width =
    Math.min((reqCount / reqMax) * 100, 100) + "%";

  const failMax = limits.failure_threshold ?? 1;
  document.getElementById("failures-value").textContent = `${failures} / ${failMax}`;
  document.getElementById("failures-bar").style.width =
    Math.min((failures / failMax) * 100, 100) + "%";

  const nextIn = fmtCountdown(health.last_run?.started_at, limits.fetch_interval_seconds ?? 120);
  document.getElementById("next-fetch-value").textContent = nextIn;
  const elapsed = health.last_run?.started_at
    ? Math.round((new Date() - new Date(health.last_run.started_at + "Z")) / 1000)
    : 0;
  const pct = limits.fetch_interval_seconds
    ? Math.min((elapsed / limits.fetch_interval_seconds) * 100, 100)
    : 0;
  document.getElementById("freshness-bar").style.width = pct + "%";
}

function renderJobs(jobs) {
  const grid = document.getElementById("jobs-grid");
  const empty = document.getElementById("empty-state");
  document.getElementById("job-count").textContent = jobs.length;

  if (jobs.length === 0) {
    grid.innerHTML = "";
    empty.hidden = false;
    return;
  }
  empty.hidden = true;

  grid.innerHTML = jobs.map(job => {
    const tags = (job.tags || "").split(",").filter(Boolean);
    return `
      <div class="job-card">
        <div class="card-top">
          <h3 class="job-title">${escapeHtml(job.title)}</h3>
          <a class="link-icon" href="${job.url}" target="_blank" rel="noopener" aria-label="Open listing">${LINK_ICON}</a>
        </div>
        <p class="job-company">${escapeHtml(job.company)}</p>
        <div class="job-meta-row">
          <span class="job-location">${escapeHtml(job.location || "Location n/a")}</span>
          ${job.remote ? '<span class="remote-badge">Remote</span>' : ""}
        </div>
        ${tags.length ? `<div class="tags">${tags.map((t, i) => `<span class="tag-chip tag-chip-${i % 4}">${escapeHtml(t)}</span>`).join("")}</div>` : ""}
      </div>
    `;
  }).join("");
}

async function refresh() {
  try {
    const [healthRes, jobsRes] = await Promise.all([fetch("/health"), fetch("/jobs")]);
    renderHealth(await healthRes.json());
    renderJobs((await jobsRes.json()).jobs);
  } catch (e) {
    console.error("Refresh failed:", e);
  }
}

document.getElementById("trigger-btn").addEventListener("click", async () => {
  const btn = document.getElementById("trigger-btn");
  btn.disabled = true;
  btn.textContent = "Fetching…";
  try {
    await fetch("/trigger-fetch", { method: "POST" });
  } finally {
    await refresh();
    btn.disabled = false;
    btn.textContent = "Trigger fetch";
  }
});

refresh();
setInterval(refresh, REFRESH_INTERVAL_MS);
