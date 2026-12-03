import { readApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { renderPriceLine, renderPriceCandles, renderRsiChart, renderMacdChart, renderAllocationChart } from "../components/charts.js";
import { escapeHtml, fmtUsd, fmtPct, fmtNum, fmtCompactUsd, fmtDate, pnlClass } from "../components/utils.js";

const ALLOWED_PERIODS = ["1mo", "3mo", "6mo", "ytd", "1y", "3y"];

const params = new URLSearchParams(window.location.search);
let currentSymbol = (params.get("symbol") || "AAPL").toUpperCase();
const rawPeriod = (params.get("period") || "1y").toLowerCase();
let currentPeriod = ALLOWED_PERIODS.includes(rawPeriod) ? rawPeriod : "1y";
let currentChartType = "line";

const symbolInput = document.getElementById("issuer-symbol-input");
const searchForm = document.getElementById("issuer-search-form");
const toggleSma = document.getElementById("toggle-sma");
const toggleBb = document.getElementById("toggle-bb");
const chartTypeTabs = document.getElementById("issuer-chart-type-tabs");
const periodTabs = document.getElementById("issuer-period-tabs");
const issuerLegendEl = document.getElementById("issuer-chart-legend");

function syncTabSelection(container, attrName, value) {
  if (!container) return;
  container.querySelectorAll(`[${attrName}]`).forEach((btn) => {
    const isActive = btn.getAttribute(attrName) === value;
    btn.classList.toggle("active", isActive);
    btn.setAttribute("aria-selected", isActive ? "true" : "false");
  });
}

symbolInput.value = currentSymbol;
syncTabSelection(chartTypeTabs, "data-chart-type", currentChartType);
syncTabSelection(periodTabs, "data-period", currentPeriod);

renderNav("issuer");

let cachedCandlePayload = null;
let issuerRequestId = 0;

function extractIndicatorSeries(candleRes, bars) {
  const ind = candleRes?.indicators;
  if (ind && (ind.sma_20 || ind.rsi_14 || ind.macd)) {
    return ind;
  }
  return {
    sma_20: bars.map((b) => b.sma_20 ?? null),
    sma_50: bars.map((b) => b.sma_50 ?? null),
    sma_200: bars.map((b) => b.sma_200 ?? null),
    bb_upper: bars.map((b) => b.bb_upper ?? null),
    bb_lower: bars.map((b) => b.bb_lower ?? null),
    rsi_14: bars.map((b) => b.rsi_14 ?? null),
    macd: bars.map((b) => b.macd ?? null),
    macd_signal: bars.map((b) => b.macd_signal ?? null),
  };
}

function renderIssuerLegend(bars) {
  if (!issuerLegendEl) return;
  if (!Array.isArray(bars) || !bars.length) {
    issuerLegendEl.innerHTML = "";
    return;
  }

  let firstClose = null;
  let lastClose = null;
  for (const b of bars) {
    const raw = b?.close;
    if (raw === null || raw === undefined || raw === "") continue;
    const num = Number(raw);
    if (!Number.isFinite(num)) continue;
    if (firstClose === null) firstClose = num;
    lastClose = num;
  }

  const periodRetPct = firstClose !== null && lastClose !== null && firstClose > 0
    ? ((lastClose - firstClose) / firstClose) * 100
    : null;
  const priceColor = periodRetPct === null || periodRetPct >= 0 ? "var(--chart-up)" : "var(--chart-down)";

  const items = [{ label: "Price", color: priceColor }];
  if (toggleSma.checked) {
    items.push(
      { label: "SMA 20", color: "var(--chart-sma20)" },
      { label: "SMA 50", color: "var(--chart-sma50)" },
      { label: "SMA 200", color: "var(--chart-sma200)" }
    );
  }
  if (toggleBb.checked) {
    items.push({ label: "Bollinger (20, 2)", color: "var(--chart-bb)" });
  }

  issuerLegendEl.innerHTML = items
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

function drawCharts() {
  if (!cachedCandlePayload) return;
  const bars = cachedCandlePayload?.bars || cachedCandlePayload?.candles || cachedCandlePayload?.data || [];
  const indicators = extractIndicatorSeries(cachedCandlePayload, bars);
  const dates = bars.map((b) => b.date);

  renderIssuerLegend(bars);

  const renderPriceFn = currentChartType === "candlestick" ? renderPriceCandles : renderPriceLine;
  renderPriceFn(document.getElementById("issuer-candle-chart"), bars, indicators, {
    height: 365,
    showSma: toggleSma.checked,
    showBb: toggleBb.checked,
  });

  renderRsiChart(document.getElementById("issuer-rsi-chart"), dates, indicators.rsi_14 || []);
  renderMacdChart(
    document.getElementById("issuer-macd-chart"),
    dates,
    indicators.macd || [],
    indicators.macd_signal || []
  );
}

function kvRows(pairs) {
  return `
    <div class="table-wrap">
      <table class="data-table kv-table">
        <tbody>
          ${pairs
            .map(
              ([k, v]) => `<tr><td class="muted">${escapeHtml(k)}</td><td class="num"><strong>${escapeHtml(v)}</strong></td></tr>`
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

function fmtUnsignedPct(val, isRatio = false, decimals = 2) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) return "—";
  const num = Number(val) * (isRatio ? 100 : 1);
  if (!Number.isFinite(num)) return "—";
  return `${num.toFixed(decimals)}%`;
}

function pickFundOpValue(ops, key, symbol = currentSymbol) {
  const raw = ops?.[key];
  if (raw === null || raw === undefined || raw === "") return null;
  if (typeof raw === "number") return Number.isFinite(raw) ? raw : null;
  if (typeof raw === "string") {
    const n = Number(raw);
    return Number.isFinite(n) ? n : null;
  }
  if (typeof raw === "object") {
    const symKey = String(symbol || "").toUpperCase();
    if (symKey && raw[symKey] !== undefined && raw[symKey] !== null && raw[symKey] !== "") {
      const direct = Number(raw[symKey]);
      if (Number.isFinite(direct)) return direct;
    }
    for (const [k, v] of Object.entries(raw)) {
      if (String(k).toLowerCase() === "category average") continue;
      if (v === null || v === undefined || v === "") continue;
      const n = Number(v);
      if (Number.isFinite(n)) return n;
    }
  }
  return null;
}

function resolveExpenseRatioDisplay(fund, etfData, symbol = currentSymbol) {
  if (fund?.net_expense_ratio != null && Number.isFinite(Number(fund.net_expense_ratio))) {
    // Yahoo Finance info.netExpenseRatio is already in percentage units (e.g. 0.06 -> 0.06%).
    return fmtUnsignedPct(fund.net_expense_ratio, false);
  }
  const opExp = pickFundOpValue(etfData?.fund_operations, "Annual Report Expense Ratio", symbol);
  if (opExp != null) {
    // funds_data.fund_operations Annual Report Expense Ratio is a decimal ratio (e.g. 0.0006 -> 0.06%).
    return fmtUnsignedPct(opExp, true);
  }
  return "—";
}

function resolveDividendYieldDisplay(fund) {
  if (fund?.dividend_yield != null && Number.isFinite(Number(fund.dividend_yield))) {
    // Yahoo Finance info.dividendYield is already in percentage units (e.g. 2.95 -> 2.95%).
    return fmtUnsignedPct(fund.dividend_yield, false);
  }
  if (fund?.trailing_annual_dividend_yield != null && Number.isFinite(Number(fund.trailing_annual_dividend_yield))) {
    return fmtUnsignedPct(fund.trailing_annual_dividend_yield, true);
  }
  return "—";
}

function renderEtfSection(issuerRes, extRes) {
  const etfSec = document.getElementById("issuer-etf-section");
  const etfData = issuerRes?.etf_fund_data || {};
  const fund = issuerRes?.fundamentals || {};

  if (etfSec) etfSec.style.display = "block";

  const holdingsEl = document.getElementById("issuer-etf-holdings");
  const topHoldings = etfData.top_holdings || [];
  if (holdingsEl) {
    if (!topHoldings.length) {
      holdingsEl.innerHTML = `<div class="empty-state">${escapeHtml(etfData.holdings_scope_note || "No Top 10 holdings available.")}</div>`;
    } else {
      holdingsEl.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Ticker</th><th>Holding Name</th><th class="num">Weight</th></tr></thead>
            <tbody>
              ${topHoldings.map((h) => `
                <tr>
                  <td><a class="mono" href="/web/pages/issuer.html?symbol=${encodeURIComponent(h.symbol)}"><strong>${escapeHtml(h.symbol)}</strong></a></td>
                  <td>${escapeHtml(h.name || "—")}</td>
                  <td class="num">${h.holding_percent != null ? fmtUnsignedPct(h.holding_percent, true) : "—"}</td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
        <div class="card-meta" style="margin-top:8px;">${escapeHtml(etfData.holdings_scope_note || "")}</div>
      `;
    }
  }

  const sectorChartEl = document.getElementById("issuer-etf-sector-chart");
  const sectorMap = etfData.sector_weightings || {};
  const sectorItems = Object.entries(sectorMap)
    .filter(([, w]) => w != null && Number(w) > 0)
    .map(([label, w]) => ({
      label: label.replaceAll("_", " "),
      pct: Number(w) <= 1 ? Number(w) * 100 : Number(w),
    }))
    .sort((a, b) => b.pct - a.pct);
  if (sectorChartEl) {
    renderAllocationChart(sectorChartEl, sectorItems, "No sector weightings available");
  }

  const opsEl = document.getElementById("issuer-etf-ops");
  const ops = etfData.fund_operations || {};
  const ov = etfData.fund_overview || {};
  const turnover = pickFundOpValue(ops, "Annual Holdings Turnover", currentSymbol);
  if (opsEl) {
    opsEl.innerHTML = kvRows([
      ["Category", ov.categoryName || fund.category || fund.sector || "—"],
      ["Fund Family", ov.family || fund.fund_family || "—"],
      ["NAV (USD)", fmtUsd(fund.nav_price)],
      ["Expense Ratio", resolveExpenseRatioDisplay(fund, etfData, currentSymbol)],
      ["Holdings Turnover", turnover != null ? fmtUnsignedPct(turnover, true) : "—"],
      ["YTD Return", fund.ytd_return != null ? fmtPct(fund.ytd_return, false) : "—"],
      ["3Y Avg Return", fund.three_year_avg_return != null ? fmtPct(fund.three_year_avg_return, true) : "—"],
      ["5Y Avg Return", fund.five_year_avg_return != null ? fmtPct(fund.five_year_avg_return, true) : "—"],
    ]);
  }

  const divEl = document.getElementById("issuer-etf-dividends");
  renderDividendsBlock(divEl, extRes?.dividends_splits);
}

function renderDividendsBlock(targetEl, divData) {
  if (!targetEl) return;
  const divs = divData?.dividends || [];
  if (!divs.length) {
    targetEl.innerHTML = `<div class="empty-state">No recent dividends recorded.</div>`;
    return;
  }
  targetEl.innerHTML = `
    <div class="card-meta" style="margin-bottom:8px;">TTM Dividend / Share: <strong class="mono">${fmtUsd(divData.ttm_dividend_per_share, 4)}</strong> · Total events: ${divData.dividend_count ?? divs.length}</div>
    <div class="table-wrap">
      <table class="data-table">
        <thead><tr><th>Ex-Date</th><th class="num">Amount (USD)</th></tr></thead>
        <tbody>
          ${divs.slice(0, 8).map((d) => `
            <tr><td class="mono">${fmtDate(d.date)}</td><td class="num">${fmtUsd(d.amount, 4)}</td></tr>
          `).join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderEquitySection(extRes) {
  const eqSec = document.getElementById("issuer-equity-section");
  if (eqSec) eqSec.style.display = "block";

  const finEl = document.getElementById("issuer-financials");
  const fin = extRes?.financials || {};
  const incA = fin.income_annual || {};
  const balA = fin.balance_annual || {};
  const cfA = fin.cashflow_annual || {};
  const periods = (incA.periods || balA.periods || cfA.periods || []).slice(0, 3);

  const pickVal = (stmt, keys, period) => {
    const rows = stmt?.rows || {};
    for (const k of keys) {
      if (rows[k] && rows[k][period] != null) return rows[k][period];
    }
    return null;
  };

  if (finEl) {
    if (!periods.length) {
      finEl.innerHTML = `<div class="empty-state">Financial statements unavailable.</div>`;
    } else {
      const metricDefs = [
        ["Total Revenue", incA, ["Total Revenue", "Operating Revenue"]],
        ["Gross Profit", incA, ["Gross Profit"]],
        ["Operating Income", incA, ["Operating Income"]],
        ["Net Income", incA, ["Net Income", "Net Income Common Stockholders"]],
        ["Operating Cash Flow", cfA, ["Operating Cash Flow"]],
        ["Free Cash Flow", cfA, ["Free Cash Flow"]],
        ["Total Assets", balA, ["Total Assets"]],
        ["Total Debt", balA, ["Total Debt", "Long Term Debt"]],
      ];
      finEl.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead>
              <tr>
                <th>Metric (Annual)</th>
                ${periods.map((p) => `<th class="num">${escapeHtml(p)}</th>`).join("")}
              </tr>
            </thead>
            <tbody>
              ${metricDefs.map(([label, stmt, keys]) => `
                <tr>
                  <td class="muted">${escapeHtml(label)}</td>
                  ${periods.map((p) => `<td class="num">${fmtCompactUsd(pickVal(stmt, keys, p))}</td>`).join("")}
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `;
    }
  }

  const earnDivEl = document.getElementById("issuer-earnings-dividends");
  if (earnDivEl) {
    const ea = extRes?.earnings_analysts || {};
    const pt = ea.analyst_price_targets || {};
    const ed = ea.earnings_dates || [];
    const divData = extRes?.dividends_splits || {};

    const pairs = [
      ["Analyst Target Mean", fmtUsd(pt.mean)],
      ["Analyst Target Low / High", `${fmtUsd(pt.low)} / ${fmtUsd(pt.high)}`],
      ["TTM Dividend / Share", fmtUsd(divData.ttm_dividend_per_share, 4)],
    ];
    const recentEd = ed.slice(0, 4).map((e) => `
      <tr>
        <td class="mono">${fmtDate(e.date)}</td>
        <td class="num">${e.eps_estimate != null ? fmtUsd(e.eps_estimate) : "—"}</td>
        <td class="num">${e.reported_eps != null ? fmtUsd(e.reported_eps) : "—"}</td>
        <td class="num ${pnlClass(e.surprise_pct)}">${e.surprise_pct != null ? fmtPct(e.surprise_pct, false) : "—"}</td>
      </tr>
    `).join("");

    earnDivEl.innerHTML = `
      ${kvRows(pairs)}
      ${recentEd ? `
        <h3 class="card-subtitle-h3">Recent / Upcoming Earnings</h3>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Date</th><th class="num">EPS Est</th><th class="num">Reported</th><th class="num">Surprise</th></tr></thead>
            <tbody>${recentEd}</tbody>
          </table>
        </div>` : ""}
    `;
  }

  const secCikEl = document.getElementById("issuer-sec-cik");
  const secListEl = document.getElementById("issuer-sec-filings");
  const sec = extRes?.sec_filings || {};
  if (secCikEl) {
    secCikEl.textContent = sec.cik ? `CIK ${sec.cik}` : "SEC EDGAR";
  }
  if (secListEl) {
    const filings = sec.filings || [];
    if (!filings.length) {
      secListEl.innerHTML = `<div class="empty-state">No recent SEC EDGAR filings available (or SEC network unreachable).</div>`;
    } else {
      secListEl.innerHTML = `
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Form</th><th>Filed</th><th>Report Date</th><th>Description / Items</th><th class="num">Document</th></tr></thead>
            <tbody>
              ${filings.slice(0, 12).map((f) => `
                <tr>
                  <td><span class="badge ${f.form === "10-K" ? "badge-info" : f.form === "10-Q" ? "badge-pos" : "badge-neutral"}">${escapeHtml(f.form)}</span></td>
                  <td class="mono">${fmtDate(f.filing_date)}</td>
                  <td class="mono">${fmtDate(f.report_date)}</td>
                  <td>${escapeHtml(f.description || f.primary_document || "—")}${f.items ? ` <span class="card-meta">(${escapeHtml(f.items)})</span>` : ""}</td>
                  <td class="num"><a class="btn btn-sm p-button p-button-glass" href="${escapeHtml(f.filing_url)}" target="_blank" rel="noopener">SEC Filing</a></td>
                </tr>
              `).join("")}
            </tbody>
          </table>
        </div>
      `;
    }
  }
}

function renderNewsSection(extRes) {
  const sentEl = document.getElementById("issuer-news-sentiment");
  const listEl = document.getElementById("issuer-news-list");
  const news = extRes?.news || {};
  const sum = news.summary || {};
  const items = news.items || [];

  if (sentEl) {
    const lbl = String(sum.overall_label || "neutral");
    const cls = lbl === "bullish" ? "badge-pos" : lbl === "bearish" ? "badge-neg" : "badge-neutral";
    sentEl.className = `badge ${cls}`;
    sentEl.textContent = sum.count ? `${lbl.toUpperCase()} (${sum.avg_score ?? 0})` : "No headlines";
  }

  if (!listEl) return;
  if (!items.length) {
    listEl.innerHTML = `<div class="empty-state">No recent Yahoo Finance news items found for ${escapeHtml(currentSymbol)}.</div>`;
    return;
  }

  listEl.innerHTML = items.map((item) => {
    const s = item.sentiment || {};
    const lbl = s.label || "neutral";
    const cls = lbl === "bullish" ? "badge-pos" : lbl === "bearish" ? "badge-neg" : "badge-neutral";
    return `
      <div class="citation-item" style="margin-bottom:8px;">
        <div class="item-head-row">
          ${item.link ? `<a href="${escapeHtml(item.link)}" target="_blank" rel="noopener"><strong>${escapeHtml(item.title)}</strong></a>` : `<strong>${escapeHtml(item.title)}</strong>`}
          <span class="badge ${cls}">${escapeHtml(lbl)}</span>
        </div>
        <div class="card-meta">${escapeHtml(item.publisher || "Yahoo Finance")} · ${fmtDate(item.published_at)} · Score: ${s.score ?? 0}</div>
      </div>
    `;
  }).join("");
}

async function loadIssuer(symbol, period) {
  currentSymbol = symbol.toUpperCase();
  currentPeriod = ALLOWED_PERIODS.includes(String(period).toLowerCase())
    ? String(period).toLowerCase()
    : "1y";
  syncTabSelection(periodTabs, "data-period", currentPeriod);
  document.getElementById("issuer-heading").textContent = `${currentSymbol}`;
  const bannerSymbol = document.getElementById("banner-symbol");
  if (bannerSymbol) bannerSymbol.textContent = currentSymbol;

  const nextUrl = `${window.location.pathname}?symbol=${encodeURIComponent(currentSymbol)}&period=${encodeURIComponent(currentPeriod)}`;
  window.history.replaceState({}, "", nextUrl);

  const kpiEl = document.getElementById("issuer-kpis");
  const fundEl = document.getElementById("issuer-fundamentals");
  const techEl = document.getElementById("issuer-technicals");
  const riskEl = document.getElementById("issuer-risk");
  const etfSec = document.getElementById("issuer-etf-section");
  const eqSec = document.getElementById("issuer-equity-section");
  if (etfSec) etfSec.style.display = "none";
  if (eqSec) eqSec.style.display = "none";

  const reqId = ++issuerRequestId;
  const extPromise = readApi.issuerExtended(currentSymbol).catch(() => null);

  try {
    const [candleRes, issuerRes] = await Promise.all([
      readApi.candles(currentSymbol, currentPeriod),
      readApi.issuer(currentSymbol).catch(() => null),
    ]);
    if (reqId !== issuerRequestId) return;

    cachedCandlePayload = candleRes;
    drawCharts();

    const quote = issuerRes?.quote || {};
    const fund = issuerRes?.fundamentals || issuerRes?.profile || {};
    const techRaw = issuerRes?.technical_summary || candleRes?.technical_summary || {};
    const tech = { ...techRaw, ...(techRaw.latest || {}) };
    const risk = issuerRes?.risk || issuerRes?.risk_metrics || {};
    const quoteType = String(
      issuerRes?.quote_type || fund.quote_type || (issuerRes?.etf_fund_data?.is_etf ? "ETF" : "EQUITY")
    ).toUpperCase();
    const isEtf = quoteType === "ETF" || quoteType === "MUTUALFUND";
    const isIndex = quoteType === "INDEX" || currentSymbol.startsWith("^");

    const bars = candleRes?.bars || candleRes?.candles || [];
    const lastBar = bars[bars.length - 1] || {};
    const price = quote.price ?? quote.last_price ?? lastBar.close;
    const chg = quote.change_pct ?? quote.day_change_pct;
    const asOfRaw = issuerRes?.as_of_date || lastBar.date;
    const asOfLabel = asOfRaw ? fmtDate(asOfRaw) : "latest";

    document.getElementById("issuer-provenance").textContent =
      `Source: ${issuerRes?.source || candleRes?.source || "Yahoo Finance"} · ${quoteType} · As of ${asOfLabel}`;

    const fundCardTitle = document.getElementById("issuer-fund-card-title");
    if (fundCardTitle) {
      fundCardTitle.textContent = isEtf ? "ETF Summary" : "Fundamentals Snapshot";
    }

    const etfData = issuerRes?.etf_fund_data || {};
    const ov = etfData.fund_overview || {};

    kpiEl.innerHTML = `
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">${escapeHtml(currentSymbol)} Price</div>
        <div class="kpi-value">${fmtUsd(price)}</div>
        <div class="kpi-sub ${pnlClass(chg)}">${chg != null ? fmtPct(chg, false) : "USD"}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">${isEtf ? "Net Assets (AUM)" : "Market Cap"}</div>
        <div class="kpi-value">${fmtCompactUsd(fund.market_cap ?? fund.total_assets ?? quote.market_cap)}</div>
        <div class="kpi-sub">${escapeHtml(fund.sector || fund.category || ov.categoryName || quoteType)}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">${isEtf ? "Expense Ratio" : "P/E Ratio"}</div>
        <div class="kpi-value">${isEtf ? resolveExpenseRatioDisplay(fund, etfData, currentSymbol) : (fund.trailing_pe != null ? fmtNum(fund.trailing_pe) : (fund.pe_ratio != null ? fmtNum(fund.pe_ratio) : "—"))}</div>
        <div class="kpi-sub">${isEtf ? `Yield: ${resolveDividendYieldDisplay(fund)}` : `Fwd P/E: ${fund.forward_pe != null ? fmtNum(fund.forward_pe) : "—"}`}</div>
      </div>
      <div class="kpi-tile p-glass-md">
        <div class="kpi-label">Technical Signal</div>
        <div class="kpi-value">${escapeHtml(tech.signal || tech.overall_signal || "Neutral")}</div>
        <div class="kpi-sub">RSI(14): ${tech.rsi_14 != null ? fmtNum(tech.rsi_14, 1) : "—"}</div>
      </div>
    `;

    const rsiVal = tech.rsi_14;
    const rsiBadge = document.getElementById("rsi-badge");
    if (rsiVal != null) {
      rsiBadge.textContent = `RSI ${Number(rsiVal).toFixed(1)}`;
      rsiBadge.className = `badge ${rsiVal >= 70 ? "badge-neg" : rsiVal <= 30 ? "badge-pos" : "badge-neutral"}`;
    }

    const macdHist = tech.macd_hist;
    const macdBadge = document.getElementById("macd-badge");
    if (macdHist != null) {
      macdBadge.textContent = macdHist >= 0 ? "Bullish Hist" : "Bearish Hist";
      macdBadge.className = `badge ${macdHist >= 0 ? "badge-pos" : "badge-neg"}`;
    }

    const roeVal = fund.roe ?? fund.return_on_equity;
    const profitMarginVal = fund.profit_margin ?? fund.profit_margins;

    if (isEtf) {
      fundEl.innerHTML = kvRows([
        ["Fund Name", fund.long_name || fund.name || currentSymbol],
        ["Category / Family", [fund.category || ov.categoryName || fund.sector, fund.fund_family || ov.family].filter(Boolean).join(" · ") || "—"],
        ["Total Assets (AUM)", fmtCompactUsd(fund.total_assets ?? fund.market_cap)],
        ["NAV (USD)", fmtUsd(fund.nav_price)],
        ["P/E Ratio", fund.pe_ratio != null ? fmtNum(fund.pe_ratio) : "—"],
        ["Expense Ratio", resolveExpenseRatioDisplay(fund, etfData, currentSymbol)],
        ["Dividend Yield", resolveDividendYieldDisplay(fund)],
        ["3Y Beta", fund.beta_3y != null ? fmtNum(fund.beta_3y) : "—"],
      ]);
    } else {
      fundEl.innerHTML = kvRows([
        ["Company / Fund", fund.long_name || fund.name || currentSymbol],
        ["Sector / Industry", [fund.sector, fund.industry].filter(Boolean).join(" · ") || "—"],
        ["Revenue (TTM)", fmtCompactUsd(fund.total_revenue ?? fund.revenue)],
        ["Free Cash Flow", fmtCompactUsd(fund.free_cash_flow)],
        ["ROE", roeVal != null ? fmtPct(roeVal, true) : "—"],
        ["Profit Margin", profitMarginVal != null ? fmtPct(profitMarginVal, true) : "—"],
        ["Debt / Equity", fund.debt_to_equity != null ? fmtNum(fund.debt_to_equity) : "—"],
        ["Dividend Yield", resolveDividendYieldDisplay(fund)],
      ]);
    }

    const crossingsText = Array.isArray(tech.crossings)
      ? (tech.crossings.length ? tech.crossings.join(", ") : "None")
      : (tech.crossings && typeof tech.crossings === "object"
          ? Object.entries(tech.crossings).filter(([, v]) => Boolean(v)).map(([k]) => k).join(", ") || "None"
          : "None");

    techEl.innerHTML = kvRows([
      ["Overall Vote", tech.signal || "—"],
      ["MA Vote [-1..1]", tech.ma_vote != null ? fmtNum(tech.ma_vote) : "—"],
      ["Oscillator Vote [-1..1]", (tech.oscillator_vote ?? tech.osc_vote) != null ? fmtNum(tech.oscillator_vote ?? tech.osc_vote) : "—"],
      ["SMA 20", fmtUsd(tech.sma_20)],
      ["SMA 50", fmtUsd(tech.sma_50)],
      ["SMA 200", fmtUsd(tech.sma_200)],
      ["ATR (14)", fmtUsd(tech.atr_14)],
      ["Crossings", crossingsText],
    ]);

    riskEl.innerHTML = kvRows([
      ["Annualised Return", risk.annualised_return != null ? fmtPct(risk.annualised_return, true) : "—"],
      ["Annualised Vol", risk.annualised_volatility != null ? fmtPct(risk.annualised_volatility, true) : "—"],
      ["Sharpe Ratio", risk.sharpe_ratio != null ? fmtNum(risk.sharpe_ratio) : "—"],
      ["Sortino Ratio", risk.sortino_ratio != null ? fmtNum(risk.sortino_ratio) : "—"],
      ["Max Drawdown", risk.max_drawdown != null ? fmtPct(risk.max_drawdown, true) : "—"],
      ["95% Daily VaR", risk.var_95 != null ? fmtPct(risk.var_95, true) : "—"],
      ["95% Daily CVaR", risk.cvar_95 != null ? fmtPct(risk.cvar_95, true) : "—"],
      ["Beta (vs SPY)", risk.beta != null ? fmtNum(risk.beta) : "—"],
    ]);

    const extRes = await extPromise;
    if (reqId !== issuerRequestId) return;

    if (isEtf) {
      renderEtfSection(issuerRes, extRes);
    } else if (!isIndex) {
      renderEquitySection(extRes);
    }
    renderNewsSection(extRes);
  } catch (err) {
    if (reqId !== issuerRequestId) return;
    kpiEl.innerHTML = `<div class="alert alert-error">Failed to load ${escapeHtml(currentSymbol)}: ${escapeHtml(err.message)}</div>`;
  }
}

searchForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const sym = symbolInput.value.trim().toUpperCase();
  if (!sym) return;
  loadIssuer(sym, currentPeriod);
});

if (chartTypeTabs) {
  chartTypeTabs.querySelectorAll("[data-chart-type]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextType = btn.dataset.chartType;
      if (!nextType || nextType === currentChartType) return;
      currentChartType = nextType;
      syncTabSelection(chartTypeTabs, "data-chart-type", nextType);
      drawCharts();
    });
  });
}

if (periodTabs) {
  periodTabs.querySelectorAll("[data-period]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const nextPeriod = btn.dataset.period;
      if (!nextPeriod || nextPeriod === currentPeriod) return;
      syncTabSelection(periodTabs, "data-period", nextPeriod);
      loadIssuer(currentSymbol, nextPeriod);
    });
  });
}

toggleSma.addEventListener("change", drawCharts);
toggleBb.addEventListener("change", drawCharts);

loadIssuer(currentSymbol, currentPeriod);
