"""Market regime and Mahalanobis turbulence risk indicators (clean-room)."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from agent.data_service.data_hub import DataHub


def compute_turbulence(returns_df: pd.DataFrame, window: int = 252) -> pd.Series:
    """Compute rolling causal Mahalanobis turbulence index without look-ahead bias.

    For each date t >= window, uses strictly past returns [t - window, t - 1] to estimate
    mean and pseudo-inverse covariance, then computes (r_t - mu)' pinv(Sigma) (r_t - mu).
    Warm-up rows (< window) are set to 0.0.
    """
    if not isinstance(returns_df, pd.DataFrame) or returns_df.empty:
        raise ValueError("returns_df must be a non-empty DataFrame")
    if window < 2:
        raise ValueError("window must be >= 2")

    clean = returns_df.dropna(how="any")
    n_obs = len(clean)
    turbulence = np.zeros(n_obs, dtype=float)
    arr = clean.to_numpy(dtype=float)

    for idx in range(window, n_obs):
        hist = arr[idx - window : idx]
        mu = np.mean(hist, axis=0)
        cov = np.cov(hist, rowvar=False)
        if cov.ndim == 0:
            cov_mat = np.array([[float(cov)]], dtype=float)
        else:
            cov_mat = cov
        inv_cov = np.linalg.pinv(cov_mat)
        diff = arr[idx] - mu
        val = float(diff @ inv_cov @ diff.T)
        turbulence[idx] = max(0.0, val)

    return pd.Series(turbulence, index=clean.index, name="turbulence")


def assess_market_regime(
    data_hub: DataHub,
    symbols: list[str] | None = None,
    turbulence_window: int = 252,
) -> dict[str, Any]:
    """Assess current US market regime using VIX (or VIXY fallback), SPY trend, and turbulence."""
    vol_symbol_used = "^VIX"
    vol_metric_name = "vix"
    vol_df: pd.DataFrame | None = None
    vol_meta: dict[str, Any] = {}

    try:
        vol_df, vol_meta = data_hub.get_ohlcv("^VIX", period="2y", allow_index=True)
    except Exception:
        vol_df = None

    if vol_df is None or vol_df.empty:
        vol_symbol_used = "VIXY"
        vol_metric_name = "vixy"
        try:
            vol_df, vol_meta = data_hub.get_ohlcv("VIXY", period="2y", allow_index=False)
        except Exception:
            vol_df = pd.DataFrame()

    vol_latest: float | None = None
    as_of_date = date.today().isoformat()
    if vol_df is not None and not vol_df.empty:
        vol_latest = round(float(vol_df["close"].iloc[-1]), 4)
        as_of_date = pd.Timestamp(vol_df["date"].iloc[-1]).strftime("%Y-%m-%d")

    basket = symbols or ["SPY", "QQQ", "IWM", "TLT", "GLD"]
    closes: dict[str, pd.Series] = {}
    for sym in basket:
        try:
            df_s, _ = data_hub.get_ohlcv(sym, period="2y")
            if not df_s.empty:
                closes[sym] = pd.Series(
                    df_s["close"].to_numpy(dtype=float),
                    index=pd.to_datetime(df_s["date"]),
                )
        except Exception:
            continue

    turbulence_latest: float | None = None
    turbulence_p95: float | None = None
    spy_above_sma200: bool | None = None
    if closes:
        price_panel = pd.DataFrame(closes).dropna(how="any")
        if len(price_panel) > 25:
            ret_panel = price_panel.pct_change().dropna()
            eff_win = min(turbulence_window, max(20, len(ret_panel) // 2))
            if len(ret_panel) > eff_win:
                turb = compute_turbulence(ret_panel, window=eff_win)
                turbulence_latest = round(float(turb.iloc[-1]), 4)
                non_zero = turb[eff_win:]
                if not non_zero.empty:
                    turbulence_p95 = round(float(np.quantile(non_zero, 0.95)), 4)
            as_of_date = price_panel.index[-1].strftime("%Y-%m-%d")
        if "SPY" in price_panel.columns and len(price_panel["SPY"]) >= 200:
            spy_ser = price_panel["SPY"]
            spy_above_sma200 = bool(spy_ser.iloc[-1] > spy_ser.rolling(200).mean().iloc[-1])

    # Classify regime explicitly using VIX thresholds (or VIXY percentile when fallback is used)
    if vol_metric_name == "vix" and vol_latest is not None:
        if vol_latest >= 30.0:
            regime = "crisis"
        elif vol_latest >= 20.0:
            regime = "elevated"
        elif vol_latest >= 14.0:
            regime = "normal"
        else:
            regime = "calm"
    elif vol_metric_name == "vixy" and vol_latest is not None and vol_df is not None and not vol_df.empty:
        q80 = float(vol_df["close"].quantile(0.80))
        q95 = float(vol_df["close"].quantile(0.95))
        if vol_latest >= q95:
            regime = "crisis"
        elif vol_latest >= q80:
            regime = "elevated"
        else:
            regime = "normal"
    else:
        regime = "unknown"

    if (
        turbulence_latest is not None
        and turbulence_p95 is not None
        and turbulence_latest > turbulence_p95
        and regime in ("calm", "normal")
    ):
        regime = "elevated"

    yield_curve: dict[str, Any] | None = None
    try:
        yc = data_hub.get_treasury_yield_curve()
        if isinstance(yc, dict) and yc.get("yields"):
            yield_curve = yc
    except Exception:
        yield_curve = None

    result: dict[str, Any] = {
        "regime": regime,
        "volatility_indicator_name": vol_metric_name,
        "volatility_symbol": vol_symbol_used,
        vol_metric_name: vol_latest,
        "turbulence": turbulence_latest,
        "turbulence_p95": turbulence_p95,
        "spy_above_sma200": spy_above_sma200,
        "yield_curve": yield_curve,
        "source": vol_meta.get("source", "yahoo_finance"),
        "as_of_date": as_of_date,
        "label": "computed",
    }
    return result
