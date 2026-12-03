# `tests/security/` — Negative Execution & Ledger Isolation Tests

## Purpose

Enforces MyStockApp's non-negotiable architectural invariants via negative tests `[P0/P4]`: browser/web origins MUST be rejected by `api/routes/agent_tools/`; `web/` MUST contain zero execution calls; `paper_dca` and `real_portfolio` ledgers MUST remain isolated; no keys leak into logs/UI; no BYOK LLM calls or live broker paths exist.

## What Must NOT Go Here

- Tests that bypass or relax execution-separation checks, or skip negative assertions.
- Real API credentials or unmasked secrets in test fixtures.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md) (Phase 4 & Testing)
- [06-LISENSI-DAN-RISIKO.md](../../docs/06-LISENSI-DAN-RISIKO.md)
