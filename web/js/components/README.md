# `web/js/components/` — Reusable Vanilla UI Components

## Purpose

Reusable plain-JS view components `[P0]` shared across the multi-page vanilla UI:

- `nav.js` — responsive sidebar shell, mobile topbar, theme toggle persistence (`mystock_theme` / `data-p-theme`), and page navigation links.
- `fluid.js` — iPadOS 26 interruptible spring physics, 1:1 pointer gestures for the compact sidebar, form-sheet modals, and inspector drawers, segmented control pill indicator with `ResizeObserver` alignment, and `prefers-reduced-motion` handling.
- `charts.js` — candlestick, line, equity/drawdown, and allocation chart wrappers over local `/web/vendor/charts.js`.
- `disclaimer.js` — mandatory non-financial-advice disclaimer footer banner.
- `utils.js` — shared DOM helpers, currency/percentage formatting, and read/watchlist API fetch wrappers.

Supports Watchlist CRUD widgets, numbered citation/source drawers, backtest metrics/equity curve viewers, and strictly isolated Paper DCA vs Real Portfolio cards.

## What Must NOT Go Here

- Combined portfolio summary components that sum `paper_dca` and `real_portfolio` balances.
- Execution triggers (backtest/ML/order buttons) or real-holdings write forms.
- Framework-specific component code (React/Vue/Svelte).

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [02-ARSITEKTUR-MyStockApp.md](../../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../../docs/03-FITUR-DAN-PRIORITAS.md)
- [06-LISENSI-DAN-RISIKO.md](../../../docs/06-LISENSI-DAN-RISIKO.md)
