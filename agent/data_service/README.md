# `agent/data_service/` — Yahoo Finance DataHub & Normaliser

## Purpose

Single v1 market-data ingestion and caching module (`DataHub` one-fetch/many-subscribers pattern) `[P0]`. Fetches US stock and ETF OHLCV, dividends/splits, and basic quotes exclusively from Yahoo Finance (D4), applies NYSE trading-calendar and incomplete-day guards, tracks dataset provenance/versions, and persists Parquet (`data/parquet/`) plus local TTL cache (`data/cache/`).

## What Must NOT Go Here

- Non-Yahoo market data providers (Polygon, FMP, Tiingo, Alpaca, WRDS, Tauric) without a new explicit user decision (D4).
- IDX/Indonesian stocks, crypto, futures, or options chains.
- Selenium/browser scraping workarounds or direct calls from `web/`.
- Bundled third-party datasets (e.g., AlgoSeek S&P 500 bars or `.7z` archives).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [07-KEBUTUHAN-DAN-KEPUTUSAN.md](../../docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md) (D4)
- [11-FinRL-Trading.md](../../docs/reverse-engineering/11-FinRL-Trading.md)
