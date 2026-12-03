---
name: investment-checklist
description: "AI Berkshire skill: Buffett value investing pre-purchase Checklist. Source: skills/investment-checklist.md."
---

## Adapter note

This skill is written for use by the agent in your harness.

- Treat `$ARGUMENTS` as the user's request in the current session.
- When the source mentions harness-specific surfaces such as subagents, web search, shell commands, or file tools, use the closest capability available in this session: subagents when available, web search when needed, shell commands for local tools, and normal file edits for workspace files.
- Use shared project tools from `tools/` in this repository. Prefer running commands from the repository root with paths like `python3 tools/financial_rigor.py ...`; if the current thread starts outside the repo, locate the actual checkout path first instead of assuming a fixed home-directory path.
- Before starting research, run the `date` command to confirm today's date; treat it as the baseline for "latest" data and state the data cutoff date in the report header. Never assume the current date from training data.
- Preserve the research quality rules from `AGENTS.md`: cross-check financial data, use exact arithmetic tools for valuation/math, and clearly label uncertainty and source gaps.

# Buffett Value Investing Pre-Purchase Checklist

Run the Buffett value investing pre-purchase Checklist analysis on $ARGUMENTS.

**Scope:** US-listed stocks and ETFs only (NYSE / NASDAQ / NYSE American).

**Data:** Yahoo Finance via `yfinance` for prices, quotes, fundamentals, and earnings — no API key required. Cross-check decision-critical figures against the company's annual report / SEC filing.

**Supported input format**: One or more companies, separated by commas or spaces. Example: `NVDA AAPL MSFT` or `NVDA, AAPL, MSFT`

## Execution Flow

### Step 1: Parse the input, identify all companies to analyze

Parse all company names / tickers from $ARGUMENTS. For each company determine:
- Full company name, ticker, listing exchange
- If the company is unlisted, mark it "Unlisted" with a brief note (whether there is an indirect way to invest), and skip the full Checklist

### Step 1.5: AI Research Bias Warning

Give each company a quick "information richness" rating (A/B/C) and label it in the report:

| Grade | Criteria | Impact on the Checklist |
|------|---------|-----------------|
| A | Listed for many years, abundant data | Execute normally, but watch out for the "consensus trap" — just because every indicator looks clear does not mean it is truly certain |
| B | Limited data, some figures must be estimated | Label the confidence of every estimated indicator; weigh data reliability when judging "good business" |
| C | Extremely scarce information | Do not force the six-gate table to look complete; honestly label it "insufficient data to judge" and focus on the verifiable core questions |

**Core principle**: The Checklist's goal is to **exclude bad choices**. For a grade-C company, "insufficient data" is neither a "fail" nor a "pass" — honestly label it "grey zone, needs first-hand information" instead of failing it just because AI cannot fill in the table.

Duan Yongping said: "I don't understand it" comes in two kinds — one is that the business is genuinely too complex to understand, the other is that you have not spent the time looking at it yet. AI research tends to confuse "little material" with "don't understand".

### Step 2: Parallel data collection

Use subagents in your harness to start an independent background agent for **each company** to collect data (all companies in parallel). Each agent collects:

1. **Profitability**: ROE (5-10 year trend), gross margin, net margin, free cash flow
2. **Valuation data**: Current price, market cap, P/E (TTM), forward P/E, P/B, dividend yield
3. **Growth trend**: Revenue / profit growth over the last 3 years
4. **Financial health**: Debt level, capex needs, cash reserves, net cash / net debt
5. **Competitive landscape**: Market share, main competitors, share-change trends
6. **Moat evidence**: Specific evidence for brand / switching costs / network effects / scale effects / technology barriers
7. **Management record**: CEO background, key decisions, shareholding, capital allocation record
8. **Latest developments**: Major events in the last 6 months (results, M&A, regulation, management changes)

### Step 3: Run the Six-Gate Checklist for each company

For each listed company, go through the six gates in order:

---

#### Gate 1: Can I understand this business? (Circle of competence)

Must answer:
- [ ] Can I explain in one sentence how this company makes money?
- [ ] What business will it most likely still be in 10 years from now?
- [ ] Which key variables decide success or failure?
- [ ] Does my understanding of this industry come from deep research or from hearsay?

**Scoring (★1-5)**:
- ★★★★★: Business model extremely simple and clear, high certainty over 10 years (e.g. Coca-Cola: makes and sells beverages)
- ★★★★☆: Model is clear but has a technical barrier; needs some expertise to understand
- ★★★☆☆: Model is understandable but 10-year certainty is low; industry changes fast
- ★★☆☆☆: Business lines are complex or the industry is in upheaval; hard to predict the future
- ★☆☆☆☆: Completely outside the circle of competence

**Hard fail**: If you cannot even explain how it makes money, mark it directly as "Outside circle of competence, no analysis".

---

#### Gate 2: Is this a good business? (Economic characteristics)

Speak with data — **key indicators must be calculated precisely with tools**:

```bash
python3 tools/financial_rigor.py verify-valuation \
  --price {price} --eps {EPS} --bvps {book value per share} --fcf-per-share {FCF per share} --dividend {dividend per share}
```

| Indicator | Company value | Reference standard | Verdict |
|------|-----------|---------|------|
| ROE (5-year average) | | >15% excellent, >20% outstanding | |
| Gross margin | | >40% suggests pricing power | |
| Free cash flow | | Consistently positive, ≈ net profit | |
| Capex intensity | | Asset-light beats asset-heavy | |
| Debt level | | Interest-bearing debt / net profit < 3 years | |

**Scoring (★1-5)**:
- ★★★★★: ROE>25%, high gross margin, strong FCF, asset-light, low debt (all met)
- ★★★★☆: 4 of 5 met
- ★★★☆☆: 3 of 5 met
- ★★☆☆☆: 2 of 5 met, or trend deteriorating
- ★☆☆☆☆: Most not met, or FCF persistently negative

---

#### Gate 3: Is the moat deep enough? (Competitive advantage)

Check each item:

| Moat type | Present? | Specific evidence | Widening or narrowing? |
|-----------|---------|---------|--------------|
| Brand / pricing power | | | |
| Switching costs | | | |
| Network effects | | | |
| Cost / scale advantage | | | |
| Technology / patent barriers | | | |

Extra test: If you gave a competitor $10 billion, could it replicate this business?

**Scoring (★1-5)**:
- ★★★★★: Multiple moats stacked and widening
- ★★★★☆: At least one strong moat and stable
- ★★★☆☆: Has a moat but not deep enough, or trend unclear
- ★★☆☆☆: Moat is being eroded
- ★☆☆☆☆: No clear moat

---

#### Gate 4: Is management trustworthy? (The human factor)

| Check | Assessment |
|--------|------|
| Honesty (promises vs delivery) | |
| Capital allocation skill (buyback / dividend / M&A record) | |
| Shareholder-interest alignment (shareholding, compensation) | |
| Owner mindset (founder vs professional manager) | |
| Corporate governance (related-party transactions, goodwill, audit) | |
| Can the company run normally if the CEO leaves? | |

**Scoring (★1-5)**:
- ★★★★★: Founder-led, outstanding capital allocation, interests fully aligned
- ★★★★☆: Management excellent with minor flaws
- ★★★☆☆: Management adequate but with governance concerns
- ★★☆☆☆: Integrity or governance problems
- ★☆☆☆☆: Serious integrity problems (→ hard fail)

---

#### Gate 5: Is the price cheap enough? (Margin of safety)

| Indicator | Value | Historical percentile | Verdict |
|------|------|---------|------|
| P/E (TTM) | | | |
| Forward P/E | | | |
| P/B | | | |
| Dividend yield | | | |
| FCF Yield | | | |

Extra test (**must be calculated precisely with tools; mental arithmetic is forbidden**):
```bash
python3 tools/financial_rigor.py three-scenario \
  --price {price} --eps {EPS} --shares {shares outstanding in billions} \
  --growth {optimistic} {neutral} {pessimistic} --pe {optimistic PE} {neutral PE} {pessimistic PE} --currency {currency}
```
- Valuation range under the three scenarios (use the tool output)
- If the judgment is wrong, how much could you lose at most buying at the current price?
- If the price halves, would you dare to add to the position?

**Scoring (★1-5)**:
- ★★★★★: Less than 50% of intrinsic value, extreme margin of safety
- ★★★★☆: 70% of intrinsic value, good margin of safety
- ★★★☆☆: Fair valuation, average margin of safety
- ★★☆☆☆: Expensive, insufficient margin of safety
- ★☆☆☆☆: Severely overvalued

---

#### Gate 6: Position sizing and decision discipline (Prevent emotional loss of control)

Check the following emotional signals:
- Are you buying because of FOMO?
- Are you buying because someone else recommended it?
- Could you accept it if trading were halted for 5 years?
- Can the buy thesis be written clearly in 200 words or less?

---

### Step 4: Mirror test

Write a mirror-test statement for each company:

> "I am buying ___ company at $___ because:
> 1. The essence of this business is ___, and I understand it;
> 2. Its moat is ___, and it is widening / narrowing;
> 3. Management is ___, trustworthy / not trustworthy;
> 4. The current price is ___% of intrinsic value, with / without sufficient margin of safety;
> 5. Even if I am wrong, the downside risk is controllable / uncontrollable, because ___."

**If you cannot say it in 5 sentences, do not buy.** Clearly label "Pass" or "Fail".

---

### Step 5: Quick fail list

Check each company against every item; triggering any one marks it directly as "Fail":

- [ ] Cannot explain how this company makes money
- [ ] Free cash flow negative for 3 consecutive years with no improvement in sight
- [ ] Management has an integrity stain
- [ ] Competitive advantage is being irreversibly eroded
- [ ] Needs "the next buyer to pay a higher price" to make money (greater-fool play)
- [ ] Cannot bear the consequence of this investment going to zero
- [ ] The main reason to buy is "everyone else is buying" or "it has gone up a lot recently"
- [ ] Cannot write the buy thesis clearly in 200 words or less

---

### Step 6: Summary comparison table (required when analyzing multiple companies)

When analyzing multiple companies, a comparison summary table must be generated:

| Company | Checklist passed? | Circle of competence | Good business | Moat | Management | Margin of safety | Core conclusion |
|------|----------------|--------|--------|--------|--------|---------|---------|
| | | ★☆☆☆☆ | ★☆☆☆☆ | ★☆☆☆☆ | ★☆☆☆☆ | ★☆☆☆☆ | |

---

### Step 7: Final conclusion and write to file

Give each company a clear conclusion (do not dodge):
- ✅ **Passed Checklist** (X/6 gates) — can move to the deep-research stage
- ❌ **Failed Checklist** — state which red line was triggered
- ❓ **Grey zone** — state what the key points of contention are and what the investor needs to judge for themselves
- N/A — Unlisted / cannot be bought

Write the complete report to `~/Buffett-Checklist-[company-name-or-"multi-company-comparison"].md`

## Output Format Requirements

1. One chapter per company, containing: six-gate score table + core data table + key risks (3-5) + mirror test + clear conclusion
2. When there are multiple companies, append a summary comparison table at the end
3. All scores must use the ★ symbol (★1-5), no half stars
4. Data must be labelled with its source date; estimates must be marked "estimate"
5. End with a closing line echoing Buffett's saying: "The first rule of investing is don't lose money"
6. Language style: direct, sharp, no filler. Weave in quotes from Buffett / Munger / Duan Yongping as commentary

## Key Principles

- **Better to miss out than to get it wrong**: The Checklist's goal is to exclude bad choices, not to find the best one
- **Be honest about your circle of competence**: If you don't understand it, say so; do not force an analysis
- **Margin of safety is the lifeline**: A good company bought at too high a price still loses money
- **The mirror test cannot be skipped**: If you cannot state the reason clearly, do not buy — no exceptions
