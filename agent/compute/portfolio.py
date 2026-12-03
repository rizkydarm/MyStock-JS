"""Portfolio analytics (TWR Modified Dietz, XIRR, HHI, VaR/CVaR) and Ledoit-Wolf optimization."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd
from scipy.cluster.hierarchy import leaves_list, linkage
from scipy.optimize import brentq, minimize
from scipy.spatial.distance import squareform
from sklearn.covariance import LedoitWolf

from agent.compute.risk import TRADING_DAYS_PER_YEAR, compute_returns_and_risk


def _parse_date(val: Any) -> pd.Timestamp:
    if isinstance(val, pd.Timestamp):
        return val.normalize()
    if isinstance(val, (date, datetime)):
        return pd.Timestamp(val).normalize()
    return pd.Timestamp(str(val)).normalize()


def _normalize_nav_series(nav_series: Any) -> pd.Series | None:
    if nav_series is None:
        return None
    if isinstance(nav_series, pd.Series):
        ser = pd.to_numeric(nav_series, errors="coerce").dropna()
        if not isinstance(ser.index, pd.DatetimeIndex):
            ser.index = pd.to_datetime(ser.index)
        return ser.sort_index()
    if isinstance(nav_series, dict):
        idx = pd.to_datetime(list(nav_series.keys()))
        vals = [float(v) for v in nav_series.values()]
        return pd.Series(vals, index=idx).sort_index()
    if isinstance(nav_series, list) and nav_series:
        dates: list[pd.Timestamp] = []
        vals: list[float] = []
        for item in nav_series:
            if isinstance(item, dict):
                dates.append(_parse_date(item["date"]))
                vals.append(float(item.get("nav", item.get("value"))))
            elif isinstance(item, (list, tuple)) and len(item) >= 2:
                dates.append(_parse_date(item[0]))
                vals.append(float(item[1]))
        if dates:
            return pd.Series(vals, index=pd.DatetimeIndex(dates)).sort_index()
    return None


def _normalize_cash_flows(cash_flows: Any) -> list[tuple[pd.Timestamp, float]]:
    if not cash_flows:
        return []
    flows: list[tuple[pd.Timestamp, float]] = []
    for item in cash_flows:
        if isinstance(item, dict):
            dt = _parse_date(item["date"])
            amt = float(item["amount"])
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            dt = _parse_date(item[0])
            amt = float(item[1])
        else:
            continue
        flows.append((dt, amt))
    flows.sort(key=lambda x: x[0])
    return flows


def _compute_twr_modified_dietz(
    nav_ser: pd.Series | None,
    flows: list[tuple[pd.Timestamp, float]],
) -> dict[str, Any]:
    if nav_ser is None or len(nav_ser) < 2:
        return {"twr": None, "annualised_twr": None, "subperiod_returns": []}

    sub_returns: list[float] = []
    cum = 1.0
    for idx in range(1, len(nav_ser)):
        d0 = nav_ser.index[idx - 1]
        d1 = nav_ser.index[idx]
        v0 = float(nav_ser.iloc[idx - 1])
        v1 = float(nav_ser.iloc[idx])
        total_days = max(1, (d1 - d0).days)

        period_cf = 0.0
        weighted_cf = 0.0
        for cf_dt, cf_amt in flows:
            if d0 < cf_dt <= d1:
                period_cf += cf_amt
                weight = (d1 - cf_dt).days / total_days
                weighted_cf += weight * cf_amt

        denom = v0 + weighted_cf
        if denom > 0.0:
            r = (v1 - v0 - period_cf) / denom
        elif v0 > 0.0:
            r = (v1 - v0 - period_cf) / v0
        else:
            r = 0.0
        sub_returns.append(r)
        cum *= 1.0 + r

    twr = cum - 1.0
    span_days = max(1, (nav_ser.index[-1] - nav_ser.index[0]).days)
    ann_twr = (cum ** (365.25 / span_days) - 1.0) if cum > 0 and span_days >= 30 else None
    return {
        "twr": round(float(twr), 6),
        "annualised_twr": round(float(ann_twr), 6) if ann_twr is not None else None,
        "subperiod_returns": [round(float(r), 6) for r in sub_returns],
    }


def _compute_xirr(
    flows: list[tuple[pd.Timestamp, float]],
    terminal_date: pd.Timestamp | None = None,
    terminal_value: float | None = None,
) -> float | None:
    """Compute XIRR using investor cash-flow sign convention (negative=deposit, positive=withdrawal/terminal)."""
    all_flows = list(flows)
    if terminal_value is not None and terminal_date is not None and terminal_value > 0:
        # If caller supplied positive contributions (inflows into portfolio), flip sign for IRR if needed
        has_neg = any(amt < 0 for _, amt in all_flows)
        has_pos = any(amt > 0 for _, amt in all_flows)
        if has_pos and not has_neg:
            all_flows = [(dt, -amt) for dt, amt in all_flows]
        all_flows.append((terminal_date, float(terminal_value)))

    if len(all_flows) < 2:
        return None
    amounts = [a for _, a in all_flows]
    if not (any(a > 0 for a in amounts) and any(a < 0 for a in amounts)):
        return None

    t0 = min(dt for dt, _ in all_flows)
    years = np.array([(dt - t0).days / 365.25 for dt, _ in all_flows], dtype=float)
    cf = np.array(amounts, dtype=float)
    if np.all(years == 0.0):
        return None

    def _npv(rate: float) -> float:
        return float(np.sum(cf / ((1.0 + rate) ** years)))

    try:
        sol = brentq(_npv, -0.9999, 100.0, maxiter=200)
        return round(float(sol), 6)
    except (ValueError, RuntimeError):
        return None


def compute_portfolio_analytics(
    holdings_valued: list[dict[str, Any]],
    nav_series: Any = None,
    cash_flows: Any = None,
    returns_df: pd.DataFrame | None = None,
    risk_free_rate: float = 0.04,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Compute TWR, XIRR, allocation by ticker/sector, HHI, effective N, VaR/CVaR, and drawdown."""
    total_value = sum(float(h.get("market_value", 0.0) or 0.0) for h in holdings_valued)
    by_ticker: list[dict[str, Any]] = []
    sector_totals: dict[str, float] = {}
    weights_map: dict[str, float] = {}

    for h in holdings_valued:
        ticker = str(h.get("ticker", h.get("symbol", ""))).upper()
        mv = float(h.get("market_value", 0.0) or 0.0)
        sector = str(h.get("sector") or "Unknown")
        w = (mv / total_value) if total_value > 0.0 else 0.0
        if ticker:
            weights_map[ticker] = weights_map.get(ticker, 0.0) + w
            by_ticker.append(
                {
                    "ticker": ticker,
                    "sector": sector,
                    "market_value": round(mv, 2),
                    "weight": round(w, 6),
                }
            )
        sector_totals[sector] = sector_totals.get(sector, 0.0) + mv

    by_ticker.sort(key=lambda x: x["weight"], reverse=True)
    by_sector = [
        {
            "sector": sec,
            "market_value": round(mv, 2),
            "weight": round((mv / total_value) if total_value > 0.0 else 0.0, 6),
        }
        for sec, mv in sorted(sector_totals.items(), key=lambda kv: kv[1], reverse=True)
    ]

    weights_sorted = sorted((item["weight"] for item in by_ticker), reverse=True)
    hhi = float(sum(w**2 for w in weights_sorted))
    effective_n = (1.0 / hhi) if hhi > 0.0 else 0.0

    nav_ser = _normalize_nav_series(nav_series)
    flows = _normalize_cash_flows(cash_flows)
    twr_info = _compute_twr_modified_dietz(nav_ser, flows)

    term_date = nav_ser.index[-1] if nav_ser is not None and len(nav_ser) > 0 else pd.Timestamp(date.today())
    term_val = float(nav_ser.iloc[-1]) if nav_ser is not None and len(nav_ser) > 0 else total_value
    xirr_val = _compute_xirr(flows, terminal_date=term_date, terminal_value=term_val)

    risk_block: dict[str, Any] | None = None
    if returns_df is not None and not returns_df.empty and weights_map:
        common = [col for col in returns_df.columns if str(col).upper() in weights_map]
        if common:
            sub_ret = returns_df[common].dropna(how="any")
            if len(sub_ret) >= 2:
                w_vec = np.array([weights_map[str(c).upper()] for c in common], dtype=float)
                w_sum = float(np.sum(w_vec))
                if w_sum > 0.0:
                    w_vec = w_vec / w_sum
                    port_ret = sub_ret.to_numpy(dtype=float) @ w_vec
                    synthetic_nav = pd.Series(
                        np.concatenate([[1.0], np.cumprod(1.0 + port_ret)]),
                        index=pd.Index([sub_ret.index[0]] + list(sub_ret.index)),
                    )
                    risk_block = compute_returns_and_risk(
                        synthetic_nav, risk_free_rate=risk_free_rate, as_of_date=as_of_date
                    )

    if risk_block is None and nav_ser is not None and len(nav_ser) >= 2 and (nav_ser > 0).all():
        risk_block = compute_returns_and_risk(
            nav_ser, risk_free_rate=risk_free_rate, as_of_date=as_of_date
        )

    return {
        "total_value": round(total_value, 2),
        "holding_count": len(by_ticker),
        "allocation_by_ticker": by_ticker,
        "allocation_by_sector": by_sector,
        "concentration": {
            "hhi": round(hhi, 6),
            "effective_n": round(effective_n, 4),
            "top_1_weight": round(sum(weights_sorted[:1]), 6),
            "top_3_weight": round(sum(weights_sorted[:3]), 6),
            "top_5_weight": round(sum(weights_sorted[:5]), 6),
        },
        "twr": twr_info["twr"],
        "annualised_twr": twr_info["annualised_twr"],
        "xirr": xirr_val,
        "var_95": risk_block["var_95"] if risk_block else None,
        "cvar_95": risk_block["cvar_95"] if risk_block else None,
        "max_drawdown": risk_block["max_drawdown"] if risk_block else None,
        "sharpe_ratio": risk_block["sharpe_ratio"] if risk_block else None,
        "annualised_volatility": risk_block["annualised_volatility"] if risk_block else None,
        "risk_metrics": risk_block,
        "source": "local_compute",
        "as_of_date": as_of_date or date.today().isoformat(),
        "label": "computed",
    }


def _apply_weight_cap(weights: np.ndarray, max_weight: float) -> np.ndarray:
    """Project positive weights onto the capped simplex {w >= 0, w <= max_weight, sum(w) == 1}."""
    w = np.maximum(weights.astype(float), 0.0)
    if w.sum() <= 0:
        w = np.ones_like(w) / len(w)
    else:
        w = w / w.sum()
    for _ in range(len(w) * 2):
        over = w > max_weight + 1e-12
        if not np.any(over):
            break
        excess = float(np.sum(w[over] - max_weight))
        w[over] = max_weight
        under = w < max_weight - 1e-12
        if not np.any(under):
            break
        under_sum = float(np.sum(w[under]))
        if under_sum > 0:
            w[under] += excess * (w[under] / under_sum)
        else:
            w[under] += excess / float(np.sum(under))
    return w / w.sum()


def _hrp_weights(cov: np.ndarray, max_weight: float) -> np.ndarray:
    n = cov.shape[0]
    std = np.sqrt(np.maximum(np.diag(cov), 1e-12))
    corr = cov / np.outer(std, std)
    corr = np.clip(corr, -1.0, 1.0)
    np.fill_diagonal(corr, 1.0)
    dist = np.sqrt(np.maximum(0.5 * (1.0 - corr), 0.0))
    np.fill_diagonal(dist, 0.0)

    condensed = squareform(dist, checks=False)
    link = linkage(condensed, method="single")
    sort_ix = list(leaves_list(link))

    weights = np.ones(n, dtype=float)
    clusters: list[list[int]] = [sort_ix]
    while clusters:
        next_clusters: list[list[int]] = []
        for cluster in clusters:
            if len(cluster) <= 1:
                continue
            mid = len(cluster) // 2
            left = cluster[:mid]
            right = cluster[mid:]

            def _cluster_var(idxs: list[int]) -> float:
                sub_cov = cov[np.ix_(idxs, idxs)]
                inv_diag = 1.0 / np.maximum(np.diag(sub_cov), 1e-12)
                ivp = inv_diag / np.sum(inv_diag)
                return float(ivp @ sub_cov @ ivp)

            v_left = _cluster_var(left)
            v_right = _cluster_var(right)
            alpha = 1.0 - v_left / max(v_left + v_right, 1e-12)
            weights[left] *= alpha
            weights[right] *= 1.0 - alpha
            if len(left) > 1:
                next_clusters.append(left)
            if len(right) > 1:
                next_clusters.append(right)
        clusters = next_clusters

    return _apply_weight_cap(weights, max_weight)


def optimize_portfolio_weights(
    returns_df: pd.DataFrame,
    method: str = "min_variance",
    max_weight: float = 0.35,
    risk_free_rate: float = 0.04,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Optimize long-only capped portfolio weights using Ledoit-Wolf shrinkage covariance."""
    if not isinstance(returns_df, pd.DataFrame) or returns_df.empty:
        raise ValueError("returns_df must be a non-empty DataFrame")
    clean_df = returns_df.dropna(how="any")
    n_obs, n_assets = clean_df.shape
    if n_assets < 2:
        raise ValueError("At least 2 assets are required for portfolio optimization")
    if n_obs < 20:
        raise ValueError("At least 20 shared return observations are required")
    if max_weight <= 0 or max_weight > 1.0:
        raise ValueError("max_weight must be in (0, 1]")
    if max_weight * n_assets < 1.0 - 1e-9:
        raise ValueError(f"Infeasible max_weight={max_weight} for {n_assets} assets")

    method_norm = method.strip().lower()
    allowed_methods = {"min_variance", "max_sharpe", "risk_parity", "hrp"}
    if method_norm not in allowed_methods:
        raise ValueError(f"Unsupported optimization method {method!r}; expected one of {sorted(allowed_methods)}")

    symbols = [str(c) for c in clean_df.columns]
    lw = LedoitWolf().fit(clean_df.to_numpy(dtype=float))
    cov_ann = lw.covariance_ * TRADING_DAYS_PER_YEAR
    mu_ann = clean_df.mean().to_numpy(dtype=float) * TRADING_DAYS_PER_YEAR

    w0 = np.ones(n_assets, dtype=float) / n_assets
    bounds = [(0.0, float(max_weight))] * n_assets
    constraints = [{"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)}]
    warnings: list[str] = []

    if method_norm == "min_variance":
        res = minimize(
            lambda w: float(w @ cov_ann @ w),
            w0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"ftol": 1e-10, "maxiter": 500},
        )
        w_opt = _apply_weight_cap(res.x if res.success else w0, max_weight)
    elif method_norm == "max_sharpe":
        def _neg_sharpe(w: np.ndarray) -> float:
            port_var = float(w @ cov_ann @ w)
            port_vol = np.sqrt(max(port_var, 1e-12))
            return -float((w @ mu_ann - risk_free_rate) / port_vol)

        res = minimize(
            _neg_sharpe,
            w0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"ftol": 1e-10, "maxiter": 500},
        )
        w_opt = _apply_weight_cap(res.x if res.success else w0, max_weight)
        if float(w_opt @ mu_ann) <= risk_free_rate:
            warnings.append("Expected portfolio return does not exceed risk_free_rate.")
    elif method_norm == "risk_parity":
        target_rc = 1.0 / n_assets

        def _erc_obj(w: np.ndarray) -> float:
            port_var = max(float(w @ cov_ann @ w), 1e-12)
            mrc = cov_ann @ w
            rc = (w * mrc) / port_var
            return float(np.sum((rc - target_rc) ** 2))

        res = minimize(
            _erc_obj,
            w0,
            method="SLSQP",
            bounds=bounds,
            constraints=constraints,
            options={"ftol": 1e-12, "maxiter": 800},
        )
        w_opt = _apply_weight_cap(res.x if res.success else w0, max_weight)
    else:
        w_opt = _hrp_weights(cov_ann, max_weight)

    port_ret = float(w_opt @ mu_ann)
    port_var = max(float(w_opt @ cov_ann @ w_opt), 1e-12)
    port_vol = float(np.sqrt(port_var))
    sharpe = (port_ret - risk_free_rate) / port_vol
    mrc = cov_ann @ w_opt
    rc = (w_opt * mrc) / port_var

    if as_of_date is None:
        if isinstance(clean_df.index, pd.DatetimeIndex):
            as_of_date = clean_df.index[-1].strftime("%Y-%m-%d")
        else:
            as_of_date = date.today().isoformat()

    return {
        "method": method_norm,
        "weights": {sym: round(float(w), 6) for sym, w in zip(symbols, w_opt)},
        "expected_return": round(port_ret, 6),
        "volatility": round(port_vol, 6),
        "sharpe_ratio": round(sharpe, 6),
        "risk_contributions": {sym: round(float(r), 6) for sym, r in zip(symbols, rc)},
        "shrinkage_alpha": round(float(lw.shrinkage_), 6),
        "observations": int(n_obs),
        "warnings": warnings,
        "source": "local_compute",
        "as_of_date": as_of_date,
        "label": "computed",
    }
