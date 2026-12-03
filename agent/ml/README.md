# `agent/ml/` — Strategy Lab [P1 — Phase 5]

## Purpose

**[P1 — Deferred until v1 P0 MVP is stable.]** Houses the Strategy Lab ML/DRL workflows triggered asynchronously by the AI agent: linear baselines -> LightGBM/XGBoost tabular models, triple-barrier and trade-date `y_return` labels, FinRL-inspired DRL research, drift monitoring, and Google Colab (`colab-cli`) GPU job orchestration. Strictly research/evaluation, never auto-trading.

## What Must NOT Go Here

- Any P0 MVP blocker or synchronous training inside HTTP web requests.
- Heavy local GPU assumptions on the personal VM (offload GPU training to Google Colab via `colab-cli`).
- External hosted ML/LLM API uploads (all libraries must run locally/offline or on user's Colab session) or broken legacy `finrl` pandas-1.x code.

## Source Documents

- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (E1–E8)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md) (Phase 5)
- [09-FinRL-Pemrosesan.md](../../docs/reverse-engineering/09-FinRL-Pemrosesan.md)
- [10-ML-for-Trading-Pemrosesan.md](../../docs/reverse-engineering/10-ML-for-Trading-Pemrosesan.md)
- [11-FinRL-Trading.md](../../docs/reverse-engineering/11-FinRL-Trading.md)
