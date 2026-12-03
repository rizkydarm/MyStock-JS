# `api/schemas/` — Shared Python Request & Response Schemas

## Purpose

Defines typed Python schemas (e.g., Pydantic models) for quotes, OHLCV candles, indicator series, watchlists, screener snapshots, cited research reports, backtest reports, and explicitly separated schemas for `paper_dca` vs `real_portfolio` `[P0]`.

## What Must NOT Go Here

- Combined/merged portfolio schemas that mix `$100/month` DCA paper-trading figures with Real Portfolio Tracker holdings.
- Business logic, database queries, or HTTP route handlers.
- Live broker order schemas or crypto/futures/leverage fields (`can_short`, margin mode).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md) (Phase 0)
- [08-freqtrade-Pemrosesan.md](../../docs/reverse-engineering/08-freqtrade-Pemrosesan.md)
