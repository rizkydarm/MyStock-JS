# 06 — MyStockApp Licence and Risks

> This is **not legal advice**.
> Updated 2026-11-27 following the user decision: **MyStockApp for personal use (1 user), not for sale, not for use by many people.** This document is therefore simplified — the user does not need to think about licensing.

## User decision (2026-11-27)

- MyStockApp is used **by the user alone**, not sold, not shared/distributed to others, not run as a service for others.
- Consequence: **no product licence decision needs to be made before coding.** No MIT/Apache/GPL/AGPL/proprietary choice blocks Phase 0.
- What still applies (and is already a principle of this planning): **imitate ideas/patterns, do not copy code** from the source repos — especially FinceptTerminal (AGPL-3.0) and freqtrade (GPL-3.0). MyStockApp is built from scratch with patterns imitated.
- **If one day** MyStockApp is to be sold, shared, or opened to other users, the licence decision must be made first — and this document must be rewritten before that step.

## Licence matrix of the source repos (reference only)

| Repo | Licence | Short note |
|---|---|---|
| TradingAgents | Apache-2.0 | Permissive. If its code is used: include the licence, attribute Tauric, mark modifications. |
| FinceptTerminal | **AGPL-3.0-or-later** | Strong copyleft. Do not copy its code; imitate its patterns. Fincept sells no separate commercial licence. |
| freqtrade | **GPL-3.0-only** | Copyleft. Do not copy its code into a closed product; ideas/architecture may be imitated. |
| FinRL | MIT | Permissive (code, with attribution). **But:** the name/logo "FinRL" are trademarks of FinRL LLC — do not use the name/logo or claim affiliation. |
| FinRL-Trading (FinRL-X) | Apache-2.0 (per `LICENSE`/`setup.py`) | Permissive, with attribution. **Conflict to resolve before reusing code:** `examples/README.md` wrongly says MIT. The "FinRL" trademark warning above applies here too. |
| machine-learning-for-trading | MIT (code) | Code may be adapted with attribution. **Book content © 2026 Stefan Jansen** — do not copy the book's content. S&P 500 daily bars data © AlgoSeek — do not redistribute; cite algoseek.com if used. |

> `rea` (MIT) is not listed: the `rea/` repo was deleted on 2026-11-27 at the user's decision (D6) and is not a source repo for MyStockApp. Do not reinstall it.

Practical rules that still apply:

1. **Imitate ideas/patterns, do not copy code** — especially from FinceptTerminal (AGPL) and freqtrade (GPL).
2. **Do not use other people's brands** — do not name the product "Fincept", "FinRL", "TradingAgents", or "freqtrade", or use their logos.
3. **Data does not belong to the repos** — Fincept states: they own the code, not the market data. Exchange/broker data has its own rules; MyStockApp displays data for the user alone, not reselling raw data.

## Other risks

### Trading risk (most important for the user)

- **No strategy is guaranteed to profit.** All source repos state this (freqtrade: "educational purposes only"; FinRL: "not financial advice"). MyStockApp must show the same disclaimer.
- **Live trading can lose money.** That is why v1 has no live trading, and the agent places no live orders in v1.
- **Leverage/futures** amplify losses — deferred/cut from v1.
- **Overfitting** makes a backtest look good but fail in the real market — guarded by `04-DATA-DAN-MODEL-AI.md`.

### Data risk

- Yahoo Finance is free but rate limits & quality are not guaranteed; US stock/ETF data was validated for AAPL/SPY/QQQ on 2026-11-27 (see `04-DATA-DAN-MODEL-AI.md`); other tickers need validation in Phase 1.
- Wrong point-in-time fundamental data → leaking signals (look-ahead).
- Dependency on data providers (Tauric etc.): prices, availability, and policies can change.

### Technical risk

- **FinRL is a legacy/research framework** — heavy dependencies (TA-Lib, Ray, unmaintained pyfolio) and internal inconsistencies. Do not make FinRL the product's foundation; use it as a lab reference. Its successor **FinRL-Trading (FinRL-X)** is the better foundation for the strategy pipeline, but its DRL code is broken (imports classic `finrl`, pandas-2-incompatible) and its only data fetcher is paid FMP — do not vendor those parts.
- **Fincept open-source is released about once a month** (the team focuses on Enterprise) — do not depend on fast updates from that repo.
- **ML-for-Trading is a book, not a product** — its notebooks are a methods reference, not production code.
- **TradingAgents depends on the Tauric API** for filings/statements/news — vendor lock-in if that source is used as-is.

### Security risk

- Data API keys (Tauric/Alpaca, if used) leaking → bills & misuse. Store encrypted, never in logs, never in `.py` files. Keys belong to this 1 user only. No LLM key is held by the app (D5).
- Executing user strategy code (freqtrade pattern) is dangerous without a sandbox — in v1, user strategies are limited to templates + parameters requested via the agent, not free-form code.
- **API separation:** execution endpoints (backtest/ML/paper-trading) must not be callable from the browser — only server-side by the agent. This is tested in Phase 4.
