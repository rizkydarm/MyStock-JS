# `data/artifacts/` — Reproducible Run & Research Artifacts

## Purpose

Stores immutable per-run outputs indexed by `agent/registry/` `[P0/P1]`: backtest JSON/ZIP reports, trade lists, equity curves, exported Markdown/PDF research reports, and P1 trained model weights/diagnostics returned from local or Google Colab runs.

## What Must NOT Go Here

- Mutable source configs or active SQLite databases (`data/db/`).
- Unsanitised configs containing API keys or credentials.
- Unregistered or silently overwritten confirmation holdout artifacts.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (B4, C2, F2)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md)
- [04-FinRL.md](../../docs/reverse-engineering/04-FinRL.md)
- [10-ML-for-Trading-Pemrosesan.md](../../docs/reverse-engineering/10-ML-for-Trading-Pemrosesan.md)
