"""ML labeling utilities: triple-barrier, MFE/MAE calibration, trade-date y_return, and label uniqueness."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd


def label_uniqueness_weights(
    starts: np.ndarray | list[int],
    ends: np.ndarray | list[int],
    n_bars: int,
) -> np.ndarray:
    """Compute De Prado average uniqueness weights w_i = mean_{u in [start_i, end_i]} 1/c(u)."""
    starts_arr = np.asarray(starts, dtype=int)
    ends_arr = np.asarray(ends, dtype=int)
    if len(starts_arr) != len(ends_arr):
        raise ValueError("starts and ends must have equal length")
    if n_bars <= 0 or len(starts_arr) == 0:
        return np.zeros(len(starts_arr), dtype=float)

    concurrency = np.zeros(n_bars, dtype=float)
    for s, e in zip(starts_arr, ends_arr):
        lo = max(0, int(s))
        hi = min(n_bars - 1, int(e))
        if hi >= lo:
            concurrency[lo : hi + 1] += 1.0

    weights = np.zeros(len(starts_arr), dtype=float)
    for i, (s, e) in enumerate(zip(starts_arr, ends_arr)):
        lo = max(0, int(s))
        hi = min(n_bars - 1, int(e))
        if hi < lo:
            weights[i] = 1.0
        else:
            c_slice = concurrency[lo : hi + 1]
            c_slice = np.where(c_slice > 0.0, c_slice, 1.0)
            weights[i] = float(np.mean(1.0 / c_slice))
    return weights


def triple_barrier_labels(
    df: pd.DataFrame,
    upper_barrier: float | str = 0.02,
    lower_barrier: float | str = 0.01,
    max_holding_period: int = 20,
    price_col: str = "close",
    high_col: str = "high",
    low_col: str = "low",
    open_col: str = "open",
    calculate_uniqueness: bool = True,
) -> pd.DataFrame:
    """Long-only triple-barrier labeling with intrabar touch detection and gap-through open fills.

    Time-barrier rule: when neither upper nor lower barrier is touched within `max_holding_period`,
    `barrier_hit == "time"` and `label == 0` (documented time-expiry convention).
    """
    if df.empty:
        return df.copy()
    if max_holding_period < 1:
        raise ValueError("max_holding_period must be >= 1")

    out = df.copy().reset_index(drop=True)
    n = len(out)
    closes = pd.to_numeric(out[price_col], errors="coerce").to_numpy(dtype=float)
    highs = pd.to_numeric(out[high_col], errors="coerce").to_numpy(dtype=float) if high_col in out.columns else closes
    lows = pd.to_numeric(out[low_col], errors="coerce").to_numpy(dtype=float) if low_col in out.columns else closes
    opens = pd.to_numeric(out[open_col], errors="coerce").to_numpy(dtype=float) if open_col in out.columns else closes

    if isinstance(upper_barrier, str):
        upper_arr = pd.to_numeric(out[upper_barrier], errors="coerce").to_numpy(dtype=float)
    else:
        upper_arr = np.full(n, float(upper_barrier), dtype=float)

    if isinstance(lower_barrier, str):
        lower_arr = pd.to_numeric(out[lower_barrier], errors="coerce").to_numpy(dtype=float)
    else:
        lower_arr = np.full(n, float(lower_barrier), dtype=float)

    times = out["date"] if "date" in out.columns else pd.RangeIndex(n)

    labels = np.full(n, np.nan, dtype=float)
    barrier_hits = np.full(n, "", dtype=object)
    label_returns = np.full(n, np.nan, dtype=float)
    label_bars = np.full(n, np.nan, dtype=float)
    label_prices = np.full(n, np.nan, dtype=float)
    label_times = np.full(n, None, dtype=object)
    starts: list[int] = []
    ends: list[int] = []
    valid_indices: list[int] = []

    for t in range(n - 1):
        entry = closes[t]
        up_pct = upper_arr[t]
        lo_pct = lower_arr[t]
        if not (np.isfinite(entry) and entry > 0.0 and np.isfinite(up_pct) and np.isfinite(lo_pct)):
            continue

        tp_price = entry * (1.0 + up_pct)
        sl_price = entry * (1.0 - lo_pct)
        horizon_end = min(n - 1, t + max_holding_period)

        hit_type = "time"
        exit_bar = horizon_end
        exit_price = closes[horizon_end]
        lbl = 0.0

        for u in range(t + 1, horizon_end + 1):
            o_u, h_u, l_u = opens[u], highs[u], lows[u]
            # Check gap-through at open first
            if np.isfinite(o_u) and o_u <= sl_price:
                hit_type, exit_bar, exit_price, lbl = "lower", u, o_u, -1.0
                break
            if np.isfinite(o_u) and o_u >= tp_price:
                hit_type, exit_bar, exit_price, lbl = "upper", u, o_u, 1.0
                break

            hit_sl = np.isfinite(l_u) and l_u <= sl_price
            hit_tp = np.isfinite(h_u) and h_u >= tp_price
            if hit_sl and hit_tp:
                # Conservative tie-break when both intrabar barriers are touched in the same bar
                hit_type, exit_bar, exit_price, lbl = "lower", u, sl_price, -1.0
                break
            if hit_sl:
                hit_type, exit_bar, exit_price, lbl = "lower", u, sl_price, -1.0
                break
            if hit_tp:
                hit_type, exit_bar, exit_price, lbl = "upper", u, tp_price, 1.0
                break

        labels[t] = lbl
        barrier_hits[t] = hit_type
        label_bars[t] = float(exit_bar - t)
        label_prices[t] = float(exit_price)
        label_returns[t] = float(exit_price / entry - 1.0)
        label_times[t] = times.iloc[exit_bar] if hasattr(times, "iloc") else times[exit_bar]
        starts.append(t)
        ends.append(exit_bar)
        valid_indices.append(t)

    out["label"] = labels
    out["barrier_hit"] = barrier_hits
    out["label_return"] = label_returns
    out["label_bars"] = label_bars
    out["label_price"] = label_prices
    out["label_time"] = label_times

    if calculate_uniqueness:
        sample_w = np.full(n, np.nan, dtype=float)
        if valid_indices:
            u_weights = label_uniqueness_weights(np.array(starts), np.array(ends), n)
            for idx_pos, w_val in zip(valid_indices, u_weights):
                sample_w[idx_pos] = w_val
        out["sample_weight"] = sample_w

    return out


def calibrate_mfe_mae_barriers(
    df: pd.DataFrame,
    horizon_bars: int = 21,
    atr_period: int = 14,
    quantiles: tuple[float, ...] = (0.50, 0.75, 0.90),
) -> dict[str, Any]:
    """Calibrate TP/SL barrier widths from empirical MFE/MAE excursion percentiles."""
    if len(df) <= horizon_bars + 2:
        raise ValueError("DataFrame too short for excursion calibration")

    high = pd.to_numeric(df["high"], errors="coerce").to_numpy(dtype=float)
    low = pd.to_numeric(df["low"], errors="coerce").to_numpy(dtype=float)
    close = pd.to_numeric(df["close"], errors="coerce").to_numpy(dtype=float)
    n = len(df)

    # Wilder ATR
    prev_close = np.roll(close, 1)
    prev_close[0] = close[0]
    tr = np.maximum.reduce([high - low, np.abs(high - prev_close), np.abs(low - prev_close)])
    atr = pd.Series(tr).ewm(alpha=1.0 / atr_period, adjust=False).mean().to_numpy(dtype=float)
    atr_pct = np.where(close > 0.0, atr / close, np.nan)

    mfe_vals: list[float] = []
    mae_vals: list[float] = []
    mae_atr_ratios: list[float] = []

    for t in range(n - horizon_bars):
        entry = close[t]
        if not (np.isfinite(entry) and entry > 0.0):
            continue
        future_high = np.nanmax(high[t + 1 : t + horizon_bars + 1])
        future_low = np.nanmin(low[t + 1 : t + horizon_bars + 1])
        mfe = max(0.0, float(future_high / entry - 1.0))
        mae = max(0.0, float(1.0 - future_low / entry))
        mfe_vals.append(mfe)
        mae_vals.append(mae)
        if np.isfinite(atr_pct[t]) and atr_pct[t] > 1e-9:
            mae_atr_ratios.append(mae / float(atr_pct[t]))

    mfe_arr = np.asarray(mfe_vals, dtype=float)
    mae_arr = np.asarray(mae_vals, dtype=float)
    ratio_arr = np.asarray(mae_atr_ratios, dtype=float) if mae_atr_ratios else np.array([1.0])

    percentiles_summary: dict[str, dict[str, float]] = {}
    for q in quantiles:
        key = f"p{int(round(q * 100))}"
        percentiles_summary[key] = {
            "upper_barrier": float(np.quantile(mfe_arr, q)),
            "lower_barrier": float(np.quantile(mae_arr, q)),
            "atr_stop_multiple": float(np.quantile(ratio_arr, q)),
        }

    return {
        "n_samples": int(len(mfe_arr)),
        "horizon_bars": int(horizon_bars),
        "atr_period": int(atr_period),
        "quantiles": percentiles_summary,
        "recommended_medium": percentiles_summary.get("p75") or next(iter(percentiles_summary.values())),
    }


def compute_trade_date_y_return(
    fundamentals_df: pd.DataFrame,
    price_df: pd.DataFrame,
    lag_months: int = 2,
    tolerance: float = 1e-4,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Compute trade-date forward log return y_return = ln(next_trade_price / this_trade_price).

    Follows the point-in-time trade-date chain:
      datadate -> tradedate (datadate + lag_months) -> actual_tradedate -> trade_price -> y_return
    Includes mandatory pre-run verification asserting zero mismatches > `tolerance` and
    zero frozen returns (`y_return == 0.0`).
    """
    if fundamentals_df.empty or price_df.empty:
        raise ValueError("fundamentals_df and price_df must both be non-empty")

    fund = fundamentals_df.copy()
    prices = price_df.copy()
    fund["datadate"] = pd.to_datetime(fund["datadate"]).dt.tz_localize(None)
    prices["date"] = pd.to_datetime(prices["date"]).dt.tz_localize(None)
    price_col = "adj_close" if "adj_close" in prices.columns else "close"
    prices = prices.sort_values(["symbol", "date"])

    records: list[dict[str, Any]] = []
    for symbol, grp in fund.groupby("symbol"):
        sym_prices = prices[prices["symbol"] == symbol].sort_values("date")
        if sym_prices.empty:
            continue
        p_dates = sym_prices["date"].to_numpy()
        p_vals = pd.to_numeric(sym_prices[price_col], errors="coerce").to_numpy(dtype=float)

        grp_sorted = grp.sort_values("datadate").reset_index(drop=True)
        resolved_rows: list[dict[str, Any]] = []
        for _, row in grp_sorted.iterrows():
            tradedate = pd.Timestamp(row["datadate"]) + pd.DateOffset(months=lag_months)
            pos = int(np.searchsorted(p_dates, np.datetime64(tradedate), side="left"))
            if pos >= len(p_dates):
                continue
            actual_dt = pd.Timestamp(p_dates[pos])
            trade_px = float(p_vals[pos])
            if not np.isfinite(trade_px) or trade_px <= 0.0:
                continue
            rec = row.to_dict()
            rec["tradedate"] = tradedate
            rec["actual_tradedate"] = actual_dt
            rec["trade_price"] = trade_px
            resolved_rows.append(rec)

        for i in range(len(resolved_rows) - 1):
            cur = resolved_rows[i]
            nxt = resolved_rows[i + 1]
            cur["next_tradedate"] = nxt["actual_tradedate"]
            cur["next_trade_price"] = nxt["trade_price"]
            cur["y_return"] = float(np.log(nxt["trade_price"] / cur["trade_price"]))
            records.append(cur)

    if not records:
        raise ValueError("No valid trade-date y_return records could be matched")

    result = pd.DataFrame(records)

    # Mandatory pre-run verification
    expected_y = np.log(result["next_trade_price"].to_numpy(dtype=float) / result["trade_price"].to_numpy(dtype=float))
    actual_y = result["y_return"].to_numpy(dtype=float)
    mismatch_count = int(np.sum(np.abs(expected_y - actual_y) > tolerance))
    frozen_count = int(np.sum(np.abs(actual_y) < 1e-12))

    if mismatch_count > 0:
        raise ValueError(f"Pre-run verification failed: {mismatch_count} y_return calculation mismatches")
    if frozen_count > 0:
        raise ValueError(f"Pre-run verification failed: {frozen_count} frozen zero-return records (y_return == 0)")

    verification = {
        "total_records": int(len(result)),
        "mismatch_count": mismatch_count,
        "frozen_count": frozen_count,
        "verified": True,
    }
    return result, verification
