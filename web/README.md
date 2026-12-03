# `web/` — Visualisation-Only Web UI (Vanilla HTML/CSS/JS)

## Purpose

Static multi-page web frontend in **English** built strictly with **vanilla HTML, CSS, and JavaScript** (zero frontend framework, zero Node/npm build step) `[P0]`. Visualises US stocks & ETFs, charts, screener outputs, cited AI research, backtest reports, DCA paper trading, and the separate Real Portfolio Tracker, with Watchlist CRUD as its sole write action.

## What Must NOT Go Here

- Frontend frameworks or build toolchains (no React, Next.js, Vue, Vite, Webpack, TypeScript compilation, or `node_modules/`).
- Program execution triggers (backtests, ML training, Yahoo downloads, strategy edits, or paper/live orders).
- Real Portfolio Tracker write forms (managed via AI agent; web shows read-only) or blended paper+real totals.
- Direct LLM API calls or BYOK keys (D5).

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [02-ARSITEKTUR-MyStockApp.md](../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../docs/03-FITUR-DAN-PRIORITAS.md)
- [07-KEBUTUHAN-DAN-KEPUTUSAN.md](../docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md) (D7)
