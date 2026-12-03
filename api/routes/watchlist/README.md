# `api/routes/watchlist/` — Watchlist CRUD Endpoints (Sole Web Write)

## Purpose

Provides CRUD endpoints to create, rename, and delete watchlists and add/remove US stock and ETF tickers (Yahoo Finance style) `[P0]`. By locked architectural decision, this is the **sole write API callable from `web/`**.

## What Must NOT Go Here

- Real Portfolio Tracker writes, CSV imports, or holdings mutations (handled strictly via `agent_tools/`).
- Strategy parameter changes, backtest runs, ML triggers, or paper/live orders.
- Non-US tickers (IDX, crypto pairs) or multi-user sharing/permissions.

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [02-ARSITEKTUR-MyStockApp.md](../../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../../docs/03-FITUR-DAN-PRIORITAS.md) (A2, F4)
- [05-RENCANA-PELAKSANAAN.md](../../../docs/05-RENCANA-PELAKSANAAN.md)
