# 01 — Vision and Scope of MyStockApp

> Updated 2026-11-27 following the user's decisions. Main changes: the system model became **AI agent + visualisation web**, the universe is **US stocks + ETFs**, use is **personal (1 user)**. Documents are in English; the UI is in English; interaction with the user is in Bahasa Indonesia.

## Vision (one sentence)

**One personal system — an AI agent that processes everything, plus a web app as visualisation — for US stock & ETF research: a Fincept-style data terminal, TradingAgents-style multi-agent AI research, freqtrade-style backtest/paper-trading engine, FinRL-style DRL strategies, and ML-for-Trading-style ML validation discipline, with evidence that can be checked for every number.**

## Problems solved

- Stock research is scattered: data in one place, news/filings elsewhere, backtests elsewhere again, AI signals somewhere else.
- Many trading tools promise profit without auditable evidence (overfit backtests, look-ahead bias, transaction costs ignored).
- Existing tools are generally: CLI (TradingAgents, freqtrade, FinRL), native desktop (FinceptTerminal), or a book/notebooks (ML-for-Trading) — not an agent + web system the user can use through everyday conversation.

## Target user (v1)

**One person: the user alone.** Not for sale, not for many users, not an institution/fund.

| User need | How it is met |
|---|---|
| Ask / request things in everyday language | Interact with the **AI agent** (chat, in Bahasa Indonesia) — the agent does the processing |
| See prices, charts, watchlists, reports — like the Yahoo Finance app | **Visualisation web** (read data + watchlist CRUD via API), in English |
| Cited AI research, backtests, paper trading | Ask the agent; the agent runs the tools; results appear on the web & in chat |

## Product: what is MyStockApp?

- **AI agent + web app.** The agent is the processing centre; the web is the visualisation layer.
- **Personal use, 1 user.** No public registration, multi-user, SSO/RBAC, or selling. Auth is enough for 1 user (single-user).
- **Universe: US stocks + ETFs only.** Examples: AAPL, MSFT, NVDA, SPY, QQQ, VOO. **No IDX in v1.** All source repos focus on the US/global markets anyway, so this fits.
- **Currency: USD.** Paper trading is a **DCA simulation: $100/month virtual contribution**, starting from a $0 virtual balance (decided 2026-11-27, replacing the earlier $100,000 lump-sum virtual balance).
- **Language:** UI in English; the user talks to the AI agent in Bahasa Indonesia; all documents are in English (they are read by AI agents), with market terms & tickers in English.
- **Asset focus: stocks & ETFs.** Crypto is only a pattern reference from freqtrade, **not** a main v1 asset.

### Web role limits — important

| The web MAY | The web MUST NOT |
|---|---|
| Show dashboard, charts, watchlists, issuer/ETF pages, research & backtest reports, paper trading portfolio, real portfolio tracker | Run any program: backtests, ML training, data download/processing, strategy execution |
| Call read APIs (GET) for data & results | Call execution endpoints (run backtest / training / job) |
| **CRUD watchlists** via API (add/remove/change watchlists & assets inside them, like Yahoo Finance) | Change strategies, place orders, or trigger jobs |
| **CRUD real holdings (data only)** via API — ticker, shares, average cost, purchase date — for the Real Portfolio Tracker (see v1 scope item 10). This is data entry, like watchlist CRUD: it never places an order and never connects to a broker | Place a real (live) order, or connect to a broker |
| Show conversation history & the agent's work results | — |

All execution happens on the **agent/tools/backend** side, triggered through conversation with the agent — not through a button on the web.

## v1 scope (MVP) — IN

1. **AI agent (the centre):** natural-language research chat with **cited** answers, multi-agent (equity, macro, quant, risk), skill playbooks (issuer snapshot, earnings review, DCF, relative valuation, technical analysis).
2. **Agent tools:** call data APIs, compute indicators, run backtests, run ML, manage paper trading — all as tools called by the agent.
3. **Visualisation web:** dashboard & watchlists for US stocks/ETFs (prices, charts, basic indicators), issuer/ETF pages, screener, research & backtest report views, paper trading portfolio.
4. **Watchlist CRUD on the web:** add/remove assets (US stocks/ETFs), create/change/delete watchlists, like Yahoo Finance.
5. Deterministic backtesting (via the agent): rule + indicator-based strategies, full metric reports and explicit assumptions.
6. Paper trading — **DCA simulation, $100/month virtual** (via the agent): a $100 virtual contribution is added each month (starting from $0) and used to buy the user-chosen US stock(s)/ETF(s); the app tracks total contributed, shares held, average cost, current value, and P&L. No lump-sum virtual balance, no real money.
7. Portfolio & risk: allocation, VaR/CVaR, drawdown, exposure.
8. Data pipeline (run by the agent/jobs, not by the web): download & store OHLCV, standard technical indicators, cache, experiment run log.
9. API key management (the user's own keys, stored encrypted) — where a provider needs one. Yahoo Finance needs no key.
10. **Real Portfolio Tracker (P0, added 2026-11-27):** the user enters their real holdings manually — ticker, shares, average cost, purchase date — or by CSV import via the agent. The app tracks them with Yahoo Finance prices: current value, unrealised/realised P&L, allocation, sector exposure, and risk (same metrics as the paper portfolio). **Tracking only: no broker connection, no order placement, no live trading.** The real portfolio is a **separate ledger** from the DCA paper-trading portfolio ($100/month virtual) — the two are shown separately on the web and their numbers are never mixed.

## Scope — OUT (v1), moved to P1/P2

| Deferred | Reason |
|---|---|
| Live trading with real money / broker connection | Money risk, regulation, credential security; needs mature paper trading first. The agent does **not** place live orders in v1 |
| IDX / Indonesian stocks | Decided out of v1 — US + ETF universe only |
| Leverage / futures / short / options trading | Complexity + risk; freqtrade has the patterns, but not for v1 stocks/ETFs |
| Live DRL (train an agent then auto-trade) | FinRL is a research framework; training is heavy & easy to overfit — P1 as a Strategy Lab, not auto-trading |
| Full FreqAI / adaptive auto-retraining | Needs mature MLOps; P1/P2 |
| Visual node editor (Fincept-style) | Expensive to build; P2 |
| Maritime, geopolitics, M&A analytics (Fincept) | Outside the v1 stock/ETF focus |
| Multi-broker live (16 Fincept brokers) | Focus on 1–2 data sources first, not execution |
| Multi-user, public registration, SSO/RBAC, selling | **Not a target at all** — personal use |
| Native mobile app | Responsive web first |

## Product principles

1. **The agent processes, the web displays.** The only exceptions on the web are watchlist CRUD and real-holdings data entry (both data only, no execution).
2. **Every number has a source.** Prices, reports, and AI answers show their source + data date. Without a source, it is not presented as a fact.
3. **A backtest is falsification, not advertising.** Show costs, slippage, drawdown, and walk-forward results — not just the best return.
4. **Paper first, before live.** No path lets the user lose money without deliberately passing many safeguards.
5. **Real and virtual portfolios are never mixed.** The Real Portfolio Tracker and the DCA paper-trading portfolio ($100/month virtual) are separate ledgers, labelled clearly on the web and in agent answers.
6. **Modular.** Data, AI research, backtests, and paper trading are separate modules/tools that communicate via APIs — one broken module does not bring down the others.
7. **Reproducible.** Every experiment/backtest can be repeated from the recorded config + data version + code version.

## v1 success (definition of done)

- The user can: ask the agent → the agent answers with citations → the user asks for a backtest of a simple strategy → the agent runs it & the result appears on the web → the user sets up $100/month DCA paper trading and sees the monthly contribution, buys, average cost, and P&L, all without any execution from the web.
- The user can CRUD watchlists of US stocks/ETFs on the web, like Yahoo Finance.
- The user can enter their real holdings (ticker, shares, average cost, purchase date) and see their current value, P&L, allocation, and risk on the web — shown separately from the paper-trading portfolio, with no broker connection and no order placement.
- All v1 backtests pass the validation checklist in `04-DATA-DAN-MODEL-AI.md` (no look-ahead, costs counted, walk-forward present).
- No code from AGPL/GPL repos is copied into MyStockApp (patterns are imitated, code is not copied — see `06-LISENSI-DAN-RISIKO.md`).

## Decisions already made by the user (2026-11-27)

| # | Decision | User's decision |
|---|---|---|
| D1 | Market universe | **US stocks + ETFs only** (IDX out of v1) |
| D2 | Live trading | **Not in v1** (paper trading only) |
| D3 | Licence / use | **Personal, 1 user, not for sale / not used by many people** — licensing simplified, the user does not need to think about it |
| D-model | System model | **AI agent + web app** — the agent processes, the web is visualisation only + watchlist CRUD via API |
| D4 | Data provider | **Yahoo Finance only** — validated 2026-11-27: AAPL/SPY/QQQ, 5 years daily, 1,255 points each, 0 empty closes, USD, no key needed |
| D5 | Agent runtime | **NOT BYOK, NOT direct OpenAI API requests** — the user runs AI agents in their own harnesses (agy, Claude, OpenCode); each agent only runs inside its own harness; agents in this folder work by reading these documents |
| D6 | rea | **Deleted, not needed** |
| D7 | Language | **UI in English, all documents in English, user interaction with the AI agent in Bahasa Indonesia** |
| GPU | GPU training | **Via Google Colab via colab-cli**, not on the cloud VM |

## What is still open

| # | Decision | Status |
|---|---|---|
| — | Stack finalisation, monorepo vs separate repos | To confirm at the start of implementation (Fase 0) |
| — | GPU training via Google Colab | User will connect Colab via colab-cli when GPU training is needed |
