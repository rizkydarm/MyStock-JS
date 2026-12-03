# AGENTS.md — MyStockApp Entry Point

> Single trigger-first entry point for any AI agent/harness (`agy`, Claude, OpenCode) working in `/Users/rizkydarm/Projects/MyStock/`. Read this file first before touching any code or planning artifact.

## 1. Quick Trigger Routing

| Task / Trigger | Read First | Target Folder(s) |
|---|---|---|
| Architecture, boundaries, stack overview | [02-ARSITEKTUR-MyStockApp.md](docs/02-ARSITEKTUR-MyStockApp.md), [STRUCTURE.md](STRUCTURE.md) | `agent/`, `api/`, `web/` |
| Feature scope & P0/P1/P2 priorities | [03-FITUR-DAN-PRIORITAS.md](docs/03-FITUR-DAN-PRIORITAS.md), [01-VISI-DAN-RUANG-LINGKUP.md](docs/01-VISI-DAN-RUANG-LINGKUP.md) | All |
| Implementation phases & test gates | [05-RENCANA-PELAKSANAAN.md](docs/05-RENCANA-PELAKSANAAN.md) | `tests/`, `config/` |
| Yahoo Finance data, cache, Parquet, NYSE calendar | [04-DATA-DAN-MODEL-AI.md](docs/04-DATA-DAN-MODEL-AI.md), [11-FinRL-Trading.md](docs/reverse-engineering/11-FinRL-Trading.md) | `agent/data_service/`, `data/` |
| Indicators, DCF, valuation, portfolio risk | [06-TradingAgents-Pemrosesan.md](docs/reverse-engineering/06-TradingAgents-Pemrosesan.md), [07-FinceptTerminal-Pemrosesan.md](docs/reverse-engineering/07-FinceptTerminal-Pemrosesan.md) | `agent/indicators/`, `agent/compute/` |
| AI research, specialists, skills, citations | [01-TradingAgents.md](docs/reverse-engineering/01-TradingAgents.md) | `agent/specialists/`, `agent/skills/`, `agent/research/` |
| Screener & universe snapshots | [03-FITUR-DAN-PRIORITAS.md](docs/03-FITUR-DAN-PRIORITAS.md), [03-freqtrade.md](docs/reverse-engineering/03-freqtrade.md) | `agent/screener/` |
| Backtesting, walk-forward CV, DSR, costs | [04-DATA-DAN-MODEL-AI.md](docs/04-DATA-DAN-MODEL-AI.md), [08-freqtrade-Pemrosesan.md](docs/reverse-engineering/08-freqtrade-Pemrosesan.md), [10-ML-for-Trading-Pemrosesan.md](docs/reverse-engineering/10-ML-for-Trading-Pemrosesan.md) | `agent/strategies/`, `agent/backtest/`, `agent/registry/` |
| Paper trading (`$100/month` DCA from `$0`) | [01-VISI-DAN-RUANG-LINGKUP.md](docs/01-VISI-DAN-RUANG-LINGKUP.md), [07-KEBUTUHAN-DAN-KEPUTUSAN.md](docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md) | `agent/paper_trading/`, `data/db/` |
| Real Portfolio Tracker (separate ledger) | [01-VISI-DAN-RUANG-LINGKUP.md](docs/01-VISI-DAN-RUANG-LINGKUP.md), [03-FITUR-DAN-PRIORITAS.md](docs/03-FITUR-DAN-PRIORITAS.md) | `agent/real_portfolio/`, `data/db/` |
| Visualisation web & Watchlist CRUD | [02-ARSITEKTUR-MyStockApp.md](docs/02-ARSITEKTUR-MyStockApp.md) | `web/`, `api/routes/read/`, `api/routes/watchlist/` |
| Server-side API & single-user auth | [02-ARSITEKTUR-MyStockApp.md](docs/02-ARSITEKTUR-MyStockApp.md), [05-RENCANA-PELAKSANAAN.md](docs/05-RENCANA-PELAKSANAAN.md) | `api/auth/`, `api/routes/agent_tools/` |
| ML Strategy Lab `[P1]` & Colab GPU training | [04-DATA-DAN-MODEL-AI.md](docs/04-DATA-DAN-MODEL-AI.md), [09-FinRL-Pemrosesan.md](docs/reverse-engineering/09-FinRL-Pemrosesan.md), [11-FinRL-Trading.md](docs/reverse-engineering/11-FinRL-Trading.md) | `agent/ml/` |
| Licensing, clean-room rules, decisions, SOP | [06-LISENSI-DAN-RISIKO.md](docs/06-LISENSI-DAN-RISIKO.md), [07-KEBUTUHAN-DAN-KEPUTUSAN.md](docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md), [08-SOP-REPEATABLE.md](docs/08-SOP-REPEATABLE.md) | `config/` |

---

## 2. Non-Negotiable Rules (D1–D7 & Locked Decisions)

1. **Personal Single-User Use (D3):** Built exclusively for 1 person (the user). Never add public registration, multi-user accounts, multi-tenancy, SSO/RBAC, or commercial packaging.
2. **US Stocks & ETFs Only (D1):** Universe is strictly US equities and ETFs (e.g., `AAPL`, `MSFT`, `NVDA`, `SPY`, `QQQ`, `VOO`) priced in `USD`. No IDX/Indonesian stocks, crypto, leverage, futures, short selling, or options in v1.
3. **Approved Data Providers (D4 + P1+ Decision `2026-12-02`):** `yfinance` / Yahoo Finance chart API is the sole v1 market/ETF/news price provider (free, no key). **FRED** (public CSV + optional `MYSTOCK_FRED_API_KEY`) and **SEC EDGAR** (`data.sec.gov` with `MYSTOCK_SEC_USER_AGENT`) are explicitly approved (`P1+`) for official US macro series and 10-K/10-Q/8-K/XBRL filings. Never add FMP, Polygon, Tiingo, Alpaca, or Tauric.
4. **No BYOK & No Direct LLM API Calls (D5):** The user runs AI agents inside their own harness (`agy`, Claude, OpenCode). MyStockApp MUST hold zero LLM keys and make zero direct LLM API calls (no OpenAI/Anthropic/Gemini/OpenRouter SDK requests in app code). Ask the user first before ever introducing an in-app LLM call.
5. **No `rea` (D6):** `rea` was deleted on 2026-11-27 and is not needed. Never reinstall or invoke it.
6. **Language Rule (D7):** All documentation (`AGENTS.md`, `STRUCTURE.md`, `README.md`s), code identifiers, and web UI text MUST be in **English**. All direct chat/interaction with the user MUST be in **Bahasa Indonesia**.
7. **No Live Trading or Broker Connection (D2):** v1 has zero live order execution and zero broker API integrations.
8. **Easy Tech Stack (Locked):**
   - **Python** for all analysis, indicators, valuation/risk compute, backtesting, ML, paper/real ledgers, agent tools, and the HTTP API.
   - **Vanilla HTML, CSS, and JavaScript** for `web/` — multi-page static UI with **no frontend framework** (no React/Next.js/Vue) and **no Node/npm build step**. Optional standalone browser chart scripts live in `web/vendor/`.
   - **Local-first storage (`data/`):** Isolated SQLite databases (`data/db/`), Yahoo OHLCV Parquet files (`data/parquet/`), local TTL cache (`data/cache/`), and artifacts (`data/artifacts/`). No PostgreSQL, Redis, or Docker daemon required in v1.
   - **GPU training (`P1`):** Offload to Google Colab via `colab-cli`; never assume a local GPU.
9. **Clean-Room & Licensing Discipline (`docs/06`):** Imitate ideas, patterns, and formulas only — **never copy code** from AGPL-3.0 (`FinceptTerminal`) or GPL-3.0 (`freqtrade`). Preserve copyright/attribution notices if adapting MIT (`FinRL`, `machine-learning-for-trading`) or Apache-2.0 (`TradingAgents`, `FinRL-Trading`, noting `examples/README.md` MIT conflict). Never use external brand names or logos (`FinRL`, `Fincept`, `TradingAgents`, `freqtrade`). Third-party Python packages are allowed only if they execute locally/offline without sending user data to external servers.

---

## 3. Binding Execution & Ledger Boundaries

- **Agent Processes Everything; Web Is Visualisation Only:**
  - All data fetching, indicator computation, valuation/risk math, screening, AI research, backtesting, ML, DCA paper trading, and Real Portfolio Tracker mutations run via the AI agent (`agent/` + `api/routes/agent_tools/`).
  - `web/` MUST NEVER trigger program execution, backtests, ML jobs, data downloads, strategy edits, or orders.
- **Strict 3-Way API Split (`api/routes/`):**
  1. `api/routes/read/` — `GET` endpoints only (prices, charts, watchlists, screener results, reports, paper DCA view, real portfolio view, run log).
  2. `api/routes/watchlist/` — **The SOLE write API callable from the web browser** (create/rename/delete watchlists and add/remove US tickers, Yahoo Finance style).
  3. `api/routes/agent_tools/` — **Server-side ONLY** (protected by server-side agent auth; MUST reject browser/web origins; verified by negative tests in `tests/security/`).
- **Hard Ledger Isolation (`paper_dca` vs `real_portfolio`):**
  - **DCA Paper Trading (`agent/paper_trading/` → `data/db/paper_dca.db`):** Starts at `$0` virtual balance; adds `$100/month` virtual contribution on a configurable date (default 1st of month) to buy user-chosen US stocks/ETFs; tracks contributed capital, shares, average cost, current value, and P&L (accelerated historical replay is `P1`). No `$100,000` lump-sum balance.
  - **Real Portfolio Tracker (`agent/real_portfolio/` → `data/db/real_portfolio.db`):** Manual holdings entry (`ticker`, `shares`, `average_cost`, `purchase_date`) and CSV import **via the AI agent only**; valued with Yahoo Finance prices; displays read-only on `web/`. Tracking only — zero broker connection or orders.
  - These two ledgers MUST NEVER be mixed in SQLite files, schemas, API responses, UI tables, or chat summaries.

---

## 4. Evidence, Honest Backtesting & Research Discipline

- **Source & Deterministic Compute:** Every reported number must cite its source and data date. The LLM must never estimate or mentally compute financial figures — route all math through `agent/compute/` and `agent/indicators/` (`computed` label). Unsourced statements must be labelled opinion/estimate.
- **Mandatory Honest Backtesting Checklist (`docs/04`):**
  1. **Evidence boundary:** Separate exploration/tuning data from confirmation holdout; refuse second looks on a spent holdout (`agent/registry/`).
  2. **Purged walk-forward CV:** Purge and embargo gaps counted in NYSE trading days, never naive calendar days.
  3. **Realistic US costs & slippage:** Model commissions, spread, slippage, and breakeven costs explicitly; state assumptions in every report.
  4. **Bias guards:** Run look-ahead and recursive-indicator checks before strategy acceptance.
  5. **Overfitting controls:** Report Deflated Sharpe Ratio (DSR) + multiple-testing warnings alongside Sharpe, Sortino, Calmar, drawdown, win rate, profit factor, and expectancy.
  6. **Mandatory baselines:** Always compare against Buy-and-Hold and `SPY` / `QQQ` on the same cost path.
  7. **Reproducibility & Disclaimer:** Record content-addressed config hash, data version, and code version in `data/db/run_registry.db`. Always display a non-financial-advice disclaimer; never promise profits.

---

## 5. Repository Layout & Workspace Notes

- **Canonical tree:** See [STRUCTURE.md](STRUCTURE.md) for the full 40-folder layout (`agent/`, `api/`, `web/`, `config/`, `data/`, `tests/`).
- **Build order (`docs/05`):** Phase 0 (contracts & health check) → Phase 1 (Yahoo Data Service, indicators, screener, vanilla web + Watchlist CRUD) → Phase 2 (AI research, specialists, skills, citations, PDF/MD export) → Phase 3 (backtest engine, validation, `$100/mo` DCA paper trading, Real Portfolio Tracker) → Phase 4 (hardening & negative security tests) → Phase 5 (`P1` ML Strategy Lab via Colab).
- **Workspace facts:** `docs/` is read-only planning material (`00`–`08` and `reverse-engineering/01`–`11`; note there is no `reverse-engineering/12`). The 6 reference repos (`TradingAgents`, `FinceptTerminal`, `freqtrade`, `FinRL`, `FinRL-Trading`, `machine-learning-for-trading`) are not cloned at the root of this workspace.
- **Single `AGENTS.md` rule:** This root `AGENTS.md` is the ONLY `AGENTS.md` in the repository; keep it concise and under 250 lines.
