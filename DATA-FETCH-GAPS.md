# MyStockApp — Data-Fetching Gaps & Bug Report

> **Date:** `2026-12-02`
> **Status:** `ALL #1–#9 VERIFIED FIXED + FOLLOW-UP REGRESSIONS RESOLVED`
> **Verification Scope:** Live end-to-end testing on `AAPL` (US Equity) and `SCHD` (US Dividend ETF) plus a Macro/Fed/News/Geopolitics/Thesis/Sentiment workflow audit across the Web Read API (`api/routes/read/router.py`), Agent CLI/Dispatcher (`agent/tools/cli.py`, `agent/tools/dispatcher.py`), `DataHub` (`agent/data_service/data_hub.py`), `YahooClient` (`agent/data_service/yahoo_client.py`), `FredClient` (`agent/data_service/fred_client.py`), `validators.py`, `reporter.py`, `web/js/pages/issuer.js`, and installed `.agents/skills/`.
> **Architecture & Policy Compliance:** Yahoo Finance + approved `P1+` FRED & SEC EDGAR (`D4`), visualisation-only Web UI, server-side agent boundary (`/api/agent-tools/*` rejects browser origins with `403`), hard ledger isolation (`paper_dca.db` vs `real_portfolio.db` vs `theses.db`), and zero in-app LLM API calls (`D5`).

---

## 1. Bug / Gap #1 — Field-Name Mismatch in Web Issuer UI (`web/js/pages/issuer.js`)

- **Severity:** High (silent `—` display for valid backend fundamental metrics)
- **Affected Files:**
  - `web/js/pages/issuer.js` (lines 231–232)
  - `agent/data_service/yahoo_client.py` (lines 415–416, `fetch_fundamentals`)
- **Root Cause:**
  `YahooClient.fetch_fundamentals()` normalizes Yahoo Finance keys to `roe` and `profit_margin` when serving `GET /api/read/issuer/{symbol}`. However, `web/js/pages/issuer.js` reads `fund.return_on_equity` and `fund.profit_margins`:
  - `web/js/pages/issuer.js:231` → `fund.return_on_equity != null ? fmtPct(fund.return_on_equity, true) : "—"`
  - `web/js/pages/issuer.js:232` → `fund.profit_margins != null ? fmtPct(fund.profit_margins, true) : "—"`
- **Observed Impact (`AAPL`, as of `2026-12-01`):**
  `GET /api/read/issuer/AAPL` returns `roe: 1.42257` (`142.26%`) and `profit_margin: 0.27604` (`27.60%`), yet the Web Issuer Fundamentals table displays `—` for both **ROE** and **Profit Margin**.
- **Proposed Fix:**
  Update `web/js/pages/issuer.js` to accept the canonical backend keys first with legacy fallbacks (`fund.roe ?? fund.return_on_equity` and `fund.profit_margin ?? fund.profit_margins`), and add a regression check verifying key parity between `fetch_fundamentals()` and `issuer.js`.

---

## 2. Bug / Gap #2 — Missing `fundamentals` and `issuer` Tools in Agent CLI Dispatcher (`agent/tools/dispatcher.py`)

- **Severity:** Medium (inconsistent agent ergonomics; requires workarounds)
- **Affected Files:**
  - `agent/tools/dispatcher.py` (lines 55–346, `dispatch_tool`)
  - `agent/tools/cli.py`
- **Root Cause:**
  `python -m agent.tools.cli` currently registers `quote`, `ohlcv`, `indicators`, `calc`, `valuation`, `risk`, `screener`, `research_report`, `backtest`, `paper_dca_*`, `real_portfolio_*`, `ml_*`, `list_skills`, and `list_specialists`. It does **not** expose direct `fundamentals` or composite `issuer` (quote + fundamentals + technical summary + risk vs `SPY`) tools.
- **Observed Impact:**
  When an AI agent runs via the headless CLI (`python -m agent.tools.cli <tool> --json '{...}'`), it cannot fetch fundamental metrics or a full issuer snapshot in a single call. Instead, it must either:
  1. Invoke Python directly (`DataHub().get_fundamentals_snapshot(symbol)`),
  2. Call HTTP `POST /api/agent-tools/data/fetch` (`{"symbol": ..., "kind": "fundamentals"}`) with `X-Agent-Secret`, or
  3. Trigger `research_report`, which writes `.md` / `.pdf` artifacts and registry records even for simple read-only lookups.
- **Proposed Fix:**
  Register `fundamentals`, `issuer`, and (once added) `etf_holdings` / `fund_data` in `agent/tools/dispatcher.py` so `python -m agent.tools.cli` maintains full parity with `DataHub` and `GET /api/read/issuer/{symbol}`.

---

## 3. Bug / Gap #3 — Narrow Yahoo Finance Data Coverage & Missing ETF Holdings / Fund Metadata

- **Severity:** High (blocks complete stock & ETF analysis through MyStockApp APIs/UI)
- **Affected Files:**
  - `agent/data_service/yahoo_client.py` (lines 380–430, `fetch_fundamentals`)
  - `agent/data_service/data_hub.py`
  - `api/routes/read/router.py` (lines 352–439, `get_issuer`)
  - `api/routes/agent_tools/router.py` (lines 81–123, `fetch_market_data`)
  - `web/js/pages/issuer.js` / `web/pages/issuer.html`
- **Root Cause:**
  `YahooClient` only fetches `quote`, daily `OHLCV`, `market_cap`, and 22 equity-centric fields from `yf.Ticker.info`. Richer market datasets already available in `yfinance` (free, D4-compliant) are not extracted, cached, or exposed by `DataHub`, the API, or the Web UI.

### 3A. Equity Datasets Missing from MyStockApp (Available in `yfinance`)
- **Financial Statements:** Annual and quarterly Income Statement, Balance Sheet, and Cash Flow Statement.
- **Earnings:** Historical & upcoming earnings dates, EPS estimates vs actuals/surprises.
- **Corporate Actions:** Historical dividends and stock splits.
- **Analyst & Ownership:** Analyst price targets, recommendations, and institutional / major holders.
- **Ticker News:** Recent Yahoo Finance news headlines per symbol.

### 3B. ETF & Holdings Gap (Verified Live on `SCHD`, as of `2026-12-01`)
- **What MyStockApp Currently Returns (`/api/read/issuer/SCHD`):**
  - `quote`: `$35.33` (`+2.73%`), volume `29,291,682`, `SCHD` 5Y Parquet (`1,253` bars from `2021-12-02` to `2026-12-01`), technical summary (`signal: "buy"`), and risk vs `SPY` (`sharpe: 2.09`, `beta: 0.25`).
  - `fundamentals`: Only `market_cap` (`$121.09B` from `totalAssets`), `pe_ratio` (`19.00`), `dividend_yield` (`2.95%`), and `sector` (`Large Value`). All other equity-centric fields (`forward_pe`, `pb_ratio`, `roe`, `profit_margin`, `beta`, `free_cash_flow`, `revenue`, `shares_outstanding`) are `null`.
  - **Zero ETF holdings or fund operations metadata** are returned by `DataHub` or `/api/read/issuer/SCHD`.
- **What `yfinance` Already Provides Directly for `SCHD` (`2026-12-01`):**
  - `yf.Ticker("SCHD").funds_data`:
    - `top_holdings`: Top 10 equity holdings (`TXN`, `COP`, `CVX`, `PG`, `KO`, `AMGN`, `HD`, `UNH`, `MRK`, `PEP`; combined weight `41.27%`).
    - `sector_weightings`: Allocation across 11 sectors (`consumer_defensive`, `healthcare`, `energy`, `technology`, etc.).
    - `asset_classes`: Stock (`99.89%`) vs Cash (`0.10%`).
    - `fund_operations`: `Annual Report Expense Ratio` (`0.06%`), `Annual Holdings Turnover` (`40.00%`), `Total Net Assets`.
    - `fund_overview` & `equity_holdings`: Category (`Large Value`), family (`Schwab ETFs`), legal type (`Exchange Traded Fund`), portfolio multiples (`Price/Earnings`, `Price/Book`, `Price/Sales`, `Price/Cashflow`).
  - `yf.Ticker("SCHD").info` & `.dividends`:
    - `navPrice` (`$35.43`), `netExpenseRatio` (`0.06`), `beta3Year` (`0.49`), `threeYearAverageReturn` (`17.92%`), `fiveYearAverageReturn` (`10.86%`), `ytdReturn` (`33.56%`), and full quarterly dividend history (`$1.0550/share` over the last 4 payouts).
- **Important Upstream Provider Constraint (`yfinance` / Yahoo Finance):**
  Yahoo Finance `funds_data.top_holdings` returns **only the Top 10 holdings** of an ETF — not the full ~100 constituent list of `SCHD`. Obtaining every constituent beyond the Top 10 requires an issuer-level CSV/holdings feed outside the current D4 Yahoo-only decision.

- **Proposed Fix:**
  1. Add `fetch_etf_fund_data()`, `fetch_dividends()`, `fetch_financials()`, `fetch_earnings()`, and `fetch_news()` to `agent/data_service/yahoo_client.py` with daily TTL caching + LKG fallback in `DataHub`.
  2. Expose these fields via `/api/read/issuer/{symbol}` (or dedicated `/api/read/...` endpoints) and `agent/tools/dispatcher.py` (`fundamentals`, `issuer`, `etf_holdings`, `financials`, `dividends`).
  3. Update `web/pages/issuer.html` and `web/js/pages/issuer.js` to detect ETFs (`quoteType === "ETF"`) and render ETF Operations (Expense Ratio, NAV, Turnover), Top 10 Holdings, Sector Weightings, and Dividend History instead of empty equity-only rows.

---

## 4. Bug / Gap #4 (CRITICAL) — Wrong `previous_close` & Daily `change_pct` in `YahooClient.fetch_quote()`

- **Severity:** Critical (incorrect daily price change magnitude and sign shown across Web UI & APIs)
- **Affected Files:**
  - `agent/data_service/yahoo_client.py` (lines 312, 325, `fetch_quote`)
- **Root Cause:**
  `YahooClient.fetch_quote()` calls `_fetch_chart_v8_json(sym, period="5d")` (line 312) and then resolves `prev_close` via:
  `meta.get("chartPreviousClose") or meta.get("previousClose") or (closes[-2] if len(closes) >= 2 else price)` (line 325).
  In Yahoo Finance's v8 chart API, `chartPreviousClose` is the closing price **prior to the start of the 5-day chart window**, NOT the prior trading session's close.
- **Observed Impact (`AAPL`, as of `2026-12-01`):**
  - Actual prior trading session close (`2026-11-30` in `data/parquet/AAPL.parquet`) is `$354.00`, and `2026-12-01` close is `$351.19` — an actual daily drop of `-$2.81` (`-0.79%`, independently confirmed by `.agents/skills/trader-news/news.py`, which queries `range="1d"`).
  - Because `chartPreviousClose` (`$349.08`, from 5 sessions earlier) was prioritized over `closes[-2]` (`$354.00`), `YahooClient.fetch_quote()` reported `previous_close: 349.08`, `change: +2.11`, and `change_pct: +0.6044%` — displaying both the **wrong magnitude and the wrong direction (positive/green instead of negative/red)** on Dashboard, Watchlists, Quotes API, and the Issuer page. The same distortion affects `SCHD` and other tickers.
- **Proposed Fix:**
  Prioritize `closes[-2]` (when `len(closes) >= 2` from the daily bar series) or `meta.get("regularMarketPreviousClose")` / `meta.get("previousClose")` — or request `range="1d"` — instead of `chartPreviousClose` on a `5d` query. Add a unit test asserting `previous_close == closes[-2]` when `chartPreviousClose` differs from the prior session close.

---

## 5. Bug / Gap #5 — US Treasury Yield Indices Blocked & Hardcoded `risk_free_rate`

- **Severity:** High (blocks free Yahoo Finance yield-curve / Fed-rate proxy ingestion)
- **Affected Files:**
  - `agent/data_service/validators.py` (line 8, `ALLOWED_US_INDICES`)
  - `config/settings.py` (line 33, `risk_free_rate`)
- **Root Cause:**
  1. `ALLOWED_US_INDICES` only permits `{"^VIX", "^GSPC", "^DJI", "^IXIC"}`.
  2. `Settings.risk_free_rate` hardcodes `0.04` instead of optionally reading or validating against current Treasury yields.
- **Observed Impact (`2026-12-01` live verification):**
  - Free Yahoo Finance US Treasury yield indices are rejected by `validate_us_ticker(..., allow_index=True)` with `Index symbol not allowed`:
    - `^IRX` (13-week T-Bill, `4.207%` on `2026-12-01`) → `BLOCKED`
    - `^FVX` (5-Year Treasury Yield, `4.887%` on `2026-12-01`) → `BLOCKED`
    - `^TNX` (10-Year Treasury Yield, `5.054%` on `2026-12-01`) → `BLOCKED`
    - `^TYX` (30-Year Treasury Yield, `5.415%` on `2026-12-01`) → `BLOCKED`
  - Commodity futures (`CL=F`, `GC=F`) and `DX-Y.NYB` are also blocked; macro tracking in core app is limited to proxy ETFs (`TLT`, `SHY`, `IEF`, `HYG`, `LQD`, `UUP`, `USO`, `GLD`).
- **Proposed Fix:**
  Add `^IRX`, `^FVX`, `^TNX`, and `^TYX` to `ALLOWED_US_INDICES` strictly as read-only macro reference series (blocked from `paper_dca` and `real_portfolio` tradable ledgers), and expose a deterministic Treasury yield-curve spread (`10Y - 3M`) helper in `DataHub` / `agent/indicators/regime.py`.

---

## 6. Bug / Gap #6 — Broken Topic Routing & Static Template in `create_research_report()`

- **Severity:** High (prevents storing non-ticker Fed/macro/geopolitics/sentiment reports cleanly)
- **Affected Files:**
  - `agent/research/reporter.py` (lines 43–52 `_resolve_target_symbol`, lines 204–271 static Markdown template)
- **Root Cause:**
  `_resolve_target_symbol(symbol_or_topic)` assumes any string without spaces is a US equity ticker (`if " " in raw: return "SPY", False`), validates with `allow_index=False`, and forces every report through a fixed 6-section equity snapshot template regardless of the selected `skill`.
- **Observed Impact (live verification):**
  - `"Fed"` → misclassified as stock ticker `('FED', True)`
  - `"Inflation"` → raises `ValueError: Invalid US stock/ETF ticker format`
  - `"Geopolitics"` → raises `ValueError: Invalid US stock/ETF ticker format`
  - `"^VIX"` → raises `ValueError: Index symbol not allowed`
  - `"Fed rate cut impact"` → silently falls back to `SPY` and emits an equity snapshot template (`Price & Market Snapshot`, `Fundamentals Overview`, `Technical Indicators`) instead of macro/Fed/sentiment analysis.
- **Proposed Fix:**
  Add explicit `topic_mode` / optional `benchmark_symbol` parameters to `create_research_report()`, pass `allow_index=True` when resolving approved indices, and allow agent-supplied structured sections (macro, Fed/rates, geopolitics, news timeline, sentiment score, thesis triggers) to be persisted with citations in `data/artifacts/research/` and `run_registry.db`.

---

## 7. Bug / Gap #7 — Zero News, Geopolitics, Fed/Macro Calendar, or Sentiment Modules in Core App

- **Severity:** High (core application lacks native news, macro/Fed calendar, and sentiment pipelines)
- **Affected Files:**
  - `agent/`, `api/`, `web/js/`, `web/pages/` (repo-wide `grep` for `sentiment`, `geopolit`, `fomc`, `fed_rate`, `federal_reserve`, `inflation`, `cpi`, `news`, `treasury`, `yield_curve`, `headline` returned `NO_MATCHES`)
- **Root Cause & Observed Gaps:**
  - **Ticker News:** Even free D4-compliant Yahoo Finance news (`yf.Ticker("AAPL").news` verified returning 10 live items as of `2026-12-02`, plus Yahoo Finance RSS headlines) is not wired into `YahooClient`, `DataHub`, `api/routes/`, or `web/`.
  - **Fed Rates, Inflation & Economic Calendar:** Yahoo Finance does not provide official FOMC schedules, Fed Funds target rates, CPI/PCE, NFP, or GDP releases. Under `AGENTS.md` Rule D4, adding FRED, BLS, or SEC EDGAR requires an explicit `P1+` user decision.
  - **Geopolitics & Narrative Catalysts:** No ingestion or event-mapping pipeline exists in `agent/`; geopolitics must be gathered in the harness via `search_web` and mapped manually to US ETF proxies (`USO`, `GLD`, `TLT`, `SPY`, `^VIX`).
  - **Sentiment Analysis & Thesis Tracking:** There is no local NLP/lexicon sentiment scorer (nor structured sentiment fields) and no dedicated thesis lifecycle database (`IDEA -> ACTIVE -> CLOSED` with invalidation triggers) in `data/db/`. Free-text `thesis_notes` in `create_research_report()` are simply prefixed with `[opinion/estimate]`.
- **Proposed Fix:**
  1. Wire free D4 `yf.Ticker.news` (and/or Yahoo RSS) into `YahooClient` / `DataHub` / `/api/read/issuer/{symbol}` as a P1 task.
  2. Decide explicitly whether to approve **FRED** (`P1+` per D4) and **SEC EDGAR** for official Fed/CPI/NFP series and 8-K/10-Q/10-K filings.
  3. Add a structured sentiment & thesis-tracking schema (or integrate local deterministic lexicon/FinBERT scoring offline in Python, keeping D5 zero-LLM-API compliance).

---

## 8. Bug / Gap #8 — D4 Policy Conflict (`FMP_API_KEY`) in Installed Macro Skills

- **Severity:** Medium (installed macro skills fail without an unapproved third-party API key)
- **Affected Files:**
  - `.agents/skills/macro-regime-detector/SKILL.md` (lines 30–42)
  - `.agents/skills/economic-calendar-fetcher/SKILL.md` (lines 22–60)
- **Root Cause:**
  Both third-party skills installed under `.agents/skills/` require `FMP_API_KEY` (Financial Modeling Prep), which conflicts with `AGENTS.md` Rule D4 (Yahoo Finance only in v1; FMP is explicitly prohibited without a new user decision).
- **Proposed Fix:**
  Replace or wrap `macro-regime-detector` using Yahoo Finance (`DataHub`) ETFs and Treasury indices (`RSP/SPY`, `^TNX/^IRX` once enabled, `HYG/LQD`, `IWM/SPY`, `SPY/TLT`, `XLY/XLP`), and keep economic calendar fetching via official `search_web` (`FederalReserve.gov`, `BLS.gov`) until an official macro provider (`P1+`) is approved.

---

## 9. Bug / Gap #9 — Broken Script Paths & Disconnected Storage in Installed `.agents/skills/`

- **Severity:** Medium (skill playbooks reference non-existent relative paths and separate storage files)
- **Affected Files:**
  - `.agents/skills/macro-regime-detector/SKILL.md` (references `skills/macro-regime-detector/scripts/macro_regime_detector.py` — `exists=False`; actual path is `.agents/skills/...`)
  - `.agents/skills/economic-calendar-fetcher/SKILL.md` (references `skills/economic-calendar-fetcher/scripts/get_economic_calendar.py` — `exists=False`; actual path is `.agents/skills/...`)
  - `.agents/skills/trader-memory-core/SKILL.md` (references `skills/trader-memory-core/scripts/trader_memory_cli.py` — `exists=False`; actual path is `.agents/skills/...`)
  - `.agents/skills/thesis-tracker/SKILL.md` & `.agents/skills/news-pulse/SKILL.md` (reference `tools/financial_rigor.py` — `exists=False`, and write to `reports/{company}-thesis.md` instead of `data/artifacts/research/`)
  - `.agents/skills/trader-news/SKILL.md` (references `trader/watchlist.json` — `exists=False`; disconnected from MyStockApp's `data/db/watchlists.db`, though `uv run python .agents/skills/trader-news/news.py --tickers AAPL --no-sec --dry-run --json` works standalone — note that running without `--no-sec` skips SEC EDGAR unless `SEC_USER_AGENT` is configured)
- **Proposed Fix:**
  When integrating these skills into MyStockApp workflows, route watchlist lookups from `data/db/watchlists.db`, route financial checks to `agent/tools/cli.py`, and persist thesis/news outputs via `create_research_report()` into `data/artifacts/research/` and `data/db/run_registry.db`.

---

## 10. Summary & Verification Status (`#1–#9`)

| Priority | Gap / Bug | Primary Files | Status & Verification |
|---|---|---|---|
| **P0 (Critical)** | #4 Wrong `previous_close` & daily `change_pct` (`chartPreviousClose` vs `closes[-2]`) | `agent/data_service/yahoo_client.py` | **Fixed & Verified** — prioritizes prior session close `closes[-2]` |
| **P0 (Quick Fix)** | #1 `roe` / `profit_margin` key mismatch | `web/js/pages/issuer.js` | **Fixed & Verified** — reads `fund.roe` & `fund.profit_margin` with fallbacks |
| **P0 (Quick Fix)** | #2 Missing `fundamentals` / `issuer` CLI tools | `agent/tools/dispatcher.py` | **Fixed & Verified** — registered `fundamentals`, `issuer`, `etf_holdings`, `financials`, `earnings`, `news`, `sec_filings`, `macro`, `dcf`, `ratios`, `watchlist_list`, `real_portfolio_get` |
| **P0 / P1** | #5 Unblock US Treasury yields (`^IRX`, `^FVX`, `^TNX`, `^TYX`) | `agent/data_service/validators.py`, `config/settings.py` | **Fixed & Verified** — read-only macro references with `10Y-3M` spread helper |
| **P1** | #6 Topic mode & index support in `create_research_report()` | `agent/research/reporter.py` | **Fixed & Verified** — `topic_mode`, `benchmark_symbol`, `structured_sections` |
| **P1** | #3B ETF holdings, fund operations, sector weights & dividends | `yahoo_client.py`, `data_hub.py`, `read/router.py`, `issuer.js` | **Fixed & Verified** — adaptive ETF UI, Top 10 holdings, sector chart, ops & dividends |
| **P1** | #3A & #7 Equity financials, `yf.Ticker.news`, earnings & sentiment | `yahoo_client.py`, `data_hub.py`, `dispatcher.py`, `read/router.py` | **Fixed & Verified** — statements, earnings/analysts, news + offline lexicon sentiment |
| **P1+ (Decision)** | #7 & #8 Official macro/Fed data (FRED/SEC EDGAR) & `.agents/skills/` path alignment | `fred_client.py`, `sec_edgar_client.py`, `theses_repo.py`, `.agents/skills/` | **Fixed & Verified** — keyless FRED CSV + SEC EDGAR + isolated `theses.db` + aligned skills |

---

## 11. Post-Verification Regressions Resolved (`2026-12-02`)

Follow-up live inspection on `SCHD`, `AAPL`, FRED, and `.agents/skills/` identified and resolved five minor regressions:

1. **ETF `net_expense_ratio` Percentage-Unit Multiplication (`+6.00%` vs `0.06%`):**
   - **Cause:** Yahoo Finance `info["netExpenseRatio"]` is already returned in percentage points (`0.06` for `SCHD` = `0.06%`), whereas `web/js/pages/issuer.js` (`Math.abs(val) <= 0.25`) and `agent/research/reporter.py` (`_fmt_pct`) multiplied `0.06` by `100` (`+6.00%` / `6.00%`). Meanwhile, `annualReportExpenseRatio` fallback in `YahooClient.fetch_fundamentals()` was a decimal ratio (`0.0006`).
   - **Fix:** Standardized `YahooClient.fetch_fundamentals()` so `net_expense_ratio` (with `annualReportExpenseRatio * 100` fallback) and `dividend_yield` (with `trailingAnnualDividendYield * 100` fallback) are consistently in percentage units; updated `web/js/pages/issuer.js` (`resolveExpenseRatioDisplay`, `resolveDividendYieldDisplay`, `fmtUnsignedPct`, `ytd_return` non-ratio formatting) and `agent/research/reporter.py` so `SCHD` renders `0.06%` across KPI tiles, ETF Summary, Fund Operations, and research reports.
2. **Nested `fund_operations` Entries Displaying as `—`:**
   - **Cause:** `yfinance` `funds_data.fund_operations` is a two-column DataFrame (`{SYMBOL, "Category Average"}`), so `_df_kv_to_dict()` serialized nested dicts like `{"SCHD": 0.4, "Category Average": 0.5701}`, causing `Number(ops["Annual Holdings Turnover"])` in `issuer.js` to return `NaN` (`—`).
   - **Fix:** Added `pickFundOpValue(ops, key, symbol)` in `web/js/pages/issuer.js` to extract the ETF's own numeric value from either nested `{symbol: value, "Category Average": ...}` maps or flat scalars (handling both `Annual Holdings Turnover` and fallback `Annual Report Expense Ratio`), and filtered `<NA>` strings to `None` in `YahooClient._clean_json_value()`.
3. **Stale Cached Fundamentals Snapshots Lacking Newly Added ETF Fields:**
   - **Cause:** Pre-upgrade cached `fundamentals:{SYMBOL}` JSON entries (24h TTL) lacked `quote_type`, `nav_price`, `net_expense_ratio`, and `ytd_return`, causing ETF summary cards to display `—` until TTL expiry.
   - **Fix:** Added schema-completeness verification (`_FUNDAMENTALS_SCHEMA_KEYS`) in `DataHub.get_fundamentals_snapshot()` so legacy cached entries automatically refresh once while preserving last-known-good (`LKG`) fallback if upstream Yahoo Finance is unreachable.
4. **Skill CLI Tool Name & Parameter Mismatches (`.agents/skills/`):**
   - **Cause:** `.agents/skills/trader-news/SKILL.md` referenced `watchlist_list` and `real_portfolio_get`, and `.agents/skills/thesis-tracker/SKILL.md` referenced `dcf` and `ratios` (plus `ticker`/`thesis_text` aliases in `thesis_list`/`thesis_create`), which were not registered in `agent/tools/dispatcher.py`.
   - **Fix:** Registered `watchlist_list`, `real_portfolio_get` (isolated `real_portfolio.db`), `dcf` (explicit `base_fcf` or symbol fundamentals auto-lookup), and `ratios` (symbol ratios, `current` financial scores, or `target`+`peers` comps) in `agent/tools/dispatcher.py`; added `ticker`/`thesis_text` aliases to `thesis_create`/`thesis_list`; and updated `trader-news/SKILL.md` and `thesis-tracker/SKILL.md` to match exact CLI contracts and `D2`/`D4`/`D5` ledger-isolation rules.
5. **FRED `fredgraph.csv` Timeout Resilience & User-Agent Tarpit:**
   - **Cause:** `FredClient` previously sent `sec_user_agent` (`MyStockApp/1.0 (...)`) to `fred.stlouisfed.org`, which caused Akamai/FRED to tarpit connections into `ReadTimeout`, and downloaded full multi-decade CSV histories without date bounds.
   - **Fix:** Removed SEC-specific `User-Agent` from FRED requests, bounded `fredgraph.csv` queries via `cosd` (5-year lookback), tuned `httpx.Timeout` (`timeout=6.0`, `connect=3.0`) with polite concurrency (`max_workers <= 5`) and `TypeName: message` error formatting, and verified clean fallback (`count: 0`, `errors` populated, LKG/backoff preserved, zero crashes) when FRED is slow or unreachable.
