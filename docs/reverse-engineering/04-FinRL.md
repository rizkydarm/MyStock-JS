# 04 — Reverse Engineering: FinRL (AI4Finance-Foundation/FinRL)

> **Document status:** Planning only — **do not code yet**.
> This document is the result of read-only reading (no `exec`, `git`, install, run, or `rea`)
> of the local repo `~/workspace/MyStock/FinRL`.
> All claims are referenced to files/paths in that repo.
> Language: English.
> **MyStockApp context:** personal use, 1 user only; US stocks + ETFs only; AI agent + web app where the web is visualisation only; v1 = stock research + backtesting + paper trading (DCA simulation, $100/month virtual), no live trading. Data provider: Yahoo Finance. GPU training, if needed, runs on Google Colab via colab-cli.

---

## 1. Identity

| Attribute | Description |
|---|---|
| **Name** | **FinRL — Financial Reinforcement Learning** |
| **Source repo** | `https://github.com/AI4Finance-Foundation/FinRL` |
| **Local location** | `~/workspace/MyStock/FinRL` |
| **Developer / owner** | AI4Finance Foundation (main contributors: Hongyang (Bruce) Yang et al. — see `README.md`, "Project Contributors" section) |
| **Short description** | The **first** open-source framework for *financial reinforcement learning*: DRL (Deep Reinforcement Learning) agents learn buy/sell/hold policies by interacting with a Gym-style *market environment*. Stated in `README.md`: *"FinRL® is widely recognized as the first open-source framework for financial reinforcement learning."* |
| **Version** | **0.3.8** — `pyproject.toml` (`version = "0.3.8"`) and `setup.py` (`version="0.3.8"`, `name="FinRL"`) |
| **Licence** | **MIT** — `LICENSE` (Copyright (c) 2024 AI4Finance Foundation Inc.) and the licence badge in `README.md`. See §8 for trademark notes. |
| **Language / stack** | **Python** (`python = "^3.7"` in `pyproject.toml`; Python 3.7–3.12 classifiers). Core libraries: PyTorch (via Stable-Baselines3), Gymnasium, pandas, NumPy, scikit-learn, stockstats, TA-Lib, Ray/RLlib, ElegantRL, pyfolio-reloaded, TensorBoard, matplotlib. |
| **Local clone size** | **±33 MB** (per assignment data; not re-measured because this analysis is read-only mode, without a terminal). |
| **How to install** | `pip install -e .` (see `README.md` § "FinRL Stock Trading 2026 Tutorial" and `examples/README.md`); Poetry alternative (`pyproject.toml` + `poetry.lock`) and Docker (`docker/Dockerfile`). |
| **Reference publications** | NeurIPS 2020 Deep RL Workshop (`arXiv:2011.09607`), ICAIF 2020/2021, NeurIPS 2022 (FinRL-Meta), Springer ML 2024 — full table in `README.md` § "Publications". |

### 1.1 Important note: this repo is CLASSIC FinRL — the new generation was NOT cloned here

`README.md` opens with an explicit `IMPORTANT` block:

> **FinRL-X** is the next-generation evolution of FinRL, designed for AI-native, modular, and production-oriented quantitative trading.
> - **This repository (`FinRL`)** preserves the original end-to-end **educational and research framework**.
> - For the latest architecture, live trading deployment, and production-focused development, please use **FinRL-X / FinRL-Trading** (`https://github.com/AI4Finance-Foundation/FinRL-Trading`).

Roadmap table in `README.md` ("FinRL Ecosystem Roadmap"):

| Generation | Position | Repo |
|---|---|---|
| FinRL-Meta | Market Environments | `FinRL-Meta` |
| **FinRL** | **Classic End-to-End Framework** (this repo) | `FinRL` |
| ElegantRL | Algorithm Layer | `ElegantRL` |
| **FinRL-X** | **Next Generation / Production** | **`FinRL-Trading`** |

FinRL vs FinRL-X comparison in `README.md` ("FinRL-X vs. FinRL: What Changed") — classic FinRL: a *coupled* 3-layer monolith, 14 data processors wired manually, *hand-rolled* backtest, live trading only basic Alpaca, configuration via `config.py` + `config_tickers.py`, risk management only through Gym environment constraints, target users researchers & students. FinRL-X: fully separated modular architecture, data auto-select (Yahoo Finance → FMP → WRDS), backtest engine using the `bt` library, multi-account + risk control, type-safe Pydantic configuration + `.env`, target quants/institutions/production.

**Implication for MyStockApp:** what is analysed here is a **classic architecture its own owners have declared *legacy/educational***. Its ideas and design patterns are very valuable to imitate, but **do not treat this repo as the foundation of a modern live-trading product** Update 2026-11-27: FinRL-X / FinRL-Trading **now exists** in `~/workspace/MyStock/FinRL-Trading/` (cloned 2026-11-27, 133 MB) and is profiled in `11-FinRL-Trading.md` — use that profile, not this one, for the production-style pipeline. Note also that the FinRL-X README's claim of data auto-select (Yahoo → FMP → WRDS) does not match its code: only the paid FMP fetcher is implemented (see `11`, §4.3).

---

## 2. Three-Layer Architecture & Train-Test-Trade Pipeline

### 2.1 Three layers (in `README.md` § "Overview" and `finrl/README.md`)

```
Layer 1 — Market Environments   finrl/meta/
Layer 2 — DRL Agents            finrl/agents/
Layer 3 — Financial Applications finrl/applications/
```

Main package structure (`finrl/`, see `finrl/README.md`):

```
finrl/
├── applications/        # trading tasks (stock, crypto, portfolio, HFT, imitation)
├── agents/              # DRL algorithms: elegantrl, rllib, stablebaseline3 (+ fasttd3, portfolio_optimization)
├── meta/                # market environments + data
│   ├── data_processors/         # processor per data source
│   ├── env_cryptocurrency_trading/
│   ├── env_portfolio_allocation/
│   ├── env_portfolio_optimization/
│   ├── env_stock_trading/
│   ├── paper_trading/           # Alpaca paper trading
│   ├── preprocessor/            # FeatureEngineer, downloader, data_split
│   ├── data_processor.py        # DataProcessor facade
│   ├── meta_config.py
│   └── meta_config_tickers.py
├── config.py            # dates, indicators, hyperparameters, API key placeholder
├── config_tickers.py    # ticker lists (DOW 30, Nasdaq 100, etc.)
├── config_private.py    # Alpaca API key placeholder ("xxx")
├── main.py              # CLI: --mode=train | test | trade
├── train.py / test.py / trade.py   # train-test-trade pipeline
└── plot.py              # backtest_stats / backtest_plot (pyfolio)
```

### 2.2 Train-test-trade pipeline

Two pipeline paths coexist in this repo:

**Path A — Generic API (`finrl/train.py`, `finrl/test.py`, `finrl/trade.py`, `finrl/main.py`):**

1. **Train** (`finrl/train.py::train()`): `DataProcessor(data_source)` → `download_data()` → `clean_data()` → `add_technical_indicator()` → `add_vix()` → `df_to_array()` (price/tech/turbulence arrays) → build `env(config=...)` → choose `drl_lib` (`elegantrl` / `rllib` / `stable_baselines3`) → `DRLAgent.get_model()` → `train_model()` → save the model to `cwd`.
2. **Test / backtest** (`finrl/test.py::test()`): same pattern, but with `if_train=False`, then `DRL_prediction…` loads the saved model and returns `episode_total_assets` (account value per step).
3. **Trade** (`finrl/trade.py::trade()`): `trade_mode="backtesting"` → delegates to `test()`; `trade_mode="paper_trading"` → `AlpacaPaperTrading(...).run()` from `finrl/meta/env_stock_trading/env_stock_papertrading.py` / `finrl/meta/paper_trading/alpaca.py`.
4. **CLI** (`finrl/main.py::main()`): `python main.py --mode=train | test | trade`; `trade` mode **must** read `ALPACA_API_KEY`/`ALPACA_API_SECRET` from `finrl/config_private.py` (if missing, raises `FileNotFoundError`).

**Path B — 2026 Tutorial, the currently recommended way in the README (`examples/FinRL_StockTrading_2026_*.py`):** this path is more modern, using SB3 + Gymnasium `StockTradingEnv` directly (not via the generic `train.py`):

| Step | File | Contents |
|---|---|---|
| 1. Data | `examples/FinRL_StockTrading_2026_1_data.py` | `YahooDownloader` downloads the DOW 30 (historical universe 2014–2025 + 2026 snapshot, see `finrl/meta/preprocessor/dow.py` — `DOW_30_HISTORICAL_UNIVERSE`, `add_dow_membership`); `FeatureEngineer(use_technical_indicator=True, use_vix=True, use_turbulence=True)`; complete the date×ticker grid, forward/back-fill, `is_member` (0/1); split → `train_data.csv` and `trade_data.csv`. Missing data for active constituents → `raise ValueError` (not silently discarded). |
| 2. Train | `examples/FinRL_StockTrading_2026_2_train.py` | Build `StockTradingEnv`, train **5 SB3 agents** (A2C, DDPG, PPO, TD3, SAC), each with `total_timesteps=20000` (example; `examples/README.md` suggests 1,000 for a quick test, 20,000–200,000 for serious work), save to `trained_models/agent_<name>`. Logger: stdout + CSV + TensorBoard. |
| 3. Backtest | `examples/FinRL_StockTrading_2026_3_Backtest.py` | Load all 5 models (`A2C.load(...)` etc.), run `DRLAgent.DRL_prediction()` on the trade data with `turbulence_threshold=70, risk_indicator_col="vix"`, compare against two baselines: **(a)** a point-in-time equal-weight Dow basket (only constituents active on each date) and **(b)** the DJIA index (`^DJI` via yfinance, normalised to the initial capital); print a table + save the chart `backtest_result.png`. |

**Key parameters of the 2026 tutorial** (from `finrl/config.py` + `examples/FinRL_StockTrading_2026_2_train.py`):

- Period: train `2014-01-06` → `2025-12-31`; trade/test `2026-01-01` → `2026-03-20`.
- Initial capital `initial_amount = 1_000_000`, `hmax = 100` (max shares per trade per asset), buy/sell cost `0.001` (0.1%) per side, `reward_scaling = 1e-4`.
- State dimension: `state_space = 1 + 2*stock_dim + (len(INDICATORS)+1)*stock_dim` (cash + prices + holdings + technical indicators + VIX/turbulence).
- Default hyperparameters per agent are available in `finrl/config.py`: `A2C_PARAMS`, `PPO_PARAMS`, `DDPG_PARAMS`, `TD3_PARAMS`, `SAC_PARAMS`, plus `TQC_PARAMS`, `CROSSQ_PARAMS`, `ERL_PARAMS`, `RLlib_PARAMS`.

### 2.3 Key modules

**Market environments — `finrl/meta/env_stock_trading/`:**

| File | Role |
|---|---|
| `env_stocktrading.py` | `StockTradingEnv(gym.Env)` — the main environment. State = cash + prices + share counts + indicators; action `Box(low=-1, high=1, shape=(stock_dim,))` (negative=sell, positive=buy, scaled × `hmax`); reward = portfolio value change × `reward_scaling`; there is a `turbulence_threshold` (if turbulence/VIX passes the threshold, positions are liquidated / buying is stopped), `member_col="is_member"` (actions for non-constituent stocks are rejected), transaction costs, `asset_memory`/`actions_memory`/`rewards_memory` for evaluation. |
| `env_stocktrading_np.py` | NumPy-array-based variant (used by `finrl/train.py`/`main.py`, the generic path). |
| `env_stocktrading_cashpenalty.py` | Variant with a cash penalty (tested in `unit_tests/environments/test_env_cashpenalty.py`). |
| `env_stocktrading_stoploss.py` | Variant with a stop-loss. |
| `env_stock_papertrading.py` | Paper trading environment (Alpaca). |
| `env_nas100_wrds.py` | Nasdaq-100 environment from WRDS data. |

**Other environments — `finrl/meta/`:**

| File | Role |
|---|---|
| `env_portfolio_allocation/env_portfolio.py` | `StockPortfolioEnv(gym.Env)` — portfolio allocation (action = portfolio weights, not share counts). |
| `env_portfolio_optimization/env_portfolio_optimization.py` | Portfolio optimisation (+ its own `README.md`). |
| `env_cryptocurrency_trading/env_multiple_crypto.py` | `CryptoEnv` (custom env, not pure Gym) — multi-crypto, `initial_capital=1e6`, `buy/sell_cost_pct=1e-3`. |
| `env_cryptocurrency_trading/env_btc_ccxt.py` | BTC environment via CCXT. |

**DRL agents — `finrl/agents/`:**

| Folder/file | Role |
|---|---|
| `stablebaselines3/models.py` | `DRLAgent` + `MODELS = {"a2c": A2C, "ddpg": DDPG, "td3": TD3, "sac": SAC, "ppo": PPO, "tqc": TQC, "crossq": CrossQ}` (SB3 + `sb3-contrib`); `MODEL_KWARGS` taken automatically from `finrl/config.py` (`<NAME>_PARAMS`); includes `TensorboardCallback`, `DRL_prediction()`, and `DRLEnsembleAgent` (used by `ensemble_stock_trading.py`). Also `hyperparams_opt.py` (Optuna-style tuning) and `tune_sb3.py`. |
| `elegantrl/models.py` | Agents from ElegantRL (PPO etc., used as the default demo in `finrl/train.py`/`main.py`). |
| `rllib/models.py`, `rllib/drllibv2.py` | Agents via Ray RLlib. |
| `fasttd3/` (`agent.py`, `buffer.py`, `networks.py`) | FastTD3 implementation. |
| `portfolio_optimization/` (`models.py`, `algorithms.py`, `architectures.py`, `utils.py`) | Portfolio optimisation models (not pure DRL). |

**Data — `finrl/meta/`:**

| File | Role |
|---|---|
| `data_processor.py` | `DataProcessor(data_source)` facade: `download_data()`, `clean_data()`, `add_technical_indicator()`, `add_turbulence()`, `add_vix()`, `df_to_array()`. |
| `data_processors/processor_yahoofinance.py`, `processor_alpaca.py`, `processor_wrds.py`, `processor_fxmacrodata.py` | The processors **actually dispatched** by `DataProcessor` (only these 4 sources — see §5). |
| `data_processors/processor_ccxt.py`, `processor_eodhd.py`, `processor_joinquant.py`, `processor_quantconnect.py`, `processor_sinopac.py` (+ `func.py`) | Additional processors that **exist as files but are not dispatched** by `DataProcessor` in this version — a sign of inconsistent / partly dead code (see §7). |
| `preprocessor/preprocessors.py` | `FeatureEngineer` (indicators + VIX + turbulence + scaling via `GroupByScaler`/`MaxAbsScaler` from sklearn), `data_split()`, `load_dataset()`. |
| `preprocessor/yahoodownloader.py` | `YahooDownloader(start_date, end_date, ticker_list).fetch_data()` via `yfinance` → DataFrame with columns `date, open, high, low, close, volume, tic`. |
| `preprocessor/dow.py` | `DOW_30_HISTORICAL_UNIVERSE`, `add_dow_membership()` — handling index constituent changes (point-in-time, anti look-ahead bias). |
| `preprocessor/tusharedownloader.py`, `ibkrdownloader.py`, `shioajidownloader.py`, `fxmacrodatadownloader.py` | Regional downloaders (Tushare, IBKR, Sinopac/Shioaji, FXMacroData). |

**Applications — `finrl/applications/`:**

| Folder | Role |
|---|---|
| `stock_trading/` | `stock_trading.py`, `stock_trading_rolling_window.py`, `fundamental_stock_trading.py`, `ensemble_stock_trading.py` (A2C/DDPG/PPO ensemble — reproduction of the ICAIF 2020 paper; equivalent notebook: `examples/FinRL_Ensemble_StockTrading_ICAIF_2020.ipynb`). |
| `portfolio_allocation/` | Portfolio allocation. |
| `cryptocurrency_trading/` | Crypto trading (contains `actor.pth` + `recorder.npy` from old training runs). |
| `high_frequency_trading/` | HFT (only `__init__.py` + `actor.pth` + `recorder.npy` — thin, see §7). |
| `imitation_learning/` | `Imitation_Sandbox.ipynb`, `Stock_Selection.ipynb`, `Weight_Initialization.ipynb` + `README.md`. |
| `Stock_NeurIPS2018/` | Notebook reproducing the NeurIPS 2018 paper (Data → Train → Backtest). |

**Utilities:** `finrl/plot.py` — `backtest_stats()` (via `pyfolio.timeseries.perf_stats`: Sharpe, drawdown, etc.), `backtest_plot()` (baseline `^DJI`), `get_daily_return()`; `finrl/config.py` — all global constants; `unit_tests/` — environment, downloader (Yahoo, Alpaca), preprocessor, and paper trading tests; `docs/source/` — Sphinx documentation (Read the Docs).

---

## 3. Complete Features + Advantages

### 3.1 Complete features (proven to exist in code)

1. **Multi data source** — The "Supported Data Sources" table in `README.md` claims ~15+ sources (Yahoo Finance, Alpaca, Binance, CCXT, WRDS, JoinQuant, Tushare, Baostock, Akshare, IEXCloud, EOD HD, QuantConnect, RiceQuant, Sinopac, FXMacroData, etc.), from US stocks, China A-shares, Taiwan stocks, crypto, FX/macro, to tick data (WRDS 1 ms, QuantConnect 1 s). Frequencies 1 s–1 day. **Note:** the README claim is broader than what `DataProcessor` dispatches (see §5/§7).
2. **Technical indicators & risk features** — Default `INDICATORS` in `finrl/config.py`: `macd`, `boll_ub`, `boll_lb`, `rsi_30`, `cci_30`, `dx_30`, `close_30_sma`, `close_60_sma` (via `stockstats` + TA-Lib). The README adds `macd, boll_ub, boll_lb, rsi_30, dx_30, close_30_sma, close_60_sma` and notes users can add their own features (`user_defined_feature` in `FeatureEngineer`).
3. **VIX & turbulence index** — `FeatureEngineer(use_vix=True, use_turbulence=True)`; VIX is used as `risk_indicator_col` and `turbulence_threshold` in the environment to stop buying / liquidate when the market is turbulent (built-in environment risk aversion).
4. **Ensemble strategy** — `DRLEnsembleAgent` (`finrl/agents/stablebaselines3/models.py`) + `finrl/applications/stock_trading/ensemble_stock_trading.py`: trains several agents (A2C/DDPG/PPO) and picks the best one per validation period (rolling window) — the core of the ICAIF 2020 paper ("Deep reinforcement learning for automated stock trading: An ensemble strategy", 426 citations).
5. **Multiple ready-to-use DRL algorithms** — 7 SB3 models (`a2c, ddpg, td3, sac, ppo, tqc, crossq`) + ElegantRL + RLlib + FastTD3, with default hyperparameters per algorithm in `finrl/config.py` and tuning (`hyperparams_opt.py`, `tune_sb3.py`).
6. **Portfolio allocation & optimisation** — Dedicated environments and models for portfolio allocation/optimisation (`env_portfolio_allocation/`, `env_portfolio_optimization/`, `agents/portfolio_optimization/`), plus the Mean Variance Optimization (MVO) baseline mentioned in `README.md` § backtest tutorial.
7. **Cryptocurrency trading** — Multi-crypto environment (`env_multiple_crypto.py`), BTC via CCXT (`env_btc_ccxt.py`), `cryptocurrency_trading/` application.
8. **High-frequency trading (HFT)** — `high_frequency_trading/` application (very thin — see §7).
9. **Paper trading (Alpaca)** — `finrl/meta/paper_trading/alpaca.py` (`PaperTradingAlpaca`) and `finrl/meta/env_stock_trading/env_stock_papertrading.py` (`AlpacaPaperTrading`); demo notebook `examples/FinRL_PaperTrading_Demo.ipynb` and `examples/FinRL_PaperTrading_Demo_refactored.py`.
10. **Backtesting & evaluation** — `finrl/plot.py` (`backtest_stats` via pyfolio: returns, Sharpe, max drawdown, etc.; `backtest_plot` vs baseline `^DJI`); the 2026 tutorial compares 5 agents vs the point-in-time equal-weight Dow vs DJIA; `examples/FinRL_PortfolioOptimizationEnv_Demo.ipynb`.
11. **Correct point-in-time index membership handling** — `finrl/meta/preprocessor/dow.py` + `is_member` in the 2026 tutorial: constituents that leave the index are liquidated, actions for inactive stocks are rejected, and missing prices for active members fail data preparation (rather than being silently dropped) — anti-*survivorship/look-ahead bias* practice worth imitating.
12. **Imitation learning & stock selection** — `finrl/applications/imitation_learning/` (sandbox, stock selection, weight initialisation).
13. **Fundamental trading** — `finrl/applications/stock_trading/fundamental_stock_trading.py` (fundamental-based signals, not only technical).
14. **Rolling-window training** — `stock_trading_rolling_window.py` (periodic retraining as the market moves).
15. **Training observability** — TensorBoard + CSV + stdout loggers in SB3 (`examples/FinRL_StockTrading_2026_2_train.py` uses `stable_baselines3.common.logger.configure`).
16. **Large documentation & community** — Sphinx docs (`docs/source/`), many tutorials/notebooks (`examples/`, `figs/FinRL_Tutorials.png`), Discord, hundreds of academic citations (ensemble paper 426 citations, FinRL NeurIPS 2020 paper 275 citations).

### 3.2 Advantages (compared with the other MyStock repos)

- **Most "research-complete"**: one repo covers data → features → environment → agents → backtest → paper trading, grounded in peer-reviewed papers (NeurIPS/ICAIF).
- **Clean Gym/Gymnasium environment abstraction**: `StockTradingEnv` is easy to understand — explicit state/action/reward, with env variants (cash-penalty, stop-loss, NumPy) showing how to model costs, risk, and constraints separately.
- **Ensemble + rolling window** is a real methodological advantage: not one model, but selecting the best model per period — a pattern rare in the other repos.
- **Built-in environment risk management** (turbulence/VIX threshold, transaction costs, `hmax`, cash penalty) — risk is part of the MDP, not an afterthought.
- **Multi-asset class** in one framework: stocks + crypto + portfolio + (claimed) HFT + FX/macro.
- **Tutorial reproducibility**: the 2026 flow (3 numbered scripts) is the neatest end-to-end pipeline among the MyStock repos — easy to turn into a specification.

---

## 4. Data Sources & API Key Requirements

### 4.1 Data sources per `README.md` ("Supported Data Sources" table)

| Source | Coverage | Max frequency | Request limit |
|---|---|---|---|
| Yahoo Finance (`yfinance`) | US stocks | 1 minute | 2,000/hour |
| Alpaca | US stocks, ETFs | 1 minute | per account |
| Binance / CCXT | Crypto | 1 s / 1 minute | per API |
| WRDS | US stocks (TAQ) | 1 ms | 5 requests at once |
| QuantConnect | US stocks | 1 s | — |
| JoinQuant / Tushare / Baostock / Akshare / RiceQuant | China stocks | 1 min–1 day | per account |
| IEXCloud | US stocks (NMS) | 1 day | 100/s/IP |
| EOD Historical Data | US stocks | 1 minute | per API |
| FXMacroData | FX + macro calendar | daily/event | per account |
| Sinopac | Taiwan stocks | 1 minute | per account |

Plus in README comments (inactive): Alpha Vantage, Polygon, Tiingo, Quandl, Finnhub, FMP, Marketstack, etc. — **not active in the main table**, do not rely on them.

### 4.2 What actually needs an API key / account (code evidence)

| Requirement | Evidence file | Notes |
|---|---|---|
| **Alpaca API key + secret** | `finrl/config.py`: `ALPACA_API_KEY = "xxx"`, `ALPACA_API_SECRET = "xxx"`, `ALPACA_API_BASE_URL = "https://paper-api.alpaca.markets"`; `finrl/config_private.py` (placeholder `"xxx"`); `finrl/main.py` `trade` mode must read them | Required for paper trading & Alpaca data. |
| **WRDS** | `requirements.txt` / `pyproject.toml`: `wrds`; `finrl/meta/data_processors/processor_wrds.py` | Needs an institutional WRDS (Wharton) account — expensive, unrealistic for general users. |
| **JoinQuant** | `requirements.txt`: `jqdatasdk` | Needs a JoinQuant account. |
| **Tushare** | `finrl/meta/preprocessor/tusharedownloader.py` | Needs a Tushare token. |
| **EOD HD / IEXCloud / FXMacroData** | `processor_eodhd.py`, `processor_fxmacrodata.py` (API key via `kwargs` `API_KEY` in `finrl/meta/data_processor.py`) | Needs a paid API key. |
| **Binance / CCXT** | `requirements.txt`: `ccxt>=1.66.32`; `processor_ccxt.py` | Public data generally without a key; trading needs a key. |
| **Yahoo Finance** | `yfinance` (`finrl/meta/preprocessor/yahoodownloader.py`) | **No key** — the default path of the 2026 tutorial and `finrl/train.py` (`data_source="yahoofinance"`). Most realistic for MyStockApp's early stage — and it is the decided provider (D4) for US stocks + ETFs. |
| **Alpaca (data)** | `processor_alpaca.py` | Needs a key (see above). |

### 4.3 Important gap: claims vs implementation

`DataProcessor` in `finrl/meta/data_processor.py` only **dispatches 4 sources**: `alpaca`, `wrds`, `yahoofinance`, `fxmacrodata`. Other sources that have processor files (`processor_ccxt.py`, `processor_eodhd.py`, `processor_joinquant.py`, `processor_quantconnect.py`, `processor_sinopac.py`) are **not reachable** through this facade — users must call the processor directly or use the old `preprocessor/*downloader.py` path. For MyStockApp: do not copy the README table verbatim as a feature promise; **promise only sources actually tested end-to-end**.

---

## 5. What CAN Be Used / Imitated for MyStockApp (Web App)

> Principle: **imitate the patterns & specifications, not the code verbatim** (FinRL code is Python research scripts, not a web service).

| # | What to imitate | Evidence in FinRL | Proposed MyStockApp module |
|---|---|---|---|
| 1 | **3-stage Data → Train → Backtest pipeline** as the main workflow | `examples/FinRL_StockTrading_2026_1_data.py`, `..._2_train.py`, `..._3_Backtest.py`; `finrl/train.py` / `test.py` / `trade.py` | **Strategy Lab (3-step wizard)**: step 1 download & preview data, step 2 pick an agent & train (async job + progress), step 3 backtest & compare. Each step stores artefacts (CSV/model/report) so it can be repeated. |
| 2 | **Standardised feature engineering**: indicators + VIX + turbulence | `finrl/config.py` (`INDICATORS`); `finrl/meta/preprocessor/preprocessors.py` (`FeatureEngineer`) | **Indicator Engine**: standard indicator list (MACD, RSI-30, CCI-30, DX-30, Bollinger, SMA-30/60) + VIX/turbulence risk score; shown as toggleable columns on the stock page. |
| 3 | **Trading environment as a "simulation engine"** (state, action, reward, costs, `hmax`) | `finrl/meta/env_stock_trading/env_stocktrading.py` (`StockTradingEnv`) | **Backtest Engine** (separate Python service): port the env concepts — initial capital, 0.1% cost, max lot per trade, stop-loss & cash-penalty as options — but implemented as a deterministic + vectorised *backtester*, not Gym, so it is fast on the web. |
| 4 | **Ensemble & rolling window** (pick the best model per period) | `finrl/applications/stock_trading/ensemble_stock_trading.py`; `stock_trading_rolling_window.py`; `DRLEnsembleAgent` | **Strategy Lab → Ensemble mode**: train A2C/PPO/TD3/SAC then combine by validation score per window; show "model selected per period" in the UI. (Phase 2, not MVP.) |
| 5 | **Comparison baselines in every backtest** (equal-weight + index) | `examples/FinRL_StockTrading_2026_3_Backtest.py` (point-in-time equal-weight baseline + DJIA `^DJI`) | **Backtest Result page**: every strategy result is always shown next to Buy-and-Hold and index baselines (DJIA / S&P 500 for the US universe). Without a baseline, a return number is meaningless. |
| 6 | **Pyfolio evaluation metrics** (Sharpe, drawdown, daily returns) | `finrl/plot.py` (`backtest_stats`, `get_daily_return`) | **Performance Report**: metric cards (total return, Sharpe, Sortino, max drawdown, win rate, turnover) + equity curve chart — imitate the contents of `perf_stats`, not the pyfolio dependency itself (pyfolio is unmaintained; use `quantstats`/own calculations). |
| 7 | **Point-in-time index membership handling** (`is_member`) | `finrl/meta/preprocessor/dow.py`; `examples/FinRL_StockTrading_2026_1_data.py` | **Data Service**: store index constituent history (DOW 30 / Nasdaq 100) per date; backtests only use constituents active at that time; missing data for active members = error, not silently dropped. |
| 8 | **Paper trading as a safe mode** (not live trading) | `finrl/meta/paper_trading/alpaca.py`; `finrl/trade.py` (`trade_mode="paper_trading"`) | **Paper Trading (virtual portfolio)**: virtual portfolio with virtual money, simulated execution from market prices — a safe web feature that delivers value fastest. Live trading is **deferred** until there is a broker API + risk controls. |
| 9 | **Portfolio allocation** (action = weights, not shares) | `finrl/meta/env_portfolio_allocation/env_portfolio.py` (`StockPortfolioEnv`) | **Portfolio Builder**: weight allocation + mean-variance optimisation (MVO) as a simple baseline; DRL allocation in a later phase. |
| 10 | **Centralised configuration** (dates, indicators, hyperparameters, tickers) | `finrl/config.py`, `finrl/config_tickers.py` | **Settings/Strategy Config**: one place storing strategy presets (ticker universe, period, indicators, per-algorithm hyperparameters) as JSON in the DB — not manually edited `.py` files. |
| 11 | **Standard artefacts & directories** (`datasets/`, `trained_models/`, `results/`, `tensorboard_log/`) | `finrl/config.py` (`DATA_SAVE_DIR`, `TRAINED_MODEL_DIR`, `RESULTS_DIR`, `TENSORBOARD_LOG_DIR`); `finrl/main.py::check_and_make_directories` | **Job & Artefact Store**: every training/backtest run stores artefacts (dataset CSV, model, report, charts) with a run ID + metadata — viewable/re-downloadable from the UI. |
| 12 | **Default indicator + ticker lists** (DOW 30, Nasdaq 100) | `finrl/config.py`, `finrl/config_tickers.py` | **Watchlist & Universe**: default universes (DOW 30 / Nasdaq 100 for the US) as quick picks when creating a strategy. |

---

## 6. What Does NOT Fit / Do Not Imitate

| # | Item | Reason (evidence) |
|---|---|---|
| 1 | **Using FinRL directly as a web backend** | FinRL is a **research/education framework, not a product**: no HTTP API, no authentication, no database, no UI, no multi-user support. Its flow is scripts + notebooks + CLI (`finrl/main.py --mode=train`). Wrapping it raw into a web app = moving all research weaknesses into production. |
| 2 | **Synchronous DRL training in a web request** | Training 5 agents × 20,000 timesteps (2026 tutorial) is heavy work (CPU/GPU, minutes–hours). On the web it must be a **background job** (queue/worker) with progress & cancellation — FinRL has no such concept. |
| 3 | **Live trading with real money** | FinRL only has **Alpaca paper trading** (`finrl/trade.py` → `AlpacaPaperTrading`); there is no order management, no order/portfolio/strategy risk limits (the FinRL-X README states classic FinRL risk management is "only Gym environment constraints"). Live trading needs a broker API, order management, a kill-switch, and an audit trail — none of which are in this repo. |
| 4 | **Copying the 15+ data source list as a promise** | `DataProcessor` only dispatches 4 sources (§4.3); many processors/downloaders are untested on the main path. Promising "supports all sources" would be false to users. Start with **1–2 reliable sources** (Yahoo Finance free + one official provider). |
| 5 | **Heavy & fragile dependencies** | `requirements.txt` + `pyproject.toml`: `ray`, `elegantrl` (from git), `swig`, `TA-lib` (must come via conda), `selenium`/`webdriver-manager`, `wrds`, `jqdatasdk`, `pyfolio-reloaded`. Installation is notoriously problematic (TA-Lib/SWIG). MyStockApp must minimise dependencies: separate the *training service* (heavy Python) from the *web app* (light). |
| 6 | **API keys in Python files** | `finrl/config.py` and `finrl/config_private.py` store `"xxx"` placeholders in the repo — a dangerous pattern if copied. MyStockApp: store credentials in a **secret manager / environment variables**, never in the repo. |
| 7 | **HFT & crypto as MVP features** | The `high_frequency_trading/` folder is practically empty (only `__init__.py` + old `.pth`/`.npy` artefacts); the crypto env exists but its ecosystem (execution, liquidity, fees) is not discussed. Do not make them MVP headlines. |
| 8 | **Relying on pyfolio** | `finrl/plot.py` uses `pyfolio`/`pyfolio-reloaded` — a library that is practically unmaintained. Compute metrics yourself / use a library that is still alive. |
| 9 | **Script-style state management** | Global constants in `finrl/config.py`, relative paths (`train_data.csv`, `trained_models/`), assumptions about the *current working directory* — fragile on a server. Replace with per-run configuration in the DB + object storage. |

---

## 7. Risks / Limitations

1. **Legacy status (biggest risk).** The repo owners themselves direct new users to **FinRL-X / FinRL-Trading** (`README.md`). Classic FinRL will likely receive only minimal maintenance. Bugs and outdated dependencies (e.g. `gymnasium` vs `gym`, `pyfolio`, `ray`) may not be fixed. **Mitigation:** imitate its design, do not make it a MyStockApp runtime dependency; pin versions & isolate the training service (container).
2. **DRL performance is not guaranteed.** The tutorial backtest results (20,000 timesteps) are educational examples, not proof of profit. DRL easily *overfits* training data, is sensitive to *seeds* & hyperparameters, and needs large compute (GPU recommended; `requirements.txt` includes `gputil`). **Mitigation:** always show baselines, *walk-forward* / rolling-window results, and a disclaimer that backtests ≠ future performance.
3. **Yahoo Finance data quality.** Free & keyless, but its format can change, it can *rate-limit* (2,000/hour per the README), and it is not suitable for serious intraday data. Missing data is handled strictly in the 2026 tutorial (error) — good, but it means a job can fail completely because of one ticker. **Mitigation:** cache data, validate, use a fallback provider.
4. **Internal inconsistencies.** (a) `DataProcessor` dispatches only 4 of ~9 processor files; (b) two pipeline paths (generic `train.py` vs 2026 tutorial) with different env implementations (`env_stocktrading_np` vs `env_stocktrading`); (c) `finrl/test.py` duplicates `add_turbulence`/`add_vix` in `data_processor.py`; (d) "bug fix" comments scattered in `finrl/main.py`/`train.py` (e.g. `state_dim` calculation). **Mitigation:** when imitating, pick **one** canonical path (the 2026 tutorial) as the specification.
5. **Thin HFT/crypto coverage.** `high_frequency_trading/` is almost empty; the crypto env (`env_multiple_crypto.py`) is a non-Gym custom env. Do not base effort estimates for HFT features on it.
6. **Security & compliance.** No auth, audit, or production risk controls; disclaimers in `finrl/meta/paper_trading/alpaca.py` and `README.md`: *"Nothing herein is financial advice… NOT a recommendation to trade real money."* MyStockApp must display an equivalent disclaimer and **must not** market backtest results as a promise of returns.
7. **Trademark licence risk (see §8).** The code is MIT, but the FinRL name/logo are trademarks of FinRL LLC.
8. **Market context.** FinRL's default universe & examples are **US stocks (DOW 30)** and partly China; there is no special support for other markets. This fits MyStockApp's US stocks + ETFs universe; US exchange hours, calendars, and fees still need to be handled in MyStockApp itself.

---

## 8. Licence Notes

- **Code: MIT License** — `LICENSE` (Copyright (c) 2024 AI4Finance Foundation Inc.) and `pyproject.toml`/`setup.py` (`license = "MIT"`, classifier *OSI Approved :: MIT License*). MIT permits use, modification, distribution, and sublicensing — including for commercial products — **provided** the copyright notice + licence text are included in all copies/substantial portions.
- **Recommended practice:** if MyStockApp uses/adapts FinRL code, include attribution (copyright AI4Finance Foundation Inc. + MIT text) in a `NOTICE`/`THIRD_PARTY_LICENSES.md` file and in the headers of adapted files.
- **Trademark Notice (important!)** — `README.md` § "LICENSE" states: *"FinRL and the FinRL logo are trademarks of FinRL LLC. Use of these marks by the AI4Finance Foundation is permitted under license. The open-source license for this repository does not grant any right to use the FinRL name, logo, or related trademarks without prior written permission from FinRL LLC."* **This means: do not name MyStockApp products/features "FinRL", do not use the FinRL logo, and do not claim affiliation/endorsement.**
- **Financial disclaimer** — README: *"We are sharing codes for academic purposes under the MIT license. Nothing herein constitutes financial advice or a recommendation to trade real money."* MyStockApp must carry an equivalent disclaimer in the UI (strategy, backtest, and paper trading pages).
- **Papers/citations (not a licence, but academic ethics):** if MyStockApp publishes its ensemble/DRL methodology, the correct citations are Liu et al. 2020 (NeurIPS DRL Workshop, `arXiv:2011.09607`) and the ICAIF 2020 ensemble paper — both listed in `README.md` § "Citing FinRL".

---

## 9. Feature → Proposed MyStockApp Module Mapping Table

> Priorities: **P0** = MVP, **P1** = phase 2 (after the MVP is stable), **P2** = research/later.
> The "FinRL Source" column points to evidence files/paths; "Notes" contains mandatory web-app adjustments.

| # | FinRL feature | Proposed MyStockApp module | Priority | FinRL source | Notes |
|---|---|---|---|---|---|
| 1 | OHLCV data download & cleaning (Yahoo Finance) | **Data Service** — download, cache, validate OHLCV; `/api/market-data` endpoint | P0 | `finrl/meta/preprocessor/yahoodownloader.py`; `finrl/meta/data_processor.py` | Start with Yahoo Finance (no key); add official providers later. |
| 2 | Technical indicators (MACD, RSI, CCI, DX, Bollinger, SMA) | **Indicator Engine** — indicator computation + visualisation on stock charts | P0 | `finrl/config.py` (`INDICATORS`); `finrl/meta/preprocessor/preprocessors.py` | Compute in the backend (Python/pandas or port to JS), store as feature columns. |
| 3 | VIX & turbulence as risk signals | **Risk Widget** — market risk score (VIX/turbulence) on the dashboard & stock pages | P0 | `finrl/meta/preprocessor/preprocessors.py` (`FeatureEngineer`); `finrl/meta/env_stock_trading/env_stocktrading.py` (`turbulence_threshold`) | VIX is a US index, which fits the US universe. |
| 4 | Ticker universe + point-in-time index membership | **Universe & Watchlist** — DOW 30 / Nasdaq 100 + constituent history | P0 | `finrl/config_tickers.py`; `finrl/meta/preprocessor/dow.py` | Historical constituent data must be sourced/built. |
| 5 | Data → Train → Backtest pipeline (3 steps) | **Strategy Lab** — 3-step wizard + async jobs + artefacts per run | P0 (backtest) / P1 (DRL train) | `examples/FinRL_StockTrading_2026_1_data.py`, `..._2_train.py`, `..._3_Backtest.py` | DRL training = separate worker (queue), not in the HTTP request. GPU training, if needed, runs on Google Colab via colab-cli. |
| 6 | Backtest vs baselines (equal-weight + index) | **Backtest Report** — equity curve, pyfolio-style metrics, baseline comparison | P0 | `examples/FinRL_StockTrading_2026_3_Backtest.py`; `finrl/plot.py` | Baselines are mandatory: Buy-and-Hold + DJIA / S&P 500. |
| 7 | Evaluation metrics (Sharpe, drawdown, daily returns) | **Performance Report** — metric cards + drawdown chart | P0 | `finrl/plot.py` (`backtest_stats`, `get_daily_return`) | Compute yourself / use a maintained library; do not use pyfolio. |
| 8 | 5 SB3 DRL agents (A2C, DDPG, PPO, TD3, SAC) + TQC/CrossQ | **Strategy Lab → DRL Strategies** — pick an agent, hyperparameters, train, compare | P1 | `finrl/agents/stablebaselines3/models.py` (`MODELS`); `finrl/config.py` (`*_PARAMS`) | Phase 2; needs a GPU/CPU worker + honest cost & time estimates in the UI. |
| 9 | Ensemble (pick the best agent per period) | **Strategy Lab → Ensemble Mode** | P1 | `finrl/applications/stock_trading/ensemble_stock_trading.py`; `DRLEnsembleAgent` | Show "agent selected per period" for transparency. |
| 10 | Rolling-window training | **Strategy Lab → Walk-forward Backtest** | P1 | `finrl/applications/stock_trading/stock_trading_rolling_window.py` | Prevents overfitting; make it the default backtest mode for DRL strategies. |
| 11 | Paper trading (Alpaca) | **Paper Trading / Virtual Portfolio** — virtual portfolio, simulated orders | P0 | `finrl/meta/paper_trading/alpaca.py`; `finrl/trade.py` (`trade_mode="paper_trading"`) | No broker in the MVP: simulated execution from market prices; Alpaca optional in P1. |
| 12 | Portfolio allocation (portfolio weights) | **Portfolio Builder** — weight allocation + MVO baseline | P1 | `finrl/meta/env_portfolio_allocation/env_portfolio.py`; `finrl/agents/portfolio_optimization/` | MVO first (deterministic, cheap); DRL allocation later. |
| 13 | Crypto trading (multi-crypto env) | **Crypto Section** (prices + simple backtest) | P2 | `finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py`; `finrl/applications/cryptocurrency_trading/` | Not MVP; crypto data & fees differ from stocks. |
| 14 | HFT | **— Not proposed —** | — | `finrl/applications/high_frequency_trading/` (almost empty) | Do not make it a feature; it needs completely different infrastructure. |
| 15 | Imitation learning / stock selection | **Screener / Stock Selection** (research) | P2 | `finrl/applications/imitation_learning/` | Idea: stock ranking; implement from scratch, do not port the notebooks. |
| 16 | Fundamental trading | **Fundamental Panel** — fundamental ratios on the stock page | P1 | `finrl/applications/stock_trading/fundamental_stock_trading.py` | Needs a fundamental data source (not concretely present in FinRL). |
| 17 | Centralised configuration (config.py) | **Strategy Config / Presets** — presets stored in the DB | P0 | `finrl/config.py`; `finrl/config_tickers.py` | Replace `.py` files with JSON in the DB + a UI form. |
| 18 | Run artefacts (datasets/trained_models/results) | **Run History & Artefact Store** | P0 | `finrl/config.py` (`DATA_SAVE_DIR`, `TRAINED_MODEL_DIR`, `RESULTS_DIR`); `finrl/main.py::check_and_make_directories` | Every run: ID, parameters, artefacts, results — reopenable. |
| 19 | Training observability (TensorBoard) | **Job Progress & Logs** — progress, logs, reward/loss charts in the UI | P1 | `examples/FinRL_StockTrading_2026_2_train.py` (TensorBoard/CSV logger) | Simplify: SSE/WebSocket progress + equity chart, not a full TensorBoard. |
| 20 | Multi data source (15+ claim) | **Data Provider Abstraction** — a swappable provider interface | P1 | `finrl/meta/data_processor.py` (`DataProcessor` facade); `finrl/meta/data_processors/` | Imitate the **facade pattern**, not the source list; promise only tested providers. |

---

## 10. Recommended Implementation Order (for MyStockApp)

1. **Data foundation (P0):** Data Service (Yahoo Finance) + Indicator Engine + Universe/Watchlist + stock pages with charts & indicators. This delivers value without any DRL.
2. **Deterministic backtest (P0):** Backtest Engine (simple rules: Buy-and-Hold, SMA crossover, etc.) + Backtest Report with baselines & metrics. Validate this engine before touching DRL.
3. **Virtual paper trading (P0):** virtual portfolio + simulated orders — a safe "trading" feature that is immediately tangible.
4. **Strategy Lab — DRL (P1):** separate training worker, 2–3 agents first (PPO + A2C), ensemble & walk-forward to follow.
5. **Portfolio & fundamentals (P1):** Portfolio Builder (MVO) + Fundamental Panel.
6. **Crypto & advanced research (P2):** only after the stock core is stable.

**Decisions already made (do not re-ask):** the initial universe is **US stocks + ETFs** (FinRL's examples are US/China, and the US examples fit); DRL training runs on **Google Colab via colab-cli** when a GPU is needed, not on the cloud VM; the data provider is **Yahoo Finance** (D4).

---

## 11. List of Files Read (evidence)

- `README.md` — identity, FinRL-X roadmap, data source table, publications, licence + trademark notice
- `LICENSE` — MIT (Copyright (c) 2024 AI4Finance Foundation Inc.)
- `pyproject.toml`, `setup.py`, `requirements.txt` — version 0.3.8, Python ^3.7, dependencies
- `finrl/README.md` — 3-layer structure + train-test-trade pipeline
- `finrl/config.py`, `finrl/config_tickers.py`, `finrl/config_private.py` — constants, indicators, tickers, API key placeholder
- `finrl/main.py`, `finrl/train.py`, `finrl/test.py`, `finrl/trade.py`, `finrl/plot.py` — pipeline & evaluation
- `examples/FinRL_StockTrading_2026_1_data.py`, `examples/FinRL_StockTrading_2026_2_train.py`, `examples/FinRL_StockTrading_2026_3_Backtest.py`, `examples/README.md` — canonical 2026 tutorial
- `finrl/meta/` (listing) + `finrl/meta/data_processor.py`, `finrl/meta/preprocessor/preprocessors.py`, `finrl/meta/preprocessor/yahoodownloader.py`, `finrl/meta/preprocessor/dow.py` — data layer
- `finrl/meta/env_stock_trading/env_stocktrading.py` (start of file), `finrl/meta/env_portfolio_allocation/env_portfolio.py` (start), `finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py` (start) — environments
- `finrl/agents/` (listing) + `finrl/agents/stablebaselines3/models.py` (start) — DRL agents
- `finrl/applications/` (listing) + `finrl/applications/stock_trading/ensemble_stock_trading.py` (start) — applications
- `finrl/meta/paper_trading/alpaca.py` (start) — paper trading

> Method note: this analysis **only read files** (`muse.read`). No terminal commands, installation, code execution, or `rea` were run. The repo size (±33 MB) is taken from the assignment data.
