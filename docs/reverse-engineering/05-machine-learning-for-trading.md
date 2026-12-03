# 05 — Reverse Engineering: machine-learning-for-trading (Stefan Jansen, 3rd Edition)

> **Repo:** `~/workspace/MyStock/machine-learning-for-trading`
> **Upstream:** <https://github.com/stefan-jansen/machine-learning-for-trading>
> **Author:** Stefan Jansen — *Machine Learning for Trading, 3rd Edition*
> **Analysis method:** read-only (only `muse.read`, no exec/terminal/git/install/run). Evidence is file paths inside the repo.
> **Main sources:** `README.md`, `docs/what-this-is.md`, `docs/installation.md`, `data/README.md`, `case_studies/README.md`, `LICENSE`, and top-level directory listings of chapters `01_…` to `27_…` + `case_studies/`.
> **Document status:** planning only — **do not code yet**. This document is MyStockApp planning material, not a code copy.
> **MyStockApp context:** personal use, 1 user only; US stocks + ETFs only; AI agent + web app where the web is visualisation only; v1 = stock research + backtesting + paper trading (DCA simulation, $100/month virtual), no live trading. Data provider: Yahoo Finance.

---

## 1. Repo Identity

| Attribute | Fact (with evidence) |
|---|---|
| **What it is** | Companion code for the book *Machine Learning for Trading, 3rd Edition*: "Build, test, and deploy ML-driven trading strategies, from data sourcing to live execution." — `README.md`, opening lines |
| **Scale of contents** | **27 chapters + 9 case studies**, rebuilt from scratch around one end-to-end workflow. The 2nd edition remains available on the `second-edition` branch (`git checkout second-edition`) — `README.md` |
| **Book structure** | 1 opening chapter (Ch1) + 6 workflow parts + 1 closing chapter (Ch27). Each chapter = 1 directory containing Jupytext notebooks (paired `.py` + `.ipynb`) + a guide `README.md` — `README.md`, "The Code, Chapter by Chapter" section |
| **Code licence** | **MIT License** — `LICENSE` (Copyright (c) 2024-2026 Stefan Jansen). `README.md`, License section: "Code: MIT License · Book content: © 2026 Stefan Jansen. All rights reserved." |
| **Language / main stack** | **Python** (Jupytext notebooks `.py`/`.ipynb`, `pyproject.toml` + `uv.lock`, `uv` package manager, Docker). Data layer: **Polars** ("The data layer moves to Polars for fast, expression-based manipulation"). Modelling/visualisation: **PyTorch, LightGBM, Optuna, Plotly** — `README.md` ("What's New in the Third Edition") and `docs/installation.md` |
| **Supporting stack** | scikit-learn, XGBoost, CatBoost, SHAP, Hugging Face Transformers, sentence-transformers, FinBERT, NumPy/SciPy/Pandas/PyArrow, Matplotlib/Seaborn — `docs/installation.md` ("How pyproject.toml Works") |
| **Repo size** | **±288 MB — the largest of the 5 MyStock repos** (per assignment brief; not re-measured here because this analysis is read-only, without exec). Size contributors: git history ±0.9 GB (per `docs/installation.md` — note: this figure refers to history, not the working tree), free datasets ±4.1 GB (separate from the repo, see §6), and downloadable case study artefacts ±3.1 GB for 9 case studies (`docs/what-this-is.md`) |
| **Install disk requirement** | ±16 GB total (environment ±11 GB + free datasets ±4 GB + git history ±0.9 GB); `ml4t` Docker image ±13 GB (±12 GB x86, ±3 GB ARM64) — `README.md` ("Quick Start") and `docs/installation.md` |
| **Repo layout** | `01_process_is_edge/ … 27_systematic_edge/` (27 chapters), `case_studies/`, `data/` (download script + loaders), `utils/` (config, paths, CV, modelling), `scripts/` (verify install, sync notebooks, artefacts), `tests/` (Papermill + unit guards, CI), `envs/` (Dockerfile per image), `docs/`, `docker-compose.yml`, `pyproject.toml`/`uv.lock`, `matplotlibrc` — `README.md` ("Repository Layout") |
| **Docker images** | `ml4t` (default, all chapters + case studies, CPU), `ml4t-gpu` (NVIDIA runtime), `ml4t-py312` (Python 3.12 for signatory/esig/gensim/tfcausalimpact, ±10 notebooks), `benchmark` (TimescaleDB/ClickHouse/QuestDB/InfluxDB), `rapids` (RAPIDS cuML + LightGBM CUDA, local build) — `README.md` and `docs/installation.md` |

### 1.1. What is new in the 3rd edition (vs earlier editions)

Source: `README.md` — "What's New in the Third Edition".

- **Wider model toolkit:** gradient boosting (XGBoost, LightGBM, CatBoost) → deep time-series (PatchTST, iTransformer, TSMixer, TCN, Mamba) → new tabular & latent-factor models (TabPFN, TabM, conditional & supervised autoencoder).
- **Dedicated strategy-design chapters:** transaction costs (Ch18) and risk management (Ch19) are now full chapters — previously absent.
- **Full production track:** live trading (Interactive Brokers, Alpaca, QuantConnect), MLOps & governance (drift detection, safe rollout, circuit breaker, feature store, experiment tracking).
- **Generative AI:** SEC-filing-based RAG, knowledge graphs & Graph RAG, autonomous multi-agent research systems.
- **Causal ML:** Double ML, Bayesian Structural Time Series, causal discovery.
- **Reinforcement learning:** optimal execution, market making with inventory, deep hedging.
- **Synthetic financial data:** TimeGAN, Tail-GAN, Sig-CWGAN, diffusion-based generators — for validation when history is short.
- **Methodological rigour as a main topic:** evidence boundary, walk-forward CV, Deflated Sharpe Ratio, Rademacher Anti-Serum, White's Reality Check, conformal prediction.

---

## 2. End-to-End Workflow & Evidence Boundary

### 2.1. Flow diagram (narrative from `README.md` + `assets/workflow.png`)

```
RESEARCH IDEAS / DATA INFRASTRUCTURE
  Ch2  Data universe (8 asset classes, data quality, storage)
  Ch3  Microstructure (ITCH, LOB, bar sampling)
  Ch4  Fundamental & alternative data (SEC EDGAR, macro, on-chain, prediction markets)
  Ch5  Synthetic data (GAN/diffusion — validation when history is short)
        │
  Ch6  Strategy research framework (universe, decision schedule, cost model, evaluation protocol, run log)
  Ch7  Defining the learning task (labels, IC, feasibility, multiple-testing)
  Ch8  Financial feature engineering (5 price-feature families + selection)
  Ch9  Model-based features (Kalman, GARCH, HMM, spectral, path signatures)
  Ch10 Text features (TF-IDF → FinBERT, NER, news-return signals)
        │
  Ch11 Linear baseline (Ridge/LASSO/Elastic Net, conformal, SHAP)
  Ch12 Gradient boosting & advanced tabular (XGBoost/LightGBM/CatBoost, Optuna, TabPFN/TabM)
  Ch13 Deep learning time-series (LSTM, N-BEATS, PatchTST, iTransformer, TFT, TSMixer, TCN, Mamba)
  Ch14 Latent factor models (PCA/IPCA, autoencoders, SDF)
  Ch15 Causal ML (Double ML, BSTS, PCMCI/NOTEARS/VAR-LiNGAM)
        │
  ════════ EVIDENCE BOUNDARY ════════
  (the dividing line between exploration and confirmation — see §2.2)
        │
  Ch16 Strategy simulation / backtesting (falsification, not optimisation)
  Ch17 Portfolio construction (mean-variance, HRP, Kelly, conformal sizing)
  Ch18 Transaction costs (spread, market impact, VWAP/TWAP, Almgren-Chriss, breakeven)
  Ch19 Risk management (VaR/CVaR, drawdown, stress tests, kill switch, deep hedging)
  Ch20 Strategy synthesis (what was learned from 9 experiments)
        │
  Ch21 RL execution & hedging (DQN/PPO/SAC, market making, PFHedge)
  Ch22 RAG for financial research (SEC filings, hybrid retrieval, evaluation)
  Ch23 Knowledge graphs (Graph RAG, GNN, temporal leakage prevention)
  Ch24 Autonomous agents (ReAct, ToT, Reflexion, LangGraph, multi-agent debate)
        │
  Ch25 Live trading systems (IB, Alpaca, QuantConnect, order lifecycle)
  Ch26 MLOps & governance (drift, safe rollout, circuit breaker, feature store, MLflow)
        │
  ════ FEEDBACK LOOP: retrain / pause / retire ════
  (strategies whose edge weakens are retrained, paused, or retired)
        │
  Ch27 The Systematic Edge (philosophy, quant careers, further research)
```

Flow source: `README.md` ("The whole book traces one path: from data infrastructure and strategy research, across an evidence boundary … to deployment and monitoring, with a feedback loop that retrains, pauses, or retires a strategy as its edge decays").

### 2.2. Evidence boundary — the key concept to imitate

- **Definition:** an explicit line between **exploration (tuning)** and **confirmation (evaluation)**. Once a data window has been used as a holdout/confirmation, it **must never be used again for tuning** — if violated, the backtest becomes invalid.
- **Implementation evidence in the repo:**
  - `06_strategy_definition/exploration.md` + notebook `02_cv_foundations.py` (Ch6) — CV foundations.
  - `case_studies/RUN_LOG.md` + `run_log/registry.db` — every run is given a hash of its config (content-addressed); the registry is the single source of truth for results. There are guard tests such as `test_a_spent_holdout_window_refuses_at_registration.py` and `test_holdout_second_look_refusal.py` in `tests/` — a spent holdout is **rejected** at registration.
  - `docs/what-this-is.md` §1–§2: downloaded result artefacts (860 training runs, 1,119 prediction sets, 11,099 backtests for 9 case studies) are used as analysis inputs without retraining — separating "already-confirmed results" from "new experiments" (new experiments must be created as writable experiments via `scripts/create_experiment.py`, not by changing the release baseline).
- **Implication for MyStockApp:** this is a **key differentiating feature** worth adopting — every backtest/experiment in MyStockApp must record: config hash, the fold/window used, whether the holdout has been "spent", and its status (exploration vs confirmation). Without this, no performance metric in the MyStockApp UI can be trusted.

### 2.3. Key modules per part

#### Part 0 — Opening & closing

| Chapter | Directory | Key contents |
|---|---|---|
| Ch1 The Process Is Your Edge | `01_process_is_edge/` | Process discipline > model sophistication; regime detection on factor returns & macro indicators; evidence boundary. Notebooks: `factor_regimes.py`, `macro_regimes.py` |
| Ch27 The Systematic Edge | `27_systematic_edge/` | Systematic philosophy, quant career paths, learning resources, research frontier, building your own edge. Only `README.md` (no notebooks) |

#### Part I — Financial Data (Ch2–5)

| Chapter | Directory | Key modules |
|---|---|---|
| Ch2 The Financial Data Universe | `02_financial_data_universe/` (22 notebooks) | Survey of 8 asset classes; quantifying survivorship bias; storage benchmarks (Parquet, DuckDB, kdb+, TimescaleDB); data quality framework; EDA for US equities/ETFs/futures/options/crypto/FX; data management & incremental updates; Pandas vs Polars benchmarks |
| Ch3 Market Microstructure | `03_market_microstructure/` (18 notebooks + `limit_orderbook.py`, `itch_message_specs.py`) | Parsing NASDAQ ITCH, limit order book reconstruction (ITCH, Databento MBO, IEX, AlgoSeek TAQ), validated Lee-Ready trade classification, bar sampling methods — **dollar bars give the best return normality**; jump detection |
| Ch4 Fundamental & Alternative Data | `04_fundamental_alternative_data/` (14 notebooks) | Point-in-time SEC EDGAR pipeline (XBRL, 10-K/10-Q/8-K, Form 4 insider, 13F), entity resolution across identifier systems, FRED macro & commodities, alt-data evaluation (on-chain crypto, DeFi TVL, Kalshi/Polymarket) |
| Ch5 Synthetic Financial Data | `05_synthetic_data/` (8 notebooks + `timegan_metrics.py`) | TimeGAN, Tail-GAN, Sig-CWGAN, Diffusion-TS, GT-GAN (irregular), LLM tabular (GReaT), DP-GAN; fidelity–utility–privacy evaluation framework |

#### Part II — Research Design & Feature Engineering (Ch6–10)

| Chapter | Directory | Key modules |
|---|---|---|
| Ch6 Strategy Research Framework | `06_strategy_definition/` (3 notebooks + `exploration.md`) | Universe rules, decision schedule, cost model, evaluation protocol, run logging; introduction to the 9 case studies; walk-forward CV discipline (Ch7–20) |
| Ch7 Defining the Learning Task | `07_defining_the_learning_task/` (9 notebooks) | Forward-return / **triple-barrier** / trend-scanning labels; information coefficient (IC), quantile analysis, feasibility screen; multiple-testing controls (BH-FDR, **Deflated Sharpe Ratio**); causal plausibility check; ml4t library ecosystem |
| Ch8 Financial Feature Engineering | `08_financial_features/` (7 notebooks + `case_study_feature_summary.py`) | **5 price-feature families** (momentum, reversal, volatility, liquidity, microstructure), structural & cross-instrument features, macro & calendar context, feature selection + robustness testing, event studies |
| Ch9 Model-Based Feature Extraction | `09_model_based_features/` (14 notebooks) | Stationarity diagnostics, Kalman filter, Fourier/wavelet spectral features, GARCH volatility, HMM regime probabilities, path signatures, fractional differencing, ARIMA/HAR/rough-vol — all point-in-time correct |
| Ch10 Text Feature Engineering | `10_text_feature_engineering/` (9 notebooks) | BoW → transformers: TF-IDF, Word2Vec/GloVe, LSTM sequences, **FinBERT sentiment**, fine-tuned financial NER, news-return signal construction |

#### Part III — Model Development (Ch11–15)

| Chapter | Directory | Key modules |
|---|---|---|
| Ch11 The ML Pipeline | `11_ml_pipeline/` (8 notebooks) | Ridge/LASSO/Elastic Net as the **baseline every other model must beat**; logistic regression for direction; SHAP interpretability; **conformal prediction** for uncertainty; cross-case-study comparison |
| Ch12 Gradient Boosting & Advanced Tabular | `12_gradient_boosting/` (12 notebooks) | XGBoost, LightGBM, CatBoost + multi-objective Optuna tuning; deep tabular alternatives TabPFN & TabM; TreeSHAP; **gradient boosting = the strongest tabular model in most case studies** |
| Ch13 Deep Learning for Time Series | `13_dl_time_series/` (12 notebooks + `dl_sequences.py`) | LSTM, N-BEATS, PatchTST, iTransformer, TFT, TSMixer, TCN, Mamba vs the LTSF-Linear debate; a framework for when depth helps; foundation models; uncertainty quantification |
| Ch14 Latent Factor Models | `14_latent_factors/` (9 notebooks) | PCA eigenportfolios, IPCA (time-varying loadings), conditional & supervised autoencoders, adversarial SDF estimation, yield curve decomposition |
| Ch15 Causal Machine Learning | `15_causal_estimation/` (11 notebooks) | **Double Machine Learning** (econml) for factor treatment effects, Bayesian Structural Time Series for event impact (Fed announcements), causal discovery PCMCI / NOTEARS / VAR-LiNGAM, ADIA benchmark, factor zoo validation |

#### Part IV — Strategy Implementation (Ch16–20)

| Chapter | Directory | Key modules |
|---|---|---|
| Ch16 Strategy Simulation | `16_strategy_simulation/` (18 notebooks + `validation/`, `resources/`) | **Backtesting as falsification** (not optimisation); trading protocol specification; vectorised vs event-driven engines; ETF baselines; regime diagnostics; overfitting controls: **Deflated Sharpe Ratio, Rademacher Anti-Serum, White's Reality Check**; cross-engine parity (vectorbt, backtrader, zipline, LEAN) |
| Ch17 Portfolio Construction | `17_portfolio_construction/` (12 notebooks + `deepm/`) | Scores → portfolio: mean-variance & its pitfalls, **Hierarchical Risk Parity (HRP)**, Kelly criterion, **conformal position sizing**, deep allocation, controlled allocator comparison |
| Ch18 Transaction Costs | `18_transaction_costs/` (12 notebooks) | Cost taxonomy, spread estimation, market impact calibration, execution algorithms (VWAP, TWAP, **Almgren-Chriss**), transaction-cost analysis, **breakeven costs that vary widely per asset class** |
| Ch19 Risk Management | `19_risk_management/` (11 notebooks) | VaR & CVaR, drawdown & path-risk control, factor/sector exposure decomposition, stress testing, adaptive risk overlay, **deep hedging**, kill switch; overlay effectiveness turned out to be strategy-specific |
| Ch20 Strategy Synthesis | `20_strategy_synthesis/` (8 notebooks) | Synthesis of 9 experiments: IC-Sharpe decorrelation, Fundamental Law diagnostics, **model-family cascade**, cost-survival analysis, holdout failure modes |

#### Part V — Advanced AI (Ch21–24)

| Chapter | Directory | Key modules |
|---|---|---|
| Ch21 RL for Execution & Hedging | `21_rl_execution_hedging/` (7 notebooks + `rl_environments.py`, `market_making_env.py`, `crypto_execution_env.py`) | MDP formulation for finance, DQN/PPO/SAC, optimal execution, market making with inventory management, deep hedging (PFHedge), inverse RL for strategy recovery, **sim-to-real gap** |
| Ch22 RAG for Financial Research | `22_rag_financial_research/` (8 notebooks) | SEC-filing-based RAG: ingestion, domain-specific embeddings, hybrid retrieval + re-ranking, constraint-based prompting, evaluation (RAGAS) & failure diagnostics, transition to agentic workflows; RAG security |
| Ch23 Knowledge Graphs | `23_knowledge_graphs/` (10 notebooks) | Graph construction from SEC filings (supply chains, institutional holdings), **Graph RAG** for multi-hop reasoning, GNN embeddings & centrality as ML features, network-based portfolios, temporal leakage prevention |
| Ch24 Autonomous Agents | `24_autonomous_agents/` (11 notebooks + `agent_*.py`: pipeline, tools, schemas, observability, providers) | ReAct / Tree of Thoughts / Reflexion architectures, memory systems, tool contracts, engineering stack (LangGraph, Claude SDK), stateful equity research agent, multi-agent forecasting with **adversarial debate**, production evaluation & governance |

#### Part VI — Production (Ch25–26)

| Chapter | Directory | Key modules |
|---|---|---|
| Ch25 Live Trading Systems | `25_live_trading/` (13 notebooks + `async_utils.py`, `demo_artifacts.py`) | Research → production bridge framework: **Interactive Brokers & Alpaca** integration (paper trading), managed platform **QuantConnect**, order lifecycle management (state machine), pipeline verification, operational readiness, safety/risk demos, per-case-study deployment loop (ETFs, crypto funding, FX) |
| Ch26 MLOps & Governance | `26_mlops_governance/` (7 notebooks) | Failure taxonomy (pipeline divergence vs performance decay), **drift detection** (monitoring + online), **safe model rollout**, **circuit breaker**, feature store (**Feast**, including live), experiment tracking (**MLflow**) |

### 2.4. Supporting infrastructure (not chapters)

| Location | Role |
|---|---|
| `data/` + `data/__init__.py` | Single import point for all loaders; all loaders return **Polars DataFrames** with a consistent API; canonical schema: entity column `symbol` (futures: `product`), time column `timestamp`. `DataNotFoundError` gives download instructions when data is missing — `data/README.md` |
| `data/download_all.py` | Orchestrator for downloading all datasets (`--free-only`, `--skip-firm-characteristics`, `--update`) |
| `utils/` (`config.py`, `paths.py`, `cv_splits.py`, `modeling.py`, `data_quality.py`, `reproducibility.py`, `predictions_cache.py`, `storage_benchmarks.py`, `style.py`) | Shared code: config, paths, CV splits, modelling, data quality, reproducibility |
| `scripts/` | Utilities: `verify_installation.py` (PASS/FAIL gate), `download_artifacts.py` (download verified case study results without retraining), `create_experiment.py` (writable experiment copies), `sync_notebooks.py` (sync Jupytext `.py` ↔ `.ipynb`), `pre_run_gate.py`, artefact/registry audit |
| `tests/` | Papermill execution + unit guards run by CI; includes anti-leakage & holdout guards (see §2.2) |
| `envs/` | Dockerfile per image (`ml4t`, `py312`, `benchmark`, `rapids`) |
| `case_studies/config/` + `case_studies/{cs}/config/setup.yaml` | SSOT (single source of truth) per case study: universe, labels, decision cadence, costs, backtest sweep, GBM device; training presets in `config/training/{label}.yaml` and `case_studies/config/{model_type}/{preset}.yaml` — `docs/what-this-is.md` §2: changing a case study's behaviour = editing config, not code |

---

## 3. Feature & Method Catalogue (what MyStockApp can imitate)

### 3.1. Price-feature families (Ch8 — `08_financial_features/`)

Five price families + three additional feature groups:

1. **Momentum:** cumulative returns (1D/5D/10D/20D/60D), moving averages (5/10/20/60/120/252), cross-sectional ranks, relative strength.
2. **Reversal:** 1-day returns, long-term reversals (1y, 2y, 3y), turnover-adjusted reversal.
3. **Volatility:** rolling realised volatility (5/10/20/60), volatility-of-volatility, normalised volatilities (Bollinger-like), **GARCH forecasts**, **range-based volatility (Parkinson, Garman-Klass)**.
4. **Liquidity:** turnover, Amihud illiquidity, bid-ask proxy (Corwin-Schultz), trading activity changes.
5. **Microstructure:** Kyle's lambda (market impact), order-flow imbalance, bid-ask spread dynamics, price-impact curves.
6. **Structural:** corporate actions (splits, dividends, buybacks), earnings announcements, valuation ratios, analyst coverage, index membership.
7. **Cross-instrument:** sector/industry factors, cross-sectional factors (value, growth, size, quality), cross-asset correlations.
8. **Macro & calendar:** interest rates, inflation, GDP, employment, market breadth, calendar effects (day-of-week, month, quarter).

### 3.2. Label methods (Ch7 — `07_defining_the_learning_task/`)

| Method | Description |
|---|---|
| **Forward-return labels** | Return at horizon H (e.g. 5-day, 20-day) |
| **Triple-barrier method** | Labels from hitting a profit-take / stop-loss / time barrier first — controls the reward/risk asymmetry (the standard label method in this book) |
| **Trend-scanning labels** | Trend strength from time-series momentum filters |
| **Meta-labels** | Secondary model that decides whether to take the primary model's signal |

### 3.3. Model families (Ch11–15)

| Family | Models |
|---|---|
| Linear baseline | Ridge, LASSO, Elastic Net, logistic regression (direction) |
| Gradient boosting (strongest tabular in most case studies) | XGBoost, LightGBM, CatBoost |
| Deep tabular | TabPFN, TabM |
| Deep time-series | LSTM, N-BEATS, PatchTST, iTransformer, TFT, TSMixer, TCN, Mamba |
| Latent factor | PCA, IPCA, conditional autoencoder, supervised autoencoder, adversarial SDF |
| Causal | Double ML, BSTS, PCMCI, NOTEARS, VAR-LiNGAM |
| RL (execution/hedging) | DQN, PPO, SAC, PFHedge |

### 3.4. Validation & anti-overfitting methods (Ch7, Ch16, Ch20)

| Method | Role |
|---|---|
| **Purged walk-forward CV** | Walk-forward with an embargo gap between train and test — prevents leakage from serial correlation |
| **Deflated Sharpe Ratio (DSR)** | Adjusts the Sharpe ratio for the number of trials and selection bias |
| **Rademacher Anti-Serum** | Detects whether a "winning" strategy is statistically indistinguishable from noise |
| **White's Reality Check** | Tests whether the best of many strategies is really better than a benchmark |
| **Model-family cascade** | Test a simple model first; only go deeper if the simple model fails (saves compute and reduces overfitting) |
| **Cross-engine parity** | The same strategy run in vectorbt, backtrader, zipline, and LEAN must give the same results — otherwise there is a bug in one engine |

### 3.5. Backtest & portfolio methods (Ch16–19)

- **Backtest engine:** vectorised + event-driven, cross-engine parity checks.
- **Portfolio construction:** mean-variance, Hierarchical Risk Parity (HRP), Kelly, conformal sizing.
- **Transaction costs:** spread estimation, market impact calibration, Almgren-Chriss, breakeven cost analysis.
- **Risk:** VaR/CVaR, drawdown control, stress tests, kill switch, deep hedging.

### 3.6. LLM / agent methods (Ch22–24)

- **RAG:** SEC-filing retrieval, hybrid search + re-ranking, RAGAS evaluation.
- **Knowledge graphs:** entity extraction from filings, Graph RAG, GNN embeddings.
- **Agents:** ReAct, Tree of Thoughts, Reflexion, LangGraph, multi-agent debate (adversarial).

---

## 4. The 9 Case Studies

Source: `case_studies/README.md`.

| # | Case study | Directory | Universe & main label |
|---|---|---|---|
| 1 | US Equity Momentum | `case_studies/us_equities_panel/` | S&P 500 constituents; triple-barrier labels; GBM baseline |
| 2 | ETF Rotation | `case_studies/etfs/` | US ETFs; sector rotation; momentum + volatility features |
| 3 | Crypto Perpetuals Funding | `case_studies/crypto_perps_funding/` | Crypto perpetual futures; funding-rate arbitrage |
| 4 | Nasdaq 100 Microstructure | `case_studies/nasdaq100_microstructure/` | Nasdaq 100; order-book / microstructure features |
| 5 | S&P 500 Equity Option Analytics | `case_studies/sp500_equity_option_analytics/` | S&P 500 options; implied-volatility surface |
| 6 | US Firm Characteristics | `case_studies/us_firm_characteristics/` | US firms; cross-sectional characteristics (value, size, quality) |
| 7 | FX Pairs | `case_studies/fx_pairs/` | G10 FX pairs; carry + momentum |
| 8 | CME Futures | `case_studies/cme_futures/` | CME futures (equity index, rates, commodities) |
| 9 | S&P 500 Options | `case_studies/sp500_options/` | SPX options; volatility trading |

**Pipeline stages (per case study):** data → features → labels → model → predictions → backtest → evaluation, each stage registered in `run_log/registry.db` with a config hash (see §2.2).

**Reproducibility:** each case study ships a `config/setup.yaml` (SSOT) and downloadable verified artefacts (860 training runs, 1,119 prediction sets, 11,099 backtests in total across the 9 case studies — `docs/what-this-is.md`). Full retraining of all 9 case studies costs ±73 GB of data and substantial compute; the book therefore recommends using the downloaded artefacts for analysis and only retraining selectively.

---

## 5. The Six `ml4t-*` Libraries (external PyPI packages)

> **Key finding:** the six `ml4t-*` libraries are **external PyPI packages, not code inside this repo**. They are declared as dependencies in `pyproject.toml` (`ml4t-data>=0.1.6`, `ml4t-engineer>=0.1.3`, `ml4t-models>=0.1.2`, `ml4t-diagnostic>=0.1.4`, `ml4t-backtest>=0.1.3`, `ml4t-live>=0.1.0`). Their functions are reported here only as far as notebook usage in this repo shows them; the libraries themselves were **not** cloned or read.

| Library | Role in the workflow | Used by |
|---|---|---|
| `ml4t-data` | Data loading & canonical schema (Polars), download orchestration | Ch2–5, `data/` |
| `ml4t-engineer` | Feature engineering (price families, model-based features, text features) | Ch8–10 |
| `ml4t-models` | Model training & prediction (linear, GBM, deep, latent, causal) | Ch11–15 |
| `ml4t-diagnostic` | Validation & diagnostics (purged CV, DSR, Rademacher Anti-Serum, White's Reality Check) | Ch7, Ch16, Ch20 |
| `ml4t-backtest` | Backtest engine (vectorised + event-driven), portfolio construction, costs, risk | Ch16–19 |
| `ml4t-live` | Live-trading bridge (IB, Alpaca, QuantConnect), order lifecycle, MLOps hooks | Ch25–26 |

**Implication for MyStockApp:** do not assume these libraries are vendored in the repo — they are separate packages. If MyStockApp wants to reuse them, check each package's licence on PyPI first; otherwise imitate the patterns (canonical schema, feature families, purged CV, backtest engine) in MyStockApp's own code.

---

## 6. Data Catalogue

Source: `data/README.md` — 31 datasets, all loaded through Polars loaders in `data/` with the canonical schema (`symbol`, `timestamp`).

| Category | Datasets (examples) |
|---|---|
| US equities | S&P 500 daily bars (AlgoSeek, © AlgoSeek LLC — **MIT does not cover this data**; cite algoseek.com, do not redistribute), CRSP-style firm characteristics, Fama-French factors |
| ETFs | US ETF daily bars, sector ETF universe |
| Futures | CME futures (equity index, rates, commodities) |
| Options | S&P 500 / SPX option chains, implied-volatility surfaces |
| FX | G10 FX pairs, daily + intraday |
| Crypto | Perpetual futures funding rates, spot bars, on-chain metrics |
| Microstructure | NASDAQ ITCH, Databento MBO, IEX, AlgoSeek TAQ |
| Fundamental | SEC EDGAR XBRL (10-K/10-Q/8-K), Form 4 insider, 13F holdings |
| Macro | FRED (rates, inflation, GDP, employment), commodities |
| Alternative | On-chain crypto, DeFi TVL, Kalshi/Polymarket prediction markets |
| Synthetic | TimeGAN / Tail-GAN / diffusion generators (for validation when history is short) |

**Data sizes:** free datasets ±4.1 GB; full retraining data ±73 GB (`docs/what-this-is.md`). **API keys:** some loaders need keys (e.g. Databento, Polygon, Alpaca); the free datasets need none. **Attribution:** AlgoSeek S&P 500 data must be cited (algoseek.com) and must not be redistributed.

---

## 7. What Can Be Imitated for MyStockApp

| Repo capability | MyStockApp fit (personal, 1 user, US stocks + ETFs, Yahoo Finance, agent + web visualisation-only) |
|---|---|
| End-to-end workflow with evidence boundary | **Core pattern — adopt.** Every MyStockApp backtest/experiment records config hash, fold/window, holdout-spent status, exploration vs confirmation. |
| Feature families (Ch8) + triple-barrier labels (Ch7) | **Adopt.** Momentum/reversal/volatility/liquidity/microstructure features on Yahoo Finance daily bars (AAPL, SPY, QQQ, …). |
| Gradient boosting as the strongest tabular model | **Adopt as the default model family** (LightGBM/XGBoost) before trying deep models. |
| Purged walk-forward CV + DSR + Rademacher Anti-Serum + White's Reality Check | **Adopt.** These are the honesty checks that make MyStockApp backtests trustworthy. |
| Backtest engine (vectorised + event-driven) + HRP/Kelly/conformal sizing | **Adopt.** Vectorised engine first; event-driven later if needed. |
| Transaction-cost model (spread, impact, Almgren-Chriss, breakeven) | **Adopt.** US equity costs are small but not zero; breakeven analysis per strategy. |
| Risk (VaR/CVaR, drawdown, stress, kill switch) + MLOps (drift, circuit breaker, safe rollout) | **Adopt.** Kill switch and drift detection belong in the paper-trading loop. |
| RAG on SEC filings + knowledge graphs + multi-agent research | **Adopt selectively (P2).** SEC filings are US-native, so they fit the US-only universe directly. RAG Assistant and Company Graph are P2 research features. |
| RL execution / hedging | **P2 only.** Execution RL is out of v1 scope (no live trading). |
| Live-trading bridge (IB/Alpaca/QuantConnect) | **Out of scope for v1** — no live trading. Paper trading only. |
| Crypto / FX / futures / options case studies | **Out of scope for v1** — universe is US stocks + ETFs only. The methods transfer; the asset classes do not. |
| `ml4t-*` libraries | **Imitate the patterns;** evaluate direct PyPI use only after checking each package's licence. |

---

## 8. What Cannot / Should Not Be Imitated

| # | Limitation | Reason |
|---|---|---|
| 1 | **Not an application** | This is a book + notebook repo. There is no web app, no API server, no database, no user management. MyStockApp must design its own architecture (see planning docs `02`). |
| 2 | **No production trading system** | Stated in `docs/what-this-is.md`: "not a production trading system". The live-trading chapters are demos, not hardened infrastructure. |
| 3 | **Heavy compute / disk footprint** | Full retraining needs ±73 GB of data and GPU-scale compute. MyStockApp v1 must stay light (Yahoo Finance daily bars, 2–5 year windows). GPU training, if needed, goes through Google Colab via colab-cli — not the cloud VM. |
| 4 | **Data licensing** | AlgoSeek S&P 500 bars are © AlgoSeek LLC; the MIT licence does not cover them. MyStockApp uses Yahoo Finance data instead, with Yahoo's own terms. |
| 5 | **Book content is copyrighted** | Book text © 2026 Stefan Jansen. Only the code is MIT. Do not copy book prose into MyStockApp docs. |
| 6 | **White's Reality Check has no implementation** | Cited as a method only; no code in the repo. MyStockApp must implement it (or an equivalent) itself if it wants that check. |
| 7 | **Market coverage is US/global, not Indonesia** | The repo is 100% US/global markets. That fits MyStockApp's decided US-stocks-and-ETFs-only universe directly; no IDX adaptation is needed. |
| 8 | **Notebook-scale code, not library-scale** | Much of the logic lives in notebooks, not in importable modules. Reuse means extracting and re-implementing patterns, not importing. |

---

## 9. Risks, Limitations & Licence

- **Licence:** code MIT (Copyright (c) 2024-2026 Stefan Jansen) — permissive, but **attribution is required** for any adapted module (see §11 Q4). Book content © 2026 Stefan Jansen — do not copy. AlgoSeek data © AlgoSeek LLC — cite, do not redistribute.
- **Overfitting risk:** the book's central warning. Without the evidence boundary and the DSR/Rademacher/White's checks, MyStockApp backtests will look good and fail in paper trading.
- **Compute risk:** deep time-series models (PatchTST, iTransformer, Mamba) need GPU; the cloud VM (1.5 vCPU / 6 GB RAM) cannot train them. Plan GPU work via Google Colab.
- **Data risk:** Yahoo Finance rate limits and corporate-action handling (splits/dividends) must be checked when the Fase 1 Data Service is built (already validated for AAPL/SPY/QQQ 5-year daily, 1,255 points each, 0 empty closes, USD, last data 2026-11-25).
- **Scope risk:** the repo covers 27 chapters; MyStockApp v1 needs only a small slice (features, GBM, purged CV, backtest, risk). Resist importing the whole book.

---

## 10. Feature → Module Mapping for MyStockApp

| MyStockApp need | Repo source | Build order |
|---|---|---|
| 1. Data Hub (Yahoo Finance, US stocks + ETFs, daily bars) | Ch2 data universe; `data/` loaders + canonical schema (`symbol`, `timestamp`) | P0 — Fase 1 Data Service |
| 2. Feature engineering (5 price families + selection) | Ch8; `ml4t-engineer` patterns | P0 |
| 3. Labels (triple-barrier) | Ch7 | P0 |
| 4. Model baseline (linear) then GBM | Ch11–12 | P0 (linear) → P1 (GBM) |
| 5. Purged walk-forward CV + DSR | Ch7, Ch16 | P0 |
| 6. Backtest engine (vectorised) + costs + risk | Ch16–19; `ml4t-backtest` patterns | P0 (engine + costs) → P1 (HRP/Kelly, deep hedging) |
| 7. Experiment registry (config hash, holdout-spent guard) | `case_studies/run_log/registry.db`, `tests/` holdout guards, `docs/what-this-is.md` | P0 — the evidence boundary is a core feature, not an afterthought |
| 8. Research agent (cited answers) | Ch22–24 (RAG, Graph RAG, agents) — combined with TradingAgents' multi-agent pattern | P1 |
| 9. Paper-trading loop + kill switch + drift detection | Ch25–26 (paper trading, circuit breaker, drift) | P1 |
| 10. Deep time-series / causal / RL | Ch13, Ch15, Ch21 | P2 |

### Build order summary

1. **Foundation (P0):** Data Hub → features → labels → linear baseline → purged CV → backtest engine → experiment registry.
2. **Core ML (P1):** GBM → portfolio construction → risk overlay → paper trading → RAG research assistant.
3. **Advanced research (P2):** Causal Check, Stress Lab (synthetic), RAG Assistant, Company Graph, RL execution, Agent Research — each only after the P0–P1 foundation is stable and the MLOps guards are running.

---

## 11. Decisions / Open Questions for the Parent Agent

1. **Market & data for MyStockApp:** this repo is 100% US/global markets — MyStockApp's universe is already decided as **US stocks + ETFs only**, so the Data Hub (row 1 of the §10 table) starts from Yahoo Finance US tickers (AAPL, SPY, QQQ, …), not IDX.
2. **How far to imitate `ml4t-*`:** use the `ml4t-data`/`ml4t-backtest`/`ml4t-live` libraries directly from PyPI (check each licence first), or re-implement only the patterns? This document's recommendation: imitate the patterns; evaluate library use at implementation time.
3. **MLOps scope in the MVP:** do drift detection + circuit breaker belong in the MVP (P0) or phase 2 (P1)? This document places them in P1, but a simple kill switch is worth promoting to P0 if there is paper trading in the MVP.
4. **MIT attribution:** every module that adapts code from this repo must carry Stefan Jansen's MIT notice — the standard attribution format in the MyStockApp codebase needs to be decided.

---

## 12. Evidence List (file paths read)

- `README.md` — identity, What's New in the 3rd edition, 9 case studies, chapter-by-chapter (27 chapters), Quick Start, 6 libraries, Repository Layout, License.
- `docs/what-this-is.md` — 4 levels of reproducibility; artefacts 860/1,119/11,099; config SSOT; full-retrain cost (73 GB); "not a production trading system".
- `docs/installation.md` — platforms, Docker image, disk/compiler/GPU requirements, library list in `pyproject.toml`, notebooks needing `py312`.
- `data/README.md` — catalogue of 31 datasets, Polars loaders, canonical schema, data profile sizes, API keys, AlgoSeek attribution.
- `case_studies/README.md` — overview of the 9 case studies (universe & main label), pipeline stages, directory layout, reproducibility (`registry.db`).
- `LICENSE` — MIT License, Copyright (c) 2024-2026 Stefan Jansen.
- Root directory listing + `01_process_is_edge/` through `27_systematic_edge/` + `case_studies/` (top level) — verified the existence of each chapter, the number of notebooks per chapter, and the 9 case study directories (`etfs`, `crypto_perps_funding`, `nasdaq100_microstructure`, `sp500_equity_option_analytics`, `us_firm_characteristics`, `fx_pairs`, `cme_futures`, `sp500_options`, `us_equities_panel`).
