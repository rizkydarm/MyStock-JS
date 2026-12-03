# `agent/specialists/` — Specialist Agent Definitions

## Purpose

Holds Markdown/config specifications and context-isolation definitions for the four specialist research roles (`equity`, `macro`, `quant`, `risk`) `[P0]`. Imitates TradingAgents' clean separation of specialist prompts, allowed tool lists, and step/token budgets without depending on Tauric's proprietary backend.

## What Must NOT Go Here

- Direct LLM API client code, OpenAI/Anthropic SDK calls, or BYOK credentials (D5).
- Deterministic financial math or indicator formulas (belongs in `agent/compute/` and `agent/indicators/`).
- Trade execution, broker calls, or browser UI assets.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (B2)
- [01-TradingAgents.md](../../docs/reverse-engineering/01-TradingAgents.md)
