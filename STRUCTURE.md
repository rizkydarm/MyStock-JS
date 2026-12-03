# STRUCTURE.md — MyStockApp Repository Structure

> Canonical folder and placeholder layout for **MyStockApp** at `/Users/rizkydarm/Projects/MyStock/`.
> Source specifications: [02-ARSITEKTUR-MyStockApp.md](docs/02-ARSITEKTUR-MyStockApp.md), [03-FITUR-DAN-PRIORITAS.md](docs/03-FITUR-DAN-PRIORITAS.md), [05-RENCANA-PELAKSANAAN.md](docs/05-RENCANA-PELAKSANAAN.md), and [AGENTS.md](AGENTS.md).

## 1. Directory Tree

```text
MyStock/
├── AGENTS.md                        # Single trigger-first entry point for AI agents (<250 lines)
├── STRUCTURE.md                     # This canonical directory map
├── docs/                            # Read-only planning & reverse-engineering docs (00-08, re/01-11)
│
├── agent/                           # Python processing centre (all domain logic, tools & engines)
│   ├── README.md
│   ├── specialists/                 # Specialist agent specs: equity, macro, quant, risk
│   │   └── README.md
│   ├── skills/                      # Markdown research playbooks (snapshot, earnings, DCF, TA, risk)
│   │   └── README.md
│   ├── tools/                       # Callable Python tool wrappers & headless --json contracts
│   │   └── README.md
│   ├── data_service/                # Yahoo Finance-only (D4) DataHub, normaliser, NYSE calendar guard
│   │   └── README.md
│   ├── indicators/                  # Deterministic P0 technical indicators + VIX/turbulence
│   │   └── README.md
│   ├── compute/                     # Deterministic math: calc, DCF/WACC/comps, VaR/CVaR, risk scores
│   │   └── README.md
│   ├── screener/                    # US stock & ETF fundamental/technical filter + universe snapshot
│   │   └── README.md
│   ├── research/                    # Numbered citations, evidence store, sessions, PDF/MD export
│   │   └── README.md
│   ├── strategies/                  # Weight-centric strategy contract (S->A->T->R) & P0 rule templates
│   │   └── README.md
│   ├── backtest/                    # Event-driven backtester, US costs, walk-forward CV, DSR, bias checks
│   │   └── README.md
│   ├── paper_trading/               # DCA simulation ($100/mo virtual from $0) -> paper_dca.db only
│   │   └── README.md
│   ├── real_portfolio/              # Real Portfolio Tracker (manual/CSV via agent) -> real_portfolio.db
│   │   └── README.md
│   ├── registry/                    # Content-hash run registry & evidence-boundary holdout lock
│   │   └── README.md
│   └── ml/                          # [P1 - Phase 5] Strategy Lab (GBM, DRL, Colab colab-cli GPU jobs)
│       └── README.md
│
├── api/                             # Python HTTP boundary layer (single-user)
│   ├── README.md
│   ├── auth/                        # Single-user local token, server-side agent guard, audit log
│   │   └── README.md
│   ├── schemas/                     # Shared request/response schemas (paper vs real kept separate)
│   │   └── README.md
│   ├── storage/                     # Repositories for data/db/, data/parquet/, data/cache/, data/artifacts/
│   │   └── README.md
│   └── routes/                      # Strict 3-way endpoint separation
│       ├── README.md
│       ├── read/                    # GET-only endpoints for web & agent
│       │   └── README.md
│       ├── watchlist/               # Watchlist CRUD (SOLE write endpoint callable from web)
│       │   └── README.md
│       └── agent_tools/             # Server-side-only execution endpoints (browser forbidden)
│           └── README.md
│
├── web/                             # Visualisation-only UI (vanilla HTML/CSS/JS, no framework/bundler)
│   ├── README.md
│   ├── pages/                       # Multi-page HTML views (Dashboard, Watchlist, Research, Backtest, etc.)
│   │   └── README.md
│   ├── css/                         # Vanilla CSS stylesheets & layout tokens
│   │   └── README.md
│   ├── js/                          # Vanilla browser JS (display + Watchlist CRUD only)
│   │   ├── README.md
│   │   ├── api/                     # Thin fetch() client limited to read/* and watchlist/*
│   │   │   └── README.md
│   │   └── components/              # Reusable UI widgets (charts, citation panel, separate ledgers)
│   │       └── README.md
│   └── vendor/                      # Optional standalone browser chart scripts (no npm/bundler)
│       └── README.md
│
├── config/                          # Typed settings templates, US ticker universes, strategy/cost YAMLs
│   └── README.md
│
├── data/                            # Local-first runtime storage (no Postgres/Redis required in v1)
│   ├── README.md
│   ├── db/                          # Isolated SQLite DBs: watchlists, paper_dca, real_portfolio, registry
│   │   └── README.md
│   ├── parquet/                     # Cached Yahoo Finance daily OHLCV Parquet files
│   │   └── README.md
│   ├── cache/                       # Local TTL cache (DataHub one-fetch/many-subscribers pattern)
│   │   └── README.md
│   └── artifacts/                   # Backtest reports, exported research PDFs/MDs, P1 ML artifacts
│       └── README.md
│
└── tests/                           # Verification suite (unit, integration, negative security boundaries)
    ├── README.md
    ├── unit/                        # Deterministic indicators, compute, cost model, ledger math, bias checks
    │   └── README.md
    ├── integration/                 # Agent->tools->storage & Web->read/watchlist API flows
    │   └── README.md
    └── security/                    # Negative tests: web blocked from agent_tools, ledger isolation, no BYOK
        └── README.md
```

> **Note on source reference repos:** The 6 cloned reference repositories (`TradingAgents/`, `FinceptTerminal/`, `freqtrade/`, `FinRL/`, `FinRL-Trading/`, `machine-learning-for-trading/`) documented in `docs/00-README.md` are not currently present in `/Users/rizkydarm/Projects/MyStock/` and are not part of the MyStockApp application tree.

---

## 2. Module Boundary Summary

| Folder | Phase | Responsibility | Execution / Write Boundary | Primary Sources |
|---|---|---|---|---|
| `agent/` | P0 (P1 for `ml/`) | All Python data, indicator, compute, research, backtest, DCA, and real-portfolio logic | Triggered by harness AI agent only (CLI/tools or `api/routes/agent_tools/`) | `docs/02`, `03`, `04`, `05` |
| `api/routes/read/` | P0 | Read-only `GET` API for prices, charts, watchlists, reports, ledgers, run logs | Callable by `web/` and `agent/` (zero mutations) | `docs/02`, `03` F4 |
| `api/routes/watchlist/` | P0 | Watchlist & US ticker CRUD (`POST`/`PATCH`/`DELETE`) | **Sole write API callable from `web/`** | `docs/01`, `02`, `03` A2/F4 |
| `api/routes/agent_tools/` | P0 | Execution & ledger-mutation API (data, compute, backtest, DCA, real portfolio, ML) | **Server-side agent ONLY**; browser requests must be rejected | `docs/02`, `03` F4, `05` |
| `web/` | P0 | Vanilla HTML/CSS/JS visualisation in English | Visualisation + Watchlist CRUD only; zero computation or execution | `docs/01`, `02`, `03`, `07` |
| `config/` | P0 | Pydantic settings templates, US universes, strategy & US cost YAML presets | Never store plaintext secrets or LLM API keys (D5) | `docs/02`, `06`, `re/11` |
| `data/` | P0 | Local-first storage (`SQLite` + `Parquet` + local TTL cache + artifacts) | Separate DBs keep `paper_dca` and `real_portfolio` physically isolated | `docs/02`, `04`, `07`, `re/11` |
| `tests/` | P0–P4 | Unit, integration, and negative security boundary tests | Enforces execution separation, ledger isolation, and no look-ahead | `docs/04`, `05` |
