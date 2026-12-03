# 01 — TradingAgents (Tauric Research) — Reverse Engineering for MyStockApp

> **Status:** Planning-only, read-only document. Created only from reading files (README, `package.json`, `docs/`, and the `src/` listing), without running any code, without `rea`, without coding. `rea` was deleted and is not needed — the processing APIs were mapped by reading source code directly (see `06-TradingAgents-Pemrosesan.md`).
> **Local repo:** `~/workspace/MyStock/TradingAgents`
> **Analysis date:** 2026-11-27
> **Main sources:** `README.md`, `package.json`, `docs/usage.md`, `docs/models.md`, `docs/configuration.md`, `src/` listing, `specs/agents/`, `specs/skills/`, `LICENSE`.
> **MyStockApp context:** personal use, 1 user only; US stocks + ETFs only; AI agent + web app where the web is visualisation only; v1 = stock research + backtesting + paper trading (DCA simulation, $100/month virtual), no live trading.

---

## 1. Identity

| Attribute | Content |
|---|---|
| **Project name** | TradingAgents — "Towards Agentic Finance Research" (`README.md`) |
| **Owner / organisation** | Tauric Research (tauric.ai) — `README.md` (logo & Tauric Research badge) |
| **Paper / citation** | Xiao et al., 2024, arXiv:2412.20138 — `README.md`, Citation section |
| **Licence** | **Apache-2.0** — `package.json` field `"license": "Apache-2.0"`; `README.md`, License section; `LICENSE:1-3` ("Apache License, Version 2.0, January 2004") |
| **Cloned version** | `1.0.1` — `package.json` field `"version"` |
| **Language / main stack** | **TypeScript + Node.js ≥ 22** — `package.json` (`"type": "module"`, `"engines": { "node": ">=22" }`); built with `tsc` + Bun (`scripts.build`, `scripts.compile`) |
| **UI** | **Interactive CLI / terminal** based on **React + Ink** (`ink: 8.0.0`, `react: 19.3.1` in `package.json` dependencies) — not a web app |
| **Entry point** | Binary `tradingagents` → `dist/cli/main.js` (`package.json` field `"bin"`) |
| **Repo size** | ±13 MB, shallow clone (per task instructions; not re-verified because this analysis is read-only, without a terminal) |
| **Product nature** | Agentic finance research (research Q&A), **not** a trading platform — "TradingAgents researches and answers; it does not place trades." (`README.md`, Agents and skills section) |

### Key dependencies (`package.json`)

- **LLM / AI SDK:** `ai` (Vercel AI SDK 7), `@ai-sdk/anthropic`, `@ai-sdk/openai`, `@ai-sdk/google`, `@ai-sdk/deepseek`, `@ai-sdk/openai-compatible`, `@openrouter/ai-sdk-provider`
- **Market data:** `yahoo-finance2` (4.0.6) — fallback data source besides Tauric
- **Validation/schema:** `zod`, `ajv`, `yaml`
- **Output:** `pdfkit` (PDF export), `marked` (Markdown)
- **Utilities:** `chalk`, `string-width`, `wrap-ansi`, `uuid`, `semver`, `openapi-fetch`
- **Dev:** `typescript 7.0.2`, `bun 1.4.5`, `@biomejs/biome` (lint/format)

---

## 2. Architecture & Key Modules

The architecture follows the **main agent + specialist sub-agents + skills + tools** pattern, as shown in `README.md`, Architecture section (diagram `assets/taxonomy.svg`).

```
User (terminal / CLI)
        │
        ▼
┌─────────────────────────────┐
│  CLI (src/cli/)             │  React + Ink: ChatApp, Composer,
│  ChatApp.tsx, commands.ts,  │  Transcript, CommandMenu, report/
│  interactive.tsx, main.tsx  │  (PDF/Markdown export)
└──────────────┬──────────────┘
               ▼
┌─────────────────────────────┐
│  ENGINE (src/engine/)       │  Question orchestration:
│  engine.ts, delegation.ts,  │  agent loop, delegation to sub-agents,
│  session.ts, memory.ts,     │  sessions, memory, context
│  compaction.ts, sync.ts,    │  compaction, settlement, session sync
│  calendar.ts, restore.ts    │  to the Tauric account
└──────────────┬──────────────┘
        ┌──────┴──────┐
        ▼             ▼
┌──────────────┐ ┌──────────────┐
│ AGENTS       │ │ SKILLS       │
│ (src/agents) │ │ (specs/      │
│ 4 specialists│ │  skills/)    │
└──────┬───────┘ └──────┬───────┘
       │                │
       ▼                ▼
┌──────────────────────────────────────┐
│  TOOLS (src/tools/) + COMPUTE        │
│  (src/compute/) — data & calculation │
└──────────────┬───────────────────────┘
               ▼
┌──────────────────────────────────────┐
│  DATA (src/data/) — router & provider│
│  Tauric API · Yahoo Finance ·        │
│  Polymarket                          │
└──────────────────────────────────────┘
        │                    │
        ▼                    ▼
┌──────────────┐   ┌──────────────────┐
│ MODELS       │   │ CONFIG / STORE   │
│ (src/models) │   │ (src/config,     │
│ LLM provider │   │  src/store)      │
└──────────────┘   └──────────────────┘
```

### 2.1 `src/` modules — complete map

| Directory | Contents (key files) | Role |
|---|---|---|
| `src/cli/` | `main.tsx`, `ChatApp.tsx`, `Composer.tsx`, `Transcript.tsx`, `commands.ts`, `interactive.tsx`, `report/`, `transcript-export.ts`, `clipboard.ts`, `self-update.ts`, `setup/` | Interactive terminal interface (React/Ink): question input, streamed answers, command menu (`/model`, `/export`, `/resume`, …), PDF/Markdown export, self-update |
| `src/engine/` | `engine.ts`, `delegation.ts`, `session.ts`, `memory.ts`, `compaction.ts`, `settlement.ts`, `sync.ts`, `factory.ts`, `calendar.ts`, `restore.ts` | Orchestration brain: runs the question loop, delegates to sub-agents, manages sessions & memory, compacts long contexts, syncs sessions to the Tauric cloud |
| `src/agents/` | `loop.ts`, `catalog.ts`, `agent-file.ts`, `builtin.generated.ts`, `prompts.ts`, `budget.ts`, `recovery.ts`, `skill-dir.ts`, `skill-file.ts` | Agent definition & execution: catalogue of built-in + custom agents (Markdown files in `~/.tauric/tradingagents/agents/`), step/token limits (`budget.ts`), error recovery |
| `src/tools/` | 30+ files: `quote.ts`, `price-history.ts`, `statements.ts`, `filings.ts`, `news.ts`, `macro.ts`, `markets.ts`, `valuation.ts`, `technicals.ts`, `indicators.ts`, `risk.ts`, `portfolio.ts`, `optimize.ts`, `screen.ts`, `correlation.ts`, `series.ts`, `calc.ts`, `company.ts`, `instruments.ts`, `corporate-actions.ts`, `fiscal.ts`, `prediction-markets.ts`, `evidence.ts`, `evidence-store.ts`, `references.ts`, `report.ts`, `render.ts`, `registry.ts`, `catalog.ts`, `tool.ts`, `tauric-view.ts`, `preview.ts` | Tools the agent can call: all data access & computation wrapped as named tools (e.g. `quote`, `price_history`, `statements`, `filings`, `news`, `screen`, `technicals`) |
| `src/compute/` | `correlation.ts`, `expression.ts`, `indicators.ts`, `optimize.ts`, `portfolio.ts`, `risk.ts`, `screen.ts`, `series.ts`, `valuation.ts` | Pure calculation engine (no LLM): correlation, technical indicators, portfolio risk, weight optimisation, valuation, screening — computed results are deterministic & citable |
| `src/data/` | `router.ts`, `routes.ts`, `capabilities.ts`, `bounded.ts`, `instrument-key.ts`, `tauric/` (client, provider, `openapi.json`, generated schema), `yahoo/provider.ts`, `polymarket/` (client, provider) | Data layer: router picks a provider per tool/capability; Tauric API as the main source (filings, statements, news), Yahoo Finance as the price source, Polymarket for prediction-market odds |
| `src/models/` | `providers.ts`, `hosted.ts`, `ai-sdk.ts`, `catalog.ts`, `catalog.generated.json`, `openai-compatible.ts`, `chatgpt.ts`, `chatgpt-auth.ts`, `model-default.ts`, `provider-facts.json`, `scrub.ts` | Multi-provider LLM abstraction via the Vercel AI SDK; supports Tauric, OpenAI, Anthropic, Google, DeepSeek, OpenRouter, OpenAI-compatible servers (vLLM/Ollama/LM Studio), and ChatGPT login |
| `src/config/` | `index.ts`, `settings.ts`, `credentials.ts`, `env.ts`, `json.ts`, `limits.ts`, `paths.ts`, `history.ts`, `release.ts` | Configuration: `config.json`, credentials, env vars, limits (steps/token/time), `~/.tauric/tradingagents/` directory paths |
| `src/contracts/` | `citations.ts`, `dates.ts`, `errors.ts`, `events.ts`, `limits.ts`, `messages.ts`, `model.ts`, `product.ts`, `printable.ts`, `agent-hues.ts` | Shared type contracts: citation/source format, dates, events, errors, limits — the foundation for "every number has a source" answers |
| `src/headless/` | `run.ts` | Non-interactive mode: `tradingagents -p "question"` (+ `--json` for JSONL output per event, exit codes 0/1/2/3/130) — important for programmatic integration |
| `src/store/` | `index.ts`, `lock.ts`, `log.ts`, `private-file.ts` | Local storage of sessions & private files (strict permissions) |
| `specs/agents/` | `equity.md`, `macro.md`, `quant.md`, `risk.md` | **Agent specifications in Markdown** — the source generated into `src/agents/builtin.generated.ts` ("Generated from specs/; do not edit.") |
| `specs/skills/` | 16 skill directories, each with `SKILL.md` | Skill specifications (Agent Skills standard) — see §2.3 |

### 2.2 Main agent vs specialist agents

**Main agent** (`src/engine/engine.ts`, `src/engine/delegation.ts`): plans research, reads data via data tools, calculates via compute tools, and delegates to specialists via the `run_agent` tool. It has its own tools: data tools, compute tools, `plan`, `memory`, and already-recorded results (`docs/usage.md`, Agents and skills section).

**4 specialist agents** — defined in `specs/agents/*.md`, compiled into `src/agents/builtin.generated.ts`:

| Agent | Code name | Scope (from `README.md` & `docs/usage.md`) | Main tools (`builtin.generated.ts`) |
|---|---|---|---|
| Equity Research | `equity` | Financial statements, filings, estimates, valuation, ownership, company news | `quote, profile, estimates, comps, statements, filings, filing_section, ownership, corporate_actions, screen, news, article, tauric_view` |
| Macro Strategy | `macro` | Growth, inflation, interest rates & yield curve, credit, sectors, cross-asset | `macro_series, markets, prediction_markets, quote, price_history, news, article` |
| Quant Research | `quant` | Returns, volatility, drawdown, correlation & beta, technical indicators, screening | `quote, price_history, technicals, screen, news, …` |
| Risk Analysis | `risk` | What could make a position lose money, tail risk, balance-sheet strength, upcoming events | (see `builtin.generated.ts` — same pattern: data tools + compute tools) |

Each agent runs **in its own context** with its own step limit (default: main 30 steps; each agent 12–15 steps — `docs/usage.md`, Limits section; `src/agents/budget.ts`). Custom agents can be added as a single Markdown file `~/.tauric/tradingagents/agents/<name>.md` with frontmatter (`name`, `label`, `description`, `tools`, `skills`, `steps`, `tier: quick|deep`) — `docs/usage.md`, Your own agents and skills section.

### 2.3 Skills (16 skills, Agent Skills standard)

Full list from `docs/usage.md` + `specs/skills/`:

| Skill | Group | For |
|---|---|---|
| `full-analysis` | Companies | Full analysis of 1 company from all specialists, weighed into a single view |
| `company-snapshot` | Companies | Quick overview of 1 stock |
| `earnings-preview` | Companies | Expectations for the next earnings report |
| `earnings-review` | Companies | Breakdown of the last quarter |
| `filing-review` | Companies | Contents of the latest 10-K/10-Q & what changed |
| `dcf-valuation` | Valuation | Intrinsic value via Discounted Cash Flow |
| `relative-valuation` | Valuation | Valuation vs peers using multiples |
| `scenario-analysis` | Valuation | Bull/base/bear scenarios + drivers & triggers |
| `market-brief` | Markets | What moved the market in the last session |
| `macro-outlook` | Markets | US economic conditions & macro market picture |
| `sector-review` | Markets | 1 sector vs the market, leaders & laggards, valuation |
| `performance-comparison` | Markets | 2–5 instruments side by side |
| `technical-analysis` | Markets | Trend, momentum, volatility & price levels of 1 instrument |
| `risk-assessment` | Risk | Risks of holding a stock/instrument |
| `portfolio-review` | Risk | Behaviour of a set of holdings & comparison of alternative weights |
| `thesis-review` | Risk | Testing a view: counter-arguments, pre-mortem, what could break it |

A skill is a directory containing `SKILL.md` (YAML frontmatter: `name`, `description`, optional `license`, `compatibility`, `metadata`, `allowed-tools`) + `references/`/`assets/` folders; `scripts/` files are **not executed** ("TradingAgents has no shell" — `docs/usage.md`). Skills are read from `~/.tauric/tradingagents/skills/`, then `~/.agents/skills/` (shared across agent clients), then built-in.

### 2.4 Data tools & compute tools (the core worth imitating)

**Data tools** (`src/tools/`): `quote`, `price_history`, `statements`, `filings` (+ `filing_section`), `news` (+ `article`), `macro_series`/`macro`, `markets`, `instruments`, `company`/`profile`, `estimates`, `comps`, `ownership`, `corporate_actions`, `screen`, `prediction_markets`, `tauric_view` (Tauric opinion research), `fiscal`, `series`.

**Compute tools** (`src/compute/` + their wrapper tools): `calc` (exact arithmetic), `correlation`, `indicators`/`technicals`, `risk` (volatility, drawdown, tail risk), `portfolio` (risk & weights), `optimize` (weight optimisation), `valuation` (DCF, multiples), `screen`, `series`, `expression`.

Key principle: **computed numbers are separated from LLM-generated numbers** — changes/ratios are calculated from filing values via `calc` so they are "exact" and labelled `computed` (`src/agents/builtin.generated.ts`, equity agent prompt).

---

## 3. Complete Feature List

### 3.1 Core features

1. **Natural-language finance research Q&A in the terminal** — type a question, press Enter; plan, tool calls, and agent delegation appear live; thinking is streamed (`docs/usage.md`, In the terminal section).
2. **Auto vs Plan mode** — auto: the agent decides the depth & which agents to use; plan (Shift+Tab): the agent proposes a research plan first, and the user can approve/revise it before it runs (`docs/usage.md`, Modes section).
3. **Answers with numbered citations** — every number is marked with its source `[1]`, `[2]`, …; a source list follows the answer (tool, query, data origin, data date) — `docs/usage.md`, Sources section; contract in `src/contracts/citations.ts`.
4. **Multi-agent research** — 4 specialists + custom Markdown agents (`src/agents/`, `specs/agents/`).
5. **Skills / research playbooks** — 16 built-in skills + custom skills following the Agent Skills standard (`specs/skills/`, `docs/usage.md`).
6. **Multi-provider LLM** — Tauric, OpenAI, Anthropic, Google (Gemini), DeepSeek, OpenRouter, OpenAI-compatible servers (vLLM/Ollama/LM Studio), ChatGPT login; reasoning levels `none/minimal/low/medium/high/xhigh/max` (`docs/models.md`).
7. **Persistent sessions & resume** — all sessions are stored; `tradingagents sessions`, `--continue`, `--resume <id>`, delete sessions; resume across devices via Tauric account sync (`docs/usage.md`, Sessions, Sync sections).
8. **Cloud synchronisation (optional)** — sessions are copied to the Tauric account; sync is off by default, asked once on first launch (`docs/usage.md`, Sync section; `src/engine/sync.ts`).
9. **Memory** — notes & decisions are recorded in `memory/` and can be recalled (`docs/configuration.md`; `src/engine/memory.ts`).
10. **Report export** — `/export`: the latest answer as **PDF** (title, date, model, question, answer + tables, numbered sources) or a session as **Markdown**; `/copy` copies the latest answer as Markdown (`docs/usage.md`; `src/cli/report/`, `src/cli/transcript-export.ts`).
11. **Headless / one-shot mode** — `tradingagents -p "question"` and `--json` (JSONL per event, including `turn.completed` containing `sources`) for use by other programs/orchestrators; documented exit codes (`docs/usage.md`, One question section; `src/headless/run.ts`).
12. **Limits & budget** — step limit (default main 30), token, time per question & per agent, `subagentsPerQuestion`, output token limit, `modelStall`; settable in `config.json` or per run via `--limit` (`docs/usage.md`, Limits section; `src/config/limits.ts`, `src/agents/budget.ts`).
13. **Self-update & changelog** — checks for new releases, `/changelog` (`src/cli/self-update.ts`, `src/cli/updates.ts`, `src/cli/changelog.generated.ts`).
14. **Full terminal command set** — `/help`, `/status`, `/new`, `/resume`, `/model`, `/login`, `/agents`, `/skills`, `/export`, `/copy`, `/changelog`, `/exit`; question history (Up/Down, Ctrl+R) (`docs/usage.md`).
15. **Multi-language documentation** — the docs site is available in 10 languages (EN, DE, ES, FR, JA, KO, PT, RU, ZH) (`README.md`).
16. **Customisation without coding** — custom agents & skills need only Markdown files; the model provider can be changed via `config.json`/env vars.

### 3.2 Advantages vs the other repos (in the context of the 5 MyStock repos)

| Advantage | Evidence | Relevance for MyStockApp |
|---|---|---|
| **Most mature & best-documented multi-agent architecture** — main + 4 specialists + skills, with Markdown specifications generated into code | `specs/agents/`, `specs/skills/`, `src/agents/builtin.generated.ts` ("Generated from specs/; do not edit.") | This pattern is the most worth imitating as the "brain" of MyStockApp (AI Research Assistant) |
| **Strict citations for every number** — research answers can be audited back to source, tool, and data date | `src/contracts/citations.ts`, `src/tools/evidence.ts`, `src/tools/evidence-store.ts`, `docs/usage.md`, Sources section | Quality differentiator vs ordinary stock chatbots; must be adopted |
| **Separation of data vs calculation vs LLM** — deterministic computation numbers (`calc`, `src/compute/`) so arithmetic is not hallucinated | `src/compute/`, `src/tools/calc.ts`, equity prompt in `builtin.generated.ts` | Foundation for MyStockApp's quantitative analysis features |
| **Multi-provider LLM + self-hosted** — not locked to one vendor; supports local Ollama/vLLM | `src/models/`, `docs/models.md` | Cost & privacy flexibility for MyStockApp |
| **Headless `--json` mode** — can be used as a "research engine" by other applications | `src/headless/run.ts`, `docs/usage.md`, One question section | Easiest integration path: MyStockApp can call this engine as a service |
| **Skills follow the Agent Skills standard** — skills are portable across agent clients | `docs/usage.md`, Skills section; `specs/skills/*/SKILL.md` | Analysis playbooks (DCF, earnings, etc.) can be reused |
| **Sessions + memory + sync** — continuous research across sessions & devices | `src/engine/session.ts`, `src/engine/memory.ts`, `src/engine/sync.ts` | Pattern for a "user research workspace" in MyStockApp |
| **Engineering quality** — strict TypeScript, centralised type contracts, Biome lint, generated changelog | `src/contracts/`, `package.json` (biome, typescript 7), `scripts/` | Quality standard for MyStockApp code |
| **Academic paper (arXiv:2412.20138)** — multi-agent design validated by publication | `README.md`, Citation | Credibility of the concept |

---

## 4. Data Sources & Model Providers, API Key Requirements

### 4.1 Data sources (`src/data/`)

| Source | Provider in code | Data provided | Requirement |
|---|---|---|---|
| **Tauric API** (main) | `src/data/tauric/` (`client.ts`, `provider.ts`, `openapi.json`, generated schema) | Filings, statements (financial reports), news, estimates, `tauric_view` (Tauric opinion research), market data | **Tauric API key** — `TAURIC_API_KEY`; sign up at tauric.ai/signup (`README.md`, Quick start; `docs/models.md`) |
| **Yahoo Finance** | `src/data/yahoo/provider.ts`; dependency `yahoo-finance2` (`package.json`) | Stock prices (quote, price history) — fallback/complement source | No key (public library) |
| **Polymarket** | `src/data/polymarket/` (`client.ts`, `provider.ts`) | Prediction-market odds for events (e.g. central bank decisions) | No key (public API) — via `src/tools/prediction-markets.ts` |
| Macro data | via Tauric (`macro_series`, `markets`) | Macro indicators, yield curve, credit, volatility, commodities | Tauric API key |

Note: there is **no** broker integration, real-time tick data, or direct exchange feed in this repo. The focus is research (fundamentals + historical prices + news), not execution.

### 4.2 LLM providers (`docs/models.md`, `src/models/`)

| Provider | How to connect | Key env var |
|---|---|---|
| Tauric | Tauric API key (same as the data key) | `TAURIC_API_KEY` |
| ChatGPT plan | `tradingagents login chatgpt` (OAuth via browser) | stored in `chatgpt-auth.json` |
| OpenAI | API key | `OPENAI_API_KEY` |
| Anthropic | API key | `ANTHROPIC_API_KEY` |
| Google | AI Studio API key | `GEMINI_API_KEY` / `GOOGLE_GENERATIVE_AI_API_KEY` / `GOOGLE_API_KEY` |
| DeepSeek | API key | `DEEPSEEK_API_KEY` |
| OpenRouter | API key | `OPENROUTER_API_KEY` |
| OpenAI-compatible server | address + model (vLLM, Ollama, LM Studio) | `TRADINGAGENTS_MODEL_API_KEY`, `TRADINGAGENTS_BASE_URL`, `TRADINGAGENTS_MODEL` |

Keys are stored in `credentials.json` (readable only by the owner) and **never sent to anyone except their provider** (`docs/models.md`). Configuration priority: CLI flags → environment → `config.json` (`docs/configuration.md`).

### 4.3 Local configuration & storage (`docs/configuration.md`)

All state lives in `~/.tauric/tradingagents/` (movable via `TRADINGAGENTS_HOME`):

| File/dir | Contents |
|---|---|
| `config.json` | model, reasoning, provider, limits, sync |
| `credentials.json` | stored keys (private permissions) |
| `chatgpt-auth.json` | ChatGPT login |
| `history.jsonl` | terminal question history |
| `agents/`, `skills/` | user custom agents & skills |
| `sessions/` | stored sessions |
| `memory/` | recorded notes & decisions |

Other env vars: `TRADINGAGENTS_SYNC` (on/off), `TRADINGAGENTS_NO_UPDATE_CHECK`.

---

## 5. What CAN Be Used/Imitated for MyStockApp — and What Does NOT Fit

### 5.1 CAN be used / imitated ✅

1. **Multi-agent architecture pattern** (main agent + equity/macro/quant/risk + skills) — use as the blueprint for MyStockApp's AI Research module. The Markdown specifications in `specs/agents/` & `specs/skills/` can be adapted directly into MyStockApp agent definitions/prompts.
2. **Research skill catalogue (16 skills)** — the workflows `company-snapshot`, `full-analysis`, `earnings-preview/review`, `filing-review`, `dcf-valuation`, `relative-valuation`, `scenario-analysis`, `market-brief`, `sector-review`, `performance-comparison`, `technical-analysis`, `risk-assessment`, `portfolio-review`, `thesis-review` = a ready-made list of analysis features for MyStockApp.
3. **Numbered citation system + evidence store** — every number in a MyStockApp answer must carry its source (tool, query, data origin, date). Imitate `src/contracts/citations.ts`, `src/tools/evidence.ts`, `src/tools/evidence-store.ts`.
4. **Separation of deterministic compute from the LLM** — the `src/compute/` modules (correlation, technical indicators, risk, valuation, portfolio optimisation) can be re-implemented as a MyStockApp computation service (exact computed results, not from the LLM).
5. **Data tools list as an internal API specification** — `quote`, `price_history`, `statements`, `filings`, `news`, `macro_series`, `markets`, `screen`, `technicals`, `risk`, `portfolio`, `optimize`, `valuation` = the list of endpoints/functions the MyStockApp backend needs.
6. **Multi-provider LLM & model configuration** — the `src/models/` + `config.json`/env var pattern; MyStockApp should likewise not be locked to one provider, including a self-hosted option (Ollama/vLLM).
7. **Headless `--json` mode** — integration pattern: the research engine as a service called by the web backend, with results rendered in the web UI.
8. **Sessions + memory + PDF/Markdown report export** — the "research workspace" pattern (stored sessions, resume, report export) fits MyStockApp's web features well.
9. **Budget/limits per question & per agent** — a token & time cost-control mechanism (`src/config/limits.ts`, `src/agents/budget.ts`) is needed in the service.
10. **Apache-2.0 licence** — code may be used/modified/distributed (including commercially) provided the licence terms are followed (see §6).

### 5.2 Does NOT fit / do not imitate verbatim ❌

| Item | Reason | Implication for MyStockApp |
|---|---|---|
| **This is a CLI/terminal app, not a web app** | The entire UI is in `src/cli/` (React + Ink); there is no HTTP server, routing, multi-user auth, or web frontend | The UI must be built from scratch as a web app; only the engine/tool logic can be reused |
| **It does not execute trades** | "TradingAgents researches and answers; it does not place trades." (`README.md`) | If MyStockApp needs orders/brokers, take that from another repo (e.g. Freqtrade) — not from here |
| **No backtesting / algorithmic strategies** | No backtest module, live signals, or strategy execution | Take backtesting & strategies from FinRL / Freqtrade / ML-for-Trading |
| **Depends on the Tauric API (proprietary)** | The main data source (filings, statements, news) is the paid Tauric API; without a key, deep research functionality is crippled | MyStockApp needs alternative/open data sources (or a Tauric subscription) — do not assume free data |
| **Single-user, local** | State in `~/.tauric/tradingagents/`, local credential files, sync to a personal Tauric account | MyStockApp is personal single-user by decision, so this fits v1; a personal key store is still needed |
| **No real-time / streaming data** | Data is snapshots + history; no WebSocket/price stream | Live-price features in MyStockApp need a separate source/stream |
| **Skill `scripts/` are not executed** | "TradingAgents has no shell" (`docs/usage.md`) | If MyStockApp needs to execute analysis scripts (e.g. Python), it needs its own execution sandbox |
| **US-market focus** | Macro skill (`macro-outlook`) and filings (10-K/10-Q) are US-oriented | This fits MyStockApp's US stocks + ETFs universe; no IDX adaptation is needed in v1 |

---

## 6. Risks / Limitations & Licence Notes

### 6.1 Technical risks & limitations

1. **Tauric vendor dependence** — the core research data (filings, statements, news, estimates) comes from the proprietary Tauric API. Risks: price/availability changes, rate limits, and the Tauric account becoming a single point of failure. Mitigation: the provider abstraction in `src/data/router.ts` shows the right pattern — MyStockApp must have more than one data provider.
2. **LLM cost is not small** — multi-agent research (main + several specialists, each with a dozen steps) consumes many tokens per question. Without limits (`question.tokens`, `question.time`) costs can balloon.
3. **Answer quality = model + data quality** — LLM answers can still misinterpret even when numbers are cited; citations help auditing but do not remove the need for human verification. Not investment advice (there is no explicit disclaimer in the README — MyStockApp must add one).
4. **Long contexts & compaction** — deep research needs large contexts; `src/engine/compaction.ts` exists, but compaction risks losing detail/sources.
5. **No trading guardrails** — because it places no trades, there are also no execution risk controls; do not treat research output as an automatic buy/sell signal.
6. **Limited data coverage** — US stocks dominate; other markets, crypto, and other assets are not necessarily covered by its sources.
7. **Credential security** — keys are stored in local files; in a web service, key storage must use a secret manager / encryption, not plain files.
8. **Young repo (v1.0.1)** — internal APIs, skill/agent formats, and headless behaviour can change between releases; pin the version when adopting.

### 6.2 Apache-2.0 licence notes

- **Licence:** Apache License 2.0 (`LICENSE:1-3`, `package.json` `"license": "Apache-2.0"`, `README.md`).
- **Permitted:** use, modify, distribute, including for commercial products; no obligation to open-source derivative code (unlike GPL).
- **Obligations when reusing code:** (a) include a copy of the Apache-2.0 licence; (b) give attribution/copyright notice to Tauric Research on the files used; (c) mark files that were modified; (d) keep the `SPDX-License-Identifier: Apache-2.0` notice on derivative files (example: the header of `src/agents/builtin.generated.ts` — "Copyright 2026 Tauric Research / SPDX-License-Identifier: Apache-2.0").
- **No warranty:** the licence is "AS IS" — Tauric is not liable for losses from use of the code.
- **Additional note:** the Tauric API data & services are **not** part of the code licence — API use is subject to separate Tauric ToS/account terms. The "Tauric" name/brand may not automatically be used as the MyStockApp brand.
- **Action for MyStockApp:** create a `NOTICE`/`THIRD-PARTY-LICENSES` file listing TradingAgents + Apache-2.0 if adopting code/prompts/skills from this repo; show attribution on the About page.

---

## 7. Feature → Proposed MyStockApp Module Mapping Table

| # | TradingAgents feature (source) | Proposed MyStockApp module | Priority | Adaptation note |
|---|---|---|---|---|
| 1 | Natural-language stock research Q&A (`README.md`, `src/cli/`) | **AI Research Chat** (web) — research chat with streamed answers + a transparent "steps & tools" panel | P0 | Replace Ink/CLI with a web UI; keep process transparency |
| 2 | Main agent + 4 specialist agents (`specs/agents/`, `src/agents/`) | **Agent Orchestrator** — backend service that plans research & delegates to Equity/Macro/Quant/Risk sub-agents | P0 | Implement as a service (not a CLI); agent definitions adapted from Markdown |
| 3 | 16 research skills (`specs/skills/`) | **Research Playbooks** — ready-made analysis flow templates (Full Analysis, DCF, Earnings, etc.) the user can pick | P0 | Make them UI menus/templates; adapt SKILL.md into prompts + checklists |
| 4 | Numbered citations + evidence store (`src/contracts/citations.ts`, `src/tools/evidence*.ts`) | **Citation & Source Panel** — every number in an answer can be clicked to see its source, data date, and tool | P0 | Main differentiator; required from the start |
| 5 | Data tools: quote, price_history, statements, filings, news (`src/tools/`) | **Market Data Service** — MyStockApp internal API (REST) with pluggable providers (Tauric/Yahoo, etc.) | P0 | Router abstraction like `src/data/router.ts`; Yahoo Finance is the decided provider (D4) |
| 6 | Deterministic compute: technicals, correlation, risk, valuation, optimisation (`src/compute/`) | **Analytics Engine** — calculation service (indicators, portfolio risk, DCF, weight optimisation) with deterministic, cached results | P0 | Port the logic to the backend (TS or Python); results labelled `computed` |
| 7 | Plan mode (propose a plan first) (`docs/usage.md`, Modes) | **Plan Mode in chat** — before deep research, show a plan & ask the user to approve it | P1 | Improves cost control & user trust |
| 8 | Sessions + resume + memory (`src/engine/session.ts`, `memory.ts`) | **Research Workspace** — per-user research history, resume sessions, memory of preferences/decisions | P1 | Single-user personal use in v1 |
| 9 | PDF/Markdown export (`/export`, `src/cli/report/`) | **Export Report** — download research reports as PDF/Markdown from the web UI | P1 | Reuse the report structure (title, date, model, sources) |
| 10 | Headless `--json` mode (`src/headless/run.ts`) | **Research API (JSON)** — internal endpoint so other modules (dashboard, screener) can call the research engine | P1 | Design the API from the start; event streaming for the UI |
| 11 | Multi-provider LLM (`src/models/`, `docs/models.md`) | **LLM Provider Layer** — pick a provider/model; support self-hosted Ollama/vLLM | P1 | Per-user key management + encryption; note D5: the app itself must not make direct OpenAI API requests — any in-app LLM call is a new decision, ask the user first |
| 12 | Step/token/time limits (`src/config/limits.ts`, `src/agents/budget.ts`) | **Budget & Cost Guard** — token/time limits per question & per user; show cost estimates | P0 | Critical for a web service |
| 13 | Market brief, sector review, macro outlook (Markets skills) | **Market Dashboard** — daily market summary, sectors, macro (generated on schedule by the agent) | P1 | Needs a backend scheduler (cron) |
| 14 | Portfolio review, risk assessment (Risk skills) | **Portfolio Analyzer** — holdings list → risk analysis, correlation, alternative-weight scenarios | P1 | Needs user portfolio input (in TradingAgents this is analysis only, not execution) |
| 15 | Stock screening (`screen` tool, `src/compute/screen.ts`) | **Stock Screener** — filter stocks by fundamentals/technicals | P1 | Needs bulk fundamental data |
| 16 | Prediction markets (`src/data/polymarket/`) | **Event Odds Widget** (optional) — market odds for macro events | P2 | Nice-to-have; not core |
| 17 | Session sync to the Tauric cloud (`src/engine/sync.ts`) | **Cloud Sync / multi-device** — workspace sync across the user's devices | P2 | After auth & backend are stable |
| 18 | Self-update & changelog (`src/cli/self-update.ts`) | **Admin: update & changelog** — engine update mechanism on the server (not on the client) | P2 | Internal/ops only |

### What does NOT come from this repo (taken from other repos)

| MyStockApp need | More suitable source |
|---|---|
| Order execution / paper trading / live trading | Freqtrade |
| Strategy backtesting & RL trading | FinRL, machine-learning-for-trading |
| Bloomberg-like capital-market research terminal | FinceptTerminal |
| Web UI (this repo is a CLI) | Built new for MyStockApp |

---

## 8. Executive Summary (for planning decisions)

TradingAgents is the **best architecture reference** among the 5 repos for the "AI research assistant" side of MyStockApp: the main agent + specialists + skills + strict citations + deterministic compute pattern is highly worth imitating. But this repo is **not a web app framework and not a trading system** — it is a research CLI that depends on the proprietary Tauric API. The right adoption strategy is: **imitate the architecture, skills, and citation contracts; port the compute modules & data tools to the web backend; use data sources that fit the decided needs (Yahoo Finance for US stocks + ETFs); and take execution/backtesting from other repos.** All code adoption must comply with Apache-2.0 (attribution + licence copy + mark modifications).

---

## 9. Evidence List (files read)

- `README.md` — identity, quick start, model table, architecture, agents & skills table, licence
- `package.json` — version 1.0.1, Apache-2.0 licence, engines Node ≥22, bin `tradingagents`, dependencies (AI SDK, Ink/React, yahoo-finance2, pdfkit, zod)
- `docs/usage.md` — terminal, auto/plan modes, sources, one-shot/headless, sessions, custom agents & skills, sync, limits
- `docs/models.md` — LLM providers, key env vars, reasoning, OpenAI-compatible servers
- `docs/configuration.md` — `~/.tauric/tradingagents/`, `config.json`, env vars, settings priority
- `src/` (listing) — `cli/`, `engine/`, `agents/`, `tools/`, `compute/`, `data/`, `models/`, `config/`, `contracts/`, `headless/`, `store/`
- `src/agents/`, `src/data/`, `src/tools/`, `src/compute/`, `src/engine/`, `src/models/` (per-directory listings)
- `src/agents/builtin.generated.ts` — 4 built-in agents + each agent's tool list & prompts
- `specs/agents/` — `equity.md`, `macro.md`, `quant.md`, `risk.md`
- `specs/skills/` — 16 skill directories (each with `SKILL.md`)
- `LICENSE:1-3` — Apache License Version 2.0
- Repo root — `CHANGELOG.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/install.md`, `scripts/`, `assets/`, `licenses/`
