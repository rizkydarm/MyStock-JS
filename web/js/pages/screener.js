import { readApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { escapeHtml, fmtUsd, fmtPct, fmtNum, fmtDate, pnlClass } from "../components/utils.js";

renderNav("screener");

let state = {
  runs: [],
  activeSnapshot: null,
  filterText: "",
};

const runsListEl = document.getElementById("screener-runs-list");
const titleEl = document.getElementById("screener-title");
const criteriaEl = document.getElementById("screener-criteria-summary");
const countEl = document.getElementById("screener-match-count");
const tableWrap = document.getElementById("screener-table-wrap");
const searchInput = document.getElementById("screener-search");

function renderTable() {
  const snap = state.activeSnapshot;
  if (!snap) {
    tableWrap.innerHTML = `<div class="empty-state">No screener snapshot available.</div>`;
    return;
  }

  const rowsRaw = snap.matches || snap.results || snap.rows || [];
  const q = state.filterText.trim().toLowerCase();
  const rows = q
    ? rowsRaw.filter(
        (r) =>
          String(r.symbol || r.ticker || "").toLowerCase().includes(q) ||
          String(r.sector || "").toLowerCase().includes(q)
      )
    : rowsRaw;

  countEl.textContent = `${rows.length} matches`;
  titleEl.textContent = `Screener Snapshot (${fmtDate(snap.created_at || snap.as_of_date)})`;
  criteriaEl.textContent = snap.criteria ? `Criteria: ${JSON.stringify(snap.criteria)}` : "US Stocks & ETFs Universe";

  if (!rows.length) {
    tableWrap.innerHTML = `<div class="empty-state">No rows match the current filter.</div>`;
    return;
  }

  const body = rows.map((r) => {
    const sym = r.symbol || r.ticker;
    const mom = r.momentum_20d_pct ?? r.momentum_60d_pct ?? r.momentum_3m ?? r.return_3m;
    const vol = r.annualized_vol ?? r.annualised_volatility;
    return `
      <tr>
        <td><a class="mono" href="/web/pages/issuer.html?symbol=${encodeURIComponent(sym)}"><strong>${escapeHtml(sym)}</strong></a></td>
        <td>${escapeHtml(r.sector || "—")}</td>
        <td class="num">${fmtUsd(r.price ?? r.close)}</td>
        <td class="num ${pnlClass(mom)}">${mom != null ? fmtPct(mom, Math.abs(mom) <= 2 && r.momentum_20d_pct === undefined) : "—"}</td>
        <td class="num">${r.rsi_14 != null ? fmtNum(r.rsi_14, 1) : "—"}</td>
        <td class="num">${vol != null ? fmtPct(vol, Math.abs(vol) <= 3) : "—"}</td>
        <td class="num">${r.pe_ratio != null ? fmtNum(r.pe_ratio, 1) : "—"}</td>
        <td class="num">${r.roe != null ? fmtPct(r.roe, Math.abs(r.roe) <= 3) : "—"}</td>
        <td><span class="badge badge-neutral">${escapeHtml(r.signal || "Pass")}</span></td>
      </tr>
    `;
  }).join("");

  tableWrap.innerHTML = `
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Symbol</th>
            <th>Sector</th>
            <th class="num">Price</th>
            <th class="num">Momentum</th>
            <th class="num">RSI(14)</th>
            <th class="num">Vol (Ann.)</th>
            <th class="num">P/E</th>
            <th class="num">ROE</th>
            <th>Signal</th>
          </tr>
        </thead>
        <tbody>${body}</tbody>
      </table>
    </div>
  `;
}

async function init() {
  try {
    const [latestRes, runsRes] = await Promise.all([
      readApi.screenerLatest().catch(() => null),
      readApi.screenerRuns().catch(() => ({ runs: [] })),
    ]);

    state.runs = runsRes?.runs || runsRes?.items || (Array.isArray(runsRes) ? runsRes : []);
    state.activeSnapshot = latestRes;

    if (!state.runs.length) {
      runsListEl.innerHTML = `<div class="empty-state">No historical screener runs logged yet.</div>`;
    } else {
      runsListEl.innerHTML = state.runs.map((run, idx) => `
        <button type="button" class="list-item-btn ${idx === 0 ? "active" : ""}" data-run-idx="${idx}">
          <span>
            <strong>Run ${escapeHtml(String(run.run_id || run.id || idx + 1).slice(0, 10))}</strong><br/>
            <span class="card-meta">${fmtDate(run.created_at)}</span>
          </span>
          <span class="badge badge-neutral">${(run.matches || run.results || []).length || run.match_count || "—"}</span>
        </button>
      `).join("");

      runsListEl.querySelectorAll("[data-run-idx]").forEach((btn) => {
        btn.addEventListener("click", () => {
          runsListEl.querySelectorAll(".list-item-btn").forEach((b) => b.classList.remove("active"));
          btn.classList.add("active");
          const chosen = state.runs[Number(btn.dataset.runIdx)];
          if (chosen && (chosen.matches || chosen.results)) {
            state.activeSnapshot = chosen;
          }
          renderTable();
        });
      });
    }

    renderTable();
  } catch (err) {
    tableWrap.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

searchInput.addEventListener("input", () => {
  state.filterText = searchInput.value;
  renderTable();
});

init();
