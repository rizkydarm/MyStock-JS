# 09 — Reverse Engineering: FinRL — PROCESSING API/Functions (not get-info)

> **Document status:** Planning only — **do not code yet**.
> This document is the result of a read-only review (no `exec`, `git`, install, run, or `rea`)
> of the local repo `~/workspace/MyStock/FinRL`.
> It complements the general profile `04-FinRL.md` — this document **only** maps
> **processing** functions (compute / train / simulate / evaluate / execute paper trading),
> and does **not** repeat the general profile summary.
> All claims are referenced to files/paths in that repo.
> Language: English.

---

## Brief summary

FinRL turns data into trading decisions through **one straight pipeline**:

```
Raw OHLCV → clean → FeatureEngineer (indicators + VIX + turbulence)
  → df_to_array (price/tech/turbulence array)
  → Gym Environment (state / action / reward / cost / turbulence gate)
  → DRL Agent (SB3 / ElegantRL / RLlib) — train → predict
  → Backtest (account_value + pyfolio metrics + baseline)
  → Paper trading Alpaca (PPO only, market order)
```

Most important points for MyStockApp:

1. **FinRL processing is almost entirely local Python functions, not external APIs.**
   The only "external processing APIs" are Alpaca (paper trading) and
   data downloaders (Yahoo/Alpaca/WRDS). All indicators, environment, training,
   and backtesting are computed inside the repo.
2. **There are two different and inconsistent pipeline paths** — the generic path
   (`finrl/train.py` + NumPy env) vs the 2026 tutorial path
   (`examples/FinRL_StockTrading_2026_*.py` + DataFrame env). The 2026 path is
   the canonical / currently README-recommended one.
3. **Technical indicators are not computed by FinRL itself** — FinRL only selects
   column names; the computation is delegated to the `stockstats` library.
4. **There is no HTTP API, no vectorized backtester, no order management.** Backtest = running the agent in the environment; paper trading = a `while True` loop that sends market orders to Alpaca.

**Classification used in this document:**

| Code | Meaning |
|---|---|
| **(a) External API** | Calls a service outside the repo (Alpaca REST, Yahoo Finance, WRDS, etc.) |
| **(b) Local Python function** | Computed inside the repo, without network (indicators, env, training, metrics) |
| **(c) Pipeline** | Train/test/trade orchestration combining (a) + (b) |

---

## 1) Processing architecture map (train–test–trade pipeline)

### 1.1 Two pipeline paths

| Path | Entry point | Env used | Default agent | Status |
|---|---|---|---|---|
| **A — Generic** | `finrl/train.py::train()`, `finrl/test.py::test()`, `finrl/trade.py::trade()`, `finrl/main.py::main()` (`--mode=train\|test\|trade`) | `finrl/meta/env_stock_trading/env_stocktrading_np.py::StockTradingEnv` (NumPy array) | ElegantRL PPO (demo `__main__`); SB3/RLlib optional | Old path; still works, but not the one the README recommends |
| **B — 2026 Tutorial (canonical)** | `examples/FinRL_StockTrading_2026_1_data.py` → `_2_train.py` → `_3_Backtest.py` | `finrl/meta/env_stock_trading/env_stocktrading.py::StockTradingEnv` (DataFrame) | SB3: A2C, DDPG, PPO, TD3, SAC (20,000 timesteps each in the example) | **Reference path for MyStockApp** |

### 1.2 Data flow of path A (generic)

```
finrl/train.py::train(start_date, end_date, ticker_list, data_source,
                      time_interval, technical_indicator_list, drl_lib, env,
                      model_name, if_vix=True, **kwargs)          # (c) pipeline
  ├─ DataProcessor(data_source, **kwargs)                          # (b) facade, see §2.1
  ├─ dp.download_data(...)      → OHLCV DataFrame                 # (a) get-info
  ├─ dp.clean_data(data)        → Clean DataFrame                 # (b)
  ├─ dp.add_technical_indicator(data, technical_indicator_list)   # (b)
  ├─ dp.add_vix(data)           → VIXY column (not ^VIX!)         # (a)+(b), see §4.3
  ├─ dp.df_to_array(data, if_vix)
  │    → (price_array, tech_array, turbulence_array)              # (b)
  ├─ env(config={price_array, tech_array, turbulence_array,
  │              if_train: True}) → env_instance                  # (b)
  └─ drl_lib branch:
       elegantrl → DRLAgent_erl.get_model() → train_model() → saved to cwd
       rllib     → DRLAgent_rllib.get_model() → train_model(total_episodes)
       stable_baselines3 → DRLAgent_sb3.get_model() →
                           train_model(total_timesteps) → trained_model.save(cwd)
```

`finrl/test.py::test(...)` — same pattern with `if_train=False`, then
calls `DRL_prediction*` per `drl_lib` and returns
`episode_total_assets` (list of account values per step). Note: `test.py`
does **not** call `add_turbulence()` — only `add_vix()` — so the
`turbulence_array` entering the env on this path actually contains the
`VIXY` column (see `processor_yahoofinance.py::df_to_array`, §2.1).

`finrl/trade.py::trade(..., trade_mode="backtesting"|"paper_trading", API_KEY,
API_SECRET, API_BASE_URL, **kwargs)` — (c) pipeline:

- `trade_mode="backtesting"` → full delegation to `test()`.
- `trade_mode="paper_trading"` → `AlpacaPaperTrading(...,
  turbulence_thresh=30, max_stock=1e2, latency=None).run()`.

`finrl/main.py::main()` — (c) CLI: `--mode=train|test|trade`; `trade` mode
**must** read `ALPACA_API_KEY`/`ALPACA_API_SECRET` from
`finrl/config_private.py`, otherwise → `FileNotFoundError`.
`check_and_make_directories([DATA_SAVE_DIR, TRAINED_MODEL_DIR,
TENSORBOARD_LOG_DIR, RESULTS_DIR])` creates the artifact folders
(`datasets/`, `trained_models/`, `tensorboard_log/`, `results/`).

### 1.3 Data flow of path B (2026 tutorial, canonical)

```
1_data.py: YahooDownloader.fetch_data()            # (a) get-info, historical DOW 30
  → FeatureEngineer(use_technical_indicator=True, use_vix=True,
                    use_turbulence=True, keep_incomplete_tickers=True)
      .preprocess_data(df_raw)                     # (b)
  → complete date×ticker grid (itertools.product), add_dow_membership()
  → missing data for ACTIVE constituents → raise ValueError (not silently dropped)
  → ffill/bfill per ticker, fillna(0), is_member → int
  → data_split() → train_data.csv (2014-01-06 to 2025-12-31),
                   trade_data.csv (2026-01-01 to 2026-03-20)

2_train.py: StockTradingEnv(df=train, hmax=100, initial_amount=1_000_000,
                            buy/sell_cost_pct=[0.001]*D, reward_scaling=1e-4,
                            member_col="is_member", ...)   # (b)
  → get_sb_env() → DummyVecEnv
  → DRLAgent(env).get_model("a2c"|"ddpg"|"ppo"|"td3"|"sac")
  → train_model(total_timesteps=20000) → .save("trained_models/agent_<name>")
  → stdout logger + CSV + TensorBoard (stable_baselines3.common.logger.configure)

3_Backtest.py: load 5 models (A2C.load(...) etc.)
  → StockTradingEnv(df=trade, turbulence_threshold=70,
                    risk_indicator_col="vix", **env_kwargs)
  → DRLAgent.DRL_prediction(model, environment)
      → (df_account_value, df_actions) per agent
  → baseline 1: equal-weight Dow point-in-time (only active constituents per date)
  → baseline 2: DJIA ^DJI via yfinance, normalized to initial capital 1,000,000
  → comparison table + backtest_result.png chart
```

Key parameters of path B (from `finrl/config.py` +
`examples/FinRL_StockTrading_2026_2_train.py`): initial capital 1,000,000,
`hmax=100`, cost 0.1% per side, `reward_scaling=1e-4`,
`state_space = 1 + 2*stock_dim + (len(INDICATORS)+1)*stock_dim`.

---

## 2) Processing API/function table per category

### 2.1 Feature engineering & data preparation

| # | Function / class | File (path relative to `FinRL/`) | Type | Input → Output | What is computed / processed |
|---|---|---|---|---|---|
| FE-01 | `FeatureEngineer.__init__(use_technical_indicator=True, tech_indicator_list=config.INDICATORS, use_vix=False, use_turbulence=False, user_defined_feature=False, keep_incomplete_tickers=False)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | Indicator list + flags → engineer object | Feature pipeline configuration |
| FE-02 | `FeatureEngineer.preprocess_data(df)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | OHLCV DataFrame → DataFrame with features | Orchestration: `clean_data` → `add_technical_indicator` → `add_vix` → `add_turbulence` → `add_user_defined_feature` → `ffill().bfill()` (or ffill/bfill per ticker if `keep_incomplete_tickers=True`) |
| FE-03 | `FeatureEngineer.clean_data(data, keep_incomplete_tickers=False)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | DataFrame → DataFrame | Sort by `date, tic`; pivot close per ticker; **drop tickers with NaN close** (`dropna(axis=1)`) unless `keep_incomplete_tickers=True` |
| FE-04 | `FeatureEngineer.add_technical_indicator(data)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local (via the `stockstats` library) | DataFrame → DataFrame + indicator columns | Per ticker: `Sdf.retype(df)[indicator]` for each name in `tech_indicator_list`, then merge per (`tic`, `date`). **The indicator formulas belong to `stockstats`, not FinRL** |
| FE-05 | `FeatureEngineer.add_vix(data)` | `finrl/meta/preprocessor/preprocessors.py` | (a)+(b) | DataFrame → DataFrame + `vix` column | Download `^VIX` via `YahooDownloader(...ticker_list=["^VIX"]).fetch_data()`, take the `close` column → rename `vix`, merge per `date` |
| FE-06 | `FeatureEngineer.add_turbulence(data)` / `calculate_turbulence(data)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | DataFrame → DataFrame + `turbulence` column | **Mahalanobis turbulence index**: daily returns → rolling 252-day covariance; `d_t = (r_t − μ)' · pinv(Σ) · (r_t − μ)`; first 252 days = 0; outlier guard (first 2 computed values that are > 0 are forced to 0) |
| FE-07 | `FeatureEngineer.add_user_defined_feature(data)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | DataFrame → DataFrame + `daily_return` column | `daily_return = close.pct_change(1)` per ticker (lag returns 1–4 days exist as comments, not active) |
| FE-08 | `GroupByScaler(by, scaler=MaxAbsScaler, columns=None)` — `fit(X)` / `transform(X)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | DataFrame → normalized DataFrame | sklearn-like scaler that fits **one scaler per group** (e.g. per ticker) — normalization per asset, not global |
| FE-09 | `data_split(df, start, end, target_date_col="date")` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | DataFrame + date range → DataFrame | Filter dates, sort by `date, tic`, `index = date.factorize()[0]` |
| FE-10 | `load_dataset(*, file_name)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | CSV path → DataFrame | `pd.read_csv(file_name)` |
| FE-11 | `convert_to_datetime(time)` | `finrl/meta/preprocessor/preprocessors.py` | (b) local | string `"%Y-%m-%dT%H:%M:%S"` → datetime | Date parsing |
| FE-12 | `DataProcessor.__init__(data_source, tech_indicator=None, vix=None, **kwargs)` | `finrl/meta/data_processor.py` | (b) facade | `data_source` ∈ {`alpaca`, `wrds`, `yahoofinance`, `fxmacrodata`} → processor | **Dispatches only 4 sources** (see §4.1). Anything else → `ValueError("Data source input is NOT supported yet.")` |
| FE-13 | `DataProcessor.download_data(ticker_list, start_date, end_date, time_interval)` | `finrl/meta/data_processor.py` | (a) via processor | tickers + dates → OHLCV DataFrame | Delegates to `processor.download_data()` |
| FE-14 | `DataProcessor.clean_data(df)` | `finrl/meta/data_processor.py` | (b) via processor | DataFrame → DataFrame | Delegates to `processor.clean_data()` |
| FE-15 | `DataProcessor.add_technical_indicator(df, tech_indicator_list)` | `finrl/meta/data_processor.py` | (b) via processor | DataFrame → DataFrame + indicators | Delegates to `processor.add_technical_indicator()` |
| FE-16 | `DataProcessor.add_turbulence(df)` / `add_vix(df)` | `finrl/meta/data_processor.py` | (b) via processor | DataFrame → DataFrame + column | Delegates to processor. **Code note: each is defined 2× (duplicated) in this file — the second definition overrides the first** |
| FE-17 | `DataProcessor.add_vixor(df)` | `finrl/meta/data_processor.py` | (b) broken | DataFrame → (should be) DataFrame | Delegates to `processor.add_vixor()` — **this method does not exist in `YahooFinanceProcessor` or `AlpacaProcessor` as read**; status in WRDS/FXMacroData not verified. Do not use without checking |
| FE-18 | `DataProcessor.df_to_array(df, if_vix)` | `finrl/meta/data_processor.py` | (b) local | DataFrame → `(price_array, tech_array, turbulence_array)` | Delegates to processor, then **NaN → 0 and Inf → 0** on `tech_array` |
| FE-19 | `YahooFinanceProcessor.clean_data(df)` | `finrl/meta/data_processors/processor_yahoofinance.py` | (b) local | Downloaded DataFrame → DataFrame | Builds a full time grid from the NYSE calendar (`get_trading_days`, 1d or 1m × 390 minutes/day); fills NaN with the previous close, volume 0; first-row NaN filled with the first valid close; all-NaN → 0 |
| FE-20 | `YahooFinanceProcessor.add_technical_indicator(data, tech_indicator_list)` | `finrl/meta/data_processors/processor_yahoofinance.py` | (b) local (stockstats) | DataFrame (`timestamp` column) → DataFrame + indicators | Same as FE-04, but with merge keys (`tic`, `timestamp`) |
| FE-21 | `YahooFinanceProcessor.add_vix(data)` | `finrl/meta/data_processors/processor_yahoofinance.py` | (a)+(b) | DataFrame → DataFrame + `VIXY` column | **Not ^VIX**: downloads + cleans ticker `VIXY` (VIX-proxy ETF), merges the `close` column → `VIXY` per `timestamp`. **Different from FE-05 (^VIX)** — see §4.3 |
| FE-22 | `YahooFinanceProcessor.calculate_turbulence(data, time_period=252)` / `add_turbulence(data, time_period=252)` | `finrl/meta/data_processors/processor_yahoofinance.py` | (b) local | DataFrame → DataFrame + `turbulence` | Same formula as FE-06, based on the `timestamp` column (not `date`) |
| FE-23 | `YahooFinanceProcessor.df_to_array(df, tech_indicator_list, if_vix)` | `finrl/meta/data_processors/processor_yahoofinance.py` | (b) local | DataFrame → `(price_array, tech_array, turbulence_array)` | Aligns dates across tickers (unstack/stack + ffill/bfill); `price_array` = close; `tech_array` = indicators; `turbulence_array` = the `VIXY` column if `if_vix=True`, **the `turbulence` column if `if_vix=False`** |
| FE-24 | `YahooFinanceProcessor.fetch_latest_data(ticker_list, time_interval, tech_indicator_list, limit=100)` | `finrl/meta/data_processors/processor_yahoofinance.py` | (a)+(b) | tickers → `(latest_price, latest_tech, latest_turb)` | Downloads the latest minutes via `yfinance` (`yf.download`, `limit+1` minute window), cleans as in FE-19, adds indicators, `VIXY=0`, `turbulence` from `yf.download("VIXY", ...)` |
| FE-25 | `YahooFinanceProcessor.convert_interval(time_interval)` | `finrl/meta/data_processors/processor_yahoofinance.py` | (b) local | `"1D"/"1Min"/...` → `"1d"/"1m"/...` | Normalizes interval codes to yfinance format (`1m…3mo`) |
| FE-26 | `YahooFinanceProcessor.get_trading_days(start, end)` | `finrl/meta/data_processors/processor_yahoofinance.py` | (b) local | dates → list of exchange dates | NYSE calendar via `pandas_market_calendars` (`nyse.date_range_htf("1D", ...)`) |
| FE-27 | `AlpacaProcessor.clean_data(df)` + `clean_individual_ticker(args)` (static) | `finrl/meta/data_processors/processor_alpaca.py` | (b) local | DataFrame → DataFrame | Filters to only timestamps held by all tickers; minute grid 09:30–15:59 (390 minutes/day NYSE); NaN → previous close, volume 0 |
| FE-28 | `AlpacaProcessor.add_technical_indicator(df, tech_indicator_list=[macd, boll_ub, boll_lb, rsi_30, dx_30, close_30_sma, close_60_sma])` | `finrl/meta/data_processors/processor_alpaca.py` | (b) local (stockstats) | DataFrame → DataFrame + indicators | Like FE-20, with handling for tz-aware → naive → restore timestamp dtype |
| FE-29 | `AlpacaProcessor.add_vix(data)` (+ `download_and_clean_data()`) | `finrl/meta/data_processors/processor_alpaca.py` | (a)+(b) | DataFrame → DataFrame + `VIXY` column | Downloads `VIXY` via `download_data` + `clean_data` (in a `ThreadPoolExecutor`), merges per `date`/`timestamp`. Same as FE-21: **VIXY proxy, not ^VIX** |
| FE-30 | `AlpacaProcessor.calculate_turbulence(data, time_period=252)` / `add_turbulence(data, time_period=252)` | `finrl/meta/data_processors/processor_alpaca.py` | (b) local | DataFrame → DataFrame + `turbulence` | Same formula as FE-06/FE-22 |
| FE-31 | `AlpacaProcessor.df_to_array(df, tech_indicator_list, if_vix)` | `finrl/meta/data_processors/processor_alpaca.py` | (b) local | DataFrame → `(price_array, tech_array, turbulence_array)` | `price_array` = close per ticker (hstack); `tech_array` = indicators; `turbulence_array` = `VIXY` if `if_vix`, `turbulence` if not |
| FE-32 | `AlpacaProcessor.fetch_latest_data(ticker_list, time_interval, tech_indicator_list, limit=100)` | `finrl/meta/data_processors/processor_alpaca.py` | (a)+(b) | tickers → latest minute data | `StockBarsRequest(symbol, TimeFrame.Minute, limit=100)` via the Alpaca Data API; used by `get_state()` during paper trading |
| FE-33 | `AlpacaProcessor.get_trading_days(start, end)` | `finrl/meta/data_processors/processor_alpaca.py` | (b) local | dates → list of exchange dates | NYSE calendar via `pandas_market_calendars` |
| FE-34 | `get_dow_constituents(date)` / `add_dow_membership(data)` | `finrl/meta/preprocessor/dow.py` | (b) local | date / DataFrame → tuple of 30 tickers / DataFrame + `is_member` column | Point-in-time DJIA constituent history 2014-01-01 to 2026-03-20 (11 change events, e.g. AAPL replacing T on 2015-03-19; NVDA replacing INTC on 2024-11-08); dates outside the range → `ValueError`; `DOW_30_HISTORICAL_UNIVERSE` = union of all tickers that were ever constituents |
| FE-35 | `calc_train_trade_data(...)` / `calc_train_trade_starts_ends_if_rolling(...)` | `finrl/meta/data_processors/func.py` | (b) local | dates + window lengths → train/trade ranges | Rolling-window scheduling helpers (used by `stock_trading_rolling_window.py`); plus date utils `date2str`/`str2date`/`calc_dates` and CSV file utils `calc_stockname_from_filename`/`calc_all_filenames`/`calc_stocknames` |

**Technical indicators computed** — default list in `finrl/config.py::INDICATORS`
(computed by `stockstats`; FinRL only selects the column names):

| Column (stockstats) | Standard meaning | Notes |
|---|---|---|
| `macd` | MACD — difference of fast vs slow EMA plus signal line | `stockstats` convention (EMA 12/26/9) |
| `boll_ub` / `boll_lb` | Upper / lower Bollinger Band (SMA ± multiple of standard deviation) | Band pair; `boll` (middle) is not in the default list |
| `rsi_30` | RSI period 30 | Wilder RSI |
| `cci_30` | Commodity Channel Index period 30 | |
| `dx_30` | Directional Movement Index period 30 (ADX component) | |
| `close_30_sma` | 30-day SMA of close | |
| `close_60_sma` | 60-day SMA of close | |

Note: `finrl/config.py` also records the same `INDICATORS` in the README;
users can add their own indicators via `tech_indicator_list` /
`user_defined_feature` (FE-07). There are no fundamental, sentiment,
or order-book indicators on this path.

### 2.2 Environment / Gym (trading simulator)

| # | Function / class | File | Type | Input → Output | What is computed / processed |
|---|---|---|---|---|---|
| ENV-01 | `StockTradingEnv.__init__(df, stock_dim, hmax, initial_amount, num_stock_shares, buy_cost_pct, sell_cost_pct, reward_scaling, state_space, action_space, tech_indicator_list, turbulence_threshold=None, risk_indicator_col="turbulence", member_col=None, make_plots=False, print_verbosity=10, day=0, initial=True, previous_state=[], model_name="", mode="", iteration="")` | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | DataFrame with features → Gymnasium env | **Main env of path B.** Observation `Box(-inf, inf, (state_space,))`, action `Box(-1, 1, (stock_dim,))`. State = `[cash] + close[D] + shares_held[D] + indicators[len(INDICATORS)×D] + is_member mask[D]`; `state_space = 1 + 2D + (len(INDICATORS)+1)D` |
| ENV-02 | `StockTradingEnv.step(actions)` | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | action → `(state, reward, terminal, False, {})` | **Core of the simulation.** Action × `hmax`, rounded to int; **sell first (argsort), then buy**; actions on non-members (`is_member=False`) forced to 0; if `turbulence ≥ threshold` → **liquidate all positions & forbid buying**; non-member shares still held are **liquidated at the first close after leaving the index**; buy/sell costs deducted from cash; `reward = (ending_total_assets − starting_total_assets) × reward_scaling`; stores `asset_memory`, `rewards_memory`, `actions_memory`, `date_memory`, `state_memory` |
| ENV-03 | `StockTradingEnv.reset(seed=None, options=None)` | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | — → `(state, {})` | Resets day to 0; if `initial=False` continues from `previous_state` (used by ensemble/rolling); `episode += 1` |
| ENV-04 | `StockTradingEnv._sell_stock(index, action)` / `_buy_stock(index, action)` | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | index + action → number of shares sold/bought | Per-asset sell/buy execution: checks price > 0, checks holdings/cash (buy accounts for cost: `cash // (price×(1+buy_cost))`), accumulates `cost` & `trades`; during high turbulence `_sell_stock` sells the **entire** position |
| ENV-05 | `StockTradingEnv._initiate_state()` / `_update_state()` / `_stock_values(column)` / `_membership_state()` / `_get_date()` | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | — → state vector | Builds the state; `_stock_values` hides (zeroes) the value of non-member assets; `_membership_state` = `is_member` mask as an observation feature |
| ENV-06 | `StockTradingEnv.save_asset_memory()` / `save_action_memory()` / `save_state_memory()` | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | — → DataFrame | `account_value` (date + account value), `actions` (per ticker per date), `states` (state per step). **Note: `save_state_memory` uses hard-coded column names `Bitcoin_price/Gold_price/...` — copy-paste residue, do not use raw** |
| ENV-07 | `StockTradingEnv.get_sb_env()` | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | — → `(DummyVecEnv, obs)` | Wraps the env into an SB3 `DummyVecEnv` |
| ENV-08 | `StockTradingEnv.step()` — terminal branch | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | terminal=True → `(state, reward, True, False, {})` | Computes episode Sharpe (`√252 × mean/std daily_return` from `asset_memory`), prints a summary (begin/end asset, total reward/cost/trades, Sharpe); if `model_name`+`mode` are set, saves CSVs `results/actions_{mode}_{model}_{iter}.csv`, `account_value_...csv`, `account_rewards_...csv` + PNG chart |
| ENV-09 | `StockTradingEnv.__init__(config, initial_account=1e6, gamma=0.99, turbulence_thresh=99, min_stock_rate=0.1, max_stock=1e2, initial_capital=1e6, buy_cost_pct=1e-3, sell_cost_pct=1e-3, reward_scaling=2**-11, initial_stocks=None)` | `finrl/meta/env_stock_trading/env_stocktrading_np.py` | (b) local | `config={price_array, tech_array, turbulence_array, if_train}` → env | **Main env of path A (NumPy array).** `state_dim = 1 + 2 + 3*stock_dim + tech_ary.shape[1]`; action `Box(-1, 1, (stock_dim,))`; observation `Box(-3000, 3000, (state_dim,))`; `tech × 2^-7`, turbulence sigmoided × `2^-5`, `turbulence_bool` |
| ENV-10 | `StockTradingEnv.step(actions)` (NP variant) | `finrl/meta/env_stock_trading/env_stocktrading_np.py` | (b) local | action → `(state, reward, done, False, {})` | Actions < `min_stock_rate×max_stock` (10%) are ignored; cooldown `stocks_cool_down` (+1 per day, reset on trade); if `turbulence_bool=1` → sell all; `reward = Δtotal_assets × reward_scaling`; `gamma_reward` accumulated (`× gamma 0.99`); **on the last step `reward = gamma_reward`** (cumulative discounted return, not the daily reward) |
| ENV-11 | `StockTradingEnv.reset()` / `get_state(price)` / `sigmoid_sign(ary, thresh)` (NP variant) | `finrl/meta/env_stock_trading/env_stocktrading_np.py` | (b) local | — → state | **Train: randomization** — initial shares `randint(0, 64)`, initial cash `initial_capital × uniform(0.95, 1.05)`; test: shares 0, full cash. State = `[cash×2^-12, turbulence, turbulence_bool, price×2^-6, shares×2^-6, cooldown, tech]`; turbulence sigmoid `1/(1+exp(-x·e)) − 0.5` |
| ENV-12 | `StockTradingEnvCashpenalty.__init__(df, buy_cost_pct=3e-3, sell_cost_pct=3e-3, hmax=10, discrete_actions=False, shares_increment=1, turbulence_threshold=None, initial_amount=1e6, daily_information_cols=[open, close, high, low, volume], cash_penalty_proportion=0.1, random_start=True, patient=False, ...)` | `finrl/meta/env_stock_trading/env_stocktrading_cashpenalty.py` | (b) local | DataFrame → env `gym.Env` (old gym) | **Cash-penalty variant.** Reward `r_i = (cash+assets − initial_cash − max(0, (cash+assets)×cash_penalty_proportion − cash)) / days_elapsed` — the agent is penalized if the cash reserve falls below a proportion of portfolio value; discrete-action option (`discrete_actions`, multiples of `shares_increment`) and `random_start` |
| ENV-13 | `StockTradingEnvStopLoss.__init__(df, ..., stoploss_penalty=0.9, profit_loss_ratio=2, cash_penalty_proportion=0.1, ...)` | `finrl/meta/env_stock_trading/env_stocktrading_stoploss.py` | (b) local | DataFrame → env `gym.Env` (old gym) | **Stop-loss + cash-penalty + low-profit-penalty variant.** Reward `r_i = (cash+assets + additional_reward − total_penalty − initial_cash)/initial_cash/days`; `total_penalty = cash_penalty + stop_loss_penalty + low_profit_penalty`; stop-loss: **forced sale if price < 0.9 × average buy price**; `profit_loss_ratio=2` (profit target 2× loss tolerance); extra reward for profitable sales |
| ENV-14 | `StockPortfolioEnv.__init__(df, stock_dim, hmax, initial_amount, transaction_cost_pct, reward_scaling, state_space, action_space, tech_indicator_list, turbulence_threshold=None, lookback=252, day=0)` | `finrl/meta/env_portfolio_allocation/env_portfolio.py` | (b) local | DataFrame (+ `cov_list` column) → env | **Portfolio allocation env.** Action = **portfolio weights** `Box(0, 1, (stock_dim,))` (not share counts); state = **covariance matrix** (252-day lookback) + technical indicators; `asset_memory` = portfolio value per step |
| ENV-15 | `PortfolioOptimizationEnv.__init__(df, initial_amount, order_df=True, return_last_action=False, normalize_df="by_previous_time", reward_scaling=1, comission_fee_model="trf", comission_fee_pct=0, features=[close, high, low], valuation_feature="close", time_window=1, ...)` | `finrl/meta/env_portfolio_optimization/env_portfolio_optimization.py` | (b) local | DataFrame (`date`, `tic` columns) → env `gym.Env` | **Time-window portfolio optimization env.** Action = `n+1` weights (n stocks + cash); observation 3D tensor `(features, n, time_window)` or Dict `{state, last_action}` if `return_last_action=True`; normalization `by_previous_time`; **requires `quantstats`** (for plots & metrics; failed import → `ModuleNotFoundError` with an install message) |
| ENV-16 | `CryptoEnv.__init__(config, lookback=1, initial_capital=1e6, buy_cost_pct=1e-3, sell_cost_pct=1e-3, gamma=0.99)` + `step(actions)` / `reset()` / `get_state()` | `finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py` | (b) local | `config={price_array, tech_array}` → custom env (**not Gym**) | **Multi-crypto env.** `state_dim = 1 + (price+tech) × lookback`; actions normalized per asset (`_generate_action_normalizer`); `reward = Δtotal_assets × 2^-16`; `gamma_return` accumulated; at episode end `reward = gamma_return`, `episode_return = total_assets/initial_cash` |
| ENV-17 | `StockEnvNAS100.__init__(cwd="./data/nas100", price_ary=None, tech_ary=None, turbulence_ary=None, gamma=0.999, turbulence_thresh=30, min_stock_rate=0.1, max_stock=1e2, initial_capital=1e6, buy_cost_pct=1e-3, sell_cost_pct=1e-3, data_gap=4, reward_scaling=2**-11, ...)` | `finrl/meta/env_stock_trading/env_nas100_wrds.py` | (b) local | WRDS arrays / `cwd` → env | Nasdaq-100 env from WRDS data; **hard-coded data slices** (`beg_i=0, mid_i=211210, end_i=422420`, trade `422420:528026`, `data_gap=4` — downsample every 4 rows); `gamma=0.999`, `turbulence_thresh=30`; only sensible with exactly the same WRDS dataset |
| ENV-18 | `env_btc_ccxt.py` (BTC env via CCXT) | `finrl/meta/env_cryptocurrency_trading/env_btc_ccxt.py` | (b) local | CCXT data → env | BTC env via CCXT (only its existence is noted; not dissected in detail because it is outside the MyStockApp stocks/ETF scope) |

**State / action / reward definition — main env of path B (`env_stocktrading.py`)**

| Component | Definition |
|---|---|
| **State** (observation) | `[cash] + [close per stock] + [shares held per stock] + [each technical indicator value per stock] + [is_member mask per stock]` — dimension `1 + 2D + (len(INDICATORS)+1)D`, D = number of stocks |
| **Action** | `Box(low=-1, high=1, shape=(D,))`, multiplied by `hmax` (100) then rounded to int. Negative = sell, positive = buy, 0 = hold. Sells are executed first, then buys |
| **Reward** | `Δ total portfolio value (cash + shares×price) × reward_scaling` (1e-4 in the tutorial). Not Sharpe, not log return — purely the change in asset value |
| **Cost** | `buy_cost_pct` / `sell_cost_pct` per asset (0.1% per side in the tutorial); accumulated in `cost`, trade count in `trades` |
| **Risk gate** | `turbulence_threshold` (70 with `risk_indicator_col="vix"` in the 2026 backtest): if exceeded → liquidate all + forbid buying. `member_col="is_member"`: actions on non-member stocks forced to 0, holdings liquidated on leaving the index |
| **Terminal** | Last day of data; at terminal: compute & print episode Sharpe, save CSV/PNG if `model_name`+`mode` are set |

### 2.3 DRL agents — train / predict

| # | Function / class | File | Type | Input → Output | What is computed / processed |
|---|---|---|---|---|---|
| DRL-01 | `MODELS = {"a2c": A2C, "ddpg": DDPG, "td3": TD3, "sac": SAC, "ppo": PPO, "tqc": TQC, "crossq": CrossQ}`; `MODEL_KWARGS = {name: config.<NAME>_PARAMS}`; `NOISE = {"normal": NormalActionNoise, "ornstein_uhlenbeck": OrnsteinUhlenbeckActionNoise}` | `finrl/agents/stablebaselines3/models.py` | (b) local | model name → SB3/sb3-contrib class + default hyperparameters | **7 ready-to-use SB3 models.** TQC = SAC + truncated quantile critics (controls overestimation); CrossQ = SAC without a target network, using BatchNorm. Defaults from `finrl/config.py`: `A2C_PARAMS {n_steps 5, ent_coef 0.01, lr 0.0007}`, `PPO_PARAMS {n_steps 2048, ent_coef 0.01, lr 0.00025, batch_size 64}`, `DDPG_PARAMS {batch_size 128, buffer 50000, lr 0.001}`, `TD3_PARAMS {batch_size 100, buffer 1000000, lr 0.001}`, `SAC_PARAMS {batch_size 64, buffer 100000, lr 0.0001, learning_starts 100, ent_coef auto_0.1}`, `TQC_PARAMS` (+`top_quantiles_to_drop_per_net 2`), `CROSSQ_PARAMS {batch_size 256, buffer 1000000, lr 0.001, ent_coef auto}` |
| DRL-02 | `DRLAgent.__init__(env)` | `finrl/agents/stablebaselines3/models.py` | (b) local | SB3 env → agent | SB3 wrapper |
| DRL-03 | `DRLAgent.get_model(model_name, policy="MlpPolicy", policy_kwargs=None, model_kwargs=None, verbose=1, seed=None, tensorboard_log=None)` | `finrl/agents/stablebaselines3/models.py` | (b) local | model name → instantiated SB3 model | Takes `MODEL_KWARGS[model_name]` if `model_kwargs=None`; attaches `action_noise` (Normal/OU, sigma 0.1) if present in kwargs; a name outside `MODELS` → `ValueError` |
| DRL-04 | `DRLAgent.train_model(model, tb_log_name, total_timesteps=5000, callbacks=None)` (static) | `finrl/agents/stablebaselines3/models.py` | (b) local | model + timesteps → trained model | `model.learn(total_timesteps, tb_log_name, callback=TensorboardCallback [+ other callbacks])`; returns the model |
| DRL-05 | `DRLAgent.DRL_prediction(model, environment, deterministic=True)` (static) | `finrl/agents/stablebaselines3/models.py` | (b) local | model + DataFrame env → `(df_account_value, df_actions)` | Loops over all days: `model.predict(obs)` → `env.step(action)`; on the last step takes `save_asset_memory()` + `save_action_memory()` via `test_env.env_method(...)`. **This is the prediction/backtest of path B** |
| DRL-06 | `DRLAgent.DRL_prediction_load_from_file(model_name, environment, cwd, deterministic=True)` (static) | `finrl/agents/stablebaselines3/models.py` | (b) local | model name + file path + env → `episode_total_assets` (list) | `MODELS[model_name].load(cwd)` then runs an episode, computing `total_asset = amount + (price_ary[day] × stocks).sum()` per step. **Mismatch: accesses NP env attributes (`amount`, `price_ary`, `stocks`, `initial_total_asset`) — incompatible with the DataFrame `StockTradingEnv` used by `test.py` on the SB3 path** (see §4.4) |
| DRL-07 | `TensorboardCallback._on_step()` / `_on_rollout_end()` | `finrl/agents/stablebaselines3/models.py` | (b) local | training locals → TensorBoard log | Records `train/reward` per step; at rollout end records `train/reward_min/mean/max` (specifically for on-policy models that have a `rollout_buffer`) |
| DRL-08 | `DRLEnsembleAgent.get_model(model_name, env, ...)` / `train_model(model, model_name, tb_log_name, iter_num, total_timesteps=5000, callbacks=None)` (static) | `finrl/agents/stablebaselines3/models.py` | (b) local | like DRL-03/DRL-04 + `iter_num` → model | Same as plain SB3, except `train_model` **saves the model** to `trained_models/<MODEL>_<timesteps//1000>k_<iter_num>`; TensorBoard log per model |
| DRL-09 | `DRLEnsembleAgent.get_validation_sharpe(iteration, model_name)` (static) | `finrl/agents/stablebaselines3/models.py` | (b) local | iteration + model name → Sharpe (float) | Reads `results/account_value_validation_{model}_{iter}.csv`; Sharpe = `√4 × mean(daily_return)/std(daily_return)` (quarterly annualization, **not √252**); if variance is 0: `inf` if mean > 0, else `0.0` |
| DRL-10 | `DRLEnsembleAgent.DRL_validation(model, test_data, test_env, test_obs)` | `finrl/agents/stablebaselines3/models.py` | (b) local | model + validation data → (runs env, no return) | Runs the model in the validation env for the number of unique days; results are saved as CSV via the env (`mode="validation"`) |
| DRL-11 | `DRLEnsembleAgent.DRL_prediction(model, name, last_state, iter_num, turbulence_threshold, initial)` | `finrl/agents/stablebaselines3/models.py` | (b) local | model + last state → `last_state` | Builds a trade env for the rebalance window, runs the model, saves `results/last_state_{name}_{i}.csv`; returns the last state for the next window (state carried across windows) |
| DRL-12 | `DRLEnsembleAgent.run_ensemble_strategy(A2C_model_kwargs, PPO_model_kwargs, DDPG_model_kwargs, SAC_model_kwargs, TD3_model_kwargs, timesteps_dict)` | `finrl/agents/stablebaselines3/models.py` | (c) pipeline | df + periods + windows → `df_summary` (DataFrame) | **ICAIF 2020 ensemble strategy.** Per rebalance window: train all 5 models (A2C/DDPG/PPO/SAC/TD3) on the train window → validate each model → **pick the model with the highest validation Sharpe** → trade with the selected model while carrying `last_state`; turbulence threshold from the 90%/99% quantiles of in-sample turbulence. Output: table `Iter, Val Start, Val End, Model Used, A2C/PPO/DDPG/SAC/TD3 Sharpe` |
| DRL-13 | `DRLAgent.__init__(env, price_array, tech_array, turbulence_array)` | `finrl/agents/elegantrl/models.py` | (b) local | NP env + arrays → agent | ElegantRL agent; computes `state_dim = 1 + 2 + 3*stock_dim + tech_array.shape[1]`, `action_dim = stock_dim` |
| DRL-14 | `DRLAgent.get_model(model_name, model_kwargs)` (ElegantRL) | `finrl/agents/elegantrl/models.py` | (b) local | model name → ElegantRL `Config` | `MODELS = {ddpg: AgentDDPG, td3: AgentTD3, sac: AgentSAC, ppo: AgentPPO, a2c: AgentA2C}`; `OFF_POLICY = [ddpg, td3, sac]`; sets `net_dims=(128, 64)`, `gamma` (default 0.985), `horizon_len=max_step`, `repeat_times=16`, `learning_rate`, `eval_times`, `eval_per_step=2e4`, `break_step=2e5` (then overwritten by `total_timesteps` at train time) |
| DRL-15 | `DRLAgent.train_model(model, cwd, total_timesteps=5000)` (ElegantRL) | `finrl/agents/elegantrl/models.py` | (b) local | Config → (training, artifacts in `cwd`) | Sets `model.cwd`, `model.break_step=total_timesteps`, calls ElegantRL's `train_agent(model)` |
| DRL-16 | `DRLAgent.DRL_prediction(model_name, cwd, net_dimension, environment, env_args)` (ElegantRL, static) | `finrl/agents/elegantrl/models.py` | (b) local | model name + `cwd` → `episode_total_assets` | Loads `actor.pth` via `torch.load(..., weights_only=False)` (the whole actor module, not a state_dict); loops `act(state)` → `env.step(action)`; computes `total_asset` per step |
| DRL-17 | `DRLAgent.__init__(env, price_array, tech_array, turbulence_array)` | `finrl/agents/rllib/models.py` | (b) local | NP env + arrays → agent | Ray RLlib agent |
| DRL-18 | `DRLAgent.get_model(model_name)` (RLlib) | `finrl/agents/rllib/models.py` | (b) local | model name → `(model, model_config)` | `MODELS = {a2c, ddpg, td3, sac, ppo}` (RLlib algorithms); takes the built-in RLlib `*_DEFAULT_CONFIG`, fills in `env`, `log_level="WARN"`, `env_config={price/tech/turbulence_array, if_train: True}` |
| DRL-19 | `DRLAgent.train_model(model, model_name, model_config, total_episodes=100, init_ray=True)` (RLlib) | `finrl/agents/rllib/models.py` | (b) local | trainer + episodes → trainer | `ray.init()`, creates a `*Trainer` (PPO/A2C/DDPG/TD3/SAC), loops `trainer.train()` for `total_episodes`, `ray.shutdown()`, saves to `./test_<model>` |
| DRL-20 | `DRLAgent.DRL_prediction(model_name, env, price_array, tech_array, turbulence_array, agent_path=...)` (RLlib, static) | `finrl/agents/rllib/models.py` | (b) local | checkpoint → `episode_total_assets` | Creates a trainer, `trainer.restore(agent_path)`, loops `trainer.compute_single_action(state)` → `env.step(action)`; `ray.shutdown()` |
| DRL-21 | `DRLlibv2` (class) | `finrl/agents/rllib/drllibv2.py` | (b) local | trainable + env + params → Ray Tune run | **Ray Tune** wrapper for training + hyperparameter search (trainable, search algorithm, scheduler, `RunConfig`/`TuneConfig`/`CheckpointConfig`, `num_workers`, `num_gpus/cpus`); requires `ray > 2.0.0` (assert in the file) |
| DRL-22 | `FastTD3.__init__(vector_env, actor_net_arch=(512,256,128), critic_net_arch=(1024,512,256), ...)` + `.learn()` / `.predict()` / `.save()` / `.load()` | `finrl/agents/fasttd3/agent.py` (+ `buffer.py::GPUReplayBuffer`, `networks.py::Actor`, `DistributionalCritic`, `project_distribution`, `q_values`) | (b) local | VectorEnv → agent | **From-scratch TD3 + C51 distributional critic + CDQ**, GPU replay buffer, parallel (vectorized) envs; surface API like SB3 (`.learn/.predict/.save/.load`, SB3 callbacks). Port of the Seo et al. 2025 recipe (FastTD3). **Not connected to `train.py`/`test.py`/`main.py`** (see §4.5) |
| DRL-23 | `DRLAgent.get_model(model_name, device="cpu", model_kwargs=None, policy_kwargs=None)` (portfolio optimization) | `finrl/agents/portfolio_optimization/models.py` | (b) local | model name → model | `MODELS = {"pg": PolicyGradient}`; attaches `device` to the model & policy kwargs |
| DRL-24 | `PolicyGradient.__init__(env, policy=EIIE, policy_kwargs=None, validation_env=None, batch_size=100, lr=1e-3, action_noise=0, optimizer=AdamW, device="cpu")` + `.train(episodes)` | `finrl/agents/portfolio_optimization/algorithms.py` (+ `architectures.py::EIIE`, `utils.py::PVM`, `ReplayBuffer`, `RLDataset`, `apply_portfolio_noise`) | (b) local | portfolio optimization env → trained policy | **Policy Gradient for portfolio allocation**, default EIIE architecture; `DRLAgent.train_model(model, episodes=100)` calls `model.train(episodes)` |
| DRL-25 | `DRLAgent.DRL_validation(model, test_env, policy=None, online_training_period=10, learning_rate=None, optimizer=None)` (portfolio optimization, static) | `finrl/agents/portfolio_optimization/models.py` | (b) local | model + test env → (evaluation + online learning) | **Online learning during testing**: policy parameters are updated periodically every `online_training_period`; set `learning_rate=0` to disable |
| DRL-26 | `sample_ppo_params(trial)` / `sample_trpo_params(trial)` / other samplers | `finrl/agents/stablebaselines3/hyperparams_opt.py` | (b) local | `optuna.Trial` → hyperparameter dict | Optuna samplers: PPO (`batch_size`, `n_steps`, `gamma`, `learning_rate` log-uniform 1e-5–1, `ent_coef`, `clip_range`, `n_epochs`, `gae_lambda`, `max_grad_norm`, `vf_coef`, `net_arch` small/medium, `activation_fn` tanh/relu) and TRPO etc.; uses `utils.linear_schedule` |
| DRL-27 | `TuneSB3Optuna` (+ `LoggingCallback(threshold, trial_number, patience)`) | `finrl/agents/stablebaselines3/tune_sb3.py` | (b) local | train/trade env + model name + `n_trials` → best hyperparameters | **SB3 tuning with Optuna** (TPE sampler + Hyperband pruner, per the class docstring); `LoggingCallback` stops the study if the best Sharpe stagnates (difference < threshold for `patience` trials after `trial_number`) |

### 2.4 Backtest & evaluation

| # | Function | File | Type | Input → Output | What is computed / processed |
|---|---|---|---|---|---|
| BT-01 | `get_daily_return(df, value_col_name="account_value")` | `finrl/plot.py` | (b) local | DataFrame of account values → `pd.Series` of daily returns | `pct_change(1)`; date index `tz_localize("UTC")` (a pyfolio requirement) |
| BT-02 | `backtest_stats(account_value, value_col_name="account_value")` | `finrl/plot.py` | (b) local | DataFrame of account values → `perf_stats` (Series) | **`pyfolio.timeseries.perf_stats(returns, positions=None, transactions=None, turnover_denom="AGB")`** — standard pyfolio metrics: annual return, cumulative returns, annual volatility, **Sharpe, Sortino, Calmar**, stability, **max drawdown**, Omega ratio, skew, kurtosis, tail ratio, **daily VaR**. Results are also `print`ed |
| BT-03 | `backtest_plot(account_value, baseline_start, baseline_end, baseline_ticker="^DJI", value_col_name="account_value")` | `finrl/plot.py` | (b) local | DataFrame of account values → (pyfolio tear sheet, displayed) | `pyfolio.create_full_tear_sheet(returns=strategy, benchmark_rets=baseline)`; baseline taken from `get_baseline()` (Yahoo `^DJI`), merged per date + ffill/bfill |
| BT-04 | `get_baseline(ticker, start, end)` | `finrl/plot.py` | (a) get-info | ticker + dates → DataFrame | `YahooDownloader(...).fetch_data()` |
| BT-05 | `convert_daily_return_to_pyfolio_ts(df)` | `finrl/plot.py` | (b) local | DataFrame → `pd.Series` of returns (UTC index) | Converts daily returns to pyfolio time-series format |
| BT-06 | `trx_plot(df_trade, df_actions, ticker_list)` | `finrl/plot.py` | (b) local | trade data + actions → (matplotlib chart, displayed) | Plots price per ticker with **buy (`^`, magenta)** and **sell (`v`, black)** markers from transaction signs |
| BT-07 | `plot_result(result, column_as_x, savefig_filename="fig/result.png", ...)` / `plot_result_from_csv(csv_file, ...)` | `finrl/plot.py` | (b) local | Results DataFrame (columns = strategies) → PNG + displayed | Multi-strategy line plot vs x-column (date); detects x-axis label overlap (`get_if_overlap`) |
| BT-08 | `plot_return(result, column_as_x, if_need_calc_return, ...)` / `plot_return_from_csv(...)` | `finrl/plot.py` | (b) local | DataFrame + flag → PNG + displayed (+ prints `final return` per strategy) | Filters date range, converts dates to `MM/DD/YYYY` format (`transfer_date`), normalizes each strategy to return (`value/initial_value − 1`) if requested, then `plot_result()` |
| BT-09 | Backtest of 5 agents + 2 baselines (script, not a function) | `examples/FinRL_StockTrading_2026_3_Backtest.py` | (c) pipeline | `trade_data.csv` + 5 models → table + `backtest_result.png` | Per agent: `DRLAgent.DRL_prediction()`; baseline 1 = **equal-weight Dow point-in-time** (`pct_change` of price only while `is_member`, averaged across members, `cumprod × 1,000,000`); baseline 2 = **DJIA `^DJI`** via `yfinance`, normalized to 1,000,000 |
| BT-10 | `stock_trading_rolling_window(train_start_date, train_end_date, trade_start_date, trade_end_date, rolling_window_length, if_store_actions=True, if_store_result=True, if_using_a2c/ddpg/ppo/sac/td3=True)` | `finrl/applications/stock_trading/stock_trading_rolling_window.py` | (c) pipeline | dates + window length → (training + backtest per window) | **Rolling-window training**: downloads DOW 30 → `FeatureEngineer` → train/trade windows computed by `calc_train_trade_data` / `calc_train_trade_starts_ends_if_rolling` (`finrl/meta/data_processors/func.py`) → trains 5 SB3 agents per window → evaluates with `backtest_stats`, `get_baseline`, `plot_return` |
| BT-11 | Episode Sharpe in the env (terminal branch of `step()`) | `finrl/meta/env_stock_trading/env_stocktrading.py` | (b) local | `asset_memory` → Sharpe (printed) | `√252 × mean(daily_return)/std(daily_return)` from episode account values; also prints begin/end asset, total reward/cost/trades |
| BT-12 | `get_validation_sharpe(...)` (used by the ensemble) | `finrl/agents/stablebaselines3/models.py` | (b) local | Validation CSV → Sharpe | See DRL-09: `√4 × mean/std` (quarterly) — **different from BT-11 (√252)** |

**Backtest metrics available (summary):** via `backtest_stats` (pyfolio):
total/annual return, cumulative return, annual volatility, Sharpe, Sortino,
Calmar, stability, max drawdown, Omega, skew, kurtosis, tail ratio, daily VaR
— plus daily returns (`get_daily_return`), account value per date
(`save_asset_memory`), actions per date (`save_action_memory`), and a tear
sheet chart vs `^DJI` (`backtest_plot`). **Not available:** automatic walk-forward,
Deflated Sharpe, separate cost metrics, or turnover analysis (other than
`turnover_denom="AGB"` in pyfolio).

### 2.5 Paper trading (Alpaca)

| # | Function / class | File | Type | Input → Output | What is computed / processed |
|---|---|---|---|---|---|
| PT-01 | `PaperTradingAlpaca.__init__(ticker_list, time_interval, drl_lib, agent, cwd, net_dim, state_dim, action_dim, API_KEY, API_SECRET, API_BASE_URL, tech_indicator_list, turbulence_thresh=30, max_stock=1e2, latency=None)` | `finrl/meta/paper_trading/alpaca.py` | (a)+(b) | Alpaca credentials + model → paper trading object | **Only the `"ppo"` agent is supported** (anything else → `ValueError`); loads the model per `drl_lib`: ElegantRL → `AgentPPO` + `actor.pth`; RLlib → `PPOTrainer.restore(cwd)`; SB3 → `PPO.load(cwd)`; connects `tradeapi.REST(API_KEY, API_SECRET, API_BASE_URL, "v2")`; intervals `1s/5s/1Min/5Min/15Min` → seconds |
| PT-02 | `PaperTradingAlpaca.run()` | `finrl/meta/paper_trading/alpaca.py` | (a)+(b) | — → (never-ending loop) | Cancels all open orders; `awaitMarketOpen()`; loops forever: if `timeToClose < 2 minutes` → **closes all positions** (one thread per position, `submitOrder` on the opposite side) then sleeps 15 minutes; otherwise → `trade()` + records `equities=[time, last_equity]` + `sleep(time_interval)` |
| PT-03 | `PaperTradingAlpaca.awaitMarketOpen()` | `finrl/meta/paper_trading/alpaca.py` | (a) | — → (waits) | Polls `alpaca.get_clock().is_open` every 60 seconds until the market opens; prints minutes until open |
| PT-04 | `PaperTradingAlpaca.trade()` | `finrl/meta/paper_trading/alpaca.py` | (a)+(b) | — → `failed` (list of failed orders) | `get_state()` → action prediction per `drl_lib` (ElegantRL: `act(s_tensor)`; RLlib: `compute_single_action`; SB3: `model.predict`) → action × `max_stock` → int; if `turbulence_bool==0`: **sell first then buy, each via threads** (`min_action=10` shares; buys limited by cash `cash // price`); if turbulent → **sell all positions**; collects failed orders via `reportFailedOrders()` |
| PT-05 | `PaperTradingAlpaca.get_state()` | `finrl/meta/paper_trading/alpaca.py` | (a)+(b) | — → state vector (np.float32) | `AlpacaProcessor.fetch_latest_data(ticker_list, "1Min", tech_indicator_list)` → `(price, tech, turbulence)`; `turbulence_bool = 1 if turbulence ≥ thresh`; same scaling as the NP env: `turbulence` sigmoided × `2^-5`, `tech × 2^-7`, `cash × 2^-12`, `price & shares × 2^-6`; positions from `alpaca.list_positions()`, cash from `alpaca.get_account().cash`; NaN/Inf → 0 |
| PT-06 | `PaperTradingAlpaca.submitOrder(qty, stock, side, resp)` | `finrl/meta/paper_trading/alpaca.py` | (a) external | qty + ticker + side → (order / failure) | `alpaca.submit_order(stock, qty, side, "market", "day")` — **market order, time-in-force day**; `qty ≤ 0` → skipped (resp `True`); failure → printed + resp `False` |
| PT-07 | `PaperTradingAlpaca.reportFailedOrders(submitted)` | `finrl/meta/paper_trading/alpaca.py` | (b) local | list of `(qty, stock, side, resp)` → list of failures | A failed order = empty `resp` or any `False`; prints a warning `N of M orders did not go through: ...` |
| PT-08 | `PaperTradingAlpaca.test_latency(test_times=10)` | `finrl/meta/paper_trading/alpaca.py` | (b) local | — → average latency (seconds) | Average `get_state()` time over `test_times` trials |
| PT-09 | `PaperTradingAlpaca.sigmoid_sign(ary, thresh)` (static) | `finrl/meta/paper_trading/alpaca.py` | (b) local | array → array | `(1/(1+exp(-x·e)) − 0.5) × thresh` — compresses turbulence values |
| PT-10 | `AlpacaPaperTrading` (class; methods `__init__`/`run`/`awaitMarketOpen`/`trade`/`get_state`/`submitOrder`/`test_latency`/`sigmoid_sign` + `StockEnvEmpty`) | `finrl/meta/env_stock_trading/env_stock_papertrading.py` | (a)+(b) | same as PT-01–PT-09 | **Near-identical duplicate of `PaperTradingAlpaca`** (see §4.6). Verified differences: interval `1D` supported (= 86400 seconds); market-close threshold **60 seconds** (not 2 minutes); `trade()` without the same double thread-join & without `reportFailedOrders`; `run()` uses threads for `awaitMarketOpen` and `trade`; at market close: **stops (`break`)**, instead of closing positions then sleeping |
| PT-11 | `trade(..., trade_mode="paper_trading", ...)` | `finrl/trade.py` | (c) pipeline | train parameters + credentials → (runs PT-10) | Instantiates `AlpacaPaperTrading(..., turbulence_thresh=30, max_stock=1e2, latency=None)` then `.run()` |
| PT-12 | `StockEnvEmpty(config)` | `finrl/meta/paper_trading/alpaca.py` and `finrl/meta/env_stock_trading/env_stock_papertrading.py` | (b) local | `state_dim`/`action_dim` → empty env | Dummy Gym env (only `Box` obs/action, empty `reset`/`step`) — only so RLlib can load a trainer without the real env |

**What paper trading does, step by step:** load the PPO model →
connect to the Alpaca paper API → cancel open orders → wait for the market to open → each
interval: fetch the latest 1-minute data + positions + cash → build the state → predict
the action → send market orders (sell first, then buy; or liquidate when turbulent)
→ repeat until 2 minutes (or 60 seconds, PT-10 variant) before market close →
close all positions / stop. **Not available:** limit orders, stop orders,
dynamic position sizing, kill-switch, audit trail, or portfolio risk
management beyond the turbulence threshold.

---

## 3) Detail per important function (input / output)

### 3.1 `FeatureEngineer.preprocess_data(df)` — FE-02

- **Input:** DataFrame with columns `date, open, high, low, close, volume, tic`
  (from `YahooDownloader.fetch_data()` or `DataProcessor.download_data()`).
- **Process:** `clean_data` (§2.1 FE-03) → `add_technical_indicator` (FE-04) →
  `add_vix` (FE-05, ^VIX) → `add_turbulence` (FE-06, 252-day Mahalanobis) →
  `add_user_defined_feature` (FE-07, if requested) → `ffill/bfill`.
- **Output:** The same DataFrame + columns `macd, boll_ub, boll_lb, rsi_30,
  cci_30, dx_30, close_30_sma, close_60_sma, vix, turbulence`
  (+ `daily_return` if `user_defined_feature=True`).
- **Note:** if `keep_incomplete_tickers=True`, ffill/bfill is done
  **per ticker** (`groupby("tic")`), and incomplete tickers are kept —
  used by the 2026 tutorial together with `add_dow_membership`.

### 3.2 `calculate_turbulence` — FE-06 / FE-22 / FE-30

- **Input:** DataFrame of close per date×ticker; `time_period=252`.
- **Process:** pivot close → `pct_change()` (daily returns) → for each date
  `t ≥ 252`: take the last 252 days of returns, compute the covariance matrix `Σ`,
  drop tickers with the most missing values, compute
  `d_t = (r_t − μ)' · pinv(Σ) · (r_t − μ)` (pseudo-inverse because Σ can be
  singular). First 252 days = 0; the first two positive values are forced to 0
  (early-computation outlier guard).
- **Output:** DataFrame `{date/timestamp, turbulence}`; merged into the main data.
- **Use:** the `turbulence` column (or `vix` as a proxy) becomes the env's
  `risk_indicator_col`; if its value ≥ `turbulence_threshold` → liquidate
  + forbid buying.

### 3.3 `DataProcessor.df_to_array` — FE-18

- **Input:** DataFrame with features + `if_vix` flag.
- **Output:** `(price_array, tech_array, turbulence_array)` — NumPy arrays
  shaped `(n_days, n_tickers)` for prices, `(n_days, n_tickers × n_indicators)`
  for technicals, and `(n_days,)` for turbulence/VIX.
- **Process:** delegates to the processor; then `tech_array`: NaN → 0, Inf → 0.
- **Trap:** in the Yahoo processor, if `if_vix=True` then
  `turbulence_array` contains **VIXY**, not Mahalanobis turbulence.

### 3.4 `StockTradingEnv` (DataFrame) — ENV-01/ENV-02

- **Input:** DataFrame with features (result of §3.1 + `is_member`), `stock_dim`,
  `hmax=100`, `initial_amount=1_000_000`, `buy/sell_cost_pct=[0.001]*D`,
  `reward_scaling=1e-4`, `tech_indicator_list=INDICATORS`,
  `turbulence_threshold`, `risk_indicator_col`, `member_col="is_member"`.
- **Output per `step`:** `(state, reward, terminal, False, {})`; memories
  `asset_memory` (account value), `actions_memory`, `rewards_memory`,
  `date_memory`.
- **Execution detail:** actions scaled `×hmax` → int; sell-first-buy order;
  buys limited by `cash // (price×(1+cost))`; sells limited by shares held;
  price ≤ 0 → no trade (missing data); a stock leaving the index →
  liquidated at the first close after leaving.

### 3.5 `StockTradingEnv` (NumPy) — ENV-09 to ENV-11

- **Input:** `config={price_array, tech_array, turbulence_array, if_train}`.
- **Main differences vs the DataFrame env:** the state uses **power-of-2 scaling**
  (cash `2^-12`, price/shares `2^-6`, technicals `2^-7`, sigmoided turbulence
  `2^-5`) so the network stays stable; there is `stocks_cool_down` (days since the
  last trade per asset); there is `min_stock_rate=0.1` (actions below 10% of `max_stock`
  are ignored); **training randomizes** initial shares (0–64) and initial cash (±5%);
  the final episode reward = `gamma_reward` (cumulative discounted return,
  `gamma=0.99`), not the last daily reward.
- **Used by:** `train.py` / `test.py` / `main.py` (path A) and all
  ElegantRL/RLlib agents (they take arrays, not DataFrames).

### 3.6 `DRLAgent` (SB3) — DRL-03 to DRL-05

- **Input:** env (`DummyVecEnv` from `get_sb_env()`), `model_name`,
  `model_kwargs` (default `config.<NAME>_PARAMS`), `total_timesteps`.
- **Process:** `get_model` → SB3 instantiation (`MlpPolicy` default) →
  `train_model` → `model.learn(...)` with `TensorboardCallback` →
  `.save("trained_models/agent_<name>")`.
- **Prediction output:** `DRL_prediction` → `(df_account_value, df_actions)` —
  DataFrames of account value and actions per date; used by the path B backtest.
- **Available models:** A2C, DDPG, TD3, SAC, PPO, TQC, CrossQ
  (see DRL-01 for each model's default hyperparameters).

### 3.7 `DRLEnsembleAgent.run_ensemble_strategy` — DRL-12

- **Input:** Full DataFrame, `train_period`, `val_test_period`,
  `rebalance_window`, `validation_window`, env parameters, `timesteps_dict`
  per model.
- **Process per window:** (1) train all 5 models on the train window; (2) validate
  each model → validation Sharpe (DRL-09, √4 annualization); (3) **pick the model
  with the highest Sharpe**; (4) trade 1 rebalance window with the selected model,
  carrying `last_state` from the previous window; (5) turbulence threshold
  computed from the 90%/99% quantiles of in-sample turbulence.
- **Output:** `df_summary` — `Iter, Val Start, Val End, Model Used,
  A2C/PPO/DDPG/SAC/TD3 Sharpe` per window.
- **Code note:** at the end of the threshold determination there is a line
  `turbulence_threshold = np.quantile(insample_turbulence, 0.99)` that
  **unconditionally overwrites** the result of the preceding if/else branches — the adaptive
  logic above it is dead code. See §4.6.

### 3.8 `backtest_stats` — BT-02

- **Input:** DataFrame `{date, account_value}` (from `save_asset_memory()` /
  `DRL_prediction`).
- **Process:** `get_daily_return` → `pct_change`, UTC index → `pyfolio
  .timeseries.perf_stats(returns, positions=None, transactions=None,
  turnover_denom="AGB")`.
- **Output:** pyfolio metric Series (annual/cumulative return, annual
  volatility, Sharpe, Sortino, Calmar, stability, max drawdown, Omega,
  skew, kurtosis, tail ratio, daily VaR). Also printed to stdout.
- **Dependency:** `pyfolio` / `pyfolio-reloaded` — a library that is practically
  unmaintained (see §4.7).

### 3.9 `PaperTradingAlpaca.trade()` — PT-04

- **Input:** (implicit) state from `get_state()` (PT-05), the loaded PPO model,
  the Alpaca paper account.
- **Process:** predict action → scale `×max_stock` → int → if not turbulent:
  sell (action < −10) then buy (action > 10, limited by cash), each in
  a thread → if turbulent: sell all positions → collect failed orders.
- **Output:** list of failed orders `(qty, stock, side)`; side effect: market
  orders sent to the Alpaca paper API (`submit_order(..., "market", "day")`).

---

## 4) What does NOT exist / limitations / gaps

### 4.1 DataProcessor dispatches only 4 sources — the README claims more

`finrl/meta/data_processor.py` only handles `alpaca`, `wrds`,
`yahoofinance`, `fxmacrodata`. Other processor files **exist but are not
reachable through this facade**: `processor_ccxt.py`, `processor_eodhd.py`,
`processor_joinquant.py`, `processor_quantconnect.py`,
`processor_sinopac.py` (and `processor_fxmacrodata.py` only via the facade).
Users must call those processors directly. The README's "Supported Data
Sources" table (~15 sources) is **not** a promise this facade fulfills.

### 4.2 No other "processing" get-info API — and no HTTP API

FinRL has no server, endpoints, authentication, or database. What exists
is only Python functions called from scripts/CLI/notebooks. All
"APIs" in this document are **Python functions/classes**, except Alpaca REST
(paper trading) and data downloaders (Yahoo/Alpaca/WRDS/etc.).

### 4.3 Two different VIX definitions — a real trap

| Path | Function | What is used as "VIX" |
|---|---|---|
| 2026 Tutorial / `FeatureEngineer` | `preprocessors.py::add_vix` (FE-05) | `^VIX` (the real VIX index, Yahoo) |
| Generic path / `DataProcessor` | `processor_yahoofinance.py::add_vix` (FE-21), `processor_alpaca.py::add_vix` (FE-29) | `VIXY` (VIX-proxy ETF) |

As a result `risk_indicator_col="vix"` in the 2026 backtest uses ^VIX,
while `if_vix=True` in `train.py`/`test.py` uses VIXY — **two different numbers**
with the same name. In MyStockApp, pick one definition
and give the column an honest name (`vix` vs `vixy`).

### 4.4 `DRL_prediction_load_from_file` does not fit the DataFrame env

`finrl/agents/stablebaselines3/models.py::DRL_prediction_load_from_file`
(DRL-06) computes `total_asset` from the attributes `environment.amount`,
`environment.price_ary`, `environment.stocks`, `environment.initial_total_asset`
— attributes of the **NumPy env** (`env_stocktrading_np.py`). But
`finrl/test.py` on the SB3 path calls it with `env_instance` from the
**DataFrame env** (`env_stocktrading.py`), which does not have those
attributes. The 2026 path avoids this problem by using `DRL_prediction`
(DRL-05). **For MyStockApp: do not copy the `test.py`+SB3 pattern verbatim.**

### 4.5 Code that exists but is not connected to the main pipeline

| Code | Evidence of not being connected | Impact |
|---|---|---|
| `FastTD3` (`finrl/agents/fasttd3/`) | `train.py`/`test.py`/`main.py` only know `drl_lib` ∈ {`elegantrl`, `rllib`, `stable_baselines3`}; no reference to `fasttd3` | The agent exists, but cannot be used via the generic pipeline; needs its own wiring |
| `DRLlibv2` (`finrl/agents/rllib/drllibv2.py`) | Not called by `train.py`/`test.py` | Ray Tune only available if called manually |
| `TuneSB3Optuna` (`finrl/agents/stablebaselines3/tune_sb3.py`) | Not called by the main pipeline | Optuna tuning is manual |
| `StockTradingEnvCashpenalty`, `StockTradingEnvStopLoss` | Not used by `train.py`/`test.py`/the 2026 tutorial | Env variants only available if used manually |
| `StockPortfolioEnv`, `PortfolioOptimizationEnv`, `CryptoEnv` | Separate paths (portfolio/crypto applications) | Not part of the main stock pipeline |
| `processor_ccxt/eodhd/joinquant/quantconnect/sinopac` | Not dispatched by `DataProcessor` (§4.1) | Must be called directly |

### 4.6 Duplication & dead code

- **Two nearly identical paper trading classes:** `finrl/meta/paper_trading/alpaca.py::PaperTradingAlpaca`
  vs `finrl/meta/env_stock_trading/env_stock_papertrading.py::AlpacaPaperTrading`
  — same logic, different market-close thresholds (2 minutes vs 60 seconds), different
  behavior at market close (close positions + sleep 15 minutes vs `break`),
  different interval support (`1D` only in the second variant). `trade.py`
  uses the second variant. This duplication is prone to divergence.
- **`DataProcessor.add_turbulence` / `add_vix` defined 2×** in
  `finrl/meta/data_processor.py` (the second definition overrides the first — not
  harmful, but a sign the file was not tidied up).
- **`DataProcessor.add_vixor`** delegates to `processor.add_vixor()`
  which **does not exist** in the Yahoo or Alpaca processors as read (FE-17).
- **Ensemble turbulence threshold** unconditionally overwritten to the 99%
  quantile (DRL-12) — the adaptive branch above it is dead.
- **`save_state_memory`** uses hard-coded column names
  `Bitcoin_price/Gold_price/...` (ENV-06) — copy-paste residue from another
  example; cannot be used for stocks.
- **`test.py` does not call `add_turbulence`** — the `turbulence_array` on the
  test SB3/ElegantRL/RLlib path actually contains VIXY (FE-23/FE-31 + §1.2).
- **Legacy RLlib API:** `finrl/agents/rllib/models.py` uses
  `PPOTrainer`/`A2CTrainer`/… and `*_DEFAULT_CONFIG` — the old RLlib API that
  is already deprecated/removed in newer Ray 2.x; `drllibv2.py` instead requires
  `ray > 2.0.0`. The two files are **mutually inconsistent** about the Ray version.
- **`StockEnvNAS100`** uses hard-coded array slices (`211210`, `422420`,
  `528026`) and `data_gap=4` (ENV-17) — only valid for one specific WRDS
  dataset; cannot be reused without exactly the same dataset.
- **Yahoo scraping via Selenium** (`processor_yahoofinance.py::fetch_stock_data`
  / `scrap_data`) — opens `finance.yahoo.com/quote/.../history/` in headless
  Chrome, clicks the popup, parses the HTML table. Fragile (depends on Yahoo's DOM
  and ChromeDriver) and not used by the main path; plain `download_data` uses
  `yfinance`.

### 4.7 Fragile dependencies & other limitations

- **pyfolio** (`finrl/plot.py`, BT-02/BT-03) is practically unmaintained; all
  backtest metrics depend on it.
- **TA-Lib / stockstats / SWIG / Ray / ElegantRL (from git)** — installation is
  notoriously problematic; `requirements.txt`/`pyproject.toml` include `ray`,
  `elegantrl`, `wrds`, `jqdatasdk`, `selenium`, `webdriver-manager`.
- **Not available:** a vectorized / event-driven backtester separate from the env;
  automatic walk-forward; Deflated Sharpe metrics; order management (only
  Alpaca market orders); kill-switch; audit trail; multi-user; authentication;
  fundamental data (other than `fundamental_stock_trading.py` in the applications —
  not dissected in detail here); sentiment; IDX data (default universe DOW 30
  / Nasdaq 100, US stocks).
- **Repo status:** classic FinRL is declared *legacy/educational* by its
  owners; new users are directed to FinRL-X / FinRL-Trading — those repos are
  **not** in `~/workspace/MyStock/` (see `04-FinRL.md` §1.1).

### 4.8 What was NOT verified in this document (reading limits)

The following files were **only noted as existing** (from the listing / the
`04-FinRL.md` profile), not dissected function-by-function because they are outside the core
stock/ETF pipeline: `finrl/meta/data_processors/processor_wrds.py`,
`processor_fxmacrodata.py`, `processor_ccxt.py`, `processor_eodhd.py`,
`processor_joinquant.py`, `processor_quantconnect.py`,
`processor_sinopac.py` (other than their dispatch status), `finrl/meta/env_cryptocurrency_trading/env_btc_ccxt.py`,
`finrl/applications/stock_trading/stock_trading.py`,
`fundamental_stock_trading.py`, `ensemble_stock_trading.py` (its core logic
is already covered via `DRLEnsembleAgent`), `finrl/applications/portfolio_allocation/`,
`cryptocurrency_trading/`, `high_frequency_trading/`,
`imitation_learning/`, `finrl/meta/preprocessor/tusharedownloader.py`,
`ibkrdownloader.py`, `shioajidownloader.py`, `fxmacrodatadownloader.py`,
`finrl/agents/fasttd3/buffer.py`, `networks.py` (other than the class/function
names quoted), `finrl/agents/portfolio_optimization/architectures.py`,
`utils.py` (other than the names quoted), `finrl/agents/rllib/drllibv2.py`
(other than the header/class), `finrl/agents/stablebaselines3/hyperparams_opt.py`
(other than the PPO/TRPO samplers read at the start of the file).

---

## 5) Relevance for MyStockApp (P0 / P1 / no)

MyStockApp context (decisions 2026-11-27): personal, 1 user, US stocks + ETFs,
AI agent + web visualisation-only model, paper trading (DCA simulation, $100/month virtual),
**no live trading in v1**. Priority: **P0** = MVP, **P1** = phase 2,
**No** = do not adopt.

| # | FinRL pattern / function | Relevance | Reason / required adjustment |
|---|---|---|---|
| R-01 | `FeatureEngineer` + `INDICATORS` (MACD, Bollinger, RSI-30, CCI-30, DX-30, SMA-30/60) + `GroupByScaler` | **P0** | Make it the **Indicator Engine** specification: standard indicator list + per-ticker normalization. Compute with a maintained library (do not copy `stockstats` verbatim if there is an alternative); show as toggleable columns on the stock page |
| R-02 | `calculate_turbulence` (Mahalanobis, 252 days) + `add_vix` | **P0** | Make it the **Risk Widget**: market risk score on the dashboard. **Pick one VIX definition** (^VIX or VIXY) and give the column an honest name (§4.3). For ETFs, turbulence is computed from the ETF/stock universe used, not DOW 30 |
| R-03 | `StockTradingEnv` DataFrame — state/action/reward/cost/`hmax`/turbulence gate/`is_member` | **P0** | Make it the **Backtest Engine** specification: initial capital, 0.1% cost, max shares per trade, stop buying when turbulent, liquidate on leaving the universe. Implement as a deterministic backtester (not Gym) so it is fast on the web; save `asset_memory`/`actions_memory` as run artifacts |
| R-04 | `data_split` + `add_dow_membership` / `is_member` (point-in-time) | **P0** | **Data Service**: universe (e.g. ETF constituents / US stock list) per date; backtests only use members active at that time; missing data for an active member = error, not silently dropped |
| R-05 | `backtest_stats` (pyfolio metrics) + equal-weight point-in-time baseline + index (`^DJI`) | **P0** | **Backtest Report**: metric cards (return, Sharpe, Sortino, Calmar, max drawdown, daily VaR) + equity curve + **mandatory baseline** (Buy-and-Hold + index, e.g. SPY/QQQ for the US universe). Compute metrics yourself / with a maintained library — **do not use pyfolio** |
| R-06 | `DRL_prediction` (SB3) — run the model in the env, return account value + actions | **P0** (pattern) / **P1** (the DRL itself) | The "model → env → account_value + actions" pattern is the Strategy Lab interface. The DRL itself is P1 |
| R-07 | 3-step Data → Train → Backtest pipeline (2026 tutorial) | **P0** (backtest) / **P1** (train DRL) | **Strategy Lab** 3-step wizard + async job + artifacts per run. DRL training = a separate worker, not an HTTP request |
| R-08 | Alpaca paper trading (`PaperTradingAlpaca` / `AlpacaPaperTrading`) — loop, `get_state`, market order | **P0** (pattern) / **P1** (Alpaca) | The loop pattern (state → prediction → order → record equity) is copied for MyStockApp's **virtual paper trading** (simulated execution from market prices, $100/month virtual DCA contribution). **Real Alpaca integration = P1/optional**; real market orders, `while True`, and no kill-switch are **not** copied |
| R-09 | 5 SB3 agents (A2C, DDPG, PPO, TD3, SAC) + TQC/CrossQ | **P1** | Strategy Lab → DRL Strategies. Start with 2–3 agents (PPO + A2C) with honest time/cost estimates in the UI; TQC/CrossQ are further research |
| R-10 | `DRLEnsembleAgent.run_ensemble_strategy` (pick the model with the highest validation Sharpe per window) | **P1** | Ensemble Mode: show "selected model per period" for transparency. Fix first: consistent Sharpe annualization (√252, not √4) and the dead turbulence threshold (§4.6) |
| R-11 | `stock_trading_rolling_window` (periodic retraining) | **P1** | Default walk-forward backtest for DRL strategies — prevents overfitting |
| R-12 | `TuneSB3Optuna` + `hyperparams_opt` (Optuna tuning) | **P1** | Hyperparameter tuning as a separate job with Sharpe-based early stopping |
| R-13 | `StockPortfolioEnv` / `PortfolioOptimizationEnv` + `PolicyGradient` (EIIE) | **P1** | Portfolio Builder: weight allocation; start with deterministic MVO as the baseline, DRL allocation later |
| R-14 | `FastTD3` | **P1** (research) | Candidate fast agent (GPU replay buffer, vectorized env) — but needs its own wiring because it is not connected to the pipeline (§4.5) |
| R-15 | ElegantRL (`DRLAgent` elegantrl) | **No** (furthest P1, if ever) | Old default path of `train.py`; ElegantRL from git, fragile `Config`/`train_agent` API, and `torch.load(weights_only=False)` on `actor.pth` is a security risk (arbitrary unpickling). SB3 is enough |
| R-16 | RLlib (`DRLAgent` rllib, `DRLlibv2`) | **No** | Legacy API (`*Trainer`, `DEFAULT_CONFIG`) inconsistent with the Ray 2.x required by `drllibv2.py`; Ray adds a large infra burden for 1 user |
| R-17 | `StockEnvNAS100` (WRDS) | **No** | Needs an institutional WRDS account + a dataset with exactly the same hard-coded slices |
| R-18 | `CryptoEnv` / `env_btc_ccxt` | **No** (outside v1) | Outside the v1 US stocks + ETFs scope |
| R-19 | `fetch_stock_data` / `scrap_data` (Selenium Yahoo scraping) | **No** | Fragile, depends on Yahoo's DOM + ChromeDriver; use `yfinance` / the official API |
| R-20 | `DRL_prediction_load_from_file` as-is | **No** | DataFrame vs NP env mismatch (§4.4); use `DRL_prediction` (DRL-05) |
| R-21 | Paper trading class duplication as-is | **No** | Pick **one** canonical implementation when copying; do not copy two diverging classes (§4.6) |
| R-22 | HFT, imitation learning, fundamental trading (applications) | **No** (P2 / research) | The HFT folder is practically empty; imitation/fundamental are only notebooks — ideas may be noted, implementation from scratch if needed |

**Suggested order (per this document):** (1) Data Service + Indicator
Engine + Risk Widget (R-01, R-02, R-04); (2) Deterministic Backtest Engine +
Backtest Report + baseline (R-03, R-05); (3) Virtual paper trading (R-08);
(4) Strategy Lab DRL: PPO/A2C first (R-09), then ensemble + rolling window +
tuning (R-10 to R-12); (5) Portfolio Builder (R-13).

---

## 6) List of files read (evidence)

- `finrl/config.py`, `finrl/config_tickers.py`, `finrl/config_private.py` — constants, `INDICATORS`, `*_PARAMS` hyperparameters, Alpaca placeholder
- `finrl/main.py`, `finrl/train.py`, `finrl/test.py`, `finrl/trade.py`, `finrl/plot.py` — train/test/trade pipeline + pyfolio evaluation
- `finrl/meta/data_processor.py` — `DataProcessor` facade (dispatch of 4 sources, duplication of `add_turbulence`/`add_vix`, `add_vixor`)
- `finrl/meta/preprocessor/preprocessors.py` — `FeatureEngineer`, `GroupByScaler`, `data_split`, `load_dataset` (whole file)
- `finrl/meta/preprocessor/yahoodownloader.py` — `YahooDownloader.fetch_data`, `_adjust_prices` (whole file)
- `finrl/meta/preprocessor/dow.py` — `DOW_30_HISTORICAL_UNIVERSE`, `get_dow_constituents`, `add_dow_membership` (whole file)
- `finrl/meta/data_processors/processor_yahoofinance.py` — `YahooFinanceProcessor` (whole file, including Selenium `scrap_data` and `fetch_latest_data`)
- `finrl/meta/data_processors/processor_alpaca.py` — `AlpacaProcessor` (whole file)
- `finrl/meta/data_processors/func.py` — date/rolling-window helpers (start of file)
- `finrl/meta/env_stock_trading/env_stocktrading.py` — DataFrame `StockTradingEnv` (whole file)
- `finrl/meta/env_stock_trading/env_stocktrading_np.py` — NumPy `StockTradingEnv` (whole file)
- `finrl/meta/env_stock_trading/env_stocktrading_cashpenalty.py`, `env_stocktrading_stoploss.py` — env variants (docstring + `__init__`)
- `finrl/meta/env_stock_trading/env_stock_papertrading.py` — `AlpacaPaperTrading` (whole file)
- `finrl/meta/env_stock_trading/env_nas100_wrds.py` — `StockEnvNAS100` (start of file)
- `finrl/meta/env_portfolio_allocation/env_portfolio.py` — `StockPortfolioEnv` (start of file)
- `finrl/meta/env_portfolio_optimization/env_portfolio_optimization.py` — `PortfolioOptimizationEnv` (docstring + start of `__init__`)
- `finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py` — `CryptoEnv` (start of file)
- `finrl/meta/paper_trading/alpaca.py` — `PaperTradingAlpaca` (whole file)
- `finrl/agents/stablebaselines3/models.py` — `DRLAgent`, `DRLEnsembleAgent`, `TensorboardCallback`, `MODELS` (whole file)
- `finrl/agents/stablebaselines3/hyperparams_opt.py` — Optuna samplers (start of file: `sample_ppo_params`, `sample_trpo_params`)
- `finrl/agents/stablebaselines3/tune_sb3.py` — `TuneSB3Optuna`, `LoggingCallback` (start of file)
- `finrl/agents/elegantrl/models.py` — ElegantRL `DRLAgent` (whole file)
- `finrl/agents/rllib/models.py` — RLlib `DRLAgent` (whole file)
- `finrl/agents/rllib/drllibv2.py` — `DRLlibv2` (start of file)
- `finrl/agents/fasttd3/agent.py` — `FastTD3` (docstring + start of file)
- `finrl/agents/portfolio_optimization/models.py` — portfolio `DRLAgent` (start of file)
- `finrl/agents/portfolio_optimization/algorithms.py` — `PolicyGradient` (start of file)
- `finrl/applications/stock_trading/stock_trading_rolling_window.py` — `stock_trading_rolling_window` (start of file)
- `examples/FinRL_StockTrading_2026_1_data.py`, `examples/FinRL_StockTrading_2026_2_train.py`, `examples/FinRL_StockTrading_2026_3_Backtest.py` — canonical 2026 tutorial (whole files)
- `docs/reverse-engineering/04-FinRL.md` — general profile (context; not repeated here)

> Method note: this analysis **only read files** (`muse.read`). No
> terminal commands, installation, code execution, or `rea` were run —
> `rea` was deleted on 2026-11-27 and is not needed (API processing was
> mapped by reading source code directly).
> Functions read only partially (docstring/start of file) are marked in the list
> above; claims about those functions are limited to the parts read.
> If the parent agent needs verification via terminal, that must be done
> outside this task.
