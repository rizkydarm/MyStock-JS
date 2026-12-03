"""Unit tests for US ticker validation, DataHub Parquet + TTL cache, LKG fallback, and NYSE guard."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from agent.data_service.data_hub import DataHub
from agent.data_service.timeline_updater import DailyTimelineUpdater
from agent.data_service.validators import validate_us_ticker, validate_us_tickers
from agent.data_service.yahoo_client import (
    NY_TZ,
    OHLCV_COLUMNS,
    YahooClient,
    drop_incomplete_nyse_bar,
    is_nyse_trading_day,
    last_completed_nyse_trading_day,
    normalize_ohlcv_frame,
)
from config.settings import Settings
from tests.conftest import FakeYahooFetcher, generate_synthetic_ohlcv


def test_validate_us_ticker_accepts_us_equities_and_etfs() -> None:
    assert validate_us_ticker("aapl") == "AAPL"
    assert validate_us_ticker("MSFT") == "MSFT"
    assert validate_us_ticker("brk-b") == "BRK-B"
    assert validate_us_ticker("SPY") == "SPY"
    assert validate_us_ticker("QQQ") == "QQQ"
    assert validate_us_tickers(["aapl", "AAPL", "spy"]) == ["AAPL", "SPY"]


def test_validate_us_ticker_rejects_non_us_crypto_futures_fx_and_options() -> None:
    bad_symbols = [
        "BBCA.JK",
        "TLKM.JK",
        "HSBA.L",
        "0700.HK",
        "BTC-USD",
        "ETH-USD",
        "CL=F",
        "GC=F",
        "EURUSD=X",
        "AAPL 250117C00200000",
        "AAPL250117C00200000",
        " AAPL ",
        "",
    ]
    for sym in bad_symbols:
        with pytest.raises(ValueError):
            validate_us_ticker(sym)


def test_validate_us_ticker_index_allowlist() -> None:
    with pytest.raises(ValueError):
        validate_us_ticker("^VIX", allow_index=False)

    assert validate_us_ticker("^vix", allow_index=True) == "^VIX"
    assert validate_us_ticker("^GSPC", allow_index=True) == "^GSPC"
    assert validate_us_ticker("^DJI", allow_index=True) == "^DJI"
    assert validate_us_ticker("^IXIC", allow_index=True) == "^IXIC"

    with pytest.raises(ValueError):
        validate_us_ticker("^FTSE", allow_index=True)


def test_nyse_calendar_and_incomplete_day_guard() -> None:
    # 2025-12-25 is Christmas (holiday); 2025-12-26 is Friday trading day; 2025-12-27 is Saturday
    assert is_nyse_trading_day(datetime(2025, 12, 25).date()) is False
    assert is_nyse_trading_day(datetime(2025, 12, 26).date()) is True
    assert is_nyse_trading_day(datetime(2025, 12, 27).date()) is False

    df = generate_synthetic_ohlcv("AAPL", n_days=10, end_date=datetime(2025, 12, 26).date())
    assert pd.Timestamp(df["date"].iloc[-1]).strftime("%Y-%m-%d") == "2025-12-26"

    # Before 16:05 ET on 2025-12-26 -> drop today's incomplete bar
    midday_ny = datetime(2025, 12, 26, 13, 30, tzinfo=NY_TZ)
    guarded_midday = drop_incomplete_nyse_bar(df, now_ny=midday_ny)
    assert len(guarded_midday) == len(df) - 1
    assert pd.Timestamp(guarded_midday["date"].iloc[-1]).strftime("%Y-%m-%d") == "2025-12-24"

    # After 16:05 ET on 2025-12-26 -> retain today's completed bar
    after_close_ny = datetime(2025, 12, 26, 16, 10, tzinfo=NY_TZ)
    guarded_after = drop_incomplete_nyse_bar(df, now_ny=after_close_ny)
    assert len(guarded_after) == len(df)
    assert pd.Timestamp(guarded_after["date"].iloc[-1]).strftime("%Y-%m-%d") == "2025-12-26"


def test_normalize_ohlcv_frame_columns_and_naive_dates() -> None:
    raw = pd.DataFrame(
        {
            "Date": pd.to_datetime(
                ["2025-12-24 00:00:00-05:00", "2025-12-25 00:00:00-05:00", "2025-12-26 00:00:00-05:00"]
            ),
            "Open": [100.0, 101.0, 102.0],
            "High": [102.0, 103.0, 104.0],
            "Low": [99.0, 100.0, 101.0],
            "Close": [101.0, 102.0, 103.0],
            "Adj Close": [101.0, 102.0, 103.0],
            "Volume": [1000, 1000, 2000],
        }
    )
    norm = normalize_ohlcv_frame(raw, "AAPL")
    assert list(norm.columns) == OHLCV_COLUMNS
    # Christmas 2025-12-25 filtered out by NYSE trading-day filter
    assert len(norm) == 2
    assert norm["date"].dt.tz is None
    assert (norm["symbol"] == "AAPL").all()


def test_data_hub_parquet_ttl_cache_and_last_known_good_fallback(
    isolated_settings: Settings,
    fake_fetcher: FakeYahooFetcher,
) -> None:
    hub = DataHub(settings=isolated_settings, fetcher=fake_fetcher)

    # First fetch hits fetcher and populates Parquet + TTL cache
    df1, meta1 = hub.get_ohlcv("AAPL", period="5y")
    assert len(df1) >= 300
    assert meta1["cache_hit"] is False
    assert meta1["stale_fallback"] is False
    assert meta1["provider"] == "yahoo_finance"
    assert (isolated_settings.parquet_dir / "AAPL.parquet").exists()
    assert len(fake_fetcher.calls) == 1

    # Second fetch within TTL serves from Parquet + cache without calling fetcher
    df2, meta2 = hub.get_ohlcv("AAPL", period="5y")
    assert len(df2) == len(df1)
    assert meta2["cache_hit"] is True
    assert len(fake_fetcher.calls) == 1

    # Force cache expiration + simulate transient network outage -> LKG fallback
    isolated_settings.cache_ttl_seconds = 0
    hub_expired = DataHub(settings=isolated_settings, fetcher=fake_fetcher)
    fake_fetcher.fail_symbols.add("AAPL")

    df3, meta3 = hub_expired.get_ohlcv("AAPL", period="5y", force_refresh=True)
    assert len(df3) == len(df1)
    assert meta3["stale_fallback"] is True
    assert meta3["cache_hit"] is True
    assert "warning" in meta3


def test_data_hub_get_ohlcv_slices_cached_parquet_by_period(
    isolated_settings: Settings,
    fake_fetcher: FakeYahooFetcher,
) -> None:
    hub = DataHub(settings=isolated_settings, fetcher=fake_fetcher)

    # Populate Parquet with full 5y history once
    df_5y, meta_5y = hub.get_ohlcv("AAPL", period="5y")
    assert len(df_5y) == 350
    assert meta_5y["cache_hit"] is False
    assert len(fake_fetcher.calls) == 1
    assert pd.Timestamp(df_5y["date"].iloc[-1]).strftime("%Y-%m-%d") == "2025-12-31"

    sliced_counts: dict[str, int] = {}
    for period, min_start in (
        ("1mo", pd.Timestamp("2025-11-30")),
        ("3mo", pd.Timestamp("2025-09-30")),
        ("6mo", pd.Timestamp("2025-07-01")),
        ("ytd", pd.Timestamp("2025-01-01")),
        ("1y", pd.Timestamp("2024-12-30")),
        ("3y", pd.Timestamp("2022-12-31")),
    ):
        df_p, meta_p = hub.get_ohlcv("AAPL", period=period)
        assert meta_p["cache_hit"] is True, f"Expected cache hit for {period}"
        assert len(fake_fetcher.calls) == 1, f"Unexpected extra fetcher call for {period}"
        assert pd.Timestamp(df_p["date"].iloc[-1]).strftime("%Y-%m-%d") == "2025-12-31"
        assert pd.Timestamp(df_p["date"].iloc[0]) >= min_start
        sliced_counts[period] = len(df_p)

    assert (
        sliced_counts["1mo"]
        < sliced_counts["3mo"]
        < sliced_counts["6mo"]
        < sliced_counts["1y"]
        <= sliced_counts["3y"]
    )
    assert sliced_counts["6mo"] < sliced_counts["ytd"] <= sliced_counts["1y"]

    # Backfill check: when cached Parquet only holds 1mo of MSFT and 3y is requested,
    # DataHub must fetch full period instead of incremental tail-only fetch.
    msft_short = fake_fetcher.frames["MSFT"].tail(20).reset_index(drop=True)
    hub.parquet.save_ohlcv("MSFT", msft_short, merge=False)
    df_msft_3y, meta_msft_3y = hub.get_ohlcv("MSFT", period="3y")
    assert meta_msft_3y["cache_hit"] is False
    assert len(df_msft_3y) == 350


def test_data_hub_quote_and_fundamentals_lkg_fallback(
    isolated_settings: Settings,
    fake_fetcher: FakeYahooFetcher,
) -> None:
    hub = DataHub(settings=isolated_settings, fetcher=fake_fetcher)

    q1 = hub.get_quote("MSFT")
    assert q1["symbol"] == "MSFT"
    assert q1["currency"] == "USD"
    assert q1["provider"] == "yahoo_finance"
    assert q1["cache_hit"] is False

    f1 = hub.get_fundamentals_snapshot("MSFT")
    assert f1["symbol"] == "MSFT"
    assert f1["provider"] == "yahoo_finance"

    # Simulate outage and force refresh -> LKG cache fallback
    fake_fetcher.fail_symbols.add("MSFT")
    q_lkg = hub.get_quote("MSFT", force_refresh=True)
    assert q_lkg["stale_fallback"] is True
    assert q_lkg["price"] == q1["price"]

    f_lkg = hub.get_fundamentals_snapshot("MSFT", force_refresh=True)
    assert f_lkg["stale_fallback"] is True
    assert f_lkg["sector"] == f1["sector"]


def test_data_hub_allows_vix_index_only_when_requested(
    offline_data_hub: DataHub,
) -> None:
    with pytest.raises(ValueError):
        offline_data_hub.get_ohlcv("^VIX", allow_index=False)

    vix_df, meta = offline_data_hub.get_ohlcv("^VIX", allow_index=True)
    assert not vix_df.empty
    assert meta["symbol"] == "^VIX"


def test_data_hub_get_market_cap_caches_and_supports_etf_fallback(
    isolated_settings: Settings,
    fake_fetcher: FakeYahooFetcher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    hub = DataHub(settings=isolated_settings, fetcher=fake_fetcher)

    # Index symbols return None immediately without calling fetcher
    assert hub.get_market_cap("^VIX") is None
    assert len(fake_fetcher.calls) == 0

    # Fundamentals fallback populates market_cap cache and avoids repeat fetcher calls
    mc1 = hub.get_market_cap("AAPL")
    assert mc1 == pytest.approx(2_500_000_000_000.0)
    assert len(fake_fetcher.calls) == 1

    mc2 = hub.get_market_cap("AAPL")
    assert mc2 == pytest.approx(2_500_000_000_000.0)
    assert len(fake_fetcher.calls) == 1

    # Reuses already-cached fundamentals:{sym} without hitting fetcher
    hub.cache.set("fundamentals:MSFT", {"symbol": "MSFT", "market_cap": 3_100_000_000_000.0})
    assert hub.get_market_cap("MSFT") == pytest.approx(3_100_000_000_000.0)
    assert len(fake_fetcher.calls) == 1

    # ETF fallback: fast_info lacks market_cap -> info.totalAssets is used
    ticker_calls: list[str] = []

    class _FakeEtfTicker:
        def __init__(self, sym: str) -> None:
            ticker_calls.append(sym)
            self.fast_info = {"market_cap": float("nan")}
            self.info = {
                "shortName": "SPDR S&P 500 ETF Trust",
                "category": "Large Blend",
                "currency": "USD",
                "marketCap": None,
                "totalAssets": 580_000_000_000,
            }

    monkeypatch.setattr("agent.data_service.yahoo_client.yf.Ticker", _FakeEtfTicker)

    client = YahooClient()
    fund_spy = client.fetch_fundamentals("SPY")
    assert fund_spy["market_cap"] == pytest.approx(580_000_000_000.0)

    etf_hub = DataHub(settings=isolated_settings, fetcher=client)
    ticker_calls.clear()
    spy_mc1 = etf_hub.get_market_cap("SPY")
    spy_mc2 = etf_hub.get_market_cap("SPY")
    assert spy_mc1 == pytest.approx(580_000_000_000.0)
    assert spy_mc2 == pytest.approx(580_000_000_000.0)
    assert ticker_calls == ["SPY"]


def test_last_completed_nyse_trading_day_across_sessions_weekends_and_holidays() -> None:
    # 2025-12-25 is Christmas; 2025-12-26 (Friday) pre-close -> 2025-12-24 (Wednesday)
    pre_close_fri = datetime(2025, 12, 26, 13, 0, tzinfo=NY_TZ)
    assert last_completed_nyse_trading_day(pre_close_fri).isoformat() == "2025-12-24"

    # After 16:05 ET on 2025-12-26 -> 2025-12-26
    post_close_fri = datetime(2025, 12, 26, 16, 10, tzinfo=NY_TZ)
    assert last_completed_nyse_trading_day(post_close_fri).isoformat() == "2025-12-26"

    # Weekend (Saturday / Sunday) -> stays Friday 2025-12-26
    sat_ny = datetime(2025, 12, 27, 12, 0, tzinfo=NY_TZ)
    sun_ny = datetime(2025, 12, 28, 12, 0, tzinfo=NY_TZ)
    assert last_completed_nyse_trading_day(sat_ny).isoformat() == "2025-12-26"
    assert last_completed_nyse_trading_day(sun_ny).isoformat() == "2025-12-26"


def test_data_hub_cold_miss_fetches_5y_and_swr_triggers_incremental_refresh(
    isolated_settings: Settings,
    fake_fetcher: FakeYahooFetcher,
) -> None:
    observed_periods: list[tuple[str | None, str]] = []

    class _PeriodSpyFetcher(FakeYahooFetcher):
        def fetch_ohlcv(self, symbol: str, start: str | None = None, end: str | None = None, period: str = "5y", allow_index: bool = False):
            observed_periods.append((start, period))
            return super().fetch_ohlcv(symbol, start=start, end=end, period=period, allow_index=allow_index)

    # Extend AAPL synthetic history up to 2026-01-05
    aapl_extended = generate_synthetic_ohlcv("AAPL", n_days=360, end_date=datetime(2026, 1, 5).date())
    fetcher = _PeriodSpyFetcher({"AAPL": aapl_extended})
    hub = DataHub(settings=isolated_settings, fetcher=fetcher)

    # Cold miss on 6mo must fetch full 5y history once and slice to 6mo
    wed_post_close = datetime(2025, 12, 31, 16, 15, tzinfo=NY_TZ)
    # Seed initial Parquet only through 2025-12-31 first
    fetcher.frames["AAPL"] = aapl_extended[pd.to_datetime(aapl_extended["date"]) <= pd.Timestamp("2025-12-31")].copy()
    df_6mo, meta_6mo = hub.get_ohlcv("AAPL", period="6mo", now_ny=wed_post_close)
    assert meta_6mo["cache_hit"] is False
    assert meta_6mo["stale_refresh_queued"] is False
    assert observed_periods == [(None, "5y")]
    assert meta_6mo["as_of_date"] == "2025-12-31"

    # Switching tabs across 1mo..5y + weekend checks -> 0 extra fetches
    sun_ny = datetime(2026, 1, 4, 10, 0, tzinfo=NY_TZ)
    fri_pre_close = datetime(2026, 1, 2, 11, 0, tzinfo=NY_TZ)
    for period in ("1mo", "3mo", "1y", "3y", "5y"):
        _, m = hub.get_ohlcv("AAPL", period=period, now_ny=fri_pre_close)
        assert m["cache_hit"] is True
        assert m["stale_refresh_queued"] is False
    assert len(fetcher.calls) == 1

    # Advance to Friday post-close (2026-01-02 16:15 ET) with new bar available upstream
    fetcher.frames["AAPL"] = aapl_extended
    fri_post_close = datetime(2026, 1, 2, 16, 15, tzinfo=NY_TZ)
    queued: list[tuple[str, bool]] = []
    df_swr, meta_swr = hub.get_ohlcv(
        "AAPL",
        period="6mo",
        now_ny=fri_post_close,
        allow_stale_while_revalidate=True,
        on_stale=lambda s, idx: queued.append((s, idx)),
    )
    assert meta_swr["cache_hit"] is True
    assert meta_swr["stale_refresh_queued"] is True
    assert meta_swr["as_of_date"] == "2025-12-31"
    assert queued == [("AAPL", False)]
    assert len(fetcher.calls) == 1  # Non-blocking!

    # Background incremental refresh fetches tail only (start=2026-01-01) and merges atomically
    ref_res = hub.refresh_ohlcv_if_stale("AAPL", now_ny=fri_post_close)
    assert ref_res["status"] == "updated"
    assert observed_periods[-1][0] == "2026-01-01"

    # Subsequent weekend check skips cleanly (0 network calls)
    skip_res = hub.refresh_ohlcv_if_stale("AAPL", now_ny=sun_ny)
    assert skip_res["status"] == "skipped_fresh"
    assert hub.parquet.get_last_cached_date("AAPL").isoformat() == "2026-01-05"


def test_daily_timeline_updater_collects_symbols_and_syncs_stale_only(
    isolated_settings: Settings,
    fake_fetcher: FakeYahooFetcher,
) -> None:
    from api.storage.paper_dca_repo import PaperDcaRepo
    from api.storage.real_portfolio_repo import RealPortfolioRepo
    from api.storage.watchlists_repo import WatchlistsRepo

    WatchlistsRepo(isolated_settings).create_watchlist("Growth", "", ["NVDA", "AMD"])
    PaperDcaRepo(isolated_settings).save_config(
        monthly_contribution_usd=100.0,
        contribution_day=1,
        target_weights={"VOO": 0.6, "QQQM": 0.4},
    )
    RealPortfolioRepo(isolated_settings).upsert_holding(
        ticker="MSFT",
        shares=2.0,
        average_cost=400.0,
        purchase_date="2025-01-10",
    )

    isolated_settings.timeline_refresh_delay_seconds = 0.0
    hub = DataHub(settings=isolated_settings, fetcher=fake_fetcher)
    hub.parquet.save_ohlcv("TSM", fake_fetcher.fetch_ohlcv("TSM"), merge=False)
    fake_fetcher.calls.clear()

    updater = DailyTimelineUpdater(settings=isolated_settings, hub_factory=lambda: hub)
    tracked = dict(updater.collect_tracked_symbols())
    for expected in ("SPY", "QQQ", "VOO", "^VIX", "NVDA", "AMD", "QQQM", "MSFT", "TSM"):
        assert expected in tracked
    assert tracked["^VIX"] is True

    sweep1 = updater.sync_stale_symbols(now_ny=datetime(2025, 12, 31, 16, 15, tzinfo=NY_TZ))
    assert sweep1["error_count"] == 0
    assert sweep1["refreshed_count"] >= 9
    calls_after_sweep1 = len(fake_fetcher.calls)

    # Second sweep on the same completed session skips every fresh symbol with 0 network calls
    sweep2 = updater.sync_stale_symbols(now_ny=datetime(2025, 12, 31, 18, 0, tzinfo=NY_TZ))
    assert sweep2["refreshed_count"] == 0
    assert sweep2["skipped_count"] == sweep1["tracked_symbols_count"]
    assert len(fake_fetcher.calls) == calls_after_sweep1


def test_yahoo_client_fetch_quote_uses_prior_session_close_not_chart_previous_close(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client = YahooClient()

    def _fake_v8(symbol: str, start=None, end=None, period: str = "5d"):
        return {
            "meta": {
                "currency": "USD",
                "exchangeName": "NMS",
                "shortName": "Apple Inc.",
                "regularMarketPrice": 351.19,
                "chartPreviousClose": 349.08,  # 5 days earlier (must NOT win over closes[-2])
                "previousClose": 349.08,
                "regularMarketVolume": 41_000_000,
                "regularMarketTime": 1764622800,
            },
            "indicators": {
                "quote": [
                    {
                        "close": [350.0, 352.1, 354.00, 351.19],
                        "volume": [10, 20, 30, 41_000_000],
                    }
                ]
            },
        }

    monkeypatch.setattr(client, "_fetch_chart_v8_json", _fake_v8)
    q = client.fetch_quote("AAPL")
    assert q["price"] == pytest.approx(351.19)
    assert q["previous_close"] == pytest.approx(354.00)
    assert q["change"] == pytest.approx(-2.81)
    assert q["change_pct"] < 0
    assert q["change_pct"] == pytest.approx((-2.81 / 354.00) * 100.0, rel=1e-3)


def test_treasury_yield_indices_and_yield_curve_spread(
    isolated_settings: Settings,
    fake_fetcher: FakeYahooFetcher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for bad in ("^IRX", "^FVX", "^TNX", "^TYX"):
        with pytest.raises(ValueError):
            validate_us_ticker(bad, allow_index=False)
        assert validate_us_ticker(bad, allow_index=True) == bad

    yield_map = {"^IRX": 4.21, "^FVX": 4.89, "^TNX": 5.05, "^TYX": 5.42}

    def _yield_quote(symbol: str, allow_index: bool = False):
        sym = symbol.upper()
        if sym in yield_map:
            return {
                "symbol": sym,
                "price": yield_map[sym],
                "previous_close": yield_map[sym] - 0.05,
                "change": 0.05,
                "change_pct": 1.0,
                "currency": "USD",
                "provider": "yahoo_finance",
                "as_of_date": "2025-12-31",
            }
        return FakeYahooFetcher.fetch_quote(fake_fetcher, sym, allow_index=allow_index)

    monkeypatch.setattr(fake_fetcher, "fetch_quote", _yield_quote)
    hub = DataHub(settings=isolated_settings, fetcher=fake_fetcher)
    yc = hub.get_treasury_yield_curve()
    assert set(yc["yields"].keys()) == {"^IRX", "^FVX", "^TNX", "^TYX"}
    assert yc["spread_10y_3m"] == pytest.approx(0.84)
    assert yc["inverted_10y_3m"] is False
    assert yc["live_risk_free_rate"] == pytest.approx(0.0421)


def test_fred_csv_parser_sec_edgar_parser_and_offline_sentiment() -> None:
    from agent.data_service.fred_client import DEFAULT_FRED_SERIES, parse_fred_csv
    from agent.data_service.sec_edgar_client import parse_submissions_filings, parse_ticker_cik_map
    from agent.research.sentiment import score_news_items

    rows = ["observation_date,CPIAUCSL"]
    for m in range(1, 13):
        rows.append(f"2024-{m:02d}-01,{300.0 + m:.2f}")
    rows.append("2025-01-01,.")
    rows.append("2025-02-01,310.00")
    parsed = parse_fred_csv("\n".join(rows), "CPIAUCSL", DEFAULT_FRED_SERIES["CPIAUCSL"])
    assert parsed["latest_date"] == "2025-02-01"
    assert parsed["latest_value"] == pytest.approx(310.0)
    # 12 observations earlier in clean list (2024-02-01 = 302.00 vs 2025-02-01 = 310.00)
    assert parsed["yoy_pct"] == pytest.approx(((310.0 / 302.0) - 1.0) * 100.0, rel=1e-3)

    cik_map = parse_ticker_cik_map({"0": {"cik_str": 320193, "ticker": "AAPL"}})
    assert cik_map == {"AAPL": "0000320193"}
    sec_parsed = parse_submissions_filings(
        {
            "name": "Apple Inc.",
            "sicDescription": "Electronic Computers",
            "filings": {
                "recent": {
                    "form": ["8-K", "4", "10-K"],
                    "filingDate": ["2025-11-10", "2025-11-05", "2025-11-01"],
                    "reportDate": ["2025-11-10", "2025-11-05", "2025-09-27"],
                    "accessionNumber": ["0000320193-25-000010", "0000320193-25-000009", "0000320193-25-000008"],
                    "primaryDocument": ["a8k.htm", "f4.xml", "a10k.htm"],
                    "primaryDocDescription": ["Current report", "Insider", "Annual report"],
                    "items": ["2.02", "", ""],
                }
            },
        },
        cik10="0000320193",
        forms=("10-K", "10-Q", "8-K"),
    )
    assert sec_parsed["count"] == 2  # Form 4 filtered out
    assert sec_parsed["filings"][0]["filing_url"].startswith("https://www.sec.gov/Archives/edgar/data/320193/")

    scored = score_news_items(
        [
            {"title": "Strong growth and profit beat guidance"},
            {"title": "Lawsuit probe and weak revenue shortfall"},
        ]
    )
    assert scored["items"][0]["sentiment"]["label"] == "bullish"
    assert scored["items"][1]["sentiment"]["label"] == "bearish"
    assert scored["summary"]["count"] == 2


def test_fred_macro_outage_preserves_lkg_and_applies_cold_backoff(isolated_settings) -> None:
    class FlakyFredClient:
        def __init__(self) -> None:
            self.calls = 0
            self.outage = False

        def fetch_macro_snapshot(self, series_ids=None):
            self.calls += 1
            if self.outage:
                return {
                    "provider": "fred",
                    "series": {},
                    "count": 0,
                    "errors": {"FEDFUNDS": "ConnectTimeout('timed out')"},
                    "as_of_date": "2026-12-01",
                    "label": "macro_data",
                }
            return {
                "provider": "fred",
                "series": {
                    "FEDFUNDS": {
                        "series_id": "FEDFUNDS",
                        "latest_date": "2026-11-01",
                        "latest_value": 4.58,
                        "yoy_pct": None,
                    }
                },
                "count": 1,
                "errors": {},
                "as_of_date": "2026-11-01",
                "label": "macro_data",
            }

    # Case 1: Initial success populates LKG, then outage (count=0) preserves LKG
    fred_lkg = FlakyFredClient()
    hub_lkg = DataHub(settings=isolated_settings, fred_client=fred_lkg)
    first = hub_lkg.get_fred_macro_snapshot(series_ids=["FEDFUNDS"])
    assert first["count"] == 1
    assert first["cache_hit"] is False
    assert first["series"]["FEDFUNDS"]["latest_value"] == pytest.approx(4.58)

    fred_lkg.outage = True
    degraded = hub_lkg.get_fred_macro_snapshot(series_ids=["FEDFUNDS"], force_refresh=True)
    assert degraded["count"] == 1
    assert degraded["stale_fallback"] is True
    assert degraded["cache_hit"] is True
    assert degraded["series"]["FEDFUNDS"]["latest_value"] == pytest.approx(4.58)

    # Case 2: Cold outage (no prior LKG) caches 120s backoff so second call skips upstream
    fred_cold = FlakyFredClient()
    fred_cold.outage = True
    hub_cold = DataHub(settings=isolated_settings, fred_client=fred_cold)
    cold1 = hub_cold.get_fred_macro_snapshot(series_ids=["CPIAUCSL"])
    assert cold1["count"] == 0
    assert cold1["stale_fallback"] is True
    assert fred_cold.calls == 1

    cold2 = hub_cold.get_fred_macro_snapshot(series_ids=["CPIAUCSL"])
    assert cold2["count"] == 0
    assert cold2["cache_hit"] is True
    assert fred_cold.calls == 1


def test_yahoo_etf_fundamentals_nested_fund_ops_and_legacy_cache_refresh(
    isolated_settings: Settings,
    fake_fetcher: FakeYahooFetcher,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 1. Verify YahooClient normalizes annualReportExpenseRatio fallback and nested 2-column fund_operations
    class _FakeSchdTicker:
        def __init__(self, sym: str) -> None:
            self.info = {
                "quoteType": "ETF",
                "shortName": "Schwab US Dividend Equity ETF",
                "category": "Large Value",
                "fundFamily": "Schwab ETFs",
                "totalAssets": 121_091_694_592,
                "navPrice": 35.43,
                "netExpenseRatio": None,
                "annualReportExpenseRatio": 0.0006,
                "dividendYield": None,
                "trailingAnnualDividendYield": 0.0295,
                "ytdReturn": 33.56184,
                "threeYearAverageReturn": 0.17916861,
                "fiveYearAverageReturn": 0.1086488,
            }
            self.funds_data = type(
                "_FundsData",
                (),
                {
                    "top_holdings": pd.DataFrame(
                        {"Name": ["Texas Instruments Inc"], "Holding Percent": [0.045782]},
                        index=["TXN"],
                    ),
                    "sector_weightings": {"technology": 0.1618},
                    "asset_classes": {"stockPosition": 0.9989},
                    "fund_operations": pd.DataFrame(
                        {
                            "SCHD": [0.0006, 0.40],
                            "Category Average": [0.00847, 0.5701],
                        },
                        index=["Annual Report Expense Ratio", "Annual Holdings Turnover"],
                    ),
                    "fund_overview": {"categoryName": "Large Value", "family": "Schwab ETFs"},
                    "equity_holdings": pd.DataFrame(
                        {"SCHD": [0.05196, pd.NA], "Category Average": [pd.NA, pd.NA]},
                        index=["Price/Earnings", "Median Market Cap"],
                    ),
                },
            )()

    monkeypatch.setattr("agent.data_service.yahoo_client.yf.Ticker", _FakeSchdTicker)
    client = YahooClient()
    fund = client.fetch_fundamentals("SCHD")
    assert fund["quote_type"] == "ETF"
    assert fund["net_expense_ratio"] == pytest.approx(0.06)
    assert fund["dividend_yield"] == pytest.approx(2.95)

    etf_data = client.fetch_etf_fund_data("SCHD")
    assert etf_data["is_etf"] is True
    assert etf_data["fund_operations"]["Annual Holdings Turnover"] == {
        "SCHD": 0.4,
        "Category Average": 0.5701,
    }
    assert etf_data["equity_holdings"]["Median Market Cap"] == {
        "SCHD": None,
        "Category Average": None,
    }

    # 2. Legacy cached fundamentals lacking newly added ETF keys auto-refreshes once,
    #    while still falling back to LKG if upstream fails.
    hub = DataHub(settings=isolated_settings, fetcher=fake_fetcher)
    hub.cache.set(
        "fundamentals:SCHD",
        {
            "symbol": "SCHD",
            "name": "Schwab US Dividend Equity ETF",
            "sector": "Large Value",
            "market_cap": 121_091_694_592.0,
            "pe_ratio": 19.0,
        },
        ttl_seconds=86400,
    )
    refreshed = hub.get_fundamentals_snapshot("SCHD")
    assert refreshed["cache_hit"] is False
    assert refreshed["quote_type"] == "ETF"
    assert refreshed["net_expense_ratio"] == pytest.approx(0.06)
    assert refreshed["nav_price"] == pytest.approx(450.0)

    # Subsequent call hits fresh schema-complete cache
    cached_again = hub.get_fundamentals_snapshot("SCHD")
    assert cached_again["cache_hit"] is True

    # If a legacy cache entry exists and upstream fails, LKG fallback still returns cached data cleanly
    hub.cache.set(
        "fundamentals:VOO",
        {"symbol": "VOO", "name": "Vanguard S&P 500 ETF", "market_cap": 500_000_000_000.0},
        ttl_seconds=86400,
    )
    fake_fetcher.fail_symbols.add("VOO")
    lkg_voo = hub.get_fundamentals_snapshot("VOO")
    assert lkg_voo["stale_fallback"] is True
    assert lkg_voo["symbol"] == "VOO"


def test_fred_client_timeout_resilience_no_sec_ua_and_partial_errors(
    isolated_settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import httpx

    from agent.data_service.fred_client import FredClient

    observed_headers: list[dict[str, str]] = []
    observed_params: list[dict[str, str]] = []

    class _FakeResp:
        def __init__(self, text: str, status_code: int = 200) -> None:
            self.text = text
            self.status_code = status_code

        def raise_for_status(self) -> None:
            if self.status_code >= 400:
                req = httpx.Request("GET", "https://fred.stlouisfed.org/graph/fredgraph.csv")
                raise httpx.HTTPStatusError(
                    f"HTTP {self.status_code}",
                    request=req,
                    response=httpx.Response(self.status_code, request=req),
                )

    class _FakeHttpxClient:
        def __init__(self, timeout=None, headers=None) -> None:
            self.timeout = timeout
            observed_headers.append(dict(headers or {}))

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def get(self, url: str, params=None):
            p = dict(params or {})
            observed_params.append(p)
            sid = p.get("id", "")
            if sid == "FEDFUNDS":
                return _FakeResp("observation_date,FEDFUNDS\n2026-10-01,4.08\n2026-11-01,3.88\n")
            if sid == "CPIAUCSL":
                raise httpx.ReadTimeout("simulated read timeout")
            raise httpx.ConnectError("simulated unreachable host")

    monkeypatch.setattr("agent.data_service.fred_client.httpx.Client", _FakeHttpxClient)
    fc = FredClient(settings=isolated_settings, timeout=2.5)
    snap = fc.fetch_macro_snapshot(["FEDFUNDS", "CPIAUCSL", "UNRATE"])

    assert snap["count"] == 1
    assert snap["series"]["FEDFUNDS"]["latest_value"] == pytest.approx(3.88)
    assert "ReadTimeout" in snap["errors"]["CPIAUCSL"]
    assert "ConnectError" in snap["errors"]["UNRATE"]
    assert all("cosd" in p for p in observed_params)
    assert all("MyStockApp" not in str(h.get("User-Agent", "")) for h in observed_headers)

    # Full outage must never raise and triggers DataHub fallback cleanly
    outage_snap = fc.fetch_macro_snapshot(["CPIAUCSL", "UNRATE"])
    assert outage_snap["count"] == 0
    assert set(outage_snap["errors"].keys()) == {"CPIAUCSL", "UNRATE"}
