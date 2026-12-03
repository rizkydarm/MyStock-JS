# `agent/research/` — Citations, Evidence Store & Report Export

## Purpose

Manages numbered citation contracts (`[1]`, `[2]`, ... with source tool, provider, and data date), evidence storage, local research session/memory records, and Markdown/PDF report exports `[P0/P1]`. Ensures every factual figure surfaced by the AI agent is auditable back to `agent/data_service/` or `agent/compute/`.

## What Must NOT Go Here

- Direct LLM API clients, BYOK keys, or external cloud-sync services (D5).
- Uncited price predictions or investment advice promises.
- HTML/browser rendering code (exports go to `data/artifacts/` and are served read-only via `api/routes/read/`).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (B1, B4, B5)
- [01-TradingAgents.md](../../docs/reverse-engineering/01-TradingAgents.md)
