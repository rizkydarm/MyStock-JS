"""US stocks & ETFs screener producing point-in-time snapshots in ArtifactsStore & RegistryRepo."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

from agent.compute.risk import TRADING_DAYS_PER_YEAR
from agent.data_service.data_hub import DataHub
from agent.data_service.validators import validate_us_tickers
from agent.indicators.engine import compute_indicators
from api.schemas.common import DEFAULT_DISCLAIMER
from api.storage.artifacts_store import ArtifactsStore
from api.storage.registry_repo import RegistryRepo
from config.presets import load_universe_config
from config.settings import Settings, get_settings


def _clean_num(val: Any, digits: int = 4) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if np.isnan(f) or np.isinf(f):
        return None
    return round(f, digits)


def _passes_bounds(val: float | None, min_v: Any, max_v: Any) -> bool:
    if min_v is None and max_v is None:
        return True
    if val is None:
        return False
    if min_v is not None and val < float(min_v):
        return False
    if max_v is not None and val > float(max_v):
        return False
    return True


def run_screener(
    criteria: dict[str, Any] | None = None,
    symbols: list[str] | None = None,
    data_hub: DataHub | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Screen US stocks/ETFs on price, momentum, RSI, volatility, PE, ROE, and sector filters."""
    cfg = settings or get_settings()
    cfg.ensure_dirs()
    hub = data_hub or DataHub(settings=cfg)
    crit = dict(criteria or {})

    universe_cfg = load_universe_config()
    universe_meta: dict[str, dict[str, Any]] = {}
    for item in universe_cfg.get("instruments", []):
        sym = str(item.get("symbol", "")).strip().upper()
        if sym:
            universe_meta[sym] = item

    if symbols is not None:
        scan_symbols = validate_us_tickers(symbols, allow_index=False)
    else:
        asset_type = crit.get("asset_type")
        raw_syms = [
            sym
            for sym, meta in universe_meta.items()
            if asset_type is None or meta.get("asset_type") == asset_type
        ]
        scan_symbols = validate_us_tickers(raw_syms, allow_index=False)

    sector_filter_raw = crit.get("sectors") or crit.get("sector")
    allowed_sectors: set[str] | None = None
    if isinstance(sector_filter_raw, str) and sector_filter_raw.strip():
        allowed_sectors = {sector_filter_raw.strip().lower()}
    elif isinstance(sector_filter_raw, (list, tuple, set)):
        cleaned = {str(s).strip().lower() for s in sector_filter_raw if str(s).strip()}
        if cleaned:
            allowed_sectors = cleaned

    rows: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    latest_date: str | None = None

    for sym in scan_symbols:
        u_info = universe_meta.get(sym, {})
        try:
            df, _ = hub.get_ohlcv(sym, period="1y")
            if df is None or df.empty:
                continue
            ind_df = compute_indicators(df)
            last_row = ind_df.iloc[-1]
            close_ser = ind_df["close"].astype(float)
            price = _clean_num(close_ser.iloc[-1], 4)
            mom_20 = (
                _clean_num((close_ser.iloc[-1] / close_ser.iloc[-21] - 1.0) * 100.0, 2)
                if len(close_ser) > 20
                else None
            )
            mom_60 = (
                _clean_num((close_ser.iloc[-1] / close_ser.iloc[-61] - 1.0) * 100.0, 2)
                if len(close_ser) > 60
                else None
            )
            rets = close_ser.pct_change().dropna()
            ann_vol = (
                _clean_num(float(rets.tail(60).std(ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR)), 4)
                if len(rets) >= 20
                else None
            )
            rsi_14 = _clean_num(last_row.get("rsi_14"), 2)
            bar_date = pd.Timestamp(last_row["date"]).strftime("%Y-%m-%d")
            if latest_date is None or bar_date > latest_date:
                latest_date = bar_date

            fund = hub.get_fundamentals_snapshot(sym)
            sector = str(fund.get("sector") or u_info.get("sector") or "Unknown")
            if sector == "Unknown" and u_info.get("sector"):
                sector = str(u_info["sector"])
            name = str(fund.get("name") or u_info.get("name") or sym)
            pe_ratio = _clean_num(fund.get("pe_ratio"), 2)
            roe = _clean_num(fund.get("roe"), 4)

            if allowed_sectors is not None and sector.lower() not in allowed_sectors:
                continue
            if not _passes_bounds(price, crit.get("min_price"), crit.get("max_price")):
                continue
            if not _passes_bounds(
                mom_20, crit.get("min_momentum_20d_pct"), crit.get("max_momentum_20d_pct")
            ):
                continue
            if not _passes_bounds(
                mom_60, crit.get("min_momentum_60d_pct"), crit.get("max_momentum_60d_pct")
            ):
                continue
            if not _passes_bounds(
                rsi_14,
                crit.get("min_rsi", crit.get("min_rsi_14")),
                crit.get("max_rsi", crit.get("max_rsi_14")),
            ):
                continue
            if not _passes_bounds(
                ann_vol,
                crit.get("min_vol", crit.get("min_annualized_vol")),
                crit.get("max_vol", crit.get("max_annualized_vol")),
            ):
                continue
            if not _passes_bounds(
                pe_ratio,
                crit.get("min_pe", crit.get("min_pe_ratio")),
                crit.get("max_pe", crit.get("max_pe_ratio")),
            ):
                continue
            if not _passes_bounds(roe, crit.get("min_roe"), crit.get("max_roe")):
                continue

            rows.append(
                {
                    "symbol": sym,
                    "name": name,
                    "sector": sector,
                    "asset_type": u_info.get("asset_type", "equity"),
                    "price": price,
                    "momentum_20d_pct": mom_20,
                    "momentum_60d_pct": mom_60,
                    "rsi_14": rsi_14,
                    "annualized_vol": ann_vol,
                    "pe_ratio": pe_ratio,
                    "roe": roe,
                    "as_of_date": bar_date,
                }
            )
        except Exception as exc:  # noqa: BLE001
            errors[sym] = str(exc)

    sort_by = str(crit.get("sort_by") or "momentum_20d_pct")
    descending = bool(crit.get("descending", True))
    rows.sort(
        key=lambda r: (
            r.get(sort_by) is not None,
            float(r.get(sort_by)) if isinstance(r.get(sort_by), (int, float)) else float("-inf"),
        ),
        reverse=descending,
    )
    limit = crit.get("limit")
    if limit is not None:
        rows = rows[: max(0, int(limit))]

    run_id = f"screener-{uuid.uuid4().hex[:12]}"
    created_at = datetime.now(timezone.utc).isoformat()
    rel_artifact = f"screener/{run_id}.json"

    payload: dict[str, Any] = {
        "run_id": run_id,
        "created_at": created_at,
        "criteria": crit,
        "total_scanned": len(scan_symbols),
        "matched_count": len(rows),
        "results": rows,
        "errors": errors,
        "artifact_path": rel_artifact,
        "source": "yahoo_finance",
        "as_of_date": latest_date or datetime.now(timezone.utc).date().isoformat(),
        "label": "computed",
        "disclaimer": DEFAULT_DISCLAIMER,
    }

    artifacts = ArtifactsStore(cfg)
    artifacts.write_json(rel_artifact, payload)

    registry = RegistryRepo(cfg)
    registry.register_run(
        run_id=run_id,
        run_type="screener",
        name=f"US Screener ({len(rows)}/{len(scan_symbols)})",
        config={"criteria": crit, "symbols": scan_symbols},
        metrics={"total_scanned": len(scan_symbols), "matched_count": len(rows)},
        artifact_path=rel_artifact,
    )
    return payload
