# 03 — MyStockApp Features and Priorities

> Priorities: **P0** = MVP (v1) · **P1** = after the MVP is stable · **P2** = later.
> The "Source" column shows the repo the pattern comes from — it does not mean the code is copied.
> The "Path" column shows **where the feature runs**: `Agent` = triggered & executed via the AI agent (chat/tools), `Web` = shown/done on the visualisation web. The web executes no program at all except watchlist CRUD.
> Updated 2026-11-27: universe **US stocks + ETFs**, use **personal (1 user)**. Documents are in English; the UI is in English; interaction with the user is in Bahasa Indonesia.

## Summary per source (from `docs/reverse-engineering/`)

| Repo | Most valuable features to imitate |
|---|---|
| TradingAgents | Multi-agent research, strict citations, skill playbooks, deterministic compute, headless JSON |
| FinceptTerminal | Dashboard/widgets, DataHub, screener, portfolio, paper trading, QuantLib analytics, node editor (P2) |
| freqtrade | Backtesting, hyperopt, dry-run, FreqUI/WebUI, Telegram/RPC (pattern), money management, plotting |
| FinRL | Train-test-trade pipeline, Gym envs, ensemble, indicators + VIX/turbulence, Alpaca paper trading (pattern) |
| FinRL-Trading (FinRL-X) | Weight-centric strategy pipeline (Select → Allocate → Time → Risk), `bt` backtesting + benchmarks, ML stock selection, local-first data cache, Pydantic config |
| ML-for-Trading | Evidence boundary, walk-forward CV, DSR, triple-barrier labels, cost model, HRP/Kelly, MLOps/kill switch |

## Feature matrix

### A. Data, Dashboard & Screener (visualisation web + agent tools)

| # | Feature | Priority | Path | Source | Notes |
|---|---|---|---|---|---|
| A1 | Price dashboard + candlestick charts + indicators (US stocks & ETFs) | P0 | Web (display) | Fincept, freqtrade | Charts + volume + MA/RSI/MACD |
| A2 | Watchlist — CRUD: add/remove assets, create/change/delete watchlists, like Yahoo Finance | P0 | **Web (CRUD via API)** | Fincept | The only write from the web |
| A3 | Screener for US stocks & ETFs (fundamental + technical) | P0 | Agent (run) + Web (display) | Fincept | Filters: market cap, PE, ROE, momentum, RSI; universe S&P 500 / Nasdaq / ETFs |
| A4 | Issuer/ETF page: profile, financial statements, news | P0 | Web (display) | TradingAgents, Fincept | Data from provider + SEC filings |
| A5 | Data from Yahoo Finance + cache (DataHub) | P0 | Agent (tools) | Fincept | Yahoo Finance only (D4, validated AAPL/SPY/QQQ) |
| A6 | News & sentiment (aggregation) | P1 | Agent + Web (display) | Fincept, ML4T Ch10 | FinBERT/simple sentiment first |
| A7 | Relationship map / sectors | P2 | Web (display) | Fincept | Visualisation of issuer relationships |
| A8 | Maritime/geopolitics/M&A analytics | — (cut) | — | Fincept | Outside the v1 focus |
| A9 | IDX / Indonesian stocks | — (cut) | — | — | Decided out of v1 |

### B. AI Research — the centre of the system (TradingAgents as the main pattern)

| # | Feature | Priority | Path | Source | Notes |
|---|---|---|---|---|---|
| B1 | Natural-language research chat + numbered citations | P0 | **Agent** | TradingAgents | Required: every number has a source. This is the user's main interaction path (in Bahasa Indonesia) |
| B2 | Specialist agents: equity, macro, quant, risk | P0 | Agent | TradingAgents | Each with a separate context |
| B3 | Skill playbooks: issuer snapshot, earnings review, DCF, relative valuation, technical analysis | P0/P1 | Agent | TradingAgents | Skills = Markdown instructions + tools, not hardcode |
| B4 | Export research as PDF/Markdown | P0 | Agent | TradingAgents | Results shown on the web |
| B5 | Sessions + memory + resume conversation | P1 | Agent | TradingAgents | History shown on the web (read-only) |
| B6 | Plan mode (agent proposes a plan first) | P1 | Agent | TradingAgents | |
| B7 | RAG over SEC filings | P1 | Agent | ML4T Ch22 | Grounding in the original documents (SEC EDGAR, US) |
| B8 | Multi-agent debate / adversarial | P2 | Agent | ML4T Ch24 | |

### C. Backtesting & Strategies (run by the agent, results shown on the web)

| # | Feature | Priority | Path | Source | Notes |
|---|---|---|---|---|---|
| C1 | Event-driven backtest + costs + slippage | P0 | **Agent** | freqtrade, ML4T Ch16 | Not vectorised-only. The web only shows the report |
| C2 | Full metric report: Sharpe, Sortino, Calmar, drawdown, win rate, profit factor, expectancy | P0 | Agent + Web (display) | freqtrade, FinRL | + trade list & equity curve |
| C3 | Rule/indicator-based strategies (templates) | P0 | Agent | freqtrade IStrategy | The user asks the agent, can pick/edit parameters via chat |
| C4 | Walk-forward validation + evidence boundary | P0 | Agent | ML4T | The main differentiator of MyStockApp — required |
| C5 | Deflated Sharpe + overfitting checks | P0 | Agent | ML4T | Shown in the report, not hidden |
| C6 | Hyperopt / parameter optimisation (Optuna) | P1 | Agent | freqtrade, ML4T | With anti-overfit guards |
| C7 | Triple-barrier labels + feature engineering | P1 | Agent | ML4T Ch7–9 | For the Strategy Lab |
| C8 | Backtest plotting (candles + indicators + trades) | P1 | Web (display) | freqtrade | |
| C9 | Look-ahead & recursive bias check | P1 | Agent | freqtrade | Automatic in the pipeline |

### D. Paper Trading & Portfolio (run by the agent, shown on the web)

| # | Feature | Priority | Path | Source | Notes |
|---|---|---|---|---|---|
| D1 | Paper trading — **DCA simulation, $100/month virtual**: $100 virtual contribution added each month from a $0 starting balance, used to buy the user-chosen stock(s)/ETF(s); tracks total contributed, shares, average cost, current value, P&L | P0 | **Agent** | freqtrade dry-run, Fincept | No real money, no lump-sum virtual balance. Buys are requested via the agent (or scheduled monthly, see D5) |
| D2 | Portfolio: allocation, P&L, sector exposure | P0 | Web (display) | Fincept | Covers both portfolios, shown separately (see D7) |
| D3 | Risk: VaR/CVaR, drawdown, manual kill switch | P0 | Agent | Fincept, ML4T Ch19 | Kill switch = stop paper trading (via the agent) |
| D4 | Portfolio construction: MVO, HRP, Kelly | P1 | Agent | ML4T Ch17 | |
| D5 | Scheduled monthly DCA buys (automatic $100/month purchase on the chosen date) + accelerated DCA simulation (replay past months with historical prices, so results do not need a year of waiting) | P0 (schedule) / P1 (accelerated replay) | Agent | freqtrade | The monthly contribution date is configurable (default: 1st of the month) |
| D6 | Live broker trading | P2 (or never) | — | freqtrade, Fincept, FinRL | Not in v1; the agent does not place live orders |
| D7 | **Real Portfolio Tracker: manual entry of real holdings (ticker, shares, average cost, purchase date) + CSV import via the agent; current value, unrealised/realised P&L, allocation, sector exposure, risk — tracking only** | P0 | Agent (entry/import) + Web (display + holdings CRUD, data only) | Fincept (portfolio pattern), Yahoo Finance prices | **Separate ledger from D1 paper trading — shown separately, numbers never mixed. No broker connection, no order placement, no live trading.** Added 2026-11-27 at the user's request |

### E. ML / DRL — Strategy Lab (run by the agent)

| # | Feature | Priority | Path | Source | Notes |
|---|---|---|---|---|---|
| E1 | Tabular models: gradient boosting (LightGBM/XGBoost) | P1 | Agent | ML4T Ch12 | Strong baseline, fast to train |
| E2 | Train-test-trade pipeline + model registry | P1 | Agent | FinRL, ML4T | |
| E3 | DRL agents (PPO/SAC/TD3/A2C/DDPG) | P1 | Agent | FinRL | As a lab, not auto-trading |
| E4 | Ensemble + rolling window | P1 | Agent | FinRL | |
| E5 | Deep time-series (PatchTST/iTransformer, etc.) | P2 | Agent | ML4T Ch13 | Needs GPU + large data — GPU via Google Colab via colab-cli |
| E6 | Causal ML (Double ML, BSTS) | P2 | Agent | ML4T Ch15 | |
| E7 | Adaptive FreqAI / auto-retrain | P2 | Agent | freqtrade | |
| E8 | RL execution / deep hedging | P2 | Agent | ML4T Ch21 | |

### F. Platform (single-user)

| # | Feature | Priority | Path | Source | Notes |
|---|---|---|---|---|---|
| F1 | Single-user auth + API key management (encrypted) | P0 | Backend | Fincept (pattern) | 1 user, no registration/multi-user. Yahoo Finance needs no key; no BYOK LLM key (D5) |
| F2 | Run registry / experiment tracking | P0 | Agent + Backend | ML4T | Every run can be repeated |
| F3 | Notifications (email/in-app; Telegram optional) | P1 | Agent | freqtrade | Telegram as a pattern, not required |
| F4 | Read API + watchlist CRUD (for the web); Agent Tools API (server-side only) | P0 | Backend | freqtrade RPC | This API separation is binding — see `02-ARSITEKTUR-MyStockApp.md` |
| F5 | Visual node editor | P2 | — | Fincept | |
| F6 | Multi-user / teams, SSO/RBAC, selling | — (cut) | — | Fincept Enterprise | **Not a target** — personal use |

## MVP user stories (P0) — examples

1. "As an investor, I ask the agent about AAPL, then see its chart + indicators on the web and read the AI research summary with sources, so I understand it before buying."
2. "As a trader, I ask the agent to backtest an MA-cross strategy for SPY over the last 2 years, then see Sharpe, drawdown, and costs on the web — not just the return."
3. "As a beginner, I ask the agent to set up $100/month DCA paper trading into SPY, then see each month's $100 contribution, the shares bought, my average cost, and my P&L — without fear of losing money."
4. "As a user, I can CRUD watchlists of US stocks/ETFs on the web, like Yahoo Finance, without running any program from the web."
5. "As a researcher, I can repeat the exact same backtest from the run log and get the same result."
6. "As an investor with real holdings, I enter my real portfolio (ticker, shares, average cost, purchase date) and see its current value, P&L, and allocation on the web — separately from my $100/month DCA paper-trading portfolio, with no broker connection and no order placed."

## MVP acceptance criteria

- All P0 items above work end-to-end: the agent executes, the web displays.
- The web calls no execution endpoint at all; the only write from the web is watchlist CRUD.
- Backtests show: metrics, costs, assumptions, and validation warnings.
- AI answers show citations; answers without a source are marked as opinion/estimate.
- Paper trading never touches real money / live broker APIs.
- The run registry records config + data version + code version for every backtest.
- The Real Portfolio Tracker (D7) and the paper-trading portfolio (D1) are separate ledgers, labelled separately on the web and in agent answers; their numbers are never mixed. The tracker never places orders and never connects to a broker.
