---
name: relative_valuation
label: Relative Valuation & Peer Multiples
group: Valuation
description: Peer comparison across valuation multiples (P/E, forward P/E, EV/EBITDA, P/B, P/S) and profitability metrics for US stocks and ETFs.
allowed_tools:
  - quote
  - ohlcv
  - calc
  - valuation
  - screener
specialist: equity
required_outputs:
  - Target vs Peer Multiples Table
  - Implied Peer Valuation Range
  - Quality & Growth Context
  - Numbered Citations & Disclaimer
---

# Skill: Relative Valuation (`relative_valuation`)

## Objective
Benchmark a US company's valuation multiples against sector peers in the configured US universe using deterministic `compute_comps` math.

## Playbook Steps
1. **Select Peer Set:** Identify comparable US tickers from `config/universe.yaml` or run `screener` filtered by sector.
2. **Collect Target & Peer Quotes/Fundamentals:** Fetch `quote` and fundamentals snapshots for the target and peer group.
3. **Compute Peer Statistics:** Invoke `valuation` (`comps`) to calculate peer median/mean multiples and implied target valuation deterministically.
4. **Cross-Check Quality Differences:** Use `calc` to compare ROE, operating margins, and revenue growth alongside multiples so cheapness is not confused with structural deterioration.
5. **Cite & Disclose:** Attach numbered `[n]` citations to every peer metric, tag peer-selection rationale as `[opinion/estimate]`, and attach the disclaimer.
