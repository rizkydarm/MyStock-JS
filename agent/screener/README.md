# `agent/screener/` — US Stock & ETF Screener

## Purpose

Runs fundamental and technical filter pipelines over the US stocks and ETFs universe (e.g., S&P 500, Nasdaq, major US ETFs) using cached Yahoo data and deterministic indicators `[P0]`. Supports chained filter criteria, sector ranking, and reproducible point-in-time universe snapshots so screener results can be viewed on `web/` and safely referenced in research/backtests.

## What Must NOT Go Here

- Live HTTP execution endpoints callable directly by the browser (the web only displays saved screener results).
- Non-US tickers (IDX, crypto pairs) or dynamic non-snapshotted universes inside backtests.
- Paid external screener APIs (FMP/Tauric).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (A3)
- [03-freqtrade.md](../../docs/reverse-engineering/03-freqtrade.md)
- [07-FinceptTerminal-Pemrosesan.md](../../docs/reverse-engineering/07-FinceptTerminal-Pemrosesan.md)
