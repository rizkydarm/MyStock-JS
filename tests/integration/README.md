# `tests/integration/` — End-to-End Agent, API & Storage Tests

## Purpose

Verifies cross-module workflows `[P0–P4]`: harness agent tool calls -> `agent/` engines -> `data/` SQLite/Parquet persistence; `api/routes/read/` serving saved reports; and `web/js/api/` performing Watchlist CRUD via `api/routes/watchlist/`.

## What Must NOT Go Here

- Live trading tests, real broker sandboxes, or BYOK LLM API calls.
- Negative browser-blocking security assertions (keep those dedicated in `tests/security/`).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md) (Testing)
