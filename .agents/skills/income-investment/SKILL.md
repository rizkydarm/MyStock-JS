---
name: income-investment
description: "AI Berkshire skill: Income Investment: Durable and Opportunistic Distribution Analysis. Source: skills/income-investment.md."
---

## Adapter note

This skill is written for use by the agent in your harness.

- Treat `$ARGUMENTS` as the user's request in the current session.
- When the source mentions harness-specific surfaces such as subagents, web search, shell commands, or file tools, use the closest capability available in this session: subagents when available, web search when needed, shell commands for local tools, and normal file edits for workspace files.
- Use shared project tools from `tools/` in this repository. Prefer running commands from the repository root with paths like `python3 tools/financial_rigor.py ...`; if the current thread starts outside the repo, locate the actual checkout path first instead of assuming a fixed home-directory path.
- Before starting research, run the `date` command to confirm today's date; treat it as the baseline for "latest" data and state the data cutoff date in the report header. Never assume the current date from training data.
- Preserve the research quality rules from `AGENTS.md`: cross-check financial data, use exact arithmetic tools for valuation/math, and clearly label uncertainty and source gaps.

# Income Investment: Durable and Opportunistic Distribution Analysis

Analyze `$ARGUMENTS` to answer:

> Can this company produce sufficiently durable and attractive distributable income to justify a portfolio role, either as a long-term income conviction or as an opportunistic yield position?

Never treat a high displayed yield as evidence of a good opportunity. This workflow is for learning and research, not personalized investment advice.

## Input

Use this command form:

```text
/income-investment "<company or ticker>" [mode=new|existing] [role=core-income|opportunistic-income|unspecified] [quantity=...] [cost_basis=...] [portfolio_weight=...] [target_yield=...] [tax_residence=...] [portfolio_file=...] [horizon=...]
```

The company or ticker is required. All other fields are optional. Accept equivalent natural-language input. Do not invent missing values: mark them `Unknown` or `Not calculable` and state the consequence. In particular, do not estimate net income without the tax residence, account type, applicable treaty, and confirmed withholding treatment.

## Related Workflows

Use or refer to existing workflows instead of reproducing them:

| Need | Workflow |
|---|---|
| Verified financial data and cross-source reconciliation | `financial-data` |
| Full general fundamental research | `investment-research` |
| Final pre-purchase decision | `investment-checklist` |
| Portfolio fit, concentration, and sizing | `portfolio-review` |
| Post-decision monitoring | `thesis-tracker` |
| Update after reported results | `earnings-review` |
| Rapid analysis of a discrete event | `news-pulse` |

`income-investment` owns the income-specific decision. It must not silently override a current `portfolio-review` conclusion.

## Research Discipline

1. Run `date` before research. Put the data cutoff date in the report header.
2. Prefer annual and interim reports, earnings releases, investor documents, regulatory filings, official releases, and official exchange data, in that order. Use secondary sources only to fill gaps and label them as secondary.
3. Apply `skills/financial-data.md`: verify decision-critical financial data with at least two independent sources when available and flag discrepancies above 1%.
4. Date or period-label every time-sensitive figure. Separate every material statement as **Verified fact**, **Estimate**, **Assumption**, or **Analytical judgment**.
5. Use `python3 tools/financial_rigor.py` for exact payout, yield, valuation, market-cap, portfolio-income, and scenario arithmetic. Never rely on mental arithmetic for a decision-sensitive result.
6. After saving the report, run the `tools/report_audit.py extract` and `verdict` workflow. A report that fails audit is a draft, not publishable research.

## Execution Workflow

### 1. Parse the Request and Establish Data Quality

- Resolve the security, listing, currency, distribution currency, mode, desired role, and optional portfolio inputs.
- State which gross-income, net-income, yield-on-cost, portfolio contribution, and after-trade calculations are possible.
- Rate evidence quality `A` (complete primary material), `B` (partial primary material), or `C` (mostly secondary/incomplete). Materially insufficient fundamentals trigger the `INSUFFICIENT DATA` gate.

### 2. Understand the Distribution

Cover at least five years when available:

- frequency; ordinary, special, or variable status; payment currency;
- annual dividend per share and total distributions;
- counts of increases, holds, cuts, and suspensions;
- dividend CAGR, with the exact period and treatment of special dividends;
- indicative announcement, ex-dividend, record, and payment dates.

Explain that waiting for the ex-dividend date is not a free gain: the share price theoretically adjusts by the distribution. The calendar may inform execution timing, but must never justify buying a weak company or delaying a necessary sale.

### 3. Trace the Cash Available for Distribution

Analyze net-income payout, free-cash-flow payout, cash flow after necessary investment, cash-flow stability and quality, interest coverage, net debt, debt maturities, refinancing needs, maintenance and growth capex, relevant off-balance-sheet commitments, and buybacks competing with dividends.

Do not mechanically apply an EPS payout ratio across sectors:

| Sector | Required sector measures |
|---|---|
| REIT / SIIC | FFO, AFFO, occupancy, LTV |
| Bank | CET1, distributable earnings, regulatory constraints |
| Insurer | Solvency and capital generation |
| BDC | NII, NAV, non-accruals |
| Resources | Mid-cycle cash flow and variable-distribution policy |
| Telecom / utility | Capex, debt, and FCF coverage |

### 4. Test Quality and Durability

Assess the business model, moat, pricing power, cyclicality, rate/currency/commodity sensitivity, income predictability, capital allocation, management quality, and the ability to maintain the distribution in a downside case. Distinguish accounting profit from repeatable distributable cash.

### 5. Value the Income Stream

Analyze current yield, historical average yield, appropriate sector multiples, FCF yield, a reasonable intrinsic-value range, margin of safety, and combined price-decline/dividend-cut scenarios. Yield on cost is retrospective information only and never a reason to keep a position.

### 6. Calculate Usable Income

Only when inputs support it, calculate annual gross dividend, gross dividend per payment frequency, known source withholding, estimated net income, contribution to portfolio income, and annual income after the proposed trade. If tax or account information is incomplete, show gross income and explain exactly why net income is not calculable. Label treaty rates and tax treatments with jurisdiction, account assumptions, and effective date.

### 7. Check Portfolio Fit

If a portfolio is provided:

- determine current and proposed weight;
- examine sector and geographic concentration, duplicated risks, and income dependence on one industry;
- distinguish capital diversification from dividend diversification;
- read the latest relevant `portfolio-review` report when available.

If conclusions diverge, show both conclusions, explain why, and separate company quality from allocation fit. A sound income security may still merit `HOLD – DO NOT ADD`, `REDUCE`, or `WATCHLIST` because of portfolio concentration.

When data permit, show expected gross income by month. Never recommend an inferior company to fill an empty month; quarterly payers can be combined to create monthly cash flow without requiring monthly payers.

### 8. Build Three Scenarios

Provide base, adverse, and severe cases. Each must state operating assumptions, distributable cash flow, payout coverage, balance-sheet/refinancing effect, dividend outcome, and valuation implication. The adverse and severe cases must explicitly test a dividend cut rather than assuming the dividend is fixed.

## Classification, Gates, and Verdict

First classify the income profile:

- **Conviction + durable income**: quality business, sustainable and potentially growing dividend, plausible long holding period.
- **Opportunistic income**: temporary yield or discount with explicit entry, monitoring, holding-period, and exit rules.
- **Yield trap**: recurring lack of coverage, incompatible leverage/investment needs, structural decline, or yield driven mainly by a falling price.
- **Unsuitable for income**: no meaningful distribution, marginal yield, insufficient evidence, or shareholder returns primarily delivered another way.

Use this qualitative scorecard; do not calculate a numeric average:

| Dimension | Rating (`Strong`, `Adequate`, `Weak`, `Critical`, `Unknown`) | Evidence |
|---|---|---|
| Business quality | | |
| Cash-flow visibility | | |
| Dividend coverage | | |
| Balance-sheet strength | | |
| Distribution history | | |
| Dividend growth potential | | |
| Valuation | | |
| Cyclicality | | |
| Cut risk | | |
| Portfolio fit | | |

Check these blocking gates before the verdict:

- recurring uncovered distribution;
- critical debt or refinancing risk;
- structural business deterioration;
- insufficient fundamental data;
- material governance or integrity concern.

A failed safety, debt, deterioration, or integrity gate overrides the scorecard and normally requires `REJECT / YIELD TRAP` (or `REDUCE` for an existing position when immediate disposal cannot be concluded from available portfolio facts). The insufficient-data gate requires `INSUFFICIENT DATA`. Do not use a score to offset a failed gate.

Return exactly one verdict:

- `CORE INCOME`
- `OPPORTUNISTIC INCOME`
- `WATCHLIST`
- `HOLD – DO NOT ADD`
- `REDUCE`
- `REJECT / YIELD TRAP`
- `INSUFFICIENT DATA`

For the verdict provide: possible portfolio role, primary reason, primary risk, entry conditions, a position-size range to study (never universally suitable), reinforcement conditions, reduction/exit criteria, monitoring indicators, and confidence. Do not give a firm personalized recommendation when portfolio, tax, or risk-tolerance information is insufficient.

## Required Report Format

Use these headings exactly once and avoid repeating the same analysis:

1. Executive summary
2. Verdict and category
3. Possible portfolio role
4. Business and source of distributed cash
5. Dividend history and calendar
6. Distribution coverage and safety
7. Balance sheet and refinancing
8. Income growth
9. Valuation and margin of safety
10. Tax and currency
11. Portfolio fit
12. Scenarios: base, adverse, severe
13. Dividend-cut risks
14. Purchase or reinforcement conditions
15. Reduction or sale conditions
16. Monitoring table
17. One-sentence conclusion
18. Sources and data quality

Save the result to `reports/{company}-income-investment-{YYYYMMDD}.md`, using a filesystem-safe company identifier. Include the scorecard and blocking-gate result in section 2, the monthly income calendar in section 11 when calculable, and source title, issuer/publisher, publication date, accessed date, reporting period, URL, and primary/secondary label in section 18.

## Release Audit

```bash
python3 tools/report_audit.py extract --report reports/{company}-income-investment-{YYYYMMDD}.md
# Verify every extracted item against reliable sources, then:
python3 tools/report_audit.py verdict --results '<verified JSON>' --report {company}-income-investment-{YYYYMMDD}.md
```

Fix failed items and repeat the audit. Clearly retain unresolved gaps and lower confidence rather than filling them with assumptions.

## Merged from kanchi-dividend-review-monitor (2026-11-27)

**Purpose:** Monitor dividend holdings for abnormal risk signals and route them into a human review queue. Automation is anomaly detection only — never auto-sell on machine triggers; always create WARN/REVIEW evidence for human confirmation first.

**When to use:** Daily/weekly/quarterly anomaly detection for dividend holdings; forced-review queueing; 8-K/governance keyword scans tied to portfolio tickers; periodic dividend risk checks.

**State machine:** OK (no action) / WARN (add to next check cycle, pause optional adds) / REVIEW (immediate human review ticket + pause adds). Triggers T1–T5: T1 dividend cut/suspension (daily), T2 coverage deterioration (quarterly), T3 proxy credit stress (weekly), T4 SEC filing keyword scan — 8-K oriented, e.g. Item 4.02, non-reliance, restatement, material weakness, SEC investigation, subpoena, going concern, auditor resignation, internal control (daily), T5 structural decline scoring (quarterly). If multiple triggers fire, keep all findings for the audit trail and escalate to the highest severity only. A flat dividend (latest regular = prior regular) is a WARN for cadence confirmation only — many quarterly payers repeat the same dividend between annual raises; do not imply a cut without T1–T5 evidence.

**Workflow:** (1) Normalize per-ticker input JSON (dividend points, coverage fields — FCF/FFO/NII, dividends paid, ratio history — balance-sheet trends, filing text snippets, operations trends). (2) Run the rule engine to map each ticker to OK/WARN/REVIEW. (3) Prioritize and deduplicate. (4) For each REVIEW ticker, generate a human review ticket with trigger IDs and evidence, suspected failure mode, and required manual checks. Output: queue JSON with summary counts and ticker-level findings, a Markdown dashboard for triage, and the list of immediate REVIEW tickets.

**SEC guardrail:** Use a compliant User-Agent (name + email), caching and throttling, and respect SEC fair-access guidance. When filing snippets are empty, enumerate recent 8-K/8-K/A filings via SEC submissions data and scan the primary documents for the T4 keyword family; record the scan window and hit count. "No keyword hits" is a narrow T4 scan result, not a full governance clearance.

## Merged from kanchi-dividend-sop (2026-11-27)

**Purpose:** A repeatable 5-step dividend operating procedure for US stocks (Kanchi-style), adapted for US equities. Safety and repeatability over yield chasing. NOTE: the source's pullback limit-order entry planning (Step 5 order splitting) is NOT carried over — MyStockApp v1 has no live trading; use only the screening, safety, valuation, and memo parts below.

**Workflow:** (1) Define the mandate first: objective (current income vs dividend growth), max positions and position-size cap, allowed instruments, account-type context. (2) Build a quality-biased universe: core bucket (long dividend-growth names, Dividend Aristocrats style) and satellite bucket (higher-yield sectors — utilities, telecom, REITs — kept separate). (3) Step 1 yield filter: use the *regular forward yield* (latest declared regular dividend × cadence-implied frequency / price) — never TTM (it lags raises and bundles specials). Profile floors: income-now 4.0% / balanced 3.0% / growth-first 1.5%. Trap controls: special dividend → exclude specials; variable policy → FAIL; cut/suspension → FAIL; freeze → HOLD-REVIEW; near-floor (±0.20pp) + unconfirmed dividend → STEP1-RECHECK, never a hard FAIL. (4) Step 2 growth and safety — sector-dispatched: always compute the payout triad (GAAP-EPS, Adjusted-EPS, FCF payout); verdict uses Adjusted-EPS + FCF (consumer) or the sector module (banks: CET1/distributable earnings; utilities: FFO/debt + allowed ROE + rate case — negative FCF is not an auto-FAIL for regulated utilities). Adjusted-EPS unavailable → cap at HOLD-REVIEW, never a silent PASS. GAAP↔Adjusted divergence >25% → one-off flag. Merger completed within 4 quarters → force the adjusted path or HOLD-REVIEW. (5) Step 3 valuation with US sector mapping: financials PER×PBR; REITs P/FFO or P/AFFO; asset-light sectors forward P/E + P/FCF + historical range. Always report which method was used. (6) Step 4 one-off event filter: reject/downgrade names whose recent profits rely on asset-sale gains, litigation settlements, tax spikes, or repeated "non-recurring" adjustments — record one-line evidence per FAIL. Step 4b forward structural-event scan (issuer IR → SEC filing → exchange/company deck → reputable wire): only a major structural event (transaction >10% of market cap, issuance >10–20%, leverage +0.5× EBITDA, control/listing/HQ change, merger-of-equals/RMT/spin-off/large asset sale, dividend/rating/leverage-policy change) caps the verdict at HOLD-REVIEW; minor bolt-ons are a CAUTION note only; a failed/skipped scan on a triggered name → HOLD-REVIEW and blocked, never silently skipped.

**Outputs:** Screening table with verdict tiers (CLEAN-PASS, PASS-CAUTION, CONDITIONAL-PASS, HOLD-REVIEW, STEP1-RECHECK, FAIL) with evidence per row; a one-page underwriting memo with a provenance block (price/dividend/payout/event sources, unresolved blockers); run context (profile, yield floor, safety bias, universe source) so results from one run are never silently reused in another. Cadence: weekly 15-min dividend/news check, monthly 30-min screening refresh, quarterly 60-min deep safety review.

**Guardrails:** Never issue a blind buy call without Steps 4/4b and safety checks; never treat high yield as value before validating coverage; keep assumptions explicit — missing data means fail-safe HOLD-REVIEW, never a silent PASS.
