# 11 — Reverse Engineering: FinRL-Trading / FinRL-X (AI4Finance-Foundation/FinRL-Trading)

> **Document status:** Planning only — **do not code yet**.
> This document is the result of read-only reading (plain file viewing only; no
> execution, installation, git/package-manager commands, or `rea`) of the local
> repo `~/workspace/MyStock/FinRL-Trading`.
> All claims are referenced to files/paths in that repo.
> Language: English.
> **MyStockApp context:** personal use, 1 user only; US stocks + ETFs only; AI agent + web app where the web is visualisation only; v1 = stock research + backtesting + paper trading as a **DCA simulation, $100/month virtual**, no live trading. Data provider: **Yahoo Finance only**. No BYOK, no direct LLM API requests. GPU training, if needed, runs on Google Colab via colab-cli.

---

## 1. Identity

| Attribute | Description |
|---|---|
| **Name** | **FinRL-X** (the project in the repo is branded **FinRL-X**; the repo/package is **FinRL-Trading**) |
| **Source repo** | `https://github.com/AI4Finance-Foundation/FinRL-Trading` |
| **Local location** | `~/workspace/MyStock/FinRL-Trading` |
| **Developer / owner** | AI4Finance Foundation; `setup.py` names the author **FinRL LLC** (`author="FinRL LLC"`, `author_email="contact@finrl.ai"`) |
| **Short description** | Per `README.md`: *"FinRL-X is a next-generation, AI-native quantitative trading infrastructure"* — *"not just a library — it is a full-stack trading platform engineered around modularity, reproducibility, and production-readiness, supporting everything from ML-based stock selection and professional backtesting to live brokerage execution."* Its stated purpose is a **deployment-consistent trading system that unifies data processing, strategy composition, backtesting, and broker execution through a weight-centric interface**. |
| **Version** | **2.0.2** in `setup.py` (`version="2.0.2"`, `name="finrl_trading"`) — but **`2.0.0`** in `src/config/settings.py` (`FinRLSettings.version = "2.0.0"`) and in `.env.example` (`VERSION=2.0.0`). Version strings are inconsistent (see §7). |
| **Licence** | **Apache License 2.0** — `LICENSE` (full Apache 2.0 text) and the licence badge in `README.md` ("Apache License 2.0 — see LICENSE"). **Conflict:** `examples/README.md` ends with *"This project is licensed under the MIT License."* The Apache 2.0 text in `LICENSE` + `setup.py` (`License :: OSI Approved :: Apache Software License`) is the stronger evidence; treat the examples/README line as an error, and verify before reusing code. See §8. |
| **Language / stack** | **Python ≥3.11** (`setup.py`: `python_requires=">=3.11"`, classifiers Python 3.11/3.12; `Dockerfile`: `FROM python:3.11-slim`). Core: pandas ≥2.0, NumPy, scikit-learn, SciPy, LightGBM, XGBoost, `bt` (backtesting), Pydantic v2 + pydantic-settings, SQLAlchemy, SQLite, Streamlit, yfinance, alpaca-py, openai, pandas-market-calendars, finnhub; torch optional. Full list in `requirements.txt` / §2.3. |
| **Local clone size** | **133 MB** (shallow clone, per assignment data). A large part of that is bundled data: `data/finrl_trading.7z` plus `data/fundamental_data_full.csv` (see §4.4). |
| **How to install** | `pip install -r requirements.txt` then `pip install -e .` (`README.md` Quick Start; `setup.py` console scripts `finrl`, `finrl-dashboard`, `finrl-backtest`, `finrl-trade`), or `pip install finrl-trading` from PyPI (badge in `README.md`: `https://pypi.org/project/finrl-trading/`). Docker: `Dockerfile` + `docker-compose.yml`. One-command runner: `./deploy.sh --strategy adaptive_rotation --mode backtest|single|paper`. |
| **Reference publication** | *"FinRL-X: An AI-Native Modular Infrastructure for Quantitative Trading"*, arXiv:2603.21330, PAKDD 2026 workshop (DMO-FinTech) — Yang, Zhang, She, Liao, Zhang. BibTeX in `README.md` § "Citation". |

### 1.1 What FinRL-Trading is — and how it differs from classic FinRL

Classic FinRL (`~/workspace/MyStock/FinRL/`, v0.3.8, profile `04-FinRL.md`) is a **DRL research framework**: three coupled layers (market environments → DRL agents → applications), Gym environments, a hand-rolled backtest, and basic Alpaca paper trading. Its own README directs new/production users to FinRL-X / FinRL-Trading. **This repo is that successor — it now exists in `~/workspace/MyStock/`, so the caveat in `04-FinRL.md` §1.1 ("FinRL-Trading does not exist here") no longer applies.**

The differences are architectural, not just incremental. `README.md` § "Evolution from FinRL" and § "Migration from FinRL":

| Aspect | Classic FinRL (v0.3.8) | FinRL-Trading / FinRL-X (v2.0.2) |
|---|---|---|
| **Paradigm** | DRL-only | "AI-Native": ML selection + DRL allocation + LLM-ready (GPT sentiment) |
| **Architecture** | Coupled 3-layer monolith | Decoupled modular layers under `src/` |
| **Core interface** | Gym state/action spaces (`StockTradingEnv`) | **Weight-centric contract**: every strategy outputs a target portfolio weight vector `w_t` |
| **Strategy pipeline** | Train one DRL agent end-to-end | Composable pipeline `w_t = R(T(A(S(X))))` — **S**elect → **A**llocate → **T**ime → **R**isk overlay; each stage is swappable without touching the rest |
| **Data** | 14 manual processors, `DataProcessor` dispatches only 4 | One `DataSourceManager` + `FMPFetcher` (FMP first, SQLite cache, offline mode); README *claims* auto-select Yahoo / FMP / WRDS, but see §4.3 — only FMP is implemented as a fetcher class |
| **Backtesting** | Hand-rolled loops + pyfolio | **`bt` library** engine + multi-benchmark comparison + transaction-cost models |
| **Live trading** | Basic Alpaca paper trading | **Multi-account Alpaca** + pre-trade risk checks + order logging + performance analyser |
| **Configuration** | `config.py` + `config_tickers.py` (plain Python, keys as `"xxx"` placeholders) | **Type-safe Pydantic `BaseSettings` + `.env`** (`src/config/settings.py`, `.env.example`) |
| **Web UI** | None (CLI + notebooks) | **Streamlit dashboard** (`src/web/app.py`, port 8501) with Live Trading page |
| **Target users** | Researchers & students | Quants / institutions / production (per classic FinRL's README) — but see §7: the code is still research-grade in places |
| **Licence** | MIT (code), FinRL trademark of FinRL LLC | **Apache 2.0** (per `LICENSE`/`setup.py`) |

Migration map from `README.md`:

```
finrl/meta/data_processor.py        →  src/data/data_fetcher.py
finrl/train.py                      →  strategy.generate_weights()
finrl/trade.py                      →  TradeExecutor.execute_portfolio_rebalance()
config.py + config_tickers.py       →  src/config/settings.py (Pydantic + .env)
gym.Env subclassing                 →  BaseStrategy.generate_weights()
```

**The single most important design idea to understand is the weight-centric contract.** Every strategy — equal weight, mean-variance, minimum variance, DRL allocator, KAMA timing, adaptive rotation, ML stock selection — produces the same output: a portfolio weight vector. That one contract is what lets the same weights flow identically through backtesting (`bt`) and live/paper execution (Alpaca), and what makes stages composable (e.g. swap equal-weight → DRL allocator without touching the risk overlay). MyStockApp should imitate this contract, not the DRL agents themselves.

**Implication for MyStockApp:** this repo is the **production-oriented successor** the classic FinRL README pointed to, and it is now available locally. It is the best source in `~/workspace/MyStock/` for three things MyStockApp needs: (1) the weight-centric strategy/backtest/execution contract, (2) a `bt`-based backtest engine with benchmarks and cost models, and (3) a Pydantic + `.env` configuration pattern. It is **not** a drop-in backend: it still assumes Alpaca + FMP keys, executes live trades from its web UI, and its DRL code still depends on the classic `finrl` package (see §3.5/§7).

---

## 2. Architecture

### 2.1 Top-level layout

```
FinRL-Trading/
├── README.md                    # FinRL-X overview, architecture, results, quick start
├── ML_STOCK_SELECTION.md        # ML stock-selection spec (y_return, point-in-time rules)
├── LICENSE                      # Apache 2.0
├── setup.py                     # finrl_trading 2.0.2, console scripts, extras (dev/docs/web/ml/database)
├── requirements.txt             # pinned-minimum dependencies
├── Dockerfile / docker-compose.yml / .dockerignore
├── deploy.sh                    # one-command runner (backtest | single | paper)
├── .env.example                 # all settings incl. multi-account Alpaca
├── data/                        # finrl_trading.7z, fundamental_data_full.csv,
│                                #   sp500_historical_constituents.csv
├── docs/trading_calendar_guide.md
├── examples/                    # FinRL_Full_selection.ipynb, FinRL_universe_portfolio.ipynb,
│                                #   compare_cost_models.ipynb, realtime_stock_price.ipynb,
│                                #   weight_allocation_guide.md, README.md, data/
├── figs/                        # FinRL_X_Framework.png, All_Backtests_v2.png,
│                                #   DRL_Timing_Backtest.png, Paper_Trading.png,
│                                #   Sector_Rotation_Standalone.png
└── src/
    ├── main.py                  # CLI: dashboard | backtest | trade | data | config
    ├── config/settings.py       # Pydantic settings (DB, Alpaca, WRDS, FMP, OpenAI, ...)
    ├── data/                    # data_fetcher.py, data_processor.py, data_store.py,
    │                            #   trading_calendar.py, backfill/fix scripts
    ├── backtest/backtest_engine.py   # bt-powered BacktestEngine
    ├── strategies/              # base_strategy.py, ml_strategy.py, rl_model.py,
    │                            #   fundamental_portfolio_drl.py, adaptive_rotation/,
    │                            #   execution_engine.py, universe_manager.py, ...
    ├── trading/                 # alpaca_manager.py, trade_executor.py,
    │                            #   performance_analyzer.py
    ├── tools/dashboard.py
    ├── utils/                   # (logging utils etc. — see §11)
    └── web/app.py               # Streamlit dashboard
```

Entry points (`src/main.py::main`, argparse): `python src/main.py dashboard|backtest|trade|data|config`. Console scripts from `setup.py`: `finrl`, `finrl-dashboard`, `finrl-backtest`, `finrl-trade` → `src.main:main*`.

### 2.2 The weight-centric pipeline (the core idea)

From `README.md` § "About":

```
w_t = R_t( T_t( A_t( S_t( X_{≤t} ) ) ) )

S = stock selection      (which stocks, e.g. ML fundamental scoring, top-25% Nasdaq-100)
A = portfolio allocation (how much of each, e.g. equal weight / mean-variance / DRL PPO-SAC)
T = timing adjustment    (when to be in/out, e.g. KAMA trend overlay)
R = portfolio-level risk overlay (caps, stop-loss, regime de-risking)
```

Each transformation is **contract-preserving**: input and output are both weight vectors, so any module can be swapped (equal-weight → DRL allocator) without touching the rest, and the same weights flow identically through backtesting and live execution. This is the repo's answer to classic FinRL's coupling problem.

Concrete implementations of the stages (all verified in code):

| Stage | Implementation | File |
|---|---|---|
| **S — Selection** | `MLStockSelectionStrategy` — supervised ML (Random Forest / Gradient Boosting / linear models) scores fundamentals, picks top quantile per sector bucket; `ml_bucket_selection.py`, `group_selection_by_gics.py`, `universe_manager.py` | `src/strategies/ml_strategy.py`, `ml_bucket_selection.py` |
| **A — Allocation** | Equal weight (`EqualWeightStrategy`), mean-variance / minimum-variance (PyPortfolioOpt `EfficientFrontier`), DRL allocator (PPO/SAC via classic FinRL `DRLAgent` + `StockPortfolioEnv`) | `src/strategies/base_strategy.py`, `fundamental_portfolio_drl.py`, `rl_model.py` |
| **T — Timing** | KAMA (Kaufman adaptive) trend overlay; adaptive-rotation regime detection (26-week trend + VIX, fast risk-off on 3-day shock) | `src/strategies/tsmomsignal.py`, `adaptive_rotation/market_regime.py` |
| **R — Risk overlay** | `apply_risk_limits()` in `MLStockSelectionStrategy` (max 10% per stock, max 30% per sector, iterative redistribution + renormalisation); adaptive-rotation `RiskManager` (trailing/absolute stop-loss, cooldown); `TradeExecutor` pre-trade checks (max order value, max turnover, min order size) | `src/strategies/ml_strategy.py`, `adaptive_rotation/risk_manager.py`, `src/trading/trade_executor.py` |

Three use cases from the paper, implemented as compositions of this pipeline (`README.md` § "Strategies"):

1. **Portfolio Allocation Paradigms** — equal weight vs mean-variance vs minimum variance vs DRL allocator vs KAMA timing, all under the unified weight interface.
2. **Rolling Stock Selection + DRL** — quarterly selection of top-25% Nasdaq-100 stocks via ML fundamental scoring + DRL portfolio allocation; "strict no-lookahead semantics".
3. **Adaptive Multi-Asset Rotation** — walk-forward-safe rotation (see §3.4).

### 2.3 Stack (from `requirements.txt` + `setup.py`)

| Group | Libraries |
|---|---|
| Data/ML | `numpy>=1.24`, `pandas>=2.0`, `scikit-learn>=1.3`, `scipy>=1.11`, `lightgbm>=4.0`, `xgboost>=2.0` |
| Visualisation | `matplotlib>=3.7`, `plotly>=5.15`, `seaborn>=0.12` |
| Web | `streamlit>=1.28` |
| Data sources / trading | `yfinance>=0.2`, `requests`, `python-dotenv`, `alpaca-py>=0.13`, `finnhub>=2.4.19` |
| LLM / NLP | `openai>=1.40` (GPT sentiment on news) |
| Calendar | `pandas-market-calendars>=4.3` (NYSE schedule) |
| Backtesting | `bt>=1.2` |
| Config / DB | `pydantic>=2.5`, `pydantic-settings>=2.1`, `sqlalchemy>=2.0`, `lxml` (for `pandas.read_html`) |
| Optional (setup extras `ml`) | `torch>=2.0`, `gymnasium>=0.29`, `stable-baselines3>=2.1` — **note:** `setup.py::read_requirements()` explicitly **excludes** `torch` and `tensorflow` from the default install |
| Dev / docs | `pytest`, `black`, `flake8`, `mypy`, `sphinx` (+ `sphinx-rtd-theme`) |
| **Notably absent from `requirements.txt`** | `finrl` (classic) — yet `src/strategies/rl_model.py` and `fundamental_portfolio_drl.py` import it (see §3.5); `pypfopt` (PyPortfolioOpt) — imported by `fundamental_portfolio_drl.py` but not listed; `pyyaml` — the adaptive-rotation configs are YAML (`AdaptiveRotationConf_v1.2.1.yaml`) but no YAML loader dependency is declared. These are real dependency gaps (see §7). |

No `tests/` directory was found in the top-level listing, although `setup.py` declares a `dev` extra with `pytest`/`pytest-cov`/`pytest-asyncio`. Test coverage, if any, was not verified in this read.

---

## 3. Complete Features + Advantages

### 3.1 Data layer — `src/data/`

| File | Role |
|---|---|
| `data_fetcher.py` | `FMPFetcher` (Financial Modeling Prep) + `DataSourceManager` + convenience functions `fetch_price_data()`, `fetch_fundamental_data()`, `fetch_sp500_tickers()`, `fetch_news()`, `get_sp500_members_at_date()`, `get_all_historical_sp500_tickers()`. Standardises everything into WRDS-style columns (`gvkey`, `datadate`, `tic`, `prccd`/`prcod`/`prchd`/`prcld`, `cshtrd`, `adj_close`, `ajexdi`). |
| `data_processor.py` | `DataProcessor` — CSV in/out processing: clean fundamentals/prices (drop duplicates, `prccd > 0`, `ajexdi > 0`, `adj_price = prccd / ajexdi`), engineer features (profit margin, quarterly price growth, 4-quarter rolling volatility, daily returns), drop columns with >50% missing, fill the rest with sector medians. |
| `data_store.py` | `DataStore` — SQLite persistence (`data/finrl_trading.db`): tables `price_data`, `fundamental_data`, `sp500_components_details`, `raw_payloads`, `news_articles`, `news_fetch_log`; incremental fetch (only missing date ranges), raw-payload caching, news-range tracking. Cache TTL 24 h, max 1,000 MB (`DataSettings`). |
| `trading_calendar.py` | Trading-calendar helpers (`get_missing_trading_days`, `consolidate_date_ranges`, `get_trading_days_set`) built on `pandas-market-calendars` (NYSE); used to avoid fetching incomplete days and to align signals to trading days. See `docs/trading_calendar_guide.md`. |
| `backfill_historical_sp500.py`, `fetch_and_store_fundamentals.py`, `fill_recent_yreturn.py`, `fix_adj_close.py` | One-off / maintenance scripts for backfilling S&P 500 history, fundamentals, `y_return`, and adjusted closes. |

Key data-layer behaviours verified in `data_fetcher.py`:

- **Local-first / offline mode.** `FMPFetcher.offline_mode = not bool(api_key)`. When offline (or when the requested range is already cached and fresh — fundamentals are considered fresh if the latest stored date is within 3 months of the request), no network call is made; the SQLite store answers. Price fetching computes missing ranges per ticker (bulk, then per-ticker fallback with `ThreadPoolExecutor`) and only fetches those ranges from FMP.
- **Incomplete-day guard.** `get_price_data()` checks the NYSE calendar: if `end_date` is today and the market has not closed yet, it shifts `end_date` back one day.
- **Point-in-time membership.** `get_sp500_members_at_date(target_date)` reads `data/sp500_historical_constituents.csv` and picks the latest snapshot with `date <= target_date`; `get_all_historical_sp500_tickers()` returns every ticker that was ever in the S&P 500 since 2015-01-01. `dateFirstAdded` is carried through the pipeline so a ticker is only tradable after it joined the index.
- **News + GPT sentiment.** `FMPFetcher.get_news()` fetches FMP news with local caching and missing-range tracking, and — when `analyze_sentiment=True` and an OpenAI key is configured — calls GPT (`gpt-4o-mini` by default) per article. The prompt and the system message are in **Chinese** (`"请阅读以下新闻并判断整体情绪是 positive、neutral 还是 negative。仅返回 JSON…"`, system: `"你是一名金融新闻情绪分析助手，只输出JSON。"`), temperature 0.1, max 60 tokens, body truncated to 1,500 chars; the result (`sentiment` ∈ positive/neutral/negative + confidence) is written back to the `news_articles` table.

### 3.2 Backtesting — `src/backtest/backtest_engine.py` (`bt`-powered)

| Element | Detail |
|---|---|
| Config | `BacktestConfig(start_date, end_date, rebalance_freq='Q', initial_capital=1_000_000.0, transaction_cost=0.001, benchmark_tickers=['SPY','QQQ'], cost_model=None, volatility_window=20, integer_positions=True)` |
| Engine | `BacktestEngine.run_backtest(strategy_name, price_data, weight_signals)` — aligns weight signals to the trading calendar (forward-fill, drop tickers without prices, renormalise rows to sum 1), builds a `bt.Strategy` (`RunAfterDate` → `RunOnDate` → `SelectThese` → `WeighTarget` → `Rebalance`), runs `bt.run()`, rescales portfolio values to `initial_capital`, and returns a `BacktestResult`. |
| Costs | Two paths: legacy flat commission `abs(q) * p * transaction_cost` (default 0.1% per trade), or a `bt.core.CostModel` (e.g. Almgren-Chriss) fed with volume (`cshtrd`) and 20-day realised-volatility frames built by `_build_volume_volatility()`. `examples/compare_cost_models.ipynb` compares them. A comment warns `bt`'s integer-share allocator can fail to converge with non-zero commissions above ~$100M notional — hence `integer_positions` can be set `False`. |
| Metrics | `_calculate_comprehensive_metrics()`: total return, annual return (CAGR), annual volatility, max drawdown, Sharpe, Sortino, skewness, kurtosis — from `bt`'s result object, with a daily-based backfill (`_backfill_short_period_metrics`) when the sample is under a year or `bt` returns NaN, plus monthly metrics (return/volatility/Sharpe/Sortino). |
| Benchmarks | `_get_benchmark_metrics()` runs a buy-and-hold `bt` backtest for each of SPY and QQQ over the same period (same cost-model path, "apples-to-apples") and returns full metric dicts per benchmark; `BacktestResult.to_metrics_dataframe()` puts strategy + benchmarks in one comparison table. |
| Plotting | `plot_results()`: 2×2 figure — portfolio value, return distribution, drawdown, rolling 252-day Sharpe. |
| Multi-strategy | `run_multiple_backtests(strategies, price_data, weight_signals, config)` runs several strategies and returns `{name: BacktestResult}`. |
| **Gap** | `BacktestResult.weights_history` and `BacktestResult.trades` are **empty DataFrames** — the code comments say "bt handles this internally". There is no trade-level audit trail in the result object. |

### 3.3 ML stock selection — `src/strategies/ml_strategy.py` + `ML_STOCK_SELECTION.md`

This is the repo's most carefully specified piece, and the most directly useful for MyStockApp's Strategy Lab. `ML_STOCK_SELECTION.md` states the working database as **22,909 records, 715 tickers, 64 columns (2015-Q2 ~ 2026-Q1)** and ranks picks per sector bucket (growth_tech, cyclical, real_assets, defensive) with **7 competing ML models**.

- **The label — `y_return` (CRITICAL SPEC 1).** `y_return[i] = ln(next_trade_price / this_trade_price)` — the quarterly log return measured at *trade* prices, not quarter-end prices. The chain is `datadate → tradedate → actual_tradedate → trade_price → y_return`, where `tradedate = datadate + 2 months` (Q1 03-31 → 06-01, Q2 06-30 → 09-01, Q3 09-30 → 12-01, Q4 12-31 → 03-01 next year), because a report is not public at quarter-end. The doc explicitly lists the wrong approaches (using `adj_close_q[t+1]/adj_close_q[t]`, or quarter-end prices) and requires a pre-run verification query: recompute expected `y_return` from `trade_price`, assert zero mismatches >0.0001 and zero `y_return = 0` (frozen price = delisted ticker). `data_fetcher.py::get_fundamental_data()` implements the same idea: it fetches one extra quarter of prices, computes forward log returns, and fills the last quarter's `y_return` from price data near the next quarter-end.
- **Point-in-time universe (CRITICAL SPEC 2).** Every training and inference sample must pass the same S&P 500 membership check at its date; the doc states the three principles (membership as of the trade date, no future constituents, same check in train and inference). This is the same anti-survivorship/look-ahead discipline as classic FinRL's `is_member`, but specified far more rigorously here.
- **Models.** `MLStockSelectionStrategy` uses scikit-learn `RandomForestRegressor`, `GradientBoostingRegressor`, `LinearRegression`, `Ridge`, `Lasso` (imports in `ml_strategy.py`); `rl_model.py` also uses `XGBRegressor` and `LGBMRegressor` for the sector return-prediction path. Validation uses `train_test_split` and `TimeSeriesSplit`; evaluation metrics are MSE/R²/MAE/explained variance. `ML_STOCK_SELECTION.md` says 7 models compete per bucket (the exact 7th-model list was not enumerated in the files read — see §7).
- **From scores to weights.** `generate_weights()` supports `prediction_mode='single'` and `weight_method='equal'` (default) or `'min_variance'` (covariance over a lookback — 8 quarters of `adj_close_q`, or 252 days of daily prices — via `scipy.optimize.minimize`). `apply_risk_limits()` then enforces the config caps (max 10% per stock, max 30% per sector) with iterative redistribution and renormalisation.
- **Features.** The fundamental record built by `get_fundamental_data()` carries ~64 columns: EPS/BPS/DPS, current/quick/cash ratios, receivables turnover, debt ratio, debt-to-equity, P/E, P/S, P/B, ROE, net income ratio, plus ~40 more from the FMP ratios endpoint (gross/operating/EBITDA margins, asset/fixed-asset/inventory/payables turnover, leverage, interest coverage, FCF/OCF per share, PEG, EV multiple, dividend yield/payout, solvency ratio) and filing/accepted dates. `data_processor.py` adds profit margin, quarterly price growth, and 4-quarter rolling price volatility.

### 3.4 Adaptive rotation — `src/strategies/adaptive_rotation/` (v1.2.1)

The only strategy registered in `deploy.sh` (`STRATEGIES="adaptive_rotation|...AdaptiveRotationConf_v1.2.1.yaml|...run_adaptive_rotation_strategy.py"`; a v1.2.2 config also exists). `AdaptiveRotationEngine.run(price_data, as_of_date)` returns `(weights, audit_log)`; the `AuditLog` dataclass records the full decision trace (date, data summary, regime, group strength, ranking, exceptions, portfolio, risk) as JSON — an explainability feature worth imitating.

| Module | Role |
|---|---|
| `config_loader.py` / `AdaptiveRotationConf_v1.2.1.yaml` | YAML-driven parameters (versioned configs) |
| `data_preprocessor.py` | `get_data_as_of_date()` — point-in-time data cut |
| `market_regime.py` | `detect_market_regime()` — slow regime (26-week trend + VIX) + fast risk-off (3-day shock) |
| `group_strength.py` | Group returns / Information Ratio vs QQQ benchmark |
| `intra_group_ranking.py` | `IntraGroupRanker` — residual momentum with robust Z-scores |
| `exception_framework.py` | `ExceptionDetector` — robust handling of data exceptions |
| `risk_manager.py` | `RiskManager`, `PositionState` — trailing stop-loss, absolute stop-loss, cooldown periods |
| `portfolio_builder.py` | `PortfolioBuilder`, `PortfolioWeights` — incl. cash weight and regime state |
| `walk_forward.py` | Walk-forward evaluation |
| `utils/robust_stats.py`, `utils/calendar_utils.py` | Robust statistics, calendar helpers |

Strategy logic (per `README.md` Use Case 3): three asset groups (Growth Tech, Real Assets, Defensive), **max 2 active per week**; group selection by Information Ratio vs QQQ; intra-group ranking by residual momentum; weekly (full) rebalance + daily monitoring for fast risk-off and stop-loss adjustments.

### 3.5 DRL allocation — `src/strategies/rl_model.py` + `fundamental_portfolio_drl.py`

**This is not a new DRL implementation — it reuses classic FinRL.** Both files import from the classic package:

```python
from finrl.agents.stablebaselines3.models import DRLAgent
from finrl.meta.env_portfolio_allocation.env_portfolio import StockPortfolioEnv
from finrl.meta.preprocessor.preprocessors import data_split, FeatureEngineer
from finrl import config
```

`rl_model.py::run_models(df, date_column, trade_date, env_kwargs, testing_window=4, max_rolling_window=44)` builds a `StockPortfolioEnv`, trains **A2C (50,000 timesteps), PPO (80,000), DDPG (50,000)** — TD3 and SAC have `train_td3`/`train_sac` functions but are commented out in `run_models` ("remove td3 and sac model") — then evaluates each on the test window and keeps the best by cumulative return. `fundamental_portfolio_drl.py` adds PyPortfolioOpt (`EfficientFrontier`, `CovarianceShrinkage`, `expected_returns`) as a classical baseline, a global seed setter (`set_global_seed(42)`, CuDNN deterministic), atomic CSV/JSON writes, and a progress file (`results/progress.json`). It also monkey-patches `DRLAgent.DRL_prediction` with a `_safe_DRL_prediction` that always returns account/action memories even if the vectorised env ends early.

**Consequences:** (1) the DRL path only works if the classic `finrl` package is installed alongside — and `finrl` is **not** in `requirements.txt` (see §2.3); (2) `rl_model.py` uses deprecated/removed pandas APIs — `DataFrame.append()` and `.ix` (`daily_price_pivot.ix[...]`, `df_predict.append(...)`) — which fail on pandas ≥2.0, the very version `requirements.txt` demands (`pandas>=2.0.0`). The DRL code is therefore the least runnable part of the repo as cloned. MyStockApp must not treat it as a working component (see §6/§7).

### 3.6 Trading / execution — `src/trading/`

| File | Role |
|---|---|
| `alpaca_manager.py` | `AlpacaManager`, `create_alpaca_account_from_env()`, `create_multiple_accounts_from_config()` — multi-account Alpaca integration (see §4.2). **Reading caveat:** this file contains a non-UTF-8 byte (offset 15461) and could not be read as text at all in this analysis — its contents below the import level are **not verified**; only its interface as used by `trade_executor.py`, `performance_analyzer.py`, and `web/app.py` was observed. |
| `trade_executor.py` | `TradeExecutor`, `ExecutionConfig`, `ExecutionResult`. `execute_strategy()` (generate weights → weights-to-orders → risk checks → execute → portfolio before/after → log) and `execute_portfolio_rebalance(target_weights)` (delegates to `AlpacaManager.execute_portfolio_rebalance`). Pre-trade risk checks: max order value $100,000, max portfolio turnover 0.5, min order size $100, execution timeout 300 s, order logging to `./logs/orders`. |
| `performance_analyzer.py` | `get_portfolio_history()` (Alpaca equity/P&L history), `get_benchmark_data()` (SPY/QQQ via `fetch_price_data`), `compute_performance_metrics()` (total/annual return, annual volatility, Sharpe with 2% risk-free rate, max drawdown; 252 trading days/year), `run_multi_account_performance()` (per-account metrics/plots). |

`deploy.sh` modes: `--mode backtest` (default 2023-01-01→2024-12-31, weekly Friday rebalance `FREQ=W-FRI`), `--mode single` (signal for one date, no trading), `--mode paper` (generate today's signal + execute on Alpaca paper; `--dry-run` previews orders without executing; `--account NAME` selects the Alpaca account). Live trading is a configuration change away (Alpaca base URL) — there is no separate "live" mode flag; the code path is the same.

### 3.7 Web UI — `src/web/app.py` + `src/tools/dashboard.py`

A **Streamlit** dashboard (`st.set_page_config(page_title="FinRL Trading Dashboard")`, port 8501) with sidebar pages **Overview, Data Management, Strategy Backtesting, Live Trading, Portfolio Analysis, Settings**. It imports the backtest engine, the trade executor, and `create_alpaca_account_from_env` directly — i.e. **the web UI can trigger live trading** (the "Live Trading" page). This is the opposite of MyStockApp's model (web = visualisation only) and must not be copied (see §6). A small observed bug: `display_quick_stats()` calls `st.metric("Storage Used", ".1f")` — a literal format string instead of a value.

### 3.8 Configuration — `src/config/settings.py` (Pydantic)

`FinRLSettings` composes ten `BaseSettings` groups, all overridable by `.env` (prefixes `DB_`, `APCA_`, `WRDS_`, `FMP_`, `OPENAI_`, `DATA_`, `STRATEGY_`, `TRADING_`, `WEB_`, `LOG_`); secrets use `SecretStr`. Defaults that matter:

| Setting | Default |
|---|---|
| Database | `sqlite:///finrl_trading.db` (file under `data/`) |
| Alpaca | `base_url = https://paper-api.alpaca.markets/v2`, `use_paper_trading = True` |
| Data | `base_dir ./data`, cache TTL 24 h, max cache 1,000 MB |
| Strategy | rebalance `Q`, max weight/stock 0.1, max sector weight 0.3, max turnover 0.5, risk-free 0.02, benchmarks `[SPY, QQQ]` |
| Trading | max order value $100,000, max turnover 0.5, min order $100, timeout 300 s, order log `./logs/orders` |
| Web | host `0.0.0.0`, port 8501 |
| OpenAI | model `gpt-4o-mini`, timeout 30 s |

`get_config()` is a module-global singleton; `validate_config()` reports missing Alpaca credentials and creates data/log directories. `create_env_file()` writes a full `.env` template. Note: `settings.py` imports `validator` from `pydantic` (the v1 API) while `requirements.txt` pins `pydantic>=2.5.0` — a deprecated import whose runtime behaviour was not verified here (see §7).

### 3.9 Advantages (compared with the other MyStock repos)

- **Best architecture contract in the collection.** The weight-centric interface (`generate_weights() → weights → bt backtest / Alpaca execution`) is the cleanest separation of strategy, evaluation, and execution among all six repos — cleaner than classic FinRL's Gym coupling and freqtrade's strategy/exchange coupling.
- **Only repo with a real backtest library.** Using `bt` (with benchmarks, cost models, and a 2×2 report plot) beats every hand-rolled backtester in the collection; the benchmark-comparison habit (SPY/QQQ buy-and-hold, same costs) is built into the engine, not bolted on.
- **Best configuration pattern.** Pydantic `BaseSettings` + `.env` + `SecretStr` is the model MyStockApp's own config should follow — a large step up from classic FinRL's `"xxx"` placeholders in `.py` files.
- **Best data discipline.** Local-first SQLite cache with incremental missing-range fetching, incomplete-day guard, point-in-time S&P 500 membership from a bundled constituents history, and a written `y_return` verification procedure are the strongest anti-leakage practices in the collection.
- **Best risk layering.** Risk is enforced at three levels that compose: strategy-level caps (`apply_risk_limits`), portfolio-level regime/stop-loss (`RiskManager`), and execution-level pre-trade checks (`TradeExecutor`) — plus an audit-log decision trace for the adaptive-rotation engine.
- **Deployment-consistent by design.** The same weights run in backtest, single-date signal, paper, and live modes (`deploy.sh`); there is no separate "live" code path to drift from the backtested one.
- **Multi-account support.** `APCA_ACCOUNTS=paper1,paper2` with per-account keys is the only multi-account execution in the collection (useful as a pattern, not as a v1 feature).

---

## 4. Data Sources & API Key Requirements

### 4.1 What the README claims vs what the code implements

`README.md` (Architecture table) says the Data layer is **"FMP, Yahoo Finance, WRDS; LLM sentiment preprocessing; SQLite cache"**, and `examples/README.md` § "Data Source Priority" claims automatic selection **FMP > WRDS > Yahoo Finance**. **The code as read does not implement that.** In `src/data/data_fetcher.py`:

- The only fetcher class is `FMPFetcher` (plus the `DataSource` protocol it implements).
- `DataSourceManager.__init__` builds exactly one source: `self.data_sources = [('FMP', FMPFetcher(cache_dir))]`. There is **no `YahooFetcher` and no `WRDSFetcher` class** in the file; `yfinance` is imported but no Yahoo-based fetcher class was found in the portion read, and WRDS appears only as credentials in `settings.py` (no WRDS client code in `data_fetcher.py`).
- `FMPFetcher.is_available()` always returns `True` (offline mode counts as available), so "automatic selection" currently always selects FMP.

**Do not promise MyStockApp users "FMP / WRDS / Yahoo auto-select" on the basis of this repo.** The implemented reality is: FMP online, else local SQLite cache. Yahoo Finance — MyStockApp's decided provider (D4) — is *not* a working source in this repo.

### 4.2 What actually needs an API key / account (code evidence)

| Requirement | Evidence | Notes |
|---|---|---|
| **FMP API key** | `src/config/settings.py` (`FMPSettings`, `env_prefix="FMP_"`); `.env.example` (`FMP_API_KEY`); `FMPFetcher._get_api_key()` | Required for online data (prices via `historical-price-eod/full`, fundamentals via `income-statement` / `balance-sheet-statement` / `cash-flow-statement` / `ratios` / `profile`, constituents via `sp500-constituent` / `nasdaq-constituent`, news via `news/stock`). FMP is a paid API (free tier is limited). **Without it the repo runs in offline mode on whatever is already in SQLite** — and the clone ships bundled data (`data/fundamental_data_full.csv`, `data/sp500_historical_constituents.csv`, `data/finrl_trading.7z`) that makes offline use possible. |
| **Alpaca API key + secret** | `settings.py` (`AlpacaSettings`, `APCA_` prefix); `.env.example` (single + multi-account `APCA_PAPER1_*` / `APCA_PAPER2_*`); `README.md` Quick Start | Required for paper/live trading. Default base URL is the paper endpoint. Multi-account: `APCA_ACCOUNTS=paper1,paper2`. |
| **OpenAI API key** | `settings.py` (`OpenAISettings`, model `gpt-4o-mini`); `FMPFetcher._init_sentiment_settings()` / `_annotate_sentiment()` | Required **only** for GPT news-sentiment analysis. No key → sentiment is skipped silently (`logger.info("OpenAI client unavailable, skip sentiment analysis")`). **This is a direct BYOK LLM call — incompatible with MyStockApp's D5 (no BYOK, no direct LLM API requests).** |
| **WRDS username/password** | `settings.py` (`WRDSSettings`, `wrds.wharton.upenn.edu:9737`); `.env.example` | Credentials exist in config, but **no WRDS fetcher code was found** — an institutional WRDS account would currently buy nothing in this repo. |
| **Yahoo Finance** | `yfinance` in `requirements.txt`; imported in `data_fetcher.py` | **No key needed in principle — but no Yahoo fetcher is implemented** (see §4.1). The bundled data and the FMP-first design mean Yahoo is a claim, not a path. |
| **Finnhub** | `finnhub>=2.4.19` in `requirements.txt` | Listed as a dependency; no Finnhub usage was verified in the files read. |

### 4.3 Data coverage in the code

- **Prices:** daily OHLCV + adjusted close + volume, via FMP `historical-price-eod/full`, standardised to WRDS-style columns; NYSE calendar-aware (`pandas-market-calendars`).
- **Fundamentals:** quarterly income statement, balance sheet, cash flow, ratios, profile — merged into ~64-column records with forward `y_return` (see §3.3).
- **Universe:** S&P 500 constituents (with `dateFirstAdded` and sector) and Nasdaq-100 constituents, both via FMP; historical S&P 500 membership from the bundled CSV.
- **News:** FMP stock news with GPT sentiment (optional, keyed).
- **Bundled data in the clone:** `data/fundamental_data_full.csv`, `data/sp500_historical_constituents.csv`, and `data/finrl_trading.7z`. The `.7z` archive was **not opened** in this analysis (read-only, no extraction), so its contents are unverified; it is presumably the bulk of the 133 MB clone.

### 4.4 Reported results (README claims — not independently verified)

| Test | Result (README) |
|---|---|
| Historical backtest, Jan 2018 – Oct 2025 | Rolling Selection + DRL: **5.98x** cumulative, 25.85% annualised, Sharpe **0.93**, max drawdown **-38.95%**; Adaptive Rotation: **4.80x**, 22.32%, Sharpe **1.10**, max drawdown **-21.46%**; benchmarks QQQ 4.02x / Sharpe 0.81 / DD -35.12%, SPY 2.80x / 0.72 / -33.72% |
| Paper trading, Oct 2025 – Mar 2026 (Alpaca, ensemble of Rolling Selection + Adaptive Rotation) | **+19.76%** total (+62.16% annualised), Sharpe **1.96**, max drawdown **-12.22%**, win rate 64.89%; SPY -2.51%, QQQ -4.79% over the same window |

Treat these as **marketing claims from the repo's README, not verified facts**: the backtest period, cost assumptions, and exact strategy versions behind the charts (`figs/All_Backtests_v2.png`, `figs/Paper_Trading.png`) were not reproduced in this read; the paper-trading window is only ~5 months with 31.75% annualised volatility, so the 62% annualised return is an extrapolation of a short, favourable window. MyStockApp must never quote these numbers as expected performance.

---

## 5. What CAN Be Used / Imitated for MyStockApp (Web App)

> Principle: **imitate the patterns & specifications, not the code verbatim**. FinRL-Trading is Apache 2.0 (see §8), but MyStockApp's architecture (agent + visualisation-only web, Yahoo only, DCA paper trading, no live trading) differs sharply from this repo's (Streamlit UI that can trade live via Alpaca).

| # | What to imitate | Evidence in FinRL-Trading | Proposed MyStockApp module |
|---|---|---|---|
| 1 | **Weight-centric strategy contract** — every strategy returns a weight vector; same weights through backtest and execution | `README.md` (`w_t = R(T(A(S(X)))`); `src/strategies/base_strategy.py` (`BaseStrategy.generate_weights() → StrategyResult`) | **Strategy Lab core contract**: `generate_weights(data, date) → weights` is the single interface for every strategy (rule-based, ML, DRL). Backtest, paper trading, and (later) any execution all consume the same weights. |
| 2 | **Composable pipeline S → A → T → R** (selection, allocation, timing, risk overlay) | `README.md` § "About"; `src/strategies/ml_strategy.py` (`apply_risk_limits`), `adaptive_rotation/*` | **Strategy Lab → Pipeline Builder**: selection (screener/ML score) → allocation (equal/MVO/DRL) → timing (trend overlay) → risk overlay (caps, stop-loss, regime). Each stage swappable; each stage's output logged. |
| 3 | **`bt`-based backtest engine with benchmarks + cost models** | `src/backtest/backtest_engine.py` (`BacktestEngine`, `BacktestConfig`, `_get_benchmark_metrics`, `_build_bt_backtest`) | **Backtest Engine**: use the `bt` library (or imitate its contract) with SPY/QQQ buy-and-hold benchmarks computed with the *same* cost path, flat 0.1% commission default, optional Almgren-Chriss-style cost model, and the 2×2 report plot (value, return distribution, drawdown, rolling Sharpe). |
| 4 | **Pydantic `BaseSettings` + `.env` + `SecretStr` configuration** | `src/config/settings.py`, `.env.example` | **App config**: replace any plain-`.py` config with typed Pydantic settings grouped by concern, secrets as `SecretStr`, defaults documented. (MyStockApp holds no LLM key per D5 — the pattern still applies to data/trading settings.) |
| 5 | **Local-first data store: SQLite cache + incremental missing-range fetch + offline mode** | `src/data/data_store.py`, `src/data/data_fetcher.py` (`offline_mode`, `get_missing_price_dates_bulk`) | **Data Service**: SQLite/Parquet cache, fetch only missing ranges, serve from cache when offline, incomplete-day guard via NYSE calendar. |
| 6 | **`y_return` label definition + pre-run verification** | `ML_STOCK_SELECTION.md` (CRITICAL SPEC 1); `src/data/data_fetcher.py::get_fundamental_data()` | **ML Lab label spec**: trade-date (report + 2 months) log returns, never quarter-end prices; a mandatory verification query before every model run (zero mismatches, zero frozen `y_return = 0`). |
| 7 | **Point-in-time index membership from a bundled constituents history** | `src/data/data_fetcher.py` (`get_sp500_members_at_date`); `data/sp500_historical_constituents.csv` | **Data Service**: store S&P 500 / Nasdaq-100 constituent history per date; backtests only use members active at that date. (Same lesson as classic FinRL's `dow.py`, implemented more completely here.) |
| 8 | **Three-level risk layering + audit log** | `ml_strategy.py::apply_risk_limits`, `adaptive_rotation/risk_manager.py`, `trade_executor.py` risk checks, `adaptive_rotation_engine.py::AuditLog` | **Risk module + explainability**: strategy caps → portfolio regime/stop-loss → execution checks; every strategy decision writes a JSON audit trace (date, regime, ranking, risk actions) the user/agent can inspect. |
| 9 | **Pre-trade risk checks + order logging** | `src/trading/trade_executor.py` (`ExecutionConfig`, `_apply_risk_checks`, `_log_execution`) | **Paper-trading executor (DCA)**: max order value, max turnover, min order size, execution timeout, and a persistent order log — applied to the *virtual* DCA executor, not a broker. |
| 10 | **Walk-forward evaluation as a first-class module** | `src/strategies/adaptive_rotation/walk_forward.py`; `README.md` Use Case 3 ("walk-forward-safe") | **Backtest validation**: walk-forward is the default evaluation mode for adaptive/ML strategies, not an afterthought (complements ML-for-Trading's purged walk-forward CV). |
| 11 | **Deployment-consistent modes (backtest / single-date / paper)** | `deploy.sh` (`--mode backtest|single|paper`, `--dry-run`); `src/main.py` | **Job modes**: one strategy definition runs as backtest, single-date signal, or paper-trade — no separate code path per mode. (MyStockApp: paper = DCA simulation only; there is no live mode.) |
| 12 | **Performance analyser vs SPY/QQQ with 252-day annualisation** | `src/trading/performance_analyzer.py` (`compute_performance_metrics`, `get_benchmark_data`) | **Portfolio report**: total/annual return, volatility, Sharpe (2% risk-free), max drawdown vs SPY/QQQ — reuse the metric definitions, not the Alpaca-dependent history fetching. |

---

## 6. What Does NOT Fit / Do Not Imitate

| # | Item | Reason (evidence) |
|---|---|---|
| 1 | **Live trading from the app / web UI** | The Streamlit dashboard has a "Live Trading" page and `TradeExecutor` executes real Alpaca orders (`src/web/app.py`, `src/trading/trade_executor.py`). MyStockApp v1 has **no live trading** and a visualisation-only web; live execution would violate the D-model and the DCA-only paper-trading decision. |
| 2 | **Alpaca as a required dependency** | Paper/live trading requires Alpaca keys (`.env.example`: "Required for Trading"). MyStockApp paper trading is a **simulated DCA executor from Yahoo prices** — no broker, no keys. |
| 3 | **FMP as the data source** | The only implemented fetcher needs a paid FMP key (`FMPFetcher`); without it the repo is offline-only. MyStockApp's decided provider is **Yahoo Finance only (D4)**. Imitate the *fetcher + cache* pattern, not the provider. |
| 4 | **GPT / OpenAI sentiment calls** | `FMPFetcher._annotate_sentiment()` calls OpenAI `gpt-4o-mini` directly with a BYOK key. This is exactly what D5 forbids (no BYOK, no direct LLM API requests). Sentiment, if ever wanted, must come from the user's own harness/agent, not from an in-app OpenAI call. |
| 5 | **Using the DRL code as-is** | `rl_model.py` / `fundamental_portfolio_drl.py` depend on the classic `finrl` package (not in `requirements.txt`) and use pandas APIs removed in pandas 2 (`DataFrame.append`, `.ix`) while demanding `pandas>=2.0`. It is the least runnable part of the repo. Do not vendor it; if DRL allocation is wanted, write it against SB3 + Gymnasium directly (classic FinRL's envs are the reference, not this file). |
| 6 | **The Streamlit dashboard as the web app** | `src/web/app.py` mixes visualisation with execution (backtest + live trading from the UI) and contains at least one visible bug (`st.metric("Storage Used", ".1f")`). MyStockApp's web is visualisation + watchlist/Real-Portfolio-Tracker data CRUD only. |
| 7 | **Copying the README performance claims** | Backtest 5.98x / Sharpe 0.93 and paper-trading +19.76% / Sharpe 1.96 (5 months) are unverified repo claims (§4.4). Never present them as expected MyStockApp performance. |
| 8 | **The "auto-select FMP / WRDS / Yahoo" promise** | Not implemented — only FMP exists as a fetcher class (§4.1). Do not copy the claim into MyStockApp docs or UI. |
| 9 | **Bundled 133 MB data blob as a distribution model** | `data/finrl_trading.7z` + full fundamental CSVs ship inside the repo. MyStockApp fetches data on demand into a cache; it does not ship a data dump (licensing + size + staleness). |
| 10 | **Secrets in the Docker image** | `Dockerfile` runs `COPY .env* ./` — a `.env` present at build time would be baked into the image. MyStockApp: secrets only via runtime environment / secret store, never in an image or repo. |

---

## 7. Risks / Limitations

1. **Claims exceed implementation (biggest risk).** The README advertises auto-select Yahoo/FMP/WRDS, a PyPI package, and production readiness — but the code implements FMP-only fetching, the DRL path depends on an undeclared `finrl` package, and `pypfopt`/`pyyaml` are imported without being declared. **Mitigation:** verify every claimed capability in code before adopting it; adopt patterns, not the dependency list.
2. **DRL code rot.** `rl_model.py` uses `DataFrame.append()` and `.ix` (removed in pandas 2.0) while `requirements.txt` demands `pandas>=2.0.0`; TD3/SAC training is commented out in `run_models()`. The DRL allocation path cannot be assumed runnable as cloned.
3. **Version and licence inconsistencies.** `setup.py` says 2.0.2, `settings.py`/`.env.example` say 2.0.0; `LICENSE`/`setup.py` say Apache 2.0, `examples/README.md` says MIT. Sloppy versioning/licensing metadata suggests the repo is moving fast with weak release hygiene — pin exact versions and re-check the licence before reusing code.
4. **A file that cannot be read.** `src/trading/alpaca_manager.py` contains a non-UTF-8 byte (offset 15461) and could not be read as text in this analysis. The most execution-critical module (multi-account Alpaca) is therefore **unverified** — another reason not to adopt the trading layer.
5. **Live-trading risk by configuration.** Paper vs live is a base-URL setting (`APCA_BASE_URL`); the same `TradeExecutor` path executes both, and the Streamlit UI exposes it. A misconfigured `.env` turns a paper run into live orders. MyStockApp avoids this entire class of risk by having no broker integration in v1.
6. **Paid-data dependence.** Without an FMP key the system is offline-only; the bundled data that makes offline mode useful is a snapshot that goes stale, and its provenance/licence for redistribution is not stated in the repo (see §8).
7. **Backtest realism gaps.** `BacktestResult.weights_history` and `.trades` are empty (no trade-level audit trail from the engine itself); the `bt` integer-share allocator is documented to fail above ~$100M notional with commissions; the reported results (§4.4) are unverified. MyStockApp's backtest acceptance criteria (no look-ahead, costs counted, walk-forward, trade list) must be enforced independently of this engine.
8. **Pydantic v1/v2 mix.** `settings.py` imports `validator` from `pydantic` (v1 API) while requiring `pydantic>=2.5.0`; whether that import works on a fresh install was not verified (no execution in this analysis). Treat the settings module as a *pattern reference*, not a verified drop-in.
9. **Mixed-language code and noisy imports.** Chinese comments, prompts, and log strings appear throughout (`data_fetcher.py`, `backtest_engine.py`, `ml_strategy.py`, `rl_model.py`); several modules print `project_root` and mutate `sys.path` on import. Code quality is uneven; budget review time if adapting anything.
10. **No verified tests.** No `tests/` directory was found, despite pytest in the dev extras. Nothing in the repo demonstrates that the backtest engine, the ML selection, or the executor passes automated checks.
11. **Market context.** The universe is US stocks (S&P 500 / Nasdaq-100) with NYSE calendar handling — this fits MyStockApp's US stocks + ETFs universe. ETF-specific handling (e.g. QQQ/SPY as holdings rather than only benchmarks) is not a focus of this repo; MyStockApp must add it itself.
12. **Paper arXiv:2603.21330 is dated 2026.** The paper, the 2026-Q1 data in `ML_STOCK_SELECTION.md`, and the Oct 2025–Mar 2026 paper-trading window are all consistent with a 2026-dated repo — but the paper itself was not read in this analysis; claims attributed to it (e.g. "AI-native", the three use cases) are taken from the repo README only.

---

## 8. Licence Notes

- **Code: Apache License 2.0** — `LICENSE` contains the full Apache 2.0 text; `README.md` § "License" says "Apache License 2.0 — see LICENSE"; `setup.py` declares the Apache classifier and `license = "Apache Software License"` (via classifiers). Apache 2.0 permits use, modification, and distribution (including commercial) provided the licence text and copyright notices are preserved, changes are marked, and the `NOTICE` file (if any) is honoured; it also grants an express patent licence, with termination if patent litigation is brought over the Work.
- **Licence conflict to resolve before reuse.** `examples/README.md` ends with *"This project is licensed under the MIT License."* That contradicts `LICENSE` + `setup.py`. The Apache 2.0 text is the authoritative artefact, but the contradiction should be confirmed (e.g. by checking the repo's GitHub licence badge / a later commit) before copying any substantial code into MyStockApp.
- **Recommended practice:** if MyStockApp adapts FinRL-Trading code, keep the Apache 2.0 licence text and attribution (AI4Finance Foundation / FinRL LLC) in a `NOTICE`/`THIRD_PARTY_LICENSES.md` and in the headers of adapted files, and mark modifications as Apache 2.0 §4 requires. (This is more permissive than the AGPL/GPL repos in the collection — no copyleft obligation — but attribution is still mandatory.)
- **Trademark caution (inherited from classic FinRL).** Classic FinRL's README states the FinRL name/logo are trademarks of FinRL LLC and the MIT licence grants no trademark rights. This repo's README/LICENSE contain **no trademark notice as read**, and `setup.py` names the author "FinRL LLC" — but do not assume that grants trademark use. **Do not name MyStockApp products/features "FinRL"/"FinRL-X", do not use its logo, and do not claim affiliation or endorsement.**
- **Bundled data is not covered by the code licence.** `data/fundamental_data_full.csv`, `data/sp500_historical_constituents.csv`, and `data/finrl_trading.7z` ship market/fundamental data whose provenance and redistribution terms are not stated in the repo. Do not redistribute that data, and do not assume the Apache licence covers it (the same caution as Fincept's exchange-data note in `02-FinceptTerminal.md`).
- **Financial disclaimer** — `README.md`: *"This software is for educational and research purposes only. Not financial advice. … Past performance does not guarantee future results."* MyStockApp must carry an equivalent disclaimer on research, backtest, and paper-trading pages.
- **Citation (academic ethics):** if MyStockApp publishes its weight-centric / ML-selection methodology, the correct citation is Yang et al. 2026, *FinRL-X: An AI-Native Modular Infrastructure for Quantitative Trading*, arXiv:2603.21330 (BibTeX in `README.md` § "Citation").

---

## 9. Feature → Proposed MyStockApp Module Mapping Table

> Priorities: **P0** = MVP, **P1** = phase 2 (after the MVP is stable), **P2** = research/later.
> The "FinRL-Trading Source" column points to evidence files/paths; "Notes" contains mandatory web-app adjustments.

| # | FinRL-Trading feature | Proposed MyStockApp module | Priority | FinRL-Trading source | Notes |
|---|---|---|---|---|---|
| 1 | Weight-centric contract (`generate_weights → weights`) | **Strategy Lab core contract** | P0 | `src/strategies/base_strategy.py`; `README.md` | The single interface every strategy implements. |
| 2 | Composable pipeline S → A → T → R | **Strategy Lab → Pipeline Builder** | P0 (S/A) / P1 (T/R) | `README.md`; `src/strategies/ml_strategy.py`; `adaptive_rotation/` | Log each stage's output for explainability. |
| 3 | `bt` backtest engine + SPY/QQQ benchmarks + cost models | **Backtest Engine** | P0 | `src/backtest/backtest_engine.py` | Same-cost benchmarks mandatory; keep the trade list (this engine's empty `trades` field is a gap to fix). |
| 4 | Pydantic + `.env` + `SecretStr` config | **App config** | P0 | `src/config/settings.py`; `.env.example` | No LLM key in MyStockApp (D5); pattern still applies. |
| 5 | SQLite cache + incremental fetch + offline mode | **Data Service** | P0 | `src/data/data_store.py`; `src/data/data_fetcher.py` | Yahoo Finance (D4) as the fetcher behind the same cache interface — this repo's FMP fetcher is the pattern, not the provider. |
| 6 | `y_return` trade-date label + verification query | **ML Lab label spec** | P1 | `ML_STOCK_SELECTION.md`; `src/data/data_fetcher.py` | Mandatory verification before every model run. |
| 7 | Point-in-time S&P 500 membership (bundled history) | **Universe & Watchlist** | P0 | `src/data/data_fetcher.py`; `data/sp500_historical_constituents.csv` | Historical constituent data must be sourced/built for the US universe. |
| 8 | Three-level risk + JSON audit log | **Risk module + decision trace** | P0 (caps) / P1 (regime, audit) | `src/strategies/ml_strategy.py`; `adaptive_rotation/risk_manager.py`, `adaptive_rotation_engine.py` | Audit trace viewable on the web (read-only). |
| 9 | Pre-trade checks + order log | **Paper-trading (DCA) executor** | P0 | `src/trading/trade_executor.py` | Applied to the virtual DCA executor; no broker. |
| 10 | Walk-forward evaluation module | **Backtest validation** | P0 | `src/strategies/adaptive_rotation/walk_forward.py` | Default mode for adaptive/ML strategies. |
| 11 | Backtest / single-date / paper modes, `--dry-run` | **Job modes** | P0 | `deploy.sh`; `src/main.py` | Paper = DCA simulation $100/month virtual; no live mode. |
| 12 | Performance analyser vs SPY/QQQ (252-day) | **Portfolio report** | P0 | `src/trading/performance_analyzer.py` | Metric definitions reused; Alpaca history fetching not reused. |
| 13 | ML stock selection (RF/GBM, sector buckets, top quantile) | **Strategy Lab → ML Selection** | P1 | `src/strategies/ml_strategy.py`; `ML_STOCK_SELECTION.md` | Needs the label spec (#6) and walk-forward (#10) first. |
| 14 | DRL allocator (PPO/SAC/A2C/DDPG) | **Strategy Lab → DRL Strategies** | P1 | `src/strategies/rl_model.py`; `fundamental_portfolio_drl.py` | Rewrite against SB3 + Gymnasium directly; do not vendor this code (pandas-2 breakage, undeclared `finrl` dependency). |
| 15 | Adaptive multi-asset rotation (regime + groups) | **Strategy Lab → Rotation strategy** | P2 | `src/strategies/adaptive_rotation/` | Research-grade; needs walk-forward proof before any use. |
| 16 | Mean-variance / min-variance allocation (PyPortfolioOpt) | **Portfolio Builder** | P1 | `src/strategies/fundamental_portfolio_drl.py` (PyPortfolioOpt); `ml_strategy.py` min-variance | Deterministic allocation first; DRL allocation later. |
| 17 | GPT news sentiment | **— Not proposed —** | — | `src/data/data_fetcher.py` (`_annotate_sentiment`) | Forbidden by D5 (no BYOK / direct LLM calls). |
| 18 | Streamlit dashboard with Live Trading page | **— Not proposed —** | — | `src/web/app.py` | MyStockApp web is visualisation-only; execution lives with the agent. |
| 19 | Multi-account Alpaca execution | **— Not proposed —** | — | `src/trading/alpaca_manager.py`; `.env.example` | Single user, no broker in v1. |
| 20 | FMP / WRDS / Yahoo "auto-select" | **Data Provider Abstraction** | P1 | `src/data/data_fetcher.py` (`DataSourceManager`) | Imitate the *facade + local-first* pattern; promise only Yahoo (D4) until another provider is actually implemented and tested. |

---

## 10. Recommended Implementation Order (for MyStockApp)

1. **Adopt the contract first (P0):** define `generate_weights(data, date) → weights` as the Strategy Lab interface, and the pipeline stages S → A → T → R as composable, logged steps. Everything else hangs off this.
2. **Data foundation (P0):** Data Service with the local-first SQLite cache + incremental fetch + NYSE-calendar guard, behind a provider interface whose first (and only v1) implementation is Yahoo Finance.
3. **Deterministic backtest (P0):** `bt`-style engine with SPY/QQQ benchmarks on the same cost path, trade list, and the 2×2 report — plus the `y_return`/point-in-time discipline for any ML label work later.
4. **Virtual DCA paper trading (P0):** the pre-trade-check + order-log pattern applied to the $100/month virtual DCA executor; portfolio report with the performance-analyser metric definitions.
5. **Strategy Lab — ML selection (P1):** Random Forest / Gradient Boosting stock selection per sector bucket, with the trade-date label spec and walk-forward validation, on the weight-centric contract.
6. **DRL allocation + rotation (P1/P2):** only after the ML selection path is honest — and written fresh against SB3/Gymnasium, not vendored from `rl_model.py`.

**Decisions already made (do not re-ask):** universe **US stocks + ETFs**; data provider **Yahoo Finance only (D4)** — FinRL-Trading's FMP fetcher is a pattern reference, not a provider choice; paper trading is a **DCA simulation, $100/month virtual** (not Alpaca, not a $1,000,000 backtest capital); **no live trading in v1**; **no BYOK / no direct LLM API calls (D5)** — the GPT sentiment path is excluded; GPU training via **Google Colab via colab-cli** when needed.

---

## 11. List of Files Read (evidence)

- `README.md` — identity, FinRL-X overview, weight-centric architecture, strategies, results tables, quick start, evolution/migration from FinRL, platform comparison, citation, licence, disclaimer
- `LICENSE` — Apache License 2.0 (full text)
- `setup.py` — version 2.0.2, `finrl_trading`, Python ≥3.11, console scripts, extras (dev/docs/web/ml/database), `read_requirements()` excluding torch/tensorflow
- `requirements.txt` — full dependency list (pandas ≥2.0, `bt`, Pydantic v2, Streamlit, alpaca-py, openai, finnhub; no `finrl`, no `pypfopt`, no `pyyaml`)
- `.env.example` — all settings incl. multi-account Alpaca (`APCA_ACCOUNTS`, `APCA_PAPER1_*`/`APCA_PAPER2_*`), FMP, OpenAI, WRDS
- `ML_STOCK_SELECTION.md` — ML selection spec: 22,909 records / 715 tickers / 64 columns, `y_return` definition + verification, point-in-time universe rules
- `src/config/settings.py` — Pydantic `BaseSettings` groups, defaults, singleton, validation, `.env` template generator
- `src/data/data_fetcher.py` — `FMPFetcher` (full file, ~1,400 lines), `DataSourceManager` (FMP only), convenience fetch functions, `get_sp500_members_at_date`
- `src/data/data_processor.py` — `DataProcessor` (cleaning, feature engineering, missing-value handling)
- `src/data/data_store.py` (first ~180 lines + table definitions) — SQLite schema: `price_data`, `fundamental_data`, `sp500_components_details`, `raw_payloads`, `news_articles`, `news_fetch_log`
- `src/backtest/backtest_engine.py` (full file) — `BacktestConfig`, `BacktestEngine`, `BacktestResult`, cost-model path, benchmark metrics, plotting, `__main__` example
- `src/strategies/base_strategy.py` — `BaseStrategy`, `StrategyResult`, `StrategyConfig`, `EqualWeightStrategy`, `create_strategy`
- `src/strategies/ml_strategy.py` (first ~200 lines) — `MLStockSelectionStrategy`, `apply_risk_limits`, `_compute_min_variance_weights`, model imports
- `src/strategies/rl_model.py` (full file) — classic-`finrl` imports, `train_a2c/ppo/ddpg/td3/sac`, `run_models` (A2C/PPO/DDPG only), deprecated pandas `.append`/`.ix`
- `src/strategies/fundamental_portfolio_drl.py` (first ~120 lines) — PyPortfolioOpt baseline, classic-`finrl` imports, seed setting, `_safe_DRL_prediction` patch, atomic writes
- `src/strategies/adaptive_rotation/` (listing) + `adaptive_rotation_engine.py` (first ~120 lines) — engine, `AuditLog`, module map
- `src/trading/trade_executor.py` (first ~220 lines) — `TradeExecutor`, `ExecutionConfig`, risk checks, order logging
- `src/trading/performance_analyzer.py` (first ~120 lines) — portfolio history, benchmark data, `compute_performance_metrics`
- `src/trading/alpaca_manager.py` — **could not be read**: non-UTF-8 byte at offset 15461; contents unverified (interface observed only via its callers)
- `src/web/app.py` (first ~120 lines) — Streamlit dashboard, six pages incl. Live Trading
- `src/main.py` — CLI (`dashboard | backtest | trade | data | config`)
- `src/data/trading_calendar.py` — listed, not read in full (role inferred from imports in `data_store.py`); `docs/trading_calendar_guide.md` — listed, not read
- `deploy.sh` (first ~120 lines) — strategy registry (adaptive_rotation only), modes backtest/single/paper, `--dry-run`
- `Dockerfile`, `docker-compose.yml` (listed; Dockerfile read) — python:3.11-slim, port 8501, `COPY .env* ./`
- `examples/README.md` — full-workflow notebook guide, data-source priority claim (FMP > WRDS > Yahoo), MIT-licence line (conflicts with `LICENSE`)
- `data/` (listing) — `finrl_trading.7z` (not opened), `fundamental_data_full.csv`, `sp500_historical_constituents.csv`

> Method note: this analysis **only read files** with plain file viewing. No terminal commands were run for the analysis itself, nothing was installed, executed, extracted, or modified; the repo size (133 MB) is taken from the assignment data. Files read only partially are marked above with the range read.
