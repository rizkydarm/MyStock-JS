"""DataHub: single Yahoo Finance data service with Parquet + TTL cache & last-known-good fallback."""

from __future__ import annotations

import hashlib
import math
import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Any

import pandas as pd

from agent.data_service.fred_client import FredClient
from agent.data_service.sec_edgar_client import SecEdgarClient
from agent.data_service.validators import US_TREASURY_YIELD_INDICES, validate_us_ticker
from agent.data_service.yahoo_client import (
    NY_TZ,
    OHLCV_COLUMNS,
    YahooClient,
    _period_to_start_date,
    drop_incomplete_nyse_bar,
    last_completed_nyse_trading_day,
    normalize_ohlcv_frame,
)
from api.storage.cache_store import CacheStore
from api.storage.parquet_store import ParquetStore
from config.settings import Settings, get_settings

COLD_FETCH_UPGRADE_PERIODS: frozenset[str] = frozenset(
    {"1mo", "3mo", "6mo", "ytd", "1y", "2y", "3y", "5y"}
)

_SYMBOL_LOCKS_GUARD = threading.Lock()
_SYMBOL_LOCKS: dict[str, threading.Lock] = {}


def _symbol_lock(symbol: str) -> threading.Lock:
    key = symbol.strip().upper()
    with _SYMBOL_LOCKS_GUARD:
        lock = _SYMBOL_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _SYMBOL_LOCKS[key] = lock
        return lock


def _data_version(df: pd.DataFrame) -> str:
    if df is None or df.empty:
        return "empty"
    last_date = pd.Timestamp(df["date"].iloc[-1]).strftime("%Y-%m-%d")
    last_close = float(df["close"].iloc[-1])
    raw = f"{len(df)}:{last_date}:{last_close:.6f}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def _slice_date_range(
    df: pd.DataFrame,
    start: str | pd.Timestamp | None,
    end: str | pd.Timestamp | None,
) -> pd.DataFrame:
    if df is None or df.empty:
        return pd.DataFrame(columns=OHLCV_COLUMNS)
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"]).dt.tz_localize(None)
    if start is not None:
        s_ts = pd.Timestamp(start).tz_localize(None).normalize()
        out = out[out["date"] >= s_ts]
    if end is not None:
        e_ts = pd.Timestamp(end).tz_localize(None).normalize()
        out = out[out["date"] <= e_ts]
    return out.sort_values("date").reset_index(drop=True)


def _resolve_period_start(
    df: pd.DataFrame | None,
    period: str,
    end: str | None = None,
) -> pd.Timestamp | None:
    if df is None or df.empty or period.lower() == "max":
        return None
    anchor = pd.Timestamp(end).date() if end else pd.Timestamp(df["date"].iloc[-1]).date()
    return pd.Timestamp(_period_to_start_date(period, anchor_date=anchor)).normalize()


class DataHub:
    """One-fetch/many-subscribers market data hub backed by ParquetStore and CacheStore."""

    def __init__(
        self,
        settings: Settings | None = None,
        fetcher: Any | None = None,
        fred_client: Any | None = None,
        sec_client: Any | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_dirs()
        self.parquet = ParquetStore(self.settings)
        self.cache = CacheStore(self.settings)
        self.fetcher = fetcher if fetcher is not None else YahooClient()
        self.fred_client = fred_client if fred_client is not None else FredClient(self.settings)
        self.sec_client = sec_client if sec_client is not None else SecEdgarClient(self.settings)

    def _call_fetch_ohlcv(
        self,
        symbol: str,
        start: str | None = None,
        end: str | None = None,
        period: str = "5y",
        allow_index: bool = False,
    ) -> pd.DataFrame:
        if callable(self.fetcher) and not hasattr(self.fetcher, "fetch_ohlcv"):
            raw = self.fetcher(symbol, start=start, end=end, period=period)
        elif hasattr(self.fetcher, "fetch_ohlcv"):
            try:
                raw = self.fetcher.fetch_ohlcv(
                    symbol, start=start, end=end, period=period, allow_index=allow_index
                )
            except TypeError:
                raw = self.fetcher.fetch_ohlcv(symbol, start=start, end=end, period=period)
        elif hasattr(self.fetcher, "get_ohlcv"):
            raw = self.fetcher.get_ohlcv(symbol, start=start, end=end, period=period)
        else:
            raise TypeError("Injected fetcher must be callable or define fetch_ohlcv()")
        return normalize_ohlcv_frame(raw, symbol)

    def _call_fetch_quote(self, symbol: str, allow_index: bool = False) -> dict[str, Any]:
        if hasattr(self.fetcher, "fetch_quote"):
            try:
                return dict(self.fetcher.fetch_quote(symbol, allow_index=allow_index))
            except TypeError:
                return dict(self.fetcher.fetch_quote(symbol))
        if hasattr(self.fetcher, "get_quote"):
            return dict(self.fetcher.get_quote(symbol))
        raise NotImplementedError("Fetcher does not support fetch_quote")

    def _call_fetch_fundamentals(self, symbol: str) -> dict[str, Any]:
        if hasattr(self.fetcher, "fetch_fundamentals"):
            return dict(self.fetcher.fetch_fundamentals(symbol))
        if hasattr(self.fetcher, "get_fundamentals"):
            return dict(self.fetcher.get_fundamentals(symbol))
        raise NotImplementedError("Fetcher does not support fetch_fundamentals")

    def _covers_requested_range(
        self,
        cached_df: pd.DataFrame | None,
        start: str | None,
        end: str | None,
    ) -> bool:
        if cached_df is None or cached_df.empty:
            return False
        first_dt = pd.Timestamp(cached_df["date"].iloc[0]).normalize()
        last_dt = pd.Timestamp(cached_df["date"].iloc[-1]).normalize()
        if start is not None and pd.Timestamp(start).normalize() < first_dt - pd.Timedelta(days=4):
            return False
        if end is not None and pd.Timestamp(end).normalize() > last_dt + pd.Timedelta(days=4):
            return False
        return True

    def _covers_period_depth(
        self,
        existing: pd.DataFrame | None,
        cached_fresh: dict[str, Any] | None,
        start: str | None,
        end: str | None,
        period: str,
    ) -> bool:
        if not self._covers_requested_range(existing, start, end):
            return False
        assert existing is not None
        if start is not None:
            return True
        if isinstance(cached_fresh, dict) and cached_fresh.get("covers_all"):
            return True
        needed_start = _resolve_period_start(existing, period, end)
        if needed_start is None:
            return False
        first_cached = pd.Timestamp(existing["date"].iloc[0]).normalize()
        covered_from_raw = cached_fresh.get("covered_from") if isinstance(cached_fresh, dict) else None
        effective_covered_from = (
            min(first_cached, pd.Timestamp(covered_from_raw).normalize())
            if covered_from_raw
            else first_cached
        )
        return bool(effective_covered_from <= needed_start + pd.Timedelta(days=7))

    def is_ohlcv_fresh(
        self,
        existing: pd.DataFrame | None,
        cached_fresh: dict[str, Any] | None,
        cached_meta: dict[str, Any] | None = None,
        now_ny: datetime | None = None,
    ) -> bool:
        """Return True if local Parquet covers the latest completed NYSE session or was already checked today."""
        if existing is None or existing.empty:
            return False
        if int(self.settings.ohlcv_cache_ttl_seconds) <= 0:
            return False

        expected_day = last_completed_nyse_trading_day(now_ny)
        last_cached_date = pd.Timestamp(existing["date"].iloc[-1]).date()
        if last_cached_date >= expected_day:
            return True

        if isinstance(cached_fresh, dict):
            checked_day = cached_fresh.get("checked_trading_day")
            if checked_day == expected_day.isoformat():
                return True
            if checked_day is None and cached_meta is not None:
                return True
        return False

    def _build_cached_ohlcv_response(
        self,
        sym: str,
        df_src: pd.DataFrame,
        period_norm: str,
        start: str | None,
        end: str | None,
        now_ny: datetime | None,
        stale_refresh_queued: bool = False,
        stale_fallback: bool = False,
        warning: str | None = None,
    ) -> tuple[pd.DataFrame, dict[str, Any]] | None:
        guarded = drop_incomplete_nyse_bar(df_src, now_ny=now_ny)
        if guarded is None or guarded.empty:
            return None
        eff_start = start if start is not None else _resolve_period_start(guarded, period_norm, end)
        sliced = _slice_date_range(guarded, eff_start, end)
        if sliced.empty:
            return None
        as_of = pd.Timestamp(sliced["date"].iloc[-1]).strftime("%Y-%m-%d")
        meta: dict[str, Any] = {
            "symbol": sym,
            "provider": "yahoo_finance",
            "source": "yahoo_finance",
            "as_of_date": as_of,
            "rows": int(len(sliced)),
            "data_version": _data_version(sliced),
            "cache_hit": True,
            "stale_fallback": stale_fallback,
            "stale_refresh_queued": stale_refresh_queued,
            "label": "market_data",
        }
        if warning is not None:
            meta["warning"] = warning
        return sliced, meta

    def get_ohlcv(
        self,
        symbol: str,
        start: str | None = None,
        end: str | None = None,
        period: str = "5y",
        force_refresh: bool = False,
        allow_index: bool = False,
        now_ny: datetime | None = None,
        allow_stale_while_revalidate: bool = False,
        on_stale: Callable[[str, bool], Any] | None = None,
    ) -> tuple[pd.DataFrame, dict[str, Any]]:
        """Fetch US OHLCV with NYSE session-aware daily Parquet cache, SWR, and LKG fallback."""
        sym = validate_us_ticker(symbol, allow_index=allow_index)
        period_norm = period.strip().lower()
        meta_key = f"ohlcv_meta:{sym}:{period_norm}"
        fresh_key = f"ohlcv_fresh:{sym}"
        ohlcv_ttl = max(0, int(self.settings.ohlcv_cache_ttl_seconds))

        cached_meta = None if force_refresh else self.cache.get(meta_key, max_age_seconds=ohlcv_ttl or None)
        cached_fresh = None if force_refresh else self.cache.get(fresh_key, max_age_seconds=ohlcv_ttl or None)
        existing = self.parquet.load_ohlcv(sym)

        if not force_refresh and existing is not None and not existing.empty:
            covers_depth = self._covers_period_depth(existing, cached_fresh, start, end, period_norm)
            if covers_depth:
                if self.is_ohlcv_fresh(existing, cached_fresh, cached_meta, now_ny=now_ny):
                    hit = self._build_cached_ohlcv_response(
                        sym, existing, period_norm, start, end, now_ny, stale_refresh_queued=False
                    )
                    if hit is not None:
                        return hit
                elif allow_stale_while_revalidate:
                    hit = self._build_cached_ohlcv_response(
                        sym, existing, period_norm, start, end, now_ny, stale_refresh_queued=True
                    )
                    if hit is not None:
                        if on_stale is not None:
                            try:
                                on_stale(sym, allow_index)
                            except Exception:  # noqa: BLE001
                                pass
                        return hit

        with _symbol_lock(sym):
            existing = self.parquet.load_ohlcv(sym)
            cached_meta = None if force_refresh else self.cache.get(meta_key, max_age_seconds=ohlcv_ttl or None)
            cached_fresh = None if force_refresh else self.cache.get(fresh_key, max_age_seconds=ohlcv_ttl or None)

            if (
                not force_refresh
                and existing is not None
                and not existing.empty
                and self._covers_period_depth(existing, cached_fresh, start, end, period_norm)
                and self.is_ohlcv_fresh(existing, cached_fresh, cached_meta, now_ny=now_ny)
            ):
                hit = self._build_cached_ohlcv_response(
                    sym, existing, period_norm, start, end, now_ny, stale_refresh_queued=False
                )
                if hit is not None:
                    return hit

            cold_period = (self.settings.timeline_cold_fetch_period or "5y").strip().lower()
            fetch_start = start
            fetch_period = period_norm

            if not force_refresh and existing is not None and not existing.empty and start is None:
                last_cached = pd.Timestamp(existing["date"].iloc[-1]).normalize()
                if self._covers_period_depth(existing, cached_fresh, start, end, period_norm):
                    fetch_start = (last_cached.date() + timedelta(days=1)).isoformat()
                    fetch_period = period_norm
                else:
                    fetch_start = None
                    fetch_period = (
                        cold_period if (end is None and period_norm in COLD_FETCH_UPGRADE_PERIODS) else period_norm
                    )
            elif start is None and end is None and period_norm in COLD_FETCH_UPGRADE_PERIODS:
                fetch_start = None
                fetch_period = cold_period

            try:
                fetched = self._call_fetch_ohlcv(
                    sym,
                    start=fetch_start,
                    end=end,
                    period=fetch_period,
                    allow_index=allow_index,
                )
                fetched = drop_incomplete_nyse_bar(fetched, now_ny=now_ny)

                if not fetched.empty:
                    self.parquet.save_ohlcv(sym, fetched, merge=True)
                    full_df = self.parquet.load_ohlcv(sym)
                else:
                    full_df = existing if existing is not None else fetched

                if full_df is None or full_df.empty:
                    raise ValueError(f"No OHLCV data available for {sym}")

                full_df = drop_incomplete_nyse_bar(full_df, now_ny=now_ny)
                if full_df is None or full_df.empty:
                    raise ValueError(f"No completed OHLCV bars available for {sym}")

                eff_start = start if start is not None else _resolve_period_start(full_df, period_norm, end)
                sliced = _slice_date_range(full_df, eff_start, end)
                as_of = (
                    pd.Timestamp(sliced["date"].iloc[-1]).strftime("%Y-%m-%d")
                    if not sliced.empty
                    else datetime.now(NY_TZ).date().isoformat()
                )
                meta: dict[str, Any] = {
                    "symbol": sym,
                    "provider": "yahoo_finance",
                    "source": "yahoo_finance",
                    "as_of_date": as_of,
                    "rows": int(len(sliced)),
                    "data_version": _data_version(sliced),
                    "cache_hit": False,
                    "stale_fallback": False,
                    "stale_refresh_queued": False,
                    "label": "market_data",
                }

                expected_day = last_completed_nyse_trading_day(now_ny)
                last_full_date = pd.Timestamp(full_df["date"].iloc[-1]).date()
                store_ttl = ohlcv_ttl
                if fetch_start is not None and fetched.empty and last_full_date < expected_day:
                    store_ttl = max(60, int(self.settings.ohlcv_retry_cooldown_seconds))

                if store_ttl > 0:
                    self.cache.set(meta_key, meta, ttl_seconds=store_ttl)

                    first_full = pd.Timestamp(full_df["date"].iloc[0]).normalize()
                    req_start = (
                        pd.Timestamp(start).normalize()
                        if start is not None
                        else _resolve_period_start(full_df, fetch_period, end)
                    )
                    covers_all = fetch_period == "max"
                    covered_from_ts = first_full if req_start is None else min(first_full, req_start)
                    if isinstance(cached_fresh, dict):
                        if cached_fresh.get("covers_all"):
                            covers_all = True
                        if cached_fresh.get("covered_from"):
                            covered_from_ts = min(
                                covered_from_ts,
                                pd.Timestamp(cached_fresh["covered_from"]).normalize(),
                            )
                    self.cache.set(
                        fresh_key,
                        {
                            "last_date": last_full_date.isoformat(),
                            "checked_trading_day": expected_day.isoformat(),
                            "covered_from": covered_from_ts.strftime("%Y-%m-%d"),
                            "covers_all": covers_all,
                        },
                        ttl_seconds=store_ttl,
                    )
                return sliced, meta
            except Exception as exc:  # noqa: BLE001
                if existing is not None and not existing.empty:
                    hit = self._build_cached_ohlcv_response(
                        sym,
                        existing,
                        period_norm,
                        start,
                        end,
                        now_ny,
                        stale_refresh_queued=False,
                        stale_fallback=True,
                        warning=f"Transient fetch error ({exc}); served last-known-good Parquet cache.",
                    )
                    if hit is not None:
                        return hit
                raise

    def refresh_ohlcv_if_stale(
        self,
        symbol: str,
        allow_index: bool = False,
        now_ny: datetime | None = None,
    ) -> dict[str, Any]:
        """Refresh daily OHLCV timeline incrementally only if behind last completed NYSE trading day."""
        sym = validate_us_ticker(symbol, allow_index=allow_index)
        existing = self.parquet.load_ohlcv(sym)
        ohlcv_ttl = max(0, int(self.settings.ohlcv_cache_ttl_seconds))
        cached_fresh = self.cache.get(f"ohlcv_fresh:{sym}", max_age_seconds=ohlcv_ttl or None)

        if (
            existing is not None
            and not existing.empty
            and self.is_ohlcv_fresh(existing, cached_fresh, None, now_ny=now_ny)
        ):
            return {
                "symbol": sym,
                "status": "skipped_fresh",
                "as_of_date": pd.Timestamp(existing["date"].iloc[-1]).strftime("%Y-%m-%d"),
            }

        fetch_period = (self.settings.timeline_cold_fetch_period or "5y").strip().lower()
        df, meta = self.get_ohlcv(
            sym,
            period=fetch_period,
            allow_index=allow_index,
            now_ny=now_ny,
            allow_stale_while_revalidate=False,
        )
        return {
            "symbol": sym,
            "status": "stale_fallback" if meta.get("stale_fallback") else "updated",
            "as_of_date": meta.get("as_of_date"),
            "rows": int(len(df)),
        }

    def get_quote(
        self,
        symbol: str,
        force_refresh: bool = False,
        allow_index: bool = False,
    ) -> dict[str, Any]:
        """Return latest US USD quote with TTL cache and last-known-good fallback."""
        sym = validate_us_ticker(symbol, allow_index=allow_index)
        cache_key = f"quote:{sym}"
        if not force_refresh:
            cached = self.cache.get(cache_key)
            if isinstance(cached, dict):
                return {**cached, "cache_hit": True}

        try:
            quote = self._call_fetch_quote(sym, allow_index=allow_index)
            quote.setdefault("symbol", sym)
            quote.setdefault("currency", "USD")
            quote["provider"] = "yahoo_finance"
            quote.setdefault("as_of_date", datetime.now(NY_TZ).date().isoformat())
            quote.setdefault("label", "market_data")
            self.cache.set(cache_key, quote)
            return {**quote, "cache_hit": False}
        except Exception as exc:  # noqa: BLE001
            lkg = self.cache.get_last_known_good(cache_key)
            if isinstance(lkg, dict):
                return {
                    **lkg,
                    "cache_hit": True,
                    "stale_fallback": True,
                    "warning": f"Transient quote error ({exc}); served last-known-good cache.",
                }
            # Fallback to latest Parquet bar if quote endpoint fails
            pq = self.parquet.load_ohlcv(sym)
            if pq is not None and not pq.empty:
                last_row = pq.iloc[-1]
                prev_close = float(pq.iloc[-2]["close"]) if len(pq) >= 2 else float(last_row["close"])
                price = float(last_row["close"])
                chg = price - prev_close
                chg_pct = (chg / prev_close) * 100.0 if prev_close else 0.0
                return {
                    "symbol": sym,
                    "price": round(price, 4),
                    "previous_close": round(prev_close, 4),
                    "change": round(chg, 4),
                    "change_pct": round(chg_pct, 4),
                    "volume": int(last_row["volume"]),
                    "currency": "USD",
                    "provider": "yahoo_finance",
                    "as_of_date": pd.Timestamp(last_row["date"]).strftime("%Y-%m-%d"),
                    "cache_hit": True,
                    "stale_fallback": True,
                    "label": "market_data",
                }
            raise

    def get_quotes(
        self,
        symbols: list[str],
        force_refresh: bool = False,
        allow_index: bool = False,
    ) -> list[dict[str, Any]]:
        """Fetch quotes for a list of validated US tickers."""
        return [
            self.get_quote(sym, force_refresh=force_refresh, allow_index=allow_index)
            for sym in symbols
        ]

    _FUNDAMENTALS_SCHEMA_KEYS: tuple[str, ...] = (
        "quote_type",
        "nav_price",
        "net_expense_ratio",
        "ytd_return",
    )

    def get_fundamentals_snapshot(
        self,
        symbol: str,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Fetch fundamentals snapshot from Yahoo Finance with daily TTL cache & LKG fallback."""
        sym = validate_us_ticker(symbol, allow_index=False)
        cache_key = f"fundamentals:{sym}"
        fund_ttl = max(0, int(self.settings.fundamentals_cache_ttl_seconds))
        if not force_refresh:
            cached = self.cache.get(cache_key, max_age_seconds=fund_ttl)
            if isinstance(cached, dict) and all(k in cached for k in self._FUNDAMENTALS_SCHEMA_KEYS):
                return {**cached, "cache_hit": True}

        try:
            snap = self._call_fetch_fundamentals(sym)
            snap.setdefault("symbol", sym)
            snap.setdefault("currency", "USD")
            snap["provider"] = "yahoo_finance"
            snap.setdefault("as_of_date", datetime.now(NY_TZ).date().isoformat())
            snap.setdefault("label", "market_data")
            self.cache.set(cache_key, snap, ttl_seconds=fund_ttl)
            return {**snap, "cache_hit": False}
        except Exception as exc:  # noqa: BLE001
            lkg = self.cache.get_last_known_good(cache_key)
            if isinstance(lkg, dict):
                return {
                    **lkg,
                    "cache_hit": True,
                    "stale_fallback": True,
                    "warning": f"Transient fundamentals error ({exc}); served last-known-good cache.",
                }
            return {
                "symbol": sym,
                "name": sym,
                "sector": "Unknown",
                "currency": "USD",
                "provider": "yahoo_finance",
                "as_of_date": datetime.now(NY_TZ).date().isoformat(),
                "stale_fallback": True,
                "warning": f"Fundamentals unavailable ({exc}); returned clean minimal fallback.",
                "label": "market_data",
            }

    @staticmethod
    def _normalize_positive_float(val: Any) -> float | None:
        if val is None or isinstance(val, bool):
            return None
        try:
            f = float(val)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(f) or f <= 0.0:
            return None
        return f

    def get_market_cap(self, symbol: str, force_refresh: bool = False) -> float | None:
        """Fetch positive finite market cap (with daily TTL cache & fundamentals fallback)."""
        if symbol.startswith("^"):
            return None
        sym = validate_us_ticker(symbol, allow_index=False)
        cache_key = f"market_cap:{sym}"
        fund_ttl = max(0, int(self.settings.fundamentals_cache_ttl_seconds))

        if not force_refresh:
            cached = self.cache.get(cache_key, max_age_seconds=fund_ttl)
            if isinstance(cached, dict):
                return self._normalize_positive_float(cached.get("market_cap"))
            cached_fund = self.cache.get(f"fundamentals:{sym}", max_age_seconds=fund_ttl)
            if isinstance(cached_fund, dict):
                fund_mc = self._normalize_positive_float(cached_fund.get("market_cap"))
                if fund_mc is not None:
                    self.cache.set(cache_key, {"market_cap": fund_mc}, ttl_seconds=fund_ttl)
                    return fund_mc

        raw_val: Any = None
        try:
            if hasattr(self.fetcher, "fetch_market_cap"):
                raw_val = self.fetcher.fetch_market_cap(sym)
            elif hasattr(self.fetcher, "fetch_fundamentals") or hasattr(
                self.fetcher, "get_fundamentals"
            ):
                snap = self.get_fundamentals_snapshot(sym, force_refresh=force_refresh)
                if isinstance(snap, dict):
                    raw_val = snap.get("market_cap")
        except Exception:  # noqa: BLE001
            return None

        val = self._normalize_positive_float(raw_val)
        self.cache.set(cache_key, {"market_cap": val}, ttl_seconds=fund_ttl)
        return val

    def _cached_payload_fetch(
        self,
        cache_key: str,
        ttl_seconds: int,
        force_refresh: bool,
        fetch_fn: Callable[[], dict[str, Any]],
        fallback_payload: dict[str, Any],
    ) -> dict[str, Any]:
        ttl = max(0, int(ttl_seconds))
        if not force_refresh and ttl > 0:
            cached = self.cache.get(cache_key, max_age_seconds=ttl)
            if isinstance(cached, dict):
                return {**cached, "cache_hit": True}

        try:
            payload = dict(fetch_fn())
            if ttl > 0:
                self.cache.set(cache_key, payload, ttl_seconds=ttl)
            return {**payload, "cache_hit": False}
        except Exception as exc:  # noqa: BLE001
            lkg = self.cache.get_last_known_good(cache_key)
            if isinstance(lkg, dict):
                return {
                    **lkg,
                    "cache_hit": True,
                    "stale_fallback": True,
                    "warning": f"Transient error ({exc}); served last-known-good cache.",
                }
            return {
                **fallback_payload,
                "stale_fallback": True,
                "warning": f"Data unavailable ({exc}); returned minimal fallback.",
            }

    def get_etf_fund_data(self, symbol: str, force_refresh: bool = False) -> dict[str, Any]:
        """Fetch ETF holdings (Top 10), sector weights, asset classes, and operations with daily cache."""
        sym = validate_us_ticker(symbol, allow_index=False)
        fallback = {
            "symbol": sym,
            "is_etf": False,
            "top_holdings": [],
            "sector_weightings": {},
            "asset_classes": {},
            "fund_operations": {},
            "fund_overview": {},
            "equity_holdings": {},
            "holdings_scope_note": "Yahoo Finance ETF fund data unavailable.",
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }
        if not hasattr(self.fetcher, "fetch_etf_fund_data"):
            return fallback
        return self._cached_payload_fetch(
            cache_key=f"etf_fund_data:{sym}",
            ttl_seconds=self.settings.extended_data_cache_ttl_seconds,
            force_refresh=force_refresh,
            fetch_fn=lambda: self.fetcher.fetch_etf_fund_data(sym),
            fallback_payload=fallback,
        )

    def get_dividends_and_splits(self, symbol: str, force_refresh: bool = False) -> dict[str, Any]:
        """Fetch dividend & stock split history with daily TTL cache & LKG fallback."""
        sym = validate_us_ticker(symbol, allow_index=False)
        fallback = {
            "symbol": sym,
            "dividends": [],
            "dividend_count": 0,
            "ttm_dividend_per_share": 0.0,
            "splits": [],
            "split_count": 0,
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }
        if not hasattr(self.fetcher, "fetch_dividends_and_splits"):
            return fallback
        return self._cached_payload_fetch(
            cache_key=f"dividends_splits:{sym}",
            ttl_seconds=self.settings.extended_data_cache_ttl_seconds,
            force_refresh=force_refresh,
            fetch_fn=lambda: self.fetcher.fetch_dividends_and_splits(sym),
            fallback_payload=fallback,
        )

    def get_financial_statements(self, symbol: str, force_refresh: bool = False) -> dict[str, Any]:
        """Fetch annual/quarterly Income Statement, Balance Sheet, and Cash Flow summaries."""
        sym = validate_us_ticker(symbol, allow_index=False)
        empty_stmt = {"periods": [], "rows": {}}
        fallback = {
            "symbol": sym,
            "income_annual": empty_stmt,
            "income_quarterly": empty_stmt,
            "balance_annual": empty_stmt,
            "balance_quarterly": empty_stmt,
            "cashflow_annual": empty_stmt,
            "cashflow_quarterly": empty_stmt,
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }
        if not hasattr(self.fetcher, "fetch_financial_statements"):
            return fallback
        return self._cached_payload_fetch(
            cache_key=f"financials:{sym}",
            ttl_seconds=self.settings.extended_data_cache_ttl_seconds,
            force_refresh=force_refresh,
            fetch_fn=lambda: self.fetcher.fetch_financial_statements(sym),
            fallback_payload=fallback,
        )

    def get_earnings_and_analysts(self, symbol: str, force_refresh: bool = False) -> dict[str, Any]:
        """Fetch earnings surprises/dates, analyst targets, recommendations, and holders."""
        sym = validate_us_ticker(symbol, allow_index=False)
        fallback = {
            "symbol": sym,
            "earnings_dates": [],
            "analyst_price_targets": {},
            "recommendations_summary": [],
            "major_holders": {},
            "institutional_holders": [],
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }
        if not hasattr(self.fetcher, "fetch_earnings_and_analysts"):
            return fallback
        return self._cached_payload_fetch(
            cache_key=f"earnings_analysts:{sym}",
            ttl_seconds=self.settings.extended_data_cache_ttl_seconds,
            force_refresh=force_refresh,
            fetch_fn=lambda: self.fetcher.fetch_earnings_and_analysts(sym),
            fallback_payload=fallback,
        )

    def get_ticker_news(
        self,
        symbol: str,
        limit: int = 15,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Fetch Yahoo Finance ticker news headlines scored with deterministic offline sentiment."""
        sym = validate_us_ticker(symbol, allow_index=True)
        fallback = {
            "symbol": sym,
            "items": [],
            "summary": {
                "count": 0,
                "avg_score": 0.0,
                "overall_label": "neutral",
                "bullish_count": 0,
                "neutral_count": 0,
                "bearish_count": 0,
                "method": "offline_financial_lexicon",
                "label": "computed",
            },
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }
        if not hasattr(self.fetcher, "fetch_news"):
            return fallback

        def _fetch_and_score() -> dict[str, Any]:
            from agent.research.sentiment import score_news_items

            raw_items = self.fetcher.fetch_news(sym, limit=limit)
            scored = score_news_items(list(raw_items or []))
            return {
                "symbol": sym,
                "items": scored["items"],
                "summary": scored["summary"],
                "provider": "yahoo_finance",
                "as_of_date": datetime.now(NY_TZ).date().isoformat(),
                "label": "market_data",
            }

        return self._cached_payload_fetch(
            cache_key=f"news:{sym}:{limit}",
            ttl_seconds=self.settings.news_cache_ttl_seconds,
            force_refresh=force_refresh,
            fetch_fn=_fetch_and_score,
            fallback_payload=fallback,
        )

    def get_treasury_yield_curve(self, force_refresh: bool = False) -> dict[str, Any]:
        """Fetch US Treasury yield indices (^IRX, ^FVX, ^TNX, ^TYX) as read-only macro references."""
        cache_key = "macro:treasury_yield_curve"
        ttl = max(0, int(self.settings.macro_cache_ttl_seconds))
        if not force_refresh and ttl > 0:
            cached = self.cache.get(cache_key, max_age_seconds=ttl)
            if isinstance(cached, dict):
                return {**cached, "cache_hit": True}

        yield_names = {
            "^IRX": "3M T-Bill",
            "^FVX": "5Y Treasury",
            "^TNX": "10Y Treasury",
            "^TYX": "30Y Treasury",
        }
        yields_map: dict[str, dict[str, Any]] = {}
        as_of_dates: list[str] = []
        target_indices = sorted(US_TREASURY_YIELD_INDICES)

        def _fetch_one_yield(idx_sym: str) -> tuple[str, dict[str, Any] | None]:
            try:
                q = self.get_quote(idx_sym, force_refresh=force_refresh, allow_index=True)
                px = q.get("price")
                if px is not None:
                    return idx_sym, {
                        "symbol": idx_sym,
                        "name": yield_names.get(idx_sym, idx_sym),
                        "yield_pct": round(float(px), 4),
                        "change_pct": q.get("change_pct"),
                        "as_of_date": q.get("as_of_date"),
                    }
            except Exception:  # noqa: BLE001
                pass
            return idx_sym, None

        with ThreadPoolExecutor(max_workers=4) as pool:
            for idx_sym, row in pool.map(_fetch_one_yield, target_indices):
                if row is not None:
                    yields_map[idx_sym] = row
                    if row.get("as_of_date"):
                        as_of_dates.append(str(row["as_of_date"]))

        irx = (yields_map.get("^IRX") or {}).get("yield_pct")
        fvx = (yields_map.get("^FVX") or {}).get("yield_pct")
        tnx = (yields_map.get("^TNX") or {}).get("yield_pct")
        spread_10y_3m = round(float(tnx) - float(irx), 4) if tnx is not None and irx is not None else None
        spread_10y_5y = round(float(tnx) - float(fvx), 4) if tnx is not None and fvx is not None else None
        live_rf = round(float(irx) / 100.0, 6) if irx is not None else None

        payload = {
            "yields": yields_map,
            "spread_10y_3m": spread_10y_3m,
            "spread_10y_5y": spread_10y_5y,
            "inverted_10y_3m": bool(spread_10y_3m < 0.0) if spread_10y_3m is not None else None,
            "live_risk_free_rate": live_rf,
            "static_default_risk_free_rate": float(self.settings.risk_free_rate),
            "provider": "yahoo_finance",
            "as_of_date": max(as_of_dates) if as_of_dates else datetime.now(NY_TZ).date().isoformat(),
            "label": "computed",
        }
        if yields_map and ttl > 0:
            self.cache.set(cache_key, payload, ttl_seconds=ttl)
        return {**payload, "cache_hit": False}

    def get_fred_macro_snapshot(
        self,
        series_ids: list[str] | None = None,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Fetch official FRED US macro snapshot with TTL cache, non-empty LKG preservation, and outage backoff."""
        key_suffix = ",".join(sorted(s.strip().upper() for s in series_ids)) if series_ids else "default"
        cache_key = f"fred_macro:{key_suffix}"
        backoff_key = f"fred_macro_backoff:{key_suffix}"
        backoff_ttl_seconds = 120
        ttl = max(0, int(self.settings.macro_cache_ttl_seconds))
        fallback = {
            "provider": "fred",
            "series": {},
            "count": 0,
            "errors": {},
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "macro_data",
        }
        if not hasattr(self.fred_client, "fetch_macro_snapshot"):
            return fallback

        if not force_refresh and ttl > 0:
            cached = self.cache.get(cache_key, max_age_seconds=ttl)
            if isinstance(cached, dict) and int(cached.get("count") or 0) > 0:
                return {**cached, "cache_hit": True}
            backoff = self.cache.get(backoff_key, max_age_seconds=backoff_ttl_seconds)
            if isinstance(backoff, dict):
                lkg_hit = self.cache.get_last_known_good(cache_key)
                if isinstance(lkg_hit, dict) and int(lkg_hit.get("count") or 0) > 0:
                    return {
                        **lkg_hit,
                        "cache_hit": True,
                        "stale_fallback": True,
                        "warning": backoff.get("warning") or "FRED temporarily unreachable; served last-known-good cache.",
                    }
                return {**backoff, "cache_hit": True}

        errors_out: dict[str, str] = {}
        err_msg = ""
        try:
            payload = dict(self.fred_client.fetch_macro_snapshot(series_ids=series_ids))
            if int(payload.get("count") or 0) > 0:
                if ttl > 0:
                    self.cache.set(cache_key, payload, ttl_seconds=ttl)
                return {**payload, "cache_hit": False}
            errors_out = dict(payload.get("errors") or {})
            err_msg = next(iter(errors_out.values()), "No FRED series returned")
        except Exception as exc:  # noqa: BLE001
            err_msg = str(exc)
            errors_out = {"fred": err_msg}

        warning_msg = f"FRED outage or unreachable ({err_msg}); serving fallback."
        lkg = self.cache.get_last_known_good(cache_key)
        if isinstance(lkg, dict) and int(lkg.get("count") or 0) > 0:
            backoff_marker = {
                **fallback,
                "errors": errors_out,
                "stale_fallback": True,
                "warning": warning_msg,
            }
            self.cache.set(backoff_key, backoff_marker, ttl_seconds=backoff_ttl_seconds)
            return {
                **lkg,
                "cache_hit": True,
                "stale_fallback": True,
                "warning": warning_msg,
            }

        empty_out = {
            **fallback,
            "errors": errors_out,
            "stale_fallback": True,
            "warning": warning_msg,
        }
        self.cache.set(backoff_key, empty_out, ttl_seconds=backoff_ttl_seconds)
        return {**empty_out, "cache_hit": False}

    def get_sec_filings(
        self,
        symbol: str,
        forms: tuple[str, ...] = ("10-K", "10-Q", "8-K"),
        limit: int = 15,
        include_xbrl: bool = False,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """Fetch recent official SEC EDGAR filings (and optional XBRL summary) for a US equity."""
        sym = validate_us_ticker(symbol, allow_index=False)
        forms_key = ",".join(f.strip().upper() for f in forms)
        fallback = {
            "symbol": sym,
            "cik": None,
            "entity_name": sym,
            "filings": [],
            "count": 0,
            "provider": "sec_edgar",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "official_filing",
        }
        if not hasattr(self.sec_client, "fetch_recent_filings"):
            return fallback
        return self._cached_payload_fetch(
            cache_key=f"sec_filings:{sym}:{forms_key}:{limit}:{int(include_xbrl)}",
            ttl_seconds=self.settings.filings_cache_ttl_seconds,
            force_refresh=force_refresh,
            fetch_fn=lambda: self.sec_client.fetch_recent_filings(
                sym, forms=forms, limit=limit, include_xbrl=include_xbrl
            ),
            fallback_payload=fallback,
        )

    def get_issuer_snapshot(
        self,
        symbol: str,
        allow_stale_while_revalidate: bool = False,
        on_stale: Callable[[str, bool], Any] | None = None,
    ) -> dict[str, Any]:
        """Composite issuer/ETF snapshot (quote, fundamentals, ETF fund data, TA, risk vs SPY)."""
        from agent.compute.risk import compute_returns_and_risk
        from agent.indicators.engine import compute_technical_summary

        sym = validate_us_ticker(symbol, allow_index=True)
        is_index = sym.startswith("^")

        try:
            quote = self.get_quote(sym, allow_index=is_index)
        except Exception:  # noqa: BLE001
            quote = {"symbol": sym, "currency": "USD", "provider": "yahoo_finance"}

        fundamentals: dict[str, Any] = {}
        quote_type = "INDEX" if is_index else "EQUITY"
        etf_fund_data: dict[str, Any] | None = None

        if not is_index:
            try:
                fundamentals = self.get_fundamentals_snapshot(sym)
            except Exception:  # noqa: BLE001
                fundamentals = {"symbol": sym, "name": sym, "currency": "USD", "provider": "yahoo_finance"}

            raw_qtype = str(fundamentals.get("quote_type") or "").upper()
            if raw_qtype in {"ETF", "MUTUALFUND"} or fundamentals.get("fund_family"):
                quote_type = "ETF"
                etf_fund_data = self.get_etf_fund_data(sym)
            elif raw_qtype:
                quote_type = raw_qtype
            else:
                # Probe ETF data cleanly in case fake/minimal fundamentals omitted quote_type
                probe_etf = self.get_etf_fund_data(sym)
                if probe_etf.get("is_etf"):
                    quote_type = "ETF"
                    etf_fund_data = probe_etf

        technical_summary: dict[str, Any] = {}
        risk_metrics: dict[str, Any] = {}
        as_of_date = quote.get("as_of_date")

        try:
            df, meta = self.get_ohlcv(
                sym,
                period="1y",
                allow_index=is_index,
                allow_stale_while_revalidate=allow_stale_while_revalidate,
                on_stale=on_stale,
            )
            if df is not None and not df.empty:
                as_of_date = meta.get("as_of_date", as_of_date)
                technical_summary = compute_technical_summary(df, source="yahoo_finance")

                benchmark_df = None
                if sym != "SPY":
                    try:
                        benchmark_df, _ = self.get_ohlcv(
                            "SPY",
                            period="1y",
                            allow_stale_while_revalidate=allow_stale_while_revalidate,
                            on_stale=on_stale,
                        )
                    except Exception:  # noqa: BLE001
                        benchmark_df = None

                risk_raw = compute_returns_and_risk(
                    df,
                    benchmark=benchmark_df,
                    risk_free_rate=self.settings.risk_free_rate,
                    source="yahoo_finance",
                    as_of_date=as_of_date,
                )
                bench = risk_raw.get("benchmark_metrics") or {}
                risk_metrics = {
                    **risk_raw,
                    "beta": bench.get("beta"),
                    "alpha": bench.get("alpha"),
                    "r_squared": bench.get("r_squared"),
                }
        except Exception:  # noqa: BLE001
            pass

        return {
            "symbol": sym,
            "quote_type": quote_type,
            "currency": "USD",
            "source": "yahoo_finance",
            "as_of_date": as_of_date,
            "label": "computed",
            "quote": quote,
            "fundamentals": fundamentals,
            "etf_fund_data": etf_fund_data,
            "technical_summary": technical_summary,
            "risk": risk_metrics,
            "risk_metrics": risk_metrics,
        }
