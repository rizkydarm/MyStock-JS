# `api/auth/` — Single-User Auth, Agent Guard & Audit Log

## Purpose

Implements single-user local token verification, server-side agent credential enforcement (blocking browser access to `api/routes/agent_tools/`), optional encrypted storage for future data keys, and an audit log for state-changing or heavy actions `[P0]`.

## What Must NOT Go Here

- Multi-user accounts, user sign-up flows, OAuth social login, SSO/SAML, or RBAC.
- Stored LLM API keys (OpenAI/Anthropic/Gemini/OpenRouter — forbidden by D5).
- Plaintext credentials or hardcoded placeholder secrets inside `.py` files.

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (F1)
- [05-RENCANA-PELAKSANAAN.md](../../docs/05-RENCANA-PELAKSANAAN.md) (Phase 4)
