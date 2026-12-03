---
name: dcf_valuation
label: DCF Intrinsic Valuation
group: Valuation
description: Deterministic WACC and Discounted Cash Flow (DCF) intrinsic value estimate with sensitivity inputs and explicit margin-of-safety assumptions.
allowed_tools:
  - quote
  - ohlcv
  - calc
  - valuation
  - risk
specialist: equity
required_outputs:
  - WACC & Cost of Capital Inputs
  - Projected Free Cash Flow & Terminal Value
  - Intrinsic Value per Share vs Market Price
  - Sensitivity & Assumption Risks
  - Numbered Citations & Disclaimer
---

# Skill: DCF Valuation (`dcf_valuation`)

## Objective
Estimate intrinsic equity value per share for a US stock using deterministic `compute_wacc` and `compute_dcf` functions, keeping every assumption transparent.

## Playbook Steps
1. **Gather Baseline Market & Fundamental Data:** Fetch `quote`, `ohlcv`, and fundamentals snapshot (free cash flow, debt, cash, shares outstanding, beta).
2. **Compute Beta & Risk-Free Context:** Use `risk` (with `SPY` benchmark) to cross-check historical beta and volatility.
3. **Calculate WACC & DCF Deterministically:** Invoke `valuation` (`wacc` and `dcf`) with explicit risk-free rate, equity risk premium, terminal growth rate, and projection horizon. Never calculate PV or terminal value mentally.
4. **Compare Against Current Price:** Use `calc` to compute upside/downside percentage vs current USD price.
5. **Flag Assumptions & Citations:** Cite observed market inputs `[n]`, mark growth/margin/terminal assumptions as `[opinion/estimate]`, and include the non-financial-advice disclaimer.
