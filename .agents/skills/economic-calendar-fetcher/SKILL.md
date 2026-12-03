---
name: economic-calendar-fetcher
description: "Fetch upcoming economic events and data releases using Yahoo Finance (yfinance, no API key) for Treasury yields plus the official public release calendars (Federal Reserve, BLS, BEA) for scheduled dates. Retrieve scheduled central bank decisions, employment reports, inflation data, GDP releases, and other market-moving economic indicators for specified date ranges (default: next 7 days). The assistant filters, assesses impact, and generates the Markdown report."
---

# Economic Calendar Fetcher

## Overview

Retrieve upcoming economic events and data releases from Yahoo Finance plus the official public release calendars. This skill fetches scheduled economic indicators including central bank monetary policy decisions, employment reports, inflation data (CPI/PPI), GDP releases, retail sales, manufacturing data, and other market-moving events that impact financial markets.

Yahoo Finance has no economic-event calendar, so the workflow is: Treasury yields and market context from Yahoo Finance via `yfinance` (no API key), and scheduled release dates from the official public calendars — Federal Reserve (FOMC meetings), BLS (CPI, employment), BEA (GDP) — via the agent's web search in your harness. The assistant then filters events, assesses market impact, and generates a chronological Markdown report for each scheduled event. No files are generated automatically. Do not use FMP or any other paid data API.

**Key Capabilities:**
- Fetch economic events for specified date ranges (max 90 days, practical cap)
- No API key required anywhere in this workflow
- Filter by impact level, country, or event type (filtering performed by the assistant)
- Present filtered results as structured Markdown reports with impact analysis (assistant-generated, not script-generated)
- Default to next 7 days for quick market outlook

**Data Sources:**
- Yahoo Finance via `yfinance`: Treasury yields (`^IRX`, `^FVX`, `^TNX`, `^TYX`) for market context — no key required
- Official public release calendars (no key, no paid API): Federal Reserve FOMC calendar, BLS release schedule (CPI, employment), BEA release schedule (GDP)
- Covers major economies: US, EU, UK, Japan, China, Canada, Australia (US events have the fullest official-calendar coverage; for non-US events use the relevant official statistical office pages)
- Event types: Central bank decisions, employment, inflation, GDP, trade, housing, surveys
- Limitation (Yahoo-only): historical macro series (CPI, unemployment rate, GDP levels) and consensus estimates are not available via Yahoo Finance — report the official published values from BLS/BEA/Fed pages instead of inventing them.

## When to Use This Skill

Use this skill when the user requests:

1. **Economic Calendar Queries:**
   - "What economic events are coming up this week?"
   - "Show me the economic calendar for the next two weeks"
   - "When is the next FOMC meeting?"
   - "What major economic data is being released next month?"

2. **Market Event Planning:**
   - "What should I watch for in the markets this week?"
   - "Are there any high-impact economic releases coming?"
   - "When is the next jobs report / CPI release / GDP report?"

3. **Specific Date Range Requests:**
   - "Get economic events from January 1 to January 31"
   - "What's on the economic calendar for Q1 2025?"

4. **Country-Specific Queries:**
   - "Show me US economic data releases next week"
   - "What ECB events are scheduled?"
   - "When is Japan releasing their inflation data?"

**DO NOT use this skill for:**
- Past economic events (use market-news-analyst for historical analysis)
- Corporate earnings calendars (this skill excludes earnings)
- Real-time market data or live quotes
- Technical analysis or chart interpretation

## Prerequisites

- **Data provider (Yahoo Finance only):** Yahoo Finance via `yfinance` (no API key) for Treasury yields (`^IRX`, `^FVX`, `^TNX`, `^TYX`) and market context. FMP (`FMP_API_KEY`) is **prohibited** in MyStockApp — do not instruct the user to sign up for or pass an FMP key, and do not use FRED series as a substitute data provider in this skill.
- **Forward event dates**: from the official public release calendars — Federal Reserve (FOMC), BLS (CPI, employment), BEA (GDP) — via the agent's web search in your harness. No key, no paid API.
- Limitation (Yahoo-only): historical macro series (CPI, unemployment rate, GDP levels) and consensus estimates are not available via Yahoo Finance — report official published values from BLS/BEA/Fed pages instead of inventing them.
- **Python 3.10+**: Required only if a local helper script is used; `yfinance` is the only data library.

## Workflow

Follow these steps to fetch and analyze the economic calendar in MyStockApp:

### Step 1: Fetch Market Context via Yahoo Finance (No Key)

Fetch Treasury yields from Yahoo Finance via `yfinance` (no API key):

```python
import yfinance as yf
for symbol in ["^IRX", "^FVX", "^TNX", "^TYX"]:
    print(symbol, yf.Ticker(symbol).history(period="5d")["Close"].iloc[-1])
```

For forward release schedules, check the official release calendars (BLS, BEA, Federal Reserve FOMC) via the agent's web search in your harness. Note: do NOT instruct the user to sign up for or pass `FMP_API_KEY` inside MyStockApp (violates the Yahoo-only rule).

### Step 2: Determine Date Range

**Set appropriate date range based on user request:**

**Default (no specific dates):** Today + 7 days
**User specifies period:** Use exact dates (validate format: YYYY-MM-DD)
**Maximum range:** 90 days (practical cap — official calendars get sparse and speculative further out)

**Examples:**
- "Next week" → Today to +7 days
- "Next two weeks" → Today to +14 days
- "January 2025" → 2025-01-01 to 2025-01-31
- "Q1 2025" → 2025-01-01 to 2025-03-31

**Validate date range:**
- Ensure start date ≤ end date
- Ensure range ≤ 90 days
- Warn if querying past dates

### Step 3: Assemble the Event List (Yahoo Finance + Official Calendars)

There is no API fetch script in this workflow — Yahoo Finance has no economic-event calendar, and the former `scripts/get_economic_calendar.py` required an FMP key, so it must not be used (see Resources). Assemble the event list in two parts:

**3a. Market context from Yahoo Finance** — Treasury yields via `yfinance` (Step 1). No key required.

**3b. Scheduled dates from official public calendars** — use the agent's web search in your harness against the official sources for the requested date range:

- **Federal Reserve**: FOMC meeting calendar and scheduled speeches (federalreserve.gov)
- **BLS**: release schedule for CPI and the Employment Situation / Non-Farm Payrolls (bls.gov)
- **BEA**: release schedule for GDP and related releases (bea.gov)
- **Other major economies**: the relevant official statistical office / central bank calendar pages

For each event record: date, time (UTC), country, event name, previous value (only if officially published), estimate (only if officially published — otherwise `null`, never invented), and the source URL.

**Handle errors and empty results:**
- Official calendar page unreachable → Try the agency's main release-schedule page, then say which dates could not be verified
- yfinance rate-limited (429) → Wait a few minutes and re-run the Treasury-yield fetch; reuse cached values
- Network errors → Check your connection and re-run
- Invalid date format → Provide correct format example (YYYY-MM-DD)
- **Empty list for a plausible current/future range:** Do not assume "no events" — re-verify the date range against the official calendars before reporting zero events

### Step 4: Parse and Filter Events

**Process the assembled event list from Step 3:**

1. **Parse event data:** Extract all events from API response
2. **Apply user filters if specified:**
   - Impact level: "High", "Medium", "Low"
   - Country: "US", "EU", "JP", "CN", etc.
   - Event type: FOMC, CPI, Employment, GDP, etc.
   - Currency: USD, EUR, JPY, etc.

**Filter examples:**
- "Show only high-impact events" → Filter impact == "High"
- "US events only" → Filter country == "US"
- "Central bank decisions" → Search event name for "Rate", "Policy", "FOMC", "ECB", "BOJ"

**Event data structure:**
```json
{
  "date": "2025-01-15 14:30:00",
  "country": "US",
  "event": "Consumer Price Index (CPI) YoY",
  "currency": "USD",
  "previous": 2.6,
  "estimate": 2.7,
  "actual": null,
  "change": null,
  "impact": "High",
  "changePercentage": null
}
```

### Step 5: Assess Market Impact

**Evaluate the market significance of each event:**

**Impact Level Classification (assigned by the assistant from event type — no provider supplies it):**
- **High Impact:** Major market-moving events
  - FOMC rate decisions, ECB/BOJ policy meetings
  - Non-Farm Payrolls (NFP), CPI, GDP
  - Market typically shows 0.5-2%+ intraday volatility

- **Medium Impact:** Significant but less volatile
  - Retail Sales, Industrial Production
  - PMI surveys, Consumer Confidence
  - Housing data, Durable Goods Orders

- **Low Impact:** Minor indicators
  - Weekly jobless claims (unless extreme)
  - Regional manufacturing surveys
  - Minor auction results

**Additional Context Factors:**

1. **Current Market Sensitivity:**
   - High inflation environment → CPI/PPI elevated importance
   - Recession fears → Employment data more critical
   - Rate cut speculation → Central bank meetings crucial

2. **Surprise Potential:**
   - Compare estimate vs. previous reading
   - Large expected changes = higher attention
   - Consensus uncertainty = higher impact potential

3. **Event Clustering:**
   - Multiple related events same day = amplified impact
   - Example: CPI + Retail Sales + Fed speech = Very High impact day

4. **Forward Significance:**
   - Does this event influence upcoming central bank decisions?
   - Is this a preliminary or final reading?
   - Will this data be revised?

### Step 6: Generate Output Report

> **Responsibility:** The assistant assembles the event list (Step 3) and writes this report. No Markdown files are generated automatically; results are displayed in chat and can be saved to `reports/` on request.

**Create structured markdown report with the following sections:**

**Report Header:**
```markdown
# Economic Calendar
**Period:** [Start Date] to [End Date]
**Report Generated:** [Timestamp]
**Total Events:** [Count]
**High Impact Events:** [Count]
```

**Event Listing (Chronological):**

For each event, provide:

```markdown
## [Date] - [Day of Week]

### [Event Name] ([Impact Level])
- **Country:** [Country Code] ([Currency])
- **Time:** [HH:MM UTC]
- **Previous:** [Value]
- **Estimate:** [Consensus Forecast]
- **Impact Assessment:** [Your analysis]

**Market Implications:**
[2-3 sentences on why this matters, what markets watch for, typical reaction patterns]

---
```

**Example Event Entry:**

```markdown
## 2025-01-15 - Wednesday

### Consumer Price Index (CPI) YoY (High Impact)
- **Country:** US (USD)
- **Time:** 14:30 UTC (8:30 AM ET)
- **Previous:** 2.6%
- **Estimate:** 2.7%
- **Impact Assessment:** Very High - Core inflation metric for Fed policy decisions

**Market Implications:**
CPI reading above estimate (>2.7%) likely strengthens hawkish Fed expectations, potentially pressuring equities and supporting USD. Reading at or below 2.7% could reinforce disinflation narrative and support risk assets. Options market pricing 1.2% S&P 500 move on release day.

---
```

**Summary Section:**

Add analytical summary at the end:

```markdown
## Key Takeaways

**Highest Impact Days:**
- [Date]: [Events] - [Combined impact rationale]
- [Date]: [Events] - [Combined impact rationale]

**Central Bank Activity:**
- [Summary of any scheduled Fed/ECB/BOJ meetings or speeches]

**Major Data Releases:**
- Employment: [NFP, Unemployment Rate dates]
- Inflation: [CPI, PPI dates]
- Growth: [GDP, Retail Sales dates]

**Market Positioning Considerations:**
[2-3 bullets on how traders might position around these events]

**Risk Events:**
[Highlight any particularly high-uncertainty or surprise-potential events]
```

**Filtering Notes:**

If user requested specific filters, note at top:
```markdown
**Filters Applied:**
- Impact Level: High only
- Country: US
- Events shown: [X] of [Y] total events in date range
```

**Output:**
- Results are displayed in chat. No files are generated automatically.
- To save the **assembled event list**: write it as JSON to `reports/economic_calendar_[START]_to_[END].json`.
- To save the **Markdown report**: ask the assistant to write it to `reports/` after generating it in chat.

## Assistant-Generated Report Format

**Markdown structure requirements:**

1. **Chronological ordering:** Events sorted by date and time (earliest first)
2. **Impact level indicators:** Use (High Impact), (Medium Impact), (Low Impact) labels
3. **Time zone clarity:** Always specify UTC; ET/PT conversions are performed by the assistant based on US DST calendar
4. **Data completeness:** Include all available fields (previous, estimate, actual if past)
5. **Null handling:** Display "N/A" or "No estimate" for null values
6. **Impact assessment:** Every high/medium impact event must have market implications analysis

**Table format option (for dense listings):**

```markdown
| Date/Time (UTC) | Event | Country | Impact | Previous | Estimate | Assessment |
|-----------------|-------|---------|--------|----------|----------|------------|
| 01-15 14:30 | CPI YoY | US | High | 2.6% | 2.7% | Core inflation metric |
```

**Language:** All reports in English

## Resources

**Data sources:**
- Yahoo Finance via `yfinance`: Treasury yields `^IRX`, `^FVX`, `^TNX`, `^TYX` — no API key
- Official public release calendars (no key, no paid API): Federal Reserve FOMC calendar (federalreserve.gov), BLS release schedule (bls.gov), BEA release schedule (bea.gov)

> **Migration note:** `.agents/skills/economic-calendar-fetcher/scripts/get_economic_calendar.py` still requires an FMP API key and must be removed, not used, under the Yahoo-only rule. `references/fmp_api_documentation.md` still documents the FMP API and must be rewritten as a Yahoo Finance + official-calendars guide or removed.

**Source Details:**
- Yahoo Finance (`yfinance`): Treasury yields only; no economic-event calendar exists in Yahoo Finance
- Official calendars: scheduled dates, times, and — where published — previous values and estimates; filter events locally by parsed `date` so only the requested date range is reported
- Authentication: none required anywhere in this workflow
- Max date range: 90 days per request (practical cap)
- Response format: assistant-assembled list of event objects

**Event Coverage:**
- Major economies: US, EU, UK, Japan, China, Canada, Australia, Switzerland
- Event categories: Monetary policy, Employment, Inflation, GDP, Trade, Housing, Surveys
- Update frequency: Real-time (events added/updated as scheduled)
- Historical data: Available for past events with actual values

**Usage Tips:**
1. Cache results (events rarely change once scheduled)
2. Query 7-30 day ranges for optimal efficiency
3. Don't query >6 months in future (sparse data, speculative dates)
4. Refresh cache daily for upcoming week to catch time changes
5. Use smaller ranges (1-7 days) for real-time event monitoring

**Error Handling:**
- yfinance rate limits (429): Wait a few minutes and re-run the Treasury-yield fetch; reuse cached values
- Official calendar page unreachable: Try the agency's main release-schedule page, then say which dates could not be verified
- Network failures: Check connection and re-run
- Empty result for a plausible range: Re-verify against the official calendars rather than assuming zero events
- Invalid dates: Validation with helpful error messages