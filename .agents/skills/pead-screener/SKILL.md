---
name: pead-screener
description: Screen post-earnings gap-up stocks for PEAD (Post-Earnings Announcement Drift) patterns. Analyzes weekly candle formation to detect red candle pullbacks and breakout signals. Supports two input modes - Yahoo Finance earnings calendar via yfinance (Mode A) or earnings-trade-analyzer JSON output (Mode B). Use when user asks about PEAD screening, post-earnings drift, earnings gap follow-through, red candle breakout patterns, or weekly earnings momentum setups.
---


# PEAD Screener - Post-Earnings Announcement Drift

Screen post-earnings gap-up stocks for PEAD (Post-Earnings Announcement Drift) patterns using weekly candle analysis to detect red candle pullbacks and breakout signals.

## When to Use

- User asks for PEAD screening or post-earnings drift analysis
- User wants to find earnings gap-up stocks with follow-through potential
- User requests red candle breakout patterns after earnings
- User asks for weekly earnings momentum setups
- User provides earnings-trade-analyzer JSON output for further screening

## Prerequisites

- Data: Yahoo Finance via `yfinance` — no API key required. Earnings dates come from `yfinance` (`Ticker.calendar` / `Ticker.earnings_dates`); prices come from `Ticker.history`.
- For Mode B: earnings-trade-analyzer JSON output file with schema_version "1.0"

> **Script note (Yahoo-only migration):** the bundled scripts (`scripts/screen_pead.py`, `scripts/fmp_client.py`, `scripts/_fmp_compat.py`) still fetch data from the FMP API and require `FMP_API_KEY`. Do NOT run them until their data layer is rewritten to `yfinance`. Until then, run the workflow below directly in your harness using `yfinance`.

## Workflow

### Step 1: Prepare and Execute Screening

Run the PEAD screener script in one of two modes:

**Mode A (Yahoo Finance earnings calendar via `yfinance`):**
```python
import yfinance as yf
# Earnings dates for a watchlist ticker (last 14 days of earnings, 5-week monitoring window)
cal = yf.Ticker("AAPL").earnings_dates  # or .calendar for the next report date
hist = yf.Ticker("AAPL").history(period="3mo", interval="1wk")  # weekly candles
```
Default parameters: last 14 days of earnings, 5-week monitoring window. Custom parameters: `--lookback-days 21`, `--watch-weeks 6`, `--min-gap 5.0`, `--min-market-cap 1000000000` (same thresholds as before).

**Mode B (earnings-trade-analyzer JSON input):**
Use the earnings-trade-analyzer output file (`reports/earnings_trade_analyzer_YYYY-MM-DD_HHMMSS.json`) as the candidate list, with `--min-grade B` as the minimum grade. Same candidate schema as before; only the Mode A data source changed (Yahoo Finance instead of FMP).

**Scheduled US-equity routine pitfall:** Prefer Mode B for pre-market / US-equity cron briefs after running `earnings-trade-analyzer`. Mode A uses the Yahoo Finance earnings calendar — restrict it to US-listed symbols and the user's watchlist. If Mode A returns non-US symbols, mark PEAD output as degraded and treat it as manual-review only rather than a clean candidate source.

### Step 2: Review Results

1. Read the generated JSON and Markdown reports
2. Load `references/pead_strategy.md` for PEAD theory and pattern context
3. Load `references/entry_exit_rules.md` for trade management rules

### Step 3: Present Analysis

For each candidate, present:
- Stage classification (MONITORING, SIGNAL_READY, BREAKOUT, EXPIRED)
- Weekly candle pattern details (red candle location, breakout status)
- Composite score and rating
- Trade setup: entry, stop-loss, target, risk/reward ratio
- Liquidity metrics (ADV20, average volume)

### Step 4: Provide Actionable Guidance

Based on stages and ratings:
- **BREAKOUT + Strong Setup (85+):** High-conviction PEAD trade, full position size
- **BREAKOUT + Good Setup (70-84):** Solid PEAD setup, standard position size
- **SIGNAL_READY:** Red candle formed, set alert for breakout above red candle high
- **MONITORING:** Post-earnings, no red candle yet, add to watchlist
- **EXPIRED:** Beyond monitoring window, remove from watchlist

## Output

- `pead_screener_YYYY-MM-DD_HHMMSS.json` - Structured results with stage classification
- `pead_screener_YYYY-MM-DD_HHMMSS.md` - Human-readable report grouped by stage

## Resources

- `references/pead_strategy.md` - PEAD theory and weekly candle approach
- `references/entry_exit_rules.md` - Entry, exit, and position sizing rules
