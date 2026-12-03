---
name: value-dividend-screener
description: Screen US stocks for high-quality dividend opportunities combining value characteristics (P/E ratio under 20, P/B ratio under 2), attractive yields (3% or higher), and consistent growth (dividend/revenue/EPS trending up over 3 years). Uses Yahoo Finance (yfinance) only — no API key required. Use when user requests dividend stock screening, income portfolio ideas, or quality value stocks with strong fundamentals.
---


# Value Dividend Screener

## Overview

This skill identifies high-quality dividend stocks that combine value characteristics, attractive income generation, and consistent growth using **Yahoo Finance only** (`yfinance`, no API key required).

Screen US equities based on quantitative criteria including valuation ratios, dividend metrics, financial health, and profitability. Generate comprehensive reports ranking stocks by composite quality scores with detailed fundamental analysis.

**Screening approach:** Yahoo Finance has no server-side screener endpoint, so screening iterates over a candidate universe (a user-provided ticker list, S&P 500 constituents, dividend aristocrats, or the free public FinViz screener export) and fetches each ticker's data via `yfinance` (quote, financials, balance sheet, cash flow, dividend history). See "Known Limitations" for the consequences.

## When to Use

Invoke this skill when the user requests:
- "Find high-quality dividend stocks"
- "Screen for value dividend opportunities"
- "Show me stocks with strong dividend growth"
- "Find income stocks trading at reasonable valuations"
- "Screen for sustainable high-yield stocks"
- Any request combining dividend yield, valuation metrics, and fundamental analysis

## Workflow

### Step 1: Verify Data Access (No API Key Needed)

Yahoo Finance via `yfinance` needs no API key. Confirm it is installed and reachable:

```bash
python3 -c "import yfinance; print(yfinance.__version__)"
```

Do not ask the user for any paid data API key. No FMP, FinViz Elite, or other paid provider is used by this skill.

**Candidate universe:** pick one before screening:
- A user-provided ticker list, or
- S&P 500 constituents, or
- Dividend aristocrats / dividend growers list, or
- The free public FinViz screener export (free public screener reference only — no FinViz Elite subscription or API key).

### Step 2: Execute Screening Script

Run the screening script with appropriate parameters:

**Default execution (Top 20 stocks):**
```bash
python3 scripts/screen_dividend_stocks.py --top 20
```

**With a candidate universe file:**
```bash
python3 scripts/screen_dividend_stocks.py --universe tickers.txt --top 20
```

**Custom output location:**
```bash
python3 scripts/screen_dividend_stocks.py --top 50 --output /path/to/results.json
```

> **Script status note:** `scripts/screen_dividend_stocks.py` was written for the FMP API and has NOT yet been rewritten for Yahoo Finance. Until it is rewritten to `yfinance`, run the screen manually: for each candidate ticker, fetch `yf fundamentals TICKER`, `yf dividends TICKER`, and price history via the `yahoo-finance` skill, apply the filters in Step 2 below, and compute the composite scores. Do not use any FMP or FinViz Elite key to run the old script.

**Script behavior (Yahoo Finance):**
1. Load the candidate universe (user list, S&P 500, dividend aristocrats, or free public FinViz screener export).
2. For each candidate, fetch via `yfinance`:
   - Quote: price, market cap, dividend yield, P/E, P/B
   - Dividend history: 3-year dividend CAGR, any cuts
   - Financials: revenue and EPS trend over 3 years
   - Balance sheet / cash flow: payout ratios, FCF coverage, debt-to-equity, current ratio
   - Quality: ROE, profit margins
3. Apply the screening filters:
   - Dividend yield: 3%+ (3.5%+ in the report criteria)
   - Dividend growth (3Y CAGR): 5%+
   - EPS growth (3Y): Positive
   - P/B: Under 2
   - P/E: Under 20
   - Sales growth (3Y): Positive
   - Geography: USA
4. Composite scoring and ranking
5. Output top N stocks to JSON file

**Expected runtime:** depends on universe size; `yfinance` fetches are per-ticker, so a 100-300 ticker universe takes several minutes with polite pauses. Yahoo Finance may rate-limit heavy runs — pause and retry rather than hammering the endpoint.

### Step 3: Parse and Analyze Results

Read the generated JSON file:

```python
import json

with open('dividend_screener_results.json', 'r') as f:
    data = json.load(f)

metadata = data['metadata']
stocks = data['stocks']
```

**Key data points per stock:**
- Basic info: `symbol`, `company_name`, `sector`, `market_cap`, `price`
- Valuation: `dividend_yield`, `pe_ratio`, `pb_ratio`
- Growth metrics: `dividend_cagr_3y`, `revenue_cagr_3y`, `eps_cagr_3y`
- Sustainability: `payout_ratio`, `fcf_payout_ratio`, `dividend_sustainable`
- Financial health: `debt_to_equity`, `current_ratio`, `financially_healthy`
- Quality: `roe`, `profit_margin`, `quality_score`
- Overall ranking: `composite_score`

### Step 4: Generate Markdown Report

Create structured markdown report for user with following sections:

#### Report Structure

```markdown
# Value Dividend Stock Screening Report

**Generated:** [Timestamp]
**Screening Criteria:**
- Dividend Yield: >= 3.5%
- P/E Ratio: <= 20
- P/B Ratio: <= 2
- Dividend Growth (3Y CAGR): >= 5%
- Revenue Trend: Positive over 3 years
- EPS Trend: Positive over 3 years

**Total Results:** [N] stocks

---

## Top 20 Stocks Ranked by Composite Score

| Rank | Symbol | Company | Yield | P/E | Div Growth | Score |
|------|--------|---------|-------|-----|------------|-------|
| 1 | [TICKER] | [Name] | [%] | [X.X] | [%] | [XX.X] |
| ... |

---

## Detailed Analysis

### 1. [SYMBOL] - [Company Name] (Score: XX.X)

**Sector:** [Sector Name]
**Market Cap:** $[X.XX]B
**Current Price:** $[XX.XX]

**Valuation Metrics:**
- Dividend Yield: [X.X]%
- P/E Ratio: [XX.X]
- P/B Ratio: [X.X]

**Growth Profile (3-Year):**
- Dividend CAGR: [X.X]% [✓ Consistent / ⚠ One cut]
- Revenue CAGR: [X.X]%
- EPS CAGR: [X.X]%

**Dividend Sustainability:**
- Payout Ratio: [XX]%
- FCF Payout Ratio: [XX]%
- Status: [✓ Sustainable / ⚠ Monitor / ❌ Risk]

**Financial Health:**
- Debt-to-Equity: [X.XX]
- Current Ratio: [X.XX]
- Status: [✓ Healthy / ⚠ Caution]

**Quality Metrics:**
- ROE: [XX]%
- Net Profit Margin: [XX]%
- Quality Score: [XX]/100

**Investment Considerations:**
- [Key strength 1]
- [Key strength 2]
- [Risk factor or consideration]

---

[Repeat for other top stocks]

---

## Portfolio Construction Guidance

**Diversification Recommendations:**
- Sector breakdown of top 20 results
- Suggested allocation strategy
- Concentration risk warnings

**Monitoring Recommendations:**
- Key metrics to track quarterly
- Warning signs for each position
- Rebalancing triggers

**Risk Considerations:**
- Market cap concentration
- Sector biases in results
- Economic sensitivity warnings
```

### Step 5: Provide Context and Methodology

Reference screening methodology when explaining results:

**Key concepts to explain:**
- Why these specific thresholds (3.5% yield, P/E 20, P/B 2)
- Importance of dividend growth vs. static high yield
- How composite score balances value, growth, and quality
- Dividend sustainability vs. dividend trap distinction
- Financial health metrics significance

Load `references/screening_methodology.md` to provide detailed explanations of:
- Phase 1: Initial quantitative filters
- Phase 2: Growth quality filters
- Phase 3: Sustainability and quality analysis
- Composite scoring system
- Investment philosophy and limitations

### Step 6: Answer Follow-up Questions

Anticipate common user questions:

**"Why did [stock] not make the list?"**
- Check which criteria it failed (yield, valuation, growth, sustainability)
- Explain the specific filter that excluded it

**"Can I screen for specific sectors?"**
- Filtering capability exists in script (filter the candidate list by the `sector` field from `yfinance` before scoring)
- Suggest re-running with sector filtering

**"What if I want higher/lower yield threshold?"**
- Script parameters are adjustable
- Trade-offs between yield and growth
- Recommend re-screening with new parameters

**"How often should I re-run this screen?"**
- Quarterly recommended (aligns with earnings cycles)
- Semi-annually sufficient for long-term holders
- Market conditions may warrant more frequent checks

**"How many stocks should I buy?"**
- Diversification guidance: minimum 10-15 for dividend portfolio
- Sector balance considerations
- Position sizing based on risk tolerance

## Resources

### scripts/screen_dividend_stocks.py

Comprehensive screening script that:
- Fetches data from Yahoo Finance via `yfinance` (no API key)
- Implements multi-phase filtering logic
- Calculates growth rates (CAGR) over 3-year periods
- Evaluates dividend sustainability via payout ratios and FCF coverage
- Assesses financial health (debt-to-equity, current ratio)
- Computes quality scores (ROE, profit margins)
- Ranks stocks by composite scoring system
- Outputs structured JSON results

**Dependencies:** `yfinance`, `pandas` (install via `pip install yfinance pandas`)

**Rate limiting:** Built-in delays to respect Yahoo Finance rate limits; pause and retry on 429 responses.

**Error handling:** Graceful degradation for missing data, rate limit retries, API errors

**Status:** Still written for the FMP API — must be rewritten to `yfinance` before use (see Step 2 note).

### references/screening_methodology.md

Comprehensive documentation of screening approach:

**Phase 1: Initial Quantitative Filters**
- Dividend yield >= 3.5% rationale and calculation
- P/E ratio <= 20 threshold justification
- P/B ratio <= 2 valuation logic

**Phase 2: Growth Quality Filters**
- Dividend growth (3-year CAGR >= 5%)
- Revenue positive trend analysis
- EPS positive trend analysis

**Phase 3: Quality & Sustainability Analysis**
- Dividend sustainability metrics (payout ratios, FCF coverage)
- Financial health indicators (D/E, current ratio)
- Quality scoring methodology (ROE, profit margins)

**Composite Scoring System (0-100 points)**
- Score component breakdown and weighting
- Interpretation guidelines

**Investment Philosophy**
- Why this approach works
- What this strategy avoids (dividend traps, value traps)
- Ideal candidate profile

**Usage Notes & Limitations**
- Best practices for portfolio construction
- When to sell criteria
- Historical context for threshold selection

### references/fmp_api_guide.md — OBSOLETE, DO NOT USE

This file documents the Financial Modeling Prep API, which is no longer used under the Yahoo Finance-only rule. It is kept in the folder for historical reference only. Do not follow its setup instructions and do not obtain or use an FMP API key.

## Advanced Usage

### Customizing Screening Criteria

Modify thresholds in `scripts/screen_dividend_stocks.py`:

**Initial screening parameters:**
```python
candidates = screen_stocks(
    dividend_yield_min=3.5,  # Adjust yield threshold
    pe_max=20,               # Adjust P/E threshold
    pb_max=2,                # Adjust P/B threshold
    market_cap_min=2_000_000_000  # Minimum $2B market cap
)
```

**Dividend CAGR threshold:**
```python
if not div_cagr or div_cagr < 5.0:  # Adjust growth threshold
```

### Sector-Specific Screening

Add sector filtering after initial screening:

```python
# Filter for specific sectors
target_sectors = ['Consumer Defensive', 'Utilities', 'Healthcare']
candidates = [s for s in candidates if s.get('sector') in target_sectors]
```

### Excluding REITs and Financials

REITs and financial stocks have different dividend characteristics (higher payouts, different metrics):

```python
# Exclude REITs and Financials
exclude_sectors = ['Real Estate', 'Financial Services']
candidates = [s for s in candidates if s.get('sector') not in exclude_sectors]
```

### Exporting to CSV

Convert JSON results to CSV for Excel analysis:

```python
import json
import csv

with open('dividend_screener_results.json', 'r') as f:
    data = json.load(f)

stocks = data['stocks']

with open('screening_results.csv', 'w', newline='') as csvfile:
    if stocks:
        fieldnames = stocks[0].keys()
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(stocks)
```

## Troubleshooting

### "ERROR: yfinance not found / No module named yfinance"
**Solution:** Install yfinance
```bash
pip install yfinance pandas
```

### "ERROR: No data for ticker / ticker not found"
**Solution:** Verify the symbol exists and is a US stock or ETF
```bash
yf search "company name"
```

### "WARNING: Rate limit exceeded (429)"
**Solution:** Yahoo Finance rate-limits heavy runs. The script retries with delays. If persistent:
- Wait a few minutes and re-run
- Reduce the size of the candidate universe
- Increase the delay between ticker fetches

### "No stocks found matching all criteria"
**Solution:** Criteria may be too restrictive
- Relax P/E threshold (increase from 20)
- Lower dividend yield requirement (decrease from 3.5%)
- Reduce dividend growth requirement (decrease from 5%)
- Check market conditions (bear markets may have fewer qualifiers)

### Script runs slowly
**Expected behavior:** Yahoo Finance fetches are per-ticker with polite delays
- 100 tickers analyzed = several minutes
- First 20-30 qualifying stocks usually found within the first 50-70 analyzed
- Narrow the candidate universe first (e.g. dividend aristocrats) for a faster run

## Known Limitations (Yahoo-only)

1. **No server-side screener:** Yahoo Finance offers no bulk screener endpoint with dividend-yield / P/E / P/B filters. Screening must iterate over a candidate universe ticker by ticker, so results only cover the chosen universe — a qualifying stock outside the universe will not be found. State the universe used in every report.
2. **Missing fields:** Where Yahoo Finance has no value for a field (e.g. P/B or payout ratio missing for a ticker), skip that check for the ticker and note it — do not substitute a value from another provider.
3. **Rate limits:** Yahoo Finance may rate-limit heavy runs; keep polite delays and retry rather than increasing request speed.

## Performance & Cost

- **Yahoo Finance via `yfinance`:** free, no API key, no subscription, no daily call budget to manage.
- **Cost:** $0. No paid data provider is used.

## Version History

- **v1.2** (December 2026): Rewritten for Yahoo Finance only — removed FMP API and FinViz Elite integration, API keys, and paid-tier requirements. Screening now iterates a candidate universe via `yfinance`.
- **v1.1** (November 2025): Added FINVIZ Elite integration for two-stage screening (superseded)
- **v1.0** (November 2025): Initial release with comprehensive multi-phase screening
