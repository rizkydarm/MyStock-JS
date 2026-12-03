"""Deterministic technical indicator engine (clean-room, zero look-ahead)."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

INDICATOR_COLUMNS: tuple[str, ...] = (
    "sma_20",
    "sma_50",
    "sma_200",
    "ema_20",
    "rsi_14",
    "macd",
    "macd_signal",
    "macd_hist",
    "bb_upper",
    "bb_middle",
    "bb_lower",
    "atr_14",
    "stoch_k",
    "stoch_d",
    "obv",
    "cci_20",
    "adx_14",
)


def _prepare_ohlcv(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        raise ValueError("OHLCV DataFrame must not be empty")
    out = df.copy()
    lower_map = {str(c).lower(): c for c in out.columns}
    for req in ("high", "low", "close"):
        if req not in lower_map:
            raise ValueError(f"OHLCV DataFrame missing required column: {req!r}")
    rename_map = {}
    for canonical in ("date", "open", "high", "low", "close", "adj_close", "volume", "symbol"):
        if canonical in lower_map and lower_map[canonical] != canonical:
            rename_map[lower_map[canonical]] = canonical
    if rename_map:
        out = out.rename(columns=rename_map)

    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"])
        out = out.sort_values("date", kind="mergesort").reset_index(drop=True)
    for col in ("open", "high", "low", "close", "volume"):
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce").astype(float)
    if "volume" not in out.columns:
        out["volume"] = 0.0
    else:
        out["volume"] = out["volume"].fillna(0.0)
    return out


def _wilder_rsi(close: pd.Series, period: int = 14) -> np.ndarray:
    n = len(close)
    out = np.full(n, np.nan, dtype=float)
    if n <= period:
        return out
    values = close.to_numpy(dtype=float)
    deltas = np.diff(values)
    gains = np.where(deltas > 0.0, deltas, 0.0)
    losses = np.where(deltas < 0.0, -deltas, 0.0)

    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))

    def _to_rsi(g: float, l: float) -> float:
        if l == 0.0:
            return 50.0 if g == 0.0 else 100.0
        rs = g / l
        return 100.0 - (100.0 / (1.0 + rs))

    out[period] = _to_rsi(avg_gain, avg_loss)
    for idx in range(period + 1, n):
        d_idx = idx - 1
        avg_gain = (avg_gain * (period - 1) + gains[d_idx]) / period
        avg_loss = (avg_loss * (period - 1) + losses[d_idx]) / period
        out[idx] = _to_rsi(avg_gain, avg_loss)
    return out


def _true_range(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    n = len(close)
    tr = np.empty(n, dtype=float)
    tr[0] = high[0] - low[0]
    if n > 1:
        prev_c = close[:-1]
        tr[1:] = np.maximum(
            high[1:] - low[1:],
            np.maximum(np.abs(high[1:] - prev_c), np.abs(low[1:] - prev_c)),
        )
    return tr


def _wilder_atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> np.ndarray:
    n = len(close)
    out = np.full(n, np.nan, dtype=float)
    if n < period:
        return out
    tr = _true_range(high, low, close)
    atr = float(np.mean(tr[:period]))
    out[period - 1] = atr
    for idx in range(period, n):
        atr = (atr * (period - 1) + tr[idx]) / period
        out[idx] = atr
    return out


def _wilder_adx(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> np.ndarray:
    n = len(close)
    out = np.full(n, np.nan, dtype=float)
    if n < 2 * period:
        return out

    tr = _true_range(high, low, close)
    plus_dm = np.zeros(n, dtype=float)
    minus_dm = np.zeros(n, dtype=float)
    up_move = np.diff(high)
    down_move = -np.diff(low)
    plus_dm[1:] = np.where((up_move > down_move) & (up_move > 0.0), up_move, 0.0)
    minus_dm[1:] = np.where((down_move > up_move) & (down_move > 0.0), down_move, 0.0)

    tr_smooth = float(np.sum(tr[1 : period + 1]))
    pdm_smooth = float(np.sum(plus_dm[1 : period + 1]))
    ndm_smooth = float(np.sum(minus_dm[1 : period + 1]))

    dx = np.full(n, np.nan, dtype=float)

    def _calc_dx(t_s: float, p_s: float, m_s: float) -> float:
        if t_s <= 0.0:
            return 0.0
        pdi = 100.0 * (p_s / t_s)
        mdi = 100.0 * (m_s / t_s)
        denom = pdi + mdi
        if denom <= 0.0:
            return 0.0
        return 100.0 * abs(pdi - mdi) / denom

    dx[period] = _calc_dx(tr_smooth, pdm_smooth, ndm_smooth)
    for idx in range(period + 1, n):
        tr_smooth = tr_smooth - (tr_smooth / period) + tr[idx]
        pdm_smooth = pdm_smooth - (pdm_smooth / period) + plus_dm[idx]
        ndm_smooth = ndm_smooth - (ndm_smooth / period) + minus_dm[idx]
        dx[idx] = _calc_dx(tr_smooth, pdm_smooth, ndm_smooth)

    first_adx_idx = 2 * period - 1
    if first_adx_idx >= n:
        return out
    adx = float(np.mean(dx[period : first_adx_idx + 1]))
    out[first_adx_idx] = adx
    for idx in range(first_adx_idx + 1, n):
        adx = (adx * (period - 1) + dx[idx]) / period
        out[idx] = adx
    return out


def compute_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute standard deterministic technical indicators strictly causally (no look-ahead)."""
    out = _prepare_ohlcv(df)
    close = out["close"]
    high = out["high"]
    low = out["low"]
    volume = out["volume"]

    out["sma_20"] = close.rolling(20, min_periods=20).mean()
    out["sma_50"] = close.rolling(50, min_periods=50).mean()
    out["sma_200"] = close.rolling(200, min_periods=200).mean()
    out["ema_20"] = close.ewm(span=20, adjust=False, min_periods=20).mean()

    out["rsi_14"] = _wilder_rsi(close, period=14)

    ema_12 = close.ewm(span=12, adjust=False, min_periods=12).mean()
    ema_26 = close.ewm(span=26, adjust=False, min_periods=26).mean()
    out["macd"] = ema_12 - ema_26
    out["macd_signal"] = out["macd"].ewm(span=9, adjust=False, min_periods=9).mean()
    out["macd_hist"] = out["macd"] - out["macd_signal"]

    bb_mid = close.rolling(20, min_periods=20).mean()
    bb_std = close.rolling(20, min_periods=20).std(ddof=0)
    out["bb_middle"] = bb_mid
    out["bb_upper"] = bb_mid + 2.0 * bb_std
    out["bb_lower"] = bb_mid - 2.0 * bb_std

    high_arr = high.to_numpy(dtype=float)
    low_arr = low.to_numpy(dtype=float)
    close_arr = close.to_numpy(dtype=float)
    vol_arr = volume.to_numpy(dtype=float)

    out["atr_14"] = _wilder_atr(high_arr, low_arr, close_arr, period=14)

    low_14 = low.rolling(14, min_periods=14).min()
    high_14 = high.rolling(14, min_periods=14).max()
    denom = high_14 - low_14
    stoch_k = pd.Series(np.nan, index=out.index, dtype=float)
    valid_stoch = denom.notna()
    stoch_k.loc[valid_stoch] = np.where(
        denom.loc[valid_stoch] > 0.0,
        100.0 * (close.loc[valid_stoch] - low_14.loc[valid_stoch]) / denom.loc[valid_stoch],
        50.0,
    )
    out["stoch_k"] = stoch_k
    out["stoch_d"] = stoch_k.rolling(3, min_periods=3).mean()

    obv = np.zeros(len(out), dtype=float)
    if len(out) > 0:
        obv[0] = vol_arr[0]
        for idx in range(1, len(out)):
            if close_arr[idx] > close_arr[idx - 1]:
                obv[idx] = obv[idx - 1] + vol_arr[idx]
            elif close_arr[idx] < close_arr[idx - 1]:
                obv[idx] = obv[idx - 1] - vol_arr[idx]
            else:
                obv[idx] = obv[idx - 1]
    out["obv"] = obv

    tp = (high + low + close) / 3.0
    tp_sma = tp.rolling(20, min_periods=20).mean()
    tp_mad = tp.rolling(20, min_periods=20).apply(
        lambda x: float(np.mean(np.abs(x - np.mean(x)))), raw=True
    )
    cci = pd.Series(np.nan, index=out.index, dtype=float)
    valid_cci = tp_sma.notna() & tp_mad.notna()
    cci.loc[valid_cci] = np.where(
        tp_mad.loc[valid_cci] > 0.0,
        (tp.loc[valid_cci] - tp_sma.loc[valid_cci]) / (0.015 * tp_mad.loc[valid_cci]),
        0.0,
    )
    out["cci_20"] = cci

    out["adx_14"] = _wilder_adx(high_arr, low_arr, close_arr, period=14)
    return out


def _clean_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return None if np.isnan(f) or np.isinf(f) else round(f, 6)


def _last_crossing(
    dates: pd.Series | None,
    series_a: pd.Series,
    series_b: pd.Series | float,
) -> tuple[str | None, str | None]:
    """Return (last_bullish_cross_date, last_bearish_cross_date) where a crosses b."""
    b_series = (
        series_b
        if isinstance(series_b, pd.Series)
        else pd.Series(float(series_b), index=series_a.index)
    )
    diff = series_a - b_series
    prev = diff.shift(1)
    bull_mask = (prev <= 0.0) & (diff > 0.0)
    bear_mask = (prev >= 0.0) & (diff < 0.0)

    def _date_at(mask: pd.Series) -> str | None:
        idxs = mask[mask].index
        if len(idxs) == 0:
            return None
        last_idx = idxs[-1]
        if dates is not None:
            return pd.Timestamp(dates.loc[last_idx]).strftime("%Y-%m-%d")
        return str(last_idx)

    return _date_at(bull_mask), _date_at(bear_mask)


def _signal_label(score: float) -> str:
    if score > 0.5:
        return "strong_buy"
    if score > 0.1:
        return "buy"
    if score >= -0.1:
        return "neutral"
    if score >= -0.5:
        return "sell"
    return "strong_sell"


def compute_technical_summary(
    df: pd.DataFrame,
    source: str = "yahoo_finance",
) -> dict[str, Any]:
    """Compute latest indicator values, crossings, and two-group technical vote in [-1, 1]."""
    ind_df = df if all(col in df.columns for col in INDICATOR_COLUMNS) else compute_indicators(df)
    last_row = ind_df.iloc[-1]
    dates = ind_df["date"] if "date" in ind_df.columns else None

    if dates is not None and pd.notna(last_row["date"]):
        as_of_date = pd.Timestamp(last_row["date"]).strftime("%Y-%m-%d")
    else:
        as_of_date = date.today().isoformat()

    latest: dict[str, float | None] = {"close": _clean_float(last_row["close"])}
    for col in INDICATOR_COLUMNS:
        latest[col] = _clean_float(last_row.get(col))

    golden_date, death_date = _last_crossing(dates, ind_df["sma_50"], ind_df["sma_200"])
    rsi_above_30, rsi_above_70 = _last_crossing(dates, ind_df["rsi_14"], 30.0)
    _, rsi_below_70 = _last_crossing(dates, ind_df["rsi_14"], 70.0)
    rsi_cross_below_30_dummy, rsi_below_30 = _last_crossing(dates, ind_df["rsi_14"], 30.0)
    del rsi_above_70, rsi_cross_below_30_dummy
    macd_bull_sig, macd_bear_sig = _last_crossing(dates, ind_df["macd"], ind_df["macd_signal"])
    macd_bull_zero, macd_bear_zero = _last_crossing(dates, ind_df["macd"], 0.0)

    rsi_val = latest["rsi_14"]
    if rsi_val is None:
        rsi_zone = "unavailable"
    elif rsi_val >= 70.0:
        rsi_zone = "overbought"
    elif rsi_val <= 30.0:
        rsi_zone = "oversold"
    else:
        rsi_zone = "neutral"

    crossings = {
        "golden_cross": golden_date is not None and (death_date is None or golden_date >= death_date),
        "last_golden_cross_date": golden_date,
        "death_cross": death_date is not None and (golden_date is None or death_date > golden_date),
        "last_death_cross_date": death_date,
        "rsi_zone": rsi_zone,
        "rsi_cross_above_30_date": rsi_above_30,
        "rsi_cross_below_70_date": rsi_below_70,
        "rsi_cross_below_30_date": rsi_below_30,
        "macd_cross_above_signal_date": macd_bull_sig,
        "macd_cross_below_signal_date": macd_bear_sig,
        "macd_cross_above_zero_date": macd_bull_zero,
        "macd_cross_below_zero_date": macd_bear_zero,
    }

    # Two-group vote: Moving Averages vs Oscillators
    close_val = latest["close"]
    ma_votes: list[int] = []
    if close_val is not None:
        for ma_col in ("sma_20", "sma_50", "sma_200", "ema_20"):
            ma_val = latest[ma_col]
            if ma_val is not None:
                if close_val > ma_val:
                    ma_votes.append(1)
                elif close_val < ma_val:
                    ma_votes.append(-1)
                else:
                    ma_votes.append(0)
    ma_vote = float(sum(ma_votes) / len(ma_votes)) if ma_votes else 0.0

    osc_votes: list[int] = []
    if rsi_val is not None:
        if rsi_val < 30.0:
            osc_votes.append(1)
        elif rsi_val > 70.0:
            osc_votes.append(-1)
        else:
            osc_votes.append(0)
    if latest["macd"] is not None and latest["macd_signal"] is not None:
        if latest["macd"] > latest["macd_signal"]:
            osc_votes.append(1)
        elif latest["macd"] < latest["macd_signal"]:
            osc_votes.append(-1)
        else:
            osc_votes.append(0)
    if latest["stoch_k"] is not None:
        if latest["stoch_k"] < 20.0:
            osc_votes.append(1)
        elif latest["stoch_k"] > 80.0:
            osc_votes.append(-1)
        else:
            osc_votes.append(0)
    if latest["cci_20"] is not None:
        if latest["cci_20"] < -100.0:
            osc_votes.append(1)
        elif latest["cci_20"] > 100.0:
            osc_votes.append(-1)
        else:
            osc_votes.append(0)
    oscillator_vote = float(sum(osc_votes) / len(osc_votes)) if osc_votes else 0.0

    combined_score = 0.5 * (ma_vote + oscillator_vote)
    signal = _signal_label(combined_score)

    symbol_val = None
    if "symbol" in ind_df.columns and pd.notna(last_row["symbol"]):
        symbol_val = str(last_row["symbol"])

    return {
        "symbol": symbol_val,
        "latest": latest,
        "crossings": crossings,
        "ma_vote": round(ma_vote, 4),
        "oscillator_vote": round(oscillator_vote, 4),
        "combined_score": round(combined_score, 4),
        "signal": signal,
        "observations": int(len(ind_df)),
        "source": source,
        "as_of_date": as_of_date,
        "label": "computed",
    }
