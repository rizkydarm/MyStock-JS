"""Official FRED US macroeconomic data client (keyless CSV default + optional API key)."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import csv
import io
from datetime import date, datetime, timedelta, timezone
from typing import Any

import httpx

from config.settings import Settings, get_settings

FRED_CSV_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"
FRED_API_URL = "https://api.stlouisfed.org/fred/series/observations"

DEFAULT_FRED_SERIES: dict[str, dict[str, Any]] = {
    "FEDFUNDS": {
        "name": "Effective Federal Funds Rate",
        "unit": "%",
        "compute_yoy": False,
        "periods_per_year": 12,
    },
    "DFF": {
        "name": "Daily Effective Federal Funds Rate",
        "unit": "%",
        "compute_yoy": False,
        "periods_per_year": 252,
    },
    "CPIAUCSL": {
        "name": "CPI All Urban Consumers (Headline)",
        "unit": "index",
        "compute_yoy": True,
        "periods_per_year": 12,
    },
    "CPILFESL": {
        "name": "Core CPI (Ex Food & Energy)",
        "unit": "index",
        "compute_yoy": True,
        "periods_per_year": 12,
    },
    "PCEPI": {
        "name": "PCE Price Index",
        "unit": "index",
        "compute_yoy": True,
        "periods_per_year": 12,
    },
    "UNRATE": {
        "name": "US Unemployment Rate",
        "unit": "%",
        "compute_yoy": False,
        "periods_per_year": 12,
    },
    "PAYEMS": {
        "name": "Total Nonfarm Payrolls",
        "unit": "thousands",
        "compute_yoy": False,
        "periods_per_year": 12,
    },
    "GDP": {
        "name": "Nominal US GDP",
        "unit": "billions_usd",
        "compute_yoy": True,
        "periods_per_year": 4,
    },
    "T10Y2Y": {
        "name": "10Y-2Y Treasury Spread",
        "unit": "%",
        "compute_yoy": False,
        "periods_per_year": 252,
    },
    "T10Y3M": {
        "name": "10Y-3M Treasury Spread",
        "unit": "%",
        "compute_yoy": False,
        "periods_per_year": 252,
    },
}


def parse_fred_observations(
    observations: list[tuple[str, float]],
    series_id: str,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Compute latest value, prior-period change, and optional YoY % from sorted (date, val) pairs."""
    sid = series_id.strip().upper()
    info = meta or DEFAULT_FRED_SERIES.get(sid, {"name": sid, "unit": "", "compute_yoy": False, "periods_per_year": 12})
    if not observations:
        raise ValueError(f"No valid observations parsed for FRED series {sid}")

    clean = sorted(observations, key=lambda pair: pair[0])
    latest_date, latest_val = clean[-1]
    prev_date, prev_val = clean[-2] if len(clean) >= 2 else (None, None)
    change = round(latest_val - prev_val, 6) if prev_val is not None else None

    yoy_pct: float | None = None
    periods = int(info.get("periods_per_year") or 12)
    if info.get("compute_yoy"):
        base_val: float | None = None
        try:
            latest_dt = date.fromisoformat(latest_date[:10])
            try:
                target_dt = latest_dt.replace(year=latest_dt.year - 1)
            except ValueError:
                target_dt = latest_dt - timedelta(days=365)
            candidates: list[tuple[int, float]] = []
            for dt_str, val in clean[:-1]:
                try:
                    dt_obj = date.fromisoformat(dt_str[:10])
                except ValueError:
                    continue
                diff_days = abs((dt_obj - target_dt).days)
                if diff_days <= 15:
                    candidates.append((diff_days, val))
            if candidates:
                candidates.sort(key=lambda item: item[0])
                base_val = candidates[0][1]
        except ValueError:
            if len(clean) > periods:
                base_val = clean[-1 - periods][1]
        if base_val and base_val != 0:
            yoy_pct = round(((latest_val / base_val) - 1.0) * 100.0, 4)

    recent = [{"date": dt, "value": round(val, 6)} for dt, val in clean[-12:]]
    return {
        "series_id": sid,
        "name": info.get("name", sid),
        "unit": info.get("unit", ""),
        "latest_date": latest_date,
        "latest_value": round(latest_val, 6),
        "previous_date": prev_date,
        "previous_value": round(prev_val, 6) if prev_val is not None else None,
        "change": change,
        "yoy_pct": yoy_pct,
        "recent_observations": recent,
        "provider": "fred",
        "label": "macro_data",
    }


def parse_fred_csv(
    csv_text: str,
    series_id: str,
    meta: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Parse public FRED CSV (`DATE,VALUE` or `observation_date,SERIES_ID`) into structured macro stats."""
    reader = csv.reader(io.StringIO(csv_text.strip()))
    rows = list(reader)
    if len(rows) < 2:
        raise ValueError(f"Empty FRED CSV payload for {series_id}")

    observations: list[tuple[str, float]] = []
    for row in rows[1:]:
        if len(row) < 2:
            continue
        dt_str = row[0].strip()
        val_str = row[1].strip()
        if not dt_str or not val_str or val_str == ".":
            continue
        try:
            observations.append((dt_str[:10], float(val_str)))
        except ValueError:
            continue

    return parse_fred_observations(observations, series_id=series_id, meta=meta)


class FredClient:
    """Official FRED US macroeconomic client (public fredgraph CSV + optional FRED API key)."""

    def __init__(self, settings: Settings | None = None, timeout: float = 6.0, lookback_years: int = 5) -> None:
        self.settings = settings or get_settings()
        self.timeout = max(0.5, float(timeout))
        self.lookback_years = max(2, int(lookback_years))

    def _http_timeout(self) -> httpx.Timeout:
        return httpx.Timeout(
            self.timeout,
            connect=min(3.0, self.timeout),
            read=self.timeout,
            write=min(3.0, self.timeout),
            pool=min(2.0, self.timeout),
        )

    @staticmethod
    def _format_error(exc: Exception) -> str:
        msg = str(exc).strip()
        return f"{type(exc).__name__}: {msg}" if msg else type(exc).__name__

    def _fetch_series_api(self, series_id: str, api_key: str) -> dict[str, Any]:
        params = {
            "series_id": series_id,
            "api_key": api_key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": 36,
        }
        headers = {"Accept": "application/json"}
        with httpx.Client(timeout=self._http_timeout(), headers=headers) as client:
            resp = client.get(FRED_API_URL, params=params)
            resp.raise_for_status()
            payload = resp.json()

        observations: list[tuple[str, float]] = []
        for item in payload.get("observations") or []:
            dt = str(item.get("date") or "").strip()[:10]
            raw_val = str(item.get("value") or "").strip()
            if not dt or not raw_val or raw_val == ".":
                continue
            try:
                observations.append((dt, float(raw_val)))
            except ValueError:
                continue
        return parse_fred_observations(observations, series_id=series_id)

    def _fetch_series_csv(self, series_id: str) -> dict[str, Any]:
        # Bound CSV download to recent years (sufficient for YoY & latest observations)
        # and avoid SEC-specific User-Agent strings which fred.stlouisfed.org tarpits.
        cosd = (datetime.now(timezone.utc).date() - timedelta(days=365 * self.lookback_years)).isoformat()
        headers = {"Accept": "text/csv, text/plain, */*"}
        with httpx.Client(timeout=self._http_timeout(), headers=headers) as client:
            resp = client.get(FRED_CSV_URL, params={"id": series_id, "cosd": cosd})
            resp.raise_for_status()
            return parse_fred_csv(resp.text, series_id=series_id)

    def fetch_series(self, series_id: str) -> dict[str, Any]:
        """Fetch a single FRED series using optional API key first, or public CSV directly."""
        sid = series_id.strip().upper()
        api_key = self.settings.fred_api_key.get_secret_value().strip()
        if api_key:
            try:
                return self._fetch_series_api(sid, api_key)
            except Exception:  # noqa: BLE001
                pass
        return self._fetch_series_csv(sid)

    def fetch_macro_snapshot(self, series_ids: list[str] | None = None) -> dict[str, Any]:
        """Fetch key US macro indicators concurrently (Fed Funds, CPI, Core CPI, PCE, Unemployment, Payrolls, GDP, Spreads)."""
        targets = [s.strip().upper() for s in (series_ids or list(DEFAULT_FRED_SERIES.keys())) if str(s).strip()]
        series_results: dict[str, dict[str, Any]] = {}
        error_results: dict[str, str] = {}
        as_of_dates: list[str] = []

        if targets:
            max_workers = min(5, max(1, len(targets)))
            with ThreadPoolExecutor(max_workers=max_workers) as pool:
                future_map = {pool.submit(self.fetch_series, sid): sid for sid in targets}
                for fut in as_completed(future_map):
                    sid = future_map[fut]
                    try:
                        data = fut.result()
                        series_results[sid] = data
                        if data.get("latest_date"):
                            as_of_dates.append(str(data["latest_date"]))
                    except Exception as exc:  # noqa: BLE001
                        error_results[sid] = self._format_error(exc)

        # Preserve deterministic target ordering
        series_map = {sid: series_results[sid] for sid in targets if sid in series_results}
        errors = {sid: error_results[sid] for sid in targets if sid in error_results}

        return {
            "provider": "fred",
            "series": series_map,
            "count": len(series_map),
            "errors": errors,
            "as_of_date": max(as_of_dates) if as_of_dates else datetime.now(timezone.utc).date().isoformat(),
            "label": "macro_data",
        }
