# `agent/backtest/` — Honest Event-Driven Backtesting & Validation

## Purpose

Implements the event-driven backtest engine, US cost/slippage model, purged walk-forward CV (trading-day buffers), Deflated Sharpe Ratio (DSR), PBO/RAS checks, look-ahead and recursive-indicator bias detection, and mandatory SPY/QQQ/Buy-and-Hold baselines `[P0]`. Produces complete metric reports and trade lists stored via `agent/registry/` and `data/artifacts/`.

## What Must NOT Go Here

- Optimistic crypto assumptions (24/7 365-day annualisation, zero slippage, same-bar fills without next-open rules).
- Copied GPL/AGPL backtest code, or unmaintained `pyfolio` dependencies.
- Synchronous execution triggered from browser UI buttons.

## Source Documents

- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (C1–C5, C9)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [08-freqtrade-Pemrosesan.md](../../docs/reverse-engineering/08-freqtrade-Pemrosesan.md)
- [10-ML-for-Trading-Pemrosesan.md](../../docs/reverse-engineering/10-ML-for-Trading-Pemrosesan.md)
- [11-FinRL-Trading.md](../../docs/reverse-engineering/11-FinRL-Trading.md)
