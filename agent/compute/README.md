# `agent/compute/` — Deterministic Quantitative & Valuation Compute

## Purpose

Pure, synchronous, network-free Python calculation engine separated from LLM reasoning `[P0]`. Implements exact arithmetic (`calc`), returns/volatility/Sharpe/Sortino/Calmar/VaR/CVaR, beta/alpha/correlation, DCF/WACC/comparable multiples, Altman Z/Piotroski F/Beneish M scores, and TWR/XIRR/HHI portfolio analytics — all results tagged `computed` with minimum-observation guards.

## What Must NOT Go Here

- Network I/O, Yahoo fetching, or database writes (receive normalised inputs, return deterministic numbers).
- LLM API calls or probabilistic text generation.
- Copied AGPL/GPL source files (re-implement standard financial formulas from scratch).

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md)
- [06-TradingAgents-Pemrosesan.md](../../docs/reverse-engineering/06-TradingAgents-Pemrosesan.md)
- [07-FinceptTerminal-Pemrosesan.md](../../docs/reverse-engineering/07-FinceptTerminal-Pemrosesan.md)
