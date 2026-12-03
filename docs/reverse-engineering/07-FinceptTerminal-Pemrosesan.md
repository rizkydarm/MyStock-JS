# 07 — FinceptTerminal — PROCESSING APIs/Functions (not just get-information)

> **Status:** Planning-only read-only document — **not coding**. Compiled only from reading files
> (without `exec`/`git`/`npm`/`pip`/build; `rea` was deleted and is not needed).
> **Language:** English. **Analysis date:** 2026-11-27.
> **Target repo:** `~/workspace/MyStock/FinceptTerminal`
> (cloned from `https://github.com/Fincept-Corporation/FinceptTerminal`, v4.5.3, AGPL-3.0-or-later)
> **Parent document:** `02-FinceptTerminal.md` — this document does **not repeat** that profile summary;
> it only maps the **processing** functions (computing, analysing, optimising, simulating,
> filtering, synthesising) in full, with the file path as the source of each row.
> **MyStockApp context:** personal, 1 user, US stocks + ETFs only, AI agent + web model
> (web is visualisation only, executes no program), paper trading (DCA simulation, $100/month virtual), **no live
> trading in v1**.
>
> **Classification convention for each row (the "Type" column):**
> — **(a) External API** = called over HTTP to a server/provider outside the repo;
> — **(b) Local function** = computed inside the repo (pure C++, or embedded Python run
> via `PythonRunner`/`QProcess`);
> — **(c) MCP/internal endpoint** = internal tool/endpoint exposed to an agent (MCP server,
> DataHub topic, or singleton service) — processing still happens in (a) or (b); MCP is only
> its call surface.
>
> **Convention for "claim, not yet verified in code":** marked ⚠️ **CLAIM** when it appears only in
> the README/manual/Enterprise material and its implementation was not found in the files read.

---

## Short-answer summary

FinceptTerminal has **three very different processing layers**, and telling them apart is
the key for MyStockApp:

1. **Pure local C++ processing (b) — the most valuable to imitate.** `algo_engine/` (backtest,
   indicators, execution, risk), `services/equity/EquityValuationModels.*` + `EquityTechnicalMath.*`
   (DCF/DDM/residual income, Altman Z, Piotroski F, Beneish M, indicators + technical rating),
   `services/portfolio/` (TWR/XIRR, Sharpe/Sortino/drawdown, allocation + HHI), `services/options/`
   (Black-Scholes/Greeks/IV, SVI vol surface, option strategies, scenarios, curve bootstrap),
   `services/news/` (VADER sentiment, clustering, signal detection), `trading/PaperTrading` +
   `OrderMatcher` (order simulation + SL/TP), `services/workflow/` (DAG + expression engine).
   All of this is deterministic, needs no API key, and its patterns can be rewritten from scratch in Python.
2. **External QuantLib API at `api.fincept.in/quantlib/*` (a) — 18 modules, hundreds of endpoints,
   but NOT a local QuantLib library.** Its only client is `QuantLibClient::call(endpoint, body, cb)`
   (`fincept-qt/src/services/quantlib/QuantLibClient.h`). The computation happens on Fincept's server,
   tiered (Free/Basic/Standard/Pro/Enterprise), paid per credit for Free accounts
   (`QuantLibAccess.h`). For MyStockApp, this is **not** a dependency that can be relied on for free.
3. **Embedded Python processing (b, via subprocess) — the broadest but the heaviest.**
   `PortfolioAnalyticsService` (quantstats, Monte Carlo, PyPortfolioOpt, ffn),
   `AIQuantLabService` (Qlib, GS Quant, Functime, Statsmodels, Fortitudo, GluonTS, RL, RD-Agent,
   Deep Agent), `BacktestingService` (Python providers: run/optimize/walk_forward/monte_carlo),
   `AgentService` → `scripts/agents/finagent_core/main.py`, and ~1,423 scripts in
   `fincept-qt/scripts/`. The pattern to imitate is the persistent service (not spawn per call) — not the list of scripts one by one.

**Most relevant for MyStockApp (P0):** BacktestEngine + PerformanceMetrics + ExecutionModel,
technical indicators (`IndicatorEngine` + `TechnicalIndicators`), DCF valuation + Altman/Piotroski/
Beneish scores, portfolio risk (TWR/XIRR, VaR/Sharpe, allocation/HHI), Yahoo screener, news sentiment,
PaperTrading + OrderMatcher, and the DataHub pub/sub pattern. **P1:** portfolio optimisation (quantstats /
PyPortfolioOpt), QuantLab (Qlib/RL), MCP tool surface. **Not carried over:** exotic derivative /
fixed income / XVA / Basel regulatory pricing, 16 Indian brokers, Indian F&O, and all
Enterprise claims.

---

## 1) Processing architecture map

```
Data sources (get-info, NOT processing — mentioned only as inputs)
  Yahoo Finance / Polygon / FRED / World Bank / DBnomics / AkShare / broker WS / Fincept Data API
        │  (fetch + cache)
        ▼
DataHub — in-process pub/sub, one-fetch/many-subscribers, TTL + last-known-good
  fincept-qt/src/datahub/DataHub.h/.cpp, Producer.h, TopicPolicy.h
  API: subscribe(owner, topic, slot) · subscribe_pattern(owner, pattern, slot)
       publish(topic, value) · request(topic) · stats()
  Processing topics: market:*, news:*, econ:*, portfolio:*, derivatives:*,
       agent:<kind>:run:<id>, workflow:*, broker:<id>:*, paper:*
        │
        ├─► LOCAL C++ LAYER (b) — deterministic, no network
        │     algo_engine/            backtest · indicators · conditions · positions · risk · execution
        │     services/equity/        DCF/DDM/RI valuation · bankruptcy scores · indicators · rating · sentiment
        │     services/portfolio/     TWR/XIRR · risk metrics · allocation/HHI · lots/valuation
        │     services/options/       BSM/Greeks/IV · exotics · SVI · strategies · scenarios · curves
        │     services/news/          VADER · clustering · monitor · deviation detection
        │     services/screener/      Yahoo filter (criteria → ranking)
        │     services/workflow/      DAG executor · expression engine · risk manager
        │     trading/                PaperTrading · OrderMatcher · OrderValidator/RiskGate
        │     services/data_normalization/  JSONPath + transform + schema validation
        │
        ├─► EXTERNAL API LAYER (a) — computed on someone else's server
        │     api.fincept.in/quantlib/*  (QuantLibClient) — 18 modules, ~500+ endpoints
        │     LLM provider BYOK (OpenAI/Anthropic/Gemini/Groq/DeepSeek/OpenRouter/Ollama)
        │     Yahoo screener (Yahoo's server evaluates the filters) — via scripts/screener_data.py
        │
        └─► EMBEDDED PYTHON LAYER (b, subprocess via PythonRunner)
              services/backtesting/BacktestingService → scripts/Analytics/backtesting/*
              services/portfolio/PortfolioAnalyticsService → quantstats / ffn / pyportfolioopt
              services/ai_quant_lab/AIQuantLabService → qlib / gs_quant / functime / statsmodels /
                      fortitudo / gluonts / RL / rdagents / deepagents
              services/agents/AgentService → scripts/agents/finagent_core/main.py
              services/equity/* (some fetchers) · services/news/* (some NLP)
        │
        ▼
MCP / internal surface (c) — how an agent calls all of the above
  fincept-qt/src/mcp/core/CoreTools.h — 11 tools: ui_overview, ui_open, ui_snapshot,
      ui_act, ui_read, ui_wait, ui_screenshot, ui_workspace, ui_invoke, python, report
  fincept-qt/src/mcp/server/McpHttpServer.* — MCP over HTTP for external agents
  (Note: the old claim of "40+ MCP tools" does not match this code — see §4.5.)
```

**The flow principle repeated in all layers:** raw data is fetched once → normalised/
aggregated (candles, statements per fiscal year, NAV + flow) → pure functions compute →
results (JSON/`QJsonObject`/struct) are passed to a screen/agent/DataHub. Almost all C++
processing functions carry an explicit comment *"Pure, synchronous, no I/O"* — that is what makes
them safe to imitate as Python functions in the MyStockApp backend.

---

## 2) Processing API/function table per category

### 2.1 Backtesting

| # | Function / API | File (path relative to `FinceptTerminal/`) | Type | Input → Output / what it computes |
|---|---|---|---|---|
| B1 | `BacktestEngine::run(candles, config)` — event-driven single-symbol backtester, long/short | `fincept-qt/src/algo_engine/BacktestEngine.h/.cpp` | (b) Local C++ | Input: `QVector<OhlcvCandle>` + `BacktestConfig` (entry/exit conditions + AND/OR logic, SL/TP/trailing %, initial capital default 100,000, `position_size_pct`, timeframe, side BUY/SELL, `CostModel`, risk-free %, warmup 50 bars). Output: flat `QJsonObject` (full report; failure → `{"success": false, "error": …}`). No look-ahead fills: a signal at the close of bar *i* is executed at the open of bar *i+1* + adverse slippage; SL/trailing are checked against the bar range; commission/tax come from `ExecutionModel`; quantities are rounded to lots. |
| B2 | `PerformanceMetrics` — `ratios()`, `drawdown()`, `trade_stats()`, `cagr_pct()`, `monthly_returns()`, `ratio_basis()` | `fincept-qt/src/algo_engine/PerformanceMetrics.h/.cpp` | (b) Local C++ | Input: equity curve (`Point{t_ms, v, day}`) + closed trades. Output: volatility (sd × √periods/year), Sharpe, Sortino (downside deviation over all periods), CAGR, Calmar, max drawdown + underwater duration + recovery, expectancy, profit factor, win rate, MAE/MFE, consecutive wins/losses, monthly returns. **One definition used by both the backtester AND the live/paper monitor**, so the numbers are comparable. |
| B3 | `ExecutionModel` — `execution::fill()`, `fees()`, `slipped_price()`, `round_quantity()`, `max_affordable_qty()`, `borrow_cost()`, `presets()` | `fincept-qt/src/algo_engine/ExecutionModel.h/.cpp` | (b) Local C++ | Input: `CostModel` (commission %/per-unit/per-order/min/max, buy/sell tax %, slippage bps + ATR fraction, lot size, borrow %/year) + side/reference price/quantity/ATR. Output: fill price (including adverse slippage), fee breakdown, slippage cost, lot-rounded quantity, maximum affordable quantity, short borrow cost. Presets are **approximations** of retail schedules per market (US/IN/CRYPTO) — stated explicitly as not real broker fee schedules. Shared by the backtester and the paper simulator. |
| B4 | `CandleAggregator::on_tick()` / `warm_from()` — tick → OHLCV bar aggregation | `fincept-qt/src/algo_engine/CandleAggregator.h/.cpp` | (b) Local C++ | Input: tick (price, volume, timestamp ms) + timeframe + venue (`MarketSessions`). Output: `QVector<OhlcvCandle>` + `candle_closed` signal. Bars are aligned to the **venue session** (not the UTC epoch); cumulative broker volume is converted to per-bar delta (per-trade volume is detected); the last unfinished bar is dropped during warm-up to avoid duplicates. |
| B5 | `ConditionEvaluator::evaluate_group()` / `evaluate_single()` — strategy condition evaluation | `fincept-qt/src/algo_engine/ConditionEvaluator.h/.cpp` | (b) Local C++ | Input: array of condition nodes (leaf comparison `{indicator, params, field, offset, operator, compare_mode, value \| compare_indicator}` or nested group `{"children", "logic": AND/OR, "negate"}`) + candle window (last element = current bar). Output: `GroupEvalResult` (`triggered`, per-condition `met`). Supports `offset` (N bars back, indicator recomputed on the truncated window) and crossing operators (`crosses_*`, `rising`, `falling`). |
| B6 | `BacktestingService::execute(provider, command, args)` + `load_strategies()` / `load_capabilities()` | `fincept-qt/src/services/backtesting/BacktestingService.h/.cpp`, `BacktestRunProtocol.h` | (b) Python via `PythonRunner` + (c) internal | Input: provider + command + JSON args. Output: a single JSON stdout envelope `{"success", "data"}` / `{"success": false, "error", "errorCode": DATA/INPUT/ENGINE/MISSING_PACKAGE/CANCELLED/TIMEOUT/INTERNAL}`; progress via stderr `@@BT_PROGRESS {phase, done, total, best, etaSec, workers}`. Phases: `data / run / optimize / walk_forward / monte_carlo / sweep / metrics`. Cooperative cancel (flag file, then kill process tree ≤ 2 s). Providers: `scripts/Analytics/backtesting/*`. |
| B7 | Monte Carlo analysis (view) — P5–P95 fan chart, final equity / max drawdown distribution | `fincept-qt/src/screens/backtesting/BtMonteCarloView.cpp` (types from `services/backtesting/BacktestingTypes.h`) | (b) Python (results) + (b) C++ (display/threshold computation) | Input: backtest run results + resampling (trade shuffle — all paths end at the same final equity, stated explicitly). Output: probability of loss (> 25 % = warn), probability of ruin (> 1 % = warn), percentiles P5/P25/P50/P75/P95, warning when the original run is at or above the 90th percentile ("realised path was lucky"). |
| B8 | Walk-Forward analysis (view) — folds, OOS equity, parameter stability | `fincept-qt/src/screens/backtesting/BtWalkForwardView.cpp` | (b) Python (results) + (b) C++ (display/threshold computation) | Input: walk-forward results per window. Output: walk-forward efficiency (annualised OOS / IS return; < 50 % = warn), Sharpe degradation IS→OOS (< 0,5 = warn), profitable windows (< 50 % = warn), parameter stability (max/min ≤ 1,5 or CV ≤ 0,25 = stable). |
| B9 | Optimisation analysis (view) — Deflated Sharpe, PBO, plateau, hold-out | `fincept-qt/src/screens/backtesting/BtOptimizeView.cpp` | (b) Python (results) + (b) C++ (display/threshold computation) | Input: grid optimisation results. Output: **Deflated Sharpe ratio** (Bailey & Lopez de Prado 2014; ≥ 95 % "very unlikely to be luck", 50–95 % inconclusive, < 50 % "likely luck"), **PBO** (probability of backtest overfitting, CSCV Bailey et al. 2015; ≤ 20 % low, > 50 % optimisation mostly captures noise), **plateau score** (≥ 0,8 broad plateau), hold-out (OOS < ½ IS = warn), parameter sensitivity (|correlation with objective| ≥ 0,5 strong). |
| B10 | `AIQuantLabService::run_backtest()` / `model_backtest()` — Qlib & model-library backtest | `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h/.cpp` | (b) Python (`scripts/ai_quant_lab/qlib_advanced_backtest.py`, `qlib_strategy.py`) | Input: JSON params (universe, model, period). Output: Qlib backtest results via `result_ready` / `request_finished`. See also §2.9. |

### 2.2 Technical indicators

| # | Function / API | File | Type | Input → Output / what it computes |
|---|---|---|---|---|
| I1 | `IndicatorEngine::compute(name, candles, params, field)` — 20+ algo indicators | `fincept-qt/src/algo_engine/IndicatorEngine.h/.cpp` | (b) Local C++ | Input: `QVector<OhlcvCandle>` + name + params + field. Output: `IndicatorResult` (value series). Moving averages: SMA, EMA, WMA, DEMA, TEMA. Momentum: RSI, MACD, Stochastic, CCI, Williams %R, MFI, ROC. Trend: ADX, Supertrend, Aroon, Ichimoku. Volatility: ATR, Bollinger, Keltner, Donchian. Volume: OBV, CMF, window volume change. Plus pseudo-indicators for stock attributes. Used by `ConditionEvaluator` + `AlgoScanner` + backtest. |
| I2 | `technicals::compute_all(series)` / `compute_frame(bars, keep_last)` / `compute_single()` — `ta` 0.11.0-style indicator frame | `fincept-qt/src/services/equity/TechnicalIndicators.h/.cpp` | (b) Local C++ | Input: JSON bars (OHLCV, oldest first). Output: all indicator columns in frame order (trend, momentum, volatility, volume, others) — reproduces the Python `ta` 0.11.0 library on pandas 2.3 **column by column** (name, window, parameter, warm-up conventions including zero placeholders on early ATR/ADX bars, EWM kernel `adjust=False`, Kahan summation). NaN = "no value" → JSON null. Used by the Equity Research Technicals tab, the sentiment blend, and the workflow "Technical Indicators" node. |
| I3 | `tmath::sma/ema/wma/hma/vwma/rsi/macd/bollinger/stochastic/stoch_rsi/cci/adx/atr/awesome_oscillator/momentum/williams_r/ultimate_oscillator/bull_bear_power/ichimoku_base/obv` + `resample()` + `technical_rating()` | `fincept-qt/src/services/equity/EquityTechnicalMath.h/.cpp` | (b) Local C++ | Input: `Bars{time, open, high, low, close, volume}`. Output: bar-aligned indicator series (NaN = warm-up), resampled Daily→Weekly/Monthly bars (ISO week), **two-group technical rating**: moving-average vote (price vs averages) + oscillator vote (buy/sell zones + direction); group score `(buys − sells)/voters` in −1..1; summary = average of both groups; thresholds: > 0,5 strong buy, > 0,1 buy, ≥ −0,1 neutral, ≥ −0,5 sell, otherwise strong sell. Plus `return_since()`, `realized_vol()` (annualised log-return vol), `drawdown()`, `max_drawdown_since()`, `beta_vs()` (OLS beta vs benchmark, 252-day window). Pure, synchronous, no I/O — safe on a worker thread. |
| I4 | QuantLib API — indicators via the `ml/features/technical` endpoint (and `statistics/timeseries/*`) | `fincept-qt/src/screens/quantlib/QuantLibScreen_Data.cpp` (endpoint catalogue) + `fincept-qt/src/services/quantlib/QuantLibClient.h` | (a) External API `api.fincept.in/quantlib/*` | Input: JSON body per endpoint example. Output: server-computed results. ⚠️ CLAIM catalogue: endpoint paths are taken from the `api.fincept.in` OpenAPI; the computation behind them is not in the repo (closed server). See §2.6 for the full module list. |

### 2.3 Risk

| # | Function / API | File | Type | Input → Output / what it computes |
|---|---|---|---|---|
| R1 | `PerformanceMetrics::ratios()` — Sharpe/Sortino/volatility (used by backtest + live/paper) | `fincept-qt/src/algo_engine/PerformanceMetrics.h/.cpp` | (b) Local C++ | See B2. Definitions: period return `r = E_i/E_{i-1} − 1`; vol = sample sd × √(periods/year); Sharpe = mean(r − rf)/sd × √; Sortino uses downside deviation over **all** periods; intraday curves ≥ 20 days are measured on daily closes (not bar returns) so Sharpe stays comparable. |
| R2 | `portfolio::compute_realised_metrics()` — TWR, XIRR, Sharpe, Sortino, beta, alpha, drawdown, capture | `fincept-qt/src/services/portfolio/PortfolioPerformance.h/.cpp` | (b) Local C++ | Input: `PerfInputs` (NAV snapshot history + external flows, window MTD/QTD/YTD/1Y/3Y/5Y/ALL, benchmark level, risk-free, venue calendar). Output: fills `ComputedMetrics`: **TWR** (Modified Dietz, flow weight with inflows at the start of the day / outflows at the end of the day; periods with |r| > 25 % kept + `suspect` flag), **XIRR/MWR** (IRR of dated cash flows, 365,25-day year), Sharpe, Sortino, realised vol, max drawdown, total/annualised return, Calmar, current drawdown, win rate, best/worst period, benchmark return, excess return, tracking error, information ratio, Treynor, R², realised beta, alpha, up/down capture, `twr_series`. Minimums: 20 observations for vol/Sharpe/beta, 5 for drawdown, 365 days for annualisation (GIPS). |
| R3 | `portfolio::compute_allocation()` / `concentration_of()` — allocation + concentration | `fincept-qt/src/services/portfolio/PortfolioAllocation.h/.cpp` | (b) Local C++ | Input: `PortfolioSummary` (holdings valued in base currency) + fundamental info `market:info:<SYM>`. Output: `AllocationReport` — breakdown across 8 dimensions (sector, industry, asset class, country, region, currency, exchange, market cap — buckets mega ≥ $200 Billion / large ≥ $10 Billion / mid ≥ $2 Billion / small ≥ $300 Million / micro), **HHI** (Σw²), effective N (1/HHI), top-1/3/5/10 %, unvalued holdings + missing info. |
| R4 | `PortfolioAnalyticsService::run_quantstats()` — quantstats analysis | `fincept-qt/src/services/portfolio/PortfolioAnalyticsService.h/.cpp` | (b) Python (`fincept-qt/scripts/quantstats_analysis.py`) | Input: `{symbols, weights, risk_free_rate, benchmark, period: 6mo/1y/2y/3y/5y/10y/ytd/max}` + context (base currency, benchmark, periods_per_year). Output: quantstats results JSON (metrics + tear sheet) via async callback + cancel token (kill ≤ ~250 ms). One-shot, not streaming. |
| R5 | `PortfolioAnalyticsService::run_monte_carlo()` — portfolio Monte Carlo | `fincept-qt/src/services/portfolio/PortfolioAnalyticsService.h/.cpp` | (b) Python (`fincept-qt/scripts/quantstats_monte_carlo.py`) | Input: `{symbols, weights, num_simulations}` + context (`horizon_days`, `seed`, `method: "bootstrap" \| "gbm"`, period). Output: distribution of simulated portfolio outcomes. |
| R6 | `PositionManager::check_risk()` / `validate_order_value()` / `record_entry/exit()` + `DeploymentRiskLimits` | `fincept-qt/src/algo_engine/PositionManager.h/.cpp`, `RiskLimits.h` | (b) Local C++ | Input: current price, positions, limits (max order value, max daily loss, max drawdown, max trades/day, entry time window "HH:mm" — supports crossing midnight —, `regular_session_only`, `flatten_on_stop`). Output: order signals (when SL/TP/trailing is hit), realised net P&L (price − fees), metrics (`AlgoMetrics`), halt status. Limits only make a deployment **more conservative**; max drawdown closes positions then halts until manual resume. Supports multi-leg positions (F&O basket). |
| R7 | `OrderValidator::check_risk()` + `OrderRiskGate::pre_trade_risk()` — pre-trade gate | `fincept-qt/src/trading/OrderValidator.h/.cpp`, `OrderRiskGate.cpp` | (b) Local C++ | Input: `UnifiedOrder` + per-account snapshot + risk settings. Output: pass/reject + reason. Checks price currency (venue NYSE = USD, NSE = INR, etc.) vs account currency, buying power, etc. (Rule details in `OrderValidator.cpp`; `OrderRiskGate` is only a persistence/logging shell — "Nothing here decides whether an order passes".) |
| R8 | QuantLib API — `risk/*`, `portfolio/risk/*` | `fincept-qt/src/screens/quantlib/QuantLibScreen_Data.cpp` + `QuantLibClient.h` | (a) External API | Endpoints: `risk/var/parametric`, `risk/var/historical`, `risk/var/component`, `risk/var/incremental`, `risk/var/marginal`, `risk/var/es-optimization`, `risk/backtest`, `risk/stress/scenario`, `risk/correlation-stress`, `risk/tail-risk/comprehensive`, `risk/tail-risk/tail-dependence`, `risk/evt/gpd`, `risk/evt/gev`, `risk/evt/hill`, `risk/xva/cva`, `risk/xva/pfe`, `risk/copula/sample`, `risk/portfolio-risk/exposure-profile`, `risk/portfolio-risk/optimal-hedge`, `risk/sensitivities/greeks`, `risk/sensitivities/key-rate-duration`, `risk/sensitivities/parallel-shift`, `risk/sensitivities/twist`, `risk/sensitivities/cross-gamma`, `risk/sensitivities/bucket-delta`, `portfolio/risk/var`, `portfolio/risk/cvar`, `portfolio/risk/incremental-var`, `portfolio/risk/contribution`, `portfolio/risk/ratios`, `portfolio/risk/comprehensive`, `portfolio/risk/portfolio-comprehensive`. |
| R9 | `AIQuantLabService::gs_risk_metrics()` / `gs_var_analysis()` / `gs_component_var()` / `gs_stress_test()` | `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h/.cpp` | (b) Python (GS Quant wrapper, `fincept-qt/scripts/Analytics/gs_quant_wrapper/`) | Input: JSON params. Output: GS Quant-style risk metrics / VaR / component VaR / stress test. |
| R10 | `AIQuantLabService::fort_*` — portfolio metrics + covariance (Fortitudo) | `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h/.cpp` | (b) Python (Fortitudo wrapper) | `fort_portfolio_metrics()`, `fort_covariance_matrix()`, `fort_mean_variance_optimize()`, `fort_mean_cvar_optimize()`, `fort_efficient_frontier()`, `fort_exp_decay_probabilities()`. |

### 2.4 Valuation / DCF

| # | Function / API | File | Type | Input → Output / what it computes |
|---|---|---|---|---|
| V1 | `valuation::dcf()` — two-stage DCF | `fincept-qt/src/services/equity/EquityValuationModels.h/.cpp` | (b) Local C++ | Input: `DcfInputs` (base-year FCF, growth, terminal growth, discount rate, projection years default 10, shares; `fade` option — growth decays linearly to terminal growth; `unlevered` option — FCFF + WACC → enterprise value, then equity = EV − net debt − minority interest). Output: `DcfResult` (PV of FCF, PV of terminal, enterprise value, equity value, per-share, terminal fraction, growth/cash flow/discount factor/PV per year, terminal value). **Important note in the header:** this tab used to POST to the QuantLib API but the body did not match the endpoint model (DCF needs an `fcff` array + `wacc`), so DCF always failed — then it was moved local. |
| V2 | `valuation::ddm()` — two-stage dividend discount model | `fincept-qt/src/services/equity/EquityValuationModels.h/.cpp` | (b) Local C++ | Input: DPS, stage-1 growth, terminal growth, cost of equity, years (default 5). Output: per-share + terminal fraction. For banks/insurers. |
| V3 | `valuation::residual_income()` — residual income | `fincept-qt/src/services/equity/EquityValuationModels.h/.cpp` | (b) Local C++ | Input: book value per share, ROE (decaying to long-run ROE), payout, cost of equity, years (default 10). Output: per-share (= BV0 + PV of residual income), PV of residual. No terminal value (excess return is assumed to vanish through competition). |
| V4 | `valuation::implied_growth()` — reverse DCF | `fincept-qt/src/services/equity/EquityValuationModels.h/.cpp` | (b) Local C++ | Input: `DcfInputs` + market price. Output: projection growth (in [−50 %, +100 %]) that makes the DCF per-share value = the price — "what the market price assumes". NaN when no growth reaches the price. |
| V5 | `valuation::altman_z()` — Altman Z + Z'' | `fincept-qt/src/services/equity/EquityValuationModels.h/.cpp` | (b) Local C++ | Input: one `FiscalYear` (working capital, retained earnings, EBIT, market cap/book equity, total liabilities, sales, total assets). Output: Z = 1,2·WC/TA + 1,4·RE/TA + 3,3·EBIT/TA + 0,6·MVE/TL + 1,0·Sales/TA; Z'' (1995, non-manufacturing/emerging: 6,56/3,26/6,72/1,05, no sales, uses book equity). Z'' zones: safe > 2,60, distress < 1,10. |
| V6 | `valuation::piotroski_f()` — Piotroski F-Score | `fincept-qt/src/services/equity/EquityValuationModels.h/.cpp` | (b) Local C++ | Input: current-year `FiscalYear` + previous year. Output: score 0–9 (tests passed), number of tests that could be computed, per-test pass/fail/not computable. |
| V7 | `valuation::beneish_m()` — Beneish M-Score (8 variables) | `fincept-qt/src/services/equity/EquityValuationModels.h/.cpp` | (b) Local C++ | Input: two `FiscalYear`s. Output: M + per-variable components; threshold M > −1,78 flags possible manipulation (Beneish 1999). Indices whose inputs are not reported are imputed neutral at 1,0 (counted). The header notes the QuantLib Beneish API drops cash flow so it is biased — another reason for the move to local. |
| V8 | `valuation::fiscal_years()` — reconstruct fiscal years from statements | `fincept-qt/src/services/equity/EquityValuationModels.h/.cpp` | (b) Local C++ | Input: `FinancialsData` (three statements). Output: `QVector<FiscalYear>` newest first, the three statements matched per **period-end date** (not column index — yfinance does not guarantee the same periods). All V1–V7 inputs come from here; "nothing here touches the network". |
| V9 | QuantLib API — `analysis/valuation/*`, `analysis/fundamentals/*`, `analysis/ratios/*` | `fincept-qt/src/screens/quantlib/QuantLibScreen_Data.cpp` + `QuantLibClient.h` | (a) External API | Server endpoints: `analysis/valuation/dcf/fcff`, `dcf/ddm`, `dcf/gordon-growth`, `dcf/two-stage`, `dcf/wacc`, `dcf/terminal-value`, `dcf/cost-of-equity`, `analysis/valuation/comparable`, `analysis/valuation/screen`, `analysis/valuation/factor-models`, `analysis/valuation/credit/merton-model`, `distance-to-default`, `spread-from-pd`, `expected-loss`, `rating-pd`, `analysis/valuation/predictive/altman-z`, `piotroski-f`, `beneish-m`, `ohlson-o`, `springate`, `zmijewski`, `analysis/valuation/residual-income/eva`, `ri`, `valuation`, `analysis/valuation/startup/*`, `analysis/valuation/proforma/adjustments`, `analysis/valuation/segment/sotp`, `analysis/industry/banking|insurance|reits|utilities`; plus `analysis/fundamentals/profitability|liquidity|efficiency|growth|solvency|cashflow|comprehensive|dupont|quality`, `analysis/fundamentals/capital-structure/wacc|optimal`; and ~70 `analysis/ratios/*` endpoints (profitability, liquidity, leverage, valuation, efficiency, growth, cashflow, quality). ⚠️ Per V1/V7, the server DCF/Beneish endpoints once failed when used from this tab — do not make these endpoints a dependency without re-testing. |
| V10 | `PortfolioAnalyticsService::run_ffn()` — ffn analysis | `fincept-qt/src/services/portfolio/PortfolioAnalyticsService.h/.cpp` | (b) Python (`fincept-qt/scripts/ffn_analysis.py`) | Input: `{symbols, weights_by_symbol, risk_free_rate}` + context. Output: ffn analysis results (portfolio performance statistics). |

### 2.5 Portfolio optimisation

| # | Function / API | File | Type | Input → Output / what it computes |
|---|---|---|---|---|
| O1 | `PortfolioAnalyticsService::optimize_weights(args_json)` | `fincept-qt/src/services/portfolio/PortfolioAnalyticsService.h/.cpp` | (b) Python (`fincept-qt/scripts/optimize_portfolio_weights.py` — PyPortfolioOpt wrapper, `fincept-qt/scripts/Analytics/pyportfolioopt_wrapper/`) | Input: per-method JSON args (the view already builds a method-specific payload) + context (period, max_weight, sector_caps, …). Output: optimal weights via callback. The supported methods are not detailed in the service header — ⚠️ **not yet verified in code** exactly which methods (read `optimize_portfolio_weights.py` before making it a specification). |
| O2 | `AIQuantLabService::portopt_run(method, params)` + `fort_mean_variance_optimize()` / `fort_mean_cvar_optimize()` / `fort_efficient_frontier()` | `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h/.cpp` | (b) Python (Qlib `qlib_portfolio_opt.py` + Fortitudo) | Input: method + JSON params. Output: weights / frontier via `result_ready`. |
| O3 | `BacktestEngine` + `optimize` phase (Python provider) — strategy parameter optimisation | `fincept-qt/src/services/backtesting/BacktestingService.h`, `BacktestRunProtocol.h` | (b) Python | Grid/sweep of strategy parameters with an objective (e.g. Sharpe) — the `optimize` phase in the progress protocol. See B6/B9. |
| O4 | QuantLib API — `portfolio/optimize/*`, `portfolio/black-litterman/*`, `portfolio/risk-parity` | `fincept-qt/src/screens/quantlib/QuantLibScreen_Data.cpp` + `QuantLibClient.h` | (a) External API | Endpoints: `portfolio/optimize/min-variance`, `max-sharpe`, `efficient-frontier`, `target-return`, `portfolio/black-litterman/equilibrium`, `black-litterman/posterior`, `portfolio/risk-parity`, `portfolio/risk/inverse-volatility`. |
| O5 | QuantConnect strategy templates — `MeanVarianceOptimizationFrameworkAlgorithm`, `BlackLittermanPortfolioOptimizationFrameworkAlgorithm`, `RiskParityPortfolioAlgorithm` | `fincept-qt/scripts/strategies/MeanVarianceOptimizationFrameworkAlgorithm.py`, `BlackLittermanPortfolioOptimizationFrameworkAlgorithm.py`, `RiskParityPortfolioAlgorithm.py` | (b) Python (Lean template/regression — **not** used directly by the terminal) | QuantConnect algorithm templates (C#/Python Lean). Only examples/regression tests, not the terminal's optimisation engine. Do not make them the MyStockApp optimisation specification. |

### 2.6 Derivative pricing (QuantLib API + local) — the broadest, least relevant for v1

**Architecture clarification first:** there are **two** different pricing implementations and they must not be mixed:

- **(a) QuantLib API server** — endpoint catalogue in `fincept-qt/src/screens/quantlib/QuantLibScreen_Data.cpp`
  (`module_endpoints()` + `endpoint_examples()`), called via `QuantLibClient::call()`.
  **18 modules** (counted from the catalogue keys): `core`, `pricing`, `curves`, `volatility`, `models`,
  `stochastic`, `risk`, `portfolio`, `instruments`, `solver`, `economics`, `regulatory`, `scheduling`,
  `numerical`, `physics`, `statistics`, `ml`, `analysis`. Endpoints per module are in the tens–hundreds
  (example: `pricing` ~30, `analysis` ~150+). Closed server — the formulas behind the endpoints are not
  in the repo; example request bodies are in `endpoint_examples()` (e.g. `pricing/bs/price`:
  `{"spot":100,"strike":105,"risk_free_rate":0.05,"volatility":0.2,"time_to_maturity":1.0,
  "option_type":"call"}`). Tier/credit: `QuantLibAccess.h` (Free = 0 credits for free-tier endpoints,
  1 credit for basic-tier, 403 for standard/pro/enterprise; Pro = all endpoints 0 credits).
- **(b) Pure local C++ pricing** — `services/options/*`, used by the Derivatives tab & option chain.
  This is the one whose details can be verified from code (table below).

| # | Function / API | File | Type | Input → Output / what it computes |
|---|---|---|---|---|
| P1 | `pricing::bs_call/bs_put/bsm_call/bsm_put/black_call/black_put` + `bsm_greeks()` + `bsm_implied_vol()` | `fincept-qt/src/services/options/OptionPricing.h/.cpp` | (b) Local C++ | Input: S, K, t, r, σ, q (continuous dividend yield). Output: Black-Scholes / BSM / Black (futures) prices, analytic Greeks (delta, gamma, theta per calendar day, vega per 1,00 σ, rho per 1,00 r), IV (Jäckel "Let's Be Rational" method: undiscount to forward, check intrinsic/maximum, bracketed Newton, full double precision). Edges: t ≤ 0 → intrinsic; σ ≤ 0 → forward intrinsic. |
| P2 | `derivatives::bond_price_from_ytm()` / `bond_ytm_from_clean_price()` | `fincept-qt/src/services/options/DerivativesPricing.h/.cpp` | (b) Local C++ | Input: issue/settlement/maturity, coupon %, YTM %, frequency (1/2/3/4/6/12). Output: clean/dirty price per 100 face, accrued interest (actual/actual), Macaulay/modified duration, convexity, remaining coupons, next coupon date. YTM is searched in −5 %…100 %. Coupon schedule is rolled backwards from maturity. |
| P3 | `derivatives::equity_option()` / `equity_implied_vol()` / `fx_option()` (Garman-Kohlhagen) / `swap_value()` / `cds_value()` | `fincept-qt/src/services/options/DerivativesPricing.h/.cpp` | (b) Local C++ | Equity options (BSM + Greeks + IV 0,1 %…1000 %); FX options (Garman-Kohlhagen: BSM with the foreign rate as dividend yield; premium in domestic currency); fixed-vs-float swap (flat continuously-compounded curve, par rate, implicit DV01); CDS (flat hazard rate calibrated so the CDS at the market spread is worth zero, quarterly premium, upfront/breakeven spread/risky PV01/hazard/survival). |
| P4 | `exotic::*` — digital, barrier, Asian, spread, exchange | `fincept-qt/src/services/options/ExoticPricing.h/.cpp` | (b) Local C++ | `digital_cash_or_nothing` / `digital_asset_or_nothing` (Haug §4.19); `barrier()` DownIn/DownOut/UpIn/UpOut, continuous monitoring (Reiner-Rubinstein, Haug §4.17.1) + rebate; `asian_geometric` (Kemna-Vorst, exact under GBM); `asian_arithmetic_tw` + `asian_arithmetic_tw_seasoned` (Turnbull-Wakeman, approximation, accurate ~0,1 % for vol ≤ 40 % & tenor ≤ 1 yr); `spread_kirk` (Kirk 1995, exact when K=0); `exchange_margrabe` (Margrabe 1978). |
| P5 | `strategy::*` — payoff / breakeven / extremes / probability of profit / Greeks / margin estimate + templates | `fincept-qt/src/services/options/StrategyMath.h/.cpp` | (b) Local C++ | Input: `Spec{legs[]}` (call/put/underlying, signed quantity, strike, expiry, entry price, IV per leg) + `Market{spot, r, q}` + multiplier (100 for US equity options). Output: `payoff_curve()`, `breakevens()` (bisection), `extremes()` (max profit/loss + unbounded), `probability_of_profit()` (lognormal underlying, drift r−q, vol = ATM IV of the expiry), `greeks()` (aggregate delta/gamma/theta/vega/rho), `margin_estimate()` (Reg-T/Cboe: defined-risk → max loss; naked short → 20 % formula; long option → premium; stock → 50 %), `templates()` (vertical, straddle, strangle, butterfly, condor, calendar, diagonal, ratio, collar, covered call, protective put) + `instantiate()` from the chain. Model: each leg valued with European BSM at its own IV; "at expiry" = the first expiry. |
| P6 | `scenario::*` — shocks, P&L grid, stress presets, probability cone | `fincept-qt/src/services/options/ScenarioMath.h/.cpp` | (b) Local C++ | Input: `Spec` + `Shock{spot_pct, vol_pts, rate_bp, days}`. Output: `evaluate()` (P&L + Greeks in the shocked state), `pnl_grid()` (spot × vol), `stress_presets()` (−20/−10/+10/+20 % spot, vol crush/spike, rates ±100 bp, 1-week decay, crash −20 % & +25 vol, rally +10 % & −5 vol), `probability_cone()` (lognormal spot percentiles ±2σ/±1σ/median). P&L is measured against the current model value (the no-shock cell = exactly 0). |
| P7 | `vol::*` — SVI smile/surface, arbitrage check, smile stats, forward vol | `fincept-qt/src/services/options/VolSurface.h/.cpp` | (b) Local C++ | Input: points (k = ln(K/F), IV) per expiry. Output: `fit_svi()` (raw SVI Gatheral 2004; needs ≥ 5 points on both sides of the money; Nelder-Mead + least-squares), `butterfly_check()` (density g(k) Gatheral-Jacquier; g < 0 = butterfly arbitrage), `calendar_check()` (total variance must not fall against T), `smile_stats()` (ATM IV, 25-delta risk reversal & butterfly, expected move = spot·ATM IV·√T), `forward_vol()` between expiries. |
| P8 | `rates::*` — curve bootstrap, swap/FRA on the curve | `fincept-qt/src/services/options/RatesMath.h/.cpp` | (b) Local C++ | Input: Treasury CMT par yields (semi-annual, %). Output: `ZeroCurve` (continuous zero rate + discount factor, linear interpolation, flat extrapolation) via `bootstrap_par_curve()` (Hull chapter 4 method; bills ≤ 1 yr as zero-coupon); `forward_rate()`, `swap_on_curve()` (PV, par rate, annuity, DV01), FRA. Used by the Derivatives tab for the risk-free rate per expiry. |
| P9 | `OptionModels.*` / `CreditMath.*` / `BookMath.*` / `CurveDataService` / `StrategyAnalytics` (single-expiry F&O) | `fincept-qt/src/services/options/OptionModels.h/.cpp`, `CreditMath.h/.cpp`, `BookMath.h/.cpp`, `StrategyAnalytics.h/.cpp` | (b) Local C++ | Additional option models (see `OptionModels.h` — not detailed here; read the file before making it a specification), credit & derivatives-book maths, single-expiry F&O strategy analytics (lot + broker token — different from multi-expiry `StrategyMath`). |
| P10 | QuantLib API modules `pricing/curves/volatility/models/stochastic/instruments/solver` (server) | `fincept-qt/src/screens/quantlib/QuantLibScreen_Data.cpp` | (a) External API | Summary per module (the full endpoint list is in the catalogue file — do not copy all ~500 paths here): `pricing`: BS/Black76/Bachelier (price, greeks, greeks-full, implied-vol), digital, asset-or-nothing, caplet/floorlet/swaption, binomial European/American/Bermuda/barrier (CRR/JR/LR/TIAN), Kirk spread, Margrabe, Levy basket. `curves`: build/zero-rate/forward-rate/discount-factor/interpolate (+derivatives), parallel-shift/twist/butterfly/key-rate-shift, Nelson-Siegel & NSS fit/evaluate, roll/scale/time-shift/composite/proxy/real-rate, monotonicity/smoothness/constrained-fit, multicurve, cross-currency basis, inflation (build/bootstrap/seasonality). `volatility`: flat/from-points/grid/smile/term-structure/total-variance surface, SABR (implied-vol/calibrate/smile/normal-vol/density/dynamics), local-vol. `models`: short-rate (bond-price/bond-option/yield-curve/Monte Carlo), Hull-White calibrate, Heston (price/Monte Carlo/implied-vol), Merton (price/FFT), Kou, Dupire, SVI calibrate, variance-gamma. `stochastic`: GBM/OU/CIR/Heston/Merton/Vasicek/Wiener/Poisson/variance-gamma/brownian-bridge/correlated-BM (simulate + exact + bond-price), Euler-Maruyama/Milstein (1D & ND), multilevel MC, sampling Sobol/antithetic/correlated-normals/multivariate-normal/distribution/jump, Itô/Girsanov/martingale theory. `instruments`: fixed/zero-coupon/inflation-linked bond (price/yield/analytics/cashflows), IRS swap (value/par-rate/DV01), FRA, OIS, CDS (value/hazard-rate/survival), FX forward & Garman-Kohlhagen, money-market (deposit/repo/tbill), commodity future, STIR & bond futures CTD, equity variance/volatility swap. `solver`: bond-yield/duration/modified-duration/convexity/PV01, implied-vol (BS & Black76), forward/zero-rate/discount-factor/par-rate, z/i/g/oas/asw spread, basis/carry/implied-repo, forward-futures conversion, IRR/XIRR, curve bootstrap, Vasicek calibration. `core`: money/rate/spread/tenor/notional-schedule, date conventions & day-count, autodiff (dual-eval/gradient/taylor), normal/t/chi2/gamma/exponential/bivariate distributions (cdf/pdf/ppf), math eval, Black-Scholes/Black76/forward-rate/discount-cashflows/interpolate/statistics/VaR/percentile/covariance-matrix/Cholesky/GBM-paths/zero-rate-convert ops, fixed/float/zero-coupon legs, day-count/coupon periods. `scheduling`: calendars (business day, next/previous, add, between), day-count conventions & year-fraction, date adjustment, schedule generation. `numerical`: differentiation (derivative/gradient/hessian), FFT, integration (quadrature/Monte Carlo/stratified), interpolation & spline, linalg (matmul/solve/inverse/decompose/lstsq/norm/…), least-squares, ODE, roots (1D/ND/Newton), optimize/minimize. `statistics`: distributions (normal/lognormal/t/chi2/F/gamma/beta/exponential/Poisson/binomial/geometric/hypergeometric/negative-binomial: cdf/pdf/pmf/ppf/properties + pgf), AR/ARIMA/MA/GARCH/EGARCH/GJR-GARCH time series (fit/forecast). `ml`: credit (scorecard/logistic/WOE/calibration/discrimination/performance/migration/LGD 2-stage), regression (fit/ensemble/tree/LGD/EAD), clustering (kmeans/hierarchical/DBSCAN/PCA/isolation-forest), preprocessing (scale/transform/outliers/winsorize/stationarity), features (lags/rolling/calendar/technical/financial-ratios/cross-sectional), validation, timeseries feature-importance, changepoint, GP curve/vol-surface, NN curve/vol-surface/portfolio, HMM, GARCH-hybrid, metrics, factor (statistical/cross-sectional), covariance. `economics`: equilibrium (Cobb-Douglas/CES/Walrasian/exchange-economy), games (create/classic/mixed-Nash/nash-check/best-response/eliminate-dominated/fictitious-play), auctions (run/simulate/equilibrium-bid/expected-revenue), utility (CARA/CRRA/log/quadratic/expected-utility/certainty-equivalent/risk-premium/prospect-theory/stochastic-dominance). `regulatory`: Basel (capital-ratios/credit-RWA/operational-RWA), SA-CCR EAD, IFRS9 (stage-assessment/SICR/ECL-12m/ECL-lifetime), LCR/NSFR liquidity, stress capital-projection. `physics`: entropy (Shannon/Rényi/Tsallis/cross/conditional/joint/differential/mutual-information/transfer/Fisher/markov-rate), KL/JS divergence, Boltzmann, max-entropy, Ising, thermodynamics (ideal-gas/van-der-Waals/Carnot/free-energy/Clausius-Clapeyron/Maxwell/Joule-Thomson). — The `physics`/`economics`/`regulatory` modules are almost certainly irrelevant for MyStockApp; recorded for catalogue completeness, not as a recommendation. |

### 2.7 Screener

| # | Function / API | File | Type | Input → Output / what it computes |
|---|---|---|---|---|
| S1 | `ScreenerService::run(query)` — equity screening via Yahoo | `fincept-qt/src/services/screener/ScreenerService.h/.cpp` | (a) Yahoo screener (Yahoo's server evaluates the filters) + (b) Local C++ (cache/dedup) | Input: `ScreenerQuery` — a predefined Yahoo screen, or custom criteria `{region, exchange, sector, industry, peer_group, filters[{field, op, value}]}`, sort field, count 1–250/page, offset. Output: `ScreenerResult` (title, description, `criteria_text` as evaluated by Yahoo, total matches in the Yahoo universe, columns + `ScreenerRow` per issuer: symbol, name, exchange, currency, market cap, PE, forward PE, beta, price, volume, etc., `as_of`, data delay). Cache: an identical query < 60 s old is answered from memory; an identical in-flight run is shared (one Python process, many listeners); the last result is kept as last-known-good when a refresh fails. Saved screens in `SettingsRepository`; hand-off to watchlist (`add_to_watchlist`). |
| S2 | `scripts/screener_data.py` — screener executor | `fincept-qt/scripts/screener_data.py` | (b) Python (called by `ScreenerService`) | Accepts JSON criteria, calls the Yahoo screener, returns the field catalogue (`fields`), rows, and snapshot-vs-live caveat. ⚠️ Argument/field details were not read line by line in this analysis — the field catalogue is loaded once per session via `load_catalog()`. |
| S3 | `AlgoScanner::scan()` — scan a universe with indicator conditions | `fincept-qt/src/algo_engine/AlgoScanner.h/.cpp` | (b) Local C++ (+ candle fetch via `CandleDataFetcher`) | Input: conditions (as in `ConditionEvaluator`), symbol list, timeframe, lookback days, AND/OR logic, `DataSource` (Auto/broker), `exchange_hint`. Output: `scan_complete` — `{success, total_scanned, condition_count, matches: [{symbol, price, prev_close, change_pct, bar_time, spark: [closes], bias: bullish/bearish/neutral, matched, conditions: [{indicator, field, operator, value, computed, met, bias, bias_reason, label}]}], errors}`. |
| S4 | `RealtimeScanRunner` / `ScanMonitor` — running scan + monitor | `fincept-qt/src/algo_engine/RealtimeScanRunner.h/.cpp`, `ScanMonitor.h/.cpp` | (b) Local C++ | Real-time scan over a live feed + monitor of conditions evaluated continuously. ⚠️ Trigger/interval details were not read in this analysis — read the headers before making them a specification. |
| S5 | QuantLib API — `analysis/valuation/screen` | `fincept-qt/src/screens/quantlib/QuantLibScreen_Data.cpp` | (a) External API | Server valuation-screen endpoint (one endpoint in the catalogue; parameters not verified). |

### 2.8 AI / Agent processing

| # | Function / API | File | Type | Input → Output / what it computes |
|---|---|---|---|---|
| A1 | `AgentService::run_agent()` / `run_agent_streaming()` / `run_agent_structured()` / `route_query()` / `execute_routed_query()` | `fincept-qt/src/services/agents/AgentService.h/.cpp`, `AgentService_Execution.cpp`, `AgentService_Discovery.cpp` | (b) Python (`scripts/agents/finagent_core/main.py` via `PythonRunner` / `QProcess` + stdin for large payloads) + (c) DataHub producer | Input: query + JSON config (model, tool policy). Output: `agent_result` (streaming JSON-lines for `run_agent_streaming`), `task_event` per step + DataHub publish `task:event:<task_id>` for Agentic Mode. `route_query()` picks an agent based on the query. Results are streamed as events; crash-resume via the SQLite `agent_tasks` table (running → paused). |
| A2 | `AgentService::start_task()` / `resume_task()` / `pause_task()` / `cancel_task()` / `delete_task()` / `list_tasks()` — Agentic Mode | `fincept-qt/src/services/agents/AgentService.h/.cpp`, `AgentService_Workflows.cpp` | (b) Python (`finagent_core/agentic/` — `TaskStateManager`, `ResumableTaskRunner`) + (c) DataHub | Input: query + config (including `tool_filter`, `allow_destructive_tools`, `agent_id`). Output: durable `task_id` + event per step; saved schedules keep running after restart (one recovery process at startup + due-time timer). Credentials/bridge tokens are never stored — printed fresh on each resume. |
| A3 | `AgentService::run_team()` — team agent execution | `fincept-qt/src/services/agents/AgentService.h/.cpp` | (b) Python (`finagent_core/super_agent.py`, `orchestrator`-style) | Input: query + `team_config`. Output: multi-agent collaboration result. ⚠️ Orchestration details (order, voting, synthesis) were not read in this analysis. |
| A4 | `AgentService::run_workflow()` / `workflow_types()` + `run_portfolio_analysis()` | `fincept-qt/src/services/agents/AgentService.h/.cpp` | (b) Python | Named workflows (listed in `workflow_types()`) + portfolio analysis (`analysis_type` + portfolio summary). |
| A5 | 37 agents — ⚠️ **CLAIM, not yet verified in code.** The README claims "37 trader/investor, economics, geopolitics agents". What is verified in code: the `fincept-qt/scripts/agents/` folder contains `TraderInvestorsAgent/configs/`, `EconomicAgents/configs/`, `GeopoliticsAgents/configs/` (+ README), `finagent_core/` (`core_agent.py`, `core_agent_stream.py`, `super_agent.py`, `persona_registry.py`, `persona_runtime.py`, `execution_planner.py`, `task_state.py`, `modules/`, `registries/`, `tools/`), `deepagents/` (`agent.py`, `orchestrator.py`, `subagents.py`, `cli.py`), `rdagents/` (`cli.py`, `loops.py`, `task_runner.py`, `mcp_server.py`). **The number 37 was not counted from config files in this analysis** — do not make that number a specification. |
| A6 | `AIQuantLabService::run_deep_agent()` — Deep Agent (LangGraph multi-agent) | `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h/.cpp` | (b) Python (`scripts/agents/deepagents/cli.py`) | Input: `{task, agent_type, thread_id, config (LLM block)}` — payload + LLM key via **stdin, not argv**. Output: deep-agent result via `request_finished`. Probe without an LLM: `deep_agent_check_status()` / `deep_agent_list_capabilities()` (whether the library is importable, agent type → subagents). |
| A7 | `AIQuantLabService::rd_agent_*` — RD-Agent (factor mining, model optimisation, quant research) | `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h/.cpp` | (b) Python (`scripts/agents/rdagents/cli.py`) | `rd_agent_start_factor_mining()` / `start_model_optimization()` / `start_quant_research()` / `get_task_status()` / `get_discovered_factors()` / `get_optimized_model()` / `list_tasks()` / `stop_task()` / `resume_task()` / `start_mcp_server(port 18765)`. One child process per task, JSON-lines progress, max 2 concurrent tasks, alive only during the application session. |
| A8 | MCP core tools — `ui_overview/ui_open/ui_snapshot/ui_act/ui_read/ui_wait/ui_screenshot/ui_workspace/ui_invoke/python/report` | `fincept-qt/src/mcp/core/CoreTools.h/.cpp`, `CoreToolCatalog.h/.cpp` | (c) MCP/internal | **11 tools** replace ~900 legacy per-screen tools. The agent operates the terminal like a human (see what is open, open a screen, read a control, click/type) + `python` (find/describe/run bundled analytic scripts as a background job) + `report` (Report Builder: list/outline/append/edit/refresh/export — each write action asks the user for approval first). Security per action, not per tool: `ui_act`/`ui_invoke`/`python` classify each step at runtime and ask for approval (dialog) before ordering, moving money, spending credits, deleting data, or running a sensitive script. Secret fields are never read/typed. The `ui_*` catalogue is ~8,5 KB (no round-trip discovery). Exposed to the in-app AI chat, the Python agent bridge, and external agents via `McpHttpServer` (Claude Code, Codex, Gemini CLI, Cursor, …). |
| A9 | `McpService` / `McpProvider` / `McpManager` + `McpHttpServer` + `ToolSchemaBuilder` + `SchemaValidator` | `fincept-qt/src/mcp/McpService.h/.cpp`, `McpProvider.h/.cpp`, `McpManager.h/.cpp`, `server/McpHttpServer.h/.cpp`, `server/McpServerEngine.h/.cpp` | (c) MCP/internal | Tool registration, async dispatch (`AsyncDispatch.h`, `JobRegistry`), schema validation (Gemini schema), approval (`server/ApprovalPolicy`, `CallApproval`, `ToolApprovalDialog`), token/run-token policy, self-test (`ToolSelfTest`, `McpServerSelfTest`). |
| A10 | LLM routing BYOK — `services/llm/` | `fincept-qt/src/services/llm/` (folder; files not read one by one) | (a) External API (OpenAI/Anthropic/Gemini/Groq/DeepSeek/OpenRouter/Ollama) | Provider routing + LLM profiles; tokens paid by the user. ⚠️ Model/parameter details were not verified in this analysis. Note: MyStockApp is NOT BYOK and does not make direct OpenAI API requests — see the MyStockApp decisions in `AGENTS.md` / `docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md`. |

### 2.9 Data processing / DataHub / QuantLab Python

| # | Function / API | File | Type | Input → Output / what it computes |
|---|---|---|---|---|
| D1 | `DataHub::subscribe/publish/request` + `Producer::refresh()` + `TopicPolicy` (TTL) | `fincept-qt/src/datahub/DataHub.h/.cpp`, `Producer.h`, `TopicPolicy.h` | (c) internal (not financial computation — **data-processing infrastructure**) | One-fetch/many-subscribers per topic; a subscriber receives the cached value directly when fresh + every subsequent publish; wildcard `market:quote:*`; per-topic errors + current error replay; retry backoff + last-known-good when a producer fails; `TopicStats` (subscribers, publishes, error streak, retry-after). This is the most important pattern to imitate in MyStockApp (pub/sub + TTL cache), not a computation function. |
| D2 | `DataNormalizationService::fetch_and_normalize()` / `normalize_raw()` | `fincept-qt/src/services/data_normalization/DataNormalizationService.h/.cpp` | (b) Local C++ + (a) provider fetch | Input: `DataMapping` (base URL + endpoint + Bearer/OAuth2/API-Key/Basic auth + headers + JSONPath + transform + schema). Output: `NormalizedRecord{normalized (valid, per schema), raw, errors, extracted_at, from_cache}` — raw fetch → JSONPath extraction + transform → schema validation → saved to the `normalized_data` table. Per-mapping TTL cache; `force_refresh` bypasses the cache. |
| D3 | `WorkflowService` / `WorkflowExecutor` / `ExpressionEngine` / `RiskManager` + nodes (Analytics, Agent, Trading, MarketData, Safety, ControlFlow, …) | `fincept-qt/src/services/workflow/WorkflowService.h/.cpp`, `WorkflowExecutor.h/.cpp`, `ExpressionEngine.h/.cpp`, `RiskManager.h/.cpp`, `nodes/*.h/.cpp` | (b) Local C++ (+ calls other services) | DAG executor + scheduled flows; analytics nodes (including the "Technical Indicators" node that calls `technicals::compute_single()`), agent nodes, trading nodes (with safety nodes + risk manager), market-data nodes, expression engine for formulas. ⚠️ Exact node list + execution semantics were not read one by one — read `NodeRegistry.h/.cpp` before making them a specification. |
| D4 | `AIQuantLabService` — Qlib | `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h/.cpp` | (b) Python (`fincept-qt/scripts/ai_quant_lab/qlib_*.py`) | `run_module()` generic + `run_backtest()`; `factor_get_library/data/calendar/instruments`, `feature_compute/select_by_ic/evaluate_expression`, `evaluation_ic/report/risk_metrics`, `strategy_create/portfolio_metrics`, `dataproc_list_processors/create_pipeline/process_data`, `reporting_ic_analysis/model_performance/cumulative_returns/risk_report/factor_quantiles`, `model_list/train/backtest/check_status`, `signals_get_data/factor_analysis/feature_importance`, `rolling_create_schedule/execute_retrain/list_schedules/preview_tasks/delete_schedule`, `meta_list_models/run_selection/create_ensemble/tune_hyperparameters/get_results`, `online_list_models/create_model/train/predict/performance`, `hft_create_orderbook/snapshot/market_making_quotes/detect_toxic/execute_order`, `train_rl_agent()`, `train_advanced_model()`. Scripts: `qlib_advanced_backtest.py`, `qlib_advanced_models.py`, `qlib_data_processors.py`, `qlib_datasets.py`, `qlib_evaluation.py`, `qlib_feature_engineering.py`, `qlib_high_frequency.py`, `qlib_meta_learning.py`, `qlib_online_learning.py`, `qlib_portfolio_opt.py`, `qlib_reporting.py`, `qlib_rl.py`, `qlib_rolling_retraining.py`, `qlib_service.py`, `qlib_strategy.py`, `qlib_universes.json`. |
| D5 | `AIQuantLabService` — GS Quant / Functime / Statsmodels / Fortitudo / GluonTS | `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h/.cpp` | (b) Python (wrappers in `fincept-qt/scripts/Analytics/`) | GS Quant: `gs_risk_metrics/portfolio_analytics/greeks/var_analysis/stress_test/backtest/statistics/component_var`. Functime: `functime_forecast/anomaly_detection/seasonality/metrics/confidence_intervals/stationarity`. Statsmodels: `sm_ols/arima/stationarity_tests/acf_pacf/granger_causality/descriptive/cointegration/rolling_ols/regime_switching/pca/decompose`. Fortitudo: see R10. GluonTS: `gluon_probabilistic_forecast/quantile_forecast/distribution_fit/evaluate_forecast/seasonal_naive`. |
| D6 | `scripts/Analytics/*` — Python analytics library | `fincept-qt/scripts/Analytics/` (listing) | (b) Python | Folders: `backtesting/`, `corporateFinance/`, `economics/`, `ffn_wrapper/`, `finanicalanalysis/` [sic], `fixedIncome/`, `fortitudo_tech_wrapper/`, `functime_wrapper/`, `gluonts_wrapper/`, `gs_quant_wrapper/`, `options/`, `portfolioManagement/`, `py_vollib_wrapper/`, `pypme_wrapper/`, `pyportfolioopt_wrapper/`, `quant/`, `statsmodels_wrapper/`, `technical_analysis/`; files: `financial_analysis_cli.py`, `quant_analytics_cli.py`, `quantstats_analytics.py`, `statsmodels_cli.py`. ⚠️ The contents of each wrapper were not read in this analysis — only folder/file names from the listing. |
| D7 | `scripts/strategies/*` — QuantConnect Lean templates | `fincept-qt/scripts/strategies/` (listing, ~200 files) | (b) Python (templates, not an engine) | Lean algorithm templates (QuantConnect): MA cross, RSI, MACD, Bollinger, options, universe/coarse-fine, risk framework, portfolio framework, ML (Keras/PyTorch/TensorFlow/scikit-learn), etc. **Only examples/regression tests** — the terminal does not execute Lean; terminal backtesting uses B1/B6. Do not make this list a MyStockApp strategy specification. |
| D8 | `EquitySentimentService::fetch_sentiment()` + `MarketSentimentService` — blended sentiment | `fincept-qt/src/services/equity/EquitySentimentService.h/.cpp`, `MarketSentimentService.h/.cpp` | (b) Local C++ + (a) optional Adanos | Input: symbol. Output: `EquitySentimentSnapshot` — blend of 3 signals: (1) news headline sentiment (GNews/yfinance → `NewsNlpService`, finance-tuned VADER), (2) price/technical momentum (aggregate rating from the Technicals tab), (3) Adanos Market Sentiment **only when an API key is configured**. Per-leg done flags + request id (stale callbacks are discarded when the symbol changes) + timeout (a dead Python leg does not leave the spinner hanging). |
| D9 | `news_nlp::*` — NER, geolocation, headline sentiment, translation | `fincept-qt/src/services/news/NewsNlpEngine.h/.cpp`, `VaderSentiment.h/.cpp`, `NewsNlpService.h/.cpp` | (b) Local C++ + (a) Google gtx (translation) & OSM Overpass (nearest infrastructure) | Input: article text ("<headline> <summary>"). Output: `EntityResult` (country, organisation, person, ticker), `ArticleGeo` (location + lat/lon + primary), `InfrastructureItem` (airport/military/power plant/port + distance km), `ArticleSentimentResult` (label BULLISH/BEARISH/NEUTRAL, score −1..1, confidence 0..1), `NewsSentimentResult` (engine "vader"|"lexicon", overall score, bullish/bearish/neutral counts, per-article). Pure functions over shared read-only tables — safe on any thread. |
| D10 | `cluster_articles()` / `get_breaking_clusters()` — news clustering | `fincept-qt/src/services/news/NewsClusterService.h/.cpp` | (b) Local C++ | Input: list of articles. Output: `NewsCluster{id, lead_article, articles, source_count, velocity (rising/stable/falling), sentiment, category, tier, latest_sort_ts, is_breaking}` + breaking subset. |
| D11 | `NewsAnalytics` / `NewsSignalDetector` / `NewsCorrelationService` / `NewsMonitorService` / `NewsTickerTagger` / `NewsLanguage` | `fincept-qt/src/services/news/NewsAnalytics.h/.cpp`, `NewsSignalDetector.h/.cpp`, `NewsCorrelationService.h/.cpp`, `NewsMonitorService.h/.cpp`, `NewsTickerTagger.h/.cpp`, `NewsLanguage.h/.cpp` | (b) Local C++ | News analytics, signal/deviation detection, news correlation, keyword monitoring, ticker tagging on text, language detection. ⚠️ Exact signatures were not read in this analysis — read the headers before making them a specification. |
| D12 | `PortfolioService` — valuation, lots, metrics, import/export | `fincept-qt/src/services/portfolio/PortfolioService.h/.cpp`, `PortfolioValuation.h/.cpp`, `PortfolioLots.h/.cpp`, `PortfolioService_Metrics.cpp`, `PortfolioService_Summary.cpp`, `PortfolioService_ImportExport.cpp` | (b) Local C++ | Holding valuation (price + FX to base currency), tax lots (FIFO/lots), summary + metrics, import/export (CSV). ⚠️ Lot-method & valuation-formula details were not read in this analysis. |
| D13 | `AlgoEngine` — strategy deployment orchestration | `fincept-qt/src/algo_engine/AlgoEngine.h/.cpp`, `DeploymentRunner.h/.cpp` | (b) Local C++ (+ paper/live execution) | `start_deployment()` / `stop_deployment()` (idempotent: kill flag → mark DB stopped → stop runner → watchdog verifies; if the runner does not respond, the feed is closed + the runner is force-detached) / `stop_all_live()` (Action Center kill switch) / `flatten_and_stop()` (close positions first via the normal exit path) / `pause/resume/remove_deployment()` / `metrics()` / `has_active_duplicate()`. `DeploymentRunner`: condition evaluation per bar/tick → order signal → `AlgoEngine::execute_order()` (paper: `pt_place_order`; live: broker + approval queue + fill confirmation from the order book — broker acceptance is **not** a fill). Paper fills at the next quote/bar (price + adverse slippage), matching the backtest. |
| D14 | `AlgoScanner` + `CandleDataFetcher` — universe scan | `fincept-qt/src/algo_engine/AlgoScanner.h/.cpp`, `CandleDataFetcher.h/.cpp` | (b) Local C++ + (a) candle fetch | See S3. |

### 2.10 Paper trading / simulated execution (processing, not get-info)

| # | Function / API | File | Type | Input → Output / what it computes |
| T1 | `pt_create_portfolio()` / `pt_place_order()` / `pt_fill_order()` / `pt_cancel_order()` / `pt_get_positions/orders/trades()` | `fincept-qt/src/trading/PaperTrading.h/.cpp` | (b) Local C++ (simulation, SQLite) | Input: portfolio (name, balance, default currency USD, leverage, margin mode, fee rate default 0,1 %, exchange), order (symbol, side, type, quantity, price, stop, reduce-only, exchange, product, source). Output: `PtPortfolio` / `PtOrder` / `PtTrade` / `PtPosition`. Rules: margin = trade value / leverage (per product: equity MIS 5x, CNC 1x, futures 10x, options 1x — OpenAlgo-style default); an order that fails margin/market-hours still **throws but first** saves the order with status "rejected" so it is visible in the order book; `pt_settle_intraday()` squares off all MIS positions at 15:30 IST (or catch-up when the app was closed at the cutoff); MIS→CNC product conversion in place (margin repricing). **India bias:** market hours IST (NSE/BSE 09:15–15:30, MCX 09:00–23:30, CDS 09:00–17:00); other exchanges (including crypto) are treated as always open — meaning for NYSE there is no market-hours enforcement. |
| T2 | `OrderMatcher::check_orders()` / `check_sl_tp_triggers()` / `set_sl_tp()` | `fincept-qt/src/trading/OrderMatcher.h/.cpp` | (b) Local C++ | Input: current price (`PriceData`) + pending orders. Output: fill events (`OrderFillEvent`) via callback. Touch-based fill rules (limit/stop/stop-limit); SL/TP trigger engine; delayed-price simulation: an order is only checked when placed at/on or before `printed_at_ms` (a price printed before the order existed never fills that order). |
| T3 | `SmartOrderEngine` / `OrderValidator` / `AccountManager` / `UnifiedTrading` / `StrategyPortfolio` | `fincept-qt/src/trading/SmartOrderEngine.h/.cpp`, `OrderValidator.h/.cpp`, `AccountManager.h/.cpp`, `UnifiedTrading.h/.cpp`, `StrategyPortfolio.h/.cpp` | (b) Local C++ (+ (a) broker when live) | Smart order routing, validation, account management, unified trading (live + paper), strategy portfolio. ⚠️ Rule details were not read in this analysis — and **live trading is outside the v1 MyStockApp scope**; only its validation + gate patterns are relevant. |
| T4 | `FnoDataBridge` / `FnoExecution` / `FnoLegResolver` / `FnoStrategyPreview` — F&O basket execution | `fincept-qt/src/algo_engine/fno/FnoDataBridge.h/.cpp`, `FnoExecution.h/.cpp`, `FnoLegResolver.h/.cpp`, `FnoStrategyPreview.h/.cpp` | (b) Local C++ (+ (a) broker when live) | Option-chain snapshot, leg pinning, strategy preview, multi-leg basket execution (paper: all legs to the paper portfolio — **never** to a broker, even on a live account; live: broker basket + rollback of already-filled legs when one leg fails). F&O = Indian market; relevance for US stocks/ETFs = **none in v1**. |

---

## 3) Detail per important function (input/output)

### 3.1 BacktestEngine — the strictest contract in the repo (B1)

```
run(candles: OhlcvCandle[], config: BacktestConfig) -> QJsonObject
  BacktestConfig {
    entry_conditions: JsonArray, entry_logic: "AND"|"OR",
    exit_conditions: JsonArray,  exit_logic: "AND"|"OR",
    stop_loss_pct, take_profit_pct, trailing_stop_pct: double (0 = off),
    initial_capital = 100000, position_size_pct = 100 (1..100, no leverage),
    timeframe = "1d", side = "BUY"|"SELL",
    costs: CostModel, risk_free_pct, periods_per_year (0 = from data),
    trading_days_per_year (0 = 252), symbol, venue, currency,
    warmup_bars = 50, include_bars = true,
    cancel: atomic<bool>*, progress: fn(int 0..100)
  }
```
Anti-look-ahead guarantees (in the header, not a README claim): signals are computed at the close of bar *i*,
filled at the open of bar *i+1* + slippage; stops are checked on the bar range (gap → fill at open); trailing
uses the extreme **before** the bar (conservative); take-profit = limit (no slippage, gap →
open); an entry that cannot afford 1 lot is **skipped and reported**, not silently discarded;
a short credits the sale proceeds + mark-to-market at close. This is a specification worth copying
as acceptance tests for the MyStockApp backtest engine.

### 3.2 ExecutionModel — one cost model for backtest AND paper (B3)

`CostModel{commission_pct, commission_per_unit, commission_per_order, commission_min/max,
buy_tax_pct, sell_tax_pct, slippage_bps, slippage_atr_frac, lot_size, borrow_pct_annual}`.
`fill()` returns the final price + fees + `slippage_cost`; `max_affordable_qty()` computes
the largest lot-rounded quantity that fits in cash (0 when even 1 lot does not fit). Per-market presets
are approximations — MyStockApp must use the US preset ($0 commission + SEC fee + slippage) and
state that assumption in the UI, not copy the IN preset.

### 3.3 Local valuation — DCF/DDM/RI + scores (V1–V7)

All inputs come from `fiscal_years()` (V8): revenue, gross profit, EBIT, net income, SG&A,
depreciation, OCF, total assets/liabilities, current assets/liabilities, retained earnings, long-term debt,
receivables, net PP&E, shares. DCF supports fade growth + unlevered mode (FCFF/WACC → EV).
DDM & residual income are for banks/insurers (no terminal value in RI). Scores: Altman Z/Z'',
Piotroski (9 tests), Beneish (8 variables, threshold −1,78). **Not one of them touches the
network** — all can be recomputed from statements already fetched.

### 3.4 Indicators — two implementations, pick one (I1–I3)

- `IndicatorEngine` (algo): ~24 indicators, used by strategy conditions + scanner + backtest.
  Parameters via JSON (`params`), field selectable (close/high/low/…).
- `TechnicalIndicators::compute_all` (equity): `ta` 0.11.0-style frame — pick this if MyStockApp
  wants results exactly matching the `ta` library (including its warm-up quirks).
- `EquityTechnicalMath`: indicators + **two-group technical rating** + resampling + beta/vol/drawdown.
  Its rating (MA vs oscillator, score −1..1) is a ready-made pattern for a "technical signal"
  summary on the research page.

### 3.5 Portfolio risk — TWR/XIRR + allocation (R2–R3)

TWR uses Modified Dietz with explicit flow-weighting rules (inflows at the start of the day,
outflows at the end of the day); periods with |r| > 25 % are flagged `suspect` but kept. XIRR over dated cash
flows (365,25-day year). 8-dimension allocation + HHI/effective-N/top-N. Minimum-observation
thresholds (20/5/365 days) prevent metrics from being shown from too-short data — a pattern
that must be imitated (do not show a Sharpe from 5 days of data).

### 3.6 QuantLib API — how to call it (not the formulas)

```cpp
// fincept-qt/src/services/quantlib/QuantLibClient.h
QuantLibClient::call(endpoint /* "pricing/bs/price" */, body /* QJsonObject */,
                     callback /* QuantLibCallback */) -> quint64 request_id
QuantLibClient::cancel(request_id)
is_get_endpoint(endpoint) / is_query_param_endpoint(endpoint)
transfer_timeout_seconds()
```
Responses are parsed from the envelope `{"success", "message", "data"}`; failures are classified
in `QuantLibAccess.h` (`NeedsPro 403 / OutOfCredits 402 / AuthRequired 401 / RateLimited 429 /
InvalidInput 400-422 / Network / Timeout / Blocked IP_BLOCKED / Server 5xx / Computation /
Cancelled`). Cache is used for reference data. **There is not a single QuantLib formula in this
repo** — everything is on the `api.fincept.in` server. If MyStockApp needs Black-Scholes etc., use
the local implementations P1–P8 (C++ → rewrite in Python) or an open Python library (e.g. QuantLib
Python, `py_vollib`), not this API.

### 3.7 Paper trading — order contract (T1–T2)

`pt_place_order(portfolio_id, symbol, side, order_type, quantity, price?, stop_price?,
reduce_only, exchange, product, source)` → `PtOrder` (including `margin_blocked`).
`OrderMatcher::check_orders(symbol, price, portfolio_id, printed_at_ms?, only_order_id?)`
→ fill event. SL/TP via `set_sl_tp()` + `check_sl_tp_triggers()`. Intraday settlement
15:30 IST. For MyStockApp US: change market hours to NYSE (09:30–16:00 ET), remove the
MIS/CNC concepts, default leverage 1x (no margin in v1 paper trading), $0 fees + small slippage.

### 3.8 MCP — 11 tools, not 40+ (A8)

| Tool | Category | Function |
|---|---|---|
| `ui_overview` | ui-read | What is open: windows, panels (+ref), dialogs, sign-in/lock, busy jobs |
| `ui_open` | navigation | Open any screen (optionally on a symbol); no arguments = list of screens |
| `ui_snapshot` | ui-read | One panel/dialog/window as one element per line, each control with a ref; `since="sN"` = only what changed |
| `ui_act` | ui-control | Click, type, select, check, press a button, scroll, edit a table cell, batch (set fields → run → wait → read results) |
| `ui_read` | ui-read | Full data of an element: table/list rows (text/JSON), text, options, chart series, web text |
| `ui_wait` | ui-read | Wait for text / state / dialog / idle / pause |
| `ui_screenshot` | ui-read | Image of a window/panel/element, optionally with ref labels |
| `ui_workspace` | navigation | Arrange panels & windows; save/load/delete layouts |
| `ui_invoke` | ui-control | Run a named terminal command (command bar, menu) |
| `python` | analytics | Find/describe/run bundled analytic scripts (background job) |
| `report` | (report) | Report Builder: list/outline (read); append/edit/refresh/export (each write asks for approval) |

---

## 4) What is NOT there / limitations

### 4.1 Not pure get-info — excluded from the tables above

Deliberately **excluded** (because they only fetch/display data): quotes/history
(`services/markets/`, `MarketDataRequests.h`), company profiles, raw financial statements,
SEC filings, raw news (RSS/API fetch), economic calendar, raw option chains (without IV/Greeks),
instrument/broker lists, crypto prices (Kraken/Hyperliquid WS), and all fetcher scripts
`fincept-qt/scripts/*_data.py` (FRED, World Bank, Yahoo, Polygon, etc. — hundreds of files, only
fetching data). If a function in §2 turns out to only call an API and pass its JSON through
without computing anything, it should move to this list — report it if found during further verification.

### 4.2 What is not in the repo (or not found in the files read)

| # | Item | Evidence / notes |
| 1 | **Local QuantLib (C++) library** | None. What exists is only an HTTP *client* to `api.fincept.in/quantlib/*` (`QuantLibClient.h`) + an endpoint catalogue (`QuantLibScreen_Data.cpp`). The README name "QuantLib Suite 18 modules" refers to the server API, not a library in the repo. |
| 2 | **Parameter optimisation engine in C++** | `BacktestEngine` only runs one configuration. Grid / walk-forward / Monte Carlo optimisation are **Python** provider phases (`BacktestingService` + `BacktestRunProtocol.h`) and their views in `Bt*View.cpp`. Do not look for `optimize()` in `algo_engine/`. |
| 3 | **Trained ML models / ready-to-use price predictions** | None. What exists: training *frameworks* (Qlib, RL, GluonTS, Functime, Statsmodels, Fortitudo, RD-Agent, Deep Agent) + Lean templates. All need data + training yourself + large resources. |
| 4 | **Multi-symbol / multi-strategy backtest in C++** | `BacktestEngine::run` = single-symbol. Multi-symbol only via the Python provider / Qlib / workflow. |
| 5 | **Ready-to-use US live trading for MyStockApp** | Brokers in the repo: 16+ brokers mostly Indian (Zerodha, Groww, Angel One, Fyers, Upstox, Dhan, Kotak, IIFL, Motilal, Shoonya, AliceBlue, FivePaisa, Samco, Flattrade, ICICI Direct, Paytm, Tradejini, MetaAPI) + Alpaca, IBKR, Saxo, Tradier (global). No Indonesian broker; Alpaca/Tradier/IBKR are US candidates, but their adapters are C++ and tied to the desktop architecture. **Live trading is outside v1 MyStockApp.** |
| 6 | **US market hours & products in paper trading** | `PaperTrading` uses IST + MIS/CNC products + OpenAlgo India leverage. NYSE is treated as "always open" (`pt_is_market_open()`). Must be adapted, not copied. |
| 7 | **Agent count = 37** | ⚠️ **CLAIM.** Only the config folder structure is verified (`TraderInvestorsAgent/`, `EconomicAgents/`, `GeopoliticsAgents/`, `finagent_core/`, `deepagents/`, `rdagents/`). The number 37 was not counted from files in this analysis. |
| 8 | **"40+ MCP tools"** | ⚠️ **CLAIM / does not match the code.** `CoreTools.h` states 11 core tools replace ~900 legacy per-screen tools. The 40+ figure probably counts external MCP servers / other provider tools — not verified as internal tools of this repo. |
| 9 | **"41 modules / 6 desks" & Enterprise pricing** | ⚠️ **Enterprise CLAIM** (see `02-FinceptTerminal.md` §2.1). Not open-source code in this repo. |
| 10 | **Point-in-time / survivorship-bias-free dataset** | ⚠️ **Enterprise CLAIM** (per the README). The open-source repo shows no such dataset; backtests use candles as-is (survivorship & look-ahead risk is the user's responsibility). |
| 11 | **Details of `optimize_portfolio_weights.py`, workflow nodes, and each `scripts/Analytics/*` wrapper** | Not read line by line in this analysis (only service headers + folder listings). Marked ⚠️ on the relevant rows — read those files before making them a specification. |

### 4.3 Architecture limitations affecting reuse

- **AGPL-3.0-or-later (strong copyleft).** See `02-FinceptTerminal.md` §7: imitate patterns/formulas/feature lists, **do not copy** Fincept C++/Python code into MyStockApp. Formulas (Black-Scholes, DCF,
  Altman, etc.) are general knowledge — implementing from scratch with the same references
  (Haug, Hull, Gatheral) is the way.
- **Python via `QProcess` subprocess** (cold start 0,5–1,5 s per call, max ~3 concurrent processes
  — `ARCHITECTURE.md` §10). On the web, Python analytics must be a persistent service
  (API/worker pool), not spawn per call.
- **40+ `::instance()` singletons** and **stringly-typed EventBus** (acknowledged weaknesses in
  `ARCHITECTURE.md` §10) — do not imitate them.
- **QuantLib API credits**: a Free account pays 1 credit per basic-tier endpoint call and
  is blocked (403) for standard/pro/enterprise; Pro $10/month = 0 credits. Do not build
  MyStockApp on this API without an account + a credit budget.
- **Data is not Fincept's** (`README.md`): redistributing licensed exchange data to the public
  needs an exchange licence — applies even more strictly to the web than to a personal desktop.

---

## 5) Relevance for MyStockApp (P0 / P1 / not)

Priorities: **P0** = v1 foundation · **P1** = after v1 is stable · **P2** = backlog/experiments ·
**Not** = do not carry over.

| # | Fincept function (source) | Proposed MyStockApp module | Priority | Web adaptation notes |
|---|---|---|---|---|
| 1 | `BacktestEngine` + `PerformanceMetrics` + `ExecutionModel` (B1–B3) | **Backtesting** — engine + metrics + costs | P0 | Rewrite in Python (persistent FastAPI service). Copy the anti-look-ahead *contract* + metric definitions as acceptance tests. Initial capital $100,000, US costs ($0 commission + slippage). |
| 2 | `IndicatorEngine` + `TechnicalIndicators` + `EquityTechnicalMath` (I1–I3) | **Technical indicators** (in Research & Backtesting) | P0 | One implementation only (pick `ta`-compatible if you want to match the `ta` library, or `IndicatorEngine` if you want JSON parameters). Two-group technical rating → signal summary. |
| 3 | DCF/DDM/RI + Altman/Piotroski/Beneish + `fiscal_years()` (V1–V8) | **Equity Research — Valuation & Scores** | P0 | Compute locally from statements (Yahoo/SEC). Show assumptions + source of each number; Beneish/Altman as scores, not verdicts. |
| 4 | TWR/XIRR + Sharpe/Sortino/drawdown + allocation/HHI (R2–R3) | **Portfolio — Performance & Risk** | P0 | TWR/XIRR from NAV snapshots + flows; imitate the minimum-observation thresholds (20/5/365 days). |
| 5 | `ScreenerService` + Yahoo screener (S1–S2) | **Screener** | P0 | JSON criteria + 60 s cache + last-known-good. US universe (NYSE/NASDAQ). Save presets per user. |
| 6 | News sentiment: VADER + clustering + sentiment blend (D8–D11) | **News — Sentiment & Clusters** | P0 | Finance-tuned VADER + clustering + breaking detection; blend news + technicals (no Adanos in v1). |
| 7 | `PaperTrading` + `OrderMatcher` + `PositionManager` (T1–T2, R6) | **Paper Trading** | P0 | $100/month virtual DCA contribution (adapted from Fincept's $100,000 virtual portfolio), market/limit/stop orders, SL/TP, 1x margin, NYSE hours, daily settlement. Not MIS/CNC/IST. |
| 8 | `DataHub` pub/sub + TTL + last-known-good (D1) | **DataHub web** (foundation of all modules) | P0 | Event bus + server cache (Redis/DB) per topic `market:*`, `news:*`, `portfolio:*`; one fetch per (symbol, source). |
| 9 | `DataNormalizationService` (D2) | **Data Connectors — normalisation** | P0 | JSONPath + transform + schema validation per connector; store raw + normalised. |
| 10 | `ConditionEvaluator` + `AlgoScanner` (B5, S3) | **Rule-based Scanner / Alerts** | P1 | JSON conditions (indicator + operator + crossing) + universe scan; alerts first, automatic execution much later. |
| 11 | `PortfolioAnalyticsService`: quantstats / Monte Carlo / ffn (R4–R5, V10) | **Portfolio — Advanced Analytics** | P1 | Persistent Python service (not subprocess per call). Bootstrap/GBM Monte Carlo for the portfolio. |
| 12 | `optimize_weights()` PyPortfolioOpt + `portopt_run()` Qlib/Fortitudo (O1–O2) | **Portfolio — Optimisation** | P1 | Min-variance / max-Sharpe / risk-parity / Black-Litterman; show assumptions (expected return = historical mean, noisy). |
| 13 | MCP 11 tools + per-action approval (A8–A9) | **AI Agent — tool surface** | P1 | The MyStockApp agent calls backend tools (quote, screener, backtest, paper order) — not operating the UI. Approval required for paper orders & data deletion. |
| 14 | `AgentService` + finagent_core + Deep Agent + RD-Agent (A1–A7) | **AI Agent — multi-agent research** | P1 | Pattern: router → agent → tools → cited synthesis; durable tasks + crash-resume; credentials not stored. Agent count is set by need, not by the claim of 37. |
| 15 | `BacktestingService` Python: optimize / walk-forward / Monte Carlo (B6–B9) | **Backtesting — Optimisation & Validation** | P1 | Grid optimisation + walk-forward (efficiency ≥ 50 %) + Deflated Sharpe + PBO + plateau. This is the anti-overfitting discipline from ML-for-Trading — align with document 05-ML-for-Trading. |
| 16 | `AIQuantLabService`: Qlib / GS Quant / Functime / Statsmodels / GluonTS / RL (D4–D5) | **QuantLab** (separate lab) | P2 | Resource isolation + compute quotas; start from Qlib backtest + feature IC, not all wrappers at once. |
| 17 | `WorkflowService` DAG + nodes (D3) | **Automation / Workflow** | P2 | Web node editor + scheduler; safety nodes + risk manager required before trading nodes. |
| 18 | Local pricing: BSM/Greeks/IV, SVI, option strategies, scenarios, curves (P1–P8) | **Derivatives — basics** | P2 | Start from BSM + Greeks + IV + simple strategy payoffs (US equity options, multiplier 100). SVI & exotics later. |
| 19 | QuantLib API `api.fincept.in/quantlib/*` (P10, R8, O4, V9) | **(Not carried over as a dependency)** | Not | Too broad, closed server, tiered/credited. Use local implementations (P1–P8) or open Python libraries. The endpoint catalogue is used only as a coverage *checklist* (what exists), not as an API to call. |
| 20 | Fixed income / swap / CDS / XVA / Basel / IFRS9 / `physics` / `economics` (QuantLib API) | **(Not carried over)** | Not | Outside the US stocks+ETFs universe & v1. |
| 21 | Indian F&O, 16 Indian brokers, MIS/CNC, IST (T4, §4.2.5–6) | **(Not carried over)** | Not | Replace with US brokers (Alpaca/Tradier/IBKR — evaluated separately) if live trading ever enters scope; v1 has no live trading. |
| 22 | Lean templates `scripts/strategies/*` (D7, O5) | **(Not carried over)** | Not | Only QuantConnect example/regression tests, not the terminal engine. |
| 23 | Geopolitics/maritime/HDX/ACLED, relationship map, M&A | **(Not carried over in v1)** | P2 / ✂️ | See `02-FinceptTerminal.md` §8 — review again after P1. |

### 5.1 Suggested build order (from Fincept processing)

1. **P0 — computation foundation:** web DataHub + normalisation → indicators + rating → DCF valuation/scores →
   portfolio risk (TWR/XIRR) → screener → news sentiment → backtest (B1–B3) → paper trading
   (T1–T2). All local functions, deterministic, no paid APIs.
2. **P1 — depth:** portfolio optimisation → quantstats/Monte Carlo → walk-forward + Deflated
   Sharpe/PBO → scanner/rules → MCP tool surface + research agent (A1–A4, A8).
3. **P2 — differentiation:** QuantLab (Qlib/RL) → workflow DAG → basic derivatives (BSM/IV/payoff).

---

## 6) Sources & verification trail

- `FinceptTerminal/fincept-qt/src/algo_engine/` — `BacktestEngine.h`, `IndicatorEngine.h`,
  `PerformanceMetrics.h`, `ExecutionModel.h`, `CandleAggregator.h`, `ConditionEvaluator.h`,
  `PositionManager.h`, `RiskLimits.h`, `AlgoEngine.h`, `DeploymentRunner.h`, `AlgoScanner.h`,
  `fno/*` (listing).
- `FinceptTerminal/fincept-qt/src/services/equity/` — `EquityValuationModels.h`,
  `EquityTechnicalMath.h`, `TechnicalIndicators.h`, `EquitySentimentService.h`,
  `EquityResearchService.h` (file name; contents not detailed).
- `FinceptTerminal/fincept-qt/src/services/portfolio/` — `PortfolioAnalyticsService.h`,
  `PortfolioPerformance.h`, `PortfolioAllocation.h` (+ `PortfolioService*.cpp/h`, `PortfolioLots.h`,
  `PortfolioValuation.h` — listing).
- `FinceptTerminal/fincept-qt/src/services/options/` — `OptionPricing.h`, `DerivativesPricing.h`,
  `ExoticPricing.h`, `StrategyMath.h`, `ScenarioMath.h`, `VolSurface.h`, `RatesMath.h`
  (+ `OptionModels.h`, `CreditMath.h`, `BookMath.h`, `StrategyAnalytics.h` — listing).
- `FinceptTerminal/fincept-qt/src/services/screener/ScreenerService.h`,
  `fincept-qt/src/services/backtesting/BacktestingService.h`, `BacktestRunProtocol.h`,
  `fincept-qt/src/services/quantlib/QuantLibClient.h`, `QuantLibAccess.h`,
  `fincept-qt/src/services/ai_quant_lab/AIQuantLabService.h`,
  `fincept-qt/src/services/agents/AgentService.h`,
  `fincept-qt/src/services/news/` (`NewsNlpEngine.h`, `NewsClusterService.h`, etc. — listing),
  `fincept-qt/src/services/data_normalization/DataNormalizationService.h`,
  `fincept-qt/src/services/workflow/` (listing),
  `fincept-qt/src/datahub/DataHub.h`,
  `fincept-qt/src/mcp/core/CoreTools.h`, `CoreToolCatalog.h`,
  `fincept-qt/src/trading/PaperTrading.h`, `OrderMatcher.h`, `OrderRiskGate.cpp` (file head).
- `FinceptTerminal/fincept-qt/src/screens/quantlib/QuantLibScreen_Data.cpp` — catalogue
  `module_endpoints()` (18 modules) + `endpoint_examples()` (read up to ~line 750; the rest of the file
  contains further example bodies — endpoint counts per module in §2.6 are estimates from
  the catalogue read, not line-by-line counts).
- `FinceptTerminal/fincept-qt/src/screens/backtesting/` — `BtMonteCarloView.cpp`,
  `BtWalkForwardView.cpp`, `BtOptimizeView.cpp` (file-head comments + thresholds).
- `FinceptTerminal/fincept-qt/scripts/` — listings of `scripts/`, `scripts/agents/`,
  `scripts/ai_quant_lab/`, `scripts/Analytics/`, `scripts/strategies/` (file names only).
- `FinceptTerminal/docs/ARCHITECTURE.md`, `README.md` — only for claim context (37 agents,
  40+ MCP tools, 41 Enterprise modules) marked ⚠️ CLAIM in this document.
- **What was not done:** no `exec`/terminal/git/build, `rea` was deleted and is not needed
  (so it was not run), no repo files were changed, no other files were touched. Python files (`*.py`) were not read
  in full except via the C++ service headers that call them — the details of each Python script
  need further reading before being made a specification.

---

*This document maps FinceptTerminal's processing functions at header/contract level
(input → output → formula/rule). Before any function is implemented in MyStockApp,
read the relevant `.cpp` file for edge behaviour (edge cases, rounding, minimum-data thresholds)
and write the implementation from scratch — do not port AGPL code.*
