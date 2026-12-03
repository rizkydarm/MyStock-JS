# `web/js/` — Vanilla Browser JavaScript Modules

## Purpose

Client-side ES modules in plain JavaScript that coordinate page rendering, DOM updates, chart binding, and Watchlist CRUD interactions `[P0]`. Zero transpilation, zero framework state stores.

## What Must NOT Go Here

- Financial/indicator computation, backtesting math, or strategy evaluation (computed server-side in `agent/`).
- Calls to `/api/agent_tools/*` or external financial/LLM APIs directly from the browser.
- React, TypeScript, or bundler configuration files.

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
