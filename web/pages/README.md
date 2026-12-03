# `web/pages/` — Multi-Page Vanilla HTML Views

## Purpose

Holds standalone English HTML pages for each v1 screen `[P0]`: Dashboard, Watchlists (CRUD), Issuer/ETF Detail, Screener (display only), AI Research History (read-only), Backtest Reports (read-only), Paper Trading (`$100/month` DCA view), and Real Portfolio Tracker (separate read-only ledger view).

## What Must NOT Go Here

- Execution buttons ("Run Backtest", "Train Model", "Download Data", "Place Live Order").
- Any page that combines `$100/month` DCA paper-trading metrics with Real Portfolio Tracker holdings.
- Non-English UI text (D7) or JSX/TSX templates.

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md)
