# `data/cache/` — Local DataHub TTL Cache

## Purpose

Holds short-lived local cache entries (TTL + last-known-good snapshots) implementing Fincept's DataHub one-fetch/many-subscribers pattern without requiring a Redis server in v1 `[P0]`. Protects Yahoo Finance rate limits across quotes, screener runs, and UI reads.

## What Must NOT Go Here

- Authoritative portfolio ledgers, watchlists, or permanent backtest run records (ephemeral cache only).
- Cross-request user credentials or raw HTTP auth tokens.
- Cached results served without data-freshness timestamps.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [02-FinceptTerminal.md](../../docs/reverse-engineering/02-FinceptTerminal.md)
- [07-FinceptTerminal-Pemrosesan.md](../../docs/reverse-engineering/07-FinceptTerminal-Pemrosesan.md)
