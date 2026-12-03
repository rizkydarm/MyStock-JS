import { readApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { renderAllocationChart } from "../components/charts.js";
import { escapeHtml, fmtUsd, fmtPct, fmtNum, fmtDate, pnlClass } from "../components/utils.js";

renderNav("paper-dca");

async function init() {
  const kpisEl = document.getElementById("paper-kpis");
  const posEl = document.getElementById("paper-positions-wrap");
  const ledgerEl = document.getElementById("paper-ledger-wrap");
  const replaysEl = document.getElementById("paper-replays-wrap");
  const killBadge = document.getElementById("paper-kill-badge");
  const cfgPill = document.getElementById("paper-config-pill");

  try {
    const data = await readApi.paperDca();
    const cfg = data?.config || {};
    const killActive = Boolean(data?.kill_switch_active ?? cfg.kill_switch);
    killBadge.textContent = killActive ? "Kill Switch: ACTIVE (Buys Halted)" : "Kill Switch: Ready";
    killBadge.className = `badge ${killActive ? "badge-neg" : "badge-pos"}`;

    const monthlyAmt = data?.monthly_contribution_usd ?? cfg.monthly_amount_usd ?? 100;
    const dayOfMonth = data?.contribution_day ?? cfg.day_of_month ?? 1;
    cfgPill.textContent = `${fmtUsd(monthlyAmt, 0)}/mo · Day ${dayOfMonth}`;

    const contributed = data?.total_contributed_usd ?? 0;
    const cash = data?.cash_usd ?? data?.cash_balance_usd ?? 0;
    const marketValue = data?.holdings_value_usd ?? data?.current_value_usd ?? 0;
    const totalEquity = data?.total_value_usd ?? (marketValue + cash);
    const totalPnl = data?.unrealised_pnl_usd ?? data?.total_pnl_usd ?? (totalEquity - contributed);
    const totalPnlPct =
      data?.unrealised_pnl_pct != null
        ? Number(data.unrealised_pnl_pct) * 100
        : (contributed > 0 ? (totalPnl / contributed) * 100 : 0);

    kpisEl.innerHTML = `
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Starting Balance</div><div class="kpi-value">$0.00</div><div class="kpi-sub">No lump-sum</div></div>
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Total Contributed</div><div class="kpi-value">${fmtUsd(contributed)}</div><div class="kpi-sub">${fmtUsd(monthlyAmt, 0)}/mo schedule</div></div>
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Virtual Cash</div><div class="kpi-value">${fmtUsd(cash)}</div></div>
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Total Equity</div><div class="kpi-value">${fmtUsd(totalEquity)}</div></div>
      <div class="kpi-tile p-glass-md"><div class="kpi-label">Virtual P&amp;L</div><div class="kpi-value ${pnlClass(totalPnl)}">${fmtUsd(totalPnl)}</div><div class="kpi-sub ${pnlClass(totalPnlPct)}">${fmtPct(totalPnlPct, false)}</div></div>
    `;

    const positions = data?.positions || [];
    if (!positions.length) {
      posEl.innerHTML = `<div class="empty-state">No virtual DCA positions yet.</div>`;
    } else {
      posEl.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Symbol</th>
                <th class="num">Shares</th>
                <th class="num">Avg Cost</th>
                <th class="num">Last Price</th>
                <th class="num">Market Value</th>
                <th class="num">Unrealised P&amp;L</th>
              </tr>
            </thead>
            <tbody>
              ${positions.map((p) => {
                const sym = p.symbol || p.ticker;
                const pnl = p.unrealised_pnl_usd ?? p.pnl_usd;
                return `
                  <tr>
                    <td><a class="mono" href="/web/pages/issuer.html?symbol=${encodeURIComponent(sym)}"><strong>${escapeHtml(sym)}</strong></a></td>
                    <td class="num">${fmtNum(p.shares, 4)}</td>
                    <td class="num">${fmtUsd(p.average_cost_usd ?? p.average_cost ?? p.avg_cost)}</td>
                    <td class="num">${fmtUsd(p.current_price_usd ?? p.current_price ?? p.market_price)}</td>
                    <td class="num">${fmtUsd(p.market_value_usd ?? p.current_value_usd)}</td>
                    <td class="num ${pnlClass(pnl)}">${fmtUsd(pnl)}</td>
                  </tr>
                `;
              }).join("")}
            </tbody>
          </table>
        </div>
      `;
    }

    // Allocation bars (target_weights dict OR position market values)
    let allocItems = [];
    if (positions.length && marketValue > 0) {
      allocItems = positions.map((p) => {
        const mv = p.market_value_usd ?? p.current_value_usd ?? 0;
        return {
          label: p.symbol || p.ticker,
          pct: p.weight_pct ?? ((mv / marketValue) * 100),
        };
      });
    } else if (data?.target_weights && typeof data.target_weights === "object") {
      allocItems = Object.entries(data.target_weights).map(([sym, w]) => ({
        label: sym,
        pct: Number(w) <= 1 ? Number(w) * 100 : Number(w),
      }));
    }
    renderAllocationChart(
      document.getElementById("paper-alloc-chart"),
      allocItems,
      "No paper DCA allocation yet"
    );

    // Contributions & Buys ledger
    const trades = data?.trades || data?.ledger || [];
    const contribs = data?.contributions || [];
    const combined = [
      ...contribs.map((c) => ({
        date: c.contribution_date || c.date || c.created_at,
        type: "CONTRIBUTION",
        symbol: "USD",
        shares: null,
        price: null,
        amount: c.amount_usd ?? 100,
      })),
      ...trades.map((t) => ({
        date: t.trade_date || t.date || t.created_at,
        type: t.side || "BUY",
        symbol: t.symbol || t.ticker,
        shares: t.shares,
        price: t.price_usd ?? t.price,
        amount: t.notional_usd ?? t.amount_usd,
      })),
    ].sort((a, b) => String(b.date || "").localeCompare(String(a.date || "")));

    if (!combined.length) {
      ledgerEl.innerHTML = `<div class="empty-state">No contributions or buys recorded yet.</div>`;
    } else {
      ledgerEl.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Date</th><th>Event</th><th>Symbol</th><th class="num">Shares</th><th class="num">Price</th><th class="num">USD</th></tr></thead>
            <tbody>
              ${combined.slice(0, 50).map((row) => `
                <tr>
                  <td class="mono">${fmtDate(row.date)}</td>
                  <td><span class="badge ${row.type === "CONTRIBUTION" ? "badge-paper" : "badge-pos"}">${escapeHtml(row.type)}</span></td>
                  <td class="mono">${escapeHtml(row.symbol)}</td>
                  <td class="num">${row.shares != null ? fmtNum(row.shares, 4) : "—"}</td>
                  <td class="num">${row.price != null ? fmtUsd(row.price) : "—"}</td>
                  <td class="num">${fmtUsd(row.amount)}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `;
    }

    // Historical replays
    const replays = data?.replays || [];
    if (!replays.length) {
      replaysEl.innerHTML = `<div class="empty-state">No historical DCA replays yet.</div>`;
    } else {
      replaysEl.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Range</th><th class="num">Contributed</th><th class="num">Final Value</th><th class="num">Return</th></tr></thead>
            <tbody>
              ${replays.map((rp) => {
                const c = rp.total_contributed_usd ?? rp.contributed_usd;
                const fv = rp.final_value_usd ?? rp.ending_value_usd;
                const pct =
                  rp.total_return_pct != null
                    ? Number(rp.total_return_pct) * 100
                    : (c > 0 ? ((fv - c) / c) * 100 : 0);
                return `
                  <tr>
                    <td class="mono">${fmtDate(rp.start_date)} → ${fmtDate(rp.end_date)}</td>
                    <td class="num">${fmtUsd(c)}</td>
                    <td class="num">${fmtUsd(fv)}</td>
                    <td class="num ${pnlClass(pct)}">${fmtPct(pct, false)}</td>
                  </tr>
                `;
              }).join("")}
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
