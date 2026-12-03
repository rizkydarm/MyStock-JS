# `agent/registry/` — Experiment Run Registry & Evidence Boundary

## Purpose

Maintains the content-addressed experiment and backtest run registry (`data/db/run_registry.db`) `[P0]`. Records canonical config hashes, dataset versions, code versions, exploration vs confirmation status, and enforces the evidence-boundary lock that rejects second-look tuning on spent holdout windows.

## What Must NOT Go Here

- Silent deletion or overwriting of failed runs or spent-holdout records.
- Plaintext API keys or user credentials inside logged configs (sanitise configs before saving).
- Portfolio holdings ledgers (`paper_dca.db` / `real_portfolio.db`).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [05-machine-learning-for-trading.md](../../docs/reverse-engineering/05-machine-learning-for-trading.md)
- [10-ML-for-Trading-Pemrosesan.md](../../docs/reverse-engineering/10-ML-for-Trading-Pemrosesan.md)
