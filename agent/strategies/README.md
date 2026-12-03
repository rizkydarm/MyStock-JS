# `agent/strategies/` — Weight-Centric Strategy Contract & Templates

## Purpose

Defines the unified weight-centric strategy interface (`S -> A -> T -> R`: Select, Allocate, Time, Risk overlay) and P0 rule/indicator strategy templates driven by YAML configs `[P0]`. Produces target long-only portfolio weights and structured JSON decision audit logs that feed identically into `agent/backtest/` and `agent/paper_trading/`.

## What Must NOT Go Here

- Arbitrary unsandboxed user-uploaded Python code execution from the web.
- Short-selling, leverage, margin, futures, or options strategy logic in v1.
- Live broker order routing or copied GPL-3.0 `freqtrade` `IStrategy` source code.

## Source Documents

- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (C3)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [03-freqtrade.md](../../docs/reverse-engineering/03-freqtrade.md)
- [08-freqtrade-Pemrosesan.md](../../docs/reverse-engineering/08-freqtrade-Pemrosesan.md)
- [11-FinRL-Trading.md](../../docs/reverse-engineering/11-FinRL-Trading.md)
