# `web/js/api/` — Thin Browser `fetch()` Client

## Purpose

Single thin browser HTTP client wrapping `fetch()` calls strictly to `api/routes/read/` (`GET` only) and `api/routes/watchlist/` (Watchlist CRUD) `[P0]`. Normalises API errors and data-freshness timestamps for UI display.

## What Must NOT Go Here

- Any request to `/api/agent_tools/*` or any write endpoint other than Watchlist CRUD.
- Direct browser requests to Yahoo Finance, third-party market APIs, or LLM APIs (D4, D5).
- Hardcoded auth tokens or API keys.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../../docs/03-FITUR-DAN-PRIORITAS.md) (F4)
- [05-RENCANA-PELAKSANAAN.md](../../../docs/05-RENCANA-PELAKSANAAN.md)
