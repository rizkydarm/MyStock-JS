---
name: thesis-tracker
description: "AI Berkshire skill: Investment thesis tracking: a post-purchase discipline system. Source: skills/thesis-tracker.md."
---

## Codex adapter note

This skill is generated from `skills/thesis-tracker.md` so Claude Code and Codex users share one canonical workflow.

- Treat `$ARGUMENTS` as the user's request in the current Codex thread.
- When the source mentions Claude-only surfaces such as Task, Agent, WebSearch, Bash, Read, or Write, use the closest Codex capability available in this session: subagents when available, web search when needed, shell commands for local tools, and normal file edits for workspace files.
- Use MyStockApp's built-in CLI tools (`uv run python -m agent.tools.cli ...`, e.g., `issuer`, `fundamentals`, `financials`, `sec_filings`, `dcf`, `ratios`, `thesis_create`, `thesis_list`, `thesis_transition`, `research_report`) from the repository root (`/Users/rizkydarm/Projects/MyStock`).
- Before starting research, run the `date` command to confirm today's date; treat it as the baseline for "latest" data and state the data cutoff date in the report header. Never assume the current date from training data.
- Preserve the research quality rules from `AGENTS.md`: cross-check financial data, route all arithmetic through `agent/compute/` / `agent.tools.cli`, store persisted theses in `data/db/theses.db` and markdown reports in `data/artifacts/research/` (via `research_report`), keep `real_portfolio.db` and `paper_dca.db` strictly isolated, make zero direct LLM API calls (`D5`), and clearly label uncertainty and source gaps.

# Investment Thesis Tracking: A Post-Purchase Discipline System

Run an investment-thesis tracking check on $ARGUMENTS.

**Supported input formats**:
- `Company name` — create an investment thesis on first use, run a tracking check on later uses
- `Company name create thesis` — force re-creation of the investment thesis
- `Company name quarterly check` — run a thesis check based on the latest earnings report

> "Buying is only the beginning. The real work is the continuous tracking while you hold." — Li Lu
>
> "When the facts change, I change my mind. What do you do?" — Keynes

## Design Philosophy

Most investors' process is: research → buy → pray. Without systematic post-purchase tracking, this leads to:
- Not selling when you should sell ("wait a little longer, it will come back")
- Panic-selling when you should not sell ("it fell 20%, did I get it wrong?")
- Forgetting why you bought in the first place ("what did I buy this for, again?")

What Buffett and Li Lu do is: **write down the sell conditions before buying**. Then check every quarter whether the thesis is still intact.

## Execution Flow

### Step 1: Determine the Operation Mode

Check `data/db/theses.db` (via `uv run python -m agent.tools.cli thesis_list --json '{"ticker":"..."}'`) or whether an investment thesis for the company already exists under `data/artifacts/research/`:
- If none exists → enter **Create Thesis** mode
- If one exists → enter **Tracking Check** mode
- If none is found but the user says one exists → ask for the file path

---

## Mode A: Create an Investment Thesis

### A0: Data Collection

Use `uv run python -m agent.tools.cli issuer --json '{"symbol":"TICKER"}'`, `financials --json '{"symbol":"TICKER"}'` and `sec_filings --json '{"symbol":"TICKER"}'` to get the current share price, valuation metrics (PE/PB/dividend yield), and core data from the latest earnings report, to fill in the valuation anchor. If a research report already exists under `data/artifacts/research/`, read from it first.

Use `uv run python -m agent.tools.cli dcf --json '{"symbol":"TICKER"}'` / `ratios --json '{"symbol":"TICKER"}'` to verify the valuation data, and use `thesis_create` to write it to `data/db/theses.db` (and persist it to `data/artifacts/research/` via `research_report`).

### A1: Core Thesis (must be written clearly in 200 words or fewer)

The investment thesis must answer these 5 questions, one sentence each:

```
I bought ___ company at $___ because:
1. The essence of this business is ___, and I understand how it makes money
2. Its moat is ___, and it is widening/stable
3. Management is ___, and the reason they are trustworthy is ___
4. The current price is equivalent to a ___ discount to intrinsic value, and the margin of safety comes from ___
5. Even if I am wrong, the downside risk is manageable because ___
```

**If you cannot complete these 5 sentences, the thesis itself has a problem — it means the buy decision was not clear enough.**

### A2: Core Assumptions Checklist

Break the investment thesis down into specific, verifiable assumptions:

| # | Core Assumption | How to Verify | Check Frequency | Current Status |
|---|---------|---------|---------|---------|
| 1 | E.g.: Revenue growth stays at 15%+ | Quarterly revenue growth | Every quarter | 🟢 Holds |
| 2 | E.g.: Gross margin stays at 60%+ | Quarterly gross margin | Every quarter | 🟢 Holds |
| 3 | E.g.: Management keeps buying back shares | Buyback announcements / cash flow statement | Every quarter | 🟢 Holds |
| 4 | E.g.: No competitor breakthrough | Industry data / competitor earnings | Every half year | 🟢 Holds |
| 5 | ... | ... | ... | ... |

Usually 3-7 assumptions. Too few means the thinking was not deep enough; too many means the thesis is not focused enough.

### A3: Red Lines Checklist (triggering any one = must re-evaluate)

| # | Red Line Condition | Severity | Action After Trigger |
|---|---------|---------|-----------|
| 1 | E.g.: Management integrity problem (accounting fraud, related-party transactions) | Fatal | Sell everything immediately |
| 2 | E.g.: Core business revenue declines for 2 consecutive quarters | Severe | Cut position by 50%, re-evaluate |
| 3 | E.g.: Moat clearly breached (competitor gains equal capability) | Severe | Start deep research, consider exiting |
| 4 | E.g.: Regulation fundamentally changes the business model | Severe | Re-evaluate intrinsic value |
| 5 | E.g.: Large-scale management selling (non-scheduled) | Warning | Investigate the reason in depth |

**Duan Yongping**: "There are only three reasons to sell: 1. You discovered you bought the wrong thing; 2. The company's fundamentals changed; 3. You found something better."

### A4: Valuation Anchor

| Metric | At Purchase | Bullish Target | Base Target | Bearish Scenario |
|------|-------|---------|---------|---------|
| Share price | | | | |
| PE | | | | |
| Market cap | | | | |
| Intrinsic value estimate | | | | |
| Margin of safety | | | | |

### A5: Save the Thesis

Write the investment thesis to `reports/{company-name}-thesis.md`, including:
- Creation date
- Purchase price and position size
- Core thesis (5 sentences)
- Core assumptions checklist
- Red lines checklist
- Valuation anchor
- Tracking record table (initially empty)

---

## Mode B: Tracking Check

### B1: Read the Existing Thesis

Read `reports/{company-name}-thesis.md` and load:
- Core thesis
- Core assumptions checklist
- Red lines checklist
- Last check record

### B2: Collect the Latest Data

Use web search to collect:
1. Latest earnings data (if there is a new quarterly/annual report)
2. Recent major events (management changes, regulatory policy, competitive dynamics)
3. Current share price and valuation metrics (via Yahoo Finance / `yfinance`)
4. Insider trading records (major shareholders buying/selling; via Yahoo Finance insider transactions where available)

### B3: Check Each Core Assumption

Verify each core assumption against the latest data:

| # | Core Assumption | Last Status | Latest Evidence | Current Status | Change |
|---|---------|---------|---------|---------|------|
| 1 | Revenue growth 15%+ | 🟢 Holds | Q4 revenue growth 12% | 🟡 Marginally weakening | ⚠️ |
| 2 | Gross margin 60%+ | 🟢 Holds | Gross margin 61.2% | 🟢 Holds | — |
| 3 | ... | ... | ... | ... | ... |

Status definitions:
- 🟢 **Holds** — the latest data supports the assumption
- 🟡 **Marginally weakening** — data is still within an acceptable range, but the trend is unfavorable
- 🔴 **Impaired** — data clearly does not support the assumption
- ⚫ **Broken** — the assumption has been disproven

### B4: Red Lines Check

Check each red line:

| # | Red Line Condition | Triggered? | Evidence |
|---|---------|:-------:|------|
| 1 | Management integrity problem | ❌ Not triggered | — |
| 2 | Core business declines for 2 consecutive quarters | ❌ Not triggered | — |

**If any red line is triggered → flag it prominently in the report and give a clear recommended action.**

### B5: Valuation Update

| Metric | At Purchase | Last Check | Current | Change |
|------|-------|---------|------|------|
| Share price | | | | |
| PE (TTM) | | | | |
| Intrinsic value estimate | | | | |
| Margin of safety | | | | |

### B6: Output the Tracking Report

#### Report Structure

```
1. Thesis Health Score (out of 10)
2. Core Assumptions Check Results (table)
3. Red Lines Check Results (table)
4. Key Changes This Period (no more than 500 words)
5. Valuation Update
6. Conclusion and Recommended Action
7. Key Focus Points for the Next Check
```

#### Thesis Health Score Criteria

| Score | Meaning | Recommended Action |
|:----:|------|---------|
**Formula**: Health score = 10 − (broken assumptions × 3) − (impaired assumptions × 2) − (weakened assumptions × 1) − (triggered red lines × 5), minimum 1 point, maximum 10 points.

| Score | Meaning | Recommended Action |
|:----:|------|---------|
| 9-10 | All assumptions hold; thesis is stronger than at purchase | Consider adding to the position |
| 7-8 | Core assumptions hold; a few marginally weakening | Continue holding |
| 5-6 | 1-2 assumptions impaired, but core logic unchanged | Hold but stay more vigilant |
| 3-4 | Multiple assumptions impaired; thesis foundation shaken | Consider reducing the position |
| 1-2 | Red line triggered or core assumption broken | Strongly recommend selling |

#### The Conclusion Must Clearly Answer

1. **Is the thesis still intact?** Intact / Marginally weakening / Impaired / Broken
2. **What should be done?** Add / Hold / Reduce / Sell everything
3. **Next check time**: After the next earnings report is released / after a specific event

### B7: Update the Thesis File

Append this check record to the tracking record table in `reports/{company-name}-thesis.md`:

| Check Date | Health Score | Core Changes | Recommended Action |
|---------|:------:|---------|---------|
| 2026-04-09 | 7/10 | Revenue growth slowed to 12%, but margins improved | Hold |

---

## Key Principles

- **Write down the sell conditions before buying** — decisions made calmly are better than decisions made in panic
- **Make the thesis specific enough to verify** — "the company is great" is not a thesis; "ROE > 25% and stable trend" is
- **Act once a red line is triggered** — the most dangerous thing is "wait and see a little longer"; that is how big losses start
- **A broken thesis ≠ a falling share price** — a 30% share price drop does not necessarily mean sell; a broken thesis does
- **Be honest about mistakes** — if the thesis was wrong, admit it; do not hold on just to save face

## Merged from thesis-drift (2026-11-27)

**Purpose:** Detect investment-thesis drift by comparing two thesis snapshots (old vs new report) — distinguishing fact changes from price changes and wording changes. Depends on thesis-tracker's structured dimensions (core assumptions, red lines, valuation anchor, tracking table); without that baseline, build it first.

**Modes:** (A) Specified-report comparison — given two report paths, extract thesis (5 sentences), assumptions, red lines, valuation anchor, management and moat judgements, and recommended action from both; normalize evidence into one table per dimension; verify all numbers with exact arithmetic tools (never mental math) and cross-validate key financials from at least two independent sources. (B) Automatic snapshot comparison — find `reports/{company}-thesis.md` and dated snapshots, earliest complete one as old, latest as new; confirm same company/ticker and different dates before comparing. (C) Missing baseline — if only one report or no history exists, say so, do not fabricate an old thesis, and guide the user to build a baseline with thesis-tracker first.

**Per-dimension verdicts (fixed set, never add dimensions ad hoc):** valuation anchor, core assumptions, red lines, management quality, competitive moat — each Improved / Unchanged / Weakened. Every non-Unchanged verdict must cite the specific new evidence (financial line item, regulatory disclosure, news event) and say whether it is a valuation change or a fundamental change. Wording-only differences = Unchanged; price moves alone do not change business quality.

**Output — drift report:** (1) comparison objects and time span, (2) overall conclusion (no drift / positive drift / negative drift / insufficient evidence), (3) dimension drift table with trigger evidence and confidence, (4) evidence differences, (5) valuation and numerical verification, (6) action migration (e.g. Watch → Buy, Hold → Reduce), (7) uncertainties and missing sources, (8) next tracking focus. Red-line triggers outrank cheap valuations — a triggered red line cannot be masked by a low PE.

## Merged from thesis-validation (2026-11-27)

**Purpose:** Pressure-test a trade or investment thesis before it becomes an entry, stop, or size decision. Makes the claim testable, separates evidence from assumption, and shows what would break the idea. It will not replace missing evidence with confident prose, choose entry/stop/target/size, or turn a plausible narrative into a validated edge.

**When to use:** Turning rough conviction into a falsifiable thesis; checking whether evidence supports the claim; identifying catalysts, dependencies, and weak links; deciding whether an idea is ready for structuring or needs more research.

**Inputs:** Instrument/theme/market, thesis in 1–3 sentences, intended timeframe, why now (catalysts, regime assumptions, timing), strongest supporting evidence, and what the user believes would invalidate it. If the core claim, timeframe, or invalidation logic is missing, say exactly what is missing and keep the validation provisional.

**Process:** (1) Restate the thesis as a clear claim. (2) Separate observed facts, inference, and assumption. (3) Check timeframe fit against evidence and catalyst cadence. (4) Identify dependencies that must remain true (macro backdrop, leadership, earnings follow-through, valuation tolerance, liquidity). (5) State what evidence would invalidate the thesis — not just temporary noise. (6) Surface the strongest counterargument and the biggest evidence gap. (7) Conclude: ready for structure review / promising but incomplete / weak thesis.

**Five anchors:** Claim Clarity (one falsifiable claim), Evidence Quality (specific, relevant, current for the timeframe), Timeframe Fit, Dependency Load (how many external conditions must stay true), Invalidation Quality (a concrete break condition). Do not fetch live data unless the user explicitly asks to pair this with a research or market-context skill.

**Output order:** Validation Summary → Core Claim → Evidence For → Evidence Against → Invalidation and Timeframe → Dependencies and Catalysts → Open Questions → Next Skill. Always include the cleaned-up thesis, strongest supporting and weakening evidence, what would invalidate it, whether the timeframe fits, the most important dependency/catalyst, and whether the idea moves next to market-regime-analysis, risk review, position sizing, or more research.
