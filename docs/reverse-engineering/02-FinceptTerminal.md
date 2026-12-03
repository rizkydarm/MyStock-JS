# 02 — FinceptTerminal — Reverse Engineering for MyStockApp

> **Status:** Planning-only, read-only document — **not coding**. Compiled only from reading files (no `exec`/`git`/`npm`/`pip`/build, no running `rea`). `rea` was deleted and is not needed.
> **Language:** English. **Analysis date:** 2026-11-27.
> **Target repo:** `~/workspace/MyStock/FinceptTerminal`
> (cloned from `https://github.com/Fincept-Corporation/FinceptTerminal`)
> **MyStockApp context:** personal use, 1 user only; US stocks + ETFs only; AI agent + web app where the web is visualisation only; v1 = stock research + backtesting + paper trading (DCA simulation, $100/month virtual), no live trading.
>
> **Main evidence sources:**
>
> | # | File | Used for |
> |---|---|---|
> | 1 | `FinceptTerminal/README.md` | Identity, licence, version, features, pricing, data sources, Enterprise |
> | 2 | `FinceptTerminal/docs/ARCHITECTURE.md` | Code scale, architecture, bounded contexts, DataHub, weaknesses |
> | 3 | `FinceptTerminal/docs/GETTING_STARTED.md` | Stack/toolchain, project structure, data flow, how to contribute |
> | 4 | `FinceptTerminal/fincept-qt/src/` (top-level listing) | C++ module structure (`screens/`, `services/`, `trading/`, `datahub/`, `mcp/`, `algo_engine/`, etc.) |

---

## 1. Identity

| Attribute | Value |
|---|---|
| **Name** | **Fincept Terminal** — *"Your Thinking is the Only Limit. The Data Isn't."* |
| **Repo** | `Fincept-Corporation/FinceptTerminal` — `https://github.com/Fincept-Corporation/FinceptTerminal` |
| **What it is** | A **native desktop** Bloomberg-style finance research terminal: a single multi-window workstation for stock research, markets, portfolios, news, macro, quantitative work, backtesting, and trading — with AI agents and broker execution. Not a web app. |
| **Last release version (read in README)** | **v4.5.3** — download table in `README.md` (`FinceptTerminal-4.5.3-windows-x64-setup.exe`, `.flatpak`, `.deb`, `.dmg` macOS arm64). |
| **Repo size (per task brief)** | **~120 MB** (figure from the planning brief; not re-verified with a disk command in this read-only analysis — recheck during repo inventory if needed). |
| **Licence** | **AGPL-3.0-or-later** — `License: AGPL-3.0` badge and the *License* section in `README.md`, full text in `LICENSE`. ⚠️ **Strong copyleft — see §7, the most important constraint for MyStockApp.** |
| **Language / main stack** | **C++20** (core runtime) + **Qt6** (UI Widgets + Charts) + **embedded Python 3.11** (analytics, agents, data fetchers). A single binary, **no Electron / Node.js / browser runtime** (`README.md` → *What's in the open build*). |
| **Pinned toolchain** | **CMake 3.27.7 · Ninja 1.11.1 · Qt 6.8.3 · Python 3.11.9** (`README.md` → *Install*; `docs/GETTING_STARTED.md` → *Prerequisites*). Versions are pinned — newer/older versions are declared *unsupported*. |
| **Platforms** | Windows x64, Linux x64 (Flatpak / Ubuntu 22.04+ .deb), macOS Apple Silicon. |
| **Two editions, one data core** | **Open Source** (this repo, AGPL-3.0, free) vs **Enterprise** (private closed build, proprietary, paid — see §2.2 and §7). `README.md` → *About* and `docs/GETTING_STARTED.md` → *What is Fincept Terminal?* |
| **Release / maintenance** | Open build **one release per month**; the team's daily work is on Enterprise. The repo is stated to **stay public and never be deleted**; everything already released stays released (`README.md` → *How this repo is maintained*). |
| **Code scale (ARCHITECTURE.md §1)** | ~**1,626 C++ source files** (`.cpp`/`.h`), ~**342,000 lines of C++**, ~**1,423 Python scripts**, **54 screens**, ~**50 services**, **16 brokers** (+ 2 crypto exchanges), **26 repositories**, **40+ MCP tools**. Build target: one Qt6 desktop binary per OS. |

### 1.1 Architecture in brief (from `docs/ARCHITECTURE.md` §2–§5)

A deliberate modular monolith — *microservices are an anti-goal for the desktop runtime*:

```
Presentation   : 54 Screens (lazy-instantiated via DockScreenRouter) + 13 DashboardWidgets + DockManager (ADS)
Application    : Bounded contexts — Markets, News, Trading, Agents, AI Chat, Economics, Geopolitics, Portfolio, Workflow, …
Data Plane     : DataHub — one-fetch/many-subscribers pub/sub per topic + CacheManager (SQLite, TTL)
Adapters       : Broker Adapter, MCP Tools, Python Runner, HTTP Client, WS Feed
Infrastructure : Logger, AppConfig, EventBus, SessionManager, AuthManager, Database (SQLite + migrations),
                 SecureStorage (SQLite + AES-256-GCM), Repositories (BaseRepository<T>, 26 impl.)
Platform       : Qt6 — Windows (MSVC) / macOS (Clang) / Linux
```

Hard dependency rules: Presentation → Application → Data Plane → Adapters → Infrastructure → Platform, **never reversed**; contexts communicate via **DataHub topics** or *typed events*, not direct includes (`ARCHITECTURE.md` §2).

`fincept-qt/src/` structure (top level, read directly):

| Folder | Contents / role |
|---|---|
| `app/` | Entry point `main.cpp`, `WindowFrame`, `DockScreenRouter`, `TerminalShell` |
| `core/` | Infrastructure: `config/`, `events/` (EventBus), `logging/`, `session/`, `identity/`, `symbol/`, `telemetry/`, etc. |
| `ui/` | "Obsidian" design system: `theme/`, `widgets/`, `charts/`, `tables/`, `navigation/`, `command/` |
| `network/` | `http/` (HttpClient), `websocket/` (WebSocketClient) |
| `storage/` | `sqlite/` (Database + CacheDatabase + migrations), `cache/`, `secure/`, `repositories/`, `workspace/` |
| `auth/` | `AuthManager` (JWT, guest mode), `AuthApi`, `SessionGuard`, `lock/` |
| `python/` | `PythonRunner` (subprocess bridge via `QProcess`), `PythonSetupManager`, `PythonWorker` |
| `datahub/` | `DataHub.cpp/.h`, `Producer.h`, `TopicPolicy.h` |
| `mcp/` | `McpService`, `McpProvider`, `McpManager`, `dispatch/`, `tools/` (40+ tools) |
| `trading/` | `BrokerInterface.h`, `BrokerRegistry`, `brokers/`, `exchanges/`, `PaperTrading`, `OrderMatcher`, `UnifiedTrading` |
| `algo_engine/` | `AlgoEngine`, `BacktestEngine`, `IndicatorEngine`, `CandleAggregator`, `PositionManager`, `RiskLimits.h`, `fno/` |
| `services/` | ~50 services across 13 bounded contexts (see §3) |
| `screens/` | 54 screens (see §2.3) |

Canonical data flow (`docs/GETTING_STARTED.md` → *How Data Flows*):
`Screen (UI only) → Data Service (fetch + cache) → HTTP API (QNetworkAccessManager, parse QJsonDocument) or PythonRunner → UI updates`.
For agents: `AgentService::start_task → PythonRunner runs scripts/agents/finagent_core/main.py → JSON-lines events → stored in the SQLite agent_tasks table + published to the DataHub topic agent:<kind>:run:<id>` (`ARCHITECTURE.md` §7.3).

---

## 2. 41 Modules / 6 Desks — and the 54 Screens in Code

### 2.1 The "41 modules, 6 desks" claim — its source is Enterprise

`README.md` → *Enterprise*:

> "**41 modules across six desks** — agentic research, quant lab and backtesting, deep fundamental research, markets and execution, macro and global intelligence, and your own workspace. All of it in a [700-page manual](https://fincept.in/manual)."

The six desks (mapped from that sentence):

| # | Desk (Enterprise) | What it means |
|---|---|---|
| 1 | **Agentic research** | 37 AI agents, AI Chat, multi-agent research, Quantcept |
| 2 | **Quant lab & backtesting** | AI Quant Lab, QuantLib Suite, Backtesting, Algo Trading |
| 3 | **Deep fundamental research** | Equity Research, Screener, Relationship Map, M&A Analytics |
| 4 | **Markets & execution** | Markets, Equity Trading, Derivatives, Portfolio, live/paper brokers |
| 5 | **Macro & global intelligence** | Economics, Geopolitics, Maritime, News |
| 6 | **Your own workspace** | Dashboard, Node Editor, Code Editor, Notes, Report Builder, File Manager |

⚠️ **Important note:** the figure **41 modules is an Enterprise-edition claim** (proprietary, closed-source).
The open-source repo read here **does not contain all 41 of those modules** — `ARCHITECTURE.md` §1 counts
**54 screens** in the open-source code, and `README.md` states *"This repo is the free AGPL-3.0 edition"*,
while Enterprise is *"the private, closed-source build the team develops daily"*.
Do not assume all 41 Enterprise modules are available as code in this repo.

Enterprise pricing (`README.md` top + *Enterprise* section):

| Plan | Price | AI credits/month | Note |
|---|---|---|---|
| Exclusive | **$15**/user/month | 400 | — |
| Exclusive+ | **$30**/user/month | 2,000 | Deep research + agent teams ✓ |
| Exclusive Pro ⭐ | **$45**/user/month | 5,000 | + Live broker trading & algo ✓ |

$180–$540/user/year, compared with ~$27,000 for one Bloomberg seat (README claim).
The Enterprise account is separate — a free Fincept login **cannot** sign in to Enterprise.
Fincept account (open-source terminal): **Free, or Pro $10/month** for monthly cloud credits, higher API limits, and priority support.

Related products: **Quantcept** (quantcept.io) — AI research desk: Markets · Backtests · Portfolios · Watchlists · Memory, 800+ primary data sources; Free $0 (350 credits), Alpha $3/30 days, Apex $8/30 days.
**Fincept Data API** (docs.fincept.in): 500+ REST endpoints, 423,000+ instruments, 2,000+ sources, free tier with any account.

### 2.2 Key module list (from the screenshot gallery in `README.md` + the `screens/` folder)

The gallery in `README.md` shows 20 modules (images in `images/`):

Dashboard · Markets · Equity Research · Equity Trading · Portfolio · News · AI Chat · Economics ·
Backtesting · Algo Trading · Node Editor · Code Editor · AI Quant Lab (QuantLab) · QuantLib Suite ·
Equity Screener · Relationship Map · Derivatives · Surface Analytics · Geopolitics · M&A Analytics.

### 2.3 Evidence in code: 54 screen folders in `fincept-qt/src/screens/`

Top-level listing of `fincept-qt/src/screens/` as read:

```
about/  action_center/  agent_config/  ai_chat/  ai_quant_lab/  akshare/  algo_trading/
alpha_arena/  alt_investments/  asia_markets/  auth/  backtesting/  calendars/  chat_mode/
code_editor/  common/  crypto_center/  crypto_trading/  dashboard/  data_mapping/
data_sources/  dbnomics/  derivatives/  devtools/  docs/  economics/  equity_research/
equity_trading/  excel/  file_manager/  fno/  geopolitics/  gov_data/  info/  launchpad/
ma_analytics/  maritime/  markets/  mcp_servers/  news/  node_editor/  notes/  polymarket/
portfolio/  portfolio_monitor/  profile/  quantlib/  recovery/  relationship_map/
report_builder/  screener/  settings/  setup/  support/  surface_analytics/  trade_viz/  watchlist/
```

This is consistent with `ARCHITECTURE.md` §1 ("Screens: 54 (lazy-instantiated)") and §5.1
(`WindowFrame_Setup.cpp` registers 54 lazy screen factories with `DockScreenRouter`).

### 2.4 Evidence in code: ~50 services in `fincept-qt/src/services/`

```
agent_tasks/  agents/  ai_quant_lab/  akshare/  algo_trading/  alpha_arena/  alt_investments/
asia_markets/  backtesting/  billing/  cloud/  coding_agents/  company_snapshot/  connectivity/
connectors/  crypto/  data_mapping/  data_normalization/  data_sources/  databento/  dbnomics/
economics/  equity/  feeds/  file_manager/  fincept_data/  geopolitics/  gov_data/  harness/
instruments/  llm/  ma_analytics/  maritime/  markets/  news/  notebooks/  notifications/
options/  polymarket/  portfolio/  prediction/  pushpins/  python_cli/  quantlib/
relationship_map/  report_builder/  screener/  sectors/  stt/  tts/  updater/  voice_trigger/
wallet/  web_scrape/  workflow/
```

Bounded contexts (`ARCHITECTURE.md` §4, 13 contexts): Markets, News, Economics, Geopolitics, Trading,
Portfolio, Crypto, Derivatives, Predictions, Agents, AI Chat, Workflow, Identity — each with its own
DataHub topic prefix, e.g. `market:*`, `news:*`, `econ:*`, `broker:<id>:*`, `portfolio:*`,
`derivatives:*`, `agent:<kind>:run:<id>`, `workflow:*`.

---

## 3. Complete Features + Advantages

### 3.1 Open-build feature summary (`README.md` → *What's in the open build*)

- **Analytics** — DCF, portfolio optimisation, VaR/Sharpe, derivatives pricing, fixed income, alternatives, plus an **18-module QuantLib suite**.
- **AI** — **37 agents** (trader/investor, economics, and geopolitics); **bring your own key** (OpenAI, Anthropic, Gemini, Groq, DeepSeek, OpenRouter, Ollama).
- **Data** — **100+ connectors**: FRED, IMF, World Bank, DBnomics, AkShare, Polygon, Kraken, Yahoo Finance, government APIs.
- **Trading** — crypto & equity feeds, **paper-trading engine**, **16 broker integrations**.
- **Automation** — visual node editor, MCP tools, **AI Quant Lab** (ML, factor discovery, RL).
- **Global intelligence** — maritime tracking, geopolitical analysis, relationship mapping.

### 3.2 Features by area (summarised from README + ARCHITECTURE + GETTING_STARTED + `src/` structure)

| Area | Features (evidence) |
|---|---|
| **Dashboard & Workspace** | Multi-widget dashboard (13 `DashboardWidgets`, `BaseWidget`), multi-window/multi-panel via ADS `CDockManager`, saved layouts & sessions (`SessionManager`), command palette, F-key bar, status bar, pushpins, notifications, notes, file manager, report builder. |
| **Markets** | Equity/FX/commodity quotes & history, watchlists, sectors, symbol search, calendars, Asia Markets, AkShare (China data). Services: `services/markets/`, `services/sectors/`, `services/feeds/`. |
| **Equity Research** | Deep fundamental research, company snapshot, DCF, financial statements. Screen `equity_research/`, services `services/equity/`, `services/company_snapshot/`. |
| **Portfolio** | Holdings aggregation, P&L, allocation, portfolio optimisation, VaR/Sharpe, portfolio monitor. Screens `portfolio/`, `portfolio_monitor/`, service `services/portfolio/`, `trading/UnifiedPortfolioService`. |
| **News** | Aggregation, clustering, monitors, dedup, deviation detection. `News` context, topic `news:*`; screen `news/`, service `services/news/`. |
| **AI Chat & Agents** | Multi-provider LLM chat, **37 agents** (hedge-fund, geopolitics, economics, trader, finagent), persistent agent tasks in SQLite (crash-resume), 40+ MCP tools, coding agents, STT/TTS/voice trigger. Screens `ai_chat/`, `agent_config/`, `chat_mode/`; services `services/agents/`, `services/llm/`, `services/agent_tasks/`; `mcp/` + `McpProvider`/`ToolDispatcher`. |
| **Economics** | FRED, DBnomics, government data (gov data), World Bank, IMF indicators. Screens `economics/`, `dbnomics/`, `gov_data/`; services `services/economics/`, `services/dbnomics/`, `services/gov_data/`. |
| **Screener** | Multi-criteria equity screener. Screen `screener/`, service `services/screener/`. |
| **Derivatives & F&O** | Option chains, derivatives pricing, surface analytics (vol surface), options strategy builder (`OptionsStrategyBuilder`), F&O. Screens `derivatives/`, `surface_analytics/`, `fno/`; service `services/options/`; `trading/` + `algo_engine/fno/`. |
| **Backtesting** | C++ backtest engine (`algo_engine/BacktestEngine`, `CandleAggregator`, `PerformanceMetrics`, `ExecutionModel`), screen `backtesting/`, service `services/backtesting/`. |
| **Algo Trading** | Algo engine (`AlgoEngine`, `AlgoScanner`, `RealtimeScanRunner`, `ScanMonitor`, `ConditionEvaluator`, `IndicatorEngine`, `PositionManager`, `RiskLimits.h`, `DeploymentRunner`), screen `algo_trading/`, service `services/algo_trading/`. |
| **Node Editor & Workflow** | Visual node editor, DAG executor, scheduled flows. Screen `node_editor/`; service `services/workflow/`; `Workflow` context, topic `workflow:*`. |
| **QuantLab & QuantLib** | AI Quant Lab: ML, factor discovery, RL. QuantLib Suite, 18 modules. Screens `ai_quant_lab/`, `quantlib/`; services `services/ai_quant_lab/`, `services/quantlib/`. |
| **Code Editor** | In-app code editor (+ Excel?). Screens `code_editor/`, `excel/`; services `services/notebooks/`, `services/coding_agents/`. |
| **Geopolitics & Maritime** | HDX events, ACLED, maritime tracking, relationship mapping, M&A analytics, prediction markets (Polymarket, Kalshi). Screens `geopolitics/`, `maritime/`, `relationship_map/`, `ma_analytics/`, `polymarket/`; services `services/geopolitics/`, `services/maritime/`, `services/relationship_map/`, `services/ma_analytics/`, `services/prediction/`, `services/polymarket/`. |
| **Crypto & Alternatives** | Crypto center/trading, Hyperliquid & Kraken (WebSocket), on-chain, wallet; alt investments. Screens `crypto_center/`, `crypto_trading/`; service `services/crypto/`; `trading/exchanges/`. |
| **Trading / Broker** | See §3.3. |
| **Data Sources & Mapping** | 100+ connectors, data mapping & normalisation, Databento, Fincept Data API. Screens `data_sources/`, `data_mapping/`; services `services/data_sources/`, `services/connectors/`, `services/data_mapping/`, `services/data_normalization/`, `services/fincept_data/`, `services/databento/`. |
| **Alpha Arena** | Screen `alpha_arena/`, service `services/alpha_arena/` — strategy arena/competition (details not described in the README; do not assume its features before reading its code). |

### 3.3 Trading: 16 brokers + 2 crypto exchanges + paper trading

`ARCHITECTURE.md` §5.1 `trading/`:

> 16 broker implementations: **Zerodha, Fyers, Upstox, IBKR, Alpaca, Saxo, Kotak, Angel One, Dhan, AliceBlue, FivePaisa, Groww, IIFL, Motilal, Shoonya, Tradier**.
> Crypto exchanges: **Hyperliquid, Kraken**.

Contract: `BrokerInterface.h` — base contract with 32 virtual methods (described as *"shallow-but-wide"* today; refactor target: a deeper `BrokerAdapter`). There are `BrokerRegistry`, `BrokerHttp` (synchronous-blocking HTTP helper — **must be called from a worker thread**), `OrderMatcher`, `PaperTrading`, `UnifiedTrading` — three coherent engines: live routing, paper simulation, matching/SL/TP triggers.
Shared vocabulary in `TradingTypes.h` (`UnifiedOrder`, `BrokerOrderInfo`, `BrokerPosition`).
Also: `SmartOrderEngine`, `OrderValidator`, `OrderRiskGate`, `AccountManager`, `StrategyPortfolio`.

### 3.4 Advantages (worth imitating — as *ideas*, not code)

1. **Extraordinary breadth in one app**: research + markets + portfolio + news + macro + quant + trading + AI agents in a single workstation — a differentiator vs terminals that only do charting.
2. **DataHub — one-fetch/many-subscribers**: one fetch per (topic, source), all subscribers (Markets, Watchlist, Dashboard, AI Chat) get free updates; cache + live feed unified; a failing producer serves *last-known-good* with retry backoff (`ARCHITECTURE.md` §7.1, §6.3). This pattern is **very suitable** for imitation on the web (pub/sub + TTL cache).
3. **Bounded contexts + stable public contracts**: DataHub topics, `Producer`, `IBroker`, `Instrument` (canonical symbol vocabulary), `BaseRepository<T>`, `IStatefulScreen`, MCP tool JSON schemas (`ARCHITECTURE.md` §8). MyStockApp can imitate this contract discipline from day one.
4. **Bring-your-own-key AI**: not locked to one LLM; provider routing (OpenAI/Anthropic/Gemini/Groq/DeepSeek/OpenRouter/Ollama) + 40+ MCP tools as a shared *tool surface* for chat, agents, and the node editor.
5. **Paper trading as a safe bridge** before live trading: simulation + order matching + SL/TP in `PaperTrading`/`OrderMatcher`, separated from live routing.
6. **Node editor / workflow DAG + scheduled flows**: codeless visual automation — a differentiating feature rare in web stock apps.
7. **Native performance & local offline-first**: dual SQLite (Database + CacheDatabase), forward-only versioned migrations, `SecureStorage` AES-256-GCM, TTL cache — all important state stored locally with *crash-resume* for agent tasks.
8. **Data openness**: 100+ connectors + Fincept Data API (500+ endpoints) — a *pluggable* connector architecture (`Producer` + `DataMappingTestClient`).

---

## 4. Data Sources & API Key / Account Requirements

### 4.1 Data principle (`README.md` → *Where the data comes from*) — important!

> "**Fincept owns the code in this repository — not the market data you view with it.** The terminal is software that runs on your computer. Fincept does not supply, sell or resell exchange price data through it."

- Prices are fetched **on the user's machine, from sources the user chooses**: broker accounts, public exchange feeds, or providers such as Yahoo Finance — **with the user's own login/API key**.
- Each source has its own rules; exchange/broker data is generally **for personal use only**. Displaying it publicly / forwarding it to others usually needs an exchange licence (for NSE, from NSE Data & Analytics). Broker APIs such as Kite Connect are for personal use.
- Fincept account features — sign-in, AI with Fincept credits, and (if enabled) watchlist & portfolio sync — use Fincept servers.

### 4.2 List of sources mentioned

| Group | Sources (mentioned in README / ARCHITECTURE / `services/` structure) |
|---|---|
| Markets / prices | Yahoo Finance, Polygon, AkShare, Databento, Fincept Data API (500+ endpoints, 423,000+ instruments, 2,000+ sources), Kraken, Hyperliquid |
| Macro / government | FRED, IMF, World Bank, DBnomics, government APIs, `gov_data` |
| News | Internal news aggregator (`services/news/`) — specific providers not detailed in the README |
| Crypto / on-chain | Kraken, Hyperliquid, wallet/on-chain (`services/crypto/`) |
| Prediction | Polymarket, Kalshi (`services/prediction/`, `services/polymarket/`) |
| Geopolitics | HDX events, ACLED, maritime (`services/geopolitics/`, `services/maritime/`) |
| AI / LLM | OpenAI, Anthropic, Gemini, Groq, DeepSeek, OpenRouter, Ollama (BYOK) |

### 4.3 Accounts & API keys the end user needs

| Requirement | Details |
|---|---|
| **Fincept account** | Optional for guests (`Continue as Guest` — `GETTING_STARTED.md` → *Verify Everything Works*). Free, or **Pro $10/month** (cloud credits, higher API limits, priority support). Needed for sign-in, AI with Fincept credits, watchlist/portfolio sync. `AuthManager::session()` is the canonical source of Fincept credentials (`ARCHITECTURE.md` §5.1 `auth/`). |
| **LLM key (BYOK)** | Required to use AI in the open build: one of OpenAI / Anthropic / Gemini / Groq / DeepSeek / OpenRouter / Ollama. Token costs are paid by the user, *"charged per token with no ceiling"* (`README.md` → *About*). |
| **Data provider API key** | Per source: Polygon, Databento, etc. — each with its own account & limits. Many sources are free (FRED, World Bank, Yahoo Finance) but still subject to their own ToS. |
| **Broker account** | Per broker for live trading (16 brokers in §3.3) — per-broker OAuth in `trading/auth/`, tokens stored in `SecureStorage`. |
| **Credential storage** | `SecureStorage` — SQLite + AES-256-GCM, key derived from `machineUniqueId`; 22 API keys injected into Python subprocesses per call; unknown credential-shaped env vars are **stripped** so they cannot leak via `/proc/<pid>/environ` (`ARCHITECTURE.md` §5.1 `python/`, §6.4). |

### 4.4 Build/dev requirements (if MyStockApp wants to study/quote its code)

`docs/GETTING_STARTED.md`: C++20 compiler (MSVC 19.40+ / GCC 12.3+ / Apple Clang 15.0+), **CMake ≥3.27, Qt 6.8.3, Python 3.11.x**; optional Ninja + ccache. First-time Python setup: uv 0.7.12 + Python 3.11.9, venv `venv-numpy2` (27 essential packages, ~80 MB) then the optional full set (several GB, two venvs `venv-numpy1` + `venv-numpy2`) — `ARCHITECTURE.md` §11.
Note for MyStockApp: **these are desktop C++ build requirements, not web app requirements** — do not copy them verbatim.

---

## 5. What CAN Be Used / Imitated for MyStockApp (Web App)

Principle: **imitate ideas, patterns, and feature lists — do not copy C++/Qt code, and do not claim closed-source Enterprise modules.**

### 5.1 Very suitable — adopt as patterns/design (priority P0)

| Fincept pattern / feature | Web adaptation for MyStockApp |
|---|---|
| **DataHub pub/sub + CacheManager TTL** (`datahub/`, `ARCHITECTURE.md` §7.1) | Server event bus + cache (Redis / DB) with topics `market:*`, `news:*`, `portfolio:*`; one fetch per (symbol, source), fan-out to all UI components; serve *last-known-good* when a provider fails. |
| **Bounded contexts + stable contracts** (`ARCHITECTURE.md` §4, §8) | Separate backend modules per context (Markets, News, Economics, Portfolio, Trading, Agents, Workflow) with explicit API/topic contracts; forbid reversed dependencies from the start. |
| **Multi-widget dashboard + saved layout** (`screens/dashboard/`, `core/session/`) | Web dashboard whose widgets can be added/arranged/saved per user (state in the DB, not only localStorage). |
| **Watchlist + Markets + Screener** (`screens/markets/`, `watchlist/`, `screener/`) | Core P0 MyStockApp features: quotes, charts, watchlists, multi-criteria screener. |
| **Equity Research: company snapshot + DCF + financial statements** (`screens/equity_research/`) | Per-issuer research page: summary, ratios, simple DCF, statement history. |
| **Portfolio: holdings, P&L, allocation, VaR/Sharpe, optimisation** (`screens/portfolio/`) | Portfolio module P0/P1 with calculations in the backend, not in the UI. |
| **News: aggregation + clustering + dedup + monitors** (`services/news/`) | News feed with topic dedup & clustering, keyword monitors. |
| **Economics: FRED / World Bank / DBnomics** (`services/economics/`) | Macro module with free connectors first (FRED, World Bank) — no expensive API key at the start. |
| **BYOK LLM + tool surface (40+ MCP tools)** (`mcp/`, `services/llm/`) | Web AI Chat with a user-selectable provider + tool-functions that call internal services (quotes, news, screener) — not an LLM inventing numbers. Note D5: MyStockApp's own agent runs in the user's harness and reads these documents; any in-app LLM call is a new decision — ask the user first. |
| **Paper trading separated from live** (`trading/PaperTrading`, `OrderMatcher`) | Simulation as the safe default mode; live trading only when a broker is connected and explicitly enabled. |
| **QuantLib / analytics: DCF, VaR/Sharpe, derivatives pricing** (`screens/quantlib/`) | Python analytics library in the backend (not C++): compute indicators, risk, and valuation as a service. |
| **Python as the analytics engine** (`python/PythonRunner`, `scripts/` 1,423 files) | MyStockApp web: Python backend (FastAPI etc.) for analytics — this is actually **more natural** on the web than Fincept's C++→Python-subprocess pattern. |

### 5.2 Suitable — later phases (P1/P2)

| Fincept feature | Adaptation note |
|---|---|
| Backtesting (`algo_engine/BacktestEngine`, `screens/backtesting/`) | Python backtest engine in the backend + results UI (equity curve, drawdown, metrics). Start with simple strategies. |
| Algo Trading / AlgoScanner (`algo_engine/`, `screens/algo_trading/`) | Rule-based scanner & alerts first (P1); automated live execution much later (P2+) and only with explicit approval + risk gate. |
| Node Editor / Workflow DAG (`screens/node_editor/`, `services/workflow/`) | P2: web-based visual workflow (e.g. React Flow) + scheduler; not in P0. |
| AI Quant Lab: ML, factor discovery, RL (`screens/ai_quant_lab/`) | P2: separate experiment lab; needs server resource isolation & compute limits. |
| Derivatives / Surface Analytics / F&O (`screens/derivatives/`, `surface_analytics/`, `fno/`) | P1/P2: start with option chains & simple payoffs; 3D surfaces later. |
| Code Editor + Notebooks (`screens/code_editor/`, `services/notebooks/`) | P2: in-browser strategy editor (Monaco) + sandboxed execution. |
| Relationship Map, M&A Analytics (`screens/relationship_map/`, `ma_analytics/`) | P2: company relationship graph; needs a clear relationship-data source. |
| Geopolitics, Maritime, Polymarket (`screens/geopolitics/`, `maritime/`, `polymarket/`) | P2 or *cut*: high value for global research, but its data sources are specific (HDX/ACLED/maritime) and not cheap. |
| Crypto Center (`screens/crypto_center/`, `crypto_trading/`) | P1: if MyStockApp covers crypto — start with prices & portfolio, not live exchange trading. |
| Report Builder, Notes, File Manager | P1: PDF export reports & per-issuer research notes. |

### 5.3 Does NOT fit / do not imitate verbatim

| Thing in Fincept | Why it does not fit the MyStockApp web app |
|---|---|
| **Native Qt6/C++20 desktop, single binary** (`README.md`, `ARCHITECTURE.md`) | MyStockApp is a **web app**. Qt Widgets, ADS docking, `QProcess`, `QNetworkAccessManager` have no web equivalents — imitate the *behaviour*, not the implementation. Do not port C++ to the web. |
| **Enterprise edition (41 modules, proprietary)** | **Closed-source, not in this repo.** Must not be copied, claimed, or assumed available. Enterprise features (private datasets, point-in-time history, managed multi-agent research, SSO/SAML, audit log, RBAC, SLA) are paid Fincept products. |
| **Distributing as a service from AGPL code without publishing source** | See §7 — the biggest legal risk. |
| **16 specific brokers (mostly India: Zerodha, Groww, Angel One, etc.) + C++ `BrokerEnumMap`** | Fincept's broker list is oriented to specific Indian/global markets. MyStockApp must choose brokers relevant to its user (e.g. US brokers for US stocks/ETFs) and build its own adapters — the `BrokerInterface`/`UnifiedOrder` pattern may be imitated, the list must not be copied blindly. |
| **Python via `QProcess` subprocess + 2 venvs (numpy1/numpy2, 0.5–1.5 s cold start per call, 3-process cap)** (`ARCHITECTURE.md` §5.1 `python/`, §10) | This is a desktop *workaround*. On the web, Python analytics should be a persistent service (API/worker pool), not a spawned process per call. |
| **Credential storage based on `machineUniqueId` + local SQLite** (`ARCHITECTURE.md` §6.4) | On the web, credentials must live on the server with proper encryption & secret management (KMS/vault), not a key derived from a local machine. |
| **~3,300-line CMake monolith, 40+ `::instance()` singletons** (`ARCHITECTURE.md` §5, §10) | A weakness Fincept itself acknowledges — do not imitate the build/monolith structure and global singletons. |
| **Full Python library set of several GB + first install ~10 s–1 min** (`ARCHITECTURE.md` §11) | Not relevant for the web; backend dependencies must be containerised/pinned on the server, not downloaded on the user's machine. |
| **Alpha Arena, alt investments, etc. not explained in the README** | Do not imitate features visible only as folder names without reading their implementation. |

---

## 6. Risks / Limitations (from the repo itself)

From `docs/ARCHITECTURE.md` §10 (*Known weaknesses*) and §6, plus README notes:

| Risk / limitation | Impact for MyStockApp if imitated unknowingly |
|---|---|
| **60–75% duplication across the 16 broker implementations** (`BrokerEnumMap` migration done 14/16) | Broker adapters must be designed *data-driven* (endpoint/field/error tables) from the start, not copy-pasted per broker. |
| **40+ `::instance()` singletons** | Hard to test; static-init ordering risk. MyStockApp: dependency injection, not global singletons. |
| **Stringly-typed EventBus, O(n) lookup, phantom events possible** | The web event bus must be typed/explicitly schemed. |
| **13–15 thin services wrapping Python scripts; 10+ services hardcode Python script paths** | Named script catalogue + explicit input/output schemas; do not hardcode paths. |
| **3-layer caching (CacheManager + ad-hoc QHash + service debouncers)** | One official cache source; forbid ad-hoc caches in the UI. |
| **Python cold start 0.5–1.5 s per call; screens never unload (100–250 MB/window)** | On the web: persistent workers + lazy-loaded UI modules + per-session memory limits. |
| **5 screen files >1,000 lines; 6 screens violate the no-HTTP rule; ~3 screens carry domain logic** | Discipline: screens/components only render; logic lives in services. |
| **Slow build / RAM: final link needs ~3–4 GB; 12 parallel jobs need 15–48 GB** (`GETTING_STARTED.md` → *Troubleshooting*) | Not a web problem, but a reminder: a large C++ monolith has build costs a web stack does not. |
| **Open-source releases once a month; the team focuses on Enterprise** | Do not depend on upstream for fast fixes; if quoting code, MyStockApp must be able to maintain it itself. |
| **Data is not Fincept's; exchange/broker licences restrict redistribution** (`README.md` → *Where the data comes from*) | A MyStockApp web app **must not** re-display licensed exchange data publicly without a licence — this applies more strictly to a web service than to a personal desktop app. |
| **LLM cost per token with no ceiling in the open build** | MyStockApp needs per-user quotas/limits & cost guardrails from the start. |
| **Telemetry opt-in, off by default** | Imitate this: telemetry must be opt-in & explicit. |

---

## 7. Licence, Trademark & Distribution Limits — ⚠️ Most Important Section

### 7.1 AGPL-3.0 — strong copyleft (not permissive)

`README.md` → *License* (summarised, not copied in full):

> "**AGPL-3.0-or-later** … Free for personal use, learning and academic research. AGPL-3.0 is **strong copyleft, not permissive**: distribute a modified build, **or run one as a service other people reach, and you must publish your changes under the same licence.** For most legal teams that is the row that ends the discussion — which is why firms take **Enterprise**, which is proprietary and carries no copyleft obligations to manage. Personal, non-distributed use carries no obligations."

What this means for MyStockApp:

1. **Reading & studying this repo for planning is safe** — that is what this document does.
2. **Copying FinceptTerminal code into MyStockApp and then running MyStockApp as a web service other people can reach = triggers AGPL obligations**: the related changes/code must be published under the same licence (AGPL-3.0). This applies even if the AGPL code is only used in the backend server (the AGPL *network use* clause — unlike ordinary GPL).
3. **Imitating ideas/features/architecture patterns** (DataHub, bounded contexts, module lists, dashboard UX) **is not the same** as copying code — ideas are not covered by code copyright, but the boundary must be guarded: write the MyStockApp implementation from scratch with its own web stack, do not *port* Fincept C++/Python files.
4. **No separate commercial licence is sold** for this repo: *"Fincept no longer sells a separate commercial or academic licence for this repository. Commercial, enterprise and university needs are served by Fincept Terminal Enterprise."*
5. If MyStockApp ever does want to use Fincept code directly, the only options are: (a) fully comply with AGPL (publish source), or (b) buy Enterprise. **This decision must be made before a single line of Fincept code enters MyStockApp — and should be discussed with a legal adviser, not decided from this document.**

### 7.2 Trademark

`README.md` → *License*:

> "**Trademarks.** 'Fincept', 'Fincept Terminal' and the Fincept logo are trademarks of Fincept Corporation. Use in any forked, derivative, rebranded or commercial product requires prior written permission."

→ MyStockApp **must not** use the "Fincept"/"Fincept Terminal" name/logo, and must not market itself as Fincept or its affiliate. The name "MyStockApp" is correct as its own name.

### 7.3 Data & broker — derived limits

- Market data is not Fincept's; public redistribution of exchange data (e.g. NSE/BSE) needs an exchange licence; broker APIs (e.g. Kite Connect) are for personal use (`README.md` → *Where the data comes from*).
- For the MyStockApp web app: choose data providers whose ToS **permit** display to web users (check each provider's ToS: Yahoo Finance, Polygon, FRED, World Bank, etc.), and do not assume "Fincept can, so we can".

---

## 8. Feature → Proposed MyStockApp Module Mapping Table

Priorities: **P0** = MVP · **P1** = after the MVP is stable · **P2** = backlog/experiments · **✂️** = not carried over.

| # | FinceptTerminal feature (source) | Proposed MyStockApp module | Priority | Web adaptation note |
|---|---|---|---|---|
| 1 | Multi-widget dashboard + saved layout (`screens/dashboard/`, `core/session/`) | **Dashboard** — quote widgets, compact watchlist, news, portfolio snapshot; per-user layout | P0 | Layout state in the server DB |
| 2 | Markets: quotes, history, sectors (`screens/markets/`, `services/markets/`) | **Markets** — market page + issuer detail + charts | P0 | Web DataHub + TTL cache |
| 3 | Watchlist (`screens/watchlist/`) | **Watchlist** (inside Markets/Dashboard) | P0 | Synced per account, not local |
| 4 | Equity Research: snapshot, DCF, financial statements (`screens/equity_research/`) | **Equity Research** — issuer profile, ratios, DCF | P0 | Start with free fundamental data |
| 5 | Portfolio: holdings, P&L, allocation, VaR/Sharpe (`screens/portfolio/`) | **Portfolio** — manual holdings + CSV import first | P0 | Risk calculations in the backend |
| 6 | News: aggregation, clustering, dedup (`screens/news/`, `services/news/`) | **News** — feed + topic clustering + monitors | P0 | Dedup required from the start |
| 7 | AI Chat + 37 agents + MCP tools (`screens/ai_chat/`, `mcp/`) | **AI Chat & Research Assistant** — chat + tools (quotes/news/screener) | P1 | The LLM must not invent numbers; all numbers go through tools. Note D5: the agent runs in the user's own harness; no direct in-app LLM API calls without a new user decision |
| 8 | Economics: FRED/World Bank/DBnomics (`screens/economics/`) | **Economics / Macro** — indicators + charts | P1 | Free connectors first |
| 9 | Screener (`screens/screener/`) | **Screener** — multi-criteria filters + saved presets | P1 | Queries in the backend, not in the browser |
| 10 | Backtesting (`algo_engine/BacktestEngine`, `screens/backtesting/`) | **Backtesting** — simple strategies + metrics | P1 | Persistent Python engine |
| 11 | Paper Trading + OrderMatcher (`trading/PaperTrading`) | **Paper Trading** — order & position simulation | P1 | Safe default before live trading |
| 12 | QuantLib Suite, 18 modules + DCF/VaR (`screens/quantlib/`) | **Analytics / Quant** (library inside Research & Portfolio) | P1 | Do not make it a separate module in P0 |
| 13 | Algo Trading / Scanner (`algo_engine/`, `screens/algo_trading/`) | **Algo & Scanner** — scanner + rule-based alerts | P2 | Automated live execution: P2+ with a risk gate |
| 14 | Node Editor / Workflow DAG (`screens/node_editor/`) | **Automation / Workflow** — web node editor | P2 | React Flow + scheduler |
| 15 | AI Quant Lab: ML, factor, RL (`screens/ai_quant_lab/`) | **QuantLab** — separate experiment lab | P2 | Resource isolation & compute quotas |
| 16 | Derivatives / Surface / F&O (`screens/derivatives/`, `surface_analytics/`) | **Derivatives** — option chain + payoff | P2 | Needs licensed derivatives data |
| 17 | Code Editor + Notebooks (`screens/code_editor/`) | **Strategy Studio** — in-browser strategy editor | P2 | Sandboxed execution |
| 18 | Relationship Map, M&A (`screens/relationship_map/`, `ma_analytics/`) | **Relationship / M&A** (part of Research) | P2 | Needs a relationship-data source |
| 19 | Geopolitics, Maritime, Polymarket (`screens/geopolitics/`, `maritime/`) | **Global Intelligence** | P2 / ✂️ | High research value, data costs not small — revisit when P1 is done |
| 20 | Crypto Center (`screens/crypto_center/`) | **Crypto** (prices + portfolio) | P1 | No live exchange at the start |
| 21 | Data Sources / Mapping (`screens/data_sources/`) | **Data Connectors** (settings) — connector list + user API keys | P0 | `Producer` pattern + connector catalogue; secrets in the server vault |
| 22 | Report Builder, Notes, File Manager | **Reports & Notes** — PDF export + research notes | P1 | — |
| 23 | 16 brokers + live trading (`trading/brokers/`) | **Broker Integrations** — per-broker adapters | P2 | Choose relevant brokers (US brokers for US stocks/ETFs); do not copy Fincept's India list |
| 24 | Enterprise: SSO/SAML, RBAC, audit log, SLA | **(Not carried over)** — outside the MyStockApp MVP scope | ✂️ | Only relevant if there is ever a team/enterprise tier of its own |
| 25 | Alpha Arena, Alt Investments, Asia Markets, AkShare | **(Deferred)** — evaluate after P0/P1 against real user needs | P2 / ✂️ | Do not imitate just because a folder exists |

### 8.1 Suggested build order (from the mapping above)

1. **P0 — web foundation:** Auth + Dashboard + Markets/Watchlist + Equity Research + Portfolio (manual) + News + Data Connectors (FRED, World Bank, Yahoo Finance) + web DataHub (pub/sub + TTL cache) + secure key store.
2. **P1 — depth:** Screener, Economics, AI Chat (tool-grounded), Backtesting, Paper Trading, Quant analytics, Crypto (prices), Reports & Notes.
3. **P2 — differentiation:** Algo/Scanner, Node Editor/Workflow, QuantLab, Derivatives, Strategy Studio, Relationship/M&A, Global Intelligence (if data is available & legal).

---

## 9. Decisions to Make Before Coding

1. **Licence:** state in writing — MyStockApp is built from scratch (clean-room implementation), **not copying AGPL FinceptTerminal code**; if its code is ever to be used, decide AGPL vs Enterprise **before** integration. (See §7.)
2. **Data providers for the web:** choose providers whose ToS permit web display (not merely "fetchable from a personal desktop").
3. **Brokers:** decide MyStockApp's target markets & brokers (not Fincept's 16 brokers); live trading deferred to P2.
4. **AI:** the agent runs in the user's own harness and reads these documents; any in-app LLM call is a new decision — ask the user first. Set LLM cost quotas & guardrails from P1.
5. **P0 scope:** lock in the 6–7 P0 modules in §8.1 — do not carry the 41 Enterprise modules into the MVP.

---

## 10. Sources & Verification Trail

- `FinceptTerminal/README.md` — identity, v4.5.3, AGPL-3.0, Enterprise 41 modules/6 desks + $15/$30/$45 pricing, 100+ connectors, 37 agents, 16 brokers, paper trading, BYOK LLM, data principle, trademark.
- `FinceptTerminal/docs/ARCHITECTURE.md` — scale (~1,626 C++ files, ~342,000 LOC, 1,423 Python scripts, 54 screens, ~50 services, 26 repos, 40+ MCP tools), layer diagram, 13 bounded contexts, DataHub, public contracts, weaknesses (§10), bundled Python (§11). Document status: living document as of 2026-05; architecture version 5.0.0-draft.
- `FinceptTerminal/docs/GETTING_STARTED.md` — pinned toolchain (CMake 3.27.7, Qt 6.8.3, Python 3.11.9), project structure, data flow, contribution pattern.
- `FinceptTerminal/fincept-qt/src/` — top-level listing: `app/`, `core/`, `ui/`, `network/`, `storage/`, `auth/`, `python/`, `datahub/`, `mcp/`, `trading/`, `algo_engine/`, `services/` (~50 subfolders), `screens/` (54 subfolders). The broker list (16 names) was taken from `ARCHITECTURE.md` §5.1 `trading/` (not from a listing of the broker folder, which was not opened in this analysis).
- **What was not done:** no `exec`/terminal/git/build, no running `rea`, no opening files outside those assigned (README, ARCHITECTURE, GETTING_STARTED, `src/` listing). The ~120 MB repo size figure comes from the task brief, not a measurement in this analysis.

---

*This document is a planning-level reverse-engineering result (reading structure, feature claims, and architecture). The detailed behaviour of each screen/service (e.g. Alpha Arena, Alt Investments) requires reading each implementation file before it is used as a specification — do not treat a folder name as a feature specification.*
