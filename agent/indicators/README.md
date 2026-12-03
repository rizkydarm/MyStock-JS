# `agent/indicators/` — Deterministic Technical Indicator Engine

## Purpose

Computes tested, deterministic technical indicators and regime risk signals for US stocks and ETFs `[P0]`: SMA/EMA, RSI, MACD, Bollinger Bands, ATR, Stochastic, OBV, CCI, ADX/DX, and VIX/Mahalanobis turbulence (with explicit `vix` vs `vixy` naming). Imitates clean indicator definitions and two-group technical ratings from scratch in Python using local/offline libraries.

## What Must NOT Go Here

- Copied C++/Python code from AGPL-3.0 (`FinceptTerminal`) or GPL-3.0 (`freqtrade`) repos.
- Indicator definitions that leak future bars (must pass look-ahead and recursive warm-up checks).
- Browser-side indicator math or LLM-guessed indicator values.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [04-DATA-DAN-MODEL-AI.md](../../docs/04-DATA-DAN-MODEL-AI.md)
- [06-TradingAgents-Pemrosesan.md](../../docs/reverse-engineering/06-TradingAgents-Pemrosesan.md)
- [07-FinceptTerminal-Pemrosesan.md](../../docs/reverse-engineering/07-FinceptTerminal-Pemrosesan.md)
- [09-FinRL-Pemrosesan.md](../../docs/reverse-engineering/09-FinRL-Pemrosesan.md)
