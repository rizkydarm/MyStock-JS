# `api/` — Python HTTP Boundary Layer (Single-User)

## Purpose

Single-user Python HTTP backend (e.g., FastAPI) serving as the strict boundary between `web/`, the AI agent, and local-first storage in `data/` `[P0]`. Enforces the three-way endpoint split: `read` (`GET` only), `watchlist` (sole web write), and `agent_tools` (server-side agent only).

## What Must NOT Go Here

- Quantitative algorithms, indicator math, backtest simulation, or ML logic (belongs in `agent/`).
- Public registration, multi-user tenant isolation, SSO/RBAC, or commercial billing.
- Direct LLM API proxy endpoints or BYOK LLM key handling (forbidden by D5).
- Copied GPL-3.0 `freqtrade` `api_server` code (imitate RPC/async-job patterns only).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../docs/03-FITUR-DAN-PRIORITAS.md) (F1, F4)
- [05-RENCANA-PELAKSANAAN.md](../docs/05-RENCANA-PELAKSANAAN.md)
