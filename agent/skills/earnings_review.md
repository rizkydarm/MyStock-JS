---
name: earnings_review
label: Earnings & Fundamentals Review
group: Companies
description: Deterministic review of revenue, margins, profitability, cash generation, and post-earnings price/volatility reaction for a US company.
allowed_tools:
  - quote
  - ohlcv
  - indicators
  - calc
  - valuation
  - risk
specialist: equity
required_outputs:
  - Earnings & Margin Breakdown
  - Post-Period Price & Volume Reaction
  - Balance-Sheet & Earnings Quality Checks
  - Key Open Questions
  - Numbered Citations & Disclaimer
---

# Skill: Earnings Review (`earnings_review`)

## Objective
Evaluate a US company's reported financial performance, profitability ratios, and post-announcement market reaction without hallucinating arithmetic.

## Playbook Steps
1. **Fetch Latest Quote, OHLCV & Fundamentals:** Pull current quote, recent daily bars (`ohlcv`), and Yahoo Finance fundamentals snapshot.
2. **Verify Exact Ratios via `calc`:** Use `calc` for any YoY/QoQ deltas, gross/operating/net margin comparisons, free cash flow conversion, or EPS multiples.
3. **Run Quality & Distress Diagnostics:** Compute Piotroski F-score, Altman Z-score, and Beneish M-score via `valuation` to check earnings manipulation and balance-sheet resilience.
4. **Measure Market Reaction:** Use `indicators` and `risk` to inspect recent price momentum, RSI/MACD shifts, ATR volatility expansion, and drawdown context.
5. **Document Citations & Gaps:** Cite every number `[n]`. Clearly note any quarterly line items missing from Yahoo Finance fundamentals and label forward commentary `[opinion/estimate]`.
