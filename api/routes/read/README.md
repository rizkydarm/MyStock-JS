# `api/routes/read/` — Read-Only `GET` Endpoints

## Purpose

Exposes `GET`-only endpoints consumed by `web/` and the AI agent `[P0]`: US stock/ETF prices, candlestick + indicator series, watchlists, issuer/ETF profiles, saved screener results, cited research reports/history, backtest reports, DCA paper-trading view, Real Portfolio Tracker view (separate endpoint), and experiment run logs.

## What Must NOT Go Here

- Any `POST`, `PUT`, `PATCH`, or `DELETE` endpoint or state mutation.
- Program execution triggers (no running backtests, ML jobs, or Yahoo downloads inside `GET` handlers).
- Endpoints that combine `paper_dca` and `real_portfolio` totals into a single blended portfolio.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../../docs/03-FITUR-DAN-PRIORITAS.md) (A1, A4, C2, D2, D7, F4)
- [05-RENCANA-PELAKSANAAN.md](../../../docs/05-RENCANA-PELAKSANAAN.md)
