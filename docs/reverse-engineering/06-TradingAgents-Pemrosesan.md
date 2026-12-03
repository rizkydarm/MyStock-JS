# 06 — TradingAgents — Processing APIs & Functions

> **Status:** Planning document (read-only). Read from `~/workspace/MyStock/TradingAgents/` — `src/tools/catalog.ts`, `src/compute/` (`valuation.ts`, `risk.ts`, `indicators.ts`, `optimize.ts`, `portfolio.ts`, `correlation.ts`, `screen.ts`, `series.ts`, `expression.ts`), `src/tools/` (`valuation.ts`, `risk.ts`, `optimize.ts`, `indicators.ts`, `screen.ts`, `correlation.ts`, `calc.ts`, `portfolio.ts`), `src/data/tauric/client.ts`, `src/data/yahoo/provider.ts`, and the older profile `01-TradingAgents.md` (this document complements it, it does not repeat its summary).
> **Document language:** English. File names, paths, classes, functions, and technical terms are kept in their original language.
> **MyStockApp context:** personal, 1 user, US stocks + ETFs only, AI agent + web app model (web is visualisation only, no program execution; the agent does the processing), v1 = research + backtesting + paper trading (DCA simulation, $100/month virtual), no live trading.

## Summary

TradingAgents processing is almost entirely **local deterministic functions (b)**, not external APIs. The only external APIs are the **Tauric API** (requires `TAURIC_API_KEY`) and Yahoo Finance (no key, quote + daily history only). From Tauric, some `GET` endpoints return results that were **already processed on the server** (technicals, digest, thesis, research, analyst consensus) — not raw data.

The core pattern, and the one most worth imitating for MyStockApp: **separate data (GET) from compute (local, deterministic)**. The agent fetches data through data tools, then computes through compute tools; computed figures are labelled `computed`, not guessed by the LLM. There is no backtesting, no order execution, and no live trading in this repo.

## 1. Processing architecture map

```text
Data (GET, external)
  Tauric API  ──► src/data/tauric/client.ts (TauricClient, typed from openapi.json)
  Yahoo       ──► src/data/yahoo/provider.ts (yahoo-finance2: quote + chart)
  Polymarket  ──► src/data/polymarket/
        │
        ▼
Data tools (src/tools/catalog.ts — DATA_TOOLS, 19 tools)
  quote, price_history, statements, filings, filing_section, news, article,
  profile, estimates, comps, ownership, corporate_actions, technicals,
  macro_series, find_instrument, markets, tauric_view, screen, prediction_markets
        │
        ▼
Compute tools (src/tools/catalog.ts — computeTools(), 8 tools)  ◄── THIS IS THE CORE
  calc, correlation, returns_risk, beta, portfolio_risk,
  optimize_portfolio, indicators, dcf
        │
        ▼
Agent (src/engine/ + src/agents/) — main agent + 4 specialists,
calling data tools then compute tools, results cited with reference numbers
```

## 2. Processing API/function tables

Types: **(a)** external API called · **(b)** local function · **(c)** internal agent tool/endpoint.

### 2.1 Local compute tools — 8 tools (`src/tools/catalog.ts` → `computeTools()`)

| # | Agent tool | Core function (`src/compute/`) | Input | Output / what is computed |
|---|---|---|---|---|
| C1 | `calc` | `compute/expression.ts` — `evaluate()` | Arithmetic expression + named values (numbers/lists, or references to previous results) | Exact numbers: `+ - * / ^`, `abs sqrt ln log exp round min max sum mean stdev count first last pct_change`, `var median percentile skew kurt` |
| C2 | `correlation` | `compute/correlation.ts` — `correlate()` | 2+ series (returns or levels), shared dates | Pearson correlation matrix; needs ≥3 shared observations |
| C3 | `returns_risk` | `compute/risk.ts` — `riskOf()` | 1–10 price series (full `price_history`) + risk-free % | Returns 1 week–1 year, annualised return, volatility (+20 days), max drawdown + recovery date, 95% 1-day VaR (historical), expected shortfall, best/worst day, Sharpe, Sortino, Calmar. Minimum data: vol ≥20 returns, VaR ≥100, shortfall ≥250 |
| C4 | `beta` | `compute/risk.ts` — `relativeOf()` | Asset series + benchmark, shared dates, risk-free % | Beta (+standard error), alpha (Jensen), correlation, R², tracking error, information ratio, excess return per window. Needs ≥60 shared returns |
| C5 | `portfolio_risk` | `compute/portfolio.ts` — `portfolioRiskOf()` | Holdings + weights, optional benchmark | Portfolio risk (score out of 100, daily rebalance) via `riskOf()`; covariance/correlation matrix; variance share per holding; effective holdings (by weight & by risk) |
| C6 | `optimize_portfolio` | `compute/optimize.ts` — `optimizeOf()` | 2+ series, method, `max_weight`, risk-free %, `frontier_points` | Long-only weights: `min_variance`, `max_sharpe`, `risk_parity`; Ledoit-Wolf covariance; efficient frontier; return/vol/Sharpe + risk share per point. `max_sharpe` fails when no weight beats the risk-free rate |
| C7 | `indicators` | `compute/indicators.ts` — `indicatorsOf()` | Daily `price_history` + indicator list + `from` | SMA, EMA, RSI, MACD, Bollinger, ATR, ADX, Stochastic, ROC (TA-Lib conventions); per line: latest value, window facts (start/end/min/max/slope), crossings (SMA 50/200 golden/death cross, MACD vs signal & zero, RSI 70/30, close vs Bollinger, ADX 25) |
| C8 | `dcf` | `compute/valuation.ts` — `dcfOf()` + `waccOf()` | Profile + cash-flow statements (or direct figures), growth stages (max 2), terminal growth, discount rate or WACC inputs | WACC (CAPM: cost of equity, after-tax cost of debt, weights), enterprise value, equity value, per-share, vs market cap, sensitivity grid (discount ±1% × terminal growth ±0.5%). Warning when terminal value >75% of enterprise value |

Two data tools that are **half processing** (fetch data then compute locally):

| # | Agent tool | Core function | Input | Output / what is computed |
|---|---|---|---|---|
| C9 | `comps` | `tools/valuation.ts` — `compsTool()` (kind: data) | Target symbol + 3–8 peers | Median, range, and implied change of trailing/forward P/E, PEG, price-to-book, price-to-sales multiples vs peers |
| C10 | `screen` | `compute/screen.ts` — `screenOf()` via `tools/screen.ts` | GICS sector, statement line (e.g. Revenue), fiscal year, rank by value/change, top N | Ranking of companies in one sector: value, YoY change (%), ineligible ones + reasons, companies in another unit, off-calendar |

### 2.2 Tauric API — endpoints whose results are already processed on the server (a)

All `GET` in `src/data/tauric/client.ts` (`TauricClient`), responses validated against `openapi.json`/`schema.generated.ts`. The ones below are not raw data:

| # | Endpoint | What it returns (server-processed) |
|---|---|---|
| T1 | `GET /v1/securities/{symbol}/technicals` (+ `/v1/futures/{root}/continuous/technicals`, `/v1/series/{key}/technicals`) | Ready-to-use technical indicators |
| T2 | `GET /v1/securities/{symbol}/digest`, `GET /v1/digests/market` | Issuer & market digest/summary |
| T3 | `GET /v1/securities/{symbol}/thesis` | Thesis (analysis narrative) |
| T4 | `GET /v1/securities/{symbol}/research` | Shared research report (`SharedResearchReport`) |
| T5 | `GET /v1/securities/{symbol}/analyst` | Analyst consensus (`AnalystConsensus`, aggregation) |
| T6 | `GET /v1/themes` | Market themes (limit 10) |
| T7 | `GET /v1/markets/equity/financials` | Cross-section financials — material for mass screening |
| T8 | `POST /v1/quotes` | Batch quotes for up to 50 instruments in one request |

### 2.3 Key compute function details

- **Valuation (`compute/valuation.ts`)** — `waccOf()`: cost of equity = risk-free + beta × equity risk premium; after-tax cost of debt; weights from market value. `dcfOf()`: cash flows discounted at year-end (or mid-year if requested); terminal value = growing perpetuity (`last × (1+g) / (r−g)`); equity value = enterprise value − net debt; 3×3 sensitivity grid.
- **Risk (`compute/risk.ts`)** — simple daily returns between adjacent closes; volatility = sample standard deviation × √sessions/year (252 equities, 365 crypto); 95% historical VaR = loss at the `ceil(5%×n)`-th worst return; Sortino uses downside deviation against the risk-free rate; Calmar = annualised return / deepest drawdown depth. `relativeOf()` aligns asset & benchmark on shared dates.
- **Indicators (`compute/indicators.ts`)** — defaults: SMA 50/200, EMA 20, RSI 14, MACD 12/26/9, Bollinger 20 (±2 SD), ATR 14, ADX 14, Stochastic 14/3, ROC 20. Values are `null` until warm-up is met (e.g. SMA 200 needs 200 sessions). Crossings are computed from session `from` onwards.
- **Optimisation (`compute/optimize.ts`)** — `ledoitWolf()`: shrinkage of sample covariance towards a multiple of the identity (Ledoit–Wolf 2004, same as scikit-learn). `meanVariance()`: active-set method (Nocedal & Wright, Alg. 16.3) over a capped simplex. `maxSharpe()`: golden-section search along the frontier. `riskParity()`: cyclical coordinate descent (Griveau-Billion et al. 2013), equal risk contribution per holding. `frontier()`: efficient-frontier points from min-variance to the highest return allowed by the cap.
- **Portfolio (`compute/portfolio.ts`)** — `sharedReturns()`: daily returns on dates held by all holdings (needs ≥20 shared returns); `covariance()`: sample covariance; `varianceShares()`: `w_i (Σw)_i / w'Σw`.
- **Screen (`compute/screen.ts`)** — companies are matched across years via CIK; ranking only within one unit (the most common unit in the sector); YoY change only when both years are of similar length and the base is positive.

### 2.4 Data tools — pure get-info (for comparison, not processing)

`quote`, `price_history`, `statements`, `filings`, `filing_section`, `news`, `article`, `profile`, `estimates`, `ownership`, `corporate_actions`, `macro_series`, `find_instrument`, `markets`, `tauric_view`, `prediction_markets` — these only fetch data from Tauric/Yahoo/Polymarket. Yahoo (`src/data/yahoo/provider.ts`) only uses `quote` + `chart` from `yahoo-finance2`, no key; Tauric requires `TAURIC_API_KEY`.

## 3. What is NOT there / limitations

1. **No backtesting** — no backtest engine, live signals, or strategy execution. Take backtesting from freqtrade / FinRL / ML-for-Trading.
2. **No order execution / live trading** — TradingAgents only does research & answers with numbered citations; it does not place trades.
3. **No ML training / price prediction** — no ML model in this repo; its "AI" is an LLM + deterministic compute.
4. **Tauric dependency** — the server-side endpoints (T1–T7) only exist when the Tauric API is available & the API key is valid; without it only Yahoo (quote + history) works, and `technicals`/`digest`/`thesis`/`research` are lost.
5. **Local compute is long-only** — portfolio optimisation & risk are long-only; short is outside the scope of these functions.

## 4. Relevance for MyStockApp

| # | TradingAgents pattern / function | MyStockApp module | Priority |
|---|---|---|---|
| 1 | Deterministic compute separated from the LLM (`src/compute/`, `computed` label) | **Analytics Engine** — compute service (indicators, risk, DCF, optimisation) with exact & cached results | P0 |
| 2 | `returns_risk` + `beta` (Sharpe/Sortino/Calmar/VaR/beta/alpha) | **Risk Widget** per stock & portfolio | P0 |
| 3 | `dcf` + `comps` (DCF, WACC, multiples vs peers) | **Valuation** — DCF + relative valuation | P0 |
| 4 | `indicators` (9 indicators + crossings) | **Indicator Engine** — technical charts | P0 |
| 5 | `optimize_portfolio` + `portfolio_risk` | **Portfolio Builder** (min-variance / max-Sharpe / risk-parity) | P1 |
| 6 | `screen` (sector ranking) | **Stock Screener** | P1 |
| 7 | `calc` (exact arithmetic over results) | General rule: **the LLM must not calculate in its head** — all derived figures go through `calc` | P0 |
| 8 | Tauric server-side endpoints (T1–T7) | **Do not imitate as a dependency** — replace with local compute + Yahoo/stock-provider data; thesis/digest are produced by the MyStockApp agent itself from data + compute | P0 (replace) |
| 9 | Backtest / execution | **Not in this repo** — take from freqtrade/FinRL (see `08-` & `09-`) | — |

## 5. Sources read

- `~/workspace/MyStock/TradingAgents/src/tools/catalog.ts` (`DATA_TOOLS`, `computeTools()`)
- `~/workspace/MyStock/TradingAgents/src/compute/valuation.ts` (`waccOf`, `dcfOf`), `risk.ts` (`riskOf`, `relativeOf`), `indicators.ts` (`indicatorsOf`, `INDICATOR_NAMES`, `PERIODS`), `optimize.ts` (`optimizeOf`, `ledoitWolf`, `meanVariance`, `maxSharpe`, `riskParity`, `frontier`), `portfolio.ts` (`portfolioRiskOf`, `sharedReturns`, `covariance`, `varianceShares`), `correlation.ts` (`correlate`), `screen.ts` (`screenOf`), `series.ts`, `expression.ts`
- `~/workspace/MyStock/TradingAgents/src/tools/valuation.ts` (`dcfTool`, `compsTool`), `risk.ts` (`returnsRiskTool`, `betaTool`), `optimize.ts` (`optimizePortfolioTool`), `indicators.ts` (`indicatorsTool`), `screen.ts` (`screenTool`), `calc.ts` (`calcTool`), `portfolio.ts` (`portfolioRiskTool`), `correlation.ts` (`correlationTool`)
- `~/workspace/MyStock/TradingAgents/src/data/tauric/client.ts` (`TauricClient`, all endpoints in §2.2), `src/data/tauric/openapi.json`, `src/data/yahoo/provider.ts`
- `~/workspace/MyStock/docs/reverse-engineering/01-TradingAgents.md` (older profile)
