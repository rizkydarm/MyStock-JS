# 05 — MyStockApp Implementation Plan

> The estimates below are **rough estimates** for 1 person + AI assistant, part-to-full time. Not date commitments. Adjust after the decisions in `07-KEBUTUHAN-DAN-KEPUTUSAN.md`.
> Updated 2026-11-27: model **AI agent + visualisation web**, universe **US stocks + ETFs**, **personal (1 user)** use. Phase 0 **without mandatory Docker** (Docker is not installed on this VM).

## Phases

### Phase 0 — Foundation & decisions (1–2 weeks)

- [ ] All decisions D1–D7 are made (see `07-KEBUTUHAN-DAN-KEPUTUSAN.md`); no open decision blocks Phase 0.
- [ ] Set up the MyStockApp repo (monorepo or separate — decide), no heavy CI at first.
- [ ] Design: (a) Agent Tools contract (data, compute, backtest, ML, paper trading), (b) web API contract (Read API + Watchlist CRUD API — with binding execution separation), (c) DB schema.
- [ ] Accounts & keys: Yahoo Finance (free, no key). No LLM key / no BYOK — the agent runs in the user's own harness (agy, Claude, OpenCode) and works by reading the documents in this folder (see `AGENTS.md`).
- [ ] Run without containers first (venv Python + Node directly).
- **Exit:** a running repo: the agent can call 1 data tool (AAPL/SPY price) and the web shows an empty page + health check + 1 watchlist.

### Phase 1 — Data & Web Visualisation (2–4 weeks)

- [ ] Data Service: download Yahoo OHLCV (US stocks & ETFs), store Parquet, cache, price API.
- [ ] Indicator Engine: P0 indicators + unit tests (numbers vs reference).
- [ ] Web: dashboard, chart, **watchlist CRUD**, issuer/ETF pages.
- [ ] Basic screener (run by the agent, results shown on the web).
- **Exit:** the user can view US stocks/ETFs + chart + screener + CRUD watchlist from the browser.

### Phase 2 — AI Research Agent (2–3 weeks)

- [ ] AI Agent: main agent + 4 specialists + basic skills + citations.
- [ ] Data tools: prices, fundamentals, news, SEC filings (from available sources).
- [ ] Export PDF/Markdown, session history (shown on the web, read-only).
- **Exit:** the user can ask the agent and get a cited answer.

### Phase 3 — Backtest & Paper Trading via Agent (3–5 weeks)

- [ ] Event-driven Backtest Engine + costs/slippage + metrics report — as an **agent tool**.
- [ ] Validation: walk-forward, evidence boundary, DSR, look-ahead checks.
- [ ] Strategy Engine: strategy templates + registry.
- [ ] Paper Trading (DCA simulation, $100/month virtual): virtual ledger, monthly $100 contributions, buys (via agent / scheduled), average cost, P&L, portfolio & basic risk — shown on the web.
- **Exit:** full MVP — agent research → agent backtest → agent paper trading → web displays everything.

### Phase 4 — MVP Hardening (1–2 weeks)

- [ ] Testing: unit + integration + E2E of the main flow (chat agent → tool → web display; web CRUD watchlist; web **cannot** call execution endpoints).
- [ ] Security: audit encrypted keys, execution API vs web API separation, audit log.
- [ ] User documentation + disclaimer.
- [ ] Deploy v1 for personal use (this VM / VPS) + backup.
- **Exit:** v1 usable by the user day to day.

### Phase 5 — P1: Strategy Lab & depth (4–8 weeks, after v1 is stable)

- [ ] Tabular ML (LightGBM) + train-test-trade pipeline + model registry — as agent tools.
- [ ] DRL lab (FinRL as reference) — async training, evaluation, not auto-trading. GPU training via Google Colab via colab-cli, not on the cloud VM.
- [ ] Hyperopt, SEC-filing RAG, news sentiment, portfolio construction (HRP/Kelly).
- [ ] Notifications (agent tells the user when a job finishes).

### Phase 6 — P2 (later, only if requested & evidenced)

- Live trading (needs a new decision + safeguards + legal), adaptive FreqAI, node editor.
- **No** multi-user/SSO/selling — personal use.

## Suggested order (summary)

```
Decisions → Agent Tools + API → Data → Web visualisation → AI research
  → Backtest (agent) → Paper Trading (agent) → Hardening → v1
  → Strategy Lab → (evidence) → Live (optional, new decision)
```

Do not start from DRL/live trading. A foundation of honest data + backtesting is what makes the Strategy Lab trustworthy later. And do not start from a web that executes — execution belongs to the agent from the start.

## Testing

| Type | Coverage |
|---|---|
| Unit | Indicator Engine (numbers must match the reference), cost model, backtest metrics |
| Integration | Agent → Data Tools; Agent → Backtest; Agent → Paper Trading ledger; Web → Read API + Watchlist CRUD |
| Security / separation | **The web cannot call execution endpoints** (negative test: calling a backtest/ML endpoint from the browser must be rejected) |
| E2E | MVP flow: chat agent → research → backtest → paper trading → shown on the web; web CRUD watchlist |
| Data validation | Look-ahead checks, leakage, duplicates, corporate actions (splits/dividends, US stocks) |
| Security | Keys do not leak into logs/UI; single-user auth |

## Deployment & operations (personal)

- **v1:** Without containers first on one VM (venv Python + Node, Postgres + Redis) — Docker optional later. Daily Postgres backup; Parquet/model artefacts backed up regularly.
- **Monitoring:** health check, structured logs, job metrics (how many backtests/trainings failed), alert if the Data Service fails to download.
- **Operating cost (estimate):** VPS (small, if used); Yahoo data is free. The app itself makes no LLM API calls (the agent runs in the user's harness), so there is no LLM bill from the app.
- **Data updates:** scheduled jobs (daily for OHLCV; intraday if needed).

## Implementation risks (summary — detail in `06-LISENSI-DAN-RISIKO.md`)

- Scope creep: temptation to add live trading / IDX / crypto / many brokers too fast → hold it with the phases above. Universe decided: US + ETFs only.
- Yahoo Finance data quality for US stocks/ETFs: validated for AAPL/SPY/QQQ (2026-11-27, 5 years daily, 1,255 points each, 0 empty closes); rate limits, corporate actions, and other tickers still need checking in Phase 1.
- LLM multi-agent cost & latency: the agent runs in the user's harness; still limit tokens/time per question.
- Overfitting in the Strategy Lab: guarded by evidence boundary + DSR, not by hope.
- Web executing programs: prevented by API separation (negative test in Phase 4).

## Definition of "done" per phase

Each phase is done when: features work end-to-end, tests pass, documents are updated, and no decision debt is hidden (deferred decisions are recorded in `07-KEBUTUHAN-DAN-KEPUTUSAN.md`).
