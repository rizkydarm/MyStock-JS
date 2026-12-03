---
name: company_snapshot
label: Company Snapshot
group: Companies
description: Structured single-ticker overview combining latest quote, price trend, technical summary, fundamentals, financial health scores, and key risks.
allowed_tools:
  - quote
  - ohlcv
  - indicators
  - calc
  - valuation
  - risk
specialist: equity
required_outputs:
  - Price & Market Snapshot
  - Technical & Trend Summary
  - Fundamental & Valuation Highlights
  - Risk & Quality Metrics
  - Numbered Citations & Disclaimer
---

# Skill: Company Snapshot (`company_snapshot`)

## Objective
Produce an evidence-backed overview of a single US stock or ETF in USD using only Yahoo Finance data and deterministic compute engines.

## Playbook Steps
1. **Validate Ticker & Fetch Market Data:** Call `quote` and `ohlcv` (default `1y` or `5y` daily bars) for the US ticker.
2. **Compute Technicals & Risk:** Run `indicators` on the OHLCV series for SMA 20/50/200, RSI(14), MACD(12,26,9), Bollinger Bands, ATR(14), and MA/Oscillator vote. Run `risk` against `SPY` for annualised return, volatility, Sharpe, Sortino, max drawdown, 95% VaR/CVaR, and beta.
3. **Evaluate Fundamentals & Scores:** Retrieve fundamentals snapshot and compute Piotroski F, Altman Z/Z'', and Beneish M scores via `valuation` when financial statement inputs are available.
4. **Synthesize with Citations:** Present all observed figures with `[1]..[k]` citations referencing tool, provider, query, and `as_of_date`. Tag any qualitative thesis notes as `[opinion/estimate]`.
5. **Attach Disclaimer:** End with the mandatory non-financial-advice disclaimer.
