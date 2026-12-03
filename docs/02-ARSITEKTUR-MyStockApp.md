# 02 — MyStockApp Architecture

> This is the **proposed** architecture, a synthesis of the 5 repos. It is not a copy of any one repo's architecture.
> Updated 2026-11-27: the system model became **AI agent + visualisation web** (not a web app that executes everything). Documents are in English; the UI is in English; interaction with the user is in Bahasa Indonesia.

## Big picture

```
  ┌──────────────────────────────────────────────────────────────────┐
  │  USER (1 person)                                                 │
  │  interacts mainly via CHAT with the AI AGENT (Bahasa Indonesia)  │
  └──────────────┬───────────────────────────────────┬───────────────┘
                 │ conversation                      │ opens browser
                 ▼                                   ▼
  ┌──────────────────────────────┐     ┌────────────────────────────┐
  │  AI AGENT (processing centre)│     │  WEB — VISUALISATION ONLY  │
  │  Main agent + specialist     │     │  Dashboard · Chart ·       │
  │  agents + skills             │     │  Watchlist (CRUD) ·        │
  │                              │     │  Screener · Reports ·      │
  │  Calls TOOLS:                 │     │  Portfolio (view)          │
  │   · Data tools (price API,   │     │                            │
  │     fundamentals, news)      │     │  Does NOT execute          │
  │   · Compute (indicators,     │     │  any program.              │
  │     valuation, risk)         │     │  Only calls APIs:          │
  │   · Backtest Engine          │     │   · GET data & results     │
  │   · ML / Strategy Lab        │     │   · CRUD watchlist         │
  │   · Paper Trading ledger     │     └─────────────┬──────────────┘
  └──────────────┬───────────────┘                   │
                 │ tools / internal API              │ read API +
                 ▼                                   │ watchlist CRUD
  ┌──────────────────────────────────────────────────▼───────────────┐
  │                    API / Backend (single-user)                   │
  │  · Read API: prices, watchlists, reports, portfolio, run log     │
  │  · Watchlist API: CRUD watchlists & assets                       │
  │  · Agent Tools API (called only by the agent, NOT by the web):   │
  │    data, compute, backtest, ML, paper trading                    │
  │  · Single-user auth · user's API keys encrypted · Audit log      │
  └──────┬──────┬──────┬──────┬───────────────────────────────────────┘
         │      │      │      │
  ┌──────▼──┐ ┌─▼────┐ ┌▼────┐ ┌▼──────────┐
  │ Data    │ │Back- │ │ ML /│ │ Paper     │
  │ Service │ │test  │ │ Lab │ │ Trading   │
  └──────┬──┘ └─┬────┘ └┬────┘ └┬──────────┘
         │      │       │       │
  ┌──────▼──────┐ ┌────▼──┐ ┌──▼──────┐ ┌────────────┐
  │ Market data │ │ OHLCV │ │ Training│ │ Virtual    │
  │ providers   │ │ +     │ │ jobs    │ │ ledger     │
  │ (Yahoo, …)  │ │ cache │ │ (async) │ │            │
  └─────────────┘ └───────┘ └─────────┘ └────────────┘
              ┌────────────────────────┐
              │  Postgres + Redis +    │
              │  Object storage (file  │
              │  Parquet/artefacts)    │
              └────────────────────────┘
```

**Binding separation rules:**

- **The web never calls an execution endpoint.** The web only calls: (a) the read API, (b) the watchlist CRUD API. Backtest/ML/data-processing/paper-trading-order endpoints can only be called by the agent (server-side, with agent credentials — not from the browser).
- **The agent is the only trigger of execution.** The user asks in chat ("backtest an MA-cross strategy for AAPL over the last 2 years"), the agent validates, calls the tool, then the result is stored and shown on the web + in chat.
- **Watchlist CRUD is the only write from the web.** It is a data mutation (add/remove assets & watchlists), not program execution.

**Agent runtime (D5):** the user runs AI agents in their own harnesses (agy, Claude, OpenCode, …); each agent only runs inside its own harness. There is **no BYOK LLM key and no direct OpenAI API request** from the app. An agent working in this folder works by reading these documents (starting with `~/workspace/MyStock/AGENTS.md`). The "AI Agent" in this architecture is the user's harness agent, calling the tools/APIs below. If the app itself ever needs an LLM call, that is a new decision — ask the user first.

**GPU training:** if training needs a GPU, the user will connect to **Google Colab via colab-cli**. Do not assume a local GPU; do not assume training runs on the cloud VM (1.5 vCPU / 6 GB RAM).

Patterns taken from each repo:

| Pattern | Source | Used in MyStockApp as |
|---|---|---|
| DataHub: one-fetch, many-subscribers + TTL cache | FinceptTerminal | Data Service: one data fetcher, many subscribing modules |
| Main agent + specialist agents + skills (Markdown playbook) | TradingAgents | **AI Agent (centre):** main agent + equity/macro/quant/risk agents + skills |
| Bot loop + Strategy interface + persistence | freqtrade | Backtest & Paper Trading tools (called by the agent): loop, strategy interface, ledger |
| Env (Gym) + train-test-trade pipeline | FinRL | Strategy Lab tools: environment as backtester specification |
| Evidence boundary + run registry + 6-module pipeline | ML-for-Trading | All ML modules: separating exploration vs confirmation, run log |
| CLI/headless `--json` | TradingAgents | Agent tools & APIs callable by machines (not only UI) |
| Watchlist + quote/chain like Yahoo Finance | (user need) | Web: watchlist CRUD + price/chart display |

## Modules

### A. AI Agent (centre — all execution goes through here)

| Component | Responsibility | Source pattern |
|---|---|---|
| **Main agent** | Plans the user's request, picks tools, composes cited answers | TradingAgents |
| **Specialist agents** | Equity, macro, quant, risk — each with a separate context | TradingAgents |
| **Skills** | Markdown playbooks: issuer snapshot, earnings review, DCF, relative valuation, technical analysis | TradingAgents |
| **Data tools** | Call price/fundamentals/news APIs (Yahoo Finance only in v1, SEC EDGAR, FRED) | TradingAgents, Fincept DataHub |
| **Compute tools** | Compute indicators, valuation, risk deterministically (not guessed by an LLM) | TradingAgents `src/compute/` |
| **Backtest tool** | Run event-driven backtests + costs/slippage, save the run | freqtrade, ML4T Ch16 |
| **ML tools** | Train & evaluate models (async jobs), model registry | FinRL, ML4T |
| **Paper trading tool** | DCA simulation: $100/month virtual contribution (from $0), buys, positions, average cost, P&L | freqtrade dry-run, FinRL |

### B. Backend / API (single-user)

| Module | Responsibility | Note |
|---|---|---|
| **Read API** | GET prices, charts, watchlists, reports, portfolio, run log | Used by web + agent |
| **Watchlist API** | CRUD watchlists & assets (US stocks/ETFs) | **The only write API used by the web** |
| **Agent Tools API** | Data, compute, backtest, ML, paper trading | Called only by the agent (server-side) |
| **Auth (single-user)** | 1 user, local token, user's API keys encrypted | No registration/multi-user/SSO |
| **Data Service** | Fetch OHLCV/fundamentals/news, normalise, store Parquet + Postgres, cache | Fincept DataHub, FinRL DataProcessor, ML4T `ml4t-data` |
| **Indicator Engine** | MACD, RSI, Bollinger, SMA/EMA, ATR, VIX/turbulence — deterministic, tested | FinRL FeatureEngineer, freqtrade |
| **Screener** | Filter queries over the US stock & ETF universe | Fincept Screener |
| **Jobs & Scheduler** | Scheduled data downloads, training, notifications; work queue | freqtrade Worker, ML4T MLOps |

### C. Web — visualisation only

| Screen | Content | APIs used |
|---|---|---|
| Dashboard | Prices, candlestick charts + indicators, portfolio summary | GET |
| Watchlist | Watchlists & assets, add/remove/change — like Yahoo Finance | GET + **watchlist CRUD** |
| Issuer/ETF page | Profile, financial statements, news, chart | GET |
| Screener | Filter results (filters are created/run via the agent; the web shows the results) | GET |
| AI Research | Conversation history & the agent's cited answers | GET |
| Backtest | Backtest reports already run by the agent (metrics, equity curve, trade list) | GET |
| Paper trading | Positions, virtual orders, P&L | GET |

## Proposed stack (proposal, not a repo fact)

| Layer | Proposal | Reason |
|---|---|---|
| AI Agent | **User's harness agent (agy / Claude / OpenCode) reading these docs + Python tools (TradingAgents pattern)** | All quant/ML logic in the source repos is Python; the agent calls Python tools. No BYOK LLM key, no direct OpenAI API request from the app (D5) |
| Frontend (visualisation web) | **Next.js (React + TypeScript)** | Thin web: fetch + display; large chart ecosystem |
| Charts | Lightweight Charts / ECharts | Lightweight, good for candlesticks + indicators |
| Backend API | **Python (FastAPI)** | FastAPI is used by freqtrade for RPC; one language with agent/tools |
| Backtest/ML worker | Python (pandas/Polars, scikit-learn, LightGBM, PyTorch if needed) | ML4T + FinRL patterns |
| Main database | **PostgreSQL** | Watchlists, portfolio, virtual orders, run log |
| Data series | **Parquet** (files) + Postgres for metadata | ML4T pattern: Parquet is fast for OHLCV |
| Cache/queue | **Redis** | Data cache + job queue |
| Job queue | Celery / arq / RQ on top of Redis | Async training & data downloads — must not block the agent |
| Auth | Single-user token, password hash Argon2/bcrypt, API keys encrypted | Personal use — no multi-user |
| Deployment v1 | No containers yet (venv Python + Node directly) on this VM; Docker optional later | Docker was not installed on this VM (checked 2026-11-27: Docker/Docker Compose and podman were not found); a system-wide install is not permanent |
| GPU training | **Google Colab via colab-cli** (user connects it when needed) | Cloud VM has no GPU (1.5 vCPU / 6 GB RAM) |
| Observability | Structured logs + metrics + run registry | ML4T pattern: every experiment is recorded |

Deliberately **not** taken from the source repos:

- **C++/Qt (Fincept)** — not moved to the web; only the UI ideas & DataHub pattern are taken.
- **A CLI monolith as the product** — the CLI is used as a tools pattern; the product is agent + API + thin web.
- **Notebooks as the product** — ML4T notebooks are used as a methods reference, not as UI.
- **Multi-user / SSO / RBAC** — none; personal use.

## Workflow (example: backtest — via the agent)

1. The user asks the agent: "Backtest an MA-cross strategy for AAPL over the last 2 years."
2. The agent validates & calls the Backtest Tool (not the web): it creates a `BacktestRun` (config + data version + code version recorded).
3. The tool takes OHLCV from Parquet/cache (or downloads it if missing) and runs the event-driven backtest + costs/slippage.
4. Results + metrics + artefacts are stored; the agent answers in chat with a summary + citations, and the result appears on the web (report).
5. The run is recorded in the registry — it can be repeated exactly from the same config.

## Workflow (example: AI research)

1. The user asks the agent ("How did AAPL perform last quarter?").
2. The main agent plans: what data is needed → calls Data Tools (prices, SEC filings, news) → computes numbers deterministically in Compute (not guessed by an LLM).
3. Specialist agents (equity/macro/quant/risk) contribute according to their skills.
4. The answer is composed with **numbered citations** + a source list; numbers without a source are not claimed as facts.
5. The session + memory are stored; the user can export PDF/Markdown; history appears on the web.

## Workflow (example: watchlist — via the web)

1. The user on the web: adds "NVDA" to the "Technology" watchlist.
2. The web calls `POST /api/watchlists/{id}/assets` (watchlist CRUD — the only write from the web).
3. The API stores it in Postgres; the web shows the updated watchlist + prices.
4. The agent can also read/change the same watchlist via its tools if the user asks in chat.

## Security & privacy (summary, details in implementation)

- API keys (data providers) are **encrypted when stored**, never shown in full in the UI/logs. They belong to this 1 user only. Yahoo Finance needs no key; the app makes no direct LLM API request (D5).
- Execution endpoints (backtest/ML/paper-trading) **cannot be called from the browser** — only server-side by the agent.
- Paper trading is isolated from the live path (which does not exist in v1 anyway).
- Audit log for important actions (running a large backtest, changing a key).
- Do not store credentials in `.py` files / plain config — a lesson from FinRL (`config_private.py` contains placeholder `"xxx"`).

## Scalability (gradual — matching personal use)

- v1: one VM, 1 user, no containers (venv + Node) or optional Docker.
- P1: separate the training worker from the API; add a priority queue.
- **No P2 multi-user/SSO** — personal use, not a product for sale.

## Still to decide before coding

- Final stack (the above is a proposal — confirm at the start of implementation).
- Data provider: **Yahoo Finance only (D4, decided)**. Agent runtime: **user's harness agent reading these docs (D5, decided)**.
- Whether agent + backend + web are one repo (monorepo) or separate.
- GPU training via Google Colab via colab-cli (user connects it when needed).
