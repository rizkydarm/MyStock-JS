"""Yahoo Finance-only client (D4) with NYSE calendar guard and httpx v8 fallback."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx
import numpy as np
import pandas as pd
import yfinance as yf

from agent.data_service.validators import validate_us_ticker

NY_TZ = ZoneInfo("America/New_York")
NYSE_CLOSE_BUFFER_TIME = time(16, 5)
OHLCV_COLUMNS: list[str] = [
    "date",
    "open",
    "high",
    "low",
    "close",
    "adj_close",
    "volume",
    "symbol",
]


def _observed_holiday(dt: date) -> date:
    if dt.weekday() == 5:  # Saturday -> Friday
        return dt - timedelta(days=1)
    if dt.weekday() == 6:  # Sunday -> Monday
        return dt + timedelta(days=1)
    return dt


def _nth_weekday_of_month(year: int, month: int, weekday: int, n: int) -> date:
    first = date(year, month, 1)
    offset = (weekday - first.weekday()) % 7
    return first + timedelta(days=offset + (n - 1) * 7)


def _last_weekday_of_month(year: int, month: int, weekday: int) -> date:
    if month == 12:
        last = date(year, 12, 31)
    else:
        last = date(year, month + 1, 1) - timedelta(days=1)
    offset = (last.weekday() - weekday) % 7
    return last - timedelta(days=offset)


def _easter_sunday(year: int) -> date:
    """Anonymous Gregorian algorithm for Easter Sunday."""
    a = year % 19
    b = year // 100
    c = year % 100
    d = b // 4
    e = b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4
    k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    month = (h + l - 7 * m + 114) // 31
    day = ((h + l - 7 * m + 114) % 31) + 1
    return date(year, month, day)


def nyse_holidays_for_year(year: int) -> set[date]:
    """Return standard NYSE market holiday dates for a given calendar year."""
    holidays: set[date] = {
        _observed_holiday(date(year, 1, 1)),  # New Year's Day
        _nth_weekday_of_month(year, 1, 0, 3),  # MLK Day
        _nth_weekday_of_month(year, 2, 0, 3),  # Presidents' Day
        _easter_sunday(year) - timedelta(days=2),  # Good Friday
        _last_weekday_of_month(year, 5, 0),  # Memorial Day
        _nth_weekday_of_month(year, 9, 0, 1),  # Labor Day
        _nth_weekday_of_month(year, 11, 3, 4),  # Thanksgiving
        _observed_holiday(date(year, 12, 25)),  # Christmas
    }
    if year >= 2022:
        holidays.add(_observed_holiday(date(year, 6, 19)))  # Juneteenth
    holidays.add(_observed_holiday(date(year, 7, 4)))  # Independence Day
    # Edge case: next year's Jan 1 observed on Dec 31 of `year`
    jan1_next = _observed_holiday(date(year + 1, 1, 1))
    if jan1_next.year == year:
        holidays.add(jan1_next)
    return holidays


def is_nyse_trading_day(day: date | datetime | pd.Timestamp) -> bool:
    """Return True if the given date is a regular NYSE weekday trading session."""
    d = day.date() if isinstance(day, (datetime, pd.Timestamp)) else day
    if d.weekday() >= 5:
        return False
    return d not in nyse_holidays_for_year(d.year)


def last_completed_nyse_trading_day(now_ny: datetime | None = None) -> date:
    """Return the most recent completed NYSE trading day respecting the 16:05 ET close buffer."""
    current_ny = now_ny.astimezone(NY_TZ) if now_ny is not None else datetime.now(NY_TZ)
    candidate = current_ny.date()
    if is_nyse_trading_day(candidate) and current_ny.time() >= NYSE_CLOSE_BUFFER_TIME:
        return candidate
    candidate -= timedelta(days=1)
    while not is_nyse_trading_day(candidate):
        candidate -= timedelta(days=1)
    return candidate


def drop_incomplete_nyse_bar(
    df: pd.DataFrame,
    now_ny: datetime | None = None,
) -> pd.DataFrame:
    """Drop today's bar if NYSE regular session has not closed yet (16:05 ET guard)."""
    if df is None or df.empty or "date" not in df.columns:
        return df
    current_ny = now_ny.astimezone(NY_TZ) if now_ny is not None else datetime.now(NY_TZ)
    today_ny = current_ny.date()
    if current_ny.time() >= NYSE_CLOSE_BUFFER_TIME:
        return df
    out = df.copy()
    bar_dates = pd.to_datetime(out["date"]).dt.date
    if (bar_dates == today_ny).any():
        out = out[bar_dates != today_ny].reset_index(drop=True)
    return out


def normalize_ohlcv_frame(df: pd.DataFrame, symbol: str) -> pd.DataFrame:
    """Normalize any OHLCV DataFrame into canonical naive-date US USD format."""
    if df is None or df.empty:
        return pd.DataFrame(columns=OHLCV_COLUMNS)

    frame = df.copy()
    if isinstance(frame.columns, pd.MultiIndex):
        frame.columns = [col[0] if isinstance(col, tuple) else col for col in frame.columns]

    if "date" not in {str(c).lower() for c in frame.columns}:
        frame = frame.reset_index()

    rename_map: dict[Any, str] = {}
    for col in frame.columns:
        key = str(col).strip().lower().replace(" ", "_")
        if key in ("date", "datetime", "index", "timestamp"):
            rename_map[col] = "date"
        elif key == "open":
            rename_map[col] = "open"
        elif key == "high":
            rename_map[col] = "high"
        elif key == "low":
            rename_map[col] = "low"
        elif key == "close":
            rename_map[col] = "close"
        elif key in ("adj_close", "adjclose", "adjusted_close"):
            rename_map[col] = "adj_close"
        elif key == "volume":
            rename_map[col] = "volume"
        elif key == "symbol":
            rename_map[col] = "symbol"
    frame = frame.rename(columns=rename_map)

    if "date" not in frame.columns or "close" not in frame.columns:
        raise ValueError("OHLCV frame must contain 'date' and 'close' columns")

    dates = pd.to_datetime(frame["date"], errors="coerce")
    if getattr(dates.dt, "tz", None) is not None:
        dates = dates.dt.tz_convert(NY_TZ).dt.tz_localize(None)
    frame["date"] = dates.dt.normalize()

    if "adj_close" not in frame.columns:
        frame["adj_close"] = frame["close"]
    for col in ("open", "high", "low"):
        if col not in frame.columns:
            frame[col] = frame["close"]
    if "volume" not in frame.columns:
        frame["volume"] = 0.0

    for col in ("open", "high", "low", "close", "adj_close", "volume"):
        frame[col] = pd.to_numeric(frame[col], errors="coerce").astype(float)

    frame["symbol"] = symbol
    frame = frame.dropna(subset=["date", "close"])
    frame = frame[frame["close"] > 0.0]
    frame = frame[frame["date"].map(is_nyse_trading_day)]
    frame = frame.drop_duplicates(subset=["date"], keep="last").sort_values("date")
    return frame[OHLCV_COLUMNS].reset_index(drop=True)


def _period_to_start_date(period: str, anchor_date: date | None = None) -> date:
    anchor = anchor_date or datetime.now(NY_TZ).date()
    key = period.lower()
    if key == "ytd":
        return date(anchor.year, 1, 1)
    mapping = {
        "1mo": 31,
        "3mo": 92,
        "6mo": 183,
        "1y": 366,
        "2y": 731,
        "3y": 1096,
        "5y": 1827,
        "10y": 3653,
        "max": 365 * 40,
    }
    days = mapping.get(key, 1827)
    return anchor - timedelta(days=days)


class YahooClient:
    """Direct Yahoo Finance client using yfinance + httpx v8 chart JSON fallback."""

    CHART_URLS = (
        "https://query1.finance.yahoo.com/v8/finance/chart/{symbol}",
        "https://query2.finance.yahoo.com/v8/finance/chart/{symbol}",
    )

    def __init__(self, timeout: float = 15.0) -> None:
        self.timeout = timeout

    def _fetch_chart_v8_json(
        self,
        symbol: str,
        start: str | None = None,
        end: str | None = None,
        period: str = "5y",
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"interval": "1d", "events": "div,splits"}
        if start is not None or end is not None or period.lower() == "3y":
            start_dt = pd.Timestamp(start) if start else pd.Timestamp(_period_to_start_date(period))
            end_dt = pd.Timestamp(end) + pd.Timedelta(days=1) if end else pd.Timestamp.utcnow()
            params["period1"] = int(start_dt.timestamp())
            params["period2"] = int(end_dt.timestamp())
        else:
            params["range"] = period

        headers = {"User-Agent": "Mozilla/5.0 (compatible; MyStockApp/1.0)"}
        last_exc: Exception | None = None
        for template in self.CHART_URLS:
            url = template.format(symbol=symbol)
            try:
                with httpx.Client(timeout=self.timeout, headers=headers) as client:
                    resp = client.get(url, params=params)
                    resp.raise_for_status()
                    data = resp.json()
                result = (data.get("chart") or {}).get("result")
                if not result:
                    err = (data.get("chart") or {}).get("error")
                    raise ValueError(f"Yahoo chart returned empty result for {symbol}: {err}")
                return result[0]
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
        raise RuntimeError(f"Yahoo v8 chart HTTP request failed for {symbol}: {last_exc}") from last_exc

    def fetch_ohlcv(
        self,
        symbol: str,
        start: str | None = None,
        end: str | None = None,
        period: str = "5y",
        allow_index: bool = False,
    ) -> pd.DataFrame:
        """Fetch daily OHLCV from Yahoo Finance via yfinance, falling back to v8 chart JSON."""
        sym = validate_us_ticker(symbol, allow_index=allow_index)
        if start is not None and end is None:
            if pd.Timestamp(start).date() > datetime.now(NY_TZ).date():
                return pd.DataFrame(columns=OHLCV_COLUMNS)
        try:
            ticker = yf.Ticker(sym)
            if start is not None or end is not None:
                raw = ticker.history(start=start, end=end, interval="1d", auto_adjust=False)
            elif period.lower() == "3y":
                raw = ticker.history(
                    start=_period_to_start_date("3y").isoformat(),
                    interval="1d",
                    auto_adjust=False,
                )
            else:
                raw = ticker.history(period=period, interval="1d", auto_adjust=False)
            if raw is not None and not raw.empty:
                return normalize_ohlcv_frame(raw, sym)
        except Exception:
            pass

        payload = self._fetch_chart_v8_json(sym, start=start, end=end, period=period)
        timestamps = payload.get("timestamp") or []
        quote = ((payload.get("indicators") or {}).get("quote") or [{}])[0]
        adj_list = ((payload.get("indicators") or {}).get("adjclose") or [{}])[0].get("adjclose")
        if not timestamps:
            raise ValueError(f"No OHLCV bars returned by Yahoo chart API for {sym}")

        dates = pd.to_datetime(timestamps, unit="s", utc=True).tz_convert(NY_TZ).tz_localize(None)
        raw_df = pd.DataFrame(
            {
                "date": dates,
                "open": quote.get("open"),
                "high": quote.get("high"),
                "low": quote.get("low"),
                "close": quote.get("close"),
                "adj_close": adj_list if adj_list is not None else quote.get("close"),
                "volume": quote.get("volume"),
            }
        )
        return normalize_ohlcv_frame(raw_df, sym)

    def fetch_quote(self, symbol: str, allow_index: bool = False) -> dict[str, Any]:
        """Fetch latest quote snapshot from Yahoo Finance."""
        sym = validate_us_ticker(symbol, allow_index=allow_index)
        try:
            chart = self._fetch_chart_v8_json(sym, period="5d")
            meta = chart.get("meta") or {}
            closes = [
                float(c)
                for c in (((chart.get("indicators") or {}).get("quote") or [{}])[0].get("close") or [])
                if c is not None
            ]
            volumes = [
                float(v)
                for v in (((chart.get("indicators") or {}).get("quote") or [{}])[0].get("volume") or [])
                if v is not None
            ]
            price = meta.get("regularMarketPrice") or (closes[-1] if closes else None)
            prev_close = (
                meta.get("regularMarketPreviousClose")
                or (closes[-2] if len(closes) >= 2 else None)
                or meta.get("previousClose")
                or meta.get("chartPreviousClose")
                or price
            )
            change = (float(price) - float(prev_close)) if price is not None and prev_close is not None else None
            change_pct = (
                (change / float(prev_close)) * 100.0
                if change is not None and prev_close not in (None, 0)
                else None
            )
            mkt_time = meta.get("regularMarketTime")
            as_of = (
                datetime.fromtimestamp(int(mkt_time), tz=NY_TZ).date().isoformat()
                if mkt_time
                else datetime.now(NY_TZ).date().isoformat()
            )
            return {
                "symbol": sym,
                "price": round(float(price), 4) if price is not None else None,
                "previous_close": round(float(prev_close), 4) if prev_close is not None else None,
                "change": round(float(change), 4) if change is not None else None,
                "change_pct": round(float(change_pct), 4) if change_pct is not None else None,
                "volume": int(meta.get("regularMarketVolume") or (volumes[-1] if volumes else 0)),
                "currency": str(meta.get("currency") or "USD"),
                "exchange": meta.get("exchangeName"),
                "name": meta.get("shortName") or meta.get("longName") or sym,
                "provider": "yahoo_finance",
                "as_of_date": as_of,
                "label": "market_data",
            }
        except Exception:
            ticker = yf.Ticker(sym)
            hist = ticker.history(period="5d", interval="1d", auto_adjust=False)
            norm = normalize_ohlcv_frame(hist, sym)
            if norm.empty:
                raise ValueError(f"Unable to fetch quote for {sym}")
            last_row = norm.iloc[-1]
            prev_close = float(norm.iloc[-2]["close"]) if len(norm) >= 2 else float(last_row["close"])
            price = float(last_row["close"])
            change = price - prev_close
            change_pct = (change / prev_close) * 100.0 if prev_close else 0.0
            return {
                "symbol": sym,
                "price": round(price, 4),
                "previous_close": round(prev_close, 4),
                "change": round(change, 4),
                "change_pct": round(change_pct, 4),
                "volume": int(last_row["volume"]),
                "currency": "USD",
                "exchange": None,
                "name": sym,
                "provider": "yahoo_finance",
                "as_of_date": pd.Timestamp(last_row["date"]).strftime("%Y-%m-%d"),
                "label": "market_data",
            }

    def fetch_fundamentals(self, symbol: str) -> dict[str, Any]:
        """Fetch basic fundamentals and financial statements from Yahoo Finance."""
        sym = validate_us_ticker(symbol, allow_index=False)
        ticker = yf.Ticker(sym)
        info: dict[str, Any] = {}
        try:
            raw_info = ticker.info
            if isinstance(raw_info, dict):
                info = raw_info
        except Exception:
            info = {}

        def _f(key: str) -> float | None:
            val = info.get(key)
            if val is None:
                return None
            try:
                f = float(val)
                return None if np.isnan(f) or np.isinf(f) else f
            except (TypeError, ValueError):
                return None

        raw_qtype = str(info.get("quoteType") or ("ETF" if info.get("fundFamily") else "EQUITY")).upper()
        net_exp_pct = _f("netExpenseRatio")
        if net_exp_pct is None:
            annual_exp_ratio = _f("annualReportExpenseRatio")
            if annual_exp_ratio is not None:
                net_exp_pct = round(annual_exp_ratio * 100.0, 6)
        div_yield_pct = _f("dividendYield")
        if div_yield_pct is None:
            trailing_div_ratio = _f("trailingAnnualDividendYield")
            if trailing_div_ratio is not None:
                div_yield_pct = round(trailing_div_ratio * 100.0, 6)
        return {
            "symbol": sym,
            "quote_type": raw_qtype,
            "name": info.get("shortName") or info.get("longName") or sym,
            "long_name": info.get("longName") or info.get("shortName") or sym,
            "sector": info.get("sector") or info.get("category") or "Unknown",
            "industry": info.get("industry") or ("ETF" if raw_qtype == "ETF" else "Unknown"),
            "category": info.get("category"),
            "fund_family": info.get("fundFamily"),
            "currency": info.get("currency") or "USD",
            "market_cap": _f("marketCap") or _f("totalAssets"),
            "total_assets": _f("totalAssets"),
            "nav_price": _f("navPrice"),
            "net_expense_ratio": net_exp_pct,
            "beta_3y": _f("beta3Year"),
            "three_year_avg_return": _f("threeYearAverageReturn"),
            "five_year_avg_return": _f("fiveYearAverageReturn"),
            "ytd_return": _f("ytdReturn"),
            "trailing_annual_dividend_yield": _f("trailingAnnualDividendYield"),
            "pe_ratio": _f("trailingPE"),
            "forward_pe": _f("forwardPE"),
            "pb_ratio": _f("priceToBook"),
            "ps_ratio": _f("priceToSalesTrailing12Months"),
            "ev_ebitda": _f("enterpriseToEbitda"),
            "peg_ratio": _f("pegRatio"),
            "roe": _f("returnOnEquity"),
            "profit_margin": _f("profitMargins"),
            "debt_to_equity": _f("debtToEquity"),
            "beta": _f("beta"),
            "dividend_yield": div_yield_pct,
            "free_cash_flow": _f("freeCashflow"),
            "operating_cash_flow": _f("operatingCashflow"),
            "total_debt": _f("totalDebt"),
            "total_cash": _f("totalCash"),
            "revenue": _f("totalRevenue"),
            "shares_outstanding": _f("sharesOutstanding"),
            "current_price": _f("currentPrice") or _f("regularMarketPrice"),
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }

    @staticmethod
    def _positive_finite_float(val: Any) -> float | None:
        if val is None or isinstance(val, bool):
            return None
        try:
            f = float(val)
        except (TypeError, ValueError):
            return None
        if np.isnan(f) or np.isinf(f) or f <= 0.0:
            return None
        return f

    def fetch_market_cap(self, symbol: str) -> float | None:
        """Fetch positive finite market cap (with ETF totalAssets fallback) from Yahoo Finance."""
        sym = validate_us_ticker(symbol, allow_index=False)
        try:
            ticker = yf.Ticker(sym)
        except Exception:
            return None

        try:
            fi = ticker.fast_info
            raw_fi: Any = None
            if fi is not None:
                if hasattr(fi, "get"):
                    try:
                        raw_fi = fi.get("market_cap")
                    except Exception:
                        raw_fi = None
                if raw_fi is None and hasattr(fi, "market_cap"):
                    try:
                        raw_fi = getattr(fi, "market_cap")
                    except Exception:
                        raw_fi = None
            mc = self._positive_finite_float(raw_fi)
            if mc is not None:
                return mc
        except Exception:
            pass

        try:
            raw_info = ticker.info
            if isinstance(raw_info, dict):
                mc = self._positive_finite_float(raw_info.get("marketCap"))
                if mc is not None:
                    return mc
                return self._positive_finite_float(raw_info.get("totalAssets"))
        except Exception:
            pass

        return None

    @staticmethod
    def _clean_json_value(val: Any) -> Any:
        if val is None or isinstance(val, bool):
            return val
        if isinstance(val, (int, str)):
            return None if val == "<NA>" else val
        if isinstance(val, (float, np.floating)):
            f = float(val)
            return None if np.isnan(f) or np.isinf(f) else round(f, 6)
        if isinstance(val, np.integer):
            return int(val)
        if isinstance(val, (pd.Timestamp, datetime, date)):
            return val.strftime("%Y-%m-%d") if hasattr(val, "strftime") else str(val)[:10]
        try:
            if pd.isna(val):
                return None
        except (TypeError, ValueError):
            pass
        try:
            f = float(val)
            return None if np.isnan(f) or np.isinf(f) else round(f, 6)
        except (TypeError, ValueError):
            text = str(val)
            return None if text == "<NA>" else text

    @classmethod
    def _df_kv_to_dict(cls, obj: Any) -> dict[str, Any]:
        if obj is None:
            return {}
        if isinstance(obj, dict):
            return {str(k): cls._clean_json_value(v) for k, v in obj.items()}
        if isinstance(obj, pd.Series):
            return {str(k): cls._clean_json_value(v) for k, v in obj.items()}
        if isinstance(obj, pd.DataFrame) and not obj.empty:
            out: dict[str, Any] = {}
            for idx, row in obj.iterrows():
                if len(obj.columns) == 1:
                    out[str(idx)] = cls._clean_json_value(row.iloc[0])
                else:
                    out[str(idx)] = {str(c): cls._clean_json_value(row[c]) for c in obj.columns}
            return out
        return {}

    @classmethod
    def _df_statement_to_records(cls, df: Any, max_periods: int = 4) -> dict[str, Any]:
        if not isinstance(df, pd.DataFrame) or df.empty:
            return {"periods": [], "rows": {}}
        cols = list(df.columns)[:max_periods]
        period_labels = [
            col.strftime("%Y-%m-%d") if hasattr(col, "strftime") else str(col)[:10]
            for col in cols
        ]
        rows: dict[str, dict[str, Any]] = {}
        for idx_name, row in df.iterrows():
            metric = str(idx_name).strip()
            vals: dict[str, Any] = {}
            has_any = False
            for col, lbl in zip(cols, period_labels):
                cleaned = cls._clean_json_value(row[col])
                vals[lbl] = cleaned
                if cleaned is not None:
                    has_any = True
            if has_any:
                rows[metric] = vals
        return {"periods": period_labels, "rows": rows}

    def fetch_etf_fund_data(self, symbol: str) -> dict[str, Any]:
        """Fetch ETF holdings (Top 10), sector weights, asset classes, and operations via yfinance."""
        sym = validate_us_ticker(symbol, allow_index=False)
        ticker = yf.Ticker(sym)
        funds = getattr(ticker, "funds_data", None)
        if funds is None:
            return {
                "symbol": sym,
                "is_etf": False,
                "top_holdings": [],
                "sector_weightings": {},
                "asset_classes": {},
                "fund_operations": {},
                "fund_overview": {},
                "equity_holdings": {},
                "holdings_scope_note": "No ETF funds_data available from Yahoo Finance.",
                "provider": "yahoo_finance",
                "as_of_date": datetime.now(NY_TZ).date().isoformat(),
                "label": "market_data",
            }

        top_holdings: list[dict[str, Any]] = []
        try:
            raw_th = getattr(funds, "top_holdings", None)
            if isinstance(raw_th, pd.DataFrame) and not raw_th.empty:
                for idx_sym, row in raw_th.iterrows():
                    name_val = row.get("Name") if "Name" in raw_th.columns else (row.iloc[0] if len(row) > 0 else "")
                    pct_raw = (
                        row.get("Holding Percent")
                        if "Holding Percent" in raw_th.columns
                        else (row.iloc[-1] if len(row) > 0 else None)
                    )
                    pct_clean = self._clean_json_value(pct_raw)
                    top_holdings.append(
                        {
                            "symbol": str(idx_sym).strip().upper(),
                            "name": str(name_val or idx_sym).strip(),
                            "holding_percent": pct_clean,
                        }
                    )
        except Exception:
            top_holdings = []

        def _safe_map(attr: str) -> dict[str, Any]:
            try:
                return self._df_kv_to_dict(getattr(funds, attr, None))
            except Exception:
                return {}

        return {
            "symbol": sym,
            "is_etf": bool(top_holdings or _safe_map("sector_weightings") or _safe_map("fund_operations")),
            "top_holdings": top_holdings,
            "sector_weightings": _safe_map("sector_weightings"),
            "asset_classes": _safe_map("asset_classes"),
            "fund_operations": _safe_map("fund_operations"),
            "fund_overview": _safe_map("fund_overview"),
            "equity_holdings": _safe_map("equity_holdings"),
            "holdings_scope_note": "Yahoo Finance provides Top 10 ETF holdings only (full constituent list requires issuer-level feeds).",
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }

    def fetch_dividends_and_splits(self, symbol: str, limit: int = 40) -> dict[str, Any]:
        """Fetch historical dividends and stock splits from Yahoo Finance."""
        sym = validate_us_ticker(symbol, allow_index=False)
        ticker = yf.Ticker(sym)

        div_list: list[dict[str, Any]] = []
        ttm_div = 0.0
        cutoff = datetime.now(NY_TZ).date() - timedelta(days=365)
        try:
            divs = ticker.dividends
            if isinstance(divs, pd.Series) and not divs.empty:
                for dt_idx, val in divs.items():
                    amt = self._clean_json_value(val)
                    if amt is None:
                        continue
                    dt_obj = pd.Timestamp(dt_idx).date()
                    if dt_obj >= cutoff:
                        ttm_div += float(amt)
                    div_list.append({"date": dt_obj.isoformat(), "amount": amt})
                div_list.sort(key=lambda d: d["date"], reverse=True)
        except Exception:
            div_list = []

        split_list: list[dict[str, Any]] = []
        try:
            splits = ticker.splits
            if isinstance(splits, pd.Series) and not splits.empty:
                for dt_idx, val in splits.items():
                    ratio = self._clean_json_value(val)
                    if ratio is None:
                        continue
                    split_list.append({"date": pd.Timestamp(dt_idx).date().isoformat(), "ratio": ratio})
                split_list.sort(key=lambda s: s["date"], reverse=True)
        except Exception:
            split_list = []

        return {
            "symbol": sym,
            "dividends": div_list[:limit],
            "dividend_count": len(div_list),
            "ttm_dividend_per_share": round(ttm_div, 4),
            "splits": split_list[:limit],
            "split_count": len(split_list),
            "provider": "yahoo_finance",
            "as_of_date": div_list[0]["date"] if div_list else datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }

    def fetch_financial_statements(self, symbol: str, max_periods: int = 4) -> dict[str, Any]:
        """Fetch annual and quarterly Income Statement, Balance Sheet, and Cash Flow summaries."""
        sym = validate_us_ticker(symbol, allow_index=False)
        ticker = yf.Ticker(sym)

        def _safe_stmt(attr: str) -> dict[str, Any]:
            try:
                return self._df_statement_to_records(getattr(ticker, attr, None), max_periods=max_periods)
            except Exception:
                return {"periods": [], "rows": {}}

        return {
            "symbol": sym,
            "income_annual": _safe_stmt("income_stmt"),
            "income_quarterly": _safe_stmt("quarterly_income_stmt"),
            "balance_annual": _safe_stmt("balance_sheet"),
            "balance_quarterly": _safe_stmt("quarterly_balance_sheet"),
            "cashflow_annual": _safe_stmt("cashflow"),
            "cashflow_quarterly": _safe_stmt("quarterly_cashflow"),
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }

    def fetch_earnings_and_analysts(self, symbol: str, limit: int = 8) -> dict[str, Any]:
        """Fetch earnings dates/surprises, analyst price targets, recommendations, and major holders."""
        sym = validate_us_ticker(symbol, allow_index=False)
        ticker = yf.Ticker(sym)

        earnings_dates: list[dict[str, Any]] = []
        try:
            ed = ticker.earnings_dates
            if isinstance(ed, pd.DataFrame) and not ed.empty:
                for dt_idx, row in ed.head(limit).iterrows():
                    dt_str = pd.Timestamp(dt_idx).strftime("%Y-%m-%d")
                    earnings_dates.append(
                        {
                            "date": dt_str,
                            "eps_estimate": self._clean_json_value(row.get("EPS Estimate")),
                            "reported_eps": self._clean_json_value(row.get("Reported EPS")),
                            "surprise_pct": self._clean_json_value(row.get("Surprise(%)")),
                        }
                    )
        except Exception:
            earnings_dates = []

        price_targets: dict[str, Any] = {}
        try:
            price_targets = self._df_kv_to_dict(getattr(ticker, "analyst_price_targets", None))
        except Exception:
            price_targets = {}

        recs: list[dict[str, Any]] = []
        try:
            rs = getattr(ticker, "recommendations_summary", None)
            if isinstance(rs, pd.DataFrame) and not rs.empty:
                for _, row in rs.head(4).iterrows():
                    recs.append({str(c): self._clean_json_value(row[c]) for c in rs.columns})
        except Exception:
            recs = []

        major_holders = {}
        try:
            major_holders = self._df_kv_to_dict(getattr(ticker, "major_holders", None))
        except Exception:
            major_holders = {}

        institutional_holders: list[dict[str, Any]] = []
        try:
            ih = getattr(ticker, "institutional_holders", None)
            if isinstance(ih, pd.DataFrame) and not ih.empty:
                for _, row in ih.head(10).iterrows():
                    institutional_holders.append({str(c): self._clean_json_value(row[c]) for c in ih.columns})
        except Exception:
            institutional_holders = []

        return {
            "symbol": sym,
            "earnings_dates": earnings_dates,
            "analyst_price_targets": price_targets,
            "recommendations_summary": recs,
            "major_holders": major_holders,
            "institutional_holders": institutional_holders,
            "provider": "yahoo_finance",
            "as_of_date": datetime.now(NY_TZ).date().isoformat(),
            "label": "market_data",
        }

    def fetch_news(self, symbol: str, limit: int = 15) -> list[dict[str, Any]]:
        """Fetch and normalize Yahoo Finance news headlines for a US stock/ETF or index."""
        sym = validate_us_ticker(symbol, allow_index=True)
        ticker = yf.Ticker(sym)
        try:
            raw_news = ticker.news or []
        except Exception:
            raw_news = []

        items: list[dict[str, Any]] = []
        for entry in raw_news[:limit]:
            if not isinstance(entry, dict):
                continue
            content = entry.get("content") if isinstance(entry.get("content"), dict) else {}
            title = str(content.get("title") or entry.get("title") or "").strip()
            if not title:
                continue

            pub_obj = content.get("provider") if isinstance(content.get("provider"), dict) else {}
            publisher = str(pub_obj.get("displayName") or entry.get("publisher") or "Yahoo Finance").strip()

            url_obj = content.get("canonicalUrl") if isinstance(content.get("canonicalUrl"), dict) else {}
            click_obj = content.get("clickThroughUrl") if isinstance(content.get("clickThroughUrl"), dict) else {}
            link = str(
                url_obj.get("url")
                or click_obj.get("url")
                or entry.get("link")
                or ""
            ).strip()

            pub_date = content.get("pubDate")
            if not pub_date and entry.get("providerPublishTime"):
                try:
                    pub_date = datetime.fromtimestamp(int(entry["providerPublishTime"]), tz=NY_TZ).isoformat()
                except Exception:
                    pub_date = ""
            published_at = str(pub_date or "")
            summary = str(content.get("summary") or content.get("description") or "").strip()

            items.append(
                {
                    "symbol": sym,
                    "title": title,
                    "publisher": publisher,
                    "link": link,
                    "published_at": published_at,
                    "summary": summary,
                    "provider": "yahoo_finance",
                }
            )
        return items
