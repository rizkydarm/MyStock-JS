import { readApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { escapeHtml, fmtUsd, fmtDate } from "../components/utils.js";

renderNav("theses");

const params = new URLSearchParams(window.location.search);
let activeThesisId = params.get("id");
let activeStatus = "";

const listEl = document.getElementById("theses-list");
const countEl = document.getElementById("theses-count");
const titleEl = document.getElementById("thesis-title");
const metaEl = document.getElementById("thesis-meta");
const badgesEl = document.getElementById("thesis-badges");
const bodyEl = document.getElementById("thesis-body");
const tabsEl = document.getElementById("thesis-status-tabs");

function statusBadgeClass(status) {
  const s = String(status || "").toUpperCase();
  if (s === "ACTIVE") return "badge-pos";
  if (s === "ENTRY_READY") return "badge-info";
  if (s === "CLOSED") return "badge-neutral";
  return "badge-paper";
}

function renderListItems(items, containerId) {
  if (!Array.isArray(items) || !items.length) {
    return `<div class="card-meta">None recorded.</div>`;
  }
  return `<ul>${items.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>`;
}

function renderDetail(t) {
  if (!t) return;
  titleEl.textContent = t.title || t.symbol_or_topic || "Thesis";
  metaEl.textContent = `Topic / Symbol: ${t.symbol_or_topic} · Type: ${t.thesis_type || "equity"} · Updated: ${fmtDate(t.updated_at)}`;

  badgesEl.innerHTML = `
    <span class="badge ${statusBadgeClass(t.status)}">${escapeHtml(t.status)}</span>
    <span class="badge badge-neutral">Conviction: ${escapeHtml(t.conviction || "medium")}</span>
  `;

  const linkedLinks = (t.linked_report_ids || []).map(
    (rid) => `<a class="btn btn-sm p-button p-button-glass" href="/web/pages/research.html?id=${encodeURIComponent(rid)}">Report ${escapeHtml(rid)}</a>`
  ).join("");

  const eventsRows = (t.events || []).map((ev) => `
    <tr>
      <td class="mono">${fmtDate(ev.created_at)}</td>
      <td><span class="badge badge-neutral">${escapeHtml(ev.event_type)}</span></td>
      <td class="mono">${escapeHtml(ev.from_status || "—")} &rarr; ${escapeHtml(ev.to_status || "—")}</td>
      <td>${escapeHtml(ev.note || "")}</td>
    </tr>
  `).join("");

  bodyEl.innerHTML = `
    <div class="kpi-grid section-gap">
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">Target Price</div>
        <div class="kpi-value">${t.target_price != null ? fmtUsd(t.target_price) : "—"}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">Stop / Risk Level</div>
        <div class="kpi-value">${t.stop_price != null ? fmtUsd(t.stop_price) : "—"}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">Review Due</div>
        <div class="kpi-value">${escapeHtml(t.review_due_date || "—")}</div>
      </div>
    </div>

    ${t.summary ? `<div class="section-gap"><h3>Thesis Summary</h3><p>${escapeHtml(t.summary)}</p></div>` : ""}

    <div class="grid grid-3 section-gap">
      <div class="card p-glass-sm">
        <div class="card-header"><h3 class="card-title">Entry Criteria</h3></div>
        ${renderListItems(t.entry_criteria)}
      </div>
      <div class="card p-glass-sm">
        <div class="card-header"><h3 class="card-title">Invalidation Triggers</h3></div>
        ${renderListItems(t.invalidation_triggers)}
      </div>
      <div class="card p-glass-sm">
        <div class="card-header"><h3 class="card-title">Catalysts</h3></div>
        ${renderListItems(t.catalysts)}
      </div>
    </div>

    ${linkedLinks ? `<div class="form-inline section-gap">${linkedLinks}</div>` : ""}
    ${t.outcome_notes ? `<div class="alert alert-warn"><strong>Outcome Notes:</strong> ${escapeHtml(t.outcome_notes)}</div>` : ""}

    <div>
      <h3 class="card-subtitle-h3">Lifecycle Timeline</h3>
      ${eventsRows ? `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Date</th><th>Event</th><th>Transition</th><th>Notes</th></tr></thead>
            <tbody>${eventsRows}</tbody>
          </table>
        </div>` : `<div class="empty-state">No transition events logged yet.</div>`}
    </div>
  `;
}

async function selectThesis(thesisId) {
  activeThesisId = thesisId;
  listEl.querySelectorAll(".list-item-btn").forEach((b) => {
    b.classList.toggle("active", String(b.dataset.thesisId) === String(thesisId));
  });
  try {
    const detail = await readApi.thesis(thesisId);
    renderDetail(detail);
  } catch (err) {
    bodyEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

async function loadTheses() {
  try {
    const res = await readApi.theses(activeStatus ? { status: activeStatus } : {});
    const items = res?.theses || [];
    countEl.textContent = String(items.length);

    if (!items.length) {
      listEl.innerHTML = `<div class="empty-state">No theses found${activeStatus ? ` in status ${escapeHtml(activeStatus)}` : ""}. Ask your AI agent to register one.</div>`;
      titleEl.textContent = "No Thesis Selected";
      metaEl.textContent = "";
      badgesEl.innerHTML = "";
      bodyEl.innerHTML = `<div class="empty-state">Use your AI agent to create an investment thesis with entry &amp; invalidation criteria.</div>`;
      return;
    }

    if (!activeThesisId || !items.some((i) => String(i.thesis_id) === String(activeThesisId))) {
      activeThesisId = items[0].thesis_id;
    }

    listEl.innerHTML = items.map((t) => `
      <button type="button" class="list-item-btn ${String(t.thesis_id) === String(activeThesisId) ? "active" : ""}" data-thesis-id="${escapeHtml(t.thesis_id)}">
        <span>
          <strong>${escapeHtml(t.title || t.symbol_or_topic)}</strong><br/>
          <span class="card-meta">${escapeHtml(t.symbol_or_topic)} · ${fmtDate(t.updated_at)}</span>
        </span>
        <span class="badge ${statusBadgeClass(t.status)}">${escapeHtml(t.status)}</span>
      </button>
    `).join("");

    listEl.querySelectorAll("[data-thesis-id]").forEach((btn) => {
      btn.addEventListener("click", () => selectThesis(btn.dataset.thesisId));
    });

    await selectThesis(activeThesisId);
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

if (tabsEl) {
  tabsEl.querySelectorAll("[data-status]").forEach((btn) => {
    btn.addEventListener("click", () => {
      activeStatus = btn.dataset.status || "";
      tabsEl.querySelectorAll("[data-status]").forEach((b) => {
        const isActive = b === btn;
        b.classList.toggle("active", isActive);
        b.setAttribute("aria-selected", isActive ? "true" : "false");
      });
      loadTheses();
    });
  });
}

loadTheses();
