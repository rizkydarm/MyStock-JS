"""Deterministic return and risk metrics (pure, synchronous, no network)."""

from __future__ import annotations

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

MIN_OBS_VOL = 20
MIN_OBS_VAR = 60
MIN_OBS_BENCHMARK = 60
TRADING_DAYS_PER_YEAR = 252


def _coerce_price_series(data: Any, name: str = "prices") -> pd.Series:
    if isinstance(data, pd.DataFrame):
        lower = {str(c).lower(): c for c in data.columns}
        price_col = lower.get("adj_close") or lower.get("close")
        if price_col is None:
            raise ValueError(f"{name} DataFrame must contain 'close' or 'adj_close'")
        if "date" in lower:
            idx = pd.to_datetime(data[lower["date"]])
            ser = pd.Series(pd.to_numeric(data[price_col], errors="coerce").to_numpy(dtype=float), index=idx)
            ser = ser.sort_index()
        else:
            ser = pd.to_numeric(data[price_col], errors="coerce").astype(float)
    elif isinstance(data, pd.Series):
        ser = pd.to_numeric(data, errors="coerce").astype(float)
        if isinstance(ser.index, pd.DatetimeIndex):
            ser = ser.sort_index()
    elif isinstance(data, dict):
        idx = pd.to_datetime(list(data.keys()))
        vals = [float(v) for v in data.values()]
        ser = pd.Series(vals, index=idx).sort_index()
    elif isinstance(data, (list, tuple, np.ndarray)):
        ser = pd.Series([float(x) for x in data], dtype=float)
    else:
        raise ValueError(f"Unsupported {name} type: {type(data).__name__}")

    ser = ser.dropna()
    if len(ser) < 2:
        raise ValueError(f"{name} requires at least 2 valid observations")
    if (ser <= 0).any():
        raise ValueError(f"{name} must contain strictly positive prices")
    return ser


def _clean_float(val: float | None) -> float | None:
    if val is None:
        return None
    f = float(val)
    return None if np.isnan(f) or np.isinf(f) else round(f, 8)


def _format_index(idx_val: Any) -> str | None:
    if idx_val is None:
        return None
    if isinstance(idx_val, (pd.Timestamp, date)):
        return pd.Timestamp(idx_val).strftime("%Y-%m-%d")
    return str(idx_val)


def _compute_drawdown_stats(prices: pd.Series) -> dict[str, Any]:
    vals = prices.to_numpy(dtype=float)
    running_max = np.maximum.accumulate(vals)
    dd = (vals / running_max) - 1.0
    trough_pos = int(np.argmin(dd))
    max_dd = float(dd[trough_pos])

    peak_pos = int(np.argmax(vals[: trough_pos + 1]))
    peak_price = float(vals[peak_pos])
    recovery_pos: int | None = None
    for idx in range(trough_pos + 1, len(vals)):
        if vals[idx] >= peak_price:
            recovery_pos = idx
            break

    return {
        "max_drawdown": _clean_float(max_dd),
        "max_drawdown_abs": _clean_float(abs(max_dd)),
        "current_drawdown": _clean_float(float(dd[-1])),
        "peak_date": _format_index(prices.index[peak_pos]),
        "trough_date": _format_index(prices.index[trough_pos]),
        "recovery_date": _format_index(prices.index[recovery_pos]) if recovery_pos is not None else None,
        "recovered": recovery_pos is not None,
    }


def _period_return(prices: pd.Series, lookback_bars: int) -> float | None:
    if len(prices) <= lookback_bars:
        return None
    return _clean_float(float(prices.iloc[-1] / prices.iloc[-(lookback_bars + 1)] - 1.0))


def compute_returns_and_risk(
    prices: Any,
    benchmark: Any | None = None,
    risk_free_rate: float = 0.04,
    source: str = "local_compute",
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Compute return, volatility, Sharpe, Sortino, Calmar, drawdown, VaR/CVaR, and relative metrics."""
    price_ser = _coerce_price_series(prices, name="prices")
    returns = price_ser.pct_change().dropna()
    n_ret = len(returns)
    warnings: list[str] = []

    if as_of_date is None:
        if isinstance(price_ser.index, pd.DatetimeIndex):
            as_of_date = price_ser.index[-1].strftime("%Y-%m-%d")
        else:
            as_of_date = date.today().isoformat()

    total_return = float(price_ser.iloc[-1] / price_ser.iloc[0] - 1.0)
    dd_stats = _compute_drawdown_stats(price_ser)

    ann_return: float | None = None
    ann_vol: float | None = None
    sharpe: float | None = None
    sortino: float | None = None
    calmar: float | None = None
    var_95: float | None = None
    cvar_95: float | None = None

    if n_ret >= MIN_OBS_VOL:
        ann_return = float((price_ser.iloc[-1] / price_ser.iloc[0]) ** (TRADING_DAYS_PER_YEAR / n_ret) - 1.0)
        ret_arr = returns.to_numpy(dtype=float)
        daily_vol = float(np.std(ret_arr, ddof=1))
        ann_vol = daily_vol * float(np.sqrt(TRADING_DAYS_PER_YEAR))

        rf_daily = float(risk_free_rate) / TRADING_DAYS_PER_YEAR
        excess = ret_arr - rf_daily
        mean_excess = float(np.mean(excess))

        if daily_vol > 0.0:
            sharpe = (mean_excess / daily_vol) * float(np.sqrt(TRADING_DAYS_PER_YEAR))
        else:
            sharpe = 0.0

        downside = np.minimum(excess, 0.0)
        downside_dev = float(np.sqrt(np.mean(downside**2)))
        if downside_dev > 0.0:
            sortino = (mean_excess / downside_dev) * float(np.sqrt(TRADING_DAYS_PER_YEAR))
        else:
            sortino = None

        max_dd_abs = abs(float(dd_stats["max_drawdown"] or 0.0))
        if max_dd_abs > 0.0:
            calmar = ann_return / max_dd_abs
    else:
        warnings.append(
            f"Only {n_ret} return observations; at least {MIN_OBS_VOL} required for volatility/Sharpe/Sortino/Calmar."
        )

    if n_ret >= MIN_OBS_VAR:
        ret_arr = returns.to_numpy(dtype=float)
        q5 = float(np.quantile(ret_arr, 0.05))
        var_95 = max(0.0, -q5)
        tail = ret_arr[ret_arr <= q5]
        cvar_95 = max(0.0, float(-np.mean(tail))) if len(tail) > 0 else var_95
    else:
        warnings.append(
            f"Only {n_ret} return observations; at least {MIN_OBS_VAR} required for historical 95% VaR/CVaR."
        )

    benchmark_metrics: dict[str, Any] | None = None
    if benchmark is not None:
        bench_ser = _coerce_price_series(benchmark, name="benchmark")
        bench_ret = bench_ser.pct_change().dropna()
        if isinstance(returns.index, pd.DatetimeIndex) and isinstance(bench_ret.index, pd.DatetimeIndex):
            aligned = pd.concat([returns.rename("asset"), bench_ret.rename("bench")], axis=1, join="inner").dropna()
        else:
            min_len = min(len(returns), len(bench_ret))
            aligned = pd.DataFrame(
                {
                    "asset": returns.to_numpy(dtype=float)[-min_len:],
                    "bench": bench_ret.to_numpy(dtype=float)[-min_len:],
                }
            )
        n_shared = len(aligned)
        if n_shared >= MIN_OBS_BENCHMARK:
            ra = aligned["asset"].to_numpy(dtype=float)
            rb = aligned["bench"].to_numpy(dtype=float)
            var_b = float(np.var(rb, ddof=1))
            beta = float(np.cov(ra, rb, ddof=1)[0, 1] / var_b) if var_b > 0.0 else 0.0
            rf_daily = float(risk_free_rate) / TRADING_DAYS_PER_YEAR
            alpha = float((np.mean(ra - rf_daily) - beta * np.mean(rb - rf_daily)) * TRADING_DAYS_PER_YEAR)
            std_a = float(np.std(ra, ddof=1))
            std_b = float(np.std(rb, ddof=1))
            corr = float(np.corrcoef(ra, rb)[0, 1]) if std_a > 0.0 and std_b > 0.0 else 0.0
            r2 = corr**2
            active = ra - rb
            te = float(np.std(active, ddof=1) * np.sqrt(TRADING_DAYS_PER_YEAR))
            ir = float((np.mean(active) * TRADING_DAYS_PER_YEAR) / te) if te > 0.0 else 0.0
            benchmark_metrics = {
                "shared_observations": n_shared,
                "beta": _clean_float(beta),
                "alpha": _clean_float(alpha),
                "correlation": _clean_float(corr),
                "r_squared": _clean_float(r2),
                "tracking_error": _clean_float(te),
                "information_ratio": _clean_float(ir),
            }
        else:
            msg = (
                f"Only {n_shared} shared benchmark returns; at least {MIN_OBS_BENCHMARK} required "
                "for beta/alpha/R2/tracking_error/information_ratio."
            )
            warnings.append(msg)
            benchmark_metrics = {
                "shared_observations": n_shared,
                "beta": None,
                "alpha": None,
                "correlation": None,
                "r_squared": None,
                "tracking_error": None,
                "information_ratio": None,
                "warning": msg,
            }

    return {
        "observations": int(len(price_ser)),
        "return_observations": int(n_ret),
        "risk_free_rate": float(risk_free_rate),
        "total_return": _clean_float(total_return),
        "annualised_return": _clean_float(ann_return),
        "annualised_volatility": _clean_float(ann_vol),
        "sharpe_ratio": _clean_float(sharpe),
        "sortino_ratio": _clean_float(sortino),
        "calmar_ratio": _clean_float(calmar),
        "var_95": _clean_float(var_95),
        "cvar_95": _clean_float(cvar_95),
        "best_day": _clean_float(float(returns.max())),
        "worst_day": _clean_float(float(returns.min())),
        "win_rate": _clean_float(float((returns > 0).mean())),
        "period_returns": {
            "1w": _period_return(price_ser, 5),
            "1m": _period_return(price_ser, 21),
            "3m": _period_return(price_ser, 63),
            "6m": _period_return(price_ser, 126),
            "1y": _period_return(price_ser, 252),
        },
        **dd_stats,
        "benchmark_metrics": benchmark_metrics,
        "warnings": warnings,
        "source": source,
        "as_of_date": as_of_date,
        "label": "computed",
    }
