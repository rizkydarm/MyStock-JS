# `tests/unit/` — Deterministic Math, Backtest & Bias Unit Tests

## Purpose

Tests deterministic functions in `agent/` against reference values and invariants `[P0]`: technical indicator parity, DCF/WACC/risk calculations, US cost/slippage model, backtest metrics (252 trading days), `$100/month` DCA vs Real Portfolio ledger math, look-ahead/recursive checks, and spent-holdout refusal.

## What Must NOT Go Here

- Live HTTP calls to Yahoo Finance or external network dependencies.
- Browser automation or HTTP server startup (belongs in `tests/integration/` and `tests/security/`).

## Source Documents

- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md) (Testing)
- [08-freqtrade-Pemrosesan.md](../../docs/reverse-engineering/08-freqtrade-Pemrosesan.md)
- [10-ML-for-Trading-Pemrosesan.md](../../docs/reverse-engineering/10-ML-for-Trading-Pemrosesan.md)
