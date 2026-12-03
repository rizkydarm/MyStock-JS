---
name: exa-agent
description: "Use structured multi-step research for list-building, enrichment, and coverage validation in your harness. Market and company facts come from Yahoo Finance (yfinance); qualitative research uses the agent's own web search. Do not use Exa or any paid search/data API."
---

# Structured Research (Harness Agent)

You are doing multi-step web research, list-building, enrichment, structured output, research continuation, and coverage validation with the agent in your harness. Do not use Exa Agent (`agent_run`), Exa search, or any Exa Connect provider — Exa is a paid API and is not allowed in this project.

## Data sources (Yahoo Finance only for market/company facts)

- **Yahoo Finance via `yfinance`** (no API key required): ticker-based company facts, financials, news, and earnings dates for US public companies. Use it whenever a run needs company or market data.
- **Agent web search (in your harness)**: qualitative research — product lines, news, people, homepages. Never call a direct LLM API and never require an API key for it.

Do not use premium partner data providers (B2B enrichment, website-traffic estimates, business-verification databases, product-catalog/affiliate data, podcast-transcript search, travel-fare data). If a run needs one of those fields, mark it unavailable (see Limitations below) instead of routing to a paid provider.

## Limitations (Yahoo-only)

- **Website traffic estimates / competitor discovery from traffic data**: not available via Yahoo Finance — mark unavailable, do not invent.
- **B2B contact enrichment, business verification / officers / registrations**: not available via Yahoo Finance — use the agent's web search for public information only, or mark unavailable.
- **Funding databases for private companies**: not available via Yahoo Finance — use the agent's web search and label the source, or mark unavailable.
- **Podcast transcripts, product catalogs, travel fares**: out of scope for Yahoo Finance — mark unavailable.

## Decision tree

Choose the work surface before acting:

1. Known input rows plus repeated same-shape enrichment at scale
   - Write a deterministic script using `yfinance` directly (for ticker-based fields) plus the agent's web search for qualitative fields.
   - Use bounded concurrency, exponential backoff, checkpoints, and a stable output file.
   - Read the output file and synthesize from it.
   - Do not burn context manually looping over hundreds of identical tool calls.

2. Open-ended universe definition, list-building, people/company discovery, multi-hop research, structured research, or follow-up over previous work
   - Do the research with the agent in your harness.
   - Define the objective and output schema before starting the run.

## Before starting a run

Always write down:

- Objective: what the run is meant to answer.
- Universe: what entities qualify.
- Segments: geographies, industries, personas, dates, asset classes, or other partitions.
- Coverage target: desired count, maximum count, and what "good enough" means.
- Output fields: columns needed in the final answer.
- Evidence requirements: URLs, source titles, dates, and confidence.
- Exclusions: prior results or disallowed entities.

If the user uses relative time like "recent", "last 6 months", or "post-IPO", calculate exact dates from today's date first.

## Schema rules

Use an output schema for list-building, enrichment, finance/company research, and repeatable workflows. The schema is the plan for the structured answer the agent produces in its harness — it is not a parameter of any paid API.

Rules:

- Use a top-level object.
- Put list rows in a named array field.
- Add `maxItems` to arrays when possible.
- Include source/evidence fields, not just conclusions.
- Include stable identifiers: company name, website/domain, person LinkedIn URL, ticker, CIK, etc.
- Include confidence or rationale fields for fuzzy judgments.
- Keep required fields limited to what must exist.
- Use `format: "uri"`, `format: "email"`, or `format: "phone"` when needed.

Example company-list schema:

```json
{
  "type": "object",
  "properties": {
    "companies": {
      "type": "array",
      "maxItems": 50,
      "items": {
        "type": "object",
        "properties": {
          "company_name": { "type": "string" },
          "website": { "type": "string", "format": "uri" },
          "segment": { "type": "string" },
          "why_it_qualifies": { "type": "string" },
          "evidence_url": { "type": "string", "format": "uri" },
          "confidence": { "type": "string", "enum": ["low", "medium", "high"] }
        },
        "required": ["company_name", "website", "why_it_qualifies", "evidence_url"]
      }
    },
    "coverage_notes": { "type": "string" },
    "known_gaps": {
      "type": "array",
      "items": { "type": "string" }
    }
  },
  "required": ["companies", "coverage_notes"]
}
```

Example research brief (ticker-based fields come from Yahoo Finance):

```text
Find 10 fast-growing B2B SaaS companies. For each, return:
name, domain, and why it qualifies, with an evidence URL.
Company financials (if the company is public) come from Yahoo Finance
via yfinance — do not use a paid data provider for them.
```

## Research workflow

1. Run the research
   - Start from the written objective, universe, and output schema.
   - For ticker-based facts, fetch Yahoo Finance data with `yfinance` first.
   - For qualitative facts, use the agent's web search in your harness.
   - Keep notes per segment so a later follow-up can continue from them.
   - If a research pass cannot finish in one turn, save the partial results and continue from the saved notes.

2. Read the result
   - Check the structured output against the schema.
   - Read the evidence (URLs, source titles, dates) behind each row.
   - Do not assume results are exhaustive just because the run completed.

3. Validate coverage
   - Check row count against target.
   - Check segment coverage.
   - Deduplicate entities.
   - Inspect evidence quality.
   - Identify gaps.

4. Continue if needed
   - Do a follow-up pass for narrowing a list, filling missing fields, or another segment.
   - Exclude entities already returned to avoid resurfacing prior results.
   - Segment large universes into multiple passes if one pass is too broad.

5. Final answer
   - State what was done.
   - Present structured results.
   - State coverage and limitations.
   - Say "best-effort discovery" unless exhaustiveness was explicitly scoped and validated.

## Continuation patterns

Do a follow-up pass when:

- narrowing a list
- filling missing fields
- asking for another segment
- validating a prior set
- requesting "more like these"

Do not start a follow-up from prior results when:

- the prior pass failed or is still running
- the new task is unrelated
- you need clean independent coverage for another segment

For independent segments, do separate passes and aggregate results yourself.

## Exhaustiveness and coverage language

Never claim exhaustive coverage unless all are true:

- The universe is bounded and well-defined.
- Search/discovery strategy covers the main segments.
- The output count and gaps were checked.
- Duplicates were resolved.
- Evidence was inspected.
- Any remaining unknowns are disclosed.

Preferred language when not fully validated:

- "best-effort discovery"
- "high-confidence initial universe"
- "not exhaustive"
- "coverage appears strongest in X and weaker in Y"

Avoid:

- "all companies"
- "complete list"
- "exhaustive"
- "definitive"

unless validation supports it.

## Batch Script Mode

If the task requires many parallel lookups of the same shape, especially batch enrichment over known companies/people:

1. Write a script instead of issuing many manual calls.
2. The script must:
   - read deterministic inputs from a file
   - use bounded concurrency
   - use exponential backoff for 429/5xx
   - checkpoint partial progress
   - write deterministic JSON/CSV/TSV output
   - preserve raw API errors per row
3. Run the script.
4. Read the output file.
5. Synthesize from the output.

Use the agent's own research instead of Batch Script Mode when the hard part is discovery, reasoning, multi-hop research, or deciding what to search next.

## Failure handling

If a data fetch fails to start:

- Surface the error and fix the input (ticker, schema, or query).
- Do not silently fall back to a paid search/data API.

If a research pass fails:

- Explain the failure from the returned status.
- Create a corrected follow-up pass only if the correction is clear.

If the run objective/schema is wrong, stop the pass, correct the objective/schema, and start a new pass with the corrected version.

If output is sparse:

- Do a follow-up pass.
- Add exclusions for prior results.
- Segment the universe.
- Tighten or clarify schema fields.
