import { readApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { escapeHtml, fmtDate, renderMarkdownWithCitations } from "../components/utils.js";

renderNav("research");

const params = new URLSearchParams(window.location.search);
let activeReportId = params.get("id");
let activeReport = null;

const listEl = document.getElementById("research-list");
const countEl = document.getElementById("research-count");
const titleEl = document.getElementById("research-title");
const metaEl = document.getElementById("research-meta");
const exportsEl = document.getElementById("research-exports");
const bodyEl = document.getElementById("research-body");
const btnOpenCitations = document.getElementById("btn-open-citations");
const drawer = document.getElementById("citations-drawer");
const drawerList = document.getElementById("citations-drawer-list");

function openCitationsDrawer(highlightNum = null) {
  const citations = activeReport?.citations || [];
  if (!citations.length) {
    drawerList.innerHTML = `<div class="empty-state">No structured citations attached to this report.</div>`;
  } else {
    drawerList.innerHTML = citations.map((c, idx) => {
      const num = c.id ?? c.index ?? c.number ?? idx + 1;
      const isMatch = highlightNum !== null && String(num) === String(highlightNum);
      return `
        <div class="citation-item ${isMatch ? "highlighted" : ""}" id="cite-item-${escapeHtml(num)}">
          <div><strong class="mono">[${escapeHtml(num)}] ${escapeHtml(c.provider || c.source || "Source")} ${c.tool ? "· " + escapeHtml(c.tool) : ""}</strong></div>
          <div>${escapeHtml(c.value_summary || c.claim || c.title || c.query || "")}</div>
          <div class="card-meta mono">As of: ${escapeHtml(c.as_of_date || c.date || "—")} ${c.url ? `· <a href="${escapeHtml(c.url)}" target="_blank" rel="noopener">Link</a>` : ""}</div>
        </div>
      `;
    }).join("");
  }
  drawer.classList.add("open");
}

function renderReport(report) {
  activeReport = report;
  if (!report) return;

  titleEl.textContent = report.title || `${report.symbol_or_topic || report.symbol || "US"} — ${report.skill || "Research Report"}`;
  metaEl.textContent = `Topic: ${report.symbol_or_topic || report.symbol || "US"} · Date: ${fmtDate(report.created_at || report.as_of_date)} · Skill: ${report.skill || "company_snapshot"}`;

  const links = [];
  const mdPath = report.md_path || report.markdown_path || report.artifacts?.markdown;
  const pdfPath = report.pdf_path || report.artifacts?.pdf;
  if (mdPath) {
    links.push(`<a class="btn btn-sm p-button p-button-glass p-button-touch-small" href="${readApi.artifactUrl(mdPath)}" target="_blank" rel="noopener">Download .MD</a>`);
  }
  if (pdfPath) {
    links.push(`<a class="btn btn-sm btn-primary p-button p-button-glass-prominent p-button-touch-small" href="${readApi.artifactUrl(pdfPath)}" target="_blank" rel="noopener">Download .PDF</a>`);
  }
  exportsEl.innerHTML = links.join("");

  const citations = report.citations || [];
  btnOpenCitations.style.display = "inline-flex";
  btnOpenCitations.textContent = `Citations (${citations.length})`;

  const mdContent = report.markdown || report.markdown_body || report.body_md || report.summary || "";
  bodyEl.innerHTML = mdContent
    ? renderMarkdownWithCitations(mdContent)
    : `<div class="empty-state">Report has no Markdown body.</div>`;

  bodyEl.querySelectorAll("[data-cite]").forEach((btn) => {
    btn.addEventListener("click", () => openCitationsDrawer(btn.dataset.cite));
  });
}

async function selectReport(reportId) {
  activeReportId = reportId;
  listEl.querySelectorAll(".list-item-btn").forEach((b) => {
    b.classList.toggle("active", String(b.dataset.reportId) === String(reportId));
  });
  try {
    const detail = await readApi.researchReport(reportId);
    renderReport(detail);
  } catch (err) {
    bodyEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

async function init() {
  try {
    const res = await readApi.researchReports();
    const reports = res?.reports || res?.items || (Array.isArray(res) ? res : []);
    countEl.textContent = String(reports.length);

    if (!reports.length) {
      listEl.innerHTML = `<div class="empty-state">No research reports stored yet.</div>`;
      return;
    }

    if (!activeReportId) {
      activeReportId = reports[0].report_id || reports[0].id;
    }

    listEl.innerHTML = reports.map((r) => {
      const id = r.report_id || r.id;
      const active = String(id) === String(activeReportId);
      const topic = r.symbol_or_topic || r.symbol || "US";
      return `
        <button type="button" class="list-item-btn ${active ? "active" : ""}" data-report-id="${escapeHtml(id)}">
          <span>
            <strong>${escapeHtml(r.title || topic)}</strong><br/>
            <span class="card-meta">${escapeHtml(r.skill || "research")} · ${fmtDate(r.created_at || r.as_of_date)}</span>
          </span>
          <span class="badge badge-neutral">${escapeHtml(topic)}</span>
        </button>
      `;
    }).join("");

    listEl.querySelectorAll("[data-report-id]").forEach((btn) => {
      btn.addEventListener("click", () => selectReport(btn.dataset.reportId));
    });

    await selectReport(activeReportId);
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

btnOpenCitations.addEventListener("click", () => openCitationsDrawer(null));
document.getElementById("citations-drawer-close").addEventListener("click", () => {
  drawer.classList.remove("open");
});
drawer.addEventListener("click", (e) => {
  if (e.target === drawer) drawer.classList.remove("open");
});

init();
