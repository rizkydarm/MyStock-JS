---
name: market-top-detector
description: Detects market top probability using O'Neil Distribution Days, Minervini Leading Stock Deterioration, and Monty Defensive Sector Rotation. Generates a 0-100 composite score with risk zone classification. Use when user asks about market top risk, distribution days, defensive rotation, leadership breakdown, or whether to reduce equity exposure. Focuses on 2-8 week tactical timing signals for 10-20% corrections.
---


# Market Top Detector Skill

## Purpose

Detect the probability of a market top formation using a quantitative 6-component scoring system (0-100). Integrates three proven market top detection methodologies:

1. **O'Neil** - Distribution Day accumulation (institutional selling)
2. **Minervini** - Leading stock deterioration pattern
3. **Monty** - Defensive sector rotation signal

Unlike the Bubble Detector (macro/multi-month evaluation), this skill focuses on **tactical 2-8 week timing signals** that precede 10-20% market corrections.

## When to Use This Skill

**English:**
- User asks "Is the market topping?" or "Are we near a top?"
- User notices distribution days accumulating
- User observes defensive sectors outperforming growth
- User sees leading stocks breaking down while indices hold
- User asks about reducing equity exposure timing
- User wants to assess correction probability for the next 2-8 weeks

**Japanese input (translate to English before applying):**
- "Is a top near?" / "Should I take profits now?"
- Concern about distribution days accumulating
- Defensive sectors outperforming growth
- Leading stocks starting to break down while indices still hold up
- Timing a reduction in exposure
- Assessing correction probability for the next 2-8 weeks

## Prerequisites

**Required:**
- **Data:** Yahoo Finance via `yfinance` — no API key required. Use it for S&P 500 (`^GSPC`), QQQ, VIX (`^VIX`), leading ETFs (ARKK, WCLD, IGV, XBI, SOXX, SMH, KWEB, TAN), and sector ETFs (XLU, XLP, XLV, VNQ, XLK, XLC, XLY).
- **WebSearch Access:** Required to collect S&P 500 breadth (50DMA %) and CBOE Put/Call ratio data (see Limitation notes in Phase 1 — neither is available via Yahoo Finance).

**Optional:**
- **Margin Debt Data:** Enhances sentiment scoring but typically 1-2 months lagged.
- **VIX Term Structure:** Computed from Yahoo Finance `^VIX` and `^VIX3M` quotes via `yfinance`; manual override via `--vix-term`.

**Data Freshness:** All manually collected data should be from the most recent 3 business days for accurate analysis.

## Difference from Bubble Detector

| Aspect | Market Top Detector | Bubble Detector |
|--------|-------------------|-----------------|
| Timeframe | 2-8 weeks | Months to years |
| Target | 10-20% correction | Bubble collapse (30%+) |
| Methodology | O'Neil/Minervini/Monty | Minsky/Kindleberger |
| Data | Price/Volume + Breadth | Valuation + Sentiment + Social |
| Score Range | 0-100 composite | 0-15 points |

---

## Execution Workflow

### Phase 1: Data Collection via WebSearch

Before running the Python script, collect the following data using WebSearch.
**Data Freshness Requirement:** All data must be from the most recent 3 business days. Stale data degrades analysis quality.

```
1. S&P 500 Breadth (200DMA above %)
   AUTO-FETCHED from TraderMonty CSV (no WebSearch needed)
   The script fetches this automatically from GitHub Pages CSV data.
   Override: --breadth-200dma [VALUE] to use a manual value instead.
   Disable: --no-auto-breadth to skip auto-fetch entirely.

2. [REQUIRED] S&P 500 Breadth (50DMA above %)
   Valid range: 20-100
   Limitation (Yahoo-only): the % of S&P 500 stocks above their 50-day moving average is not available via Yahoo Finance — collect it via public web search as below, or skip this input and note the gap.
   Primary search: "S&P 500 percent stocks above 50 day moving average"
   Fallback: "market breadth 50dma site:barchart.com"
   Direct fallback when search snippets are poor: fetch `https://www.barchart.com/stocks/quotes/$S5FI/overview` and extract the embedded `lastPrice` / `tradeTime` for “S&P 500 Stocks Above 50-Day Average”.
   Record the data date

3. [REQUIRED] CBOE Equity Put/Call Ratio
   Valid range: 0.30-1.50
   Limitation (Yahoo-only): the CBOE equity put/call ratio is not available via Yahoo Finance — collect it via public web search as below, or skip this input and note the gap.
   Primary search: "CBOE equity put call ratio today"
   Fallback: "CBOE total put call ratio current"
   Fallback: "put call ratio site:cboe.com"
   Direct fallback when Cboe CSV endpoints are stale: fetch `https://ycharts.com/indicators/cboe_equity_put_call_ratio` and parse the “Last Value” / “Latest Period” table fields. Treat this as a secondary source and cite it in freshness notes.
   Record the data date

4. [OPTIONAL] VIX Term Structure
   Values: steep_contango / contango / flat / backwardation
   Primary search: "VIX VIX3M ratio term structure today"
   Fallback: "VIX futures term structure contango backwardation"
   Note: Computed from Yahoo Finance `^VIX` and `^VIX3M` quotes via `yfinance`.
   CLI --vix-term overrides the computed value.

5. [OPTIONAL] Margin Debt YoY %
   Primary search: "FINRA margin debt latest year over year percent"
   Fallback: "NYSE margin debt monthly"
   Note: Typically 1-2 months lagged. Record the reporting month.
```

### Phase 2: Execute Python Script

Run the script with collected data as CLI arguments:

Collect the inputs above, then run the scoring on Yahoo Finance data (`yfinance`, no API key):

```python
import yfinance as yf
# Index + volatility history and quotes
spy = yf.Ticker("^GSPC").history(period="6mo")
qqq = yf.Ticker("QQQ").history(period="6mo")
vix = yf.Ticker("^VIX").history(period="6mo")
vix3m = yf.Ticker("^VIX3M").history(period="6mo")  # VIX term structure
# Leading ETFs: ARKK, WCLD, IGV, XBI, SOXX, SMH, KWEB, TAN
# Sector ETFs: XLU, XLP, XLV, VNQ, XLK, XLC, XLY
```

The analysis will:
1. Fetch S&P 500, QQQ, VIX quotes and history via Yahoo Finance (`yfinance`)
2. Fetch Leading ETF (ARKK, WCLD, IGV, XBI, SOXX, SMH, KWEB, TAN) data via Yahoo Finance
3. Fetch Sector ETF (XLU, XLP, XLV, VNQ, XLK, XLC, XLY) data via Yahoo Finance
4. Calculate all 6 components
5. Generate composite score and reports

> **Script note (Yahoo-only migration):** the bundled scripts (`scripts/market_top_detector.py`, `scripts/fmp_client.py`, `scripts/scorer.py`, `scripts/report_generator.py`) still fetch data from the FMP API and require `--api-key $FMP_API_KEY`. Do NOT run them until their data layer is rewritten to `yfinance`. Until then, run the workflow above directly in your harness using `yfinance`. The 200DMA breadth auto-fetch from the free public TraderMonty CSV is unchanged (see market-breadth-analyzer for its Yahoo-only limitation note).

### Phase 3: Present Results

Present the generated Markdown report to the user, highlighting:
- Composite score and risk zone
- Data freshness warnings (if any data older than 3 days)
- Strongest warning signal (highest component score)
- Historical comparison (closest past top pattern)
- What-if scenarios (sensitivity to key changes)
- Recommended actions based on risk zone
- Follow-Through Day status (if applicable)
- Delta vs previous run (if prior report exists)

---

## 6-Component Scoring System

| # | Component | Weight | Data Source | Key Signal |
|---|-----------|--------|-------------|------------|
| 1 | Distribution Day Count | **25%** | Yahoo Finance (`yfinance`) | Institutional selling in last 25 trading days |
| 2 | Leading Stock Health | **20%** | Yahoo Finance (`yfinance`) | Growth ETF basket deterioration |
| 3 | Defensive Sector Rotation | **15%** | Yahoo Finance (`yfinance`) | Defensive vs Growth relative performance |
| 4 | Market Breadth Divergence | **15%** | Auto (CSV) + WebSearch | 200DMA (auto) / 50DMA (WebSearch) breadth vs index level |
| 5 | Index Technical Condition | **15%** | Yahoo Finance (`yfinance`) | MA structure, failed rallies, lower highs |
| 6 | Sentiment & Speculation | **10%** | Yahoo Finance + WebSearch | VIX, Put/Call, term structure |

## Risk Zone Mapping

| Score | Zone | Risk Budget | Action |
|-------|------|-------------|--------|
| 0-20 | Green (Normal) | 100% | Normal operations |
| 21-40 | Yellow (Early Warning) | 80-90% | Tighten stops, reduce new entries |
| 41-60 | Orange (Elevated Risk) | 60-75% | Profit-taking on weak positions |
| 61-80 | Red (High Probability Top) | 40-55% | Aggressive profit-taking |
| 81-100 | Critical (Top Formation) | 20-35% | Maximum defense, hedging |

---

## API Requirements

**Required:** None — Yahoo Finance via `yfinance` (no API key).
**Optional:** WebSearch data for breadth and sentiment (improves accuracy)

## Output Files

- JSON: `market_top_YYYY-MM-DD_HHMMSS.json`
- Markdown: `market_top_YYYY-MM-DD_HHMMSS.md`

## Reference Documents

### `references/market_top_methodology.md`
- Full methodology with O'Neil, Minervini, and Monty frameworks
- Component scoring details and thresholds
- Historical validation notes

### `references/distribution_day_guide.md`
- Detailed O'Neil Distribution Day rules
- Stalling day identification
- Follow-Through Day (FTD) mechanics

### `references/historical_tops.md`
- Analysis of 2000, 2007, 2018, 2022 market tops
- Component score patterns during historical tops
- Lessons learned and calibration data

### When to Load References
- **First use:** Load `market_top_methodology.md` for full framework understanding
- **Distribution day questions:** Load `distribution_day_guide.md`
- **Historical context:** Load `historical_tops.md`
- **Regular execution:** References not needed - script handles scoring
