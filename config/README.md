# `config/` — Typed Settings Templates, Universes & Presets

## Purpose

Holds environment variable templates (Pydantic `.env.example` pattern), initial US stock and ETF ticker universes (`S&P 500`, `Nasdaq-100`, major US ETFs), US transaction-cost presets, and YAML strategy configuration presets `[P0]`. Changing strategy parameters happens by editing config presets rather than modifying core code.

## What Must NOT Go Here

- Real API keys, secrets, `.env` credentials, or `"xxx"` placeholder secrets inside `.py` files.
- BYOK LLM API keys or OpenAI/Anthropic configuration (D5).
- IDX tickers, crypto pairs, or live broker account credentials.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../docs/02-ARSITEKTUR-MyStockApp.md)
- [06-LISENSI-DAN-RISIKO.md](../docs/06-LISENSI-DAN-RISIKO.md)
- [07-KEBUTUHAN-DAN-KEPUTUSAN.md](../docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md)
- [11-FinRL-Trading.md](../docs/reverse-engineering/11-FinRL-Trading.md)
