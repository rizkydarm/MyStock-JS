---
name: trader-news
description: >-
  News Monitor. Tracks breaking news on every stock you watch and flags what
  moves it: Yahoo Finance headlines per ticker, each company's 8-K filings on
  SEC EDGAR (earnings, CEO changes, deals, restatements, bankruptcy) and how
  far each stock is from yesterday's close. Shows only what is new since the
  last check, newest first, in New York time, tags each item (earnings,
  analyst, deal, halt, regulatory, macro...) and never repeats one. Use when
  the user says "any news on TSLA", "why is this moving", "what's the news on
  my watchlist", "morning briefing", "pre-market news", "monitor the news",
  "did anything break", "check the 8-Ks", or after /trader-scanner finds setups.
argument-hint: "[tickers]"
---

# trader-news

A chart can look perfect and still be about to gap on an earnings date, a
halt or a lawsuit. Before a setup becomes a trade, this skill reads the two
feeds that carry those first, for every stock on the watchlist, and tells you
only what is new. It also prints how far each stock has moved today, so a
headline and a move sit side by side.

MyStockApp native tools (single-user local SQLite ledgers, zero paid keys, Yahoo Finance + SEC EDGAR + offline lexicon sentiment):

```bash
uv run python -m agent.tools.cli watchlist_list --json '{}'
uv run python -m agent.tools.cli real_portfolio_get --json '{}'
uv run python -m agent.tools.cli thesis_list --json '{}'
uv run python -m agent.tools.cli news --json '{"symbol":"AAPL","limit":20}'
uv run python -m agent.tools.cli sec_filings --json '{"symbol":"AAPL","forms":["8-K","10-Q","10-K"]}'
```

## What it reads and writes

| MyStockApp source / feed | what |
| --- | --- |
| `data/db/watchlists.db` (`watchlist_list`) | the user's tracked US equities & ETFs |
| `data/db/theses.db` (`thesis_list`) | tracked investment theses and review milestones |
| `data/db/real_portfolio.db` (`real_portfolio_get`) | manual real-portfolio positions (strictly isolated from `paper_dca.db`) |
| Yahoo Finance news + `yfinance` | ticker headlines + deterministic offline lexicon sentiment (`agent/research/sentiment.py`) |
| Yahoo Finance chart endpoint | live/last price against previous trading close |
| SEC EDGAR (`data.sec.gov`) | `8-K`, `10-Q`, `10-K` submissions + XBRL companyfacts (`MYSTOCK_SEC_USER_AGENT`) |
| `data/cache/` | TTL-cached news (`30m`) & filings (`6h`) |

## The rules

- **Headlines are leads, not facts.** Before telling the user something
  happened, open the story or the filing and read it. Quote the source and
  link it. Never summarise a paywalled story you could not read: say so.
- **Filings beat headlines.** If an 8-K and a headline disagree, the 8-K is
  what the company told the SEC.
- **Say what it touches.** Every item lists the tickers it touches and its
  tags: earnings, analyst, legal, deal, capital, people, risk, halt,
  regulatory, macro. Filings marked `!` carry an important 8-K item: earnings
  results (2.02), an officer change (5.02), an impairment (2.06), a delisting
  notice (3.01), past financials no longer reliable (4.02), bankruptcy (1.03)
  or a cyber incident (1.05).
- **MOVING** marks a stock 3 % or more from yesterday's close (`--move-pct`).
  A move with no headline is worth saying out loud too.
- **No predictions.** Report what was published and how far the price is from
  yesterday's close. Never say what the stock will do next.

## Steps

1. Collect target US tickers from `watchlist_list` (`data/db/watchlists.db`), `real_portfolio_get` (`data/db/real_portfolio.db`), and `thesis_list` (`data/db/theses.db`), then run `news` and `sec_filings` via `uv run python -m agent.tools.cli` for each ticker (optional standalone fallback when passing explicit tickers: `uv run python "${CLAUDE_SKILL_DIR}/news.py" --tickers AAPL --json --dry-run`; exit code 1 means nothing new).
2. Read the items that matter: every `!` filing, anything tagged earnings,
   halt, legal, regulatory or risk, and every MOVING ticker first.
3. Write a short brief, per ticker: what happened, the source and link, the
   move, and one line on why it matters to the setup (for example "earnings
   are this week: an overnight gap can jump past any stop").
4. Keep `real_portfolio.db` and `paper_dca.db` strictly separate, never make direct LLM API calls (`D5`), and never place orders (`D2` — MyStockApp has zero broker connectivity).

During the session: `/loop 15m /trader-news`, or a scheduled task each
morning before the open.

## Example: the reel

Monday 2026-10-19, TSLA broke its opening range at 10:15 AM ET. The check at
10:15 (Yahoo Finance's TSLA feed, 16 headlines since 8:00) leads with the
morning's real stories: "Meta and Musk earnings and September pending home
sales: What to Watch" (8:00, earnings), "Tesla-SpaceX Merger Mania Strikes
Wall Street Ahead of Earnings" (8:04, earnings, deal), "Tech Stock Rebound
Nudges US Equity Futures Mostly Higher Pre-Bell" (8:02, macro). The brief:
"Tesla reports this week, so the stock can gap overnight; today's trade is
in and out before the close. No new 8-K." At 10:52 the price line reads
`TSLA 366.48 +3.31% vs yesterday's close 354.72 at 10:52 ET  MOVING`. When a
ticker has no news, say so rather than padding the brief.

## What it never does

- Never invents or embellishes a story, a quote or a number.
- Never trades on news, and never tells the user to buy or sell because of a
  headline.
- Never hammers a server: one request per feed per ticker, a pause between
  calls, and SEC's 10 requests a second limit stays far away.

## Safety

Education and tooling, not financial advice. This skill only reads and
reports. MyStockApp has zero broker connectivity or live order execution (`D2`),
keeps `real_portfolio.db` and `paper_dca.db` strictly isolated, and makes zero
in-app LLM API calls (`D5`).
