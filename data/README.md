# `data/` — Local-First Runtime Storage

## Purpose

Root directory for all local-first runtime persistence `[P0]`: isolated SQLite databases (`data/db/`), Yahoo Finance OHLCV Parquet files (`data/parquet/`), local TTL response cache (`data/cache/`), and immutable run artifacts (`data/artifacts/`). Chosen for simplicity in single-user v1 without PostgreSQL, Redis, or Docker.

## What Must NOT Go Here

- Source code, HTML/JS assets, or secret `.env` files.
- Redistributed licensed datasets (e.g., AlgoSeek S&P 500 bars or FinRL-Trading `.7z` dumps).
- Runtime user data committed to version control (only folder structure and `README.md`s belong in git).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../docs/02-ARSITEKTUR-MyStockApp.md)
- [04-DATA-DAN-MODEL-AI.md](../docs/04-DATA-DAN-MODEL-AI.md)
- [07-KEBUTUHAN-DAN-KEPUTUSAN.md](../docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md)
- [11-FinRL-Trading.md](../docs/reverse-engineering/11-FinRL-Trading.md)
