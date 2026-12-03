# 03 — Freqtrade — Reverse Engineering for MyStockApp

> **Status:** Planning-only document (read-only). Read from `~/workspace/MyStock/freqtrade/` — README, `pyproject.toml`, `docs/index.md`, `docs/bot-basics.md`, `docs/backtesting.md`, `docs/freqai.md`, `docs/freq-ui.md`, `docs/hyperopt.md`, `docs/exchanges.md`, `docs/leverage.md`, and the `freqtrade/` module listing. **No coding, no execution, no `rea`.** `rea` was deleted and is not needed.
> **Document language:** English. File names, paths, class names, and technical terms are kept in their original form so they can be traced back to the source repo.
> **MyStockApp context:** personal use, 1 user only; US stocks + ETFs only; AI agent + web app where the web is visualisation only; v1 = stock research + backtesting + paper trading (DCA simulation, $100/month virtual), no live trading. Data provider: Yahoo Finance.

---

## 1. Identity

| Item | Evidence |
|---|---|
| **What it is** | A free, open-source crypto trading bot written in Python; designed to support all major exchanges and controlled via Telegram or WebUI; includes backtesting, plotting, money management, and strategy optimisation with machine learning. — `README.md` (opening), `docs/index.md` (§ Introduction) |
| **Source repo** | `https://github.com/freqtrade/freqtrade` — `pyproject.toml` (`[project.urls]`) |
| **Version read** | `2026.11-dev` — `freqtrade/__init__.py` (`__version__ = "2026.11-dev"`) |
| **Licence** | **GPL-3.0-only** — `pyproject.toml` (`license = "GPL-3.0-only"`, `license-files = ["LICENSE"]`); the `LICENSE` file is the GNU General Public License v3 text |
| **Language / main stack** | Python **>= 3.12** (supports 3.12, 3.13, 3.14) — `pyproject.toml` (`requires-python = ">=3.12"`, classifiers); `README.md` § Features: "Based on Python 3.12+" |
| **Repo size** | ± **57 MB** (per task brief; this figure was **not verified via terminal** because this analysis is read-only mode, without `exec`) |
| **CLI entry point** | `freqtrade = "freqtrade.main:main"` — `pyproject.toml` (`[project.scripts]`); sub-commands run as `freqtrade trade`, `freqtrade backtesting`, etc. — `README.md` § Basic Usage |
| **Branches** | `develop` (new features, may contain breaking changes), `stable` (stable, tested release), `feat/*` — `README.md` § Development branches |
| **Minimum hardware (official recommendation)** | Cloud instance with 2 GB RAM, 1 GB disk, 2 vCPU; system clock must be accurate & NTP-synced — `README.md` § Requirements, `docs/index.md` § Requirements |
| **Maturity status** | `Development Status :: 5 - Production/Stable` — `pyproject.toml` classifiers |

### Core dependencies (from `pyproject.toml` → `dependencies`)

| Group | Libraries |
|---|---|
| Exchange | `ccxt>=4.5.76` |
| Data / analysis | `numpy>2.0,<3.0`, `pandas>=3.0.0,<4.0`, `scipy`, `bottleneck`, `numexpr`, `TA-Lib<0.9`, `ft-pandas-ta`, `technical`, `pyarrow`, `pycoingecko` |
| Persistence | `SQLAlchemy>=2.0.6` |
| RPC / API | `python-telegram-bot>=20.1`, `fastapi`, `pydantic>=2.2.0`, `uvicorn`, `websockets`, `pyjwt`, `httpx`, `aiohttp` |
| Utilities | `humanize`, `cachetools`, `requests`, `jsonschema`, `rich`, `joblib`, `cloudpickle`, `schedule`, `questionary`, `prompt-toolkit`, `jinja2`, `orjson`, `python-rapidjson` |
| Optional — plot | `plotly>=4.0` (`[project.optional-dependencies] plot`) |
| Optional — hyperopt | `optuna>4.0.0`, `cmaes`, `scikit-learn`, `filelock` |
| Optional — freqai | `lightgbm`, `xgboost`, `scikit-learn`, `datasieve`, `tensorboard` |
| Optional — freqai_rl | `gymnasium`, `stable-baselines3`, `sb3-contrib`, `torch`, `tqdm` |

> **Note for MyStockApp:** the core dependencies (ccxt, pandas, TA-Lib, SQLAlchemy, FastAPI) are a proven foundation; the ML/RL dependencies (freqai) are optional and heavy — do not make them an initial installation prerequisite.

---

## 2. Architecture & Key Modules

Freqtrade is a **monolithic Python CLI application** (not a web app). The flow is: `freqtrade/main.py` → `freqtrade/worker.py` (`Worker`) → `freqtrade/freqtradebot.py` (`FreqtradeBot`) → strategy + exchange + persistence + RPC.

### 2.1 Flow diagram (conceptual, from file evidence)

```text
CLI: freqtrade {trade|backtesting|hyperopt|webserver|download-data|...}   <- freqtrade/main.py, freqtrade/commands/
        │
        ▼
Worker (freqtrade/worker.py) — main loop, throttle, heartbeat, sd_notify
        │
        ▼
FreqtradeBot (freqtrade/freqtradebot.py) — orchestrator: exchange + strategy + wallets + RPC
        │
        ├─► Exchange (freqtrade/exchange/) — via CCXT
        ├─► Strategy (freqtrade/strategy/interface.py — IStrategy)
        ├─► Persistence (freqtrade/persistence/ — SQLite/SQLAlchemy)
        ├─► Data (freqtrade/data/ — OHLCV, converter, dataprovider)
        ├─► Optimize (freqtrade/optimize/ — backtesting, hyperopt)
        ├─► FreqAI (freqtrade/freqai/ — adaptive ML)
        ├─► Plugins (freqtrade/plugins/ — pairlist, protections)
        └─► RPC (freqtrade/rpc/ — Telegram, REST API/FastAPI, WebSocket, webhook, Discord)
```

### 2.2 Bot loop (live / dry-run) — `docs/bot-basics.md` § Bot execution logic

The `freqtrade trade` command runs a loop that repeats every few seconds (`internals.process_throttle_secs`, default ±5 seconds):

1. Fetch open trades from persistence.
2. Compute the list of tradable pairs (pairlist).
3. Download OHLCV data for the pairlist + informative pairs (once per candle, to save traffic).
4. Call the strategy callback `bot_loop_start()`.
5. Analyse the strategy per pair: `populate_indicators()` → `populate_entry_trend()` → `populate_exit_trend()`.
6. Update open order status from the exchange; call `order_filled()`; check order timeouts (`check_entry_timeout()` / `check_exit_timeout()`, `adjust_order_price()` / `adjust_entry_price()` / `adjust_exit_price()`).
7. Verify positions: consider stoploss, ROI, exit signal, `custom_exit()`, `custom_stoploss()`; before exiting, call `confirm_trade_exit()`.
8. Check position adjustments (`adjust_trade_position()`).
9. Check trade slots (`max_open_trades`).
10. Verify entry signals: determine entry price (`entry_pricing` / `custom_entry_price()`), leverage (`leverage()` — margin/futures), stake size (`custom_stake_amount()`), then `confirm_trade_entry()` before an order is placed.

The loop repeats until the bot is stopped. `freqtrade/worker.py` wraps this loop (`Worker.run()` / `_worker()`), including config reload and heartbeat.

### 2.3 Key modules (evidence: `freqtrade/` listing)

| Module | Contents / role | Evidence file |
|---|---|---|
| `freqtradebot.py` | Class `FreqtradeBot` — main orchestrator (2,800+ lines). Initialises the exchange via `ExchangeResolver`, the strategy via `StrategyResolver`, validates config consistency; exchange credentials are removed from the config copy so they do not leak (`remove_exchange_credentials`). | `freqtrade/freqtradebot.py` |
| `worker.py` | Class `Worker` — main loop, throttle, heartbeat, systemd notifications (`sdnotify`). | `freqtrade/worker.py` |
| `main.py` | CLI entry point `freqtrade`. | `freqtrade/main.py` |
| `strategy/` | Strategy interface: `interface.py` (`IStrategy`, `INTERFACE_VERSION = 3`), `hyper.py` (hyperopt parameters), `parameters.py`, `strategy_helper.py`, `strategy_validation.py`, `strategy_wrapper.py`, `informative_decorator.py`, `strategyupdater.py`. | `freqtrade/strategy/` |
| `exchange/` | Exchange layer on top of CCXT: `exchange.py` (general), `exchange_ws.py` (websocket), `exchange_utils.py`, `exchange_utils_timeframe.py`, `check_exchange.py`, plus per-exchange adapters (`binance.py`, `bybit.py`, `kraken.py`, `okx.py`, `gate.py`, `bitget.py`, `bingx.py`, `htx.py`, `hyperliquid.py`, `kucoin.py`, `bitvavo.py`, `bitpanda.py`, `coinex.py`, `cryptocom.py`, `hitbtc.py`, `idex.py`, `lbank.py`, `luno.py`, `modetrade.py`, `krakenfutures.py`, `binance_public_data.py`, `binance_leverage_tiers.json`). | `freqtrade/exchange/` |
| `optimize/` | `backtesting.py` (backtest engine), `backtest_caching.py`, `hyperopt/` (Optuna; `hyperopt.py`, `hyperopt_optimizer.py`, `hyperopt_auto.py`, `hyperopt_interface.py`, `hyperopt_logger.py`, `hyperopt_output.py`), `hyperopt_loss/` (12+ loss functions: Sharpe, Sortino, Calmar, MaxDrawdown, OnlyProfit, MultiMetric, ProfitDrawdown, ShortTradeDur, etc.), `space/` (search space: `decimalspace.py`, `optunaspaces.py`), `optimize_reports/` (reports & result storage), `analysis/` (`lookahead.py`, `recursive.py` — lookahead bias & recursive formula detection). | `freqtrade/optimize/` |
| `freqai/` | `freqai_interface.py`, `data_kitchen.py` (data pipeline), `data_drawer.py`, `prediction_models/` (LightGBM, XGBoost, RandomForest, PyTorch MLP/Transformer, ReinforcementLearner), `base_models/` (classifier/regressor), `RL/` (RL environments: `Base3ActionRLEnv`, `Base4ActionRLEnv`, `Base5ActionRLEnv`), `torch/`, `tensorboard/`. | `freqtrade/freqai/` |
| `rpc/` | `rpc.py`, `rpc_manager.py`, `rpc_types.py`, `telegram.py`, `discord.py`, `webhook.py`, `fiat_convert.py`, `external_message_consumer.py`, and `api_server/` (REST API + WebSocket + WebUI — see §2.4). | `freqtrade/rpc/` |
| `persistence/` | `models.py` (`init_db`, SQLAlchemy engine; default SQLite), `trade_model.py` (`Trade`, `Order`), `pairlock.py` / `pairlock_middleware.py`, `wallet_history.py`, `key_value_store.py`, `custom_data.py`, `db_migration.py`, `migrations.py`, `base.py`, `usedb_context.py`. | `freqtrade/persistence/` |
| `data/` | `dataprovider.py` (data access for strategies), `history/` (data handlers: `featherdatahandler.py`, `jsondatahandler.py`, `arrowdatahandler.py`, `parquetdatahandler.py`, `history_utils.py`), `converter/` (`converter.py`, `orderflow.py`, `trade_converter.py`, `trade_converter_kraken.py`), `btanalysis/` (backtest result analysis), `metrics.py`, `entryexitanalysis.py`. | `freqtrade/data/` |
| `plugins/` | `pairlistmanager.py` + `plugins/pairlist/` (StaticPairList, VolumePairList, AgeFilter, PrecisionFilter, PriceFilter, SpreadFilter, RangeStabilityFilter, VolatilityFilter, PerformanceFilter, DelistFilter, ShuffleFilter, OffsetFilter, PercentChangePairList, MarketCapPairList, CrossMarketPairList, ProducerPairList, RemotePairList, FullTradesFilter, PairInformationFilter) and `protectionmanager.py` + `plugins/protections/`. | `freqtrade/plugins/` |
| `configuration/` | `configuration.py`, `load_config.py`, `config_setup.py`, `config_validation.py`, `config_secrets.py`, `deploy_config.py`, `environment_vars.py`, `timerange.py`, `detect_environment.py`, `directory_operations.py`, `deprecated_settings.py`; JSON schema in `config_schema/config_schema.py` (+ `build_helpers/schema.json`). | `freqtrade/configuration/`, `freqtrade/config_schema/` |
| `commands/` | Definitions of all CLI sub-commands (`trade_commands.py`, `optimize_commands.py`, `hyperopt_commands.py`, `data_commands.py`, `list_commands.py`, `webserver_commands.py`, `deploy_commands.py`, `db_commands.py`, `analyze_commands.py`, `plot_commands.py`, `pairlist_commands.py`, `strategy_utils_commands.py`, `build_config_commands.py`, `arguments.py`, `cli_options.py`). | `freqtrade/commands/` |
| `leverage/` | `interest.py`, `liquidation_price.py` (liquidation price calculation). | `freqtrade/leverage/` |
| `plot/` | `plotting.py` (plotly). | `freqtrade/plot/` |
| `wallets.py` | Wallet balance management & `dry_run_wallet`. | `freqtrade/wallets.py` |
| `enums/` | `runmode.py`, `tradingmode.py`, `marginmode.py`, `state.py`, `exittype.py`, `signaltype.py`, `candletype.py`, `backteststate.py`, `hyperoptstate.py`, `rpcmessagetype.py`, `pricetype.py`, `ordertypevalue.py`, `marketstatetype.py`, `exitchecktuple.py`. | `freqtrade/enums/` |
| `templates/` | Example strategies: `templates/sample_strategy.py`, `templates/FreqaiExampleStrategy.py`, `templates/FreqaiExampleHybridStrategy.py`, `templates/base_strategy.py.j2`, `templates/base_config.json.j2`, `templates/sample_hyperopt_loss.py`. | `freqtrade/templates/` |
| `resolvers/` | `exchange_resolver.py`, `strategy_resolver.py`, `hyperopt_resolver.py`, `freqaimodel_resolver.py`, `pairlist_resolver.py`, `protection_resolver.py`, `iresolver.py` — plugin/resolver pattern for dynamically loading components. | `freqtrade/resolvers/` |
| `util/` | `dry_run_wallet.py`, `coin_gecko.py`, `datetime_helpers.py`, `formatters.py`, `ft_precise.py`, `ft_scheduler.py`, `measure_time.py`, `rich_tables.py`, `rich_progress.py`, etc. | `freqtrade/util/` |
| `ft_client/` | Separate Python client for the REST API (`ft_client/freqtrade_client/`) + `scripts/rest_client.py`, `scripts/ws_client.py`. | `ft_client/` |
| `user_data/` | User working directory: `data/`, `backtest_results/`, `freqaimodels/`, `hyperopts/`, `logs/`, `notebooks/`. | `user_data/` |

### 2.4 Webserver / RPC / FreqUI — `freqtrade/rpc/api_server/`, `docs/freq-ui.md`, `docs/rest-api.md`

- **REST API (FastAPI):** `rpc/api_server/` — `api_v1.py`, `api_trading.py`, `api_backtest.py`, `api_analysis.py`, `api_pair_history.py`, `api_pairlists.py`, `api_download_data.py`, `api_background_tasks.py`, `api_auth.py` (JWT — `AccessToken`, `AccessAndRefreshToken` in `api_schemas.py`), `api_ws.py` + `ws/` (WebSocket), `webserver.py`, `uvicorn_threaded.py`, `web_ui.py`, `deps.py`, `api_schemas.py` (Pydantic schemas; security protection: base64 strategy names are rejected from the API — `_no_base64_strategy`).
- **FreqUI:** built-in frontend (separate repo `freqtrade/frequi`), installed via `freqtrade install-ui`, served on the default API port `http://127.0.0.1:8080`. Features: login, trade view (start/stop bot, force entry/exit), multi-bot dashboard, wallet-balance chart, plot configurator, settings (timezone, candle colours, notifications). **FreqUI is optional** — the bot still runs without it (`docs/freq-ui.md`).
- **Webserver mode:** `freqtrade webserver` — a special mode that opens extra features in the UI: data download, pairlist testing, and **backtesting via the web** (run & visualise backtest results, load old results, compare results).
- **Telegram RPC:** `rpc/telegram.py` — commands `/start`, `/stop`, `/stopentry`, `/status`, `/profit`, `/profit_long`, `/profit_short`, `/forceexit` (`/fx`), `/performance`, `/balance`, `/daily`, `/help`, `/version` (`README.md`).
- **Others:** `rpc/discord.py`, `rpc/webhook.py`, `rpc/external_message_consumer.py` (producer-consumer between bots), `rpc/fiat_convert.py` (profit conversion to fiat via CoinGecko — `util/coin_gecko.py`).

### 2.5 Strategy interface — `freqtrade/strategy/interface.py`

- Abstract class `IStrategy(ABC, HyperStrategyMixin)`, `INTERFACE_VERSION = 3` (v3 = short & leverage support; v1/v2 are deprecated).
- Strategy attributes: `minimal_roi` (dict), `stoploss`, `max_open_trades`, `timeframe`, `trailing_stop` / `trailing_stop_positive` / `trailing_stop_positive_offset`, `can_short`, `order_types` (entry/exit/stoploss, limit/market), `order_time_in_force` (GTC), `process_only_new_candles`, `use_exit_signal`, `exit_profit_only`, `exit_profit_offset`, `ignore_roi_if_entry_signal`, `position_adjustment_enable`, `max_entry_position_adjustment`, `startup_candle_count`, `protections`, `plot_config`.
- Required methods: `populate_indicators()`, `populate_entry_trend()`, `populate_exit_trend()`; optional callbacks: `bot_start()`, `bot_loop_start()`, `custom_exit()`, `custom_stoploss()`, `custom_entry_price()`, `custom_exit_price()`, `confirm_trade_entry()`, `confirm_trade_exit()`, `adjust_trade_position()`, `adjust_order_price()`, `check_entry_timeout()`, `check_exit_timeout()`, `order_filled()`, `leverage()`, `custom_stake_amount()`.
- Strategies are written in Python + pandas; indicators come from TA-Lib / `technical` / `ft-pandas-ta`.

---

## 3. Complete Features + Advantages

Official feature list (`README.md` § Features, `docs/index.md` § Features):

| # | Feature | Notes / evidence |
|---|---|---|
| 1 | **Python 3.12+**, cross-OS (Windows, macOS, Linux) | `README.md`, `pyproject.toml` |
| 2 | **Persistence via SQLite** (SQLAlchemy; DB migration via `convert-db`) | `README.md`; `freqtrade/persistence/models.py` (`init_db`, `create_engine`) |
| 3 | **Dry-run** — trading with simulated money, no risk | `README.md`; config `"dry_run": true`, `"dry_run_wallet": 1000` — `config_examples/config_full.example.json` |
| 4 | **Backtesting** — strategy simulation on historical data (see §4) | `README.md`; `docs/backtesting.md`; `freqtrade/optimize/backtesting.py` |
| 5 | **Strategy optimisation with ML (Hyperopt / Optuna)** — optimising entry/exit parameters, ROI, stoploss, trailing stoploss | `README.md`; `docs/hyperopt.md`; `freqtrade/optimize/hyperopt/` |
| 6 | **FreqAI — adaptive prediction modelling** — ML models that retrain themselves as the market changes | `README.md`; `docs/freqai.md`; `freqtrade/freqai/` |
| 7 | **Whitelist** — choose the assets to trade, or a dynamic whitelist (e.g. top volume) | `README.md`; `plugins/pairlist/` (`StaticPairList`, `VolumePairList`) |
| 8 | **Blacklist** — assets to avoid | `README.md`; config `exchange.pair_blacklist` |
| 9 | **Built-in WebUI (FreqUI)** — manage the bot from a browser | `README.md`; `docs/freq-ui.md` |
| 10 | **Managed via Telegram** | `README.md`; `freqtrade/rpc/telegram.py` |
| 11 | **Profit/loss in fiat** | `README.md`; `rpc/fiat_convert.py` |
| 12 | **Performance status report** — profit per pair, per day, etc. | `README.md`; commands `/performance`, `/daily` |
| 13 | **Money management** — `stake_amount` (fixed/dynamic `"unlimited"`), `max_open_trades`, `tradable_balance_ratio`, `available_capital`, `amount_reserve_percent` | `config_examples/config_full.example.json` |
| 14 | **Risk management** — stoploss, trailing stoploss, tiered ROI (`minimal_roi`), `unfilledtimeout`, protections (cooldown, max drawdown, stoploss guard), pair lock | `config_full.example.json`; `plugins/protections/`, `persistence/pairlock.py` |
| 15 | **Leverage & futures** — `trading_mode: spot|futures` (margin currently unavailable), `margin_mode: isolated|cross`, short (`can_short = True`), liquidation price calculation & liquidation warnings | `docs/leverage.md`; `freqtrade/leverage/`; `enums/tradingmode.py`, `enums/marginmode.py` |
| 16 | **Order management** — limit/market, `stoploss_on_exchange`, `order_time_in_force`, `entry_pricing`/`exit_pricing` via order book, partial exit / position adjustment | `config_full.example.json`; `docs/bot-basics.md` |
| 17 | **Analysis & plotting** — `plot-dataframe`, `plot-profit`, backtest analysis, lookahead-analysis, recursive-analysis, edge | `README.md` (sub-command list); `freqtrade/plot/plotting.py`; `freqtrade/optimize/analysis/` |
| 18 | **Data download & conversion** — `download-data`, `convert-data`, `convert-trade-data`, `trades-to-ohlcv`, `list-data`, feather/JSON/Parquet/Arrow formats | `README.md`; `freqtrade/data/history/datahandlers/` |
| 19 | **Producer–consumer** — one bot trains the FreqAI model, many consumer bots use its signals | `docs/producer-consumer.md`; `plugins/pairlist/ProducerPairList.py` |
| 20 | **Multi-bot / multi-instance** — the FreqUI dashboard can monitor several bots at once | `docs/freq-ui.md` § Dashboard |
| 21 | **REST API + WebSocket + Python client** — `ft_client`, `scripts/rest_client.py`, `scripts/ws_client.py` | `ft_client/`; `freqtrade/rpc/api_server/` |
| 22 | **Docker & systemd** — `Dockerfile`, `docker-compose.yml`, `docker/` (freqai, freqai_rl, jupyter, plot images), `freqtrade.service` + `freqtrade.service.watchdog` | repo root |
| 23 | **Safe strategy testing** — `lookahead-analysis` (lookahead bias detection), `recursive-analysis`, `test-pairlist`, `strategy-updater` | `README.md` (sub-command list) |

### Most notable advantages (worth imitating)

1. **Dry-run as the safe default** — the user must understand the bot in simulation mode before real money. This is a product-safety UX pattern MyStockApp must adopt.
2. **Honest backtesting, rich in metrics** — Sharpe, Sortino, Calmar, SQN, profit factor, expectancy, CAGR, drawdown (closed & wallet-based), p-value, daily/weekly/monthly/yearly breakdowns, enter-tag & exit-reason statistics (see §4). This is the gold standard for backtest reports.
3. **Hyperopt with Optuna + selectable loss functions** — not just grid search; there are 12+ loss functions (Sharpe, Sortino, Calmar, MaxDrawdown, OnlyProfit, MultiMetric, …).
4. **FreqAI: adaptive retraining in a separate thread** — training does not block trading/inferencing; models are stored on disk (crash-resilient); automatic normalisation & outlier removal; FreqAI backtesting emulates periodic retraining.
5. **Plugin/resolver architecture** — strategies, pairlists, protections, hyperopt losses, and FreqAI models are loaded dynamically via `freqtrade/resolvers/`; easy to extend without changing the core.
6. **Pairlist as a filter pipeline** — a filter chain (volume → listing age → precision → price → spread → range stability → performance) is an elegant universe-selection pattern that can be adapted to stock selection.
7. **A single source of truth for config** — config JSON + JSON Schema (`config_schema/config_schema.py`, `build_helpers/schema.json`) + validation (`configuration/config_validation.py`) + the `show-config` command.
8. **Large documentation & community** — complete docs (MkDocs, `mkdocs.yml`), Discord, and a JOSS publication for FreqAI (DOI `10.21105/joss.04864`).

---

## 4. Backtesting — How It Works & Its Output (evidence: `docs/backtesting.md`)

- **Input:** historical OHLCV candle data in `user_data/data/<exchange>` (download first via `freqtrade download-data`); strategy from `user_data/strategies`; starting balance via `--dry-run-wallet` / `--starting-balance` / `dry_run_wallet`; range via `--timerange` (format `yyyymmdd`, `yyyymmddThhmm`, epoch seconds/ms, can be mixed; open-ended, e.g. `20190501-`).
- **Example command:** `freqtrade backtesting --strategy AwesomeStrategy`, `--timeframe 1m`, `--strategy-list A B`, `--fee 0.001`, `--export trades|none`, `--backtest-directory=...`, `--breakdown month year`.
- **Simulation logic** (`docs/bot-basics.md` § Backtesting/Hyperopt): load historical data → `bot_start()` once → `populate_indicators()` once per pair → `populate_entry_trend()` / `populate_exit_trend()` once per pair → loop per candle: check timeouts, `adjust_order_price()`, entry signals (`enter_long`/`enter_short`), `confirm_trade_entry/exit`, `custom_entry_price()`, `leverage()`, `custom_stake_amount()`, `adjust_trade_position()`, `order_filled()`, `custom_stoploss()` / `custom_exit()`, `custom_exit_price()`.
- **Important assumptions (must be understood, not hidden):** all orders fill at the requested price as long as the price is within the candle's high/low range (no slippage); entries at the open price unless a custom price is set; exit signals at the next candle's open; ROI compared against the high; stoploss evaluated before ROI within one candle; trailing stoploss only adjusted when below the candle low; the exchange's default fee is used. Per-candle evaluation order: exit-signal → stoploss → ROI → trailing stoploss. **Backtesting never replaces dry-run; past results do not guarantee future results.**
- **Output:** per-pair table (trades, avg profit %, total profit, avg duration, win/draw/loss, win%), left-open trades table, enter-tag stats, exit-reason stats, mixed-tag stats, and **summary metrics**: total/daily avg trades, starting/final balance, absolute & total profit %, **CAGR %, Sharpe, Sortino, Calmar, SQN, mean-profit p-value, profit factor, expectancy, avg daily profit, avg stake, market change, total volume**, long/short split, best/worst pair & trade & day, days win/draw/lose, winner/loser durations, max consecutive wins/losses, rejected entry signals, entry/exit timeouts, **drawdown** (absolute, %, duration, start/end) — plus wallet-based metrics (including unrealised). Results are exported to `user_data/backtest_results` as a ZIP containing the JSON report, market-change (feather), a copy of the strategy, parameters, and the sanitised config (reproducibility). There is **backtest result caching** (results reused for ≤ 1 day when strategy+config are the same; `--cache none` to force a rerun).
- **Also available via WebUI** (`freqtrade webserver` → FreqUI backtesting view: run, load, visualise, compare old results).

---

## 5. FreqAI — Brief (evidence: `docs/freqai.md`, `freqtrade/freqai/`)

- **Concept:** the user provides *base indicators* + *labels* (forward-looking targets) in the strategy; FreqAI trains a model per pair to predict the labels from the features, then **retrains periodically** to stay adaptive to the market.
- **Features:** self-adaptive retraining (live), rapid feature engineering (10,000+ features from a simple strategy), threading (training in a separate thread/GPU from inferencing & trading; latest model & data in RAM), realistic backtesting (emulates periodic retraining on historical data), extensibility (any Python ML library), smart outlier removal, crash resilience (models stored on disk, stale files purged), automatic data normalisation, automatic data download, NaN handling, dimensionality reduction (PCA), bot fleet deployment (producer–consumer).
- **Built-in models** (`freqtrade/freqai/prediction_models/`): `LightGBMRegressor/Classifier` (+ MultiTarget), `XGBoostRegressor/Classifier` (+ RF, MultiTarget), `SKLearnRandomForestClassifier`, `PyTorchMLPClassifier/Regressor`, `PyTorchTransformerRegressor`, `ReinforcementLearner` (+ multiproc). Base classes in `freqtrade/freqai/base_models/`.
- **Pipeline:** `freqai_interface.py` (orchestration), `data_kitchen.py` (feature/label pipeline, normalisation, outliers), `data_drawer.py` (model/data storage).
- **Example usage:** `freqtrade trade --config config_examples/config_freqai.example.json --strategy FreqaiExampleStrategy --freqaimodel LightGBMRegressor --strategy-path freqtrade/templates`.
- **Limitations:** cannot be combined with a dynamic `VolumePairList` (the pairlist must be constant so training data is ready at the start); the example strategies are **not designed for production** (`docs/freqai.md` — "Not for production").
- **Installation:** separate dependencies (`requirements-freqai.txt`, `requirements-freqai-rl.txt`); Docker images `:freqai` / `:stable_freqaitorch` / `:stable_freqairl`; CatBoost is not available on low-power ARM.

---

## 6. Data Sources & API Key Requirements

### 6.1 Data sources

- **The only market-data source is crypto exchanges, via CCXT** (`ccxt>=4.5.76`). Freqtrade is based on CCXT, which supports 100+ exchanges, but only the ones listed in `README.md` / `docs/index.md` / `docs/exchanges.md` are **officially tested & supported** (see the table below). Other exchanges "may work, not guaranteed".
- **Data types:** OHLCV candles (via `download-data`), raw trade data (`convert-trade-data`, `trades-to-ohlcv`), order book (for `entry_pricing`/`exit_pricing` — `use_order_book`), tickers, balances, orders & positions, leverage tiers (Binance — `exchange/binance_leverage_tiers.json`), public Binance data without auth (`exchange/binance_public_data.py`).
- **Fiat data:** CoinGecko (`pycoingecko`, `util/coin_gecko.py`) for displaying P/L in fiat.
- **Local storage:** feather / JSON / Parquet / Arrow (`freqtrade/data/history/datahandlers/`), default in `user_data/data/<exchange>`.

### 6.2 Officially supported exchanges

| Category | Exchanges (evidence: `README.md`, `docs/index.md`) |
|---|---|
| **Spot** | Binance, BingX, Bitget, Bybit, Bybit EU, Gate, Gate EU, HTX, Hyperliquid (DEX), Kraken, OKX, MyOKX (OKX EEA) |
| **Futures** | Binance, Bitget, Bybit, Gate, Hyperliquid (DEX), Kraken, OKX |
| **Community-tested** | Bitvavo, KuCoin |

### 6.3 Exchange API key requirements

- **Required for live trading & private data access** (balances, orders, positions): `exchange.api_key` + `exchange.secret` (+ `password` for some exchanges) — example in `config_examples/config_full.example.json` (`"api_key": "your_exchange_api_key"`, `"secret": "your_exchange_secret"`, `"password": ""`) and `docs/exchanges.md` § Sample exchange configuration.
- **Not required for:** public market data (OHLCV/tickers) — available without a key; and **dry-run / backtesting** can run without an exchange key.
- **Advanced configuration:** `ccxt_config` / `ccxt_async_config` (e.g. `enableRateLimit`, `rateLimit` — recommended to let CCXT manage it; do not change manually), `log_responses`, `unknown_fee_rate`.
- **Per-exchange notes** (`docs/exchanges.md`): Binance restricts API access by country (including Canada, Malaysia, Netherlands, US — check the latest terms); Binance has 2 sites (the ccxt exchange ID must be exact); Binance supports `stoploss_on_exchange` (stop-loss-limit / stop-market); blacklisting `BNB/<STAKE>` on Binance is recommended so BNB fees do not consume the BNB position.
- **Credential security:** `freqtradebot.py` removes credentials from the config copy (`remove_exchange_credentials`) to prevent accidental leaks; there is `configuration/config_secrets.py`.
- **Implication for MyStockApp:** Freqtrade **has no** stock broker / stock data connectors (Yahoo Finance, etc.). All its connectors are crypto. MyStockApp must build its own stock data layer — Yahoo Finance is the decided provider (D4) for US stocks + ETFs.

---

## 7. What CAN Be Used / Imitated for MyStockApp — and What Does NOT Fit

### 7.1 CAN be used / imitated (high → low priority)

| # | Freqtrade pattern / feature | Proposed MyStockApp module | Priority |
|---|---|---|---|
| 1 | **Dry-run as the default mode & safety gate** — simulation with virtual balance before real money | Paper Trading mode (default ON; live trading locked until the user passes a checklist) | ★★★ |
| 2 | **Backtesting engine + complete metric reports** (Sharpe, Sortino, Calmar, SQN, profit factor, expectancy, CAGR, drawdown, p-value, monthly/yearly breakdowns, enter-tag & exit-reason stats) | Backtesting & Performance Reporting module (reproducible JSON/ZIP export: strategy + parameters + sanitised config) | ★★★ |
| 3 | **Strategy interface** (`IStrategy`: `populate_indicators` / `populate_entry_trend` / `populate_exit_trend` + callbacks `custom_exit`, `custom_stoploss`, `confirm_trade_entry/exit`, `adjust_trade_position`) | Stock Strategy Engine (Python/pandas strategy interface; example strategy templates; strategy validation) | ★★★ |
| 4 | **Hyperopt (Optuna) + selectable loss functions** (Sharpe, Sortino, Calmar, MaxDrawdown, OnlyProfit, MultiMetric, …) | Strategy Parameter Optimisation module | ★★☆ |
| 5 | **Risk management**: stoploss, trailing stoploss, tiered ROI (`minimal_roi`), `max_open_trades`, dynamic stake (`"unlimited"`), protections (cooldown, max-drawdown guard), pair lock, `unfilledtimeout` | Risk Management module (per-strategy & per-portfolio; position sizing; drawdown protection) | ★★★ |
| 6 | **Pairlist as a filter pipeline** (Static → Volume → Age → Precision → Price → Spread → RangeStability → Performance) | Stock Screener / Universe (filters: liquidity/volume, market capitalisation, listing age, volatility, performance) | ★★☆ |
| 7 | **SQLite + SQLAlchemy persistence** (`Trade`, `Order`, `PairLock`, `WalletHistory`, `KeyValueStore`, DB migrations) | MyStockApp database (Trade, Order, Portfolio, WalletHistory; schema migrations) | ★★★ |
| 8 | **REST API (FastAPI + Pydantic) + JWT + WebSocket** (`api_server/`) | MyStockApp backend API (auth, trading/backtest/analysis endpoints, WebSocket for live updates) — with the decided separation: execution endpoints callable only server-side by the agent, never from the browser | ★★★ |
| 9 | **WebUI as a bot complement, not the core** (FreqUI: trade view, multi-bot dashboard, wallet-balance chart, plot configurator, backtesting view in webserver mode) | MyStockApp frontend — **but reversed**: in MyStockApp the web is the main product, not a CLI complement; and it is visualisation only | ★★★ |
| 10 | **Generic exchange layer on top of one library** (CCXT) + per-exchange adapters + resolvers | Generic stock data/broker layer (one interface; adapters per source — Yahoo Finance for US stocks/ETFs) — **do not use CCXT** | ★★☆ |
| 11 | **Multi-format data handlers** (feather/JSON/Parquet/Arrow) + `DataProvider` for strategies | Stock Market Data module (local OHLCV cache, format conversion, dataprovider) | ★★☆ |
| 12 | **Strategy safety analysis**: lookahead-analysis, recursive-analysis, `test-pairlist`, `strategy-updater` | Strategy Validation module (lookahead bias detection, overfitting warnings) | ★★☆ |
| 13 | **FreqAI: adaptive retraining, feature/label pipeline, automatic normalisation & outlier removal, models on disk (crash-resilient)** | ML module (phase 2, optional): prediction & periodic retraining — start with simple models (LightGBM/XGBoost), not RL | ★☆☆ |
| 14 | **Remote control via Telegram** (`/status`, `/profit`, `/forceexit`, …) + webhook/Discord | Notifications & control (Telegram/WhatsApp/email) — optional, after the web app is stable | ★☆☆ |
| 15 | **Config JSON + JSON Schema + validation + `show-config`** | MyStockApp Configuration System (validated config, versioned, audited) | ★★☆ |
| 16 | **Plotting (plotly)** — `plot-dataframe`, `plot-profit`, plot configurator | Charting & Visualisation module (candlesticks + indicators + entry/exit markers) | ★★☆ |
| 17 | **Money management & fiat P/L reporting** (`fiat_display_currency`, CoinGecko) | P/L reporting in USD | ★☆☆ |

### 7.2 Does NOT fit / do not imitate verbatim

| # | Thing in Freqtrade | Why it does not fit MyStockApp | Decision |
|---|---|---|---|
| 1 | **Crypto focus, 24/7** (pairs `BTC/USDT`, futures `ETH/USDT:USDT`, funding fees, etc.) | MyStockApp is **stocks** (exchanges have trading hours, lots, price fractions, dividends, corporate actions, halts) | Change the domain completely: stock symbols, exchange sessions, lots/dividends |
| 2 | **Leverage / futures / short / liquidation** (`trading_mode: futures`, `margin_mode: isolated/cross`, `can_short`, `liquidation_price.py`) | Liquidation & margin-call risk; most retail stock users do not need it; different regulation | **Not adopted in v1.** Spot/long-only first; margin/short only if there is a clear need & legal basis |
| 3 | **CLI bot as the main product; WebUI only a complement** | MyStockApp is requested as **1 web app** — the user interacts via the browser, not the terminal | Reverse the architecture: the web app is the core; the trading engine is a service/backend behind the API |
| 4 | **Automatic live order execution to crypto exchanges** | MyStockApp's early stage is planning + simulation; live stock execution needs a licensed broker, broker API keys, and regulatory compliance | Live trading is **outside v1 scope**; provide paper trading + backtesting first; add a disclaimer & approval gate |
| 5 | **CCXT as the only data source** | CCXT is crypto-only; it has no stock data | Build stock connectors separately (Yahoo Finance for US stocks/ETFs), do not force CCXT |
| 6 | **Full FreqAI (RL, PyTorch, GPU, `stable-baselines3`)** | Heavy, complex, and the examples are stated to be **"not for production"** | Phase 2, simple models first (classic regression/classification); RL deferred. GPU training, if needed, runs on Google Colab via colab-cli |
| 7 | **Telegram as the main control channel** | MyStockApp is a web app; the main control must be on the web | Telegram only for optional notifications |
| 8 | **"One bot = one process + one config + one SQLite DB" pattern** (multi-bot = multi-process) | MyStockApp is personal single-user by decision, so multi-tenancy is out of scope; still needs a job queue for backtest/hyperopt jobs and a server DB (Postgres) | Single-user design; job queue for heavy jobs |
| 9 | **Crypto backtesting assumptions** (orders always fill within the candle range, no slippage, 24/7 market) | Stocks have price gaps, low liquidity, and exchange hours | Write the stock backtest assumptions explicitly (slippage, gaps, liquidity, broker fees + taxes) |
| 10 | **GPL-3.0 licence (copyleft)** | See §9 — code must not be copied into a closed product without consequences | Imitate **ideas/architecture**, do not copy code; if code is used, comply with GPL |

---

## 8. Risks / Limitations

### 8.1 Product & user risks (from the official disclaimer)

- **"For educational purposes only. Do not risk money which you are afraid to lose. USE THE SOFTWARE AT YOUR OWN RISK."** — `README.md` § Disclaimer, `docs/index.md`. Freqtrade stresses: start with **Dry-Run**, do not use real money before understanding how it works & P/L expectations.
- **Leverage is very risky** — `docs/leverage.md`: "DO NOT TRADE WITH LEVERAGE IF YOU DON'T KNOW EXACTLY WHAT YOU'RE DOING… CAN RESULT IN THE VALUE OF YOUR ASSETS DROPPING TO 0 VERY QUICKLY". Do not offer leverage in MyStockApp v1.
- **Backtesting ≠ the future** — `docs/backtesting.md`: backtesting "will never replace running a strategy in dry-run mode" and "past results don't guarantee future success". Simulation assumptions (no slippage, orders always fill, etc.) make backtest results tend to be optimistic.
- **Overfitting via hyperopt** — testing many parameters on the same data produces parameters that are "accidentally good" (even the reported p-value is acknowledged as an *optimistic lower bound* because trades are not independent; `docs/backtesting.md` § p-value).
- **Lookahead bias & recursive formulas** — Freqtrade provides `lookahead-analysis` & `recursive-analysis` precisely because these mistakes are common and fatal; MyStockApp must have similar validation.
- **Dependence on exchanges & API keys** — geo-blocking (Binance blocks a number of countries), rate limits, exchange downtime, and API key security risk (keys without withdrawal rights are recommended; credentials must be stored encrypted — Freqtrade has `config_secrets.py` & credential removal from config copies).

### 8.2 Freqtrade technical limitations (to be fixed in MyStockApp)

| Limitation | Evidence | Implication for MyStockApp |
|---|---|---|
| CLI-first; web only for monitoring | `README.md` (sub-command list), `docs/freq-ui.md` ("freqUI is not required") | The web app must be designed as the main product from the start |
| One user / one bot per process; not multi-tenant | `Worker` architecture + single config file | Single-user by decision; still needs a job queue for heavy backtest/hyperopt jobs |
| SQLite as the default | `README.md` § Features; `persistence/models.py` | Fine for single-user/dev; use PostgreSQL for the server DB |
| Backtest cache can mislead | `docs/backtesting.md` § Backtest result caching (cache ≤ 1 day; risk of corrected edge data) | Provide a `--cache none` equivalent + a data-freshness marker in the UI |
| Dynamic pairlists are not reproducible in backtests | `docs/backtesting.md` (warning on dynamic pairlists) | Dynamic screeners must be snapshotted per backtest so results are reproducible |
| FreqAI does not work with dynamic pairlists | `docs/freqai.md` § Common pitfalls | Same: the ML universe must stay fixed during one training session |
| Hyperopt is CPU-hungry ("make your laptop sound like a fighter jet") | `docs/hyperopt.md` | Run hyperopt as a background job with resource limits & progress in the UI |
| Officially supported exchanges are limited; the rest are "not guaranteed" | `docs/exchanges.md` | Same for stocks: support a few tested data/broker providers first |
| Strategies are written as Python code by the user | `strategy/interface.py`, `templates/sample_strategy.py` | Needs a sandbox/security validation for executing user strategy code in the web app (do not run arbitrary code without isolation) |
| System clock must be accurate (NTP) | `README.md` § Requirements | Relevant if there is ever live execution / scheduling |

### 8.3 MyStockApp operational risks derived from these findings

1. **User expectations** — users may think a good backtest = guaranteed profit. A disclaimer & education in the UI are mandatory (like Freqtrade's disclaimer).
2. **Credential security** — if broker/data API keys are ever added, store them encrypted (vault), never display them again, and remove them from exported logs/configs (the `remove_exchange_credentials` pattern).
3. **Executing user strategy code** — arbitrary-execution/injection risk; needs a sandbox, timeout, and resource limits (Freqtrade does not face this because strategies run locally by the bot owner).
4. **Compute cost** — backtesting + hyperopt + FreqAI are heavy workloads; without a job queue & limits, one user can exhaust server resources.

---

## 9. Licence Notes

- **Freqtrade licence: GPL-3.0-only** (`pyproject.toml`, `LICENSE` file = GNU GPL v3).
- **Practical consequences (copyleft):**
  - **Allowed:** studying, running, and modifying Freqtrade for personal use.
  - **Allowed:** imitating ideas, architecture, strategy interface patterns, report formats, and metric lists — ideas & design patterns are **not** code.
  - **Not allowed:** copying Freqtrade source code (or a substantial derivative of it) into MyStockApp and then distributing MyStockApp as a closed/proprietary product without meeting GPL obligations (providing the derivative's source code under the same GPL). This applies when Freqtrade code is actually used/adapted, not when only its ideas are imitated.
  - **If in the future** MyStockApp decides to use pieces of Freqtrade code (e.g. backtest metric formulas, the `IStrategy` structure), that decision must be recorded, attribution kept, and MyStockApp (or the relevant module) must be distributed under GPL-3.0 — or find an alternative implementation under a permissive licence (MIT/Apache/BSD).
  - **Freqtrade's dependencies** have their own licences (e.g. CCXT, pandas, FastAPI, Optuna, LightGBM, XGBoost — mostly permissive); check each dependency's licence before using it in MyStockApp.
  - **FreqUI** is a separate repo (`freqtrade/frequi`) with its own licence — check it before using/imitating it.
- **Recommendation for MyStockApp:** this document is a *reverse engineering* analysis & planning result (not a code copy). Set MyStockApp's licence consciously at the start of the project; if it is to stay proprietary, **do not import/copy Freqtrade code** — only adopt its patterns & specifications from this document.

---

## 10. Feature → Proposed MyStockApp Module Mapping Table

| Freqtrade feature (source) | MyStockApp module | Stock adaptation note |
|---|---|---|
| Dry-run (`README.md`; `config_full.example.json`) | **Paper Trading** (default mode) | $100,000 virtual balance; gate to live trading |
| Backtesting + summary metrics (`docs/backtesting.md`; `optimize/backtesting.py`) | **Backtesting Engine & Reports** | Same metrics (Sharpe, Sortino, Calmar, SQN, profit factor, expectancy, CAGR, drawdown, p-value); add stock assumptions (slippage, gaps, broker fees + taxes) |
| `IStrategy` + callbacks (`strategy/interface.py`) | **Strategy Engine** | Stock strategy interface (indicators, entry/exit, `custom_stoploss`, `confirm_trade_entry/exit`); example strategy templates |
| Hyperopt / Optuna + loss functions (`docs/hyperopt.md`; `optimize/hyperopt/`) | **Parameter Optimisation** | Background job; loss functions: Sharpe/Sortino/Calmar/MaxDrawdown/OnlyProfit |
| Tiered ROI, stoploss, trailing stop (`config_full.example.json`) | **Risk Management** | Same; no leverage in v1 |
| Protections & pair lock (`plugins/protections/`; `persistence/pairlock.py`) | **Risk Management — Protections** | Cooldown after consecutive losses, daily drawdown limit, stock lock |
| Pairlist pipeline (`plugins/pairlist/`) | **Stock Screener** | Filters: volume, market cap, listing age, price, spread, volatility, performance; universe snapshot per backtest |
| SQLite/SQLAlchemy persistence (`persistence/`) | **Database (Trade, Order, Portfolio, WalletHistory)** | PostgreSQL; schema migrations |
| REST API + JWT + WebSocket (`rpc/api_server/`) | **Backend API** | FastAPI + Pydantic + JWT; trading/backtest/analysis endpoints; WebSocket live updates; execution endpoints callable only server-side by the agent, never from the browser |
| FreqUI (`docs/freq-ui.md`) | **Frontend Web App (main product)** | Dashboard, trade view, wallet chart, plot configurator, backtesting view — as the core, not a complement |
| Telegram RPC (`rpc/telegram.py`) | **Notifications (optional)** | Telegram/WhatsApp/email; notifications only, not the main control |
| Feather/JSON/Parquet data handlers (`data/history/`) | **Stock Market Data** | Local OHLCV stock cache; Yahoo Finance provider (not CCXT) |
| Exchange via CCXT (`exchange/`) | **Stock Broker/Data Layer** | One generic interface + adapters per stock provider/broker |
| Plotly plotting (`plot/plotting.py`) | **Charting** | Candlesticks + indicators + entry/exit markers |
| FreqAI (`freqai/`) | **ML Module (phase 2)** | Adaptive retraining, feature/label pipeline, LightGBM/XGBoost models; no RL at the start |
| Lookahead & recursive analysis (`optimize/analysis/`) | **Strategy Validation** | Lookahead bias & recursive formula detection; overfitting warnings |
| Config JSON + Schema + validation (`configuration/`, `config_schema/`) | **Configuration System** | Validated config per user/strategy; `show-config` equivalent |
| CoinGecko fiat display (`util/coin_gecko.py`) | **P/L Reporting in USD** | Show P/L in USD |
| Docker & systemd (`Dockerfile`, `freqtrade.service`) | **Deployment** | Docker Compose; separate workers for bot/backtest |
| `ft_client` (`ft_client/`) | **API SDK/Client (optional)** | Python client for the MyStockApp API |

---

## 11. Recommended Planning Decisions (from the Freqtrade findings)

1. **V1 = web app for analysis + paper trading + backtesting.** No live trading, no leverage/futures/short, no full FreqAI.
2. **Adopt Freqtrade's backtest metric package as-is** (Sharpe, Sortino, Calmar, SQN, profit factor, expectancy, CAGR, drawdown, p-value, period breakdowns, enter-tag & exit-reason stats) — a proven reporting standard.
3. **Adopt the `IStrategy` pattern** (indicators → entry signals → exit signals + risk callbacks) as MyStockApp's strategy contract.
4. **Adopt the pairlist pipeline pattern** as the stock screener.
5. **Adopt the dry-run default + explicit disclaimer pattern** as product safety policy.
6. **Defer:** FreqAI/RL, Telegram control, leverage, multi-exchange crypto, live broker execution — until v1 is stable and its legal/technical requirements are clear.
7. **Licence:** imitate ideas, do not copy code (GPL-3.0). Set MyStockApp's licence at the start.

---

## 12. Sources Read

- `~/workspace/MyStock/freqtrade/README.md`
- `~/workspace/MyStock/freqtrade/pyproject.toml`
- `~/workspace/MyStock/freqtrade/LICENSE` (start of file — GPL v3)
- `~/workspace/MyStock/freqtrade/freqtrade/__init__.py` (version `2026.11-dev`)
- `~/workspace/MyStock/freqtrade/docs/index.md`
- `~/workspace/MyStock/freqtrade/docs/bot-basics.md`
- `~/workspace/MyStock/freqtrade/docs/backtesting.md`
- `~/workspace/MyStock/freqtrade/docs/freqai.md`
- `~/workspace/MyStock/freqtrade/docs/freq-ui.md`
- `~/workspace/MyStock/freqtrade/docs/hyperopt.md`
- `~/workspace/MyStock/freqtrade/docs/exchanges.md`
- `~/workspace/MyStock/freqtrade/docs/leverage.md`
- `~/workspace/MyStock/freqtrade/config_examples/config_full.example.json`
- Directory listing: `~/workspace/MyStock/freqtrade/freqtrade/` (`freqtradebot.py`, `worker.py`, `strategy/`, `exchange/`, `optimize/`, `freqai/`, `rpc/`, `persistence/`, `data/`, `plugins/`, `configuration/`, `commands/`, `leverage/`, `resolvers/`, `enums/`, `templates/`, `util/`, `ft_client/`, `user_data/`)
- `~/workspace/MyStock/freqtrade/freqtrade/strategy/interface.py` (opening — `IStrategy`, `INTERFACE_VERSION = 3`)
- `~/workspace/MyStock/freqtrade/freqtrade/persistence/models.py` (opening — `init_db`, SQLAlchemy)
- `~/workspace/MyStock/freqtrade/freqtrade/rpc/api_server/api_schemas.py` (opening — Pydantic schemas, JWT, base64 protection)

> **Analysis limitation:** read-only (`muse.read` only). No terminal commands, git, installation, or code execution; the ±57 MB repo size is taken from the task brief and was not verified via terminal. The end of `docs/backtesting.md` was cut off at the read limit (50 KB) — the relevant parts (commands, reports, metrics, assumptions, caching) are already covered.
