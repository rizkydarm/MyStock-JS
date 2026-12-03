"""Causal ML feature engineering (expanding-window standardization) and IC/BH-FDR feature selection."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats


def _expanding_zscore(series: pd.Series, min_periods: int = 21) -> pd.Series:
    """Strictly causal expanding-window standardization (uses only observations <= t)."""
    mean = series.expanding(min_periods=min_periods).mean()
    std = series.expanding(min_periods=min_periods).std(ddof=1).replace(0.0, np.nan)
    z = (series - mean) / std
    return z.clip(-5.0, 5.0)


def _compute_symbol_features(df: pd.DataFrame, symbol: str, min_history: int = 63) -> pd.DataFrame:
    """Compute 5 causal price-feature families for one US equity/ETF."""
    frame = df.copy()
    if "date" in frame.columns:
        frame["date"] = pd.to_datetime(frame["date"]).dt.tz_localize(None)
    else:
        frame["date"] = pd.to_datetime(frame.index).tz_localize(None)
    frame = frame.sort_values("date").drop_duplicates(subset=["date"]).reset_index(drop=True)

    close = pd.to_numeric(frame["adj_close"] if "adj_close" in frame.columns else frame["close"], errors="coerce")
    open_px = pd.to_numeric(frame["open"] if "open" in frame.columns else close, errors="coerce")
    high = pd.to_numeric(frame["high"] if "high" in frame.columns else close, errors="coerce")
    low = pd.to_numeric(frame["low"] if "low" in frame.columns else close, errors="coerce")
    volume = pd.to_numeric(frame["volume"] if "volume" in frame.columns else pd.Series(1.0, index=frame.index), errors="coerce").clip(lower=1.0)

    ret_1d = close.pct_change(1)

    # 1. Momentum
    raw = pd.DataFrame(index=frame.index)
    raw["mom_5d"] = close / close.shift(5) - 1.0
    raw["mom_21d"] = close / close.shift(21) - 1.0
    raw["mom_63d"] = close / close.shift(63) - 1.0
    raw["mom_21d_skip1"] = close.shift(1) / close.shift(21) - 1.0

    # 2. Reversal
    raw["rev_1d"] = -ret_1d
    raw["rev_5d"] = -(close / close.shift(5) - 1.0)
    delta = close.diff()
    gain = delta.clip(lower=0.0).ewm(alpha=1.0 / 14.0, adjust=False).mean()
    loss = (-delta.clip(upper=0.0)).ewm(alpha=1.0 / 14.0, adjust=False).mean().replace(0.0, np.nan)
    rsi_14 = 100.0 - (100.0 / (1.0 + gain / loss))
    raw["rsi_14_centered"] = (rsi_14 - 50.0) / 50.0

    # 3. Volatility
    vol_21 = ret_1d.rolling(21).std() * np.sqrt(252.0)
    vol_63 = ret_1d.rolling(63).std() * np.sqrt(252.0)
    raw["vol_21d"] = vol_21
    raw["vol_63d"] = vol_63
    raw["vol_ratio_21_63"] = vol_21 / vol_63.replace(0.0, np.nan)
    hl_log_sq = (np.log((high / low.replace(0.0, np.nan)).clip(lower=1e-6))) ** 2
    raw["parkinson_vol_21d"] = np.sqrt((hl_log_sq.rolling(21).mean() / (4.0 * np.log(2.0))) * 252.0)

    # 4. Liquidity
    dollar_vol = close * volume
    raw["rel_volume_20d"] = volume / volume.rolling(20).mean().replace(0.0, np.nan)
    raw["dollar_vol_log"] = np.log1p(dollar_vol)
    raw["amihud_20d"] = (ret_1d.abs() / dollar_vol.replace(0.0, np.nan) * 1e6).rolling(20).mean()

    # 5. Microstructure
    prev_close = close.shift(1).replace(0.0, np.nan)
    raw["overnight_ret"] = open_px / prev_close - 1.0
    raw["intraday_ret"] = close / open_px.replace(0.0, np.nan) - 1.0
    hl_range = (high - low).replace(0.0, np.nan)
    raw["close_location"] = (close - low) / hl_range

    # Strictly causal expanding-window standardization (zero lookahead)
    min_p = max(10, min(min_history, len(frame) // 3 if len(frame) >= 30 else 10))
    scaled = pd.DataFrame({"date": frame["date"], "symbol": symbol})
    for col in raw.columns:
        scaled[col] = _expanding_zscore(raw[col], min_periods=min_p)

    return scaled


def build_feature_matrix(
    ohlcv_by_symbol: dict[str, pd.DataFrame],
    min_history: int = 63,
) -> pd.DataFrame:
    """Build a causal multi-symbol feature matrix across 5 price-feature families."""
    frames: list[pd.DataFrame] = []
    for sym, df in sorted(ohlcv_by_symbol.items()):
        if df is None or df.empty:
            continue
        frames.append(_compute_symbol_features(df, symbol=sym, min_history=min_history))
    if not frames:
        return pd.DataFrame()
    combined = pd.concat(frames, ignore_index=True)
    combined = combined.sort_values(["date", "symbol"]).reset_index(drop=True)
    return combined


def select_features_ic_fdr(
    feature_df: pd.DataFrame,
    target_series: pd.Series,
    feature_cols: list[str] | None = None,
    corr_threshold: float = 0.9,
    fdr_alpha: float = 0.05,
) -> dict[str, Any]:
    """Select robust features via Spearman IC, greedy |corr| > 0.9 filter, and Benjamini-Hochberg FDR."""
    if feature_cols is None:
        excluded = {"date", "symbol", "target", "label", "y_return"}
        feature_cols = [
            c for c in feature_df.columns
            if c not in excluded and pd.api.types.is_numeric_dtype(feature_df[c])
        ]
    if not feature_cols:
        return {"selected_features": [], "dropped_correlated": [], "ic_table": [], "fdr_alpha": fdr_alpha}

    y = pd.to_numeric(target_series, errors="coerce")
    ic_records: list[dict[str, Any]] = []
    for col in feature_cols:
        x = pd.to_numeric(feature_df[col], errors="coerce")
        valid = x.notna() & y.notna()
        n_obs = int(valid.sum())
        if n_obs < 10 or x[valid].nunique() < 2 or y[valid].nunique() < 2:
            ic_records.append({"feature": col, "ic": 0.0, "abs_ic": 0.0, "p_value": 1.0, "n_obs": n_obs})
            continue
        rho, pval = stats.spearmanr(x[valid], y[valid])
        rho_val = 0.0 if not np.isfinite(rho) else float(rho)
        p_val = 1.0 if not np.isfinite(pval) else float(pval)
        ic_records.append(
            {
                "feature": col,
                "ic": rho_val,
                "abs_ic": abs(rho_val),
                "p_value": p_val,
                "n_obs": n_obs,
            }
        )

    ic_records.sort(key=lambda r: r["abs_ic"], reverse=True)

    # Greedy correlation pruning: keep higher |IC| representative from |corr| > corr_threshold pairs
    corr_mat = feature_df[feature_cols].corr(method="spearman").abs().fillna(0.0)
    kept_candidates: list[dict[str, Any]] = []
    dropped_correlated: list[str] = []
    for rec in ic_records:
        feat = rec["feature"]
        is_redundant = any(
            float(corr_mat.loc[feat, prev["feature"]]) > corr_threshold
            for prev in kept_candidates
        )
        if is_redundant:
            dropped_correlated.append(feat)
        else:
            kept_candidates.append(rec)

    # Benjamini-Hochberg FDR across uncorrelated candidates
    m = len(kept_candidates)
    if m == 0:
        return {
            "selected_features": [],
            "dropped_correlated": dropped_correlated,
            "ic_table": ic_records,
            "fdr_alpha": fdr_alpha,
        }

    by_p = sorted(kept_candidates, key=lambda r: r["p_value"])
    max_k = -1
    for k_idx, rec in enumerate(by_p, start=1):
        bh_thresh = (k_idx / m) * fdr_alpha
        rec["bh_threshold"] = float(bh_thresh)
        if rec["p_value"] <= bh_thresh:
            max_k = k_idx

    selected = [by_p[i]["feature"] for i in range(max_k)] if max_k > 0 else []
    for i, rec in enumerate(by_p, start=1):
        rec["fdr_rejected"] = bool(i <= max_k) if max_k > 0 else False

    return {
        "selected_features": selected,
        "dropped_correlated": dropped_correlated,
        "ic_table": by_p,
        "fdr_alpha": float(fdr_alpha),
        "corr_threshold": float(corr_threshold),
    }
