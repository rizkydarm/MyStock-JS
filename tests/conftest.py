"""Shared pytest fixtures for offline, deterministic MyStockApp tests."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import numpy as np
import pandas as pd
import pytest

from agent.data_service.data_hub import DataHub
from agent.data_service.yahoo_client import is_nyse_trading_day
from api.storage.init_db import init_all_databases
from config.settings import Settings, get_settings, reset_settings_cache


def make_nyse_trading_dates(n_days: int = 350, end_date: date = date(2025, 12, 31)) -> list[pd.Timestamp]:
    """Generate `n_days` chronological NYSE trading sessions ending on or before `end_date`."""
    dates: list[pd.Timestamp] = []
    cur = end_date
    while len(dates) < n_days:
        if is_nyse_trading_day(cur):
            dates.append(pd.Timestamp(cur))
        cur -= timedelta(days=1)
    dates.reverse()
    return dates


def generate_synthetic_ohlcv(
    symbol: str,
    n_days: int = 350,
    seed: int = 42,
    start_price: float | None = None,
    drift: float = 0.0005,
    vol: float = 0.014,
    end_date: date = date(2025, 12, 31),
) -> pd.DataFrame:
    """Create a deterministic, strictly positive NYSE-trading-day OHLCV DataFrame."""
    sym_upper = symbol.upper()
    symbol_offset = sum(ord(ch) for ch in sym_upper)
    rng = np.random.default_rng(seed + symbol_offset)
    dates = make_nyse_trading_dates(n_days=n_days, end_date=end_date)

    default_prices = {
        "AAPL": 185.0,
        "MSFT": 410.0,
        "NVDA": 120.0,
        "SPY": 510.0,
        "QQQ": 440.0,
        "^VIX": 16.5,
        "VIXY": 15.0,
        "IWM": 205.0,
        "TLT": 92.0,
        "GLD": 220.0,
    }
    base = float(start_price if start_price is not None else default_prices.get(sym_upper, 100.0))

    if sym_upper == "^VIX":
        levels = np.empty(n_days, dtype=float)
        levels[0] = base
        for i in range(1, n_days):
            shock = rng.normal(0.0, 0.8)
            levels[i] = np.clip(levels[i - 1] + 0.08 * (16.5 - levels[i - 1]) + shock, 10.5, 45.0)
        close = levels
    else:
        rets = rng.normal(drift, vol, size=n_days)
        rets[0] = 0.0
        close = base * np.cumprod(1.0 + rets)

    intraday_spread = np.abs(rng.normal(0.006, 0.003, size=n_days)) + 0.001
    open_px = close * (1.0 + rng.normal(0.0, 0.003, size=n_days))
    high = np.maximum(open_px, close) * (1.0 + intraday_spread)
    low = np.minimum(open_px, close) * np.maximum(0.95, 1.0 - intraday_spread)
    volume = rng.integers(2_000_000, 45_000_000, size=n_days).astype(float)
    if sym_upper == "^VIX":
        volume = np.zeros(n_days, dtype=float)

    return pd.DataFrame(
        {
            "date": dates,
            "open": np.round(open_px, 4),
            "high": np.round(high, 4),
            "low": np.round(low, 4),
            "close": np.round(close, 4),
            "adj_close": np.round(close, 4),
            "volume": volume,
            "symbol": sym_upper,
        }
    )


def build_synthetic_universe(
    symbols: tuple[str, ...] = ("AAPL", "MSFT", "NVDA", "SPY", "QQQ", "^VIX", "IWM", "TLT", "GLD"),
    n_days: int = 350,
    seed: int = 42,
    end_date: date = date(2025, 12, 31),
) -> dict[str, pd.DataFrame]:
    """Build deterministic 350-trading-day OHLCV frames for core US stocks, ETFs, and ^VIX."""
    drifts = {
        "AAPL": 0.0006,
        "MSFT": 0.0005,
        "NVDA": 0.0009,
        "SPY": 0.0004,
        "QQQ": 0.00055,
        "IWM": 0.0003,
        "TLT": 0.0001,
        "GLD": 0.00035,
        "^VIX": 0.0,
    }
    return {
        sym: generate_synthetic_ohlcv(
            sym,
            n_days=n_days,
            seed=seed,
            drift=drifts.get(sym, 0.0004),
            end_date=end_date,
        )
        for sym in symbols
    }


class FakeYahooFetcher:
    """Deterministic offline fetcher implementing DataHub's fetcher contract."""

    def __init__(self, frames: dict[str, pd.DataFrame] | None = None) -> None:
        self.frames: dict[str, pd.DataFrame] = {
            k.upper(): v.copy() for k, v in (frames or build_synthetic_universe()).items()
        }
        self.calls: list[tuple[str, str]] = []
        self.fail_symbols: set[str] = set()
        self.fail_all: bool = False

    def fetch_ohlcv(
        self,
        symbol: str,
        start: str | None = None,
        end: str | None = None,
        period: str = "5y",
        allow_index: bool = False,
    ) -> pd.DataFrame:
        sym = symbol.upper()
        self.calls.append(("ohlcv", sym))
        if self.fail_all or sym in self.fail_symbols:
            raise ConnectionError(f"Simulated network outage for {sym}")
        if sym not in self.frames:
            # Deterministic on-demand generation for any valid US ticker requested
            self.frames[sym] = generate_synthetic_ohlcv(sym, n_days=len(next(iter(self.frames.values()))))
        df = self.frames[sym].copy()
        if start is not None:
            df = df[pd.to_datetime(df["date"]) >= pd.Timestamp(start)]
        if end is not None:
            df = df[pd.to_datetime(df["date"]) <= pd.Timestamp(end)]
        return df.reset_index(drop=True)

    def fetch_quote(self, symbol: str, allow_index: bool = False) -> dict[str, Any]:
        sym = symbol.upper()
        self.calls.append(("quote", sym))
        if self.fail_all or sym in self.fail_symbols:
            raise ConnectionError(f"Simulated quote outage for {sym}")
        if sym not in self.frames:
            self.frames[sym] = generate_synthetic_ohlcv(sym)
        df = self.frames[sym]
        last_close = float(df["close"].iloc[-1])
        prev_close = float(df["close"].iloc[-2]) if len(df) >= 2 else last_close
        change = last_close - prev_close
        change_pct = (change / prev_close) * 100.0 if prev_close else 0.0
        return {
            "symbol": sym,
            "name": f"{sym} Synthetic US Corp",
            "price": round(last_close, 4),
            "previous_close": round(prev_close, 4),
            "change": round(change, 4),
            "change_pct": round(change_pct, 4),
            "volume": int(df["volume"].iloc[-1]),
            "market_cap": 2_500_000_000_000.0 if not sym.startswith("^") else None,
            "currency": "USD",
            "provider": "yahoo_finance",
            "as_of_date": pd.Timestamp(df["date"].iloc[-1]).strftime("%Y-%m-%d"),
            "label": "market_data",
        }

    def fetch_fundamentals(self, symbol: str) -> dict[str, Any]:
        sym = symbol.upper()
        self.calls.append(("fundamentals", sym))
        if self.fail_all or sym in self.fail_symbols:
            raise ConnectionError(f"Simulated fundamentals outage for {sym}")
        sector_map = {
            "AAPL": "Technology",
            "MSFT": "Technology",
            "NVDA": "Technology",
            "SPY": "ETF",
            "QQQ": "ETF",
            "IWM": "ETF",
            "TLT": "ETF",
            "GLD": "ETF",
        }
        return {
            "symbol": sym,
            "name": f"{sym} Synthetic US Corp",
            "sector": sector_map.get(sym, "Technology"),
            "industry": "Software & Hardware" if sector_map.get(sym) != "ETF" else "ETF",
            "quote_type": "ETF" if sym in {"SPY", "QQQ", "VOO", "IWM", "TLT", "GLD", "SCHD", "ACWI", "VT"} else "EQUITY",
            "category": "Large Blend" if sym in {"SPY", "VOO", "SCHD"} else None,
            "fund_family": "Synthetic ETFs" if sym in {"SPY", "QQQ", "VOO", "SCHD"} else None,
            "nav_price": 450.0 if sym in {"SPY", "QQQ", "VOO", "SCHD"} else None,
            "net_expense_ratio": 0.06 if sym in {"SPY", "QQQ", "VOO", "SCHD"} else None,
            "beta_3y": 0.85 if sym in {"SPY", "QQQ", "VOO", "SCHD"} else None,
            "three_year_avg_return": 0.14 if sym in {"SPY", "QQQ", "VOO", "SCHD"} else None,
            "five_year_avg_return": 0.11 if sym in {"SPY", "QQQ", "VOO", "SCHD"} else None,
            "ytd_return": 18.0 if sym in {"SPY", "QQQ", "VOO", "SCHD"} else None,
            "market_cap": 2_500_000_000_000.0,
            "enterprise_value": 2_550_000_000_000.0,
            "pe_ratio": 26.5,
            "forward_pe": 24.0,
            "pb_ratio": 8.5,
            "ps_ratio": 7.2,
            "ev_ebitda": 19.8,
            "peg_ratio": 1.6,
            "roe": 0.34,
            "roa": 0.18,
            "gross_margin": 0.45,
            "operating_margin": 0.31,
            "profit_margin": 0.25,
            "debt_to_equity": 0.85,
            "current_ratio": 1.35,
            "beta": 1.15,
            "dividend_yield": 0.6,
            "free_cash_flow": 95_000_000_000.0,
            "total_debt": 105_000_000_000.0,
            "total_cash": 55_000_000_000.0,
            "shares_outstanding": 15_000_000_000.0,
            "revenue": 390_000_000_000.0,
            "net_income": 98_000_000_000.0,
            "currency": "USD",
            "provider": "yahoo_finance",
            "as_of_date": "2025-12-31",
            "label": "market_data",
        }

    def fetch_etf_fund_data(self, symbol: str) -> dict[str, Any]:
        sym = symbol.upper()
        self.calls.append(("etf_fund_data", sym))
        is_etf = sym in {"SPY", "QQQ", "VOO", "IWM", "TLT", "GLD", "SCHD", "ACWI", "VT"}
        if not is_etf:
            return {
                "symbol": sym,
                "is_etf": False,
                "top_holdings": [],
                "sector_weightings": {},
                "asset_classes": {},
                "fund_operations": {},
                "fund_overview": {},
                "equity_holdings": {},
                "holdings_scope_note": "Not an ETF.",
                "provider": "yahoo_finance",
                "as_of_date": "2025-12-31",
                "label": "market_data",
            }
        return {
            "symbol": sym,
            "is_etf": True,
            "top_holdings": [
                {"symbol": "AAPL", "name": "Apple Inc.", "holding_percent": 0.071},
                {"symbol": "MSFT", "name": "Microsoft Corp.", "holding_percent": 0.064},
            ],
            "sector_weightings": {"technology": 0.31, "financial_services": 0.14},
            "asset_classes": {"stockPosition": 0.995, "cashPosition": 0.005},
            "fund_operations": {"Annual Report Expense Ratio": 0.0006, "Annual Holdings Turnover": 0.12},
            "fund_overview": {"categoryName": "Large Blend", "family": "Synthetic ETFs"},
            "equity_holdings": {"Price/Earnings": 21.5},
            "holdings_scope_note": "Yahoo Finance provides Top 10 ETF holdings only (full constituent list requires issuer-level feeds).",
            "provider": "yahoo_finance",
            "as_of_date": "2025-12-31",
            "label": "market_data",
        }

    def fetch_dividends_and_splits(self, symbol: str, limit: int = 40) -> dict[str, Any]:
        sym = symbol.upper()
        self.calls.append(("dividends_splits", sym))
        return {
            "symbol": sym,
            "dividends": [{"date": "2025-11-15", "amount": 0.25}, {"date": "2025-08-15", "amount": 0.25}],
            "dividend_count": 2,
            "ttm_dividend_per_share": 1.0,
            "splits": [],
            "split_count": 0,
            "provider": "yahoo_finance",
            "as_of_date": "2025-12-31",
            "label": "market_data",
        }

    def fetch_financial_statements(self, symbol: str, max_periods: int = 4) -> dict[str, Any]:
        sym = symbol.upper()
        self.calls.append(("financials", sym))
        stmt = {
            "periods": ["2025-09-30", "2024-09-30"],
            "rows": {
                "Total Revenue": {"2025-09-30": 390_000_000_000.0, "2024-09-30": 380_000_000_000.0},
                "Net Income": {"2025-09-30": 98_000_000_000.0, "2024-09-30": 94_000_000_000.0},
            },
        }
        return {
            "symbol": sym,
            "income_annual": stmt,
            "income_quarterly": stmt,
            "balance_annual": {"periods": ["2025-09-30"], "rows": {"Total Assets": {"2025-09-30": 350_000_000_000.0}}},
            "balance_quarterly": {"periods": [], "rows": {}},
            "cashflow_annual": {"periods": ["2025-09-30"], "rows": {"Free Cash Flow": {"2025-09-30": 95_000_000_000.0}}},
            "cashflow_quarterly": {"periods": [], "rows": {}},
            "provider": "yahoo_finance",
            "as_of_date": "2025-12-31",
            "label": "market_data",
        }

    def fetch_earnings_and_analysts(self, symbol: str, limit: int = 8) -> dict[str, Any]:
        sym = symbol.upper()
        self.calls.append(("earnings", sym))
        return {
            "symbol": sym,
            "earnings_dates": [{"date": "2025-10-30", "eps_estimate": 1.60, "reported_eps": 1.68, "surprise_pct": 5.0}],
            "analyst_price_targets": {"mean": 240.0, "low": 200.0, "high": 270.0},
            "recommendations_summary": [{"strongBuy": 15, "buy": 20, "hold": 8, "sell": 2}],
            "major_holders": {},
            "institutional_holders": [],
            "provider": "yahoo_finance",
            "as_of_date": "2025-12-31",
            "label": "market_data",
        }

    def fetch_news(self, symbol: str, limit: int = 15) -> list[dict[str, Any]]:
        sym = symbol.upper()
        self.calls.append(("news", sym))
        return [
            {
                "symbol": sym,
                "title": f"{sym} beats quarterly earnings guidance with strong growth",
                "publisher": "Synthetic Wire",
                "link": f"https://finance.yahoo.com/quote/{sym}",
                "published_at": "2025-12-30T14:00:00-05:00",
                "summary": "Strong revenue growth and buyback expansion.",
                "provider": "yahoo_finance",
            }
        ]


class FakeFredClient:
    """Offline deterministic FRED macro client for tests."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings
        self.calls: list[str] = []

    def fetch_macro_snapshot(self, series_ids: list[str] | None = None) -> dict[str, Any]:
        self.calls.append("macro")
        return {
            "provider": "fred",
            "series": {
                "FEDFUNDS": {"series_id": "FEDFUNDS", "name": "Effective Fed Funds", "unit": "%", "latest_date": "2025-12-01", "latest_value": 4.33, "change": -0.25, "yoy_pct": None},
                "CPIAUCSL": {"series_id": "CPIAUCSL", "name": "CPI All Urban", "unit": "index", "latest_date": "2025-12-01", "latest_value": 316.5, "change": 0.6, "yoy_pct": 2.75},
                "UNRATE": {"series_id": "UNRATE", "name": "Unemployment Rate", "unit": "%", "latest_date": "2025-12-01", "latest_value": 4.1, "change": 0.0, "yoy_pct": None},
            },
            "count": 3,
            "errors": {},
            "as_of_date": "2025-12-01",
            "label": "macro_data",
        }


class FakeSecEdgarClient:
    """Offline deterministic SEC EDGAR client for tests."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings
        self.calls: list[str] = []

    def fetch_recent_filings(
        self,
        symbol: str,
        forms: tuple[str, ...] = ("10-K", "10-Q", "8-K"),
        limit: int = 15,
        include_xbrl: bool = False,
    ) -> dict[str, Any]:
        sym = symbol.upper()
        self.calls.append(sym)
        return {
            "symbol": sym,
            "cik": "0000320193",
            "entity_name": f"{sym} Synthetic US Corp",
            "filings": [
                {
                    "form": "10-K",
                    "filing_date": "2025-11-01",
                    "report_date": "2025-09-27",
                    "accession_number": "0000320193-25-000001",
                    "primary_document": "aapl-20250927.htm",
                    "description": "Annual Report",
                    "items": "",
                    "filing_url": "https://www.sec.gov/Archives/edgar/data/320193/000032019325000001/aapl-20250927.htm",
                }
            ],
            "count": 1,
            "as_of_date": "2025-11-01",
            "provider": "sec_edgar",
            "label": "official_filing",
        }


@pytest.fixture()
def isolated_settings(tmp_path, monkeypatch) -> Settings:
    """Provide an isolated temporary MYSTOCK_DATA_DIR with all 5 SQLite DBs initialized."""
    data_dir = tmp_path / "mystock_data"
    monkeypatch.setenv("MYSTOCK_DATA_DIR", str(data_dir))
    monkeypatch.setenv("MYSTOCK_AGENT_SECRET", "test-agent-secret-xyz")
    monkeypatch.setenv("MYSTOCK_WEB_TOKEN", "test-web-token-xyz")
    monkeypatch.setenv("MYSTOCK_TIMELINE_AUTO_REFRESH_ENABLED", "false")
    reset_settings_cache()
    settings = get_settings()
    init_all_databases(settings)
    return settings


@pytest.fixture()
def synthetic_ohlcv_map() -> dict[str, pd.DataFrame]:
    """350-trading-day deterministic US OHLCV dataset for core equities, ETFs, and ^VIX."""
    return build_synthetic_universe(n_days=350, seed=42)


@pytest.fixture()
def fake_fetcher(synthetic_ohlcv_map: dict[str, pd.DataFrame]) -> FakeYahooFetcher:
    """Offline deterministic Yahoo fetcher."""
    return FakeYahooFetcher(synthetic_ohlcv_map)


@pytest.fixture()
def offline_data_hub(isolated_settings: Settings, fake_fetcher: FakeYahooFetcher) -> DataHub:
    """DataHub wired to temporary storage and deterministic offline fetchers."""
    return DataHub(
        settings=isolated_settings,
        fetcher=fake_fetcher,
        fred_client=FakeFredClient(isolated_settings),
        sec_client=FakeSecEdgarClient(isolated_settings),
    )


@pytest.fixture()
def api_client(isolated_settings: Settings, fake_fetcher: FakeYahooFetcher, monkeypatch):
    """FastAPI TestClient backed by isolated temp storage and offline DataHub."""
    from fastapi.testclient import TestClient
    from api.app import create_app

    fake_fred = FakeFredClient(isolated_settings)
    fake_sec = FakeSecEdgarClient(isolated_settings)
    monkeypatch.setattr("agent.data_service.data_hub.YahooClient", lambda *a, **kw: fake_fetcher)
    monkeypatch.setattr("agent.data_service.data_hub.FredClient", lambda *a, **kw: fake_fred)
    monkeypatch.setattr("agent.data_service.data_hub.SecEdgarClient", lambda *a, **kw: fake_sec)
    app = create_app(settings=isolated_settings)
    with TestClient(app) as client:
        yield client
