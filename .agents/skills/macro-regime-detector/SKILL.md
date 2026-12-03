---
name: macro-regime-detector
description: Detect structural macro regime transitions (1-2 year horizon) using cross-asset ratio analysis. Analyze RSP/SPY concentration, yield curve, credit conditions, size factor, equity-bond relationship, and sector rotation to identify regime shifts between Concentration, Broadening, Contraction, Inflationary, and Transitional states. Run when user asks about macro regime, market regime change, structural rotation, or long-term market positioning.
---


# Macro Regime Detector

Detect structural macro regime transitions using monthly-frequency cross-asset ratio analysis. This skill identifies 1-2 year regime shifts that inform strategic portfolio positioning.

## When to Use

- User asks about current macro regime or regime transitions
- User wants to understand structural market rotations (concentration vs broadening)
- User asks about long-term positioning based on yield curve, credit, or cross-asset signals
- User references RSP/SPY ratio, IWM/SPY, HYG/LQD, or other cross-asset ratios
- User wants to assess whether a regime change is underway

## Workflow

1. Load reference documents for methodology context:
   - `references/regime_detection_methodology.md`
   - `references/indicator_interpretation_guide.md`

2. **Primary Path (Yahoo Finance only — no key needed):**
   Fetch Treasury yields (`^IRX`/`^FVX`/`^TNX`/`^TYX`) and the 9 sector/asset ETFs via Yahoo Finance (`yfinance`), or use the built-in MyStockApp tools (`uv run python -m agent.tools.cli macro` for Treasury yields, `uv run python -m agent.tools.cli ohlcv --json '{"symbol":"SPY","period":"2y"}'` for ETF prices).
   > **Limitation (Yahoo-only):** FRED macro series (e.g. unemployment, CPI) are not available via Yahoo Finance — use the Treasury-yield indices above for the yield-curve component and skip other FRED series, or supply them from the user's own materials. Do NOT use FRED API keys.
   *(Note: The bundled `.agents/skills/macro-regime-detector/scripts/macro_regime_detector.py` script defaults to FMP, which violates MyStockApp's Yahoo-only policy. Do NOT use FMP inside MyStockApp, and do NOT run that script until its data layer is rewritten to `yfinance`.)*

3. Read the generated Markdown report (or `agent.tools.cli macro` JSON output) and present findings to user.

4. Provide additional context using `.agents/skills/macro-regime-detector/references/historical_regimes.md` when user asks about historical parallels.

## Prerequisites

- **Data:** Yahoo Finance via `yfinance` — zero API keys required.
- Legacy standalone script `.agents/skills/macro-regime-detector/scripts/macro_regime_detector.py` still requires FMP access and must NOT be run until rewritten to `yfinance`; use the Yahoo Finance path above (or `uv run python -m agent.tools.cli macro`) instead.

## 6 Components

| # | Component | Ratio/Data | Weight | What It Detects |
|---|-----------|------------|--------|-----------------|
| 1 | Market Concentration | RSP/SPY | 25% | Mega-cap concentration vs market broadening |
| 2 | Yield Curve | 10Y-2Y spread | 20% | Interest rate cycle transitions |
| 3 | Credit Conditions | HYG/LQD | 15% | Credit cycle risk appetite |
| 4 | Size Factor | IWM/SPY | 15% | Small vs large cap rotation |
| 5 | Equity-Bond | SPY/TLT + correlation | 15% | Stock-bond relationship regime |
| 6 | Sector Rotation | XLY/XLP | 10% | Cyclical vs defensive appetite |

## 5 Regime Classifications

- **Concentration**: Mega-cap leadership, narrow market
- **Broadening**: Expanding participation, small-cap/value rotation
- **Contraction**: Credit tightening, defensive rotation, risk-off
- **Inflationary**: Positive stock-bond correlation, traditional hedging fails
- **Transitional**: Multiple signals but unclear pattern

## Output

- `macro_regime_YYYY-MM-DD_HHMMSS.json` — Structured data for programmatic use
- `macro_regime_YYYY-MM-DD_HHMMSS.md` — Human-readable report with:
  1. Current Regime Assessment
  2. Transition Signal Dashboard
  3. Component Details
  4. Regime Classification Evidence
  5. Portfolio Posture Recommendations

## Relationship to Other Skills

| Aspect | Macro Regime Detector | Market Top Detector | Market Breadth Analyzer |
|--------|----------------------|--------------------|-----------------------|
| Time Horizon | 1-2 years (structural) | 2-8 weeks (tactical) | Current snapshot |
| Data Granularity | Monthly (6M/12M SMA) | Daily (25 business days) | Daily CSV |
| Detection Target | Regime transitions | 10-20% corrections | Breadth health score |
| API Calls | 0 paid calls (`yfinance`, no key) | 0 paid calls (`yfinance`, no key) | 0 (Free CSV) |

## Script Arguments

> **Script note (Yahoo-only migration):** the bundled `macro_regime_detector.py` script still takes `--api-key` (FMP) and defaults to FMP data. Do NOT run it with an FMP key. The Yahoo Finance workflow above replaces it; the script's other options (`--output-dir`, `--days`, default 600) are unchanged in meaning once its data layer is rewritten to `yfinance`.

## Resources

- `references/regime_detection_methodology.md` — Detection methodology and signal interpretation
- `references/indicator_interpretation_guide.md` — Guide for interpreting cross-asset ratios
- `references/historical_regimes.md` — Historical regime examples for context
