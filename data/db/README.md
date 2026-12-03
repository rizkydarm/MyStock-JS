# `data/db/` — Isolated Local SQLite Databases

## Purpose

Stores physically separated SQLite databases so distinct domains never mix `[P0]`: `watchlists.db` (web Watchlist CRUD), `paper_dca.db` (`$100/month` virtual DCA from `$0`), `real_portfolio.db` (Real Portfolio Tracker holdings entered via agent), and `run_registry.db` (content-addressed backtest/experiment runs and holdout-spent locks).

## What Must NOT Go Here

- A single merged table combining `paper_dca` and `real_portfolio` transactions or balances.
- Plaintext external API keys or user passwords (encrypt any stored keys; no LLM keys per D5).
- Multi-user tenant tables or live broker order books.

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (D1, D7, F2)
- [07-KEBUTUHAN-DAN-KEPUTUSAN.md](../../docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md)
- [10-ML-for-Trading-Pemrosesan.md](../../docs/reverse-engineering/10-ML-for-Trading-Pemrosesan.md)
- [11-FinRL-Trading.md](../../docs/reverse-engineering/11-FinRL-Trading.md)
