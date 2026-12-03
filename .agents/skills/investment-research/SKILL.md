---
name: investment-research
description: "AI Berkshire skill: Investment research: Buffett-Munger-Duan Yongping-Li Lu four-master comprehensive analysis framework. Source: skills/investment-research.md."
---

## Adapter note

This skill is written for use by the agent in your harness.

- Treat `$ARGUMENTS` as the user's request in the current session.
- When the source mentions harness-specific surfaces such as subagents, web search, shell commands, or file tools, use the closest capability available in this session: subagents when available, web search when needed, shell commands for local tools, and normal file edits for workspace files.
- Use shared project tools from `tools/` in this repository. Prefer running commands from the repository root with paths like `python3 tools/financial_rigor.py ...`; if the current thread starts outside the repo, locate the actual checkout path first instead of assuming a fixed home-directory path.
- Before starting research, run the `date` command to confirm today's date; treat it as the baseline for "latest" data and state the data cutoff date in the report header. Never assume the current date from training data.
- Preserve the research quality rules from `AGENTS.md`: cross-check financial data, use exact arithmetic tools for valuation/math, and clearly label uncertainty and source gaps.

# Investment Research: Buffett-Munger-Duan Yongping-Li Lu Four-Master Comprehensive Analysis Framework

Conduct systematic investment research analysis on $ARGUMENTS.

**Scope:** US-listed stocks and ETFs only (NYSE / NASDAQ / NYSE American).

**Data:** Yahoo Finance via `yfinance` for prices, quotes, fundamentals, and earnings — no API key required. Cross-check decision-critical figures against the company's annual report / SEC filing (at least two independent sources; flag discrepancies above 1%). Do NOT use macrotrends, stockanalysis, aastocks, or other non-Yahoo data aggregators.

## Research Framework

Based on the methodologies of the four investment masters Buffett, Munger, Duan Yongping, and Li Lu, execute the research in the following seven modules in order:

### Prerequisite Step: AI Research Bias Awareness (mandatory)

Before starting research, assess the company's "AI researchability" and identify potential data bias:

**Information richness rating**:
| Grade | Characteristics | AI research trap | Response |
|------|------|-----------|---------|
| A (information-rich) | Listed for many years, broad broker coverage, dense media coverage | Consensus too strong; AI output converges on market pricing, limited alpha | Focus on contrarian checks: why would a smart person not buy? What risk is being ignored? |
| B (moderate information) | Listed 1-3 years, limited coverage, some data must be estimated | AI may fill gaps with "reasonable guesses" that look complete but are false certainty | Label the confidence of every estimated figure; distinguish "evidence-based estimate" from "made-up filler" |
| C (information-scarce) | Newly listed / obscure stock / emerging market, almost no coverage | AI becomes overly conservative from lack of material and mistakes "unclear" for "bad" | Use the first-principles method below to extract the business essence from limited information |

**First-principles research method for grade-C companies**:
When public material is insufficient, do not try to patch together a report that "looks complete" — focus on these underlying questions instead:
1. Who are the customers? Why do they pay? Do they have alternatives?
2. What drives repeat purchases — habit, lock-in, or continuously creating new value?
3. Could a competitor replicate this business with $10 billion?
4. What key decisions has management made? What judgment and values do those decisions reflect?

**Bias self-check list** (stay alert throughout the research):
- [ ] Is my feeling of "certainty" coming from the business essence, or from the amount of material?
- [ ] If this company's material were cut in half, would my conclusion change?
- [ ] Does the AI output closely match the market consensus? If so, where is my information advantage?
- [ ] Is there a possibility being underestimated that "public material is scarce but the business essence is excellent"?

Write the information-richness rating at the start of the report, and note the difference between "AI research confidence" and "actual investment certainty" in the final conclusion.

### Step 1: Data Collection

> **Data source rule**: See `skills/financial-data.md`. All financial data must come from two independent sources; discrepancies >1% must be flagged.
> - US stocks: Yahoo Finance via `yfinance` (primary) + company annual report / SEC filing (second source)

Use subagents in your harness to collect the following data from the web:

1. Revenue structure: segment revenue, growth, and gross margin for the latest fiscal year and the last 4 quarters
2. Financial indicators: revenue, net profit, gross margin, operating margin, free cash flow, and cash reserves over the last 5 years
3. Competitive landscape: market share and comparison with main competitors
4. Business model and moat: source of core competitive advantage
5. Technology capability: core technology stack, R&D spending
6. Management: founder / CEO background, shareholding ratio, record of key decisions
7. Industry outlook: TAM (total addressable market), growth forecasts
8. Risk factors: geopolitics, regulation, supply chain, etc.
9. Current valuation: market cap, P/E, P/S, PEG, EV/Revenue
10. Core bull and bear arguments

#### Data Cross-Validation (mandatory, using the financial-rigor tools)

After data collection, **you must call `tools/financial_rigor.py` to programmatically verify key data** and eliminate LLM mental-arithmetic errors.

**Data points that must be verified**:
- Total shares outstanding (confirm from at least 2 sources: Yahoo Finance and the company's annual report / SEC filing)
- Current price and market cap (**manually calculate price × total shares and compare with the reported market cap to prevent unit errors**)
- Latest fiscal year revenue and net profit (confirm from the company annual report + at least 1 third-party source)
- Cash reserves and net cash (cash + short-term investments − total debt; watch for differences in definition)
- Management shareholding ratio (distinguish economic interest from voting rights; watch for dual-class share structures)

**Mandatory verification steps (call the tools via shell)**:

Step 1 — Market-cap check (exact decimal arithmetic, not floating point):
```bash
python3 tools/financial_rigor.py verify-market-cap \
  --price {price} --shares {total shares outstanding} --reported {reported market cap} --currency {currency}
```

Step 2 — Key data multi-source cross-validation:
```bash
python3 tools/financial_rigor.py cross-validate \
  --field {field name} --values '{"source 1": value, "source 2": value}' --unit {unit}
```
Run separately for revenue, net profit, and cash reserves.

Step 3 — Valuation metrics exact check (P/E / P/B / ROE / FCF Yield, etc.):
```bash
python3 tools/financial_rigor.py verify-valuation \
  --price {price} --eps {EPS} --bvps {book value per share} --fcf-per-share {FCF per share} --dividend {dividend per share}
```

**Verification rules**:
1. Every key data point must have at least 2 independent sources
2. When sources disagree, prefer the company annual report / exchange data and note the reason for the difference
3. **All data involving calculation must be verified with tools; LLM mental arithmetic is forbidden**
4. Embed tool outputs directly in the report appendix "Key Data Cross-Validation Record"
5. If a tool reports ❌ excessive deviation, investigate the cause before continuing the analysis

**Common error prevention**:
- Market-cap units: USD billions vs USD millions — easy to drop or add a zero
- FCF definition: different sources may define capex differently (whether leases, acquisitions, etc. are included)
- Debt definition: whether operating lease liabilities are included
- Shareholding ratio: for dual-class companies, economic interest ≠ voting rights

### Step 2: Business Essence Analysis — Duan Yongping's "Right Business"

Analysis points:
- Define the essence of this business in one sentence
- Revenue structure breakdown (chart)
- 5-year profitability trend (chart)
- Business model canvas: one-time sale vs subscription / repeat purchase? Hardware vs software vs platform?
- Ecosystem stickiness / customer lock-in strength
- Gross margin level vs peers, explaining why it is high / low
- Operating leverage analysis
- **Duan Yongping-style follow-up question**: What is good about this business? If you could only use one sentence to describe it, what would it be?

### Step 3: Moat Assessment — Buffett's "Economic Moat"

Verify each of the five moat types:

| Moat type | Verification method |
|-----------|---------|
| Brand / pricing power | Can it raise prices without losing sales? |
| Switching costs | How high is the cost for a customer to move to a competitor? |
| Network effects | Does the product get better as more users join? |
| Scale effects | How large is the cost advantage from scale? |
| Technology / patent barriers | How many years ahead is the technology? Can it be copied? |

Analyze the moat trend: did it widen or narrow over the last 5 years? Forecast for the next 5 years.

**Buffett-style follow-up question**: Will this moat still be there in 10 years? What could destroy it?

### Step 4: Inverse Thinking and Risk List — Munger's "Invert, Always Invert"

- List "all the ways this company could fail" (table: path / probability / impact)
- Historical analogy: find companies that were in a similar position in history — how did they end up?
- Cross-disciplinary analysis: cross-validate with models such as network-effect theory, technology adoption curves, and competitive game theory
- Bias self-check: narrative bias, anchoring, survivorship bias
- Collect the core bear arguments

**Munger-style follow-up question**: Where am I most likely to be wrong? Why would a smart person not buy / short this company?

### Step 5: Management Assessment — Duan Yongping's "Right People" + Buffett's "Management Integrity"

- CEO / founder key-decision review (table: date / decision / outcome / rating)
- Capital allocation ability: R&D return, M&A success rate, buyback timing
- Shareholder-interest alignment: management shareholding, compensation structure, selling record
- Organizational capability: team stability, key-person risk
- Corporate culture characteristics

**Duan Yongping-style follow-up question**: If the CEO retired, could this company stay competitive?

### Step 6: Industry and Civilization Trends — Li Lu's "Civilization Evolution Framework"

- Judge whether the industry is in a "civilization-level paradigm shift"
- Historical technology-revolution analogies (steam engine / electricity / internet / AI)
- TAM growth curve and ceiling analysis
- The company's position in the industry value chain
- Technology-route risk
- Customer / supplier concentration analysis

**Li Lu-style follow-up question**: Looking back from 20 years from now, is this company "the Standard Oil of this era" or "a flash-in-the-pan 3Com"?

### Step 7: Valuation and Margin of Safety — Buffett's "Intrinsic Value" + Duan Yongping's "Right Price"

- Current market pricing (key valuation metrics table) — **must be verified with tools**
- Reverse DCF: what growth expectations are implied by the current price?
- Three-scenario valuation — **must be calculated precisely with tools; mental arithmetic is forbidden**:
```bash
python3 tools/financial_rigor.py three-scenario \
  --price {price} --eps {EPS} --shares {total shares outstanding in billions} \
  --growth {optimistic growth} {neutral growth} {pessimistic growth} \
  --pe {optimistic PE} {neutral PE} {pessimistic PE} --years 3 --currency {currency}
```
- Comparison with its own historical valuation
- Comparison with peer valuations

**Duan Yongping-style follow-up question**: If the stock market closed tomorrow for 5 years, would you be willing to hold at this price?

### Step 8: Comprehensive Decision Memo

Summary table:

| Dimension | Conclusion | Confidence |
|------|------|--------|
| Business quality (Duan Yongping) | | |
| Moat (Buffett) | | |
| Management (Duan Yongping + Buffett) | | |
| Biggest risk (Munger) | | |
| Civilization trend (Li Lu) | | |
| Valuation (Buffett + Duan Yongping) | | |

Final decision table:

| Strategy | Recommendation |
|------|------|
| For non-holders | |
| For holders | |
| Sell signal | |
| Add signal | |

Simulated commentary from the four masters (in quote format).

## Output Requirements

1. All analysis must be backed by data, with data sources cited
2. Use Markdown tables to present key data
3. Each module must end with the corresponding master's "follow-up question"
4. Write the final complete report to `~/[company-name]-investment-research-report.md`
5. Conclusions must be explicit — do not dodge giving a buy / watch / avoid recommendation
6. The valuation section must give a specific price range
7. **The report must open** with the "information richness rating" (A/B/C) and an "AI research limitations statement"
8. **The report must close** by distinguishing "AI analysis confidence" from "investment certainty" — the former depends on the amount of material, the latter on the business essence. State clearly which conclusions rest on sufficient data and which rest on reasoning from limited information
9. If the company is grade C (information-scarce), the end of the report must list a "questions needing first-hand verification" list — suggesting the reader supplement the AI's blind spots through field research, product trials, supply-chain interviews, etc.

## Data Spot-Check (Release Gate)

After writing the report to a file, you **must** run a data spot-check; only publish if it passes:

**Step 1 — Extract the spot-check list (15% random sample):**
```bash
python3 tools/report_audit.py extract \
  --report <report file path>
```
Outputs a JSON template, each item containing `fetched_value` (to fill in).

**Step 2 — Fetch and verify:**
For each data point in the list, fetch figures from reliable sources per the `skills/financial-data.md` rules
(US stocks: Yahoo Finance via `yfinance` + company annual report / SEC filing),
and fill in `fetched_value` / `fetched_source` / `fetched_value2` / `fetched_source2`.

**Step 3 — Output the verdict:**
```bash
python3 tools/report_audit.py verdict \
  --results '<completed JSON>' \
  --report <report file name>
```

- **[Release]**: All spot-check points deviate ≤ 1% → report can be published
- **[Reject]**: Any point deviates > 1% → fix the corresponding data and re-check until it passes

## Merged from investment-memo-craft (2026-11-27)

**Purpose:** A writing and layout overlay for turning investment research into a decision-ready report. It does not replace data rules, primary-source checks, valuation tools, or report audit tooling — apply it after the research is done, to structure the output.

**Core workflow:** (1) Open with context (research date, price, market cap, valuation, one-sentence thesis) and reserve the full decision for after the evidence — put the recommendation, investor-specific actions, and price bands near the end. (2) Build the operating map first: revenue structure, segment economics, unit drivers, 3–5 year trends, pricing mechanism, lock-in, cost structure, reinvestment needs. (3) Compress the business essence into one memorable sentence (who pays, why, what is scarce, what repeats). (4) Make the moat falsifiable: score by source (brand/pricing, switching cost, network effect, scale, cost advantage, regulation, scarcity, technology) and state what can destroy it. (5) Do real inverse thinking: failure paths with probability/impact/observable indicators, the strongest bear case in a short seller's language, and the most likely analytical mistake. (6) Judge management through capital allocation history (acquisitions, divestitures, buybacks, dividends, leverage, pivots) and incentives (insider ownership, compensation, related-party transactions). (7) Connect industry trend to value capture: distinguish civilization-level trend from company-level economics, and say who captures the profit pool. (8) Convert valuation into action: current multiples, reverse-DCF intuition, scenario valuation, price bands, add/trim/sell signals, and what would change the thesis. (9) Close with a decision memo: summary table by quality/moat/management/risk/trend/valuation, distinct advice for empty-handed investors vs holders, and a clear separation of AI analysis confidence from actual investment certainty.

**Style standards:** Concrete numbers and mechanisms over adjectives; tables when they reduce cognitive load; one-sentence conclusions labelled; explicit +/− signs on growth rates and return ranges; never hide behind "wait and see" without naming the price or event that would change the recommendation. Default report order: bias awareness → core data overview → business essence → moat → inverse thinking/risks → management → industry trend → valuation/margin of safety → final decision and action list → confidence vs certainty → sources and audit record.

## Merged from management-deep-dive (2026-11-27)

**Purpose:** A deepening of investment-research's management step (Step 5). Use it when the management score is uncertain (★★★ or below) or management is the core investment logic. Guiding idea: "buying a stock is buying the people" — track whether management's words match their deeds.

**Workflow:** (1) Identify key people (CEO/chair, CFO, founder, controlling shareholder) with tenure, background, and shareholding; distinguish who actually decides from who holds the title. (2) CEO circle of competence: past 5 years of public statements vs actual outcomes (prediction accuracy table); execution ability (promises kept, talent, crisis handling, speed of correction). (3) Integrity — the most important dimension: promise-vs-delivery tracking over 3 years (delivery rate >80% excellent, 60–80% adequate, 40–60% worrying, <40% serious problem); behaviour in hard times (communicate or hide, own it or blame externals); attitude to shareholders, employees, customers, suppliers, regulators. (4) Capital allocation record over 5 years, scored 1–5 per dimension: M&A discipline, buyback timing (buy low, stop high), dividend rationality, new-business investment success and stop-loss discipline, cash management. (5) Governance: dual-class shares, founder control, VIE structure, independent directors, insider selling, pay reasonableness, related-party transactions. (6) Side verification: employee reviews, customer/supplier feedback, industry reputation. (7) Key-person scenario: would the company run normally if the CEO left tomorrow? Is the moat person-dependent or system-dependent?

**Scoring:** Weighted composite — integrity 35%, strategy & execution 25%, capital allocation 25%, governance 15%. The "buy the person" test: is this person honest? capable? would you trust them with your money for 10 years? All three yes = ★★★★★; first one no = ★ (do not invest). Integrity is a veto — capability gaps can be learned, character problems cannot.
