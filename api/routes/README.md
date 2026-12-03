# `api/routes/` — Three-Way API Route Separation

## Purpose

Registers the three strictly separated HTTP route groups (`read/`, `watchlist/`, `agent_tools/`) `[P0]`. Makes the binding boundary between browser visualisation (`read` + `watchlist` CRUD only) and server-side AI agent execution (`agent_tools` only) explicit at the router level.

## What Must NOT Go Here

- Mixed routers that expose execution or ledger-mutation endpoints to browser origins.
- Domain calculations or SQL queries written inline inside route registration files.
- Live broker order endpoints or multi-user management routes.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (F4)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md)
