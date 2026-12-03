# `api/storage/` — Local-First Persistence Repositories

## Purpose

Provides clean repository access over `data/db/` (isolated SQLite databases for `watchlists.db`, `paper_dca.db`, `real_portfolio.db`, `run_registry.db`), `data/parquet/` OHLCV datasets, `data/cache/` TTL entries, and `data/artifacts/` `[P0]`. Enforces hard storage isolation between `paper_dca` and `real_portfolio`.

## What Must NOT Go Here

- Cross-ledger SQL joins or shared tables mixing DCA paper trading and Real Portfolio Tracker data.
- Mandatory PostgreSQL, Redis, or Docker dependencies in v1.
- Market data fetching logic or quantitative computation (belongs in `agent/`).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [07-KEBUTUHAN-DAN-KEPUTUSAN.md](../../docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md)
- [11-FinRL-Trading.md](../../docs/reverse-engineering/11-FinRL-Trading.md)
