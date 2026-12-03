# `agent/` — Python Processing Centre

## Purpose

Top-level Python package for all MyStockApp analysis, algorithms, tools, research orchestration, backtesting, DCA paper trading, Real Portfolio Tracker logic, and P1 Strategy Lab `[P0/P1]`. The user's harness AI agent (`agy`, Claude, OpenCode) triggers all execution here via local Python tools or server-side `api/routes/agent_tools/`.

## What Must NOT Go Here

- HTTP server routing, browser CORS handling, or HTML/CSS/JS presentation code (belongs in `api/` and `web/`).
- Direct BYOK LLM API calls (OpenAI, Anthropic, Gemini, OpenRouter SDKs) or stored LLM keys (forbidden by D5).
- Live broker execution, real-money order routing, IDX/crypto/leverage/short/options logic, or `rea` tooling.
- Copied source code from AGPL-3.0 (`FinceptTerminal`) or GPL-3.0 (`freqtrade`) repositories — imitate patterns and formulas only.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../docs/03-FITUR-DAN-PRIORITAS.md)
- [05-RENCANA-PELAKSANAAN.md](../docs/05-RENCANA-PELAKSANAAN.md)
- [06-LISENSI-DAN-RISIKO.md](../docs/06-LISENSI-DAN-RISIKO.md)
