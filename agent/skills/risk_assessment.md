---
name: risk_assessment
label: Downside Risk & Thesis Stress Test
group: Risk
description: Quantitative tail-risk, drawdown, correlation, balance-sheet fragility, and thesis invalidation assessment for a US holding or candidate.
allowed_tools:
  - quote
  - ohlcv
  - indicators
  - calc
  - valuation
  - risk
specialist: risk
required_outputs:
  - Tail Risk & Drawdown Profile
  - Benchmark Sensitivity & Volatility Regime
  - Financial Distress & Accounting Checks
  - Key Invalidation Conditions & Missing Evidence
  - Numbered Citations & Disclaimer
---

# Skill: Risk Assessment (`risk_assessment`)

## Objective
Identify what can cause permanent capital loss or severe drawdown in a US stock, ETF, or portfolio, combining deterministic risk math with explicit thesis stress-testing.

## Playbook Steps
1. **Compute Quantitative Risk Profile:** Fetch `ohlcv` for the target and `SPY` benchmark, then run `risk` to compute annualised volatility, Sharpe, Sortino, Calmar, max drawdown, recovery days, historical 95% VaR/CVaR, beta, alpha, and tracking error.
2. **Check Market Regime:** Inspect volatility and turbulence state via `indicators` (`^VIX` / `VIXY` regime).
3. **Evaluate Fundamental Fragility:** When applicable, compute Altman Z/Z'', Piotroski F, and Beneish M via `valuation`.
4. **List Invalidation Triggers & Gaps:** Clearly distinguish cited quantitative risks `[n]` from qualitative bear-case scenarios `[opinion/estimate]`. Never mix Paper DCA and Real Portfolio numbers.
5. **Attach Mandatory Disclaimer:** Remind the user that analysis is educational and not financial advice.
