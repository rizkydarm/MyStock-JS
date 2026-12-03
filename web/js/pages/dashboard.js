import { readApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { renderPriceLine, renderPriceCandles } from "../components/charts.js";
import { escapeHtml, fmtUsd, fmtPct, fmtDate, pnlClass } from "../components/utils.js";

renderNav("dashboard");

const WATCHLIST_STORAGE_KEY = "mystock_dash_watchlist";

const chartSelect = document.getElementById("dash-symbol-select");
const chartSymbolLabel = document.getElementById("dash-chart-symbol");
const issuerLink = document.getElementById("dash-issuer-link");
const trendSummaryEl = document.getElementById("dash-trend-summary");
const chartLegendEl = document.getElementById("dash-chart-legend");
const chartBox = document.getElementById("dash-chart");
const chartTypeTabs = document.getElementById("dash-chart-type-tabs");
const periodTabs = document.getElementById("dash-period-tabs");
const watchlistSelect = document.getElementById("dash-watchlist-select");

const chartState = {
  symbol: chartSelect?.value || "VOO",
  period: "6mo",
  chartType: "line",
  candlePayload: null,
};

let chartRequestId = 0;
let watchlistRequestId = 0;
let dashWatchlists = [];

function toFiniteNumber(val) {
  if (val === null || val === undefined || val === "") return null;
  const num = Number(val);
  return Number.isFinite(num) ? num : null;
}

function renderLegendItems(containerEl, items) {
  if (!containerEl) return;
  containerEl.innerHTML = items
    .map(
      ({ label, color }) => `
        <span class="chart-legend-item" style="display:inline-flex;align-items:center;gap:6px;">
          <span class="chart-legend-swatch" aria-hidden="true" style="display:inline-block;width:12px;height:3px;border-radius:2px;background:${color};"></span>
          <span>${escapeHtml(label)}</span>
        </span>
      `
    )
    .join("");
}

function renderTrendMeta(bars, _indicators, payload) {
  if (!trendSummaryEl || !chartLegendEl) return;
  if (!Array.isArray(bars) || !bars.length) {
    trendSummaryEl.innerHTML = `<span class="card-meta">No price bars available for this period.</span>`;
    chartLegendEl.innerHTML = "";
    return;
  }

  let firstClose = null;
  let lastClose = null;
  let periodHigh = null;
  let periodLow = null;

  for (const b of bars) {
    const close = toFiniteNumber(b?.close);
    if (close !== null) {
      if (firstClose === null) firstClose = close;
      lastClose = close;
    }
    const hi = toFiniteNumber(b?.high ?? b?.close);
    const lo = toFiniteNumber(b?.low ?? b?.close);
    if (hi !== null && (periodHigh === null || hi > periodHigh)) periodHigh = hi;
    if (lo !== null && (periodLow === null || lo < periodLow)) periodLow = lo;
  }

  const lastBar = bars[bars.length - 1] || {};
  const periodRetPct = firstClose !== null && lastClose !== null && firstClose > 0
    ? ((lastClose - firstClose) / firstClose) * 100
    : null;
  const asOf = fmtDate(payload?.as_of_date || lastBar?.date);
  const retBadgeClass = periodRetPct === null ? "badge-neutral" : periodRetPct >= 0 ? "badge-pos" : "badge-neg";

  trendSummaryEl.innerHTML = `
    <span class="chart-trend-item">
      <span class="card-meta">Latest</span>
      <strong class="mono">${fmtUsd(lastClose)}</strong>
    </span>
    <span class="badge ${retBadgeClass}">${periodRetPct !== null ? fmtPct(periodRetPct, false) : "—"}</span>
    <span class="chart-trend-item">
      <span class="card-meta">High / Low</span>
      <span class="mono">${fmtUsd(periodHigh)} / ${fmtUsd(periodLow)}</span>
    </span>
    <span class="card-meta">As of ${escapeHtml(asOf)}</span>
  `;

  const priceColor = periodRetPct === null || periodRetPct >= 0 ? "var(--chart-up)" : "var(--chart-down)";
  renderLegendItems(chartLegendEl, [
    { label: "Price", color: priceColor },
    { label: "SMA 20", color: "var(--chart-sma20)" },
    { label: "SMA 50", color: "var(--chart-sma50)" },
    { label: "SMA 200", color: "var(--chart-sma200)" },
  ]);
}

function drawChart() {
  if (!chartState.candlePayload) return;
  const res = chartState.candlePayload;
  const bars = res?.bars || res?.candles || res?.data || [];
  const indicators = res?.indicators || {
    sma_20: bars.map((b) => b.sma_20 ?? null),
    sma_50: bars.map((b) => b.sma_50 ?? null),
    sma_200: bars.map((b) => b.sma_200 ?? null),
  };
  renderTrendMeta(bars, indicators, res);
  const renderFn = chartState.chartType === "candlestick" ? renderPriceCandles : renderPriceLine;
  renderFn(chartBox, bars, indicators, { height: 315, showSma: true });
}

async function loadChart(symbol, period) {
  chartState.symbol = symbol;
  chartState.period = period;
  chartSymbolLabel.textContent = symbol;
  issuerLink.href = `/web/pages/issuer.html?symbol=${encodeURIComponent(symbol)}&period=${encodeURIComponent(period)}`;
  const reqId = ++chartRequestId;
  try {
    const res = await readApi.candles(symbol, period);
    if (reqId !== chartRequestId) return;
    chartState.candlePayload = res;
    drawChart();
  } catch (err) {
    if (reqId !== chartRequestId) return;
    chartState.candlePayload = null;
    if (trendSummaryEl) trendSummaryEl.innerHTML = "";
    if (chartLegendEl) chartLegendEl.innerHTML = "";
    chartBox.innerHTML = `<div class="empty-state">Unable to load ${escapeHtml(symbol)} chart: ${escapeHtml(err.message)}</div>`;
  }
}

function getWatchlistId(wl) {
  return String(wl?.watchlist_id ?? wl?.id ?? wl?.name ?? "");
}

async function renderWatchlistSnapshotQuotes(selected) {
  const el = document.getElementById("dash-watchlist-body");
  if (!selected) {
    el.innerHTML = `<div class="empty-state">No watchlists yet. Create one on the Watchlists page.</div>`;
    return;
  }

  const rawSymbols = selected.symbols || selected.items || [];
  const symbols = rawSymbols
    .map((sym) => (typeof sym === "string" ? sym : sym?.symbol || sym?.ticker))
    .filter(Boolean);

  if (!symbols.length) {
    el.innerHTML = `<div class="empty-state">Watchlist "${escapeHtml(selected.name)}" is empty.</div>`;
    return;
  }

  const reqId = ++watchlistRequestId;
  let quotesMap = {};
  try {
    const qRes = await readApi.quotes(symbols.slice(0, 8));
    if (reqId !== watchlistRequestId) return;
    const qArr = qRes?.quotes || qRes?.items || (Array.isArray(qRes) ? qRes : []);
    qArr.forEach((q) => {
      const key = String(q.symbol || q.ticker || "").toUpperCase();
      if (key) quotesMap[key] = q;
    });
  } catch {
    if (reqId !== watchlistRequestId) return;
    // Render symbols even if quotes fail
  }

  const rows = symbols.slice(0, 8).map((s) => {
    const q = quotesMap[String(s).toUpperCase()] || {};
    const px = q.price ?? q.last_price ?? q.close;
    const chgDay = q.change_pct ?? q.day_change_pct;
    const chg7d = q.change_7d_pct;
    const chg1m = q.change_1m_pct;
    return `
      <tr class="clickable-row" data-symbol="${escapeHtml(s)}">
        <td><a class="mono" href="/web/pages/issuer.html?symbol=${encodeURIComponent(s)}"><strong>${escapeHtml(s)}</strong></a></td>
        <td class="num">${fmtUsd(px)}</td>
        <td class="num ${pnlClass(chgDay)}">${chgDay != null ? fmtPct(chgDay, false) : "—"}</td>
        <td class="num ${pnlClass(chg7d)}">${chg7d != null ? fmtPct(chg7d, false) : "—"}</td>
        <td class="num ${pnlClass(chg1m)}">${chg1m != null ? fmtPct(chg1m, false) : "—"}</td>
      </tr>
    `;
  }).join("");

  el.innerHTML = `
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th>Symbol</th>
            <th class="num">Price</th>
            <th class="num">1D %</th>
            <th class="num">7D %</th>
            <th class="num">1M %</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;
}

async function loadWatchlistSnapshot() {
  const el = document.getElementById("dash-watchlist-body");
  try {
    const res = await readApi.watchlists();
    const lists = res?.watchlists || res?.items || (Array.isArray(res) ? res : []);
    dashWatchlists = lists;
    if (!lists.length) {
      if (watchlistSelect) {
        watchlistSelect.innerHTML = `<option value="">No watchlists</option>`;
        watchlistSelect.disabled = true;
      }
      el.innerHTML = `<div class="empty-state">No watchlists yet. Create one on the Watchlists page.</div>`;
      return;
    }

    let savedId = null;
    try {
      savedId = localStorage.getItem(WATCHLIST_STORAGE_KEY);
    } catch {
      savedId = null;
    }
    const matched = savedId ? lists.find((w) => getWatchlistId(w) === String(savedId)) : null;
    const active = matched || lists[0];
    const activeId = getWatchlistId(active);

    if (watchlistSelect) {
      watchlistSelect.disabled = false;
      watchlistSelect.innerHTML = lists
        .map((w) => `<option value="${escapeHtml(getWatchlistId(w))}">${escapeHtml(w.name)}</option>`)
        .join("");
      watchlistSelect.value = activeId;
    }

    await renderWatchlistSnapshotQuotes(active);
  } catch (err) {
    if (watchlistSelect) {
      watchlistSelect.innerHTML = "";
      watchlistSelect.disabled = true;
    }
    el.innerHTML = `<div class="empty-state">Watchlist unavailable: ${escapeHtml(err.message)}</div>`;
  }
}

async function loadIsolatedPortfolios() {
  // 1. Paper Virtual DCA ($100/mo from $0)
  const paperEl = document.getElementById("dash-paper-summary");
  try {
    const p = await readApi.paperDca();
    const contributed = p?.total_contributed_usd ?? 0;
    const holdingsVal = p?.holdings_value_usd ?? p?.current_value_usd ?? p?.market_value_usd ?? 0;
    const cash = p?.cash_usd ?? p?.cash_balance_usd ?? 0;
    const totalVal = p?.total_value_usd ?? (holdingsVal + cash);
    const pnl = p?.unrealised_pnl_usd ?? p?.total_pnl_usd ?? (totalVal - contributed);
    const killActive = Boolean(p?.kill_switch_active);
    paperEl.innerHTML = `
      <div class="kpi-grid" style="margin-bottom: 8px;">
        <div class="kpi-tile p-glass-md">
          <div class="kpi-label">Contributed</div>
          <div class="kpi-value">${fmtUsd(contributed)}</div>
        </div>
        <div class="kpi-tile p-glass-md">
          <div class="kpi-label">Portfolio Value</div>
          <div class="kpi-value">${fmtUsd(totalVal)}</div>
        </div>
        <div class="kpi-tile p-glass-md">
          <div class="kpi-label">Virtual P&amp;L</div>
          <div class="kpi-value ${pnlClass(pnl)}">${fmtUsd(pnl)}</div>
        </div>
      </div>
      <div class="card-meta">Kill switch: <strong>${killActive ? "ACTIVE (Paused)" : "Inactive"}</strong> · Monthly DCA: ${fmtUsd(p?.monthly_contribution_usd ?? 100)}</div>
    `;
  } catch (err) {
    paperEl.innerHTML = `<div class="empty-state">No Paper DCA ledger yet: ${escapeHtml(err.message)}</div>`;
  }

  // 2. Real Portfolio Tracker (completely separate!)
  const realEl = document.getElementById("dash-real-summary");
  try {
    const r = await readApi.realPortfolio();
    const cost = r?.total_cost_basis_usd ?? r?.cost_basis_usd ?? 0;
    const mv = r?.total_market_value_usd ?? r?.market_value_usd ?? 0;
    const unreal = r?.unrealised_pnl_usd ?? (mv - cost);
    const holdings = r?.holdings || [];
    realEl.innerHTML = `
      <div class="kpi-grid" style="margin-bottom: 8px;">
        <div class="kpi-tile p-glass-md">
          <div class="kpi-label">Cost Basis</div>
          <div class="kpi-value">${fmtUsd(cost)}</div>
        </div>
        <div class="kpi-tile p-glass-md">
          <div class="kpi-label">Market Value</div>
          <div class="kpi-value">${fmtUsd(mv)}</div>
        </div>
        <div class="kpi-tile p-glass-md">
          <div class="kpi-label">Unrealised P&amp;L</div>
          <div class="kpi-value ${pnlClass(unreal)}">${fmtUsd(unreal)}</div>
        </div>
      </div>
      <div class="card-meta">Positions: <strong>${holdings.length}</strong></div>
    `;
  } catch (err) {
    realEl.innerHTML = `<div class="empty-state">No Real Portfolio holdings yet.</div>`;
  }
}

async function loadHighlights() {
  const resEl = document.getElementById("dash-research-list");
  try {
    const data = await readApi.researchReports();
    const reports = data?.reports || data?.items || (Array.isArray(data) ? data : []);
    if (!reports.length) {
      resEl.innerHTML = `<div class="empty-state">No research reports yet.</div>`;
    } else {
      resEl.innerHTML = reports.slice(0, 4).map((r) => `
        <div class="citation-item" style="margin-bottom: 8px;">
          <div style="display:flex;justify-content:space-between;gap:8px;">
            <a href="/web/pages/research.html?id=${encodeURIComponent(r.report_id || r.id)}"><strong>${escapeHtml(r.title || r.symbol_or_topic || r.symbol || "Research Report")}</strong></a>
            <span class="badge badge-neutral">${escapeHtml(r.symbol_or_topic || r.symbol || "US")}</span>
          </div>
          <div class="card-meta">${fmtDate(r.created_at || r.as_of_date)} · Citations: ${(r.citations || []).length || r.citation_count || 0}</div>
        </div>
      `).join("");
    }
  } catch (err) {
    resEl.innerHTML = `<div class="empty-state">Research unavailable: ${escapeHtml(err.message)}</div>`;
  }

  const btEl = document.getElementById("dash-backtest-list");
  try {
    const data = await readApi.backtests();
    const runs = data?.runs || data?.backtests || data?.items || (Array.isArray(data) ? data : []);
    if (!runs.length) {
      btEl.innerHTML = `<div class="empty-state">No backtest runs yet.</div>`;
    } else {
      btEl.innerHTML = runs.slice(0, 4).map((b) => {
        const m = b.metrics || b;
        const sharpe = m.sharpe ?? m.sharpe_ratio;
        const dsr = m.dsr ?? m.deflated_sharpe;
        const ret = m.total_return_pct ?? m.total_return;
        return `
          <div class="citation-item" style="margin-bottom: 8px;">
            <div style="display:flex;justify-content:space-between;gap:8px;">
              <a href="/web/pages/backtests.html?id=${encodeURIComponent(b.run_id || b.id)}"><strong>${escapeHtml(b.strategy_name || b.strategy || "Strategy")} (${escapeHtml(b.symbol || "US")})</strong></a>
              <span class="badge ${pnlClass(ret) === "pos" ? "badge-pos" : "badge-neutral"}">${ret != null ? fmtPct(ret, Math.abs(ret) <= 5 && b.total_return !== undefined && b.total_return_pct === undefined) : "Run"}</span>
            </div>
            <div class="card-meta mono">Sharpe: ${sharpe != null ? Number(sharpe).toFixed(2) : "—"} · DSR: ${dsr != null ? Number(dsr).toFixed(2) : "—"} · ${fmtDate(b.created_at)}</div>
          </div>
        `;
      }).join("");
    }
  } catch (err) {
    btEl.innerHTML = `<div class="empty-state">Backtests unavailable: ${escapeHtml(err.message)}</div>`;
  }
}

function syncTabSelection(container, attrName, value) {
  if (!container) return;
  container.querySelectorAll(`[${attrName}]`).forEach((btn) => {
    const isActive = btn.getAttribute(attrName) === value;
    btn.classList.toggle("active", isActive);
    btn.setAttribute("aria-selected", isActive ? "true" : "false");
  });
}

chartSelect.addEventListener("change", () => {
  loadChart(chartSelect.value, chartState.period);
});

if (chartTypeTabs) {
  chartTypeTabs.querySelectorAll("[data-chart-type]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextType = btn.dataset.chartType;
      if (!nextType || nextType === chartState.chartType) return;
      chartState.chartType = nextType;
      syncTabSelection(chartTypeTabs, "data-chart-type", nextType);
      drawChart();
    });
  });
}

if (periodTabs) {
  periodTabs.querySelectorAll("[data-period]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextPeriod = btn.dataset.period;
      if (!nextPeriod || nextPeriod === chartState.period) return;
      syncTabSelection(periodTabs, "data-period", nextPeriod);
      loadChart(chartState.symbol, nextPeriod);
    });
  });
}

if (watchlistSelect) {
  watchlistSelect.addEventListener("change", () => {
    const nextId = watchlistSelect.value;
    try {
      localStorage.setItem(WATCHLIST_STORAGE_KEY, nextId);
    } catch {
      // Ignore storage errors
    }
    const selected = dashWatchlists.find((w) => getWatchlistId(w) === String(nextId));
    if (selected) {
      renderWatchlistSnapshotQuotes(selected);
    }
  });
}

loadChart(chartState.symbol, chartState.period);
loadWatchlistSnapshot();
loadIsolatedPortfolios();
loadHighlights();
loadMacroBackdrop();

async function loadMacroBackdrop() {
  const kpisEl = document.getElementById("dash-macro-kpis");
  const badgeEl = document.getElementById("dash-macro-badge");
  if (!kpisEl) return;
  try {
    const res = await readApi.macro();
    const yc = res?.treasury_yield_curve || {};
    const yields = yc.yields || {};
    const fred = (res?.fred_macro || {}).series || {};
    const regime = res?.regime || {};

    const spread = yc.spread_10y_3m;
    if (badgeEl) {
      const regLabel = regime.label || regime.regime || "Macro";
      badgeEl.textContent = spread != null
        ? `Regime: ${regLabel} · 10Y-3M ${spread >= 0 ? "+" : ""}${Number(spread).toFixed(2)}%`
        : `Regime: ${regLabel}`;
      badgeEl.className = `badge ${yc.inverted_10y_3m ? "badge-neg" : "badge-info"}`;
    }

    const ff = fred.FEDFUNDS;
    const cpi = fred.CPIAUCSL;
    const unrate = fred.UNRATE;
    const y10 = yields["^TNX"];
    const y3m = yields["^IRX"];

    kpisEl.innerHTML = `
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">Fed Funds (FRED)</div>
        <div class="kpi-value">${ff?.latest_value != null ? `${Number(ff.latest_value).toFixed(2)}%` : "—"}</div>
        <div class="kpi-sub">${escapeHtml(ff?.latest_date || "—")}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">CPI Inflation YoY</div>
        <div class="kpi-value">${cpi?.yoy_pct != null ? `${Number(cpi.yoy_pct).toFixed(2)}%` : "—"}</div>
        <div class="kpi-sub">${escapeHtml(cpi?.latest_date || "—")}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">Unemployment</div>
        <div class="kpi-value">${unrate?.latest_value != null ? `${Number(unrate.latest_value).toFixed(1)}%` : "—"}</div>
        <div class="kpi-sub">${escapeHtml(unrate?.latest_date || "—")}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">10Y Treasury (^TNX)</div>
        <div class="kpi-value">${y10?.yield_pct != null ? `${Number(y10.yield_pct).toFixed(2)}%` : "—"}</div>
        <div class="kpi-sub">3M: ${y3m?.yield_pct != null ? `${Number(y3m.yield_pct).toFixed(2)}%` : "—"}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">10Y - 3M Spread</div>
        <div class="kpi-value ${spread != null ? (spread < 0 ? "neg" : "pos") : ""}">${spread != null ? `${spread >= 0 ? "+" : ""}${Number(spread).toFixed(2)}%` : "—"}</div>
        <div class="kpi-sub">${yc.inverted_10y_3m ? "Inverted Curve" : "Normal Slope"}</div>
      </div>
    `;
  } catch (err) {
    kpisEl.innerHTML = `<div class="empty-state">Macro data unavailable: ${escapeHtml(err.message)}</div>`;
  }
}
