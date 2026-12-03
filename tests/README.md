# `tests/` — Verification & Validation Suite

## Purpose

Organises all automated verification suites matching `docs/05` §Testing `[P0–P4]`: deterministic unit tests (`unit/`), agent-to-storage and web-to-API integration tests (`integration/`), and mandatory negative boundary tests (`security/`).

## What Must NOT Go Here

- Production domain logic, live network-dependent tests without mocks/recorded fixtures, or real user credentials.
- Tests assuming live broker accounts, IDX tickers, or BYOK LLM keys.

## Source Documents

- [04-DATA-DAN-MODEL-AI.md](../docs/04-DATA-DAN-MODEL-AI.md)
- [05-RENCANA-PELAKSANAAN.md](../docs/05-RENCANA-PELAKSANAAN.md) (Testing)
