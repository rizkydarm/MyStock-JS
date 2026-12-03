# MyStockApp

Personal, single-user US stocks and ETFs research, deterministic analytics, backtesting, DCA paper trading, and portfolio tracking platform.

## Core Design Principles

- **US Equities & ETFs Only (USD):** Covers US-listed stocks and ETFs priced in USD. No live broker execution, leverage, short selling, crypto, or multi-user accounts in v1.
- **Agent-Driven Processing + Visualisation Web:** All data fetching, indicator calculations, financial valuation, screening, AI research, backtesting, ML Strategy Lab (`P1`), DCA paper trading, and real portfolio mutations run through Python agent tools (`agent/`). The static vanilla HTML/CSS/JS web UI (`web/`) is strictly for visualisation and Watchlist CRUD.
- **No BYOK / No Direct LLM Calls:** AI agents operate in the user's own harness (`agy`, Claude, OpenCode). The application holds zero LLM API keys and makes zero external LLM API calls.
- **Yahoo Finance Only:** Uses `yfinance` and Yahoo Finance chart APIs with local Parquet persistence and TTL caching (`data/parquet/`, `data/cache/`).
- **Hard Ledger Isolation:**
  - `paper_dca.db`: `$100/month` virtual Dollar-Cost Averaging starting from `$0.00`.
  - `real_portfolio.db`: Manual / CSV-imported holdings tracker valued via Yahoo Finance (zero broker connection).

## Quickstart

```bash
# Install dependencies into .venv
uv sync

# Initialize local SQLite databases and data directories
uv run python -m api.storage.init_db

# Run the FastAPI server (serves read/watchlist API + static web UI)
uv run uvicorn api.app:app --host 127.0.0.1 --port 8765

# Run test suite
uv run pytest -v
```

> **Disclaimer:** Educational and informational use only. MyStockApp does not provide financial advice or execute live trades.
