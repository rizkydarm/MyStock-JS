---
name: company-research
description: Company research using Yahoo Finance. Finds company info, competitors, news, and financials for US public companies and builds company lists. Use when researching companies, doing competitor analysis, market research, or building company lists.
context: fork
---

# Company Research

## Data Provider (Yahoo Finance Only)

All market and company financial data comes from Yahoo Finance via `yfinance` — no API key required. Do not use Exa, FMP, or any other paid data/search API for this skill.

- **Company facts and financials**: `yfinance` — `Ticker.info` (sector, industry, employees, market cap, valuation), `financials` / `quarterly_financials`, `balance_sheet`, `cashflow`, `earnings_dates`, `Ticker.news`.
- **News and qualitative research**: use the agent in your harness (its own web search) for press coverage, product news, and executive information. Never call a direct LLM API and never require an API key for it.

## Tool Selection (Critical)

Two surfaces, two jobs:

- **Yahoo Finance (`yfinance`)** — the default for company research on US public companies. Use it for deep dives (profile, financials, valuation, news), competitor comparison, and building company lists from a ticker universe. One structured fetch per ticker covers profile + financials + news — do not orchestrate many manual lookups for work one fetch covers.
- **Agent web search (in your harness)** — quick, low-latency lookups: a fast discovery pass, a single news check, or finding a homepage.

Do NOT use Exa (`agent_run`, `web_search_advanced_exa`), FMP, or any other paid search/data API.

## Deep Dives and Lists: Yahoo Finance

1. Fetch the company with `yfinance`: `Ticker.info` for profile/facts, `financials` for statements, `earnings_dates` for the reporting calendar, `Ticker.news` for recent coverage.
2. If the first pass leaves qualitative gaps (product lines, funding history, key executives), fill them with the agent's web search in your harness — one focused search per gap, not a bulk dump.
3. Synthesize from the structured fields into the final answer; keep raw dumps out of the main context.

Useful structure for a deep dive: overview, business/profile, financials, competitors, key people, recent news.

### Example: company deep dive (US public company)

```python
import yfinance as yf

ticker = yf.Ticker("NVDA")
info = ticker.info  # sector, industry, employees, market cap, valuation ratios
financials = ticker.financials  # annual income statement
quarterly = ticker.quarterly_financials
news = ticker.news  # recent coverage with links
calendar = ticker.calendar  # next earnings date
```

Report: product lines, financial history and valuation, key executives (from `info` officer fields, supplemented by web search), main competitors (same sector/industry via `info`, supplemented by web search), and notable news from the last 6 months (from `Ticker.news`).

### Example: build a company list

```python
import yfinance as yf

# Start from a ticker universe (e.g. a sector list or an index list),
# then fetch profile facts per ticker and keep the ones that qualify.
for symbol in ["NVDA", "AMD", "AVGO", "MRVL", "TSM"]:
    info = yf.Ticker(symbol).info
    # keep: name, sector, industry, market cap, description, website
```

For each company include what it builds and its latest financial stage (revenue growth, profitability) from Yahoo Finance fields.

## Quick Lookups: Web Search in Your Harness

Use the agent's web search when a single fast search answers the question. Tune the result count to intent (a few → 10-20; comprehensive → 50-100; specified → match it).

- Company homepages and basic facts → search the company name + "official site".
- News → search the company name + topic, limited to recent dates.
- Key people → search the company name + role (e.g. "VP Engineering").

Default to a general web search. Prefer short extracted highlights over full-page dumps; do not stack multiple full-text extractions in one call.

## Limitations (Yahoo-only)

- **Private companies / startups**: Yahoo Finance covers US public companies. Funding rounds, valuations, and headcount for private startups are not available via Yahoo Finance — use the agent's web search for those and label the source, or skip the field and say it is unavailable.
- **LinkedIn profiles**: not available via Yahoo Finance — use the agent's web search for public professional profiles and cite the source.
- **Website traffic / enrichment databases** (e.g. Similarweb, B2B contact databases): not available via Yahoo Finance — do not invent these fields; mark them unavailable.

## Token Isolation

Never dump raw `yfinance` output or raw search results into main context. Summarize structured fields first, then write the final answer from the summary.

## Browser Fallback

Fall back to the browser only when content is auth-gated or requires JavaScript rendering, and only when the agent in your harness supports it.

## Output Format

Return:
1) Results (structured list; one company per row)
2) Sources (URLs; 1-line relevance each — Yahoo Finance ticker pages and web-search sources)
3) Notes (uncertainty/conflicts)

## References

- Yahoo Finance (`yfinance`) documentation: https://github.com/ranaroussi/yfinance
- Yahoo Finance ticker pages: https://finance.yahoo.com/quote/<TICKER>
