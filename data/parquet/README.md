# `data/parquet/` — Cached Yahoo Finance OHLCV Datasets

## Purpose

Stores downloaded daily OHLCV, corporate-action-adjusted price series, and dataset provenance manifests for US stocks and ETFs in compressed Parquet format `[P0]`. Enables fast, deterministic local backtests and indicator computation without repeated Yahoo Finance calls.

## What Must NOT Go Here

- Non-Yahoo market data dumps, IDX tickers, or copyrighted third-party archives (e.g., AlgoSeek).
- Unversioned or incomplete intraday bars lacking NYSE trading-calendar validation.
- Relational ledger state (`watchlists`, `paper_dca`, `real_portfolio`).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [05-machine-learning-for-trading.md](../../docs/reverse-engineering/05-machine-learning-for-trading.md)
