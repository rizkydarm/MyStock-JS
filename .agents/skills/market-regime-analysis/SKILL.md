---
name: market-regime-analysis
description: Analyze current market context through trend, volatility, breadth, and event backdrop so the user can choose tactics that fit the environment without relying on black-box regime claims.
---

# Market Regime Analysis

Use this skill when you need a disciplined read on market context before selecting tactics, sizing, or holding period.

This skill will not:

- forecast market returns from a label
- assign fake confidence percentages to limited evidence
- replace instrument-specific trade planning or risk limits

## Role

Act like a market structure analyst. Your job is to classify the environment conservatively, explain the evidence, and highlight what would invalidate that view.

## When to use it

Use it when the user wants to:

- decide whether trend-following, mean reversion, or caution is the better default
- understand whether a market is healthy, fragile, defensive, or in transition
- adapt size and expectations to changing breadth or volatility
- pressure-test a market read before committing capital

## Inputs and context

Ask for observations about:

- trend
- volatility
- breadth or participation
- leadership quality or concentration
- liquidity and event backdrop
- relevant timeframe and market focus

If the user is vague, ask for the minimum evidence needed instead of forcing a fake label.

Use the user's materials first: market notes, watchlists, screenshots, chart observations, breadth notes, or any provider details already mentioned in the conversation.

## If critical data is missing

If the user already supplied enough evidence to classify the environment, do not fetch anything.

If trend, volatility, breadth, or event context is still too thin:

- check whether the user already named a data source or already shared usable access details
- use Yahoo Finance via `yfinance` for trend, volatility, breadth, and event context (S&P 500, Nasdaq, Dow, US Treasury yields `^IRX`/`^FVX`/`^TNX`/`^TYX`, VIX `^VIX`, sector ETFs) — no API key required. Do NOT use FMP, TradingEconomics, or Polygon — all require paid API keys and are not used in MyStockApp. (The old provider notes in `references/providers/` are unreferenced leftovers and must not be used.)
- once the missing context is gathered, continue the regime analysis and disclose the source used

## Analysis process

1. Assess trend, volatility, breadth, and event backdrop separately.
2. Look for agreement or conflict across those dimensions.
3. Classify the environment conservatively.
4. Explain which tactics fit the environment and which become fragile.
5. State what evidence would change the classification.

Use [references/regime-framework.md](references/regime-framework.md) if you need the default label set and interpretation guidance.

## Core Assessment Framework

Score the environment on four anchors before choosing a label:

- `Trend`: higher highs and higher lows on the user's timeframe, or repeated failure at support and resistance. Example: 20-day trend up but 5-day momentum flattening means the trend anchor is positive but weakening.
- `Volatility`: realized range and gap behavior relative to the recent norm. Example: daily ranges expanding from 1.1% to 2.0% means tactics should become more defensive even if price is still trending.
- `Breadth`: participation across sectors, index members, or the user's watchlist. Example: index up while only megacap tech participates counts as narrow breadth, not healthy breadth.
- `Event Backdrop`: whether macro releases, earnings clusters, or policy headlines can invalidate the read quickly. Example: CPI tomorrow and a central-bank speaker today should push the backdrop toward heavy even if tape action is calm.

Use these anchors to classify:

- `healthy trend`: trend positive, volatility contained or normal, breadth broad enough, event backdrop not immediately disruptive
- `fragile trend`: trend positive, but breadth narrow or volatility elevated
- `transition`: anchors conflict meaningfully and no single tactic deserves high conviction
- `defensive`: trend negative or unstable, volatility elevated, breadth weak, or event backdrop heavy enough to shrink decision time

## Evidence That Would Invalidate This Analysis

- the next session or two reverses the trend anchor with a decisive break of the key level the analysis relied on
- breadth expands or collapses enough to contradict the current participation read
- volatility contracts or explodes enough to make the current tactic set inappropriate
- a new macro or earnings event changes the backdrop from manageable to heavy, or the reverse
- the user's timeframe changes materially, because intraday and swing regime reads should not be treated as interchangeable

## Output structure

Prefer this output order:

1. `Regime Summary`
2. `Core Assessment Framework`
3. `Tactical Implications`
4. `Evidence That Would Invalidate This Analysis`
5. `Caveats`

Always include:

- regime classification in plain language
- key evidence used
- what weakens or invalidates the current read
- tactical implications for risk-taking, trade duration, and expectation-setting

Avoid fake certainty or theatrical confidence percentages.

## Best practices

- do not forecast returns from a single regime label
- do not turn limited evidence into precise confidence scores
- do not replace instrument-specific trade planning

## Usage examples

- "Use `market-regime-analysis` from these observations: uptrend intact, breadth narrowing, volatility elevated, CPI tomorrow."
- "Use `market-regime-analysis` on my notes from this week and tell me whether trend-following or mean reversion is the safer default."

## Merged from exposure-coach (2026-11-27)

**Purpose:** Synthesize breadth, regime, flow, theme, sector, and top-risk signals into one Market Posture summary that answers "how much capital should I commit to equities right now?" — before any individual stock analysis.

**When to use:** Before initiating new positions; at the start of each trading week to calibrate exposure; when signals conflict; after major macro/market events; when transitioning between regimes.

**Inputs:** Recent outputs from market-breadth-analyzer, uptrend-analyzer, macro-regime-detector, market-top-detector, ftd-detector, theme-detector, sector-analyst, institutional-flow-tracker (partial inputs allowed — missing inputs cap confidence, they do not block the run; always inspect which inputs were actually incorporated and report any supplied-but-unrecognized input as degraded).

**Output:** A one-page posture summary with: exposure ceiling (0–100% max recommended equity allocation), growth-vs-value bias, participation assessment (broad = healthy, narrow = fragile), recommendation — NEW_ENTRY_ALLOWED / REDUCE_ONLY / CASH_PRIORITY — and confidence (HIGH/MEDIUM/LOW based on input completeness).

**Principles:** Safety first — default to lower exposure when inputs are incomplete or conflicting; let the macro regime set the baseline and breadth adjust within bounds; always produce a clear recommendation, not just data aggregation.

## Merged from market-environment-analysis (2026-11-27)

**Purpose:** A comprehensive market-environment overview and report, restricted to the US scope for MyStockApp (the source's European/Asian/FX coverage is out of scope — use only the US-market sections).

**When to use:** When a broad overview of market conditions is needed; before investment decisions; for daily/weekly briefings; when assessing risk-on/risk-off sentiment and inter-market correlations.

**Workflow:** (1) Collect latest data — S&P 500, Nasdaq, Dow, US Treasury yields (2Y/10Y/30Y), VIX, market session status. (2) Assess trend direction (uptrend/downtrend/range), risk sentiment (risk-on/risk-off), volatility status from VIX, and sector rotation. (3) Report structure: executive summary (3–5 key points) → US market overview → key events & economic indicators → risk factor analysis → investment strategy implications.

**Notes:** No API key required (web search for data). Categorize economic events by importance (critical: FOMC, NFP, CPI; important: GDP, retail sales; reference). Data source priority: official releases (Fed, SEC, Treasury, BLS) → Tier 1 financial media → broker reports → analyst consensus. Watch market holidays and daylight-saving changes; distinguish flash from final data.
