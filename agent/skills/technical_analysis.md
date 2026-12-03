---
name: technical_analysis
label: Technical & Regime Analysis
group: Markets
description: Deterministic trend, momentum, volatility, volume, and market-regime analysis using OHLCV bars and indicator summaries.
allowed_tools:
  - quote
  - ohlcv
  - indicators
  - risk
  - calc
specialist: quant
required_outputs:
  - Trend & Moving Average Structure
  - Momentum & Oscillator Signals
  - Volatility, Support/Resistance & Regime Context
  - Risk-Adjusted Return Metrics
  - Numbered Citations & Disclaimer
---

# Skill: Technical Analysis (`technical_analysis`)

## Objective
Produce an objective, reproducible technical profile for a US stock or ETF from Yahoo Finance OHLCV history and deterministic indicator outputs.

## Playbook Steps
1. **Fetch Multi-Year OHLCV:** Call `ohlcv` (default `2y`–`5y` daily bars) for the target US ticker and `SPY` / `^VIX` for regime context.
2. **Compute Full Indicator Suite:** Call `indicators` to obtain SMA(20/50/200), EMA(20), RSI(14), MACD(12,26,9), Bollinger Bands(20,2), ATR(14), Stochastic(14,3), OBV, CCI(20), ADX(14), crossing events, and the two-group MA/Oscillator vote.
3. **Assess Risk & Drawdown:** Run `risk` to report annualised volatility, max drawdown, recovery status, and historical 95% VaR/CVaR.
4. **Synthesize Without Forecasting Guarantees:** Report exact indicator values and signal votes with `[n]` citations (`computed`), tag subjective support/resistance or scenario interpretations as `[opinion/estimate]`, and include the disclaimer.
