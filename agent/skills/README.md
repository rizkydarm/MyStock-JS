# `agent/skills/` — Research Playbooks (Markdown Skills)

## Purpose

Contains modular Markdown research playbooks (`SKILL.md` style) for structured workflows such as issuer snapshot, earnings review, DCF valuation, relative valuation, technical analysis, and risk/thesis review `[P0/P1]`. Playbooks guide the harness agent on which Python data/compute tools to invoke and how to format cited answers.

## What Must NOT Go Here

- Executable Python business logic, hardcoded financial numbers, or live web scraping scripts.
- Direct LLM API calls or external prompt-hosting services (D5).
- Copied copyrighted book prose from `machine-learning-for-trading` or external brand trademarks.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (B3)
- [01-TradingAgents.md](../../docs/reverse-engineering/01-TradingAgents.md)
