# `agent/tools/` — Callable Python Agent Tools & JSON Contracts

## Purpose

Defines the machine-callable Python tool wrappers and headless `--json` input/output contracts invoked by the harness AI agent or server-side `api/routes/agent_tools/` `[P0]`. Wraps data fetching, indicators, deterministic compute, screening, research exports, backtests, DCA paper trading, and Real Portfolio Tracker operations with explicit validation and audit metadata.

## What Must NOT Go Here

- Endpoints or scripts intended to be called directly by the browser (`web/` must never trigger execution).
- Duplicated domain math (delegate calculations to `agent/compute/`, `agent/indicators/`, `agent/backtest/`).
- Live broker order placement or BYOK LLM calls.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md) (Phase 0)
- [01-TradingAgents.md](../../docs/reverse-engineering/01-TradingAgents.md)
- [06-TradingAgents-Pemrosesan.md](../../docs/reverse-engineering/06-TradingAgents-Pemrosesan.md)
