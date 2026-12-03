# 08 — Freqtrade: PROCESSING API/Function Map (not just get-information)

> **Status:** Planning document (read-only). Read with `muse.read` only from `~/workspace/MyStock/freqtrade/` — **no exec, no git, no install, no running code, no `rea` (deleted, not needed).**
> **Earlier profile document:** `03-freqtrade.md` (overview, architecture, features, licence). This document **complements, does not replace** 03: its focus is only processing — backtesting, hyperopt, FreqAI/ML, indicators & strategies, result analysis, processing REST API, and execution/paper-trading.
> **Version read:** `2026.11-dev` (as in `03-freqtrade.md`).
> **Document language:** English. File names, paths, classes, functions, and technical terms are kept in their original language so they can be traced back to the source repo.
> **MyStockApp context:** personal, 1 user, US stocks & ETFs only, AI agent + web visualisation model, paper trading/dry-run, **no live trading in v1**. Freqtrade is originally a **crypto bot** — every row is marked **Generic** (usable for stocks) or **Crypto-specific** (must be replaced/discarded).

## Brief summary

1. **Freqtrade processing is almost entirely local Python functions (b), not external APIs (a).** The only real external processing API is the exchange via CCXT — and even that is mostly get-info; its execution is only `create/cancel/fetch order` to a crypto exchange. There is no external analytics API (no "calculate Sharpe API" on an outside server): all metrics are computed locally in `freqtrade/data/metrics.py` and `freqtrade/optimize/`.
2. **Three main processing engines:**
   - **Backtesting** — `freqtrade/optimize/backtesting.py` (`Backtesting`): candle-by-candle simulation, fees, stoploss/ROI/trailing, protections, then a full metrics report via `freqtrade/optimize/optimize_reports/`.
   - **Hyperopt** — `freqtrade/optimize/hyperopt/` (Optuna): tries hundreds–thousands of strategy parameter combinations, scored by a single **loss function** (`freqtrade/optimize/hyperopt_loss/`).
   - **FreqAI** — `freqtrade/freqai/`: feature/label pipeline → train (LightGBM/XGBoost/RandomForest/PyTorch/RL) → predict → periodic retraining in a separate thread.
3. **Strategy contract** — `freqtrade/strategy/interface.py` (`IStrategy`, `INTERFACE_VERSION = 3`): `populate_indicators()` → `populate_entry_trend()` → `populate_exit_trend()` + risk callbacks (`custom_exit`, `custom_stoploss`, `confirm_trade_entry/exit`, `adjust_trade_position`). This is the most valuable pattern to imitate for MyStockApp.
4. **Processing REST API (c)** — `freqtrade/rpc/api_server/api_backtest.py` (run/fetch/delete backtests, history, wallet, pair-history) and `api_analysis.py` (lookahead & recursive analysis as background jobs). Trading endpoints (`api_trading.py`) are mostly get-info or bot control; the only execution ones are `forceenter`/`forceexit` and cancel/reload order.
5. **Least suitable for US stocks:** leverage/futures/short/liquidation, funding fees, `XXX/USDT` pairs, 24/7 markets, CCXT as the only data source, and the backtest assumption that "orders always fill within the candle range without slippage".

### Legend of types (the "Type" column)

| Code | Meaning |
|---|---|
| **(a) External API** | Call to a service outside the process (exchange via CCXT, CoinGecko). Needs network/keys. |
| **(b) Local Python function** | Computed inside the freqtrade process, deterministic, no network. The majority of this document. |
| **(c) Internal REST endpoint** | Freqtrade's own FastAPI endpoint (`freqtrade/rpc/api_server/`), calling (b) behind it, needs JWT. |

### Legend of generic vs crypto

| Mark | Meaning |
|---|---|
| **Generic** | Logic does not depend on crypto; usable as-is for US stocks/ETFs (may need symbol & exchange-calendar changes). |
| **Crypto-specific** | Tied to crypto exchanges, futures/leverage, funding, crypto pairs, or 24/7 markets — must be replaced/discarded for MyStockApp. |
| **Generic + adaptation** | Core is generic, but there is a crypto assumption that must be changed (e.g. 365-day year, fees, market hours). |

---

## 1) Processing architecture map

```text
                    +------------------ DATA (get-info, NOT the focus of this document) ------------------+
                    | exchange via CCXT: OHLCV/ticker/orderbook/balance  |  history/*.py: load data |
                    | dataprovider.py: DataProvider  |  converter: ohlcv_to_dataframe             |
                    +--------------------------------------+-----------------+-----------------------+
                                                           | DataFrame OHLCV (date, open, high,
                                                           |  low, close, volume) per pair
                                                           v
  STRATEGY (b)                                     BACKTESTING (b)                         HYPEROPT (b)
  freqtrade/strategy/interface.py                  freqtrade/optimize/backtesting.py       freqtrade/optimize/hyperopt/
  IStrategy.populate_indicators()  ──────────────> Backtesting.load_bt_data()             Hyperopt.start()
  IStrategy.populate_entry_trend()                 Backtesting.backtest_one_strategy()     HyperOptimizer (Optuna)
  IStrategy.populate_exit_trend()                  Backtesting.backtest(processed,          - sampler: TPE/GP/CMA-ES/
  + risk callbacks (custom_exit,                  start_date, end_date)                   NSGA-II/III, QMC
    custom_stoploss, confirm_*,                     |                                        - loss: hyperopt_loss/
    adjust_trade_position, leverage,               v                                          (Sharpe/Sortino/Calmar/
    custom_stake_amount)                     Report (b)                                    MaxDrawdown/OnlyProfit/
  freqtrade/strategy/hyper.py                    optimize_reports/optimize_reports.py       MultiMetric/ProfitDrawdown/
  HyperStrategyMixin + parameters.py             generate_backtest_stats()                  ShortTradeDur = default)
  (Int/Decimal/Categorical/Boolean/              generate_strategy_stats()                 - space: space/
   RealParameter, space buy/sell/roi/            generate_periodic_breakdown_stats()         optunaspaces.py,
   stoploss/trailing)                            generate_wallet_stats()                     decimalspace.py
  freqtrade/strategy/strategy_helper.py          store_backtest_results() (.zip/.json)     HyperOptAuto
  (merge_informative_pair, stoploss_*)           bt_output.py (text/rich tables)            (hyperopt_auto.py)
                                                           |
  FreqAI / ML (b)                                          | DataFrame trades (BT_DATA_COLUMNS)
  freqtrade/freqai/freqai_interface.py                     v
  IFreqaiModel.start()  ──>  data_kitchen.py     RESULT ANALYSIS (b)
  FreqaiDataKitchen: filter_features(),          data/metrics.py: Sharpe/Sortino/Calmar/
  make_train_test_datasets(), fit_labels(),      SQN/CAGR/expectancy/max-drawdown/p-value/
  split_timerange()                              market-change
  base_models/: BaseRegressionModel.train()/     data/btanalysis/: load .zip/.json results
  predict(), BaseClassifierModel,                data/entryexitanalysis.py: analysis of
  BasePyTorch*.py                                enter_tag/exit_reason + indicators at signal time
  prediction_models/: LightGBM/XGBoost/         optimize/analysis/lookahead.py:
  RandomForest/PyTorch MLP & Transformer/        LookaheadAnalysis (lookahead-bias detection)
  ReinforcementLearner                           optimize/analysis/recursive.py:
  RL/: Base3/4/5ActionRLEnv, BaseEnvironment    RecursiveAnalysis (recursive-formula detection)
  (gymnasium + stable-baselines3)                          |
                                                           v
                                              REST API (c) — rpc/api_server/
                                              api_backtest.py: POST/GET/DELETE /backtest,
                                                /backtest/history*, /backtest/.../wallet,
                                                /backtest/.../pair_history
                                              api_analysis.py: POST /recursive_analysis,
                                                POST /lookahead_analysis (background job)
                                              api_trading.py: POST /forceenter, /forceexit,
                                                /start, /stop, /pause, /reload_config,
                                                GET /pair_candles (analysed dataframe)
                                              api_pairlists.py, api_download_data.py,
                                              api_pair_history.py, api_background_tasks.py
                                                           |
                                              EXECUTION / PAPER-TRADING (a+b)
                                              freqtradebot.py (FreqtradeBot) + worker.py:
                                              loop ±5 sec; dry_run=True = paper trading
                                              (virtual money, no order to the exchange)
                                              exchange/exchange.py (Exchange, CCXT):
                                              get-info vs create/cancel/fetch order
                                              persistence/: Trade, Order, LocalTrade,
                                              PairLock, WalletHistory (SQLite/SQLAlchemy)
                                              plugins/protections/: cooldown, max-drawdown,
                                              stoploss-guard; plugins/pairlist/: filter pipeline
```

**Processing data flow (in one sentence):** OHLCV → strategy computes indicators & signals (columns `enter_long/exit_long/enter_short/exit_short/enter_tag/exit_tag`) → backtest simulates trades per candle with fee/stoploss/ROI → metrics report + result files → hyperopt repeats the backtest with different parameters and scores it with a loss function → FreqAI inserts ML predictions as columns (`&-label`, `do_predict`) before signals are computed.

**Reading-limit note:** `exchange.py` (±4,400 lines) and `backtesting.py` (±1,900 lines) were only read partially (file heads + a few segments). The exact execution method names in `Exchange` are not enumerated in this pass — see §4.6 and the note in the §2.7 table. Other names below are only those **seen directly** in the files read.

---

## 2) Processing API/function table per category

### 2.1 Backtesting — `freqtrade/optimize/backtesting.py`, `backtest_caching.py`, `optimize_reports/`

| # | Name | File (path relative to `freqtrade/`) | Type | Input | Output | What it computes/processes | Generic? |
|---|---|---|---|---|---|---|---|
| B1 | `Backtesting` (class) — `__init__(config, exchange=None, progress_callback=None)` | `freqtrade/optimize/backtesting.py` | (b) | Config JSON, strategy list, exchange (optional) | Ready-to-run backtest object; `self.results` (`BacktestResultType`), `self.strategylist`, `self.dataprovider`, `self.pairlists` | Backtest orchestration: forces `config["dry_run"] = True`, loads strategies via `StrategyResolver`, `PairListManager`, `Wallets` (starting balance), `required_startup` (max strategy startup candle count; plus training period when FreqAI is active) | Generic |
| B2 | `Backtesting.load_bt_data()` | `freqtrade/optimize/backtesting.py` | (b) | `datadir`, pair whitelist, timeframe, timerange, `startup_candles`, data format | `(data: dict[pair, DataFrame], timerange: TimeRange)`; also `self.price_pair_prec` (tick size per pair from `get_tick_size_over_time`) | Loads historical OHLCV via `history.load_data()`, adjusts timerange start when data is short (`adjust_start_if_necessary`), loads detail timeframe (`_load_bt_data_detail()`) | Generic (stock data just needs a different loader) |
| B3 | `Backtesting.backtest(processed, start_date, end_date)` | `freqtrade/optimize/backtesting.py` (called from `optimize/analysis/lookahead.py: LookaheadAnalysis.get_result()`) | (b) | Processed DataFrame (indicators + signals), start/end dates | `result: dict` containing `results` (trades DataFrame) | Core per-candle simulation: evaluates entry/exit signals, timeouts, entry/exit prices, stoploss/ROI/trailing — also used by lookahead analysis with truncated data | Generic + adaptation (crypto execution assumptions, §4) |
| B4 | `Backtesting.backtest_one_strategy(strategy, data, timerange)` | `freqtrade/optimize/backtesting.py` (called from `rpc/api_server/api_backtest.py: __run_backtest_bg()`) | (b) | One `IStrategy`, dict of DataFrames per pair, timerange | `(min_date, max_date)`; fills `self.all_bt_content[strategy]` | Runs one full strategy: `bot_start()` once, `populate_indicators()` once per pair, then candle loop (timeout checks, `adjust_order_price()`, entry signals, `confirm_trade_entry/exit`, `custom_entry_price()`, `leverage()`, `custom_stake_amount()`, `adjust_trade_position()`, `order_filled()`, `custom_stoploss()`/`custom_exit()`) — order as in `docs/backtesting.md` in `03-freqtrade.md` §4 | Generic + adaptation |
| B5 | `Backtesting.set_fee()` | `freqtrade/optimize/backtesting.py` | (b) | `config["fee"]` or exchange fee | `self.fee` | Simulation fee: from config if present, otherwise the worst fee (max taker/maker) from `exchange.get_fee()` for the first whitelisted pair | Generic + adaptation (stock fee = broker commission + tax, not exchange fee) |
| B6 | `Backtesting.init_backtest()` / `init_backtest_detail()` / `reset_backtest()` | `freqtrade/optimize/backtesting.py` | (b) | Config, `timeframe_detail` | Backtest `Wallets`, `starting_balance`, progress tracker | Initialises starting balance (`Wallets(..., is_backtest=True)`), validates detail timeframe must be smaller than strategy timeframe; reset between runs | Generic |
| B7 | `Backtesting._set_strategy(strategy)` | `freqtrade/optimize/backtesting.py` | (b) | `IStrategy` | Attached strategy (`strategy.dp`, `strategy.wallets`) | Attaches dataprovider & wallet to the strategy; **forces `stoploss_on_exchange = False`** (backtest assumes a perfect stoploss); calls `strategy.ft_bot_start()` | Generic |
| B8 | `Backtesting._load_protections(strategy)` | `freqtrade/optimize/backtesting.py` | (b) | Strategy + `config["enable_protections"]` | `ProtectionManager` | Enables protections (cooldown etc.) during the backtest when configured | Generic |
| B9 | `Backtesting._validate_pairlists_for_backtesting()` | `freqtrade/optimize/backtesting.py` | (b) | Pairlist config | Validation / `OperationalException` | **Rejects `VolumePairList` for backtesting** (not reproducible) and `PrecisionFilter` when multi-strategy | Generic (important lesson: a dynamic universe must be snapshotted) |
| B10 | `get_strategy_run_id(strategy)` / result caching | `freqtrade/optimize/backtest_caching.py` | (b) | Strategy + config | Run-ID (hash) | Caches backtest results ≤ 1 day when strategy+config are the same; reuses old results (`load_prior_backtest()` in `api_backtest.py`) | Generic |
| B11 | `generate_backtest_stats(data, all_bt_content, min_date, max_date)` | `freqtrade/optimize/optimize_reports/optimize_reports.py` (called from `api_backtest.py: __run_backtest_bg()`) | (b) | OHLCV data, all backtest content per strategy, dates | `BacktestResultType`: statistics per strategy + strategy comparison | Final backtest statistics aggregation (calls functions in `data/metrics.py`) | Generic |
| B12 | `generate_strategy_stats(...)` | `freqtrade/optimize/optimize_reports/optimize_reports.py` (imported by `hyperopt_optimizer.py`) | (b) | Trades results per strategy | Statistics per strategy (profit, win/loss, duration, etc.) | The same statistics hyperopt uses to score each epoch | Generic |
| B13 | `generate_wallet_stats(wallet_df, stake_currency)` | `freqtrade/optimize/optimize_reports/optimize_reports.py` | (b) | Wallet capture DataFrame (`date, currency, rate, balance`) | Dict: `start/end/high/low_balance`, `sharpe/sortino/calmar` (from balance), `max_drawdown_account`, `max_relative_drawdown`, `max_drawdown_abs`, drawdown dates & duration | **Wallet-based metrics (including unrealized)** — different from closed-trade-based metrics; uses `calculate_*_from_balance()` | Generic |
| B14 | `generate_trade_signal_candles(preprocessed_df, bt_results, date_col)` | `freqtrade/optimize/optimize_reports/optimize_reports.py` | (b) | Processed DataFrame per pair, backtest results | Dict pair → DataFrame of signal candles only | Takes the last candle before each trade (for entry/exit analysis & plotting) | Generic |
| B15 | `generate_rejected_signals(preprocessed_df, rejected_dict)` | `freqtrade/optimize/optimize_reports/optimize_reports.py` | (b) | Processed DataFrame, rejected signals | Dict pair → DataFrame of rejected signal candles | Stores rejected entry signals (e.g. no free trade slot / protection) for diagnosis | Generic |
| B16 | `generate_periodic_breakdown_stats(...)` | `freqtrade/optimize/optimize_reports/optimize_reports.py` (imported by `bt_output.py`) | (b) | Trades results | Breakdown per day/week/month/year | Profit & trade count per calendar period | Generic + adaptation (exchange calendar vs 24/7) |
| B17 | `convert_bt_wallet_collection(wallet_captures)` | `freqtrade/optimize/optimize_reports/optimize_reports.py` | (b) | List of tuples `(date, currency, price, balance)` | DataFrame with columns `date, currency, rate, balance` | Converts wallet captures during the backtest into a DataFrame | Generic |
| B18 | `store_backtest_results(config, results, timestamp, market_change_data, wallet_summary, strategy_files, strategy_params)` | `freqtrade/optimize/optimize_reports/optimize_reports.py` (called by `api_backtest.py`) | (b) | Results + metadata | ZIP file in `user_data/backtest_results/` containing JSON report, market-change (feather), strategy copies, parameters, sanitised config | Reproducible export: results + strategy + parameters + config used | Generic |
| B19 | `show_backtest_results(...)` + `text_table_bt_results(...)`, `text_table_tags(...)` (tags `enter_tag`/`exit_tag`/`mix_tag`) | `freqtrade/optimize/optimize_reports/optimize_reports.py`, `freqtrade/optimize/optimize_reports/bt_output.py` | (b) | Backtest results | Text/rich tables: per pair, per enter-tag, per exit-reason, per mix-tag | Report rendering: columns Pair, Trades, Avg Profit %, Tot Profit, Avg Duration, Win/Draw/Loss/Win% | Generic |
| B20 | Functions in `freqtrade/optimize/optimize_reports/bt_storage.py` | `freqtrade/optimize/optimize_reports/bt_storage.py` | (b) | Backtest results | Stored / loaded result files | Storage & loading of backtest results (companion to `bt_output.py`) — function details not read in this pass | Generic |

**Backtest simulation assumptions (from `03-freqtrade.md` §4, `docs/backtesting.md`):** all orders fill at the requested price as long as the price is within the candle high/low range (no slippage); entry at the open price unless a custom price; exit signal at the next candle's open; ROI compared against the high; stoploss evaluated before ROI within one candle; trailing stoploss only adjusted when below the candle low; default exchange fee. Per-candle evaluation order: exit-signal → stoploss → ROI → trailing stoploss. **For US stocks these assumptions must be changed** (gaps, liquidity, exchange hours, no ARA/ARB in the US but there are halts & gaps — see §4).

### 2.2 Backtest metrics — `freqtrade/data/metrics.py` (used by B11–B13 & all loss functions)

All of these functions are **(b) local Python functions**, with main inputs a trades DataFrame (columns `close_date`, `profit_abs`, `profit_ratio`, `trade_duration`) and/or balance history.

| # | Function | Input → Output | Formula / what it computes |
|---|---|---|---|
| M1 | `calculate_sharpe(trades, min_date, max_date, starting_balance)` | Trades → float | Annualised Sharpe: mean daily return / std of returns × √365 (`_calculate_annualized_ratio(..., annualization_factor=365)`). Return = `profit_abs / starting_balance`. 0 when no trades/same dates; −100 when denominator is 0/NaN. |
| M2 | `calculate_sharpe_from_balance(balance_history, date_col="date", balance_col="total_quote")` | Balance history → float | Same as M1 but daily returns from daily balance (1D resample, `pct_change()`), including unrealized. |
| M3 | `calculate_sortino(trades, min_date, max_date, starting_balance)` | Trades → float | Sortino: mean daily return / std of **only losing trades** (`profit_abs < 0`) × √365. |
| M4 | `calculate_sortino_from_balance(...)` | Balance history → float | Sortino from balance: downside std = std of negative daily returns. |
| M5 | `calculate_calmar(trades, min_date, max_date, starting_balance)` | Trades → float | Calmar: (total profit / starting_balance / days × 100) / max relative drawdown; uses `calculate_max_drawdown()`. |
| M6 | `calculate_calmar_from_balance(...)` | Balance history → float | Calmar from balance (total profit from start→end balance). |
| M7 | `calculate_max_drawdown(trades, date_col="close_date", value_col="profit_abs", starting_balance=0, relative=False)` → `DrawDownResult` | Trades → `DrawDownResult` (`drawdown_abs`, `high/low_date`, `high/low_value`, `relative_account_drawdown`, plus current drawdown) | Drawdown series from cumulative profit (`_calc_drawdown_series()`: `cumulative`, `high_value` = cummax, `drawdown = cumulative − high_value`); max absolute & relative-to-account drawdown. |
| M8 | `calculate_max_drawdown_from_balance(...)` | Balance history → `DrawDownResult` | Same as M7 from daily balance differences. |
| M9 | `calculate_underwater(trades, ...)` | Trades → underwater series | Drawdown series per trade (used for underwater plotting). |
| M10 | `calculate_cagr(days_passed, starting_balance, final_balance)` | Numbers → float | CAGR = `(final/start)^(365/days) − 1`; 0 when final < 0 / start ≤ 0 / days ≤ 0 (negative final possible with leverage). |
| M11 | `calculate_expectancy(trades)` → `(expectancy, expectancy_ratio)` | Trades → 2 floats | Expectancy = winrate×avg_win − loserate×avg_loss; expectancy_ratio = `(1 + avg_win/avg_loss) × winrate − 1`. |
| M12 | `calculate_sqn(trades, starting_balance)` | Trades → float | **SQN (System Quality Number, Van Tharp)** = √N × (mean profit / std profit); −100 when std is 0. |
| M13 | `calculate_p_value(trades, starting_balance)` | Trades → float 0–1 | One-sample t-test (scipy `ttest_1samp`) H0: mean profit per trade = 0; 1.0 when < 2 trades or variance is 0. Acknowledged as an *optimistic lower bound* (trades are not independent) — see `03-freqtrade.md` §8.1. |
| M14 | `calculate_market_change(data, column="close", min_date=None)` | Dict pair → DataFrame → float | Average `(last − first)/first` per pair (only data actually backtested, after `min_date`). |
| M15 | `calculate_csum(trades, starting_balance)` → `(csum_min, csum_max)` | Trades → 2 floats | Min/max cumulative profit + starting balance (checks whether wallet/stake ratios make sense). |
| M16 | `create_cum_profit(df, trades, col_name, timeframe)` | DataFrame + trades → DataFrame + cumulative-profit column | Cumulative profit resampled to timeframe, `cumsum()`, forward-fill. |
| M17 | `combine_dataframes_by_column(data, column="close")`, `combine_dataframes_with_mean(...)`, `combined_dataframes_with_rel_mean(data, fromdt, todt, column="close")` | Dict pair → DataFrame → combined DataFrame | Combine columns per pair; `combined_..._rel_mean` adds columns `mean`, `rel_mean` (pct_change of cumulative mean), `count` — used for market-change in the backtest report. |

**Important note:** Sharpe/Sortino/Calmar here use an **annualisation factor of 365** (crypto market 24/7). For US stocks the correct factor is **252 trading days** — one of the mandatory adaptations (see §5).

**Other metrics appearing in the backtest report (from `03-freqtrade.md` §4, not directly from `metrics.py`):** total/daily avg trades, starting/final balance, absolute & total profit %, profit factor, expectancy, avg daily profit, avg stake, total volume, long/short split, best/worst pair & trade & day, days win/draw/lose, winner/loser duration, max consecutive win/loss, rejected entry signals, entry/exit timeouts, drawdown (absolute, %, duration, start/end). Profit factor = total profit of winning trades / |total losses| (formula visible in `hyperopt_loss_multi_metric.py`, §2.3).

### 2.3 Hyperopt / optimisation — `freqtrade/optimize/hyperopt/`, `hyperopt_loss/`, `space/`

| # | Name | File | Type | Input | Output | What it computes/processes | Generic? |
|---|---|---|---|---|---|---|---|
| H1 | `Hyperopt` (class) — `__init__(config)`, `start()`, `_save_result(epoch)` | `freqtrade/optimize/hyperopt/hyperopt.py` | (b) | Config (`epochs`, `strategy`, `hyperopt_loss`, spaces) | Result file per epoch `user_data/hyperopt_results/strategy_<name>_<time>.fthypt` (one JSON line per epoch) + `latest_hyperopt` | Hyperopt orchestration: cleans old pickle files (`clean_hyperopt()`), `HyperOptimizer`, saves each epoch (file version 2), initial `current_best_loss` 100 | Generic |
| H2 | `HyperOptimizer` (class) — `__init__(config, data_pickle_file)` | `freqtrade/optimize/hyperopt/hyperopt_optimizer.py` | (b) | Config, pickle data file | Ready-to-run optimizer (sent to worker processes via `cloudpickle`/`joblib`) | Holds `Backtesting`, `HyperOptAuto`, loss function from `HyperOptLossResolver`; `INITIAL_POINTS = 30`; `MAX_LOSS = 100000`; early-stop (`config["early_stop"]`, warning when < 20% of total epochs) | Generic |
| H3 | Optuna sampler — `optuna_samplers_dict` | `freqtrade/optimize/hyperopt/hyperopt_optimizer.py` | (b) | Sampler name from config | Optuna sampler object | `TPESampler`, `GPSampler`, `CmaEsSampler`, `NSGAIISampler`, `NSGAIIISampler`, `QMCSampler`; plus `BestValueStagnationEvaluator` + `Terminator` (Optuna) for early termination | Generic |
| H4 | `HyperOptAuto` (class) — `get_available_spaces()`, `get_indicator_space(space)`, `generate_roi_table(params)`, `roi_space()`, `stoploss_space()`, `trailing_space()`, `max_open_trades_space()`, `generate_trailing_params(params)` | `freqtrade/optimize/hyperopt/hyperopt_auto.py` | (b) | Strategy (`IStrategy` + `HyperStrategyMixin`) | Search space per space | Delegates to the `HyperOpt` class inside the strategy or the default `IHyperOpt`; spaces: `buy/sell/enter/exit/protection` (+ roi, stoploss, trailing, max_open_trades) | Generic |
| H5 | `IHyperOpt` (interface) + `HyperoptTools` / `HyperoptStateContainer` / `hyperopt_serializer` | `freqtrade/optimize/hyperopt/hyperopt_interface.py`, `freqtrade/optimize/hyperopt_tools.py` | (b) | — | — | Hyperopt contract & utilities (space check `HyperoptTools.has_space(config, "sell")`, result serialisation) | Generic |
| H6 | `HyperoptOutput` (streaming) | `freqtrade/optimize/hyperopt/hyperopt_output.py` | (b) | Epoch results | Table/log output | Displays hyperopt progress & results (streaming) | Generic |
| H7 | `HyperoptStateContainer`, `HyperoptState` | `freqtrade/optimize/hyperopt/hyperopt_tools.py`, `freqtrade/enums/hyperoptstate.py` | (b) | — | State (`STARTUP`, …) | Hyperopt state machine | Generic |
| H8 | `ft_CategoricalDistribution`, `ft_IntDistribution`, `ft_FloatDistribution` (+ `DimensionProtocol`) | `freqtrade/optimize/space/optunaspaces.py` | (b) | `(categories/low/high, name)` | Named Optuna distribution | Optuna search-space distributions with parameter names (so results can be mapped back to strategy parameters) | Generic |
| H9 | `Dimension`, `SKDecimal` | `freqtrade/optimize/space/decimalspace.py`, `freqtrade/optimize/space/optunaspaces.py` (imported by `hyperopt_optimizer.py`) | (b) | Low/high bounds, decimals | Search-space dimension | Decimal space (for parameters such as RSI threshold, ROI) | Generic |
| H10 | `HyperoptEpochFilters` | `freqtrade/optimize/hyperopt/hyperopt_epoch_filters.py` | (b) | Epoch results | Passing/failing epochs | Hyperopt epoch filter (details not read in this pass) | Generic |

#### Hyperopt loss functions — `freqtrade/optimize/hyperopt_loss/` (all (b), all implement `IHyperOptLoss.hyperopt_loss_function(*, results, trade_count, min_date, max_date, config, processed, backtest_stats, starting_balance, **kwargs) -> float`; **smaller is better**)

| # | Class | File | Loss formula (small value = good) | Notes |
|---|---|---|---|---|
| L1 | `ShortTradeDurHyperOptLoss` (**default**, alias `DefaultHyperOptLoss`) | `hyperopt_loss_short_trade_dur.py` | `trade_loss + profit_loss + duration_loss`; `trade_loss = 1 − 0.25·exp(−(trade_count−600)²/10^5.8)` (target 600 trades), `profit_loss = max(0, 1 − total_profit_ratio/3.0)` (`EXPECTED_MAX_PROFIT = 3.0`), `duration_loss = 0.4·min(avg_trade_duration_minutes/300, 1)` (max 300 minutes). Weights: 0.4 duration, 0.25 avoiding trade losses, 1.0 profit vs expectation | **Default** — caution: the constants 600 trades / 300 minutes / profit 3.0 are crypto-intraday assumptions; for daily stocks they must be recalculated |
| L2 | `SharpeHyperOptLoss` | `hyperopt_loss_sharpe.py` | `−calculate_sharpe(results, min_date, max_date, starting_balance)` | Maximise Sharpe |
| L3 | `SortinoHyperOptLoss` | `hyperopt_loss_sortino.py` | `−calculate_sortino(...)` | Maximise Sortino (only penalises downside) |
| L4 | `CalmarHyperOptLoss` | `hyperopt_loss_calmar.py` | `−calculate_calmar(...)` | Maximise Calmar (return / max drawdown) |
| L5 | `MaxDrawDownHyperOptLoss` | `hyperopt_loss_max_drawdown.py` | `−total_profit_abs / max_drawdown.drawdown_abs` (when no drawdown: `−total_profit`) | Drawdown-weighted profit |
| L6 | `ProfitDrawDownHyperOptLoss` | `hyperopt_loss_profit_drawdown.py` | `−(total_profit − relative_drawdown × total_profit × (1 − 0.075))`, `DRAWDOWN_MULT = 0.075` (small number = penalises drawdown harder) | Profit minus drawdown penalty |
| L7 | `MultiMetricHyperOptLoss` | `hyperopt_loss_multi_metric.py` | `−(profit_draw × log(profit_factor + 1.0) × log(min(expectancy_ratio,10) + 2.0) × log(1.2 + winrate) × trade_count_penalty)`; `DRAWDOWN_MULT = 0.055`, `TARGET_TRADE_AMOUNT = 50` (penalty when trades < 50), profit factor = winning profit / |losses| | Combines profit + drawdown + profit factor + expectancy + winrate + trade count |
| L8 | `OnlyProfitHyperOptLoss` | `hyperopt_loss_onlyprofit.py` | `−total_profit_abs` | Only absolute profit — most prone to overfitting, do not make it the default |
| L9 | `SharpeDailyHyperOptLoss` | `hyperopt_loss_sharpe_daily.py` | (file listed; formula not read in detail in this pass — analogue of L2 but computed daily) | Daily Sharpe variant |
| L10 | `SortinoDailyHyperOptLoss` | `hyperopt_loss_sortino_daily.py` | (file listed; daily analogue of L3) | Daily Sortino variant |
| L11 | `MaxDrawDownPerPairHyperOptLoss` | `hyperopt_loss_max_drawdown_per_pair.py` | (file listed; per-pair analogue of L5) | Drawdown per pair |
| L12 | `MaxDrawDownRelativeHyperOptLoss` | `hyperopt_loss_max_drawdown_relative.py` | (file listed; relative analogue of L5) | Relative drawdown |
| L13 | `IHyperOptLoss` (interface) | `hyperopt_loss_interface.py` | Contract `hyperopt_loss_function()` (abstract, static) | All loss functions must follow it; custom user loss functions (template `templates/sample_hyperopt_loss.py`) use this contract |

**Overfitting warning (from `03-freqtrade.md` §8.1):** hyperopt tests many parameters on the same data → parameters that are "good by chance". MyStockApp must: (a) separate in-sample/out-of-sample data or walk-forward, (b) report the number of epochs & loss function used, (c) not present hyperopt results as a promise of profit.

### 2.4 FreqAI / ML — `freqtrade/freqai/`

| # | Name | File | Type | Input | Output | What it computes/processes | Generic? |
|---|---|---|---|---|---|---|---|
| F1 | `IFreqaiModel` (class, ABC) — `__init__(config)`, `start(dataframe, metadata, strategy)`, `start_live(...)` | `freqtrade/freqai/freqai_interface.py` | (b) | `freqai` config (identifier, feature_parameters, model_training_parameters, data_split_parameters), strategy DataFrame, pair metadata | DataFrame + predictions (columns `&-label`, `do_predict`, label mean/std per training period) | ML orchestration: training queue per pair, training thread separate from inferencing/trading, `continual_learning`, optional PCA (disabled with continual learning), optional TensorBoard, models saved to disk (crash-resilient), `max_system_threads = cpu×2−2` | Generic |
| F2 | `FreqaiDataKitchen` (class) — `make_train_test_datasets(filtered_df, labels)`, `filter_features(df, features, labels, training_filter)`, `fit_labels()`, `find_features(df)`, `split_timerange(full, train_days, backtest_days)`, `create_fulltimerange(timerange, train_days)`, `set_weights_higher_recent(n)` | `freqtrade/freqai/data_kitchen.py` | (b) | Full-history DataFrame per pair, feature list (`%`-prefixed) & label list (`&`-prefixed) | `data_dictionary`: train/test features, labels, weights; `feature_pipeline` & `label_pipeline` (datasieve `Pipeline`, `SKLearnWrapper`, `MinMaxScaler`) | ML data pipeline per pair: train/test split (default `test_size = 0.1`, `shuffle = False`), higher weight for more recent data when `weight_factor > 0`, feature/label normalisation, NaN handling, outlier removal (datasieve), dimensionality reduction (PCA), training vs backtesting timerange split | Generic |
| F3 | `FreqaiDataDrawer` | `freqtrade/freqai/data_drawer.py` | (b) | Model path, pair metadata | Model & metadata from disk | Storage/loading of models & global metadata per pair (used by `IFreqaiModel.dd`) | Generic |
| F4 | `BaseRegressionModel.train(unfiltered_df, pair, dk)` / `.predict(unfiltered_df, dk)` | `freqtrade/freqai/base_models/BaseRegressionModel.py` | (b) | DataFrame + `FreqaiDataKitchen` | Trained model / `(pred_df, do_predict: ndarray 0/1)` | Train: filter features/labels → split → `feature_pipeline.fit_transform` + `label_pipeline.fit_transform` → `fit(dd, dk)`; Predict: filter prediction features → `model.predict` → `do_predict` = 0 on discarded rows (NaN) or uncertain rows (PCA/DI index) | Generic |
| F5 | `BaseClassifierModel` (+ `FreqaiMultiOutputClassifier`, `FreqaiMultiOutputRegressor`) | `freqtrade/freqai/base_models/BaseClassifierModel.py`, `FreqaiMultiOutputClassifier.py`, `FreqaiMultiOutputRegressor.py` | (b) | Same as F4, class labels (string) | Class predictions / multi-output | Classification & multi-target variants of F4 | Generic |
| F6 | `BasePyTorchModel`, `BasePyTorchRegressor`, `BasePyTorchClassifier` | `freqtrade/freqai/base_models/BasePyTorch*.py` | (b) | DataFrame + DataKitchen | Trained PyTorch model | PyTorch base classes (training loop in `freqtrade/freqai/torch/PyTorchModelTrainer.py`, `PyTorchTrainerInterface.py`, data conversion `PyTorchDataConvertor.py`, dataset `torch/datasets.py`) | Generic (heavy: torch/GPU) |
| F7 | `LightGBMRegressor.fit(data_dictionary, dk)` (+ `LightGBMClassifier`, `LightGBMRegressorMultiTarget`, `LightGBMClassifierMultiTarget`) | `freqtrade/freqai/prediction_models/LightGBMRegressor.py` (+ similar files) | (b) | `data_dictionary` (train/test features, labels, weights), `model_training_parameters` | Trained `LGBMRegressor` model | `LGBMRegressor(**model_training_parameters).fit(X, y, eval_set, sample_weight, init_model, callbacks=[LightGBMCallback])`; supports `init_model` (continual learning) | Generic |
| F8 | `XGBoostRegressor` / `XGBoostClassifier` / `XGBoostRFRegressor` / `XGBoostRFClassifier` (+ MultiTarget) | `freqtrade/freqai/prediction_models/XGBoost*.py` | (b) | Same as F7 | Trained XGBoost / RandomForest (XGBoost RF) model | XGBoost variants of F7 | Generic |
| F9 | `SKLearnRandomForestClassifier` | `freqtrade/freqai/prediction_models/SKLearnRandomForestClassifier.py` | (b) | Same as F7 | RandomForest model (sklearn) | RandomForest classification | Generic |
| F10 | `PyTorchMLPRegressor` / `PyTorchMLPClassifier` / `PyTorchTransformerRegressor` | `freqtrade/freqai/prediction_models/PyTorchMLP*.py`, `PyTorchTransformerRegressor.py` (+ `freqtrade/freqai/torch/PyTorchMLPModel.py`, `PyTorchTransformerModel.py`) | (b) | DataFrame + DataKitchen | Trained MLP / Transformer model | Deep learning: MLP & Transformer for time series | Generic (heavy) |
| F11 | `ReinforcementLearner` (+ `ReinforcementLearner_multiproc`) | `freqtrade/freqai/prediction_models/ReinforcementLearner.py` | (b) | Feature DataFrame + prices, `rl_config` | Trained RL agent (stable-baselines3) | RL: trains an agent on the environment (§2.4-RL) | Generic (heaviest; defer — §5) |
| F12 | `BaseEnvironment` (gymnasium `gym.Env`) — `__init__(df, prices, reward_kwargs, window_size=10, fee=0.0015, can_short, ...)`, `reset_env(...)` | `freqtrade/freqai/RL/BaseEnvironment.py` | (b) | Feature DataFrame, price DataFrame, `rl_config` (`max_training_drawdown_pct` default 0.8 → reset when drawdown > 80%) | State/observation, reward, done | RL environment: observation window, fee per interaction, positions (Long/Short/Neutral), reset when drawdown exceeds the limit; `add_state_info` not available during backtesting | Generic + adaptation (fee 0.0015 & short are crypto assumptions) |
| F13 | `Base3ActionRLEnv` / `Base4ActionRLEnv` / `Base5ActionRLEnv`, `BaseActions` (Neutral/Long_enter/Long_exit/Short_enter/Short_exit) | `freqtrade/freqai/RL/Base3ActionRLEnv.py`, `Base4ActionRLEnv.py`, `Base5ActionRLEnv.py` | (b) | Same as F12 | 3/4/5-action variants | RL action-space variants (3 actions = simple neutral/long/short; 5 actions = separate long & short enter/exit) | Crypto-specific (short) / Generic when long-only |
| F14 | `BaseReinforcementLearningModel` | `freqtrade/freqai/RL/BaseReinforcementLearningModel.py` | (b) | RL model + environment | Trained agent | RL model base class (used by F11) | Generic (heavy) |
| F15 | TensorBoard — `TensorboardCallback`, `LightGBMCallback`, `base_tensorboard.py`, `tensorboard.py` | `freqtrade/freqai/tensorboard/` | (b) | Training logs | TensorBoard logs | Training-metrics logging for visualisation | Generic |

#### FreqAI features & labels (concrete example — `freqtrade/templates/FreqaiExampleStrategy.py`)

| Strategy function | Input → Output | Features/labels created |
|---|---|---|
| `feature_engineering_expand_all(dataframe, period, metadata)` | DataFrame → DataFrame | Per period: `%-rsi-period`, `%-mfi-period`, `%-adx-period`, `%-sma-period`, `%-ema-period`, Bollinger (`bb_lower/middle/upper`), `%-bb_width-period`, `%-close-bb_lower-period`, `%-roc-period`, `%-relative_volume-period` (volume / rolling mean). One feature is automatically expanded into `indicator_periods_candles × include_timeframes × include_shifted_candles × include_corr_pairs` features. |
| `feature_engineering_expand_basic(dataframe, metadata)` | DataFrame → DataFrame | `%-pct-change` (close pct_change), `%-raw_volume`, `%-raw_price`. |
| `feature_engineering_standard(dataframe, metadata)` | DataFrame → DataFrame | Final features that are not expanded, e.g. `%-day_of_week` (1–7), `%-hour_of_day` (0–23). **For stocks: `hour_of_day` is not relevant (the exchange is closed); replace with exchange-calendar features (trading day, earnings date, etc.).** |
| `set_freqai_targets(dataframe, metadata)` | DataFrame → DataFrame | Label `&-s_close` = average close `label_period_candles` ahead / current close − 1 (forward return, using `shift(-label_period_candles)` — **this is the legitimate lookahead for training labels, not for signals**). Classification variant (commented out): `&s-up_or_down` = up/down; multi-target: `&-s_range` (forward max−min). |
| `populate_indicators()` (FreqAI) | DataFrame → DataFrame | Only `self.freqai.start(dataframe, metadata, self)` — all indicators come from `feature_engineering_*()`. |
| `populate_entry_trend()` / `populate_exit_trend()` (FreqAI) | Prediction DataFrame → signals | Long entry when `do_predict == 1` and `&-s_close > 0.01`; short entry when `do_predict == 1` and `&-s_close < -0.01`; long exit when `do_predict == 1` and `&-s_close < 0`; short exit when `> 0`. The ±1% thresholds are examples, not universal constants. |

**FreqAI limitations (from `03-freqtrade.md` §5):** cannot be combined with a dynamic `VolumePairList` (the pairlist must be constant so training data is ready at the start); the example strategy is stated to be **"not for production"**.

### 2.5 Indicators & strategies — `freqtrade/strategy/`, `freqtrade/templates/sample_strategy.py`

| # | Name | File | Type | Input | Output | What it computes/processes | Generic? |
|---|---|---|---|---|---|---|---|
| S1 | `IStrategy` (class, ABC + `HyperStrategyMixin`) — `INTERFACE_VERSION = 3` | `freqtrade/strategy/interface.py` | (b) | Config, DataProvider, Wallets | Strategy contract | Attributes: `minimal_roi` (dict minutes→ROI), `stoploss`, `max_open_trades`, `timeframe`, `trailing_stop*`, `can_short`, `order_types`, `order_time_in_force`, `process_only_new_candles`, `use_exit_signal`, `exit_profit_only`, `exit_profit_offset`, `ignore_roi_if_entry_signal`, `position_adjustment_enable`, `max_entry_position_adjustment`, `startup_candle_count`, `protections`, `plot_config` | Generic (except `can_short`, leverage) |
| S2 | `populate_indicators(dataframe, metadata)` (abstract) | `freqtrade/strategy/interface.py` | (b) | OHLCV DataFrame + pair metadata | DataFrame + indicator columns | Required in every strategy: computes all indicators used by signals | Generic |
| S3 | `populate_entry_trend(dataframe, metadata)` (abstract) | `freqtrade/strategy/interface.py` | (b) | DataFrame with indicators | DataFrame + columns `enter_long`/`enter_short` (=1) + `enter_tag` | Required: entry rules as boolean conditions over indicators | Generic |
| S4 | `populate_exit_trend(dataframe, metadata)` (abstract) | `freqtrade/strategy/interface.py` | (b) | DataFrame with indicators | DataFrame + columns `exit_long`/`exit_short` (=1) | Required: exit rules | Generic |
| S5 | Risk callbacks — `custom_exit()`, `custom_stoploss()`, `custom_entry_price()`, `custom_exit_price()`, `confirm_trade_entry()`, `confirm_trade_exit()`, `adjust_trade_position()`, `adjust_order_price()`, `check_entry_timeout()`, `check_exit_timeout()`, `order_filled()`, `leverage()`, `custom_stake_amount()`, `bot_start()`, `bot_loop_start()` | `freqtrade/strategy/interface.py` | (b) | Running trade/order + DataFrame | bool / price / amount / action | Optional callbacks called by the bot loop & backtest at decision moments (see flow B4); `confirm_trade_entry()` example in FreqaiExampleStrategy: reject entry when price > last close × 1.0025 (long) | Generic (except `leverage()`) |
| S6 | `informative_pairs()` + decorator `@informative` + `merge_informative_pair()` | `freqtrade/strategy/interface.py`, `freqtrade/strategy/informative_decorator.py`, `freqtrade/strategy/strategy_helper.py` | (b) | Pair + other timeframe | Combined DataFrame | Merges informative timeframes/pairs (e.g. 1h trend for a 5m strategy) into the main DataFrame | Generic |
| S7 | `HyperStrategyMixin` — `enumerate_parameters(space)`, `ft_set_special_params_from_file()`, `ft_load_hyper_params(hyperopt)` | `freqtrade/strategy/hyper.py` | (b) | Class-level parameters | Per-instance parameters | Copies parameters so they do not leak between strategies; loads parameters from hyperopt result file / API; priority: API > file > definition > default | Generic |
| S8 | Hyperopt parameters — `IntParameter`, `DecimalParameter`, `CategoricalParameter`, `BooleanParameter`, `RealParameter` (base `BaseParameter`, `NumericParameter`) | `freqtrade/strategy/parameters.py` (imported by `strategy/hyper.py`) | (b) | `(low, high, default, space, optimize, load)` | Parameter value + search space | Declares parameters that hyperopt can optimise, grouped per space (`buy/sell/roi/stoploss/trailing/...`) | Generic |
| S9 | `strategy_safe_wrapper`, `StrategyResultValidator` | `freqtrade/strategy/strategy_wrapper.py`, `freqtrade/strategy/strategy_validation.py` | (b) | Strategy function | Validated result / caught error | Wraps strategy calls so an error does not kill the bot; validates strategy results (required columns, etc.) | Generic |
| S10 | `SampleStrategy.populate_indicators()` — **active** indicators | `freqtrade/templates/sample_strategy.py` | (b) | 5m OHLCV DataFrame | DataFrame + indicators | **Active:** ADX (`ta.ADX`), RSI (`ta.RSI`), Stochastic Fast (`ta.STOCHF` → `fastd/fastk`), MACD (`ta.MACD` → `macd/macdsignal/macdhist`), MFI (`ta.MFI`), Bollinger Bands 20/2 (`qtpylib.bollinger_bands` over typical price → `bb_lower/middle/upper`, `bb_percent`, `bb_width`), SAR (`ta.SAR`), TEMA 9 (`ta.TEMA`), Hilbert SineWave (`ta.HT_SINE` → `htsine/htleadsine`). **Commented out (inactive, but available as examples):** PLUS_DM/DI, MINUS_DM/DI, AROON, Awesome Oscillator, Keltner Channel, ULTOSC, CCI, Fisher RSI, Stochastic Slow, ROC, EMA/SMA 3–100, weighted Bollinger, candlestick patterns (CDLHAMMER, CDLENGULFING, CDLMORNINGSTAR, etc.), Heikin Ashi | Generic (all TA-Lib/`technical`/`qtpylib` indicators apply to stocks) |
| S11 | `SampleStrategy.populate_entry_trend()` / `populate_exit_trend()` | `freqtrade/templates/sample_strategy.py` | (b) | DataFrame with indicators | Signals | Long entry: RSI crossed above `buy_rsi` (IntParameter 1–50, default 30) **and** TEMA ≤ BB middle **and** TEMA rising **and** volume > 0. Short entry: RSI crossed above `short_rsi` (51–100, default 70) **and** TEMA > BB middle **and** TEMA falling. Long exit: RSI crossed above `sell_rsi` (50–100, default 70) **and** TEMA > BB middle **and** TEMA falling. Short exit: RSI crossed above `exit_short_rsi` (1–50, default 30) **and** TEMA ≤ BB middle **and** TEMA rising. `startup_candle_count = 200`, `minimal_roi = {"60": 0.01, "30": 0.02, "0": 0.04}`, `stoploss = -0.10`, `timeframe = "5m"` | Generic (short not used in MyStockApp v1) |
| S12 | Helpers — `stoploss_from_absolute()`, `stoploss_from_open()`, `merge_informative_pair()` | `freqtrade/strategy/strategy_helper.py` | (b) | Price / DataFrame | Stoploss value / combined DataFrame | Strategy utilities (exported to strategy templates) | Generic |

### 2.6 Result analysis — `freqtrade/data/btanalysis/`, `freqtrade/data/entryexitanalysis.py`, `freqtrade/optimize/analysis/`

| # | Name | File | Type | Input | Output | What it computes/processes | Generic? |
|---|---|---|---|---|---|---|---|
| A1 | `LookaheadAnalysis` (class) — `analyze_indicators(full_vars, cut_vars, pair)`, `prepare_data(varholder, pairs)`, `get_result(backtesting, processed)` (static) | `freqtrade/optimize/analysis/lookahead.py` | (b) | Config, strategy object, full vs truncated DataFrame | `Analysis`: `total_signals`, `false_entry_signals`, `false_exit_signals`, `false_indicators: list[str]`, `has_bias: bool` | **Lookahead-bias detection:** compares indicators computed from full data vs data truncated at one point in time (`cut_df.compare(full_df)`); when a column differs → that indicator uses future data. Also re-runs the backtest on truncated data and checks whether signals appear at the examined timestamp (`report_signal()`) | Generic — **must be imitated by MyStockApp** |
| A2 | `RecursiveAnalysis` (class) — `analyze_indicators()`, `analyze_indicators_lookahead()` | `freqtrade/optimize/analysis/recursive.py` | (b) | Config (`startup_candle`: [199, 399, 499, 999, 1999]), strategy object | `dict_recursive: dict[indicator, dict[startup_candle, diff]]` | **Recursive-formula detection:** compares the last row of indicators computed with different `startup_candle` values; when the value changes with the startup candle count → the indicator is recursive (e.g. an EMA whose seed depends on history length) and its results are unstable. `is_number()` for numeric validation | Generic — **must be imitated by MyStockApp** |
| A3 | `BaseAnalysis`, `VarHolder` | `freqtrade/optimize/analysis/base_analysis.py` | (b) | Config, strategy object | Analysis variable containers | Base class for A1/A2: prepares `VarHolder` (full & partial indicators per pair) | Generic |
| A4 | `lookahead_helpers.py`, `recursive_helpers.py` (`RecursiveAnalysisSubFunctions.calculate_config_overrides()`, `.initialize_single_recursive_analysis()`) | `freqtrade/optimize/analysis/lookahead_helpers.py`, `recursive_helpers.py` | (b) | Config | Config overrides & analysis instance | Helpers for A1/A2; also used by `api_analysis.py` to run analysis via REST | Generic |
| A5 | `load_backtest_data()`, `load_backtest_stats()`, `load_backtest_analysis_data()`, `get_backtest_result()`, `get_backtest_resultlist()`, `get_backtest_market_change()`, `get_backtest_wallet_change()`, `load_and_merge_backtest_result()`, `delete_backtest_result()`, `update_backtest_metadata()`, `backtest_strategy_dir()` (context manager), `load_file_from_zip()` | `freqtrade/data/btanalysis/bt_fileutils.py` (+ `__init__.py`) | (b) | Saved result files `.zip`/`.json` in `user_data/backtest_results/` | Trades DataFrame / statistics / market-change / wallet | Loading & merging saved backtest results; `BT_DATA_COLUMNS` (trade columns: `pair, stake_amount, amount, open/close_date, open/close_rate, fee_open/close, trade_duration, profit_ratio/abs, exit_reason, stop_loss_*, min/max_rate, is_open, enter_tag, leverage, is_short, open/close_timestamp, orders, funding_fees`) | Generic (columns `leverage`, `funding_fees`, `is_short` are crypto-specific) |
| A6 | `find_existing_backtest_stats()`, `trade_list_to_dataframe()`, `get_tick_size_over_time()` | `freqtrade/data/btanalysis/` (imported by `backtesting.py`) | (b) | Trade list / DataFrame | DataFrame / statistics | Conversion & lookup of existing backtest statistics; tick size over time (for price precision) | Generic |
| A7 | `historic_precision.py`, `trade_parallelism.py` | `freqtrade/data/btanalysis/historic_precision.py`, `trade_parallelism.py` | (b) | Historical data / trades | Historical precision / trade parallelism | Historical price-precision analysis & count of concurrently running trades (details not read in this pass) | Generic |
| A8 | Entry/exit analysis — `_process_candles_and_indicators(pairlist, strategy, trades, signal_candles)`, `_analyze_candles_and_indicators(pair, trades, signal_candles)`, `_do_group_table_output(bigdf, glist, csv_path)` | `freqtrade/data/entryexitanalysis.py` | (b) | Backtest results + signal candles | Aggregated table per `enter_reason`: `total_num_buys, wins, losses, profit_abs_wins/loss, profit_tot, wl_ratio_pct, avg_win, avg_loss, exp_ratio` | Joins each trade with the last signal candle before `open_date` (`signal_date`), then groups performance per enter-tag: which signals produce wins/losses, average win/loss, expectancy ratio per tag | Generic — **very useful for MyStockApp** (which signal reasons work) |

### 2.7 Processing REST API — `freqtrade/rpc/api_server/` (all (c); needs JWT, see `api_auth.py`; Pydantic schemas in `api_schemas.py`)

| # | Endpoint | File | Input (body/query) | Output / effect | Generic? |
|---|---|---|---|---|---|
| R1 | `POST /backtest` → `api_start_backtest(bt_settings: BacktestRequest, background_tasks)` | `api_backtest.py` | `BacktestRequest` (strategy, timeframe, timerange, `strategy_params` override, stake, etc.) | Background job (`ApiBG.jobs[job_id]`, status `running`, progress per phase `BacktestState`); forces `dry_run = True`, removes exchange credentials from config (`remove_exchange_credentials`) | Generic — **pattern that must be imitated**: backtest as a background job + progress, not a synchronous request |
| R2 | `GET /backtest` → `api_get_backtest()` | `api_backtest.py` | — | Job status + full `backtest_result` when finished; `trade_count` while running; `not_started`/`error` when not started / failed | Generic |
| R3 | `DELETE /backtest` → `api_delete_backtest()` | `api_backtest.py` | — | Resets backtest (`cleanup()`, deletes object & data) | Generic |
| R4 | `GET /backtest/abort` → `api_backtest_abort()` | `api_backtest.py` | — | Sets `bt.abort = True` (stops a running backtest) | Generic |
| R5 | `GET /backtest/history` → `api_backtest_history()` | `api_backtest.py` | — | List of `BacktestHistoryEntry` from `user_data/backtest_results/` | Generic |
| R6 | `GET /backtest/history/result?filename&strategy` | `api_backtest.py` | File name + strategy | Historical results (`load_and_merge_backtest_result`) | Generic |
| R7 | `DELETE /backtest/history/{file}`, `PATCH /backtest/history/{file}` (update notes/metadata) | `api_backtest.py` | File name (+ `BacktestMetadataUpdate`) | Updated result list | Generic |
| R8 | `GET /backtest/history/{file}/market_change`, `GET /backtest/history/{file}/{strategy}/wallet` | `api_backtest.py` | File name + strategy | Market-change (feather) / wallet history (`total_quote` per date) | Generic |
| R9 | `POST /backtest/history/{file}/{strategy}/pair_history` → `api_backtest_pair_history(payload: BacktestPairHistoryRequest)` | `api_backtest.py` | File + strategy + pair + timerange + columns | `PairHistory`: replays a pair with **the exact strategy & parameters as at backtest time** (from the ZIP, via `backtest_strategy_dir`), not the current strategy version | Generic — important for reproducibility |
| R10 | `POST /recursive_analysis` → `api_start_recursive_analysis(payload: RecursiveAnalysisRequest)` | `api_analysis.py` | Config + strategy | Background job (`BgJobStarted`); runs `RecursiveAnalysisSubFunctions` (A4) | Generic |
| R11 | `POST /lookahead_analysis` → (lookahead router in `api_analysis.py`) | `api_analysis.py` | Config + strategy | Background job; runs `LookaheadAnalysis` (A1) | Generic |
| R12 | `GET /recursive_analysis`, `GET /lookahead_analysis` (job result retrieval — routers in `api_analysis.py`) | `api_analysis.py` | job_id | Analysis results / job status | Generic |
| R13 | `POST /forceenter` (+ deprecated `POST /forcebuy`) → `force_entry(payload: ForceEnterPayload)` | `api_trading.py` | pair, price, side, ordertype, stakeamount, entry_tag, leverage | Trade forced in via `rpc._rpc_force_entry(...)` → order to the exchange (or simulation when dry-run) | **Execution — outside MyStockApp v1** (except its paper-trading version) |
| R14 | `POST /forceexit` (+ deprecated `POST /forcesell`) → `forceexit(payload: ForceExitPayload)` | `api_trading.py` | tradeid, ordertype, amount, price | `rpc._rpc_force_exit(...)` | **Execution — outside v1** |
| R15 | `POST /start`, `POST /stop`, `POST /pause` (+ `stopentry`/`stopbuy`), `POST /reload_config` | `api_trading.py` | — | `rpc._rpc_start/_stop/_pause/_reload_config` (bot control) | Generic as job control; its live execution is outside v1 |
| R16 | `GET /pair_candles?pair&timeframe&limit` + `POST /pair_candles` (`PairCandlesRequest` with column filter) → `pair_candles*()` | `api_trading.py` | Pair, timeframe, limit, columns | `PairHistory`: **strategy-analysed DataFrame** (`rpc._rpc_analysed_dataframe`) — indicators + signals, not raw OHLCV | Generic — this is the most relevant "processing API" for the MyStockApp visualisation web |
| R17 | `GET /balance`, `GET /count`, `GET /entries`, `GET /exits`, `GET /mix_tags`, `GET /performance`, `GET /profit`, `GET /profit_all`, `GET /stats`, `GET /daily`, `GET /weekly`, `GET /monthly`, `GET /status`, `GET /trades`, `GET /trade/{id}`, `GET /historic_balance` | `api_trading.py` | — / filter | Running-trade statistics (via `rpc._rpc_*`: `_rpc_trade_statistics`, `_rpc_performance`, `_rpc_enter_tag_performance`, `_rpc_timeunit_profit`, etc.) | **Pure get-info / light aggregation** — listed for comparison, not heavy processing |
| R18 | `DELETE /trades/{id}`, `DELETE /trades/{id}/open-order`, `POST /trades/{id}/reload`, `GET/POST /blacklist`, `GET /whitelist`, `GET/POST/DELETE /locks` | `api_trading.py` | tradeid / pair / lock | Delete trade, cancel open order, reload from exchange, manage blacklist/whitelist/pair-lock (`rpc._rpc_delete`, `_rpc_cancel_open_order`, `_rpc_blacklist`, `_rpc_add_lock`, etc.) | Mix of control & execution — **outside v1** except the paper version of lock/protection |
| R19 | WebSocket — `api_ws.py`, `ws/channel.py`, `ws/message_stream.py`, `ws/proxy.py`, `ws/serializer.py` | `freqtrade/rpc/api_server/api_ws.py`, `ws/` | — | Live update stream (bot status, trades, profit) to FreqUI | Generic (WebSocket pattern for the MyStockApp web) |
| R20 | `api_pair_history.py`, `api_pairlists.py`, `api_download_data.py`, `api_background_tasks.py`, `api_webserver.py`, `webserver.py`, `webserver_bgwork.py` (`ApiBG.jobs`, `ApiBG.bt`) | `freqtrade/rpc/api_server/` | — | Pair history, pairlist management, data download, background job queue, webserver mode (`freqtrade webserver` — backtesting via web) | Generic (the `ApiBG` job queue is a pattern that must be imitated) |

**REST pattern that MyStockApp must imitate:** heavy work (backtest, hyperopt, analysis) is **never synchronous** — always `POST` → job_id → `GET` status/progress → `GET` results. Freqtrade uses `BackgroundTasks` + dict `ApiBG.jobs` + `ApiBG.analysis_running` (one analysis job at a time).

### 2.8 Execution / paper-trading & processing support

| # | Name | File | Type | Input → Output | What it processes | Generic? |
|---|---|---|---|---|---|---|
| E1 | `FreqtradeBot` (class) — main loop | `freqtrade/freqtradebot.py` (per `03-freqtrade.md` §2.1–2.2; not re-read in detail in this pass) | (b) | Config, exchange, strategy | Running trades | Loop ±5 seconds: pairlist → download OHLCV → `bot_loop_start()` → `populate_*` → check orders → stoploss/ROI/exit → `adjust_trade_position()` → check slots → entry (price, leverage, stake, `confirm_trade_entry()`) |
| E2 | `Worker` — `run()` / `_worker()` | `freqtrade/worker.py` (per 03) | (b) | Config | Bot loop + heartbeat | Throttle, config reload, heartbeat/systemd |
| E3 | `Exchange` (class) — CCXT wrapper | `freqtrade/exchange/exchange.py` | (a) | Exchange config | CCXT client (`ccxt` + `ccxt.pro`) | **Get-info:** OHLCV/ticker/orderbook/balance/fee/leverage-tiers (via CCXT). **Execution:** orders to the exchange (create/cancel/fetch order, positions, leverage) — **exact method names not enumerated in this pass** (file ±4,400 lines, only the head was read); verify method names before imitating. Per-exchange adapters: `binance.py`, `bybit.py`, `kraken.py`, `okx.py`, `gate.py`, `bitget.py`, `bingx.py`, `htx.py`, `hyperliquid.py`, `kucoin.py`, etc. |
| E4 | Precision & contract utilities — `amount_to_precision()`, `price_to_precision()`, `amount_to_contract_precision()`, `amount_to_contracts()`, `contracts_to_amount()`, `market_is_active()`, `date_minus_candles()` | `freqtrade/exchange/exchange_utils.py` (exported by `exchange/__init__.py`) | (b) | Amount/price + market info | Amount/price rounded to exchange precision | **Small but important processing:** rounding to tick-size/lot-size — for stocks the analogue is: lot, price fraction (tick), rounding share counts |
| E5 | Timeframe utilities — `timeframe_to_seconds/minutes/msecs()`, `timeframe_to_next_date/prev_date()`, `timeframe_to_floor_freq()`, `timeframe_to_resample_freq()` | `freqtrade/exchange/exchange_utils_timeframe.py` | (b) | Timeframe string (`5m`, `1h`, `1d`) | Seconds/minutes/dates | Timeframe conversion — generic, but crypto `1d` = 24 hours, stocks = 1 trading day |
| E6 | `Trade`, `Order`, `LocalTrade` (backtest), `PairLocks`/`PairLock`, `WalletHistory`, `KeyValueStore`, `CustomDataWrapper`, `init_db()` | `freqtrade/persistence/models.py`, `trade_model.py`, `pairlock.py`, `wallet_history.py`, `key_value_store.py`, `custom_data.py` (per `03-freqtrade.md` §2.3; not re-read in detail in this pass) | (b) | Trade/order | DB rows SQLite/SQLAlchemy | Trade persistence: `LocalTrade.bt_trades` used by backtest & REST (`api_backtest.py` computes `trade_count` from it); `PairLock` locks a pair after a protection |
| E7 | Protections — `ProtectionManager` + protection plugins (cooldown, max drawdown, stoploss guard) | `freqtrade/plugins/protectionmanager.py`, `plugins/protections/` (per 03) | (b) | Running trades + protection config | Block entry / lock pair | Runtime risk management: pause after consecutive losses, drawdown limit, stoploss guard |
| E8 | Pairlist pipeline — `PairListManager` + filters (`VolumePairList`, `AgeFilter`, `PrecisionFilter`, `PriceFilter`, `SpreadFilter`, `RangeStabilityFilter`, `VolatilityFilter`, `PerformanceFilter`, `DelistFilter`, `ShuffleFilter`, `OffsetFilter`, `PercentChangePairList`, `MarketCapPairList`, ...) | `freqtrade/plugins/pairlistmanager.py`, `plugins/pairlist/` (per 03) | (b) | Pair universe + filter config | Whitelisted pairs allowed to trade | Universe-selection pipeline — stock screener pattern (replace crypto volume → stock volume & market cap) |
| E9 | `Wallets` + `get_dry_run_wallet()` | `freqtrade/wallets.py`, `freqtrade/util/dry_run_wallet.py` | (b) | Config (`dry_run_wallet`, e.g. 1000) | Virtual balance | **Dry-run / paper trading:** simulated balance, no order to the exchange when `dry_run=True` |
| E10 | `DataProvider` — `get_analyzed_dataframe(pair, timeframe)`, `orderbook(pair, ...)`, `historic_ohlcv(...)` | `freqtrade/data/dataprovider.py` (used by `FreqaiExampleStrategy.confirm_trade_entry()` & `IFreqaiModel`) | (b)/(a) | Pair + timeframe | Analysed DataFrame / order book | Data access for strategies: processed DataFrame + (live) order book — order book is get-info (a), analysed DataFrame is a processing result (b) |
| E11 | Data converters — `ohlcv_to_dataframe(ohlcv, timeframe, pair, fill_missing, drop_incomplete)`, `clean_ohlcv_dataframe(...)`, `trim_dataframe()`, `trim_dataframes()`, `reduce_dataframe_footprint()`, `trades_dict_to_list()`, `trades_list_to_df()`, `trades_df_remove_duplicates()`, `populate_dataframe_with_trades()` | `freqtrade/data/converter/converter.py` (+ `orderflow.py`, `trade_converter.py`, `trade_converter_kraken.py`) | (b) | Raw OHLCV list (CCXT) / raw trades | Clean DataFrame | **Data processing:** list → DataFrame conversion, fill missing candles (fill-up), drop the last incomplete candle, deduplication, reduce memory footprint; `trade_converter` converts raw trades → OHLCV |
| E12 | `fiat_convert.py` / `util/coin_gecko.py` | `freqtrade/rpc/fiat_convert.py` | (a) | Profit in stake currency | Profit in fiat (via CoinGecko) | P/L conversion to fiat — for MyStockApp: P/L in USD (no CoinGecko needed) |
| E13 | Liquidation — `update_liquidation_prices()` | `freqtrade/leverage/liquidation_price.py` (imported by `backtesting.py`) | (b) | Leveraged position | Liquidation price | **Crypto-specific (futures)** — discard for MyStockApp v1 |
| E14 | Plotting — `plotting.py` | `freqtrade/plot/plotting.py` (per 03) | (b) | Backtest results + DataFrame | Plotly charts | Visualisation of candles + indicators + entry/exit markers |

### 2.9 Pure get-info (comparison — NOT processing, listed so it is not confused)

| Name | File | Notes |
|---|---|---|
| `Exchange` get-info: `fetch_ohlcv` / `get_historic_ohlcv`, `fetch_ticker`, order book, `get_fee`, balance | `freqtrade/exchange/exchange.py` via CCXT | Fetches market & account data; computes nothing |
| `history.load_data()`, feather/JSON/Parquet/Arrow handlers | `freqtrade/data/history/` | Loads OHLCV from disk |
| `download-data`, `convert-data`, `trades-to-ohlcv` (CLI) | `freqtrade/commands/data_commands.py` | Downloads & converts data formats |
| `GET /balance`, `/trades`, `/status`, `/performance`, `/profit` | `freqtrade/rpc/api_server/api_trading.py` | Reads status (light aggregation, see R17) |
| Telegram `/status`, `/profit`, `/balance`, `/daily` | `freqtrade/rpc/telegram.py` | Reads status via RPC |
| CoinGecko price | `freqtrade/util/coin_gecko.py` | Fiat price |

---

## 3) Detail per important function

### 3.1 Backtesting — per-candle evaluation order & what is computed

1. **Load data** (`load_bt_data()`): OHLCV per pair + startup candles; reject dynamic pairlists (B9).
2. **Once per pair:** `bot_start()` → `populate_indicators()` (all indicators; with FreqAI, `freqai.start()` trains/predicts first) → `populate_entry_trend()` / `populate_exit_trend()` (signal columns `enter_long/exit_long/enter_short/exit_short` + `enter_tag/exit_tag`).
3. **Per-candle loop** (B3/B4): check order timeouts → `adjust_order_price()` → entry signals (`confirm_trade_entry()`, `custom_entry_price()`, `leverage()`, `custom_stake_amount()`) → `order_filled()` → check exits: exit-signal → stoploss → ROI → trailing stoploss → `custom_exit()` / `custom_stoploss()` / `custom_exit_price()` → `adjust_trade_position()` (increase/decrease position).
4. **Compute report** (`generate_backtest_stats()`): from the trades DataFrame (columns `BT_DATA_COLUMNS`, A5) compute all metrics in §2.2 + breakdown per period + per pair + per enter-tag/exit-reason/mix-tag + wallet stats (including unrealized).
5. **Save** (`store_backtest_results()`): reproducible ZIP + run-ID cache (B10).

### 3.2 Hyperopt — how one epoch works

1. The Optuna sampler (H3) proposes one parameter combination from the space (H8/H9, defined by the strategy via `Int/Decimal/CategoricalParameter`, S8).
2. `HyperOptimizer` runs **one full backtest** (B4) with those parameters.
3. A loss function (L1–L12) scores the backtest result → a single loss number; Optuna uses that number to propose the next combination (TPE = probabilistic model over previous results; CMA-ES = evolution; NSGA-II/III = multi-objective).
4. Each epoch is saved (`_save_result()`); the best epoch is tracked (`current_best_epoch`, `current_best_loss`).
5. Early-stop: stops when `early_stop` epochs pass without improvement (warning when < 20% of total epochs).

### 3.3 FreqAI — train/predict pipeline

1. The strategy defines features (`%`-prefixed, `feature_engineering_*`) & labels (`&`-prefixed, `set_freqai_targets` — labels look ahead with `shift(-n)`, legitimate for training).
2. `FreqaiDataKitchen`: collect full history → `filter_features()` → `make_train_test_datasets()` (split, default test 10%, no shuffle) → normalisation pipeline (`feature_pipeline`/`label_pipeline`, datasieve + `MinMaxScaler`) → `BaseRegressionModel.train()` → `fit()` of the specific model (LightGBM/XGBoost, etc.).
3. `predict()`: filter features → predict → `do_predict` (0 = discard: NaN / uncertain).
4. Live: training in a **separate thread** (`IFreqaiModel._threads`); models saved to disk (`FreqaiDataDrawer`); periodic retraining (`train_period_days` / `backtest_period_days` in `split_timerange()`); FreqAI backtesting emulates periodic retraining on historical data.
5. The strategy uses predictions as signal conditions (`do_predict == 1` and `&-s_close > 0.01`).

### 3.4 Lookahead & recursive — why these two analyses matter

- **Lookahead:** an indicator that "leaks" by using future data will look perfect in backtesting but fail live. Freqtrade detects it by computing indicators twice (full data vs truncated data) and comparing them (`DataFrame.compare()`).
- **Recursive:** a recursive indicator (e.g. EMA) has a value that depends on how many startup candles were given. Freqtrade detects it by computing indicators with `startup_candle` = 199/399/499/999/1999 and seeing whether the last row changes.
- MyStockApp must have both before allowing a user strategy to be used for paper-trading.

### 3.5 REST backtest as a background job — call sequence

`POST /backtest` (R1, body `BacktestRequest` + optional `strategy_params`) → response `{"status": "running", "progress": 0, "step": "startup"}` + internal job_id → poll `GET /backtest` (R2) → when finished: full `backtest_result` → `GET /backtest/history` (R5) for older results → `POST /backtest/history/{file}/{strategy}/pair_history` (R9) to replay one pair with historical parameters.

---

## 4) What does NOT exist / limitations (especially crypto vs US stocks)

| # | Limitation | Evidence / location | Impact for MyStockApp |
|---|---|---|---|
| 1 | **No stock/broker connector.** The only data source is crypto exchanges via CCXT. | `freqtrade/exchange/` (only crypto exchange adapters); `03-freqtrade.md` §6 | Must build its own stock data layer (e.g. Yahoo Finance / US stock provider + paper-trading broker); do not use CCXT |
| 2 | **No concept of exchange hours, holidays, lots, dividends, corporate actions, suspension/halt, earnings.** The market is assumed 24/7. | Entire codebase; timeframe `1d` = 24 hours; `calculate_*` uses factor 365 | Add NYSE/NASDAQ exchange calendar, corporate actions (splits/dividends adjusting prices), and overnight gaps; metrics annualisation factor becomes 252, not 365 |
| 3 | **Backtest execution assumptions too optimistic for stocks:** orders always fill within the candle high/low range, no slippage, entry at open, exit-signal at the next candle's open. | `03-freqtrade.md` §4; `optimize/backtesting.py` | Add slippage, partial fills, liquidity (volume/ADV), and price gaps; state assumptions explicitly in the report |
| 4 | **Leverage / futures / short / margin / liquidation / funding fees are core features, not add-ons.** | `freqtrade/leverage/liquidation_price.py`, `enums/tradingmode.py`, `enums/marginmode.py`, `Backtesting.trading_mode/margin_mode`, `IStrategy.can_short/leverage()` | **Discard in v1.** Spot long-only first; short/margin only when there is a need & clear legal basis |
| 5 | **No multi-asset portfolio backtest / allocation optimisation.** Backtests score a strategy per pair, not portfolio weights. | `optimize/backtesting.py` (per-strategy, per-pair) | Portfolio optimisation (allocation across stocks/ETFs) must come from another repo (e.g. the TradingAgents `optimize_portfolio` pattern / FinRL) or be built separately |
| 6 | **No built-in walk-forward / purged CV.** Hyperopt optimises on a single period (overfit risk); validation is only via lookahead/recursive analysis, not time splits. | `optimize/hyperopt/` (no walk-forward module) | Add walk-forward / time train-test splits in MyStockApp; do not trust hyperopt results without out-of-sample data |
| 7 | **No multi-user / multi-tenant portfolio management.** One bot = one process + one config + one SQLite DB. | `freqtrade/worker.py`, `freqtradebot.py`, `persistence/models.py` | MyStockApp (AI agent + web) needs per-user isolation, a job queue, and a server DB — design this from the start, not bolted on later. Note: MyStockApp is personal, 1 user, so multi-tenant support is out of scope; the point here is the job queue and server-DB design, not multi-user support. |
| 8 | **A strategy is arbitrary Python code executed directly.** No sandbox. | `freqtrade/strategy/interface.py`, `resolvers/strategy_resolver.py` | In the web app, execution of user strategy code requires a sandbox + timeout + resource limits (Freqtrade does not face this because strategies are run locally by the bot owner) |
| 9 | **FreqAI is heavy & its example is "not for production".** Dependencies: torch, stable-baselines3, gymnasium, LightGBM/XGBoost, datasieve, tensorboard; not compatible with dynamic pairlists. | `freqtrade/freqai/`, `docs/freqai.md` (via 03 §5) | Phase 2; start from simple models (LightGBM/XGBoost) without RL; RL (F11–F14) deferred |
| 10 | **No fundamental-analysis API.** No financial statements, valuation (DCF/comps), news/analysts, or macro data. | Entire `freqtrade/` (no fundamental module) | Fundamental analysis comes from TradingAgents/Fincept, not from freqtrade |
| 11 | **`Exchange` execution method names not enumerated in this pass.** | `freqtrade/exchange/exchange.py` (±4,400 lines, only the head read) | Before imitating the exchange layer, read `exchange.py` specifically (or `freqtradebot.py` where it is used) and record the actual `create_order`/`cancel_order`/`fetch_order` method names |
| 12 | **Some files only listed, not read in detail:** `hyperopt_loss_sharpe_daily.py`, `hyperopt_loss_sortino_daily.py`, `hyperopt_loss_max_drawdown_per_pair.py`, `hyperopt_loss_max_drawdown_relative.py`, `hyperopt_epoch_filters.py`, `optimize_reports/bt_storage.py`, `btanalysis/historic_precision.py`, `btanalysis/trade_parallelism.py`, `freqtradebot.py`, `worker.py`, `persistence/*`, `plugins/*`. | File list above | The formulas/details of the four loss-function variants (L9–L12) and those modules are written as "file listed" — verify before using them as implementation specifications |
| 13 | **GPL-3.0-only licence.** | `pyproject.toml`, `LICENSE` (via 03 §9) | Imitate ideas/patterns/formulas, do not copy code into a closed product; if code is used, comply with the GPL |

---

## 5) Relevance for MyStockApp (P0/P1/no)

Definitions: **P0** = adopt in v1 (product core). **P1** = adopt after v1 is stable / phase 2. **No** = do not adopt (out of scope or unsuitable).

| # | Freqtrade pattern / function | Priority | Adaptation notes for US stocks & the AI agent + web model |
|---|---|---|---|
| 1 | **Backtesting engine + full metrics report** (B1–B20, M1–M17) | **P0** | Adopt the metrics package as-is (Sharpe, Sortino, Calmar, SQN, profit factor, expectancy, CAGR, drawdown, p-value, breakdown, enter-tag/exit-reason). Change: annualisation factor 365 → 252; add slippage, gaps, broker fees + tax; add explicit assumptions in the report; reproducible ZIP export |
| 2 | **Strategy contract `IStrategy`** (S1–S6, S12) | **P0** | Adopt as the MyStockApp strategy contract: `populate_indicators` → `populate_entry_trend` → `populate_exit_trend` + risk callbacks. Without `can_short`/`leverage()` in v1. Indicators from TA-Lib/`technical` apply to stocks |
| 3 | **Dry-run / paper trading as the default** (E9, B1 forces `dry_run=True` in backtest) | **P0** | $100/month virtual DCA contribution (MyStockApp decision 2026-11-27, changed from the earlier $100,000 lump-sum virtual balance); live trading locked in v1; approval gate before live |
| 4 | **REST backtest as a background job + progress** (R1–R5, R20) | **P0** | Mandatory: `POST /backtest` → job → poll status/progress → results. Do not run backtests synchronously in an HTTP request. Imitate the `ApiBG.jobs` pattern as a job queue |
| 5 | **Lookahead & recursive analysis** (A1–A4, R10–R12) | **P0** | Mandatory before a strategy is used for paper-trading; make it a validation gate in the UI (pass/fail + which indicator columns are biased) |
| 6 | **Enter-tag / exit-reason analysis** (A8, B19) | **P0** | "Which signals work" report — very useful for the AI agent to explain decisions |
| 7 | **Pair-history replay with historical parameters** (R9, R16) | **P0** | `GET /pair_candles` (analysed DataFrame) is the processing-API pattern for the MyStockApp visualisation web; historical replay guarantees reproducibility |
| 8 | **Runtime risk management: stoploss, trailing, tiered ROI, protections, pair-lock** (S5, E7, E8) | **P0** | Adopt (without leverage); cooldown protections & max-drawdown guard as portfolio risk features |
| 9 | **Pairlist pipeline as a screener** (E8) | **P1** | Adopt the chained-filter pattern for the stock universe (volume, market cap, listing age, price, volatility, performance); snapshot the universe per backtest for reproducibility |
| 10 | **Hyperopt + loss functions** (H1–H13, L1–L12) | **P1** | Adopt after backtesting is stable; run as a background job with resource limits & progress in the UI; default loss: Sharpe or Sortino (not freqtrade's default `ShortTradeDur`, whose constants are crypto-intraday); mandatory walk-forward/out-of-sample; report epochs & loss function |
| 11 | **Persistence SQLite/SQLAlchemy** (E6) | **P1** | Suitable for single-user/dev; for the web prepare PostgreSQL (or SQLite per workspace with clear limits); schema migration |
| 12 | **WebSocket live updates + FreqUI as a complement** (R19) | **P1** | Imitate the WebSocket pattern for live updates; but in MyStockApp the web is the main product, not a CLI complement — reversed from freqtrade. The web is visualisation-only (it executes no program); execution endpoints are callable only server-side by the AI agent. |
| 13 | **Converter & multi-format data handler** (E11) | **P1** | Local stock OHLCV cache (feather/Parquet); DataFrame conversion & cleaning (fill missing candles, drop incomplete candles) |
| 14 | **FreqAI LightGBM/XGBoost (without RL)** (F1–F9) | **P1** (phase 2) | Adaptive retraining, feature/label pipeline, normalisation & outlier removal; start with simple models; without dynamic pairlists; without RL |
| 15 | **FreqAI PyTorch / Transformer / RL** (F6, F10–F14) | **No (v1–v2)** | Too heavy & example "not for production"; defer until simple ML is proven |
| 16 | **Live execution to an exchange, forceenter/forceexit, leverage/futures/short** (E1–E3, R13–R15, R18) | **No (v1)** | Live trading outside v1 scope; force-orders only as paper-trading (simulation) if needed |
| 17 | **CCXT / crypto exchange adapters** (E3) | **No** | Do not use CCXT for stocks; build its own stock data/broker layer with a generic interface following the same pattern |
| 18 | **Telegram/Discord control** | **No (v1)** | Main control in the web; notifications optional later |

---

## Sources read (this pass)

- `~/workspace/MyStock/docs/reverse-engineering/03-freqtrade.md` (context; its summary is not repeated)
- `freqtrade/optimize/backtesting.py` (head + segments 181–400), `freqtrade/optimize/backtest_caching.py` (listed)
- `freqtrade/optimize/hyperopt/hyperopt.py`, `hyperopt_optimizer.py`, `hyperopt_auto.py`, `hyperopt_interface.py` (listed), `hyperopt_tools.py` (listed), `hyperopt_output.py` (listed), `hyperopt_epoch_filters.py` (listed)
- `freqtrade/optimize/hyperopt_loss/` — all 13 files (interface + 12 loss functions; 4 daily/per-pair/relative variants only listed, formulas not read in detail)
- `freqtrade/optimize/space/optunaspaces.py`, `decimalspace.py` (listed)
- `freqtrade/optimize/analysis/lookahead.py`, `recursive.py`, `base_analysis.py` (listed), `lookahead_helpers.py` (listed), `recursive_helpers.py` (listed)
- `freqtrade/optimize/optimize_reports/optimize_reports.py` (head + segments 151–830 partially), `bt_output.py` (head), `bt_storage.py` (listed)
- `freqtrade/data/metrics.py` (complete, 663 lines)
- `freqtrade/data/btanalysis/bt_fileutils.py` (head), `freqtrade/data/entryexitanalysis.py` (head + partially), `freqtrade/data/converter/converter.py` (head)
- `freqtrade/freqai/freqai_interface.py` (head), `freqtrade/freqai/data_kitchen.py` (head), `freqtrade/freqai/data_drawer.py` (listed), `freqtrade/freqai/base_models/BaseRegressionModel.py`, `freqtrade/freqai/prediction_models/LightGBMRegressor.py`, `freqtrade/freqai/RL/BaseEnvironment.py` (head); other prediction-model / base-model / RL files listed from directory listing
- `freqtrade/strategy/interface.py` (head), `freqtrade/strategy/hyper.py` (head), `freqtrade/strategy/parameters.py` (listed), `strategy_helper.py` (listed), `informative_decorator.py` (listed), `strategy_wrapper.py` (listed), `strategy_validation.py` (listed)
- `freqtrade/templates/sample_strategy.py` (complete), `freqtrade/templates/FreqaiExampleStrategy.py` (complete)
- `freqtrade/rpc/api_server/api_backtest.py` (complete), `api_analysis.py` (head), `api_trading.py` (complete), `api_pair_history.py` / `api_pairlists.py` / `api_download_data.py` / `api_background_tasks.py` / `api_ws.py` / `ws/` (listed from listing)
- `freqtrade/exchange/exchange.py` (head, 130 lines), `freqtrade/exchange/__init__.py` (complete), `exchange_utils.py` / `exchange_utils_timeframe.py` (exported in `__init__.py`)
- `freqtrade/data/dataprovider.py` (listed; used via `IFreqaiModel` & example strategies)

> **Limitations of this pass:** read-only (`muse.read` only). `exchange.py`, `backtesting.py`, `freqtradebot.py`, `worker.py`, `persistence/*`, and `plugins/*` were not read in full — claims about them in this document are sourced from `03-freqtrade.md` or marked "listed / not read in detail". The four loss-function variants (SharpeDaily, SortinoDaily, MaxDrawdownPerPair, MaxDrawdownRelative) only had their file existence noted, not their formulas.
