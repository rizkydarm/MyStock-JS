import { readApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { renderAllocationChart } from "../components/charts.js";
import { escapeHtml, fmtUsd, fmtPct, fmtNum, fmtDate, pnlClass } from "../components/utils.js";

renderNav("real-portfolio");

async function init() {
  const kpisEl = document.getElementById("real-kpis");
  const holdingsWrap = document.getElementById("real-holdings-wrap");
  const countBadge = document.getElementById("real-holdings-count");
  const riskWrap = document.getElementById("real-risk-wrap");
  const salesWrap = document.getElementById("real-sales-wrap");

  try {
    const data = await readApi.realPortfolio();
    const holdings = data?.holdings || [];
    const sales = data?.realised_sales || data?.sales || [];
    const risk = data?.risk || data?.risk_analytics || {};

    countBadge.textContent = `${holdings.length} positions`;

    const costBasis = data?.total_cost_basis_usd ?? data?.cost_basis_usd ?? 0;
    const marketValue = data?.total_market_value_usd ?? data?.market_value_usd ?? 0;
    const unrealPnl = data?.unrealised_pnl_usd ?? (marketValue - costBasis);
    const unrealPct = costBasis > 0 ? (unrealPnl / costBasis) * 100 : 0;
    const realPnl = data?.total_realised_pnl_usd ?? data?.realised_pnl_usd ?? 0;

    kpisEl.innerHTML = `
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Total Cost Basis</div><div class="kpi-value">${fmtUsd(costBasis)}</div></div>
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Market Value</div><div class="kpi-value">${fmtUsd(marketValue)}</div></div>
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Unrealised P&amp;L</div><div class="kpi-value ${pnlClass(unrealPnl)}">${fmtUsd(unrealPnl)}</div><div class="kpi-sub ${pnlClass(unrealPct)}">${fmtPct(unrealPct, false)}</div></div>
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Realised P&amp;L</div><div class="kpi-value ${pnlClass(realPnl)}">${fmtUsd(realPnl)}</div></div>
    `;

    if (!holdings.length) {
      holdingsWrap.innerHTML = `<div class="empty-state">No real holdings recorded yet.</div>`;
    } else {
      holdingsWrap.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Ticker</th>
                <th>Sector</th>
                <th class="num">Shares</th>
                <th class="num">Avg Cost</th>
                <th class="num">Current $</th>
                <th class="num">Market Value</th>
                <th class="num">Unrealised P&amp;L</th>
                <th class="num">Weight</th>
                <th>Purchased</th>
              </tr>
            </thead>
            <tbody>
              ${holdings.map((h) => {
                const sym = h.ticker || h.symbol;
                const pnl = h.unrealised_pnl_usd;
                const w = h.weight_pct ?? (marketValue > 0 ? ((h.market_value_usd || 0) / marketValue) * 100 : 0);
                return `
                  <tr>
                    <td><a class="mono" href="/web/pages/issuer.html?symbol=${encodeURIComponent(sym)}"><strong>${escapeHtml(sym)}</strong></a></td>
                    <td>${escapeHtml(h.sector || "—")}</td>
                    <td class="num">${fmtNum(h.shares, 4)}</td>
                    <td class="num">${fmtUsd(h.average_cost)}</td>
                    <td class="num">${fmtUsd(h.current_price_usd ?? h.current_price)}</td>
                    <td class="num">${fmtUsd(h.market_value_usd)}</td>
                    <td class="num ${pnlClass(pnl)}">${fmtUsd(pnl)}</td>
                    <td class="num">${fmtNum(w, 1)}%</td>
                    <td class="mono">${fmtDate(h.purchase_date)}</td>
                  </tr>
                `;
              }).join("")}
            </tbody>
          </table>
        </div>
      `;
    }

    const rawTickerAlloc = data?.allocation_by_ticker;
    const tickerAlloc = Array.isArray(rawTickerAlloc)
      ? rawTickerAlloc.map((a) => ({ label: a.ticker || a.symbol, pct: a.weight_pct ?? a.pct ?? ((a.weight || 0) * 100) }))
      : (rawTickerAlloc && typeof rawTickerAlloc === "object"
          ? Object.entries(rawTickerAlloc).map(([label, val]) => ({ label, pct: Number(val) <= 1 ? Number(val) * 100 : Number(val) }))
          : []);
    if (!tickerAlloc.length && holdings.length && marketValue > 0) {
      holdings.forEach((h) => {
        tickerAlloc.push({
          label: h.ticker || h.symbol,
          pct: ((h.market_value_usd || 0) / marketValue) * 100,
        });
      });
    }
    renderAllocationChart(document.getElementById("real-ticker-alloc-chart"), tickerAlloc, "No holdings to chart");

    const rawSectorAlloc = data?.allocation_by_sector || data?.sector_exposure;
    const sectorMap = {};
    if (Array.isArray(rawSectorAlloc)) {
      rawSectorAlloc.forEach((s) => {
        sectorMap[s.sector || s.label] = s.weight_pct ?? s.pct ?? ((s.weight || 0) * 100);
      });
    } else if (rawSectorAlloc && typeof rawSectorAlloc === "object") {
      Object.entries(rawSectorAlloc).forEach(([sec, val]) => {
        sectorMap[sec] = Number(val) <= 1 ? Number(val) * 100 : Number(val);
      });
    }
    if (!Object.keys(sectorMap).length && holdings.length && marketValue > 0) {
      holdings.forEach((h) => {
        const sec = h.sector || "Unclassified";
        sectorMap[sec] = (sectorMap[sec] || 0) + (((h.market_value_usd || 0) / marketValue) * 100);
      });
    }
    const sectorAlloc = Object.entries(sectorMap).map(([label, pct]) => ({ label, pct }));
    renderAllocationChart(document.getElementById("real-sector-alloc-chart"), sectorAlloc, "No sector exposure data");

    riskWrap.innerHTML = `
      <table class="data-table"><tbody>
        <tr><td class="muted">Concentration (HHI)</td><td class="num">${risk.hhi != null ? fmtNum(risk.hhi, 4) : "—"}</td></tr>
        <tr><td class="muted">Effective Positions (1/HHI)</td><td class="num">${risk.effective_n != null ? fmtNum(risk.effective_n, 2) : "—"}</td></tr>
        <tr><td class="muted">Portfolio Sharpe Ratio</td><td class="num">${risk.sharpe_ratio != null ? fmtNum(risk.sharpe_ratio, 2) : "—"}</td></tr>
        <tr><td class="muted">95% Historical Daily VaR</td><td class="num">${risk.var_95 != null ? fmtPct(risk.var_95, true) : "—"}</td></tr>
        <tr><td class="muted">95% Historical Daily CVaR</td><td class="num">${risk.cvar_95 != null ? fmtPct(risk.cvar_95, true) : "—"}</td></tr>
        <tr><td class="muted">Max Drawdown</td><td class="num neg">${risk.max_drawdown != null ? fmtPct(risk.max_drawdown, true) : "—"}</td></tr>
      </tbody></table>
    `;

    if (!sales.length) {
      salesWrap.innerHTML = `<div class="empty-state">No realised sales recorded yet.</div>`;
    } else {
      salesWrap.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Date</th><th>Ticker</th><th class="num">Shares</th><th class="num">Sell $</th><th class="num">Realised P&amp;L</th></tr></thead>
            <tbody>
              ${sales.map((s) => `
                <tr>
                  <td class="mono">${fmtDate(s.sell_date || s.date)}</td>
                  <td class="mono"><strong>${escapeHtml(s.ticker || s.symbol)}</strong></td>
                  <td class="num">${fmtNum(s.shares_sold ?? s.shares, 4)}</td>
                  <td class="num">${fmtUsd(s.sell_price)}</td>
                  <td class="num ${pnlClass(s.realised_pnl_usd)}">${fmtUsd(s.realised_pnl_usd)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `;
    }
  } catch (err) {
    kpisEl.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

init();
