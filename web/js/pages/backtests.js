import { readApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { renderEquityVsBenchmarks, renderDrawdownChart } from "../components/charts.js";
import { escapeHtml, fmtUsd, fmtPct, fmtNum, fmtDate, pnlClass } from "../components/utils.js";

renderNav("backtests");

const params = new URLSearchParams(window.location.search);
let activeRunId = params.get("id");

const tabBtnBt = document.getElementById("tab-btn-backtests");
const tabBtnMl = document.getElementById("tab-btn-ml");
const panelBt = document.getElementById("tab-panel-backtests");
const panelMl = document.getElementById("tab-panel-ml");

tabBtnBt.addEventListener("click", () => {
  tabBtnBt.classList.add("active");
  tabBtnMl.classList.remove("active");
  panelBt.style.display = "block";
  panelMl.style.display = "none";
});

tabBtnMl.addEventListener("click", () => {
  tabBtnMl.classList.add("active");
  tabBtnBt.classList.remove("active");
  panelMl.style.display = "block";
  panelBt.style.display = "none";
});

function renderBacktestDetail(run) {
  if (!run) return;
  const m = run.metrics || run;
  const val = run.walk_forward || run.validation || {};
  const bias = run.bias_checks || {};
  const costs = run.cost_assumptions || run.costs || {};
  const warnings = run.warnings || val.warnings || run.bias_warnings || [];

  document.getElementById("bt-title").textContent =
    `${run.strategy_name || run.strategy || "Strategy"} — ${run.symbol || (run.symbols || []).join(", ") || "US"}`;
  document.getElementById("bt-meta").textContent =
    `Run ID: ${run.run_id || run.id} · Range: ${fmtDate(run.start_date)} → ${fmtDate(run.end_date)} · Created: ${fmtDate(run.created_at)}`;

  const badges = [];
  if (run.holdout_used || val.holdout_locked || run.holdout_locked) {
    badges.push(`<span class="badge badge-info">Holdout Locked</span>`);
  }
  if (bias.lookahead_passed === false || val.lookahead_passed === false || run.lookahead_bias_detected) {
    badges.push(`<span class="badge badge-neg">Bias Warning</span>`);
  } else {
    badges.push(`<span class="badge badge-pos">Bias Checks Clear</span>`);
  }
  document.getElementById("bt-badges").innerHTML = badges.join("");

  const warnEl = document.getElementById("bt-warnings");
  warnEl.innerHTML = warnings.length
    ? warnings.map((w) => `<div class="alert alert-warn"><strong>Validation Warning:</strong> ${escapeHtml(w)}</div>`).join("")
    : "";

  const ret = m.total_return_pct ?? m.total_return;
  const isRatioRet = m.total_return !== undefined && m.total_return_pct === undefined && Math.abs(ret) <= 5;
  const maxDd = m.max_drawdown_pct ?? m.max_drawdown;
  const isRatioDd = m.max_drawdown !== undefined && m.max_drawdown_pct === undefined && Math.abs(maxDd) <= 1.5;

  document.getElementById("bt-kpis").innerHTML = `
    <div class="kpi-tile p-glass-md"><div class="kpi-label">Total Return</div><div class="kpi-value ${pnlClass(ret)}">${ret != null ? fmtPct(ret, isRatioRet) : "—"}</div></div>
    <div class="kpi-tile p-glass-md"><div class="kpi-label">Sharpe Ratio</div><div class="kpi-value">${fmtNum(m.sharpe ?? m.sharpe_ratio)}</div></div>
    <div class="kpi-tile p-glass-md"><div class="kpi-label">Sortino Ratio</div><div class="kpi-value">${fmtNum(m.sortino ?? m.sortino_ratio)}</div></div>
    <div class="kpi-tile p-glass-md"><div class="kpi-label">Calmar Ratio</div><div class="kpi-value">${fmtNum(m.calmar ?? m.calmar_ratio)}</div></div>
    <div class="kpi-tile p-glass-md"><div class="kpi-label">Max Drawdown</div><div class="kpi-value neg">${maxDd != null ? fmtPct(maxDd, isRatioDd) : "—"}</div></div>
    <div class="kpi-tile p-glass-md"><div class="kpi-label">Deflated Sharpe (DSR)</div><div class="kpi-value">${fmtNum(val.dsr ?? m.dsr ?? m.deflated_sharpe)}</div></div>
    <div class="kpi-tile p-glass-md"><div class="kpi-label">Win Rate</div><div class="kpi-value">${m.win_rate != null ? fmtPct(m.win_rate, Math.abs(m.win_rate) <= 1) : "—"}</div></div>
    <div class="kpi-tile p-glass-md"><div class="kpi-label">Profit Factor</div><div class="kpi-value">${fmtNum(m.profit_factor)}</div></div>
  `;

  // Equity curve vs SPY / QQQ / Buy-and-Hold
  const eq = run.equity_curve || run.curves || [];
  let dates = run.dates || [];
  let stratSeries = [];
  let ddSeries = run.drawdown_curve || [];

  if (Array.isArray(eq) && eq.length > 0 && typeof eq[0] === "object") {
    dates = eq.map((p) => p.date);
    stratSeries = eq.map((p) => p.equity ?? p.strategy ?? p.value);
    if (!ddSeries.length) {
      let peak = -Infinity;
      ddSeries = stratSeries.map((v) => {
        if (v > peak) peak = v;
        return peak > 0 ? ((v - peak) / peak) * 100 : 0;
      });
    }
  } else if (Array.isArray(eq)) {
    stratSeries = eq;
  }

  const baselinesObj = run.baselines || run.benchmarks || {};
  const alignBaseline = (keyCandidates) => {
    for (const k of keyCandidates) {
      const b = baselinesObj[k];
      if (!b) continue;
      if (Array.isArray(b)) {
        if (b.length > 0 && typeof b[0] === "object") {
          const byDate = new Map(b.map((p) => [String(p.date).slice(0, 10), p.equity ?? p.value]));
          return dates.map((d) => byDate.get(String(d).slice(0, 10)) ?? null);
        }
        return b;
      }
      if (Array.isArray(b.equity_curve)) {
        const byDate = new Map(b.equity_curve.map((p) => [String(p.date).slice(0, 10), p.equity ?? p.value]));
        return dates.map((d) => byDate.get(String(d).slice(0, 10)) ?? null);
      }
    }
    if (Array.isArray(eq) && eq.length > 0 && typeof eq[0] === "object") {
      return eq.map((p) => {
        for (const k of keyCandidates) {
          if (p[k] != null) return p[k];
        }
        return null;
      });
    }
    return [];
  };

  const bhSeries = alignBaseline(["buy_and_hold", "bh"]);
  const spySeries = alignBaseline(["SPY", "spy"]);
  const qqqSeries = alignBaseline(["QQQ", "qqq"]);

  const seriesList = [{ name: "Strategy", data: stratSeries, color: "primary" }];
  if (bhSeries.some((v) => v != null)) seriesList.push({ name: "Buy & Hold", data: bhSeries, color: "positive", dash: [5, 3] });
  if (spySeries.some((v) => v != null)) seriesList.push({ name: "SPY", data: spySeries, color: "warning", dash: [3, 3] });
  if (qqqSeries.some((v) => v != null)) seriesList.push({ name: "QQQ", data: qqqSeries, color: "purple", dash: [6, 2, 2, 2] });

  renderEquityVsBenchmarks(document.getElementById("bt-equity-chart"), dates, seriesList);
  renderDrawdownChart(document.getElementById("bt-dd-chart"), dates, ddSeries);

  // Validation & Cost details
  document.getElementById("bt-validation-box").innerHTML = `
    <table class="data-table"><tbody>
      <tr><td class="muted">Walk-Forward Splits</td><td class="num">${escapeHtml(val.n_splits ?? val.walk_forward_splits ?? "—")}</td></tr>
      <tr><td class="muted">Purge / Embargo (Trading Days)</td><td class="num">${escapeHtml(val.purge_days ?? "—")} / ${escapeHtml(val.embargo_days ?? "—")}</td></tr>
      <tr><td class="muted">PBO (Prob. Backtest Overfit)</td><td class="num">${val.pbo != null ? fmtNum(val.pbo, 3) : "—"}</td></tr>
      <tr><td class="muted">RAS (Rademacher Anti-Serum)</td><td class="num">${val.ras != null ? fmtNum(val.ras, 3) : "—"}</td></tr>
      <tr><td class="muted">Expectancy / Trade</td><td class="num">${m.expectancy != null ? fmtUsd(m.expectancy) : "—"}</td></tr>
    </tbody></table>
  `;

  document.getElementById("bt-costs-box").innerHTML = `
    <table class="data-table"><tbody>
      <tr><td class="muted">Commission (%)</td><td class="num">${fmtNum(costs.commission_pct ?? 0, 3)}%</td></tr>
      <tr><td class="muted">SEC/TAF Fee (bps)</td><td class="num">${fmtNum(costs.sec_taf_bps ?? 0.2, 2)} bps</td></tr>
      <tr><td class="muted">Half Spread (bps)</td><td class="num">${fmtNum(costs.half_spread_bps ?? 2.0, 2)} bps</td></tr>
      <tr><td class="muted">Slippage (bps)</td><td class="num">${fmtNum(costs.slippage_bps ?? 3.0, 2)} bps</td></tr>
      <tr><td class="muted">Breakeven Cost (bps)</td><td class="num">${costs.breakeven_bps != null ? fmtNum(costs.breakeven_bps, 1) + " bps" : "—"}</td></tr>
    </tbody></table>
  `;

  // Trades
  const trades = run.trades || [];
  document.getElementById("bt-trade-count").textContent = `${trades.length} trades`;
  const tradesEl = document.getElementById("bt-trades-table");
  if (!trades.length) {
    tradesEl.innerHTML = `<div class="empty-state">No individual trades logged for this run.</div>`;
  } else {
    tradesEl.innerHTML = `
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Symbol</th>
              <th>Entry Date</th>
              <th>Exit Date</th>
              <th class="num">Entry $</th>
              <th class="num">Exit $</th>
              <th class="num">Shares</th>
              <th class="num">Net P&amp;L</th>
              <th class="num">Return %</th>
            </tr>
          </thead>
          <tbody>
            ${trades.slice(0, 100).map((t) => {
              const pnl = t.net_pnl_usd ?? t.pnl_usd ?? t.pnl;
              const rp = t.return_pct;
              return `
                <tr>
                  <td class="mono"><strong>${escapeHtml(t.symbol || run.symbol || "—")}</strong></td>
                  <td class="mono">${fmtDate(t.entry_date)}</td>
                  <td class="mono">${fmtDate(t.exit_date)}</td>
                  <td class="num">${fmtUsd(t.entry_price)}</td>
                  <td class="num">${fmtUsd(t.exit_price)}</td>
                  <td class="num">${fmtNum(t.shares ?? t.qty, 4)}</td>
                  <td class="num ${pnlClass(pnl)}">${fmtUsd(pnl)}</td>
                  <td class="num ${pnlClass(rp)}">${rp != null ? fmtPct(rp, Math.abs(rp) <= 2) : "—"}</td>
                </tr>
              `;
            }).join("")}
          </tbody>
        </table>
      </div>
    `;
  }
}

async function selectBacktest(runId) {
  activeRunId = runId;
  const listEl = document.getElementById("bt-run-list");
  listEl.querySelectorAll(".list-item-btn").forEach((b) => {
    b.classList.toggle("active", String(b.dataset.runId) === String(runId));
  });
  try {
    const detail = await readApi.backtest(runId);
    renderBacktestDetail(detail);
  } catch (err) {
    document.getElementById("bt-warnings").innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

async function loadBacktests() {
  const listEl = document.getElementById("bt-run-list");
  try {
    const res = await readApi.backtests();
    const runs = res?.runs || res?.backtests || res?.items || (Array.isArray(res) ? res : []);
    document.getElementById("bt-count").textContent = String(runs.length);
    if (!runs.length) {
      listEl.innerHTML = `<div class="empty-state">No backtest runs stored yet.</div>`;
      return;
    }
    if (!activeRunId) activeRunId = runs[0].run_id || runs[0].id;

    listEl.innerHTML = runs.map((r) => {
      const id = r.run_id || r.id;
      const active = String(id) === String(activeRunId);
      const syms = r.symbol || (Array.isArray(r.symbols) ? r.symbols.join(", ") : "US");
      return `
        <button type="button" class="list-item-btn ${active ? "active" : ""}" data-run-id="${escapeHtml(id)}">
          <span>
            <strong>${escapeHtml(r.strategy_name || r.strategy || "Strategy")}</strong><br/>
            <span class="card-meta">${escapeHtml(syms)} · ${fmtDate(r.created_at)}</span>
          </span>
          <span class="badge badge-neutral">Run</span>
        </button>
      `;
    }).join("");

    listEl.querySelectorAll("[data-run-id]").forEach((btn) => {
      btn.addEventListener("click", () => selectBacktest(btn.dataset.runId));
    });
    await selectBacktest(activeRunId);
  } catch (err) {
    listEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

async function loadMlRuns() {
  const body = document.getElementById("ml-runs-body");
  try {
    const res = await readApi.mlRuns();
    const runs = res?.runs || res?.items || (Array.isArray(res) ? res : []);
    document.getElementById("ml-count").textContent = `${runs.length} runs`;
    if (!runs.length) {
      body.innerHTML = `<div class="empty-state">No P1 ML Strategy Lab runs logged yet.</div>`;
      return;
    }
    body.innerHTML = `
      <div class="table-wrap">
        <table class="data-table">
          <thead>
            <tr>
              <th>Run ID</th>
              <th>Model</th>
              <th>Symbols</th>
              <th class="num">OOS IC / Accuracy</th>
              <th class="num">Sharpe</th>
              <th class="num">BH-FDR Pass</th>
              <th>Date</th>
            </tr>
          </thead>
          <tbody>
            ${runs.map((r) => {
              const bt = r.backtest || {};
              const btSharpe = bt.sharpe ?? bt.sharpe_ratio ?? r.sharpe;
              return `
                <tr>
                  <td class="mono">${escapeHtml(String(r.run_id || r.id).slice(0, 12))}</td>
                  <td><strong>${escapeHtml(r.model_family || r.model_type || r.model || "lightgbm")}</strong></td>
                  <td class="mono">${escapeHtml(Array.isArray(r.symbols) ? r.symbols.join(", ") : r.symbol || "US")}</td>
                  <td class="num">Ridge: ${r.ridge_oos_ic != null ? fmtNum(r.ridge_oos_ic, 3) : "—"} / GBDT: ${r.gbdt_oos_ic != null ? fmtNum(r.gbdt_oos_ic, 3) : "—"}</td>
                  <td class="num">${btSharpe != null ? fmtNum(btSharpe, 2) : "—"}</td>
                  <td class="num">${Array.isArray(r.selected_features) ? r.selected_features.length : escapeHtml(r.fdr_passed_features ?? "—")}</td>
                  <td class="mono">${fmtDate(r.created_at)}</td>
                </tr>
              `;
            }).join("")}
          </tbody>
        </table>
      </div>
    `;
  } catch (err) {
    body.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

loadBacktests();
loadMlRuns();
