---
name: industry-research
description: "AI Berkshire skill: Industry investment research: industry-chain panorama scan + four-master individual stock analysis framework. Source: skills/industry-research.md."
---

## Adapter note

This skill is written for use by the agent in your harness.

- Treat `$ARGUMENTS` as the user's request in the current session.
- When the source mentions harness-specific surfaces such as subagents, web search, shell commands, or file tools, use the closest capability available in this session: subagents when available, web search when needed, shell commands for local tools, and normal file edits for workspace files.
- Use shared project tools from `tools/` in this repository. Prefer running commands from the repository root with paths like `python3 tools/financial_rigor.py ...`; if the current thread starts outside the repo, locate the actual checkout path first instead of assuming a fixed home-directory path.
- Before starting research, run the `date` command to confirm today's date; treat it as the baseline for "latest" data and state the data cutoff date in the report header. Never assume the current date from training data.
- Preserve the research quality rules from `AGENTS.md`: cross-check financial data, use exact arithmetic tools for valuation/math, and clearly label uncertainty and source gaps.

# Industry Investment Research: Industry-Chain Panorama Scan + Four-Master Individual Stock Analysis Framework

Conduct systematic industry-chain investment research on the industry in $ARGUMENTS.

**Scope:** US-listed stocks and ETFs only (NYSE / NASDAQ / NYSE American). Non-US listings are out of scope for MyStockApp v1.

**Data:** Yahoo Finance via `yfinance` for prices, quotes, fundamentals, and earnings — no API key required. Cross-check decision-critical figures against the company's annual report / SEC filing (at least two independent sources; flag discrepancies above 1%).

## Research Objectives

Starting from an investment thesis / logic chain, complete:
1. Verify every link in the investment logic chain
2. Draw a complete industry-chain panorama
3. Scan all relevant US-listed companies
4. Apply the four-master framework to the leading company in each sub-segment
5. Output industry-level portfolio allocation recommendations

---

## Step 1: Build and Verify the Investment Logic Chain

### 1.1 Draw the logic chain
Use an arrow chain to express the causal path from the "underlying trend" to the "beneficiary stocks", for example:
```
Underlying trend A
    → creates demand B
        → creates bottleneck / must-have need C
            → benefits industry chain D
```

### 1.2 Verify each link
Challenge every arrow in the logic chain and find evidence:

| Link | Core assumption | Verification method | Data source |
|------|---------|---------|---------|
| A→B | | Search industry data / forecasts | |
| B→C | | Search supply-demand analysis | |
| C→D | | Search real cases / signed deals | |

### 1.3 Find "already happened" verification events
List **real, signed / landed commercial events** that support the logic chain (not forecasts), e.g. a large company's purchase agreements, policy documents, industry reports.

---

## Step 2: Draw the Industry-Chain Panorama

### 2.1 Draw the industry-chain structure
Break the industry into upstream → midstream → downstream → supporting links, for example:
```
Upstream: raw materials / resource extraction → material processing / refining
Midstream: core equipment manufacturing → system integration / engineering → new technology R&D
Downstream: operations / services → end customers
Supporting: testing / certification → maintenance services → financial instruments (ETFs / trusts)
```

### 2.2 Identify the "business character" of each link
Label each link with:

| Link | Business model | Gross margin range | Competitive landscape | Barrier type | Cyclicality |
|------|---------|-----------|---------|---------|--------|
| | Sell resources / sell equipment / sell services / collect rent | | Monopoly / oligopoly / fully competitive | Resources / license / technology / scale | Strong / medium / weak |

### 2.3 Mark the "chokepoint links"
Identify the links in the chain where supply is tightest, substitution is hardest, and margins are highest — these are usually where the best investment targets sit.

---

## AI Research Bias Awareness: Special Traps in Industry Research

In industry research, AI data bias is amplified in unique ways:

**Industry-level bias**:
| Bias type | Symptom | Response |
|---------|------|------|
| Mature-industry preference | Traditional industries (banks / energy / consumer) have huge amounts of material, so AI analysis looks "more certain" | Certainty comes from the business model, not from the number of research reports |
| Emerging-industry underestimation | New industries (AI applications / synthetic biology, etc.) have little material, so AI analysis skews conservative | Judge industry value with "endgame thinking", not with "current data" |
| Leader preference | Large companies have far more material than small ones, so AI naturally leans toward recommending leaders | Small companies may have a better risk-reward ratio; do not ignore them just because the AI analysis of them is short |
| Listed-only preference | Scanning listed companies only misses key unlisted players in the chain | Search for unlisted companies too and label them "future IPO candidates" |
| English-language preference | AI handles English-language material better and may underestimate non-English-market players | Search English-language sources as well as local-language sources for the market being studied |

**Anti-bias measures in industry-chain scanning**:
1. For each link, list not only the "companies AI easily finds" but also actively search for "obscure but potentially high-quality targets"
2. For small-cap companies with scarce information, do not lower the recommendation just because the analysis is short — judge by core questions (business essence, moat, management), not by report length
3. In the final report, label each company's "information completeness" (grade A/B/C) so the reader knows how reliable the AI analysis is

## Step 3: US-Listed Company Scan

Use subagents in your harness to comprehensively search all relevant US-listed companies in the industry.

### Search checklist
- US stocks (NYSE / NASDAQ / NYSE American) in the industry
- Industry ETFs
- Key unlisted companies (possible future IPOs) — for context only; they cannot be bought in MyStockApp v1

### Collect for each company
- Company name (English)
- Ticker and exchange
- Market cap (approximate, via Yahoo Finance)
- One-sentence description (its position and role in the industry chain)
- Whether it is a pure play (pure nuclear vs diversified with a nuclear business)
- Which industry-chain link it belongs to

### Output format
One table per industry-chain link, containing all scanned companies.
Then stratify by investment certainty:
- **Tier 1**: Large cap, pure play, industry leader
- **Tier 2**: Mid cap, pure or high-exposure, sub-segment leader
- **Tier 3**: Small cap, development stage, high risk / high elasticity
- **Tier 4**: Large diversified companies with a relevant business line

---

## Step 4: Four-Master Analysis of Leading Companies in Each Link

For the **Tier 1 and Tier 2 companies** in each industry-chain link, run the following analysis (Tier 3/4 companies get a brief review only):

### 4.1 Business essence (Duan Yongping)
- Define in one sentence what this company does in the industry chain
- Revenue structure and growth
- Gross margin / net margin levels and trends
- Cash-flow characteristics
- **Follow-up question**: Is this a good business? Why?

### 4.2 Moat (Buffett)
Score five moat types (★1-5):

| Moat | Strength | Evidence |
|--------|------|------|
| Brand / pricing power | | |
| Switching costs | | |
| Network effects | | |
| Scale effects | | |
| Technology / license barriers | | |

**Follow-up question**: Will the moat still be there in 10 years?

### 4.3 Risk (Munger)
- How is this company most likely to fail?
- What is it worth in the worst case?
- Why would a smart person not buy it?

### 4.4 Management (Duan Yongping + Buffett)
- Who is the CEO / founder? Record of key decisions
- Shareholding ratio and alignment of interests
- Brief rating (grade A/B/C)

### 4.5 Valuation snapshot
- Current P/E / P/S / EV/EBITDA
- Comparison with competitors in the same link
- Brief verdict: expensive / fair / cheap

### 4.6 Recommendation
Mark with ★1-5:
- ★★★★★ = Core position candidate
- ★★★★☆ = Satellite position candidate
- ★★★☆☆ = Watchlist
- ★★☆☆☆ = High-risk option-like play
- ★☆☆☆☆ = Not recommended

---

## Step 5: Industry-Level Risk Assessment (Munger's "Checklist")

### 5.1 Systemic risk checklist

| Risk | Probability | Impact | Response strategy |
|------|------|------|---------|
| One link in the investment logic chain is disproven | | | |
| A substitute technology appears | | | |
| Policy / regulatory black swan | | | |
| Cyclical demand pullback | | | |
| Valuation bubble bursts | | | |

### 5.2 Historical analogy
Find a historical industry-chain investment theme similar to this one and analyze how it ended:
- What was the analogous industry?
- Who was the eventual winner? (Upstream / midstream / downstream?)
- Did most investors make money or lose money?
- What does it imply for the current industry?

### 5.3 Bias self-check
- Narrative bias: is the story too perfect?
- Anchoring: are you anchored on recent price gains?
- Herding: is it because "everyone is buying"?

---

## Step 6: Civilization-Trend Judgment (Li Lu Framework)

- Is the underlying trend this industry rests on a "civilization-level paradigm shift" or a "passing fad"?
- What is the closest historical technology-revolution analogy?
- What is the endgame of this industry in 10-20 years?
- In the industry chain, which link is most likely to produce a "winner-takes-all"?
- Which link is most likely to be disrupted?

---

## Step 7: Portfolio Allocation Recommendations

### 7.1 Recommended portfolio
Output in the following structure:

| Tier | Weight | Stocks | Industry-chain link | Core logic |
|------|---------|------|---------|---------|
| **Core position** | 50-60% of theme allocation | | | Most certain, widest moat |
| **Satellite position** | 25-35% of theme allocation | | | More elasticity, slightly less certainty |
| **Option-like position** | 5-15% of theme allocation | | | High risk / high return, can go to zero |
| **ETF alternative** | Can replace all of the above | | | The "lazy option" for those who do not want to pick stocks |

### 7.2 Buy / sell signals

| Signal type | Specific conditions |
|---------|---------|
| Add signal | |
| Trim signal | |
| Exit signal | |

### 7.3 Theme allocation cap
Based on the certainty and risk of the investment logic chain, recommend the maximum percentage of the total portfolio this theme should occupy.

---

## Step 8: Comprehensive Decision Memo

### Industry scorecard

| Dimension | Conclusion | Confidence |
|------|------|--------|
| Investment logic chain (verification level) | | |
| Best link (Duan Yongping's "right business") | | |
| Widest moat (Buffett) | | |
| Biggest risk (Munger) | | |
| Civilization-trend positioning (Li Lu) | | |
| Overall valuation level | | |

### Four-master simulated commentary
Use quote formatting to simulate the four masters' commentary on this industry's investment opportunity.

---

## Output Requirements

1. All analysis must be backed by data, with data sources cited
2. Present key data in Markdown tables
3. Show the industry-chain panorama as a text diagram in a code block
4. Analyze at least 2-3 leading companies per link
5. Scan the US-listed universe as completely as possible (US listings only — see Scope above)
6. Write the final complete report to `~/[industry-name]-industry-chain-investment-research-report.md`
7. Conclusions must be explicit, giving specific stocks, weights, and price ranges
8. Each analysis module ends with the corresponding master's "follow-up question"

## Data Spot-Check (Release Gate)

After writing the report, run a data spot-check; only publish if it passes:

```bash
# Step 1 — Extract the spot-check list (15% random sample)
python3 tools/report_audit.py extract \
  --report <report file path>

# Step 2 — Fetch each item from a reliable source (see skills/financial-data.md)

# Step 3 — Output the release / reject verdict
python3 tools/report_audit.py verdict \
  --results '<completed JSON>' \
  --report <report file name>
```

**[Release]** All pass → report can be published; **[Reject]** Any fail → fix and re-check.

## Merged from industry-funnel (2026-11-27)

**Purpose:** A screening funnel that narrows a whole industry universe down to 3 final picks, complementing industry-research (which maps the value chain panorama). Use industry-research first to see the landscape, then this funnel to select names. Restrict the scan to US listings for MyStockApp (the source also scanned A-shares/HK/unlisted names — out of scope).

**Funnel structure:**
1. **Full-market scan (30–60 names):** union of (A) most actively traded, (B) top gainers over 30/90 days, (C) top 30 by market cap in the industry. Flag names with <30% revenue exposure to the theme as non-pure plays.
2. **Coarse screen (≤10 names):** 5 hard value criteria — reasonable PE (PEG < 1.5 allowed for high growth), ROE > 15% or improving trend, operating cash flow positive and >70% of net profit, debt ratio < 60%, moat rating ★★★ or higher. All 5 pass → keep; 4 pass + 1 near → keep flagged; fewer → drop with a recorded reason.
3. **Detailed analysis (≤10 names, 300–500 words each):** business model in one sentence, financial quality, moat depth, top 3 risks, valuation snapshot, whether it advances to the final 3.
4. **Final 3 — four-master deep dive (800–1200 words each):** Duan Yongping (business essence), Buffett (moat depth, 10-year durability, margin of safety), Munger (failure modes, worst case, why smart people would not buy), Li Lu (civilization-level trend positioning, 10–20 year endgame). Pick the 3 for portfolio complementarity: at least 1 high-certainty/low-elasticity (core), 1 medium-certainty (growth), optionally 1 high-elasticity/high-risk (option-like). Never pad to 3 if only 2 qualify.

**Output:** Final-3 combination table (company, type, rating, suggested weight, core logic, key risk), ETF alternative (1–3 related ETFs), industry position judgement, information-completeness self-rating (A/B/C per dimension), and a list of data points still to verify.

**Bias guardrails:** Do not favour large caps just because more is written about them; do not let report length rank companies; distinguish real AI revenue share from AI story share; record a drop reason for every eliminated name — no black-box filtering.
