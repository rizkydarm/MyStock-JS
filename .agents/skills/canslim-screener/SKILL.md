---
name: canslim-screener
description: Screen US stocks using William O'Neil's CANSLIM growth stock methodology. Use when user requests CANSLIM stock screening, growth stock analysis, momentum stock identification, or wants to find stocks with strong earnings and price momentum following O'Neil's investment system.
---


# CANSLIM Stock Screener - Phase 3 (Full CANSLIM)

## Overview

This skill screens US stocks using William O'Neil's proven CANSLIM methodology, a systematic approach for identifying growth stocks with strong fundamentals and price momentum. CANSLIM analyzes 7 key components: **C**urrent Earnings, **A**nnual Growth, **N**ewness/New Highs, **S**upply/Demand, **L**eadership/RS Rank, **I**nstitutional Sponsorship, and **M**arket Direction.

**Phase 3** implements all 7 of 7 components (C, A, N, S, L, I, M), representing **100% of the full methodology**.

**Two-Stage Approach:**
1. **Stage 1 (Yahoo Finance via yfinance)**: Analyze stock universe with all 7 CANSLIM components — no API key required
2. **Stage 2 (Reporting)**: Rank by composite score and generate actionable reports

**Key Features:**
- Composite scoring (0-100 scale) with weighted components
- **yfinance institutional data**: institutional ownership % and holder count from `Ticker.info` / `institutional_holders` (no key required); the free public FinViz screener may be used as a cross-check only
- Progressive filtering to limit the number of tickers fetched
- JSON + Markdown output formats
- Interpretation bands: Exceptional+ (90+), Exceptional (80-89), Strong (70-79), Above Average (60-69)
- Bear market protection (M component gating)

**Phase 3.1 Component Weights (Original O'Neil weights):**
- C (Current Earnings): 15%
- A (Annual Growth): 20%
- N (Newness): 15%
- S (Supply/Demand): 15%
- L (Leadership/RS Rank): 20% — multi-period weighted RS (3m/6m/12m vs configurable benchmark)
- I (Institutional): 10%
- M (Market Direction): 5%

**Weighted RS Formula:**
```
Weighted RS = 0.40 × rel_3m + 0.30 × rel_6m + 0.30 × rel_12m
```
Available periods are re-normalized when some are missing. Default benchmark is `^GSPC`;
override with `--rs-benchmark SPY/QQQ/IWM/...`.

**Fallback hierarchy when multi-period data is incomplete:**
1. No benchmark → weighted absolute stock performance + 20% penalty.
2. All multi-period windows missing but >=50 bars of price history → fall back to the
   legacy 365-day full-window absolute return as the scoring input (20% penalty if no
   benchmark).
3. <50 bars of price history → score=0 with `error` set.

**Future Phases:**
- Phase 4: Faster pre-screening using the free public FinViz screener (no key, no Elite subscription) to narrow the universe before yfinance detail fetches

---

## When to Use This Skill

**Explicit Triggers:**
- "Find CANSLIM stocks"
- "Screen for growth stocks using O'Neil's method"
- "Which stocks have strong earnings and momentum?"
- "Identify stocks near 52-week highs with accelerating earnings"
- "Run a CANSLIM screener on [sector/universe]"

**Implicit Triggers:**
- User wants to identify multi-bagger candidates
- User is looking for growth stocks with proven fundamentals
- User wants systematic stock selection based on historical winners
- User needs a ranked list of stocks meeting O'Neil's criteria

**When NOT to Use:**
- Value investing focus (use value-dividend-screener instead)
- Income/dividend focus (use dividend-growth-pullback-screener instead)
- Bear market conditions (M component will flag - consider raising cash)

---

## Prerequisites

**Data provider (Yahoo Finance only):**
- Yahoo Finance via `yfinance` — no API key required. All prices, quotes, fundamentals, earnings, and institutional data come from Yahoo Finance. Do not use FMP or any other paid data API.

**Python Dependencies:**
- Python 3.9+
- `yfinance` (Yahoo Finance data)
- `beautifulsoup4` (free public FinViz screener cross-check, optional)
- `lxml` (HTML parsing)

**Installation:**
```bash
pip install yfinance beautifulsoup4 lxml
```

---

## Output

**Output Directory:** `reports/` (default) or custom via `--output-dir`

**Generated Files:**
- `canslim_screener_YYYY-MM-DD_HHMMSS.json` - Structured data for programmatic use
- `canslim_screener_YYYY-MM-DD_HHMMSS.md` - Human-readable report

**Report Contents:**
- Market Condition Summary (trend, M score, warnings)
- Top N CANSLIM Candidates (ranked by composite score)
- Component Breakdown for each stock (C, A, N, S, L, I, M scores with details)
- Rating interpretation (Exceptional+/Exceptional/Strong/Above Average)
- Quality warnings and data source notes
- Summary statistics (rating distribution)

**Rating Bands:**
- **Exceptional+ (90-100):** All components near-perfect, aggressive buy
- **Exceptional (80-89):** Outstanding fundamentals + momentum, strong buy
- **Strong (70-79):** Solid across components, standard buy
- **Above Average (60-69):** Meets thresholds with minor weaknesses, buy on pullback

---

## Workflow

### Step 1: Verify Yahoo Finance Access

No API key is needed. Verify `yfinance` is installed and can reach Yahoo Finance:

```bash
python3 -c "import yfinance as yf; print(yf.Ticker('AAPL').history(period='5d')['Close'].iloc[-1])"
```

**Requirements:**
- **Yahoo Finance via `yfinance`** (no key, no sign-up)
- **Python 3.9+** with required libraries:
  - `yfinance` (Yahoo Finance data)
  - `beautifulsoup4` (free public FinViz screener cross-check, optional)
  - `lxml` (HTML parsing)

**Installation:**
```bash
pip install yfinance beautifulsoup4 lxml
```

### Step 2: Determine Stock Universe

**Option A: Default Universe (Recommended)**
Use top 40 S&P 500 stocks by market cap (predefined in script):

```bash
python3 skills/canslim-screener/scripts/screen_canslim.py
```

**Option B: Custom Universe**
User provides specific symbols or sector:

```bash
python3 skills/canslim-screener/scripts/screen_canslim.py \
  --universe AAPL MSFT GOOGL AMZN NVDA META TSLA
```

**Option C: Sector-Specific**
User can provide sector-focused list (Technology, Healthcare, etc.)

**Fetch Budget Considerations (Phase 3):**
- Yahoo Finance via `yfinance` has no API key and no daily call quota. Keep runs polite: fetch 40 stocks × (365-day history, quarterly/annual financials, `info`) plus ^GSPC and ^VIX histories.
- Use `--max-candidates 35` to keep a run fast; larger universes just take longer, they do not hit a paid tier limit.
- Limitation (Yahoo-only): `yfinance` rate-limits aggressively if many tickers are fetched in parallel — fetch sequentially with a short pause between tickers and cache results locally.

### Step 3: Execute CANSLIM Screening Script

Run the main screening script with appropriate parameters:

```bash
cd skills/canslim-screener/scripts

# Basic run (40 stocks, top 20 in report) — no API key needed
python3 screen_canslim.py

# Custom parameters
python3 screen_canslim.py \
  --max-candidates 40 \
  --top 20 \
  --output-dir ../../../

# Custom RS benchmark (Phase 3.1)
python3 screen_canslim.py --rs-benchmark SPY

# Disable L component (saves per-stock 365-day fetch; L fixed at neutral 50)
python3 screen_canslim.py --disable-rs
```

> **Migration note:** `scripts/screen_canslim.py` and `scripts/fmp_client.py` still call the FMP API and must be migrated to `yfinance` before use under the Yahoo-only rule (`Ticker.history` for prices, `quarterly_financials`/`financials` for earnings, `Ticker.info` for profile/institutional data). The component logic, weights, and thresholds in this skill are unchanged.

**Script Workflow (Phase 3 - Full CANSLIM):**
1. **Market Direction (M)**: Analyze S&P 500 trend vs 50-day EMA (using real historical data for accurate EMA)
   - If bear market detected (M=0), warn user to raise cash
2. **S&P 500 Historical Data**: Fetch 52-week data for M component EMA and L component RS calculation
3. **Stock Analysis**: For each stock, calculate:
   - **C Component**: Quarterly EPS/revenue growth (YoY)
   - **A Component**: 3-year EPS CAGR and stability
   - **N Component**: Distance from 52-week high, breakout detection
   - **S Component**: Volume-based accumulation/distribution (up-day vs down-day volume)
   - **L Component**: 52-week Relative Strength vs S&P 500
   - **I Component**: Institutional holder count + ownership % (from yfinance `institutional_holders` / `Ticker.info`; free public FinViz screener as cross-check only)
4. **Composite Scoring**: Weighted average with all 7 component breakdown
5. **Ranking**: Sort by composite score (highest first)
6. **Reporting**: Generate JSON + Markdown outputs

**Expected Execution Time (Phase 3):**
- 40 stocks: **~2 minutes** (additional 52-week history fetch per stock for L component)
- Finviz cross-check adds ~2 seconds per stock (rate limiting)
- L component requires 365-day historical data for each stock

**Institutional Data (Yahoo Finance):**
- Holder count and ownership % come from yfinance (`Ticker.institutional_holders`, `Ticker.info` fields such as `heldPercentInstitutions`).
- Limitation (Yahoo-only): Yahoo does not provide a full named-holder list with position sizes, so superinvestor detection is limited to the top holders Yahoo lists; if holder detail is missing, the I component is scored from ownership % alone and the gap is flagged in the report.
- The free public FinViz screener (no key, no Elite) may be used as a cross-check for ownership % only.
- User sees: `✅ Using Finviz institutional ownership for NVDA: 68.3%` (cross-check only; primary source is Yahoo Finance)

### Step 4: Read and Parse Screening Results

The script generates two output files:
- `canslim_screener_YYYY-MM-DD_HHMMSS.json` - Structured data
- `canslim_screener_YYYY-MM-DD_HHMMSS.md` - Human-readable report

Read the Markdown report to identify top candidates:

```bash
# Find the latest report
ls -lt canslim_screener_*.md | head -1

# Read the report
cat canslim_screener_YYYY-MM-DD_HHMMSS.md
```

**Report Structure (Phase 3 - Full CANSLIM):**
- Market Condition Summary (trend, M score, warnings)
- Top N CANSLIM Candidates (ranked, N = --top parameter)
- For each stock:
  - Composite Score and Rating (Exceptional+/Exceptional/Strong/etc.)
  - Component Breakdown (C, A, N, S, L, I, M scores with details)
  - Interpretation (rating description, guidance, weakest component)
  - Warnings (quality issues, market conditions, data source notes)
- Summary Statistics (rating distribution)
- Methodology note (Phase 3: 7 components, 100% coverage)

**Component Details in Report:**
- **S Component**: "Up/Down Volume Ratio: 1.06 ✓ Accumulation"
- **L Component (Phase 3.1)**: "3m/6m/12m: +12.4%/+18.7%/+44.1% (rel +5.2%/+8.3%/+22.0%) | RS: 88 (Strong)"
- **I Component**: "6199 holders, 68.3% ownership ⭐ Superinvestor"

A new **Summary Table** appears above the candidate list in Phase 3.1 reports, showing
rank, symbol, composite score, rating, RS rating, and RS percentile for quick scanning.

### Step 5: Analyze Top Candidates and Provide Recommendations

Review the top-ranked stocks and cross-reference with knowledge bases:

**Reference Documents to Consult:**
1. `references/interpretation_guide.md` - Understand rating bands and portfolio sizing
2. `references/canslim_methodology.md` - Deep dive into component meanings (now includes S and I)
3. `references/scoring_system.md` - Understand scoring formulas (Phase 3 weights)

**Analysis Framework:**

For **Exceptional+ stocks (90-100 points)**:
- All components near-perfect (C≥85, A≥85, N≥85, S≥80, L≥85, I≥80, M≥80)
- Guidance: Immediate buy, aggressive position sizing (15-20% of portfolio)
- Example: "NVDA scores 97.2 - explosive quarterly earnings (100), strong 3-year growth (95), at new highs (98), volume accumulation (85), RS leader (92), strong institutional support (90), uptrend market (100)"

For **Exceptional stocks (80-89 points)**:
- Outstanding fundamentals + strong momentum
- Guidance: Strong buy, standard sizing (10-15% of portfolio)

For **Strong stocks (70-79 points)**:
- Solid across all components, minor weaknesses
- Guidance: Buy, standard sizing (8-12% of portfolio)
- Phase 3 Example: "Stock scores 77.5 - strong earnings (85), solid growth (80), near high (70), accumulation (60), RS leader (75), good institutions (60), uptrend (90)"

For **Above Average stocks (60-69 points)**:
- Meets thresholds, one component weak
- Guidance: Buy on pullback, conservative sizing (5-8% of portfolio)

**Bear Market Override:**
- If M component = 0 (bear market detected), **do NOT buy** regardless of other scores
- Guidance: Raise 80-100% cash, wait for market recovery
- CANSLIM does not work in bear markets (3 out of 4 stocks follow market trend)

### Step 6: Generate User-Facing Report

Create a concise, actionable summary for the user:

**Report Format:**

```markdown
# CANSLIM Stock Screening Results (Phase 3 - Full CANSLIM)
**Date:** YYYY-MM-DD
**Market Condition:** [Trend] - M Score: [X]/100
**Stocks Analyzed:** [N]
**Components:** C, A, N, S, L, I, M (7 of 7, 100% coverage)

## Market Summary
[2-3 sentences on current market environment based on M component]
[If bear market: WARNING - Consider raising cash allocation]

## Top 5 CANSLIM Candidates

### 1. [SYMBOL] - [Company Name] ⭐⭐⭐
**Score:** [X.X]/100 ([Rating])
**Price:** $[XXX.XX] | **Sector:** [Sector]

**Component Breakdown:**
- C (Earnings): [X]/100 - [EPS growth]% QoQ, [Revenue growth]% revenue
- A (Growth): [X]/100 - [CAGR]% 3yr EPS CAGR
- N (Newness): [X]/100 - [Distance]% from 52wk high
- S (Supply/Demand): [X]/100 - Up/Down Volume Ratio: [X.XX]
- L (Leadership): [X]/100 - 52wk: [+X.X]% ([+X.X]% vs S&P) RS: [XX]
- I (Institutional): [X]/100 - [N] holders, [X.X]% ownership [⭐ Superinvestor if present]
- M (Market): [X]/100 - [Trend]

**Interpretation:** [Rating description and guidance]
**Weakest Component:** [X] ([score])
**Data Source Note:** [If Finviz used: "Institutional data from Finviz"]

[Repeat for top 5 stocks]

## Investment Recommendations

**Immediate Buy List (90+ score):**
- [List stocks with exceptional+ ratings]
- Position sizing: 15-20% each

**Strong Buy List (80-89 score):**
- [List stocks with exceptional ratings]
- Position sizing: 10-15% each

**Watchlist (70-79 score):**
- [List stocks with strong ratings]
- Buy on pullback

## Risk Factors
- [Identify any quality warnings from components]
- [Market condition warnings]
- [Sector concentration risks if applicable]
- [Data source reliability notes if Finviz heavily used]

## Next Steps
1. Conduct detailed fundamental analysis on top 3 candidates
2. Check earnings calendars for upcoming reports
3. Review technical charts for entry timing
4. [If bear market: Wait for market recovery before deploying capital]

---
**Note:** This is Phase 3 (Full CANSLIM: C, A, N, S, L, I, M - 100% coverage).
```

---

## Resources

### Scripts Directory (`scripts/`)

**Main Scripts:**
- `screen_canslim.py` - Main orchestrator script
  - Entry point for screening workflow
  - Handles argument parsing, Yahoo Finance coordination, ranking, reporting
  - Usage: `python3 screen_canslim.py [options]` (no API key)

- `yahoo_client.py` - Yahoo Finance (`yfinance`) client wrapper (replaces the former `fmp_client.py` — see migration note in Step 3)
  - Sequential fetching with a short pause between tickers (yfinance rate-limit courtesy)
  - Local session-based caching
  - Methods: `get_income_statement()`, `get_quote()`, `get_historical_prices()`, `get_institutional_holders()` — all backed by `yfinance`

- `finviz_stock_client.py` - Free public FinViz screener client
  - BeautifulSoup-based HTML parsing
  - Fetches institutional ownership % from the free public FinViz screener as a cross-check only (no key, no Elite subscription)
  - Rate limiting (2.0s between calls)
  - Methods: `get_institutional_ownership()`, `get_stock_data()`

**Calculators (`scripts/calculators/`):**
- `earnings_calculator.py` - C component (Current Earnings)
  - Quarterly EPS/revenue growth (YoY)
  - Scoring: 50%+ = 100pts, 30-49% = 80pts, 18-29% = 60pts

- `growth_calculator.py` - A component (Annual Growth)
  - 3-year EPS CAGR calculation
  - Stability check (no negative growth years)
  - Scoring: 40%+ = 90pts, 30-39% = 70pts, 25-29% = 50pts

- `new_highs_calculator.py` - N component (Newness)
  - Distance from 52-week high
  - Volume-confirmed breakout detection
  - Scoring: 5% of high + breakout = 100pts, 10% + breakout = 80pts

- `supply_demand_calculator.py` - S component (Supply/Demand) ← **NEW**
  - Volume-based accumulation/distribution analysis
  - Up-day volume vs down-day volume ratio (60-day lookback)
  - Scoring: ratio ≥2.0 = 100pts, 1.5-2.0 = 80pts, 1.0-1.5 = 60pts

- `leadership_calculator.py` - L component (Leadership/Relative Strength)
  - 52-week stock performance vs S&P 500 benchmark
  - RS Rank estimation (1-99 scale, O'Neil style)
  - Scoring: RS 90+ outperforming market = 100pts, RS 80-89 = 80pts

- `institutional_calculator.py` - I component (Institutional)
  - Institutional holder count (from yfinance)
  - Ownership % (from yfinance; free public FinViz screener as cross-check only)
  - Superinvestor detection (Berkshire Hathaway, Baupost, etc.)
  - Scoring: 50-100 holders + 30-60% ownership = 100pts

- `market_calculator.py` - M component (Market Direction)
  - S&P 500 vs 50-day EMA
  - VIX-adjusted scoring
  - Scoring: Strong uptrend = 100pts, Uptrend = 80pts, Bear market = 0pts

**Supporting Modules:**
- `scorer.py` - Composite score calculation
  - Phase 3 weighted average: C×15% + A×20% + N×15% + S×15% + L×20% + I×10% + M×5%
  - Rating interpretation (Exceptional+/Exceptional/Strong/etc.)
  - Minimum threshold validation (all 7 components must meet baseline)

- `report_generator.py` - Output generation
  - JSON export (programmatic use)
  - Markdown export (human-readable)
  - Phase 3 component breakdown tables (all 7 components)
  - Summary statistics calculation

### References Directory (`references/`)

**Knowledge Bases:**
- `references/canslim_methodology.md` (27KB) - Complete CANSLIM explanation
  - All 7 components with O'Neil's original thresholds
  - S component (Volume accumulation/distribution) detailed explanation
  - L component (Leadership/Relative Strength) detailed explanation
  - I component (Institutional sponsorship) detailed explanation
  - Historical examples (AAPL 2009, NFLX 2013, TSLA 2019, NVDA 2023)

- `references/scoring_system.md` (21KB) - Technical scoring specification (Phase 3)
  - Phase 3 component weights and formulas (all 7 components)
  - Interpretation bands (90-100, 80-89, etc.)
  - Minimum thresholds for all 7 components
  - Composite score calculation examples

- `references/yahoo_finance_fields.md` - Yahoo Finance (`yfinance`) field guide (Phase 3; replaces the former `references/fmp_api_endpoints.md`, which still documents FMP endpoints and must be rewritten or removed)
  - Required `yfinance` calls for all 7 components
  - L component: 52-week historical prices via `Ticker.history`
  - Institutional holder data via `Ticker.institutional_holders` / `Ticker.info`
  - Free public FinViz screener cross-check explanation
  - Rate-limit courtesy (sequential fetching, short pauses, local caching)

- `references/interpretation_guide.md` (18KB) - User guidance
  - Portfolio construction rules
  - Position sizing by rating
  - Entry/exit strategies
  - Bear market protection rules

**How to Use References:**
- Read `references/canslim_methodology.md` first to understand O'Neil's system (now includes S and I)
- Consult `references/interpretation_guide.md` when analyzing results
- Reference `references/scoring_system.md` if scores seem unexpected
- Check `references/yahoo_finance_fields.md` for Yahoo Finance field mapping or FinViz cross-check issues

---

## Troubleshooting

### Issue 1: Yahoo Finance Rate Limit / Empty Data

**Symptoms:**
```
ERROR: 429 Too Many Requests - Rate limit exceeded
```
or empty history/`info` for a ticker that should exist.

**Causes:**
- Too many tickers fetched in parallel; yfinance rate-limits aggressive bursts
- Yahoo temporarily returning no data for a ticker

**Solutions:**
1. **Wait and Retry**: Wait a few minutes, then re-run; the script caches successful fetches locally
2. **Reduce Universe**: Use `--max-candidates 30` to lower the fetch count
3. **Fetch sequentially**: Do not parallelize ticker fetches; keep the short pause between tickers
4. Never "fix" this by switching to a paid data API — Yahoo Finance is the only data provider for this project

### Issue 2: Missing Required Libraries

**Symptoms:**
```
ERROR: required libraries not found. Install with: pip install yfinance beautifulsoup4 lxml
```

**Solutions:**
```bash
# Install all required libraries
pip install yfinance beautifulsoup4 lxml

# Or install individually
pip install yfinance
pip install beautifulsoup4
pip install lxml
```

### Issue 3: Finviz Cross-Check Slow Execution

**Symptoms:**
```
Execution time: 2 minutes 30 seconds for 40 stocks (slower than expected)
```

**Causes:**
- Finviz rate limiting (2.0s per request)
- All stocks triggering the cross-check due to missing yfinance institutional fields

**Solutions:**
1. **Accept Delay**: 1-2 minutes for 40 stocks is normal with the Finviz cross-check
2. **Monitor Cross-Check Usage**: Check logs for "Using Finviz institutional ownership" messages
3. **Reduce Rate Limit** (advanced): Edit `finviz_stock_client.py`, change `rate_limit_seconds=2.0` to `1.5` (risk: IP ban)

**Note:** The Finviz cross-check adds ~2 seconds per stock but significantly improves I component accuracy (35 → 60-100 points).

### Issue 4: Finviz Web Scraping Failure

**Symptoms:**
```
WARNING: Finviz request failed with status 403 for NVDA
⚠️ Using Finviz institutional ownership data - yfinance shares outstanding unavailable. Finviz cross-check also unavailable. Score reduced by 50%.
```

**Causes:**
- Finviz blocking scraping requests (User-Agent detection)
- Rate limit exceeded (too many requests)
- Network issues or Finviz downtime

**Solutions:**
1. **Wait and Retry**: Rate limit resets after a few minutes
2. **Check Internet Connection**: Verify network access to finviz.com
3. **Fallback Accepted**: Script continues with yfinance holder count only (I score capped at 70/100)
4. **Manual Verification**: Check Finviz website manually for blocked IP

**Graceful Degradation:**
- Script never fails due to Finviz issues
- Falls back to yfinance holder count only
- User sees quality warning in report

### Issue 5: No Stocks Meet Minimum Thresholds

**Symptoms:**
```
✓ Successfully analyzed 40 stocks
Top 5 Stocks:
  1. AAPL  -  58.3 (Average)
  2. MSFT  -  55.1 (Average)
  ...
```

**Causes:**
- Bear market conditions (M component low)
- Selected universe lacks growth stocks
- Market rotation away from growth

**Solutions:**
1. **Check M Component**: If M=0 (bear market), raise cash per CANSLIM rules
2. **Expand Universe**: Try different sectors or market cap ranges
3. **Lower Expectations**: Average scores (55-65) may still be actionable in weak markets
4. **Wait for Better Setup**: CANSLIM works best in bull markets

### Issue 6: Data Quality Warnings

**Symptoms:**
```
⚠️ Revenue declining despite EPS growth (possible buyback distortion)
⚠️ Using Finviz institutional ownership data (68.3%) - yfinance shares outstanding unavailable.
```

**Interpretation:**
- These are **not errors** - they are quality flags from calculators
- Revenue warning: EPS growth may be from share buybacks, not organic growth
- Finviz note: ownership % cross-checked against the free public FinViz screener (still a free source, no key)

**Actions:**
1. Review component details in full report
2. Cross-check with fundamental analysis
3. Adjust position sizing based on risk level
4. Finviz data is reliable - no action needed for data source warnings

---

## Important Notes

### Phase 3 Implementation Status

This is **Phase 3** implementing all 7 of 7 CANSLIM components:
- ✅ **C** (Current Earnings) - Implemented
- ✅ **A** (Annual Growth) - Implemented
- ✅ **N** (Newness) - Implemented
- ✅ **S** (Supply/Demand) - Implemented
- ✅ **L** (Leadership/RS Rank) - Implemented
- ✅ **I** (Institutional) - Implemented
- ✅ **M** (Market Direction) - Implemented

**Implications:**
- Composite scores represent **100% of full CANSLIM methodology**
- Uses original O'Neil component weights (C 15%, A 20%, N 15%, S 15%, L 20%, I 10%, M 5%)
- L component (20% weight) is the largest individual factor alongside A, emphasizing relative strength leadership
- M component uses real 50-day EMA from historical data (not fallback estimate)

### Yahoo Finance Institutional Data

**How it works:**
- Holder count and ownership % come from yfinance (`Ticker.institutional_holders`, `Ticker.info`).
- The free public FinViz screener (no key, no Elite) may cross-check ownership % when a yfinance field is missing.
- This improves I component accuracy from 35/100 (partial data) to 60-100/100 (full data).

**Data Source Priority:**
1. **Yahoo Finance via yfinance** (primary): Institutional holder count + shares outstanding calculation
2. **Free public FinViz screener** (cross-check only): Direct institutional ownership % from the public screener page
3. **Partial Data** (last resort): Holder count only, 50% penalty applied

**Tested Reliability (pre-migration, FMP-era figures — re-verify after the yfinance migration):**
- 39/39 stocks successfully retrieved ownership % via the free FinViz screener (100% success rate)
- Average execution time: 2.54 seconds per stock
- No errors or IP blocks during testing

### Future Enhancements

**Phase 4 (Planned):**
- Free public FinViz screener pre-screening (no key, no Elite subscription)
- Execution time: 2 minutes → 10-15 seconds
- yfinance fetch count reduction: ~90% (detail fetches only for pre-screened candidates)
- Larger universe possible (100+ stocks)

### Data Source Attribution

- **Yahoo Finance (via yfinance)**: Income statements, quotes, historical prices, key metrics, institutional holders — no API key required
- **Free public FinViz screener**: Institutional ownership % (cross-check only), market data — no key, no Elite subscription
- **Methodology**: William O'Neil's "How to Make Money in Stocks" (4th edition)
- **Scoring System**: Adapted from IBD MarketSmith proprietary system

### Disclaimer

**This screener is for educational and informational purposes only.**
- Not investment advice
- Past performance does not guarantee future results
- CANSLIM methodology works best in bull markets (M component confirms)
- Conduct your own research and consult a financial advisor before making investment decisions
- O'Neil's historical winners include AAPL (2009: +1,200%), NFLX (2013: +800%), but many stocks fail to perform

---

**Version:** Phase 3.1 (multi-period RS)
**Last Updated:** 2026-05-03
**Data provider:** Yahoo Finance via yfinance (no API key) + BeautifulSoup/lxml for the free public FinViz screener cross-check
**Execution Time:** ~2 minutes for 40 stocks
**Output Formats:** JSON + Markdown (now includes Summary Table and `schema_version: "3.1"`)
**Components Implemented:** C, A, N, S, L, I, M (7 of 7, 100% coverage)
**Phase 3.1 additions:** multi-period RS (3m/6m/12m), `--rs-benchmark`, `--disable-rs`,
new RS fields (`rs_rating`, `rs_rank_percentile`, `rs_3m_return`, `rs_6m_return`,
`rs_12m_return`, `rs_benchmark`, `rs_benchmark_relative_return`, `rs_component_score`,
`benchmark_52w_performance`).
