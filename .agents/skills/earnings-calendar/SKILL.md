---
name: earnings-calendar
description: This skill retrieves upcoming earnings announcements for US stocks using Yahoo Finance (yfinance, no API key). Use this when the user requests earnings calendar data, wants to know which companies are reporting earnings in the upcoming week, or needs a weekly earnings review. The skill focuses on mid-cap and above companies (over $2B market cap) that have significant market impact, organizing the data by date and timing in a clean markdown table format. Yahoo Finance has no global earnings-calendar endpoint, so dates are collected per ticker from a user-supplied universe or watchlist.
---


# Earnings Calendar

## Overview

This skill retrieves upcoming earnings announcements for US stocks using Yahoo Finance via `yfinance` (no API key required). It focuses on companies with significant market capitalization (mid-cap and above, over $2B) that are likely to impact market movements. The skill generates organized markdown reports showing which companies are reporting earnings over the next week, grouped by date and timing (before market open, after market close, or time not announced).

**Key Features**:
- Uses Yahoo Finance (`yfinance`) for earnings dates — no API key, no sign-up
- Filters by market cap (>$2B) to focus on market-moving companies
- Organized by date, timing, and market cap
- Limitation (Yahoo-only): Yahoo Finance has no global earnings-calendar endpoint, so dates are collected per ticker from a user-supplied universe or watchlist (e.g. S&P 500 list); consensus EPS/revenue estimates and BMO/AMC timing are not reliably available via Yahoo Finance and are omitted when missing (see Step 4)

## Prerequisites

### Yahoo Finance Access (No API Key)

This skill uses Yahoo Finance via `yfinance` — no API key, no sign-up, no paid tier. Verify access with one ticker fetch:

```bash
python3 -c "import yfinance as yf; print(yf.Ticker('AAPL').calendar)"
```

Do not ask the user for an FMP API key. Yahoo Finance is the only data provider for this project.

## Core Workflow

### Step 1: Get Current Date and Calculate Target Week

**CRITICAL**: Always start by obtaining the accurate current date.

Retrieve the current date and time:
- Use system date/time to get today's date
- Note: "Today's date" is provided in the environment (<env> tag)
- Calculate the target week: Next 7 days from current date

**Date Range Calculation**:
```
Current Date: [e.g., November 2, 2025]
Target Week Start: [Current Date + 1 day, e.g., November 3, 2025]
Target Week End: [Current Date + 7 days, e.g., November 9, 2025]
```

**Why This Matters**:
- Earnings calendars are time-sensitive
- "Next week" must be calculated from the actual current date
- Provides accurate date range for API request

**Format dates in YYYY-MM-DD** for API compatibility.

### Step 2: Load Yahoo Finance Field Guide

Before retrieving data, load the Yahoo Finance field guide:

```
Read: references/yahoo_finance_guide.md
```

> **Migration note:** `references/fmp_api_guide.md` still documents the FMP API and must be rewritten as `references/yahoo_finance_guide.md` (or removed) before use under the Yahoo-only rule.

The guide contains:
- `yfinance` calls for earnings dates (`Ticker.calendar`, `earnings_dates`)
- Market cap filtering strategy (via `Ticker.info`)
- Earnings timing conventions (BMO, AMC, TAS) — note Yahoo rarely provides timing, so most entries are TAS unless confirmed elsewhere
- Response format and field descriptions
- Error handling strategies
- Best practices and optimization tips

### Step 3: Confirm Yahoo Finance Access (No API Key)

No API key is needed and no key detection is performed. Yahoo Finance via `yfinance` requires no sign-up. Verify access with the one-ticker check in Prerequisites, then proceed to Step 4. Do not ask the user for an FMP API key. If Yahoo Finance is unreachable, use the manual-entry fallback (Step 8).

### Step 4: Retrieve Earnings Data via Yahoo Finance

Use the Python script to fetch earnings dates from Yahoo Finance via `yfinance` (no API key).

**Script Location**:
```
scripts/fetch_earnings_yahoo.py
```

> **Migration note:** `scripts/fetch_earnings_fmp.py` still calls the FMP API and must be migrated to `yfinance` (per-ticker `Ticker.calendar` / `earnings_dates` over a user-supplied universe or watchlist) before use under the Yahoo-only rule.

**Execution**:

```bash
python scripts/fetch_earnings_yahoo.py 2025-11-03 2025-11-09 --universe tickers.txt
```

(`tickers.txt`: one ticker per line — the user's watchlist or an index list such as the S&P 500. Yahoo Finance has no global earnings-calendar endpoint, so dates are collected per ticker.)

**Script Workflow** (automatic):
1. Validates date parameters and the ticker universe file
2. For each ticker, calls Yahoo Finance `Ticker.calendar` / `earnings_dates` for the date range
3. Fetches company profiles via `Ticker.info` (market cap, sector, industry)
4. Filters companies with market cap >$2B
5. Normalizes timing (BMO/AMC/TAS; Yahoo rarely provides timing, so most entries are TAS)
6. Sorts by date → timing → market cap (descending)
7. Outputs JSON to stdout

**Expected Output Format** (JSON):
```json
[
  {
    "symbol": "AAPL",
    "companyName": "Apple Inc.",
    "date": "2025-11-04",
    "timing": "TAS",
    "marketCap": 3000000000000,
    "marketCapFormatted": "$3.0T",
    "sector": "Technology",
    "industry": "Consumer Electronics",
    "epsEstimated": null,
    "revenueEstimated": null,
    "fiscalDateEnding": "2025-09-30",
    "exchange": "NASDAQ"
  },
  ...
]
```

Limitation (Yahoo-only): consensus EPS/revenue estimates are not reliably available via Yahoo Finance, so `epsEstimated` / `revenueEstimated` are usually `null` — report them only when Yahoo returns them, and never invent an estimate.

**Save to file** (recommended for use with report generator):
```bash
python scripts/fetch_earnings_yahoo.py 2025-11-03 2025-11-09 --universe tickers.txt > earnings_data.json
```

Or capture to variable:
```bash
earnings_data=$(python scripts/fetch_earnings_yahoo.py 2025-11-03 2025-11-09 --universe tickers.txt)
```

**Error Handling**:

If script returns errors:
- **Empty result for a ticker**: Yahoo has no earnings date for that ticker yet → keep it out of the report, do not guess a date
- **429 Rate Limit**: yfinance rate-limited by too many tickers at once → wait a few minutes, fetch sequentially, reuse cached results
- **Empty Result**: No earnings in date range → Expand date range or note in report
- **Connection Error**: Network issue → Retry or use cached data if available

### Step 5: Process and Organize Data

Once earnings data is retrieved (JSON format), process and organize it:

#### 5.1 Parse JSON Data

Load JSON data from script output:
```python
import json
earnings_data = json.loads(earnings_json_string)
```

Or if saved to file:
```python
with open('earnings_data.json', 'r') as f:
    earnings_data = json.load(f)
```

#### 5.2 Verify Data Structure

Confirm data includes required fields:
- ✓ symbol
- ✓ companyName
- ✓ date
- ✓ timing (BMO/AMC/TAS)
- ✓ marketCap
- ✓ sector

#### 5.3 Group by Date

Group all earnings announcements by date:
- Sunday, [Full Date] (if applicable)
- Monday, [Full Date]
- Tuesday, [Full Date]
- Wednesday, [Full Date]
- Thursday, [Full Date]
- Friday, [Full Date]
- Saturday, [Full Date] (if applicable)

#### 5.4 Sub-Group by Timing

Within each date, create three sub-sections:
1. **Before Market Open (BMO)**
2. **After Market Close (AMC)**
3. **Time Not Announced (TAS)**

Data is already sorted by timing from the script, so maintain this order.

#### 5.5 Within Each Timing Group

Companies are already sorted by market cap descending (script output):
- Mega-cap (>$200B) first
- Large-cap ($10B-$200B) second
- Mid-cap ($2B-$10B) third

This prioritization ensures the most market-moving companies are listed first.

#### 5.6 Calculate Summary Statistics

Compute:
- **Total Companies**: Count of all companies in dataset
- **Mega/Large Cap Count**: Count where marketCap >= $10B
- **Mid Cap Count**: Count where marketCap between $2B and $10B
- **Peak Day**: Day of week with most earnings announcements
- **Sector Distribution**: Count by sector (Technology, Healthcare, Financial, etc.)
- **Highest Market Cap Companies**: Top 5 companies by market cap

### Step 6: Generate Markdown Report

Use the report generation script to create a formatted markdown report from the JSON data.

**Script Location**:
```
scripts/generate_report.py
```

**Execution**:

**Option A: Output to stdout**:
```bash
python scripts/generate_report.py earnings_data.json
```

**Option B: Save to file**:
```bash
python scripts/generate_report.py earnings_data.json earnings_calendar_2025-11-02.md
```

**What the script does**:
1. Loads earnings data from JSON file
2. Groups by date and timing (BMO/AMC/TAS)
3. Sorts by market cap within each group
4. Calculates summary statistics
5. Generates formatted markdown report
6. Outputs to stdout or saves to file

The script automatically handles all formatting including:
- Proper markdown table structure
- Date grouping and day names
- Market cap sorting
- EPS and revenue formatting
- Summary statistics calculation

**Report Structure**:

```markdown
# Upcoming Earnings Calendar - Week of [START_DATE] to [END_DATE]

**Report Generated**: [Current Date]
**Data Source**: Yahoo Finance via yfinance (Mid-cap and above, >$2B market cap; per-ticker dates from the user's universe)
**Coverage Period**: Next 7 days
**Total Companies**: [COUNT]

---

## Executive Summary

- **Total Companies Reporting**: [TOTAL_COUNT]
- **Mega/Large Cap (>$10B)**: [LARGE_CAP_COUNT]
- **Mid Cap ($2B-$10B)**: [MID_CAP_COUNT]
- **Peak Day**: [DAY_WITH_MOST_EARNINGS]

---

## [Day Name], [Full Date]

### Before Market Open (BMO)

| Ticker | Company | Market Cap | Sector | EPS Est. | Revenue Est. |
|--------|---------|------------|--------|----------|--------------|
| [TICKER] | [COMPANY] | [MCAP] | [SECTOR] | [EPS] | [REV] |

### After Market Close (AMC)

| Ticker | Company | Market Cap | Sector | EPS Est. | Revenue Est. |
|--------|---------|------------|--------|----------|--------------|
| [TICKER] | [COMPANY] | [MCAP] | [SECTOR] | [EPS] | [REV] |

### Time Not Announced (TAS)

| Ticker | Company | Market Cap | Sector | EPS Est. | Revenue Est. |
|--------|---------|------------|--------|----------|--------------|
| [TICKER] | [COMPANY] | [MCAP] | [SECTOR] | [EPS] | [REV] |

---

[Repeat for each day of week]

---

## Key Observations

### Highest Market Cap Companies This Week
1. [COMPANY] ([TICKER]) - [MCAP] - [DATE] [TIME]
2. [COMPANY] ([TICKER]) - [MCAP] - [DATE] [TIME]
3. [COMPANY] ([TICKER]) - [MCAP] - [DATE] [TIME]

### Sector Distribution
- **Technology**: [COUNT] companies
- **Healthcare**: [COUNT] companies
- **Financial**: [COUNT] companies
- **Consumer**: [COUNT] companies
- **Other**: [COUNT] companies

### Trading Considerations
- **Days with Heavy Volume**: [DATES with multiple large-cap earnings]
- **Pre-Market Focus**: [BMO companies that may move markets]
- **After-Hours Focus**: [AMC companies that may move markets]

---

## Timing Reference

- **BMO (Before Market Open)**: Announcements typically around 6:00-8:00 AM ET before market opens at 9:30 AM ET
- **AMC (After Market Close)**: Announcements typically around 4:00-5:00 PM ET after market closes at 4:00 PM ET
- **TAS (Time Not Announced)**: Specific time not yet disclosed - monitor company investor relations

---

## Data Notes

- **Market Cap Categories**:
  - Mega Cap: >$200B
  - Large Cap: $10B-$200B
  - Mid Cap: $2B-$10B

- **Filter Criteria**: This report includes companies with market cap $2B and above (mid-cap+) with earnings scheduled for the next week.

- **Data Source**: Yahoo Finance via yfinance (no API key)

- **Data Freshness**: Earnings dates and times can change. Verify critical dates through company investor relations websites for the most current information.

- **EPS and Revenue Estimates**: Limitation (Yahoo-only) — consensus EPS/revenue estimates are not reliably available via Yahoo Finance and are usually omitted. Actual results will be reported on earnings date.

---

## Additional Resources

- **FMP API Documentation**: https://site.financialmodelingprep.com/developer/docs
- **Seeking Alpha Calendar**: https://seekingalpha.com/earnings/earnings-calendar
- **Yahoo Finance Calendar**: https://finance.yahoo.com/calendar/earnings

---

*Report generated using Yahoo Finance (yfinance) with mid-cap+ filter (>$2B market cap). Data current as of report generation time. Always verify earnings dates through official company sources.*
```

**Formatting Best Practices**:
- Use markdown tables for clean presentation
- Bold important company names (mega-cap) if desired
- Include market cap in human-readable format ($3.0T, $150B, $5.2B) - already formatted by script
- Group logically by date then timing
- Include summary section at top for quick overview
- Add EPS and revenue estimates if available

### Step 7: Quality Assurance

Before finalizing the report, verify:

**Data Quality Checks**:
1. ✓ All dates fall within the target week (next 7 days)
2. ✓ Market cap values are present for all companies
3. ✓ Each company has timing specified (BMO/AMC/TAS)
4. ✓ Companies are sorted by market cap within each section
5. ✓ Summary statistics are accurate
6. ✓ Report generation date is clearly stated
7. ✓ EPS and revenue estimates included where available

**Completeness Checks**:
1. ✓ All days of the target week are included (even if no earnings)
2. ✓ Major known companies are not missing (verify against external sources if needed)
3. ✓ Sector information is included where available
4. ✓ Timing reference section is present
5. ✓ Data sources are credited (Yahoo Finance)

**Format Checks**:
1. ✓ Markdown tables are properly formatted
2. ✓ Dates are consistently formatted
3. ✓ Market caps use consistent units (B for billions, T for trillions)
4. ✓ All sections follow template structure
5. ✓ No placeholder text ([PLACEHOLDER]) remains
6. ✓ EPS and revenue estimates properly formatted

### Step 8: Save and Deliver Report

Save the generated report with an appropriate filename:

**Filename Convention**:
```
earnings_calendar_[YYYY-MM-DD].md
```

Example: `earnings_calendar_2025-11-02.md`

The filename date represents the report generation date, not the earnings week.

**Delivery**:
- Save the markdown file to the working directory
- Inform the user that the report has been generated
- Provide a brief summary of key findings (e.g., "45 companies reporting next week, with Apple and Microsoft on Monday")

**Example Summary**:
```
✓ Earnings calendar report generated: earnings_calendar_2025-11-02.md

Summary for week of November 3-9, 2025:
- 45 companies reporting earnings
- 28 large/mega-cap, 17 mid-cap
- Peak day: Thursday (15 companies)
- Notable: Apple (Mon AMC), Microsoft (Tue AMC), Tesla (Wed AMC)

Top 5 by market cap:
1. Apple - $3.0T (Mon AMC)
2. Microsoft - $2.8T (Tue AMC)
3. Alphabet - $1.8T (Thu AMC)
4. Amazon - $1.6T (Fri AMC)
5. Tesla - $800B (Wed AMC)
```

## Fallback Mode (Step 8 Alternative): Manual Data Entry

If API access is unavailable or user chooses to skip API:

**Provide Instructions for Manual Entry**:

```
Since Yahoo Finance data is not available, you can manually gather earnings data:

1. Visit Finviz: https://finviz.com/screener.ashx?v=111&f=cap_midover%2Cearningsdate_nextweek
2. Or Yahoo Finance: https://finance.yahoo.com/calendar/earnings
3. Note down companies reporting next week

Please provide the following information for each company:
- Ticker symbol
- Company name
- Earnings date
- Timing (BMO/AMC/TAS)
- Market cap (approximate)
- Sector

I will format this into the standard earnings calendar report.
```

**Process Manual Input**:
1. Parse user-provided earnings data
2. Organize by date, timing, and market cap
3. Generate report using same template
4. Note in report: "Data Source: Manual Entry"

## Use Cases and Examples

### Use Case 1: Weekly Review (Primary Use Case)

**User Request**: "Get next week's earnings calendar"

**Workflow**:
1. Get current date (e.g., November 2, 2025)
2. Calculate target week (November 3-9, 2025)
3. Load Yahoo Finance field guide
4. Confirm Yahoo Finance access (no API key needed)
5. Fetch earnings data:
   ```bash
   python scripts/fetch_earnings_yahoo.py 2025-11-03 2025-11-09 --universe tickers.txt > earnings_data.json
   ```
6. Generate markdown report:
   ```bash
   python scripts/generate_report.py earnings_data.json earnings_calendar_2025-11-02.md
   ```
7. Notify user with summary

**Complete One-Liner**:
```bash
python scripts/fetch_earnings_yahoo.py 2025-11-03 2025-11-09 --universe tickers.txt > earnings_data.json && \
python scripts/generate_report.py earnings_data.json earnings_calendar_2025-11-02.md
```

### Use Case 2: Focused on Specific Day

**User Request**: "What earnings are coming out Monday?"

**Workflow**:
1. Get current date and identify next Monday (e.g., November 4, 2025)
2. Fetch full week data (same as Use Case 1)
3. Generate full report but highlight Monday section
4. Provide verbal summary of Monday's earnings with emphasis

### Use Case 3: Mega-Cap Focus

**User Request**: "Show me earnings for companies over $100B market cap next week"

**Workflow**:
1. Fetch full earnings data (script already filters >$2B)
2. Process and organize as normal
3. When generating report, add a "Mega-Cap Focus" section at top
4. Filter tables to show only companies >$100B
5. Note: Still include full data in appendix for reference

### Use Case 4: Sector-Specific

**User Request**: "What tech companies have earnings next week?"

**Workflow**:
1. Fetch full earnings data
2. Process and organize as normal
3. Filter results by sector = "Technology"
4. Generate report with focus on technology sector
5. Note: Template structure remains the same; content is filtered

## Troubleshooting

### Problem: yfinance returns no earnings data

**Solutions**:
- Verify the ticker is correct and the company has announced an earnings date (some announce only 1-2 days before)
- Check that `yfinance` is up to date: `pip install -U yfinance`
- Try a single-ticker check: `python3 -c "import yfinance as yf; print(yf.Ticker('AAPL').calendar)"`
- Never "fix" this by switching to a paid data API — Yahoo Finance is the only data provider for this project

### Problem: Script returns empty results

**Solutions**:
- Verify date range is in future (not past dates)
- Check date format is YYYY-MM-DD
- Try wider date range (e.g., 14 days instead of 7)
- Verify companies actually have announced earnings dates for that week

### Problem: Missing major companies

**Solutions**:
- Company may not have announced earnings date yet
- Some companies announce dates very late (1-2 days before)
- Cross-reference with company investor relations website
- Market cap may have dropped below $2B threshold

### Problem: Rate limit hit (429 error)

**Solutions**:
- yfinance has no daily quota, but Yahoo rate-limits aggressive bursts
- Each weekly report fetches one `calendar`/`earnings_dates` call per ticker in the universe
- Wait a few minutes and re-run; reuse cached results
- Fetch tickers sequentially with a short pause between them
- Do not upgrade to a paid data API to work around this

### Problem: Script execution error

**Solutions**:
- Verify Python 3 is installed: `python3 --version`
- Install yfinance: `pip install yfinance`
- Check script has execute permissions: `chmod +x fetch_earnings_yahoo.py`
- Run with python3 explicitly: `python3 fetch_earnings_yahoo.py ...`

## Best Practices

### Do's
✓ Always get current date first before any data retrieval
✓ Use Yahoo Finance (yfinance) as the only source — no API key needed
✓ Sort by market cap to prioritize high-impact companies
✓ Group by date then timing for logical organization
✓ Include summary statistics for quick overview
✓ Credit data sources in report footer
✓ Use clean markdown tables for readability
✓ Provide timing reference section for clarity
✓ Note data freshness and potential for changes
✓ Include EPS and revenue estimates when available

### Don'ts
✗ Don't assume "next week" without calculating from current date
✗ Don't omit timing information (BMO/AMC/TAS)
✗ Don't mix date formats within report (stay consistent)
✗ Don't include micro/small-cap unless specifically requested
✗ Don't forget to sort by market cap within sections
✗ Don't include earnings from current week or past dates
✗ Don't generate report without quality assurance checks
✗ Don't invent EPS/revenue estimates or BMO/AMC timing Yahoo Finance did not provide

## Security Notes

### No API Keys

This skill uses Yahoo Finance via `yfinance`, which needs no API key at all.

**Important Reminders**:
1. ✓ No keys to create, rotate, or store
2. ✗ Never commit credentials of any kind to Git repositories
3. ✗ Never paste a third-party API key into a conversation to "fix" a data gap — Yahoo Finance is the only data provider for this project

## Resources

**Yahoo Finance**:
- yfinance documentation: https://github.com/ranaroussi/yfinance
- Yahoo Finance earnings calendar (verification): https://finance.yahoo.com/calendar/earnings

**Supplementary Sources** (for verification):
- Seeking Alpha: https://seekingalpha.com/earnings/earnings-calendar
- MarketWatch: https://www.marketwatch.com/tools/earnings-calendar

**Skill Resources**:
- Yahoo Finance Guide: `references/yahoo_finance_guide.md` (replaces the former `references/fmp_api_guide.md`, which still documents FMP and must be rewritten or removed)
- Python Script: `scripts/fetch_earnings_yahoo.py` (replaces the former `scripts/fetch_earnings_fmp.py`, which still calls FMP and must be migrated to `yfinance`)
- Report Template: `assets/earnings_report_template.md`

---

## Summary

This skill provides a reliable approach to generating weekly earnings calendars for US stocks. By using Yahoo Finance (`yfinance`, no API key), it ensures structured data with no paid dependency. The fallback mode ensures functionality even without Yahoo access.

**Key Workflow**: Date Calculation → Yahoo Finance Data Retrieval → Processing → Report Generation → QA → Delivery

**Output**: Clean, organized markdown report with earnings grouped by date/timing/market cap, including summary statistics and trading considerations.
