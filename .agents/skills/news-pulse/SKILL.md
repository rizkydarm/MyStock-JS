---
name: news-pulse
description: "Company news pulse: fast attribution when a stock price moves sharply. Uses 4 parallel agents to scout company events / regulation & policy / industry & peers / market sentiment, producing an event timeline + main-cause judgement + whether to trigger a thesis review."
---

## Adapter note

This skill is written for use by the agent in your harness.

- Treat `$ARGUMENTS` as the user's request in the current session.
- When the source mentions harness-specific surfaces such as subagents, web search, shell commands, or file tools, use the closest capability available in this session: subagents when available, web search when needed, shell commands for local tools, and normal file edits for workspace files.
- Use MyStockApp's built-in CLI tools (`uv run python -m agent.tools.cli news`, `sec_filings`, `issuer`, `macro`, `research_report`) from `/Users/rizkydarm/Projects/MyStock`; store exported markdown artifacts in `data/artifacts/research/`.
- Before starting research, run the `date` command to confirm today's date; treat it as the baseline for "latest" data and state the data cutoff date in the report header. Never assume the current date from training data.
- Preserve the research quality rules from `AGENTS.md`: cross-check financial data, use exact arithmetic tools (`agent/compute/`), and clearly label uncertainty and source gaps.

# Company News Pulse: Fast Attribution for Sharp Price Moves

Scout recent news and attribute the price move for $ARGUMENTS. **This is not deep research — it is fast intelligence response** — the goal is to answer within 10 minutes: "What just happened to this company? What is the real cause of the price move? Do we need to re-examine the investment thesis?"

**Scope:** US-listed stocks and ETFs only (NYSE / NASDAQ / NYSE American).

**Data:** Yahoo Finance via `yfinance` for prices, quotes, and ticker news — no API key required. Official filings via SEC EDGAR (public, no key).

## Applicable Scenarios

- A held / watched stock jumps or drops sharply (typical trigger: ±5% in a day, ±10% in a week)
- A stock moves sharply after earnings and you want to quickly understand what the market is reacting to
- You saw a news headline but are unsure whether it is noise or a real signal
- **Not applicable**: Full research (use `/investment-team`), deep earnings reading (use `/earnings-review`), long-term thesis tracking (use `/thesis-tracker`)

## Execution Flow

### Step 1: Confirm parameters and scenario

Clarify the following with the user (if not already provided in $ARGUMENTS):

| Parameter | Description | Default |
|------|------|------|
| **Company name** | English name or ticker | Required |
| **Time window** | How many days back to scout news | Default 14 days; can shrink to 7 days in earnings season |
| **Price move** | Rise / fall magnitude + timeframe, e.g. "down 12% / 3 days" | Optional; if given, use it to focus the attribution |
| **Focus** | Company events / regulation / industry / sentiment | Default: all four equally |

If the user only gave a company name, ask first: "News from how many recent days? Is there a specific price move to explain?" — **do not silently assume**.

### Step 2: Information Availability Grading

Use the A/B/C grading from `investment-team.md`, but with different dimensions:

| Grade | Characteristics | Scouting strategy |
|------|------|---------|
| **Grade A (information-rich)** | Large cap, broad media coverage, earnings season | The priority is **noise reduction and attribution** — too much information makes the real cause hard to find; each agent must exercise judgment and filter out second-hand news that merely repeats the same story |
| **Grade B (moderate information)** | Mid/small cap, average coverage | Standard mode: attach 1-2 independent sources to each key event |
| **Grade C (information-scarce)** | Small-cap US stock, newly listed, obscure | Switch to "orientation mode" — you may find no news at all that explains the move, and **that conclusion itself is valuable** (it may be technical / flow-driven rather than fundamental) |

Tell each agent the grade so it shapes how they scout.

### Step 3: Create the team

Use the subagents in your harness to create a team:
- `team_name`: `{company-name}-newspulse` (lowercase English, e.g. `pdd-newspulse`)
- `agent_type`: `team-lead`

### Step 4: Create 4 scouting tasks

Create the following 4 tasks with the subagents in your harness:

#### Task 1: Company event scout (company-event-scout)

- **subject**: `Scout {company name}'s own company events from the last {N} days`
- **description**:
  1. **Official announcements**: recent disclosures on regulatory platforms such as SEC EDGAR, plus Yahoo Finance news
  2. **Earnings and guidance**: latest quarterly / annual report, earnings pre-announcements, earnings-call highlights
  3. **Management actions**: executive changes, insider buying/selling, buybacks, dividends, equity incentives
  4. **Major business events**: new product launches, M&A and restructuring, divestitures, large customers / large orders
  5. **Capital actions**: refinancing, convertible bonds, ADR actions, delisting moves
  6. **Litigation and compliance**: lawsuits, self-disclosed compliance events
  7. Label each event with: **date / source link / one-sentence summary / likely relevance to the price move (high / medium / low)**
  8. Output a timeline table in reverse chronological order

#### Task 2: Regulation and policy watcher (regulatory-watcher)

- **subject**: `Scout regulatory and policy changes for {industry / company} over the last {N} days`
- **description**:
  1. **Industry regulation**: new rules, fines, remediation orders, license changes in the industry
  2. **Cross-border policy**: US–China relations (for US-listed Chinese companies), tariffs, export controls, data security
  3. **Tax policy**: corporate income tax, capital-gains tax, and related changes
  4. **Antitrust and competition law**: investigations, fines, blocked mergers
  5. **Sector-specific policy**: drug-price negotiation, education regulation, real-estate lending rules, internet platform regulation, etc.
  6. **Money and FX**: exchange-rate / interest-rate / capital-control changes affecting the company
  7. Label each policy with: **date / source / degree to which it directly affects the company (direct / indirect / unrelated)**
  8. Key judgment: has a "policy black swan" just landed?

#### Task 3: Industry and peer analyst (industry-peer-analyst)

- **subject**: `Scout {company name}'s industry landscape and peers' moves over the last {N} days`
- **description**:
  1. **Direct competitors**: list 3-5 core competitors and check each one's recent events (earnings, products, price wars, personnel)
  2. **Upstream and downstream**: upstream raw materials / suppliers and downstream customers / channels — recent price, capacity, and order changes
  3. **Industry overall**: industry sentiment data, shipments, demand-side signals (consumption data, tender data, etc.)
  4. **Substitute threats**: impact of new technologies and new business models on the industry
  5. **Industry index performance**: how peer stocks performed recently — did the company outperform / underperform / move in line?
  6. Key judgment: **is this a company-specific event, or a whole-industry beta move?**
  7. Label each event with its source and date

#### Task 4: Market sentiment and sell-side tracker (sentiment-tracker)

- **subject**: `Scout {company name}'s market sentiment and institutional view changes over the last {N} days`
- **description**:
  1. **Sell-side rating changes**: recent rating / target-price changes from firms such as Goldman Sachs, Morgan Stanley, etc.
  2. **Institutional holding changes**: 13F disclosures (US stocks) — top holders via Yahoo Finance (`yfinance` `Ticker.institutional_holders` / `major_holders`); for the full filing, SEC EDGAR
  3. **Short data**: short interest ratio, any newly published short-seller reports (short interest via Yahoo Finance `yfinance` where available)
  4. **Notable investor commentary**: recent relevant public statements by well-known investors, found via web search (only when the company is one they follow; otherwise skip to save time)
  5. **Rumours and unverified stories**: unconfirmed media rumours, social-media discussion hotspots (X / Reddit)
  6. **Technical signals**: whether key support / resistance was hit, any block trades, abnormal margin-trading activity
  7. Key judgment: **is this driven by fundamentals, or by sentiment / flows?**

### Step 5: Launch the 4 agents in parallel

**Launch all 4 subagents in the same message.** Each agent's configuration:
- `subagent_type`: `general-purpose`
- `run_in_background`: `true`
- `team_name`: `{company-name}-newspulse`
- `name`: the corresponding role name (company-event-scout / regulatory-watcher / industry-peer-analyst / sentiment-tracker)

Prompt template for each agent:

```
You are the "{role name}" in the {company name} news-pulse team, scouting the {scouting dimension} dimension for the last {N} days.

Time window: {start date} ~ {today's date}
Price-move background: {the move the user described, or "no specific move — routine check-up" if none}
Information availability grade: {A/B/C}

Please complete task #{task number}: {task subject}

Specific scouting requirements:
{the task description}

**Scouting method**:
- Prefer web search with time-sensitive queries (add a date, "recent", "latest", or "2026" to keywords)
- Read the original source carefully for key events (announcement text, earnings reports, regulatory documents)
- For each event, do "independent source verification" — rumours need at least 2 independent sources
- **Do not be misled by clickbait headlines**: flag events where the headline does not match the body as "misleading headline"

**Output format (important)**:
1. **Core findings**: the 3-5 most critical events, 1-2 sentences each
2. **Complete event timeline table** (reverse chronological order):
   | Date | Event | Source | Relevance to the price move | Persistence |
3. **Attribution conclusion for this dimension**: based on the events found, answer "Can this dimension explain the price move? With what confidence?"
4. **Data-gap statement**: what information could not be found, what is doubtful, what needs more information
5. Strictly separate "facts" from "speculation" — follow the objectivity principle: every judgment cites its data source

**When finished**:
1. Mark the task as completed
2. Send the complete scouting report to the team-lead
```

### Step 6: Track progress in real time

- Each time a scouting report arrives, show the user that dimension's 3 core findings
- Wait until all 4 reports have arrived
- Once all 4 are in, send a shutdown request to the 4 agents

### Step 7: Team-lead synthesis and attribution

Combine the 4 scouting reports and output a **price-move attribution report** (not a research report — the focus is "judgment"):

---

#### 1. One-sentence attribution
> In one passage (30-60 words) explain: the main cause of this price move + secondary cause + nature judgment (value event / sentiment swing / unknown)

#### 2. Complete event timeline (all 4 dimensions merged)

In reverse chronological order, merging all dimensions' events:

| Date | Dimension | Event | Source | Attribution weight |
|------|------|------|------|-----------|
| 2026-04-30 | Company | XX | Link | 🔴 High |
| 2026-04-29 | Industry | XX | Link | 🟡 Medium |
| 2026-04-28 | Sentiment | XX | Link | ⚪ Low |

Weight legend: 🔴 High (enough on its own to explain the move) / 🟡 Medium (contributes part of it) / ⚪ Low (background noise)

#### 3. Attribution table

| Candidate explanation | Evidence | Counter-evidence | Confidence | Persistence |
|---------|------|------|------|-----------|
| E.g. earnings miss | Revenue 5% below expectations, gross margin down | One-off factors that management explained | High | Short term, 1-2 weeks |
| E.g. industry beta | Peers fell 8% in the same period | This stock fell clearly more than the industry | Medium | Moves with the industry |

#### 4. Nature judgment (core conclusion)

Tick one:

- [ ] **Value event**: Fundamentals genuinely changed (results, moat, management, endgame) — the investment thesis needs re-examination
- [ ] **Sentiment / technical swing**: No fundamental change; driven by flows / sentiment / beta — can be treated as an opportunity or noise
- [ ] **True cause unknown**: No event found that matches the size of the price move — **this is the most dangerous conclusion**: either the market knew something in advance (insider / front-running), or we missed an information source
- [ ] **Mixed**: Partly a value event + partly sentiment amplification

#### 5. Per-dimension scouting summary

For each dimension, the 3-5 most important findings + that dimension's attribution contribution.

#### 6. Recommended actions

| Action | Recommended? | Reason |
|------|--------|------|
| Trigger investment thesis review (`/thesis-tracker`) | | |
| Trigger deep earnings reading (`/earnings-review`) | | |
| Trigger management review (`/management-deep-dive`) | | |
| Position change (add / trim / hold) | | Prompt only — the final decision belongs to the user |
| Watch only | | |

#### 7. Tracking checklist for the next 7-30 days

- [ ] Event to be disclosed 1 (e.g. earnings call on 5/15)
- [ ] Metric to track 2
- [ ] Key signal to watch 3

#### 8. Information-gap statement

Honestly list the doubts this scouting round could not resolve, the information that could not be found, and the items waiting on more disclosure. **Better to mark "uncertain" than to fill the gap with speculation.**

---

### Step 8: Save the report

Write to `reports/{company-name}/{company-name}-news-{YYYYMMDD}.md`. If the `reports/{company-name}/` directory does not exist, create it (it means no research report has been built for this company yet).

### Step 9: Clean up the team

Delete the team resources via the harness.

## Key Principles

1. **Fast beats complete** — this skill's core value is an attribution judgment within 10-15 minutes; do not sink into deep analysis (that is other skills' job)
2. **Attribution over listing** — finding events is easy; judging "which event deserves this price move" is hard. Subtract, do not add
3. **Be honest about "unknown"** — when no main cause can be found, write "true cause unknown" explicitly. That is more valuable than forcing a causal chain (the market may be front-running bad news)
4. **No preset position** — do not lean toward "this is just sentiment, it's fine" because you hold the stock. Write wherever the evidence points
5. **Distinguish "catalyst" from "coincidence"** — events happening at the same time are not necessarily the cause of the move; check whether the magnitude of impact matches
6. **Respect information availability** — for grade-C companies there may simply be no news to find; that conclusion itself must be written down
7. **Follow the objectivity principle** — every judgment cites its data source; separate facts from opinions
8. **Do not decide for the user** — give attribution and a list of recommended actions, but the buy/sell decision belongs to the user
