# 07 — MyStockApp Needs and Decisions

> Updated 2026-11-28 following the user decisions.

## User decisions — ALL DECIDED (2026-11-27)

| # | Decision | User decision |
|---|---|---|
| D1 | Market universe | **US stocks + ETFs only** (AAPL, SPY, QQQ, VOO, etc.). IDX out of v1 |
| D2 | Live trading | **Not in v1** — paper trading only; the agent places no live orders |
| D3 | Use & licence | **Personal, 1 user, not for sale / not for use by many people.** Licence simplified — the user does not need to think about it (see `06-LISENSI-DAN-RISIKO.md`). Principle remains: imitate patterns, do not copy AGPL/GPL code |
| D4 | Data provider | **Yahoo Finance only.** Validated 2026-11-27 via direct Yahoo chart API: AAPL/SPY/QQQ, 5 years daily, 1,255 points each, 0 empty closes, USD, no key. Last closes: AAPL $355.58, SPY $716.70, QQQ $633.93; last data 2026-11-25 (26 Nov was the Thanksgiving holiday). Rate limits, corporate actions, and tickers beyond AAPL/SPY/QQQ still need checking in Phase 1 |
| D5 | LLM / agent runtime | **NOT BYOK and NOT direct OpenAI (or other LLM) API requests.** The user runs AI agents in their own harnesses (agy, Claude, OpenCode); each agent only runs inside its own harness. Agents in this folder work by reading the documents here — see `AGENTS.md`. The app itself makes no LLM API calls and holds no LLM key. If the app ever needs an LLM call, that is a new decision — ask the user first |
| D6 | rea | **Decided and closed: rea deleted, not needed.** The `rea/` repo was removed on 2026-11-27 at the user's decision. Do not reinstall it. API processing was mapped by reading source code directly (`docs/reverse-engineering/06–10`) |
| D7 | Language | **UI in English; all documents in English** (they are read by AI agents); **interaction with the user in Bahasa Indonesia**. Data in USD |
| D-model | System model | **AI agent + web app.** The user interacts mostly with the AI agent; the agent does all processing (calls APIs, calls functions, runs ML, processes data); **the web is visualisation only** — it executes no program at all, but it still calls APIs and can **CRUD the user's watchlists** of assets, like the Yahoo Finance app |
| Real Portfolio Tracker | Real holdings tracking | **Added 2026-11-27 (P0, see `01` §v1 scope item 10 and `03` D7).** The user enters real holdings manually (ticker, shares, average cost, purchase date) or by CSV import via the agent; the app tracks current value, P&L, allocation, and risk with Yahoo Finance prices. **Tracking only — no broker connection, no order placement, no live trading.** The real portfolio is a separate ledger from the DCA paper-trading portfolio ($100/month virtual); the two are shown separately and never mixed |
| Paper trading model | DCA vs lump sum | **Changed 2026-11-27: DCA simulation, $100/month virtual, replacing the earlier $100,000 lump-sum virtual balance.** The virtual balance starts at $0; $100 virtual is added each month (default date: 1st of the month, configurable) and used to buy the user-chosen stock(s)/ETF(s). Tracked: total contributed, shares, average cost, current value, P&L. Still simulation only — no real money, no broker, no live trading. An accelerated replay of past months with historical prices is P1 (see `03` D5), so results do not need a year of waiting |
| Third-party libraries | Offline vs server | **Decided 2026-11-27: using third-party libraries is fine as long as they run locally/offline and do not send the user's data to an external server.** This covers the six `ml4t-*` libraries from ML-for-Trading (external PyPI packages, not in the repo). A library that uploads data to a hosted service (e.g. a hosted LLM/ML API) is not allowed — consistent with D5 (no direct LLM API requests). Data fetching goes only to the approved provider (Yahoo Finance, D4) |

## No open decisions

There are no open D-decisions. If a new decision is needed later, record it here with its date — do not leave it only in chat.

## Needs before coding (checklist)

### Accounts & API keys (MVP)

| Need | Required in MVP? | Notes |
|---|---|---|
| Yahoo Finance | No key needed | For US stock & ETF OHLCV; watch rate limits. Validation: see D4 above and `04-DATA-DAN-MODEL-AI.md` |
| LLM key (OpenAI / Anthropic / Gemini / DeepSeek / OpenRouter) | No — not used | D5: no BYOK, no direct LLM API requests; the agent runs in the user's harness |
| Tauric API key | Optional | Only if Tauric data is used (filings/statements/news) |
| Alpaca | Optional | If serious US paper trading |
| Domain + VPS | Optional in v1 personal | Later, after the local MVP works |

### Environment & tools (implementation)

- No containers first (venv Python + Node directly) — Docker was not on this VM (checked 2026-11-27: Docker/Docker Compose and podman not found; Python 3.12.3, Node 24.22.1, and pandas 2.1.4 present; `yfinance` not installed — the US validation used the direct Yahoo chart API).
- Python 3.12+, Node 22+ (for the TypeScript frontend), Postgres, Redis.
- Git repo for MyStockApp (new, separate from the source repos).
- GPU training: via **Google Colab via colab-cli**, not on the cloud VM (1.5 vCPU / 6 GB RAM, no GPU).

### Data to prepare

- Initial US stock & ETF universe (ticker list: S&P 500 / Nasdaq / major ETFs).
- Historical OHLCV data of at least 2–5 years for meaningful backtests.
- List of indicators & fundamental ratios shown in v1.

## Other open items (not D-decisions)

1. Budget for paid data/LLM: no decision yet; v1 uses free Yahoo only and no LLM API calls from the app.

## Note on `rea` (D6 — detail, closed)

- **Originally requested:** install `rea` to reverse-engineer all repos.
- **Found:** `rea` is a tool for binaries / JS-Electron / .NET / websites — not a Python repo analyser. Extraction for this planning was done by reading READMEs + code structure directly, and the results are in `docs/reverse-engineering/`.
- **Held:** installation (`npx rea-agents setup` / `npm install -g rea-agents`) because the rea repo failed an execution-risk check.
- **Decided 2026-11-27:** the user said delete the rea repo; rea is not needed. The folder was removed on 2026-11-27. Do not reinstall.

## Note on IDX validation (no longer relevant for v1)

- The IDX validation note was deleted at the user's request on 2026-11-27 (the file was moved to Trash, recoverable until 2026-12-27 if needed). Since the universe was decided as **US + ETFs only**, IDX validation is not used for v1 and does not need to continue.
