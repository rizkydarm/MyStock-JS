---
name: institutional-flow-tracker
description: Use this skill to track institutional investor ownership changes and portfolio flows using 13F filings data. Analyzes hedge funds, mutual funds, and other institutional holders to identify stocks with significant smart money accumulation or distribution. Helps discover stocks before major moves by following where sophisticated investors are deploying capital.
---


# Institutional Flow Tracker

## Overview

This skill tracks institutional investor activity through 13F SEC filings to identify "smart money" flows into and out of stocks. By analyzing quarterly changes in institutional ownership, you can discover stocks that sophisticated investors are accumulating before major price moves, or identify potential risks when institutions are reducing positions.

**Key Insight:** Institutional investors (hedge funds, pension funds, mutual funds) manage trillions of dollars and conduct extensive research. Their collective buying/selling patterns often precede significant price movements by 1-3 quarters.

## Prerequisites

- **Data:** Yahoo Finance via `yfinance` — no API key required. Institutional holders come from `yfinance` (`Ticker.institutional_holders` for the top holders and `Ticker.major_holders` for institutional ownership %).
- **Python 3.9+:** Required for running analysis scripts
- **Dependencies:** `pip install yfinance` (scripts handle missing dependencies gracefully)

> **Script note (Yahoo-only migration):** the bundled scripts (`scripts/track_institutional_flow.py`, `scripts/analyze_single_stock.py`, `scripts/data_quality.py`, `scripts/track_institution_portfolio.py`) still fetch 13F data from the FMP API and require `FMP_API_KEY`. Do NOT run them until their data layer is rewritten to `yfinance`. Until then, run the workflow below directly in your harness using `yfinance`.

> **Limitation (Yahoo-only):** Yahoo Finance gives the *latest* institutional-holder snapshot only — it has no quarter-over-quarter 13F change history and no cross-stock 13F screening. Quarter-over-quarter change can only be measured by saving each quarter's snapshot yourself (or by reading the actual 13F filing on SEC EDGAR, the official public filing source, no key). Cross-stock screening by institutional change is not available via Yahoo — run per-stock checks on candidates found by other screeners instead.

## When to Use This Skill

Use this skill when:
- Validating investment ideas (checking if smart money agrees with your thesis)
- Discovering new opportunities (finding stocks institutions are accumulating)
- Risk assessment (identifying stocks institutions are exiting)
- Portfolio monitoring (tracking institutional support for your holdings)
- Following specific investors (tracking Warren Buffett, Cathie Wood, etc.)
- Sector rotation analysis (identifying where institutions are rotating capital)

**Do NOT use when:**
- Seeking real-time intraday signals (13F data has 45-day reporting lag)
- Analyzing micro-cap stocks (<$100M market cap with limited institutional interest)
- Looking for short-term trading signals (<3 months horizon)

## Data Sources & Requirements

### Required: Yahoo Finance (`yfinance`) — no API key

This skill uses Yahoo Finance via `yfinance` to access institutional ownership data:

```python
import yfinance as yf
t = yf.Ticker("AAPL")
holders = t.institutional_holders  # top institutional holders: Holder, Shares, Date Reported, % Out, Value
major = t.major_holders            # institutional ownership % and insider ownership %
```

No API key, no tier limits, no paid plan. For the full 13F filing text of a specific manager, use SEC EDGAR (https://www.sec.gov/cgi-bin/browse-edgar) — the official public filing source, no key required.

**13F Filing Schedule:**
- Filed quarterly within 45 days after quarter end
- Q1 (Jan-Mar): Filed by mid-May
- Q2 (Apr-Jun): Filed by mid-August
- Q3 (Jul-Sep): Filed by mid-November
- Q4 (Oct-Dec): Filed by mid-February

## Analysis Workflow

### Step 1: Build a Candidate List, Then Check Each Stock

Limitation (Yahoo-only): cross-stock screening by institutional change is NOT available via Yahoo Finance — there is no Yahoo endpoint that ranks all stocks by 13F change. Instead, take candidates from other screeners (e.g. Value Dividend Screener, finviz-screener, pead-screener) or from the user's holdings, then check each candidate's institutional ownership with `yfinance` as in Step 2. Do NOT run the old `track_institutional_flow.py` screening script — it still uses the FMP API.

**Per-stock output includes:**
- Stock ticker and company name
- Current institutional ownership % (of shares outstanding, from `major_holders`)
- Number of institutions holding (top holders from `institutional_holders`)
- Top institutional holders
- Quarter-over-quarter change in shares held — only if you saved a prior quarter's snapshot yourself (see the Limitation note in Prerequisites); otherwise mark it "not available via Yahoo Finance" and compare against the 13F filing on SEC EDGAR

### Step 2: Deep Dive on Specific Stocks

For detailed analysis of a specific stock's institutional ownership, use Yahoo Finance via `yfinance`:

```python
import yfinance as yf
t = yf.Ticker("AAPL")
holders = t.institutional_holders  # top holders with shares, % out, value, date reported
major = t.major_holders            # institutional ownership %
```

**This generates:**
- Current institutional ownership % and top holders (latest snapshot)
- Concentration analysis (top 10 holders' % of total institutional ownership)
- Historical institutional ownership trend (8 quarters) — only from snapshots you saved yourself in prior quarters; Yahoo Finance does not provide 13F history
- New / increased / decreased positions among the largest holders — only measurable against a saved prior snapshot or the 13F filing on SEC EDGAR
- Data quality assessment with coverage-based reliability grade

**Key metrics to evaluate:**
- **Ownership %:** Higher institutional ownership (>70%) = more stability but limited upside
- **Ownership Trend:** Rising ownership = bullish, falling = bearish
- **Concentration:** High concentration (top 10 > 50%) = risk if they sell
- **Quality of Holders:** Presence of quality long-term investors (Berkshire, Fidelity) vs momentum funds

### Step 3: Track Specific Institutional Investors

> **Note:** `track_institution_portfolio.py` is **not yet implemented**. Yahoo Finance organizes
> institutional holder data by stock (not by institution), so full portfolio reconstruction
> from Yahoo data alone is impractical.

**Alternative approach — check if a specific institution holds a stock:**
```python
import yfinance as yf
holders = yf.Ticker("AAPL").institutional_holders
# Search the holders table for "Berkshire" or "ARK"
```

**For full institution-level portfolio tracking, use the official public source:**
1. **SEC EDGAR:** https://www.sec.gov/cgi-bin/browse-edgar (official 13F filings, no key)
Do NOT use WhaleWisdom or DataRoma — they are non-Yahoo 13F aggregators and are not used in MyStockApp.

### Step 4: Interpretation and Action

Read the references for interpretation guidance:
- `references/13f_filings_guide.md` - Understanding 13F data and limitations
- `references/institutional_investor_types.md` - Different investor types and their strategies
- `references/interpretation_framework.md` - How to interpret institutional flow signals

**Signal Strength Framework:**

**Strong Bullish (Consider buying):**
- Institutional ownership increasing >15% QoQ
- Number of institutions increasing >10%
- Quality long-term investors adding positions
- Low current ownership (<40%) with room to grow
- Accumulation happening across multiple quarters

**Moderate Bullish:**
- Institutional ownership increasing 5-15% QoQ
- Mix of new buyers and sellers, net positive
- Current ownership 40-70%

**Neutral:**
- Minimal change in ownership (<5%)
- Similar number of buyers and sellers
- Stable institutional base

**Moderate Bearish:**
- Institutional ownership decreasing 5-15% QoQ
- More sellers than buyers
- High ownership (>80%) limiting new buyers

**Strong Bearish (Consider selling/avoiding):**
- Institutional ownership decreasing >15% QoQ
- Number of institutions decreasing >10%
- Quality investors exiting positions
- Distribution happening across multiple quarters
- Concentration risk (top holder selling large position)

### Step 5: Portfolio Application

**For new positions:**
1. Run institutional analysis on your stock idea
2. Look for confirmation (institutions also accumulating)
3. If strong bearish signals, reconsider or reduce position size
4. If strong bullish signals, gain confidence in thesis

**For existing holdings:**
1. Quarterly review after 13F filing deadlines
2. Monitor for distribution (early warning system)
3. If institutions are exiting, re-evaluate your thesis
4. Consider trimming if widespread institutional selling

**Screening workflow integration:**
1. Use Value Dividend Screener or other screeners to find candidates
2. Run Institutional Flow Tracker on top candidates
3. Prioritize stocks with institutional accumulation
4. Avoid stocks with institutional distribution

## Output Format

All analysis generates structured markdown reports saved to repository root:

**Filename convention:** `institutional_flow_analysis_<TICKER/THEME>_<DATE>.md`

**Report sections:**
1. Executive Summary (key findings)
2. Institutional Ownership Trend (current vs historical)
3. Top Holders and Changes
4. New Buyers vs Sellers
5. Concentration Analysis
6. Interpretation and Recommendations
7. Data Sources and Timestamp

## Data Reliability Grades

All analysis includes a **coverage-based reliability grade**:

- **Grade A:** A comparable prior quarter exists and the stock has **>= 50** institutional (13F) holders. Dense coverage, safe for ranking.
- **Grade B:** A comparable prior quarter exists and the stock has **>= 10** holders. Usable but thin — reference only.
- **Grade C:** No comparable prior quarter (change not measurable) or **< 10** holders. EXCLUDED from screening results.

The screening script (`track_institutional_flow.py`) automatically excludes Grade C stocks.
The single stock analysis (`analyze_single_stock.py`) displays the grade with appropriate warnings.

**Why coverage, not per-holder reconciliation:** Yahoo Finance returns the latest holder snapshot only, with no reconciled quarter-over-quarter deltas. The quality signal that matters in practice is therefore **breadth** (how many managers hold the name) and whether a prior snapshot you saved yourself exists to measure change against — which is what the grade reflects. Always state whether a QoQ comparison was possible; if not, say so instead of implying a change.

## Limitations and Caveats

**Data Lag:**
- 13F filings have 45-day reporting delay
- Positions may have changed since filing date
- Use as confirming indicator, not leading signal

**Coverage:**
- Only institutions managing >$100M are required to file
- Excludes individual investors and smaller funds
- International institutions may not file 13F

**Reporting Rules:**
- Only long equity positions reported (no shorts, options, bonds)
- Holdings as of quarter-end snapshot
- Some positions may be confidential (delayed reporting)

**Interpretation:**
- Correlation ≠ causation (stocks can fall despite institutional buying)
- Consider overall market environment and fundamentals
- Combine with technical analysis and other skills

## Advanced Use Cases

**Insider + Institutional Combo:**
- Look for stocks where both insiders AND institutions are buying
- Particularly powerful signal when aligned

**Sector Rotation Detection:**
- Track aggregate institutional flows by sector
- Identify early rotation trends before they appear in price

**Contrarian Plays:**
- Find quality stocks institutions are selling (potential value)
- Requires strong fundamental conviction

**Smart Money Validation:**
- Before major position, check if smart money agrees
- Gain confidence or find overlooked risks

## References

The `references/` folder contains detailed guides:

- **13f_filings_guide.md** - Comprehensive guide to 13F SEC filings, what they include, reporting requirements, and data quality considerations
- **institutional_investor_types.md** - Different types of institutional investors (hedge funds, mutual funds, pension funds, etc.), their typical strategies, and how to interpret their moves
- **interpretation_framework.md** - Detailed framework for interpreting institutional ownership changes, signal quality assessment, and integration with other analysis

## Script Parameters

### track_institutional_flow.py

Main screening script for finding stocks with significant institutional changes.

> **Status: DO NOT RUN — still FMP-based.** Cross-stock 13F screening is not available via Yahoo Finance (see Step 1). The script's options below are documented for reference only, until it is rewritten to `yfinance`:
- `--top N`: Return top N stocks by institutional change (default: 50)
- `--min-change-percent X`: Minimum % change in institutional ownership (default: 10)
- `--min-market-cap X`: Minimum market cap in dollars (default: 1B)
- `--sector NAME`: Filter by specific sector
- `--min-institutions N`: Minimum number of institutional holders (default: 10)
- `--limit N`: Number of stocks to fetch from screener (default: 100)
- `--output FILE`: Output JSON file path
- `--output-dir DIR`: Output directory for reports (default: reports/)
- `--sort-by FIELD`: Sort by 'ownership_change' or 'institution_count_change'

### analyze_single_stock.py

Deep dive analysis on a specific stock's institutional ownership.

> **Status: DO NOT RUN — still FMP-based.** Use the `yfinance` workflow in Step 2 instead. The script's options below are documented for reference only, until it is rewritten to `yfinance`:
- Ticker symbol (positional argument)
- `--quarters N`: Number of quarters to analyze (default: 8, i.e., 2 years)
- `--output FILE`: Output markdown report path
- `--output-dir DIR`: Output directory for reports (default: reports/)
- `--compare-to TICKER`: Compare institutional ownership to another stock (future feature)

### track_institution_portfolio.py

**Status: NOT YET IMPLEMENTED**

This script is a placeholder. Yahoo Finance organizes institutional holder data by stock (not by institution), making full portfolio reconstruction impractical from Yahoo data alone.

For institution-specific portfolio tracking, use SEC EDGAR: https://www.sec.gov/cgi-bin/browse-edgar (official 13F filings, no key).

### Data Quality Module (data_quality.py)

Shared utility module used by both `track_institutional_flow.py` and `analyze_single_stock.py`:

- **coverage_grade():** Assigns A/B/C grade from holder breadth + prior-quarter availability
- **latest filed quarter helpers** (`current_quarter()`, `iter_quarters()`, `quarter_end_date()`): walk back to the most recent quarter with filed 13F data
- **normalize_holder():** Maps a `extract-analytics/holder` row to `{name, shares, change, is_new, is_sold_out}`
- **is_tradable_stock():** Filters out ETFs, funds, and inactive stocks
- **deduplicate_share_classes():** Removes BRK-A/B, GOOG/GOOGL duplicates

## Integration with Other Skills

**Value Dividend Screener + Institutional Flow:**
```
1. Run Value Dividend Screener to find candidates
2. For each candidate, check institutional flow
3. Prioritize stocks with rising institutional ownership
```

**US Stock Analysis + Institutional Flow:**
```
1. Run comprehensive fundamental analysis
2. Validate with institutional ownership trends
3. If institutions are selling, investigate why
```

**Portfolio Manager + Institutional Flow:**
```
1. Take the current portfolio from the user's own records (Real Portfolio Tracker / DCA paper-trading ledger) — never from a broker API; MyStockApp has no broker connection
2. Run institutional analysis on each holding
3. Flag positions with deteriorating institutional support
4. Consider rebalancing away from distribution
```

**Technical Analyst + Institutional Flow:**
```
1. Identify technical setup (e.g., breakout)
2. Check if institutional buying confirms
3. Higher conviction if both align
```

## Best Practices

1. **Quarterly Reviews:** Set calendar reminders for 13F filing deadlines
2. **Multi-Quarter Trends:** Look for sustained trends (3+ quarters), not one-time changes
3. **Quality Over Quantity:** Berkshire adding > 100 small funds adding
4. **Context Matters:** Rising ownership in a falling stock may be value investors catching a falling knife
5. **Combine Signals:** Never use institutional flow in isolation
6. **Update Your Data:** Re-run analysis each quarter as new 13Fs are filed

## Support & Resources

- Yahoo Finance via `yfinance`: https://github.com/ranaroussi/yfinance (no key required)
- SEC 13F Filings Database: https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&type=13F

---

**Note:** This skill is designed for long-term investors (3-12 month horizon). For short-term trading, combine with technical analysis and other momentum indicators.
