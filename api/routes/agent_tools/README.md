# `api/routes/agent_tools/` — Server-Side-Only Agent Execution Endpoints

## Purpose

Exposes internal execution and mutation endpoints callable **strictly server-side by the AI agent** (`api/auth/` guard) `[P0/P1]`: Yahoo data refresh, indicator/compute tools, screener runs, backtest job submission, research export, `$100/month` DCA paper-trading actions, Real Portfolio Tracker entry/CSV import, and P1 ML jobs. Browser/web requests MUST be rejected.

## What Must NOT Go Here

- Browser-accessible CORS allowances or endpoints called from `web/js/api/`.
- Live broker execution or real-money order endpoints (D2).
- Direct LLM API calls or BYOK key endpoints (D5).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../../docs/03-FITUR-DAN-PRIORITAS.md) (F4)
- [05-RENCANA-PELAKSANAAN.md](../../../docs/05-RENCANA-PELAKSANAAN.md) (Testing: security/separation)
