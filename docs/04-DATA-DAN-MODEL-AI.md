# 04 — Data and AI Model for MyStockApp

> Updated 2026-11-27: universe **US stocks + ETFs only** (IDX out of v1). All data/ML execution goes through **agent tools**, not through the web.

## Data sources

### Principles

- **One Data Service** for all modules (Fincept DataHub pattern): fetch once, use many times, cache with TTL. The Data Service is called by **agent tools** (and scheduled jobs), not by the web.
- Price data is stored as **Parquet** (fast, compressed); metadata and relational data in Postgres.
- Every dataset is recorded: provider, download date, date coverage, frequency, and version.

### Provider

| Provider | For | Cost | Notes |
|---|---|---|---|
| **Yahoo Finance** (via `yfinance` / direct chart API) | OHLCV of US stocks & ETFs, basic indicators | Free | The only data provider decided for v1 (D4). No API key. Rate limits and data quality need watching; used by FinRL & TradingAgents |

> **US validation (2026-11-27, direct Yahoo chart API — not `yfinance`, which is not installed):** AAPL, SPY, and QQQ each returned 1,255 daily points over 5 years (2021-11-26 to 2026-11-25), 0 empty closes, USD. Last closes: AAPL $355.58 (exchange NMS), SPY $716.70 (PCX), QQQ $633.93 (NGM). The last data date is 2026-11-25 because 26 Nov was the Thanksgiving holiday and the check ran before the US market opened that day (half-day session). This is enough for 2–5 year backtests in Phase 1. Rate limits, corporate actions (splits/dividends), and tickers beyond AAPL/SPY/QQQ still need checking when the Phase 1 Data Service is built.
>
> Premium providers (Polygon / FMP / Tiingo) and Alpaca are **not** part of v1; adding one is a new decision. FRED / World Bank / IMF (macro) and SEC EDGAR (filings, for RAG + fundamental research) are possible later additions (P1), also by new decision — not decided now.
>
> **IDX:** out of v1 per the user decision of 2026-11-27. No IDX validation is kept.

### Data types

- **Market:** daily OHLCV (MVP), intraday if needed (P1). Universe: US stocks (e.g. S&P 500, Nasdaq) + ETFs (SPY, QQQ, VOO, etc.).
- **Fundamental:** financial statements, ratios (PE, PBV, ROE, DER), dividends.
- **Macro:** Fed interest rates, inflation, VIX.
- **Alternative (P1+):** news, sentiment, SEC filings.
- **Turbulence / regime:** indicators of extreme market conditions (FinRL pattern: VIX + turbulence index).

## Indicators & features

### Standard technical indicators (P0, deterministic)

MACD, RSI, Bollinger Bands, SMA/EMA, ATR, Stochastic, OBV/volume, CCI, DX/ADX. Computed by agent compute tools, displayed on the web.

### ML features (P1, ML4T Ch8–9 pattern)

- 5 price-feature families: momentum, reversal, volatility, liquidity, microstructure.
- Structural & cross-instrument features, macro & calendar context.
- Model-based features: Kalman, GARCH, HMM regime, spectral (Fourier/wavelet).
- Feature selection with robustness testing — drop features that only look good in the training sample.

### Labels (P1)

- Forward-return, **triple-barrier** (profit-taking / stop-loss / time), trend-scanning — ML4T Ch7 pattern.
- Avoid labels that leak (look-ahead).

## Models

| Family | When used | Pattern source | Run by |
|---|---|---|---|
| Linear (Ridge/Lasso/Elastic Net) | Baseline — every other model must beat it | ML4T Ch11 | Agent (ML tools) |
| Gradient boosting (LightGBM/XGBoost/CatBoost) | Tabular — usually strongest, fast to train | ML4T Ch12 | Agent (ML tools) |
| Deep time-series (PatchTST, iTransformer, TSMixer, TCN, Mamba) | When there is enough data & a GPU | ML4T Ch13 | Agent (ML tools) |
| Latent factor (PCA/IPCA, autoencoder) | Factors & allocation | ML4T Ch14 | Agent (ML tools) |
| DRL (PPO, SAC, TD3, A2C, DDPG) | Strategy Lab — timing & allocation, not auto-trading in v1 | FinRL | Agent (ML tools) |
| LLM (research, not price prediction) | Chat research, summaries, SEC-filing RAG | TradingAgents | **AI Agent (centre)** |
| Causal ML (Double ML, BSTS) | Test whether an effect is real, not a spurious correlation | ML4T Ch15 | Agent (ML tools) |

**Rules:** the LLM is **not** used to predict prices directly. The LLM is used for research, summaries, and explanations — numbers are calculated by deterministic modules. **The web never runs any model.**

## Honest backtesting (mandatory)

This is what sets MyStockApp apart. Every backtest — run by the agent at the user's request — must satisfy:

1. **Evidence boundary** — exploration/tuning data is separate from confirmation data. Tune in one period, do the final evaluation in another period that has not been touched.
2. **Walk-forward CV (purged + embargo)** — not a single train/test split. Train → test → step forward, repeatedly.
3. **Costs are counted** — commission, spread, slippage, tax (where relevant, US). Show the breakeven cost.
4. **No look-ahead bias** — features & labels only use data available at the time; automatic checks (freqtrade lookahead-analysis pattern).
5. **Deflated Sharpe Ratio + multiple-testing checks** — the more strategies tried, the higher the evidence bar (ML4T pattern).
6. **Complete report** — Sharpe, Sortino, Calmar, max drawdown, win rate, profit factor, expectancy, trade list, equity curve, and assumptions. The report is shown on the web.
7. **Mandatory baseline** — compare against buy-and-hold / an index (e.g. SPY; FinRL pattern: vs DJIA & MVO).

If any of these fails, the report shows a clear warning — it does not hide it.

## Strategy Lab (P1) — flow (via agent)

```
Data → Features/Labels → Train → Walk-forward validation → Holdout evaluation
   → (pass?) → Paper trading → (still good?) → Consider live (P2)
   → (fail?) → Record in the registry, do not delete silently
```

- Training runs as an **async job** (not in a web request, not synchronously in chat) — it can take hours; the agent reports when it finishes.
- GPU training goes via **Google Colab via colab-cli**, not on the cloud VM (1.5 vCPU / 6 GB RAM, no GPU assumed).
- Model registry: model version, config, metrics, artefacts.
- Drift detection + circuit breaker: if live/paper performance worsens, the strategy is paused automatically (ML4T Ch26 pattern).
- Retrain/pause/retire: explicit, recorded decisions.

## AI research — how it works (TradingAgents pattern)

- **Main agent** plans the question → **specialist agents** (equity, macro, quant, risk) → **deterministic compute** calculates the numbers → answer with **citations**.
- **Skills** = Markdown playbooks (e.g. "earnings review", "DCF") the user can add.
- **Limits:** time & token limits per question. The agent runs in the user's own harness (agy, Claude, OpenCode — D5); the app itself makes no LLM API calls and holds no LLM key.
- **What the AI does not do:** place live orders, promise returns, or claim facts without a source.

## Data governance & quality

- **Third-party libraries are fine if they run locally/offline.** The six `ml4t-*` libraries from ML-for-Trading (`ml4t-data/engineer/models/diagnostic/backtest/live`) are external PyPI packages, not in the source repo — that is acceptable (decided 2026-11-27). The rule is: a library may be used if it computes locally and does **not** send the user's data to an external server. Any library that uploads data (e.g. a hosted LLM/ML API call) is not allowed — see D5 in `07-KEBUTUHAN-DAN-KEPUTUSAN.md` (no direct LLM API requests). Data fetching itself goes only to the approved provider (Yahoo Finance, D4).
- Check data: missing, duplicates, corporate actions (splits/dividends), survivorship bias (universe changes over time).
- Point-in-time correctness for fundamentals: use only data that was actually available on that date.
- Do not train a model on data already used for model selection (selection leakage).
