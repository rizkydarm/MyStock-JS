# MyStockApp

> Status: **planning finished for the research phase, updated 2026-11-27** following the user's decisions.
> Started: 2026-11-27 · Updated: 2026-11-27
> Working location: `~/Projects/MyStock/`
> Document language: English. Interaction with the user: Bahasa Indonesia. UI language: English.

## What is this?

MyStockApp is a **personal system for 1 person (the user alone)** — an **AI agent + web app** — that combines the best features of the 6 open-source repos below, with an approach similar to reverse engineering: study how each repo works, take its patterns/ideas/architecture, then rebuild them as one coherent system — **not** by pasting raw code.

**System model decided by the user (2026-11-27):**

- **The AI agent is the centre.** The user interacts mostly with the AI agent. The agent does the processing: calling APIs, calling functions/tools, running ML, processing data, running backtests, and managing paper trading.
- **The web is visualisation only.** The web shows the agent's work (dashboard, charts, research, backtest reports, portfolio) and **executes no program at all**. The web still calls APIs — only to read data and to **CRUD the user's watchlists**, like the Yahoo Finance app.
- **Universe: US stocks + ETFs only.** No IDX. Examples in these documents use AAPL, SPY, QQQ, and US dollars.
- **Personal use only.** Not for sale, not for many users. That is why licensing is simplified (see `06-LISENSI-DAN-RISIKO.md`) — the user does not need to think about it.

Principles used throughout this planning:

1. **Imitate ideas & patterns, do not copy code** — unless the licence allows it and attribution is given.
2. **Agent first, web follows.** All execution (data, backtest, ML) goes through agent/tools; the web never runs a program.
3. **Web app first, live trading later (or not at all in v1)** — v1 = analysis + research + paper trading + backtesting, all via the agent.
4. **Evidence first, claims later** — every backtest must have an evidence boundary, walk-forward validation, and honesty metrics (Deflated Sharpe, etc.). Never promise profit.
5. **One source of truth for data & experiments** — config, run logs, and artefacts are recorded.

## Agent runtime (D5) — read this first

The user runs AI agents in their own harnesses (agy, Claude, OpenCode, …). **Each agent only runs inside its own harness.** There is **no BYOK LLM key and no direct OpenAI API request** from the app. An agent working in this folder works by **reading the documents in this folder** — starting with `~/workspace/MyStock/AGENTS.md` and `docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md`. If the app itself ever needs an LLM call, that is a new decision — ask the user first.

## Repos already cloned

All clones are **shallow clones (`--depth 1`)** — code + README complete, without the full git history. Total ±644 MB for the 6 repos (the `rea/` repo, 170 MB, was deleted on 2026-11-27 — see below).

| # | Repo | Size | Licence | Main role for MyStockApp |
|---|------|------|---------|--------------------------|
| 1 | [TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents) | 13 MB | Apache-2.0 | Multi-agent AI research + citations — the main agent pattern |
| 2 | [Fincept-Corporation/FinceptTerminal](https://github.com/Fincept-Corporation/FinceptTerminal) | 120 MB | **AGPL-3.0** | Research terminal: dashboard, screener, portfolio, data hub |
| 3 | [freqtrade/freqtrade](https://github.com/freqtrade/freqtrade) | 57 MB | **GPL-3.0-only** | Bot engine: backtesting, hyperopt, dry-run/paper trading |
| 4 | [AI4Finance-Foundation/FinRL](https://github.com/AI4Finance-Foundation/FinRL) | 33 MB | MIT | DRL trading: envs, A2C/DDPG/PPO/SAC/TD3 agents, train-test-trade pipeline |
| 5 | [stefan-jansen/machine-learning-for-trading](https://github.com/stefan-jansen/machine-learning-for-trading) | 288 MB | MIT (code) | ML methodology: features, models, validation, costs, risk, MLOps |
| 6 | [AI4Finance-Foundation/FinRL-Trading](https://github.com/AI4Finance-Foundation/FinRL-Trading) | 133 MB | Apache-2.0 | FinRL-X, the production successor to FinRL: weight-centric strategy pipeline, `bt` backtesting, ML stock selection, local-first data cache (added 2026-11-27) |

Folder structure:

```
~/workspace/MyStock/
├── AGENTS.md                     <- entry point for any AI agent/harness
├── TradingAgents/
├── FinceptTerminal/
├── freqtrade/
├── FinRL/
├── FinRL-Trading/
├── machine-learning-for-trading/
└── docs/
    ├── 00-README.md                  <- this file
    ├── 01-VISI-DAN-RUANG-LINGKUP.md
    ├── 02-ARSITEKTUR-MyStockApp.md
    ├── 03-FITUR-DAN-PRIORITAS.md
    ├── 04-DATA-DAN-MODEL-AI.md
    ├── 05-RENCANA-PELAKSANAAN.md
    ├── 06-LISENSI-DAN-RISIKO.md
    ├── 07-KEBUTUHAN-DAN-KEPUTUSAN.md
    ├── 08-SOP-REPEATABLE.md
    └── reverse-engineering/
        ├── 01-TradingAgents.md          (~36 KB)
        ├── 02-FinceptTerminal.md        (~43 KB)
        ├── 03-freqtrade.md              (~48 KB)
        ├── 04-FinRL.md                  (~44 KB)
        ├── 05-machine-learning-for-trading.md  (~53 KB)
        ├── 11-FinRL-Trading.md              (~63 KB)
        ├── 06-TradingAgents-Pemrosesan.md       (~13 KB)
        ├── 07-FinceptTerminal-Pemrosesan.md     (~82 KB)
        ├── 08-freqtrade-Pemrosesan.md           (~79 KB)
        ├── 09-FinRL-Pemrosesan.md               (~74 KB)
        └── 10-ML-for-Trading-Pemrosesan.md      (~174 KB)
```

## About `rea` — decided (D6)

`rea` (Reverse Engineer Anything, `morluto/rea`) was **deleted on 2026-11-27 and is not needed**. It is not a Python repo analyser: from its README, rea is an MCP/CLI for analysing **native binaries, JavaScript/Electron apps, .NET assemblies, and websites**, with providers such as Hopper/Ghidra/IDA.

For these 6 repos — whose source is already open — the most accurate extraction is reading the README + code structure directly, and that is what was done (see `docs/reverse-engineering/`, including the processing API/function maps `06–10` and the FinRL-Trading profile `11`). Do not reinstall rea.

## How to read these documents

| Document | To answer the question… |
|---|---|
| `01-VISI-DAN-RUANG-LINGKUP.md` | What is MyStockApp, for whom, what is in/out of scope? |
| `02-ARSITEKTUR-MyStockApp.md` | What does the system look like? Agent, API, visualisation web? |
| `03-FITUR-DAN-PRIORITAS.md` | Which features, priorities P0/P1/P2, and from which repo? Which run via the agent, which on the web? |
| `04-DATA-DAN-MODEL-AI.md` | Where does data come from, which indicators/models, how to backtest honestly? |
| `05-RENCANA-PELAKSANAAN.md` | Work order, phases, milestones, estimates, testing & deployment? |
| `06-LISENSI-DAN-RISIKO.md` | What may/may not be copied? Legal, data, and trading risks? (Simplified: personal use.) |
| `07-KEBUTUHAN-DAN-KEPUTUSAN.md` | What has the user decided, what is still open, what is needed before coding? |
| `08-SOP-REPEATABLE.md` | How to repeat this process in another session / for another repo? |
| `reverse-engineering/01–05, 11` | Detailed evidence per repo: architecture, features, strengths, mapping |
| `reverse-engineering/06–10` | Processing API/function maps per repo (compute, backtesting, ML, DRL — not just get-info APIs) |

## Decisions already made by the user (2026-11-27)

1. **Use: personal, 1 user, not for sale / not used by many people.** Licensing simplified — see `06-LISENSI-DAN-RISIKO.md`.
2. **Market universe: US stocks + ETFs only.** IDX is not in v1.
3. **System model: AI agent + web app.** The agent processes everything; the web is visualisation only + watchlist CRUD via API, with no program execution.
4. **Live trading:** v1 has **no** live trading (paper trading only).
5. **Data provider (D4): Yahoo Finance only.** Validated 2026-11-27: AAPL/SPY/QQQ, 5 years daily, 1,255 points each, 0 empty closes, USD, no API key needed.
6. **Agent runtime (D5): NOT BYOK, NOT direct OpenAI API requests.** The user runs AI agents in their own harnesses (agy, Claude, OpenCode); each agent only runs inside its own harness; agents in this folder work by reading these documents.
7. **rea (D6): deleted, not needed.**
8. **Language (D7): UI in English, all documents in English, user interaction with the AI agent in Bahasa Indonesia.**
9. **GPU training:** via Google Colab via colab-cli, not on the cloud VM.

## What is still open

- Defaults to confirm in one line when Fase 0 starts (not user decisions yet, changeable in Fase 0): data Yahoo Finance (free, MVP — now confirmed, see D4 above), agent runtime as in D5, UI in English, no container (venv Python + Node directly) because Docker was not installed on this VM.
- GPU training via Google Colab via colab-cli (user will connect it when needed).

## Disclaimer

These documents are **planning & research, not financial advice**. No strategy in the source repos is guaranteed profitable, and MyStockApp must never claim otherwise. All backtests and AI signals are research aids.
