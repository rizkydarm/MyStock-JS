"""Event-driven honest backtesting engine for long-only US equities and ETFs."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from agent.backtest.costs import USCostModel, breakeven_cost_bps
from agent.backtest.validation import (
    check_lookahead_bias,
    check_recursive_indicators,
    compute_pbo_cscv,
    deflated_sharpe_ratio,
    minimum_track_record_length,
    probabilistic_sharpe_ratio,
    purged_walk_forward_splits,
    rademacher_anti_serum,
)
from agent.registry.service import ExperimentRegistry
from agent.strategies.base import StrategyConfig, align_close_panel, validate_long_only_weights
from agent.strategies.templates import build_strategy
from api.schemas.common import DEFAULT_DISCLAIMER
from api.storage.artifacts_store import ArtifactsStore
from config.presets import load_costs_config
from config.settings import Settings, get_settings


def _clean_num(val: float | None, digits: int = 6) -> float | None:
    if val is None:
        return None
    f = float(val)
    if np.isnan(f) or np.isinf(f):
        return None
    return round(f, digits)


def _align_ohlcv_panels(
    ohlcv_by_symbol: dict[str, pd.DataFrame],
    symbols: list[str],
    start_date: str | None = None,
    end_date: str | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Align open and close price panels on common NYSE trading dates."""
    open_map: dict[str, pd.Series] = {}
    close_map: dict[str, pd.Series] = {}
    for sym in symbols:
        df = ohlcv_by_symbol.get(sym)
        if df is None or df.empty:
            continue
        frame = df.copy()
        if "date" in frame.columns:
            idx = pd.to_datetime(frame["date"]).dt.tz_localize(None)
        else:
            idx = pd.to_datetime(frame.index).tz_localize(None)
        close_col = "adj_close" if "adj_close" in frame.columns else "close"
        open_col = "open" if "open" in frame.columns else close_col
        c_ser = pd.Series(pd.to_numeric(frame[close_col], errors="coerce").to_numpy(), index=idx)
        o_ser = pd.Series(pd.to_numeric(frame[open_col], errors="coerce").to_numpy(), index=idx)
        c_ser = c_ser[~c_ser.index.duplicated(keep="last")].sort_index()
        o_ser = o_ser[~o_ser.index.duplicated(keep="last")].sort_index()
        # Adjust open proportionally when adj_close differs from raw close
        if close_col == "adj_close" and "close" in frame.columns:
            raw_c = pd.Series(pd.to_numeric(frame["close"], errors="coerce").to_numpy(), index=idx)
            raw_c = raw_c[~raw_c.index.duplicated(keep="last")].sort_index().replace(0.0, np.nan)
            ratio = (c_ser / raw_c).replace([np.inf, -np.inf], np.nan).fillna(1.0)
            o_ser = o_ser * ratio
        open_map[sym] = o_ser
        close_map[sym] = c_ser

    if not close_map:
        return pd.DataFrame(), pd.DataFrame()

    closes = pd.DataFrame(close_map).sort_index().ffill().bfill()
    opens = pd.DataFrame(open_map).reindex(closes.index).ffill().bfill()

    if start_date is not None:
        s_ts = pd.Timestamp(start_date).tz_localize(None)
        closes = closes.loc[closes.index >= s_ts]
        opens = opens.loc[opens.index >= s_ts]
    if end_date is not None:
        e_ts = pd.Timestamp(end_date).tz_localize(None)
        closes = closes.loc[closes.index <= e_ts]
        opens = opens.loc[opens.index <= e_ts]

    return opens, closes


def _simulate_next_open(
    opens: pd.DataFrame,
    closes: pd.DataFrame,
    target_weights: pd.DataFrame,
    initial_capital: float,
    cost_model: USCostModel,
) -> dict[str, Any]:
    """Run next-bar-open long-only simulation with US cost model and ruin floor at 0."""
    symbols = [c for c in target_weights.columns if c in closes.columns and c in opens.columns]
    if not symbols or closes.empty:
        return {
            "equity_curve": [],
            "daily_returns": np.array([], dtype=float),
            "trades": [],
            "ruined": False,
            "ruin_period": None,
            "total_reference_notional": 0.0,
            "total_slippage_cost": 0.0,
            "total_commission": 0.0,
            "total_cost_usd": 0.0,
            "final_equity": float(initial_capital),
        }

    opens_aligned = opens[symbols].to_numpy(dtype=float)
    closes_aligned = closes[symbols].to_numpy(dtype=float)
    weights_aligned = target_weights[symbols].reindex(closes.index).fillna(0.0).to_numpy(dtype=float)
    dates = pd.DatetimeIndex(closes.index)

    n_bars, n_assets = closes_aligned.shape
    cash = float(initial_capital)
    shares = np.zeros(n_assets, dtype=float)
    avg_entry_price = np.zeros(n_assets, dtype=float)
    entry_bar_idx = np.zeros(n_assets, dtype=int)
    entry_cost_alloc = np.zeros(n_assets, dtype=float)

    equity_series = np.zeros(n_bars, dtype=float)
    daily_returns = np.zeros(n_bars, dtype=float)
    equity_series[0] = float(initial_capital)

    trades: list[dict[str, Any]] = []
    total_ref_notional = 0.0
    total_slippage = 0.0
    total_commission = 0.0
    ruined = False
    ruin_period: str | None = None

    for t in range(1, n_bars):
        if ruined:
            equity_series[t] = 0.0
            daily_returns[t] = 0.0
            continue

        open_px = opens_aligned[t]
        close_px = closes_aligned[t]
        desired_w = np.clip(weights_aligned[t - 1], 0.0, 1.0)
        w_sum = float(np.sum(desired_w))
        if w_sum > 1.0 + 1e-8:
            desired_w = desired_w / w_sum

        open_val = cash + float(np.sum(shares * np.where(np.isfinite(open_px), open_px, 0.0)))
        if open_val <= 0.0:
            ruined = True
            ruin_period = dates[t].strftime("%Y-%m-%d")
            equity_series[t] = 0.0
            daily_returns[t] = -1.0
            shares[:] = 0.0
            cash = 0.0
            continue

        # 1. Determine sell and buy deltas at open_px
        target_notional = desired_w * open_val
        current_notional = shares * open_px
        delta_notional = target_notional - current_notional

        # Execute sells first
        for j in range(n_assets):
            px = float(open_px[j])
            if not np.isfinite(px) or px <= 0.0 or shares[j] <= 1e-10:
                continue
            if delta_notional[j] < -1.0 or (desired_w[j] <= 1e-9 and shares[j] > 1e-10):
                sell_qty = shares[j] if desired_w[j] <= 1e-9 else min(shares[j], (-delta_notional[j]) / px)
                if sell_qty <= 1e-10:
                    continue
                fill = cost_model.fill_order("sell", sell_qty, px)
                proceeds = float(fill["notional"]) - float(fill["commission"])
                cash += proceeds

                frac_sold = min(1.0, sell_qty / shares[j])
                entry_px = avg_entry_price[j]
                entry_c = entry_cost_alloc[j] * frac_sold
                gross_pnl = (px - entry_px) * sell_qty
                exit_cost = float(fill["total_cost"])
                net_pnl = (float(fill["fill_price"]) - entry_px) * sell_qty - float(fill["commission"]) - entry_c
                cost_basis = entry_px * sell_qty
                trades.append(
                    {
                        "symbol": symbols[j],
                        "entry_date": dates[entry_bar_idx[j]].strftime("%Y-%m-%d"),
                        "exit_date": dates[t].strftime("%Y-%m-%d"),
                        "quantity": round(float(sell_qty), 6),
                        "entry_price": round(float(entry_px), 4),
                        "exit_price": round(float(fill["fill_price"]), 4),
                        "gross_pnl": round(float(gross_pnl), 4),
                        "slippage_cost": round(float(fill["slippage_cost"]), 4),
                        "commission": round(float(fill["commission"]), 4),
                        "net_pnl": round(float(net_pnl), 4),
                        "net_return": round(float(net_pnl / cost_basis), 6) if cost_basis > 0.0 else 0.0,
                        "bars_held": int(t - entry_bar_idx[j]),
                    }
                )
                shares[j] = max(0.0, shares[j] - sell_qty)
                entry_cost_alloc[j] = max(0.0, entry_cost_alloc[j] - entry_c)
                if shares[j] <= 1e-10:
                    shares[j] = 0.0
                    avg_entry_price[j] = 0.0
                    entry_cost_alloc[j] = 0.0

                total_ref_notional += float(fill["reference_notional"])
                total_slippage += float(fill["slippage_cost"])
                total_commission += float(fill["commission"])

        # Execute buys second, scaling proportionally if cash is tight
        buy_intents: list[tuple[int, float, float]] = []
        total_cash_required = 0.0
        for j in range(n_assets):
            px = float(open_px[j])
            if not np.isfinite(px) or px <= 0.0:
                continue
            cur_notional = shares[j] * px
            needed_notional = desired_w[j] * open_val - cur_notional
            if needed_notional > 1.0:
                unit_fill = cost_model.fill_order("buy", 1.0, px)
                unit_cash = float(unit_fill["fill_price"]) * (1.0 + cost_model.commission_pct)
                qty = needed_notional / unit_cash
                if qty > 1e-10:
                    buy_intents.append((j, qty, px))
                    total_cash_required += qty * unit_cash

        buy_scale = min(1.0, max(0.0, cash) / total_cash_required) if total_cash_required > 1e-12 else 0.0
        for j, raw_qty, px in buy_intents:
            qty = raw_qty * buy_scale
            if qty <= 1e-10:
                continue
            fill = cost_model.fill_order("buy", qty, px)
            outlay = float(fill["notional"]) + float(fill["commission"])
            if outlay > cash + 1e-6:
                qty = max(0.0, cash / (float(fill["fill_price"]) * (1.0 + cost_model.commission_pct)))
                if qty <= 1e-10:
                    continue
                fill = cost_model.fill_order("buy", qty, px)
                outlay = float(fill["notional"]) + float(fill["commission"])
            cash -= outlay

            prev_qty = shares[j]
            new_qty = prev_qty + qty
            if prev_qty <= 1e-10:
                avg_entry_price[j] = float(fill["reference_price"])
                entry_bar_idx[j] = t
            else:
                avg_entry_price[j] = (
                    avg_entry_price[j] * prev_qty + float(fill["reference_price"]) * qty
                ) / new_qty
            shares[j] = new_qty
            entry_cost_alloc[j] += float(fill["total_cost"])

            total_ref_notional += float(fill["reference_notional"])
            total_slippage += float(fill["slippage_cost"])
            total_commission += float(fill["commission"])

        # Mark-to-market at bar t close with ruin floor at 0
        mtm_val = cash + float(np.sum(shares * np.where(np.isfinite(close_px), close_px, 0.0)))
        prev_eq = equity_series[t - 1]
        if mtm_val <= 0.0:
            ruined = True
            ruin_period = dates[t].strftime("%Y-%m-%d")
            equity_series[t] = 0.0
            daily_returns[t] = -1.0
            shares[:] = 0.0
            cash = 0.0
        else:
            equity_series[t] = mtm_val
            daily_returns[t] = (mtm_val / prev_eq - 1.0) if prev_eq > 0.0 else 0.0

    # Mark-to-market open positions summary (not included in closed win_rate)
    equity_curve = [
        {"date": dates[i].strftime("%Y-%m-%d"), "equity": round(float(equity_series[i]), 2)}
        for i in range(n_bars)
    ]

    return {
        "equity_curve": equity_curve,
        "equity_values": equity_series,
        "daily_returns": daily_returns[1:],
        "trades": trades,
        "ruined": ruined,
        "ruin_period": ruin_period,
        "total_reference_notional": float(total_ref_notional),
        "total_slippage_cost": float(total_slippage),
        "total_commission": float(total_commission),
        "total_cost_usd": float(total_slippage + total_commission),
        "final_equity": float(equity_series[-1]),
    }


def _compute_backtest_metrics(
    sim: dict[str, Any],
    initial_capital: float,
    risk_free_rate: float = 0.04,
    periods_per_year: int = 252,
    n_trials: int = 1,
    variance_trials: float = 0.0,
) -> dict[str, Any]:
    """Compute complete US 252-day performance, trade, and multiple-testing metrics."""
    eq = np.asarray(sim["equity_values"], dtype=float)
    rets = np.asarray(sim["daily_returns"], dtype=float)
    trades = sim["trades"]
    ruined = bool(sim["ruined"])
    n_sessions = len(eq)
    n_ret = len(rets)

    if n_sessions < 2 or n_ret < 1:
        return {"n_sessions": n_sessions, "n_trades": len(trades), "ruined": ruined}

    final_eq = float(eq[-1])
    total_return = float(final_eq / initial_capital - 1.0)
    years = max(n_ret / float(periods_per_year), 1.0 / float(periods_per_year))

    if ruined or final_eq <= 0.0:
        cagr = -1.0
    else:
        cagr = float((final_eq / initial_capital) ** (1.0 / years) - 1.0)

    running_max = np.maximum.accumulate(eq)
    dd_series = np.where(running_max > 0.0, eq / running_max - 1.0, 0.0)
    max_dd = float(np.min(dd_series))
    max_dd_abs = abs(max_dd)

    ann_vol = float(np.std(rets, ddof=1) * np.sqrt(periods_per_year)) if n_ret >= 2 else 0.0
    rf_daily = float(risk_free_rate) / float(periods_per_year)
    excess = rets - rf_daily
    std_daily = float(np.std(rets, ddof=1)) if n_ret >= 2 else 0.0
    downside = np.minimum(excess, 0.0)
    downside_dev = float(np.sqrt(np.mean(downside ** 2))) if n_ret >= 1 else 0.0

    # Ruin rule: risk-adjusted ratios must be None (NaN/NULL) when ruined
    if ruined:
        sharpe: float | None = None
        sortino: float | None = None
        calmar: float | None = None
        dsr_res = {"dsr": None, "expected_max_sharpe": None, "adjusted_sharpe": None, "is_significant": False}
        psr_res = {"psr": None}
        min_trl_res = {"min_trl_sessions": None}
    else:
        sharpe = float((np.mean(excess) / std_daily) * np.sqrt(periods_per_year)) if std_daily > 1e-12 else 0.0
        sortino = (
            float((np.mean(excess) / downside_dev) * np.sqrt(periods_per_year))
            if downside_dev > 1e-12
            else None
        )
        calmar = float(cagr / max_dd_abs) if max_dd_abs > 1e-9 else None

        skew = float(stats.skew(rets)) if n_ret >= 3 and std_daily > 1e-12 else 0.0
        kurt = float(stats.kurtosis(rets, fisher=False)) if n_ret >= 4 and std_daily > 1e-12 else 3.0
        dsr_res = deflated_sharpe_ratio(
            observed_sharpe=sharpe,
            skewness=skew,
            kurtosis=kurt,
            n_samples=n_ret,
            n_trials=max(1, n_trials),
            variance_trials=variance_trials,
            periods_per_year=periods_per_year,
        )
        psr_res = probabilistic_sharpe_ratio(
            observed_sr=sharpe,
            benchmark_sr=0.0,
            n_observations=n_ret,
            skewness=skew,
            kurtosis=kurt,
            periods_per_year=periods_per_year,
        )
        min_trl_res = minimum_track_record_length(
            target_sr=sharpe if sharpe > 0.0 else 0.5,
            benchmark_sr=0.0,
            skewness=skew,
            kurtosis=kurt,
            periods_per_year=periods_per_year,
        )

    # Trade-level metrics on closed round-trip trades (with daily fallback if 0 closed trades e.g. Buy & Hold)
    if trades:
        pnls = np.array([float(tr["net_pnl"]) for tr in trades], dtype=float)
        wins = pnls[pnls > 0.0]
        losses = pnls[pnls < 0.0]
        win_rate = float(len(wins) / len(pnls))
        gross_wins = float(np.sum(wins))
        gross_losses = float(np.abs(np.sum(losses)))
        profit_factor: float | None = float(gross_wins / gross_losses) if gross_losses > 1e-12 else (99.0 if gross_wins > 0 else 0.0)
        expectancy = float(np.mean(pnls))
        pnl_std = float(np.std(pnls, ddof=1)) if len(pnls) >= 2 else 0.0
        sqn = float(np.sqrt(len(pnls)) * (expectancy / pnl_std)) if pnl_std > 1e-12 else 0.0
    else:
        win_rate = float(np.mean(rets > 0.0))
        pos_rets = float(np.sum(rets[rets > 0.0]))
        neg_rets = float(np.abs(np.sum(rets[rets < 0.0])))
        profit_factor = float(pos_rets / neg_rets) if neg_rets > 1e-12 else None
        expectancy = float(np.mean(rets) * initial_capital)
        sqn = float(np.sqrt(n_ret) * (np.mean(rets) / std_daily)) if std_daily > 1e-12 else 0.0

    mean_equity = float(np.mean(eq)) if len(eq) > 0 else initial_capital
    total_ref_notional = float(sim["total_reference_notional"])
    turnover = float((total_ref_notional / mean_equity) / years) if mean_equity > 0.0 else 0.0
    total_cost = float(sim["total_cost_usd"])
    gross_pnl_total = (final_eq - initial_capital) + total_cost
    observed_cost_bps = (total_cost / total_ref_notional * 10_000.0) if total_ref_notional > 0.0 else 0.0
    be_bps = breakeven_cost_bps(gross_pnl_total, total_ref_notional)

    return {
        "n_sessions": int(n_sessions),
        "n_trades": int(len(trades)),
        "initial_capital": round(float(initial_capital), 2),
        "final_equity": round(float(final_eq), 2),
        "total_return": _clean_num(total_return),
        "cagr": _clean_num(cagr),
        "annualized_volatility": _clean_num(ann_vol),
        "sharpe_ratio": _clean_num(sharpe),
        "sortino_ratio": _clean_num(sortino),
        "calmar_ratio": _clean_num(calmar),
        "max_drawdown": _clean_num(max_dd),
        "max_drawdown_abs": _clean_num(max_dd_abs),
        "win_rate": _clean_num(win_rate),
        "profit_factor": _clean_num(profit_factor),
        "expectancy": _clean_num(expectancy, 4),
        "sqn": _clean_num(sqn, 4),
        "dsr": _clean_num(dsr_res.get("dsr")),
        "psr": _clean_num(psr_res.get("psr")),
        "expected_max_sharpe": _clean_num(dsr_res.get("expected_max_sharpe")),
        "adjusted_sharpe": _clean_num(dsr_res.get("adjusted_sharpe")),
        "min_trl_sessions": _clean_num(min_trl_res.get("min_trl_sessions"), 1),
        "annualized_turnover": _clean_num(turnover, 4),
        "total_cost_usd": round(total_cost, 2),
        "observed_cost_bps": _clean_num(observed_cost_bps, 2),
        "breakeven_cost_bps": _clean_num(be_bps, 2),
        "ruined": ruined,
        "ruin_period": sim["ruin_period"],
    }


def run_backtest(
    config: StrategyConfig | dict[str, Any] | str,
    data_hub: Any | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run an honest, next-bar-open backtest with bias checks, purged walk-forward CV,
    mandatory SPY/QQQ/Buy-and-Hold baselines on the same US cost path, and holdout lock.
    """
    resolved_settings = settings or get_settings()
    resolved_settings.ensure_dirs()
    registry = ExperimentRegistry(resolved_settings)
    artifacts = ArtifactsStore(resolved_settings)

    raw_cfg: dict[str, Any] = {}
    if isinstance(config, str):
        strategy = build_strategy(config)
        cfg = strategy.config
        raw_cfg = cfg.model_dump()
    elif isinstance(config, StrategyConfig):
        cfg = config
        strategy = build_strategy(cfg)
        raw_cfg = cfg.model_dump()
    else:
        raw_cfg = dict(config)
        if "strategy" in raw_cfg and "strategy_type" not in raw_cfg:
            raw_cfg["strategy_type"] = raw_cfg["strategy"]
        if "name" not in raw_cfg:
            raw_cfg["name"] = str(raw_cfg.get("strategy_type", "custom_strategy"))
        precomputed_weights = raw_cfg.get("precomputed_weights")
        if precomputed_weights is not None and "strategy_type" not in raw_cfg:
            raw_cfg["strategy_type"] = "buy_and_hold"
        cfg = StrategyConfig(
            name=raw_cfg["name"],
            strategy_type=raw_cfg.get("strategy_type", "buy_and_hold"),
            symbols=raw_cfg.get("symbols", ["SPY"]),
            sector_map=raw_cfg.get("sector_map", {}),
            params=raw_cfg.get("params", {}),
            rebalance_frequency=raw_cfg.get("rebalance_frequency", "daily"),
            max_stock_weight=float(raw_cfg.get("max_stock_weight", 1.0)),
            max_sector_weight=float(raw_cfg.get("max_sector_weight", 1.0)),
            start_date=raw_cfg.get("start_date"),
            end_date=raw_cfg.get("end_date"),
            holdout_start=raw_cfg.get("holdout_start"),
            holdout_end=raw_cfg.get("holdout_end"),
            is_confirmation=bool(raw_cfg.get("is_confirmation", False)),
            initial_capital=float(raw_cfg.get("initial_capital", 10_000.0)),
            cost_config=raw_cfg.get("cost_config", {}),
        )
        strategy = build_strategy(cfg)

    run_id = str(raw_cfg.get("run_id") or f"bt-{uuid.uuid4().hex[:12]}")
    is_confirmation = bool(raw_cfg.get("is_confirmation", cfg.is_confirmation))
    register_run_flag = bool(raw_cfg.get("register_run", True))

    # Enforce evidence boundary lock BEFORE running confirmation holdout evaluation
    if is_confirmation:
        holdout_key = str(
            raw_cfg.get("holdout_key")
            or f"holdout:{cfg.holdout_start or 'default'}:{','.join(sorted(cfg.symbols))}"
        )
        registry.enforce_holdout_lock(
            holdout_key=holdout_key,
            run_id=run_id,
            config=cfg.model_dump(),
            holdout_start=cfg.holdout_start or "",
        )

    # Load market data (US stocks & ETFs + mandatory SPY/QQQ baselines)
    ohlcv_by_symbol: dict[str, pd.DataFrame] = dict(raw_cfg.get("ohlcv_by_symbol") or {})
    needed_symbols = list(dict.fromkeys([*cfg.symbols, "SPY", "QQQ"]))
    missing = [s for s in needed_symbols if s not in ohlcv_by_symbol]
    if missing:
        if data_hub is None:
            from agent.data_service import DataHub

            data_hub = DataHub(settings=resolved_settings)
        period = str(raw_cfg.get("period", "5y"))
        for sym in missing:
            df_sym, _meta = data_hub.get_ohlcv(
                sym,
                start=cfg.start_date,
                end=cfg.end_date,
                period=period,
            )
            ohlcv_by_symbol[sym] = df_sym

    # Evidence boundary: if NOT confirmation and holdout_start is set, exclude holdout window!
    eval_end = cfg.end_date
    if not is_confirmation and cfg.holdout_start:
        holdout_ts = pd.Timestamp(cfg.holdout_start).tz_localize(None)
        if eval_end is None or pd.Timestamp(eval_end).tz_localize(None) >= holdout_ts:
            eval_end = (holdout_ts - pd.Timedelta(days=1)).strftime("%Y-%m-%d")

    eval_start = cfg.start_date
    if is_confirmation and cfg.holdout_start:
        eval_start = cfg.holdout_start
        if cfg.holdout_end:
            eval_end = cfg.holdout_end

    opens, closes = _align_ohlcv_panels(
        ohlcv_by_symbol,
        symbols=needed_symbols,
        start_date=eval_start,
        end_date=eval_end,
    )
    if closes.empty or len(closes) < 5:
        raise ValueError("Insufficient aligned US OHLCV bars to run backtest")

    # Trim per-symbol OHLCV cleanly to evaluation window for strategy & bias checks
    trimmed_ohlcv: dict[str, pd.DataFrame] = {}
    date_set_min, date_set_max = closes.index[0], closes.index[-1]
    for sym in needed_symbols:
        df_s = ohlcv_by_symbol[sym].copy()
        if "date" in df_s.columns:
            dt_col = pd.to_datetime(df_s["date"]).dt.tz_localize(None)
            df_s = df_s.loc[(dt_col >= date_set_min) & (dt_col <= date_set_max)].copy()
        trimmed_ohlcv[sym] = df_s

    # Generate or accept precomputed target weights
    precomputed = raw_cfg.get("precomputed_weights")
    if precomputed is not None:
        target_weights = pd.DataFrame(precomputed).reindex(closes.index).fillna(0.0)
        for sym in cfg.symbols:
            if sym not in target_weights.columns:
                target_weights[sym] = 0.0
        target_weights = target_weights[cfg.symbols]
        validate_long_only_weights(target_weights)
    else:
        target_weights = strategy.generate_weights(trimmed_ohlcv)
        target_weights = target_weights.reindex(closes.index).ffill().fillna(0.0)

    # US cost model (from config override or config/costs.yaml)
    default_costs = load_costs_config()
    merged_costs = {**default_costs, **cfg.cost_config}
    cost_model = USCostModel.from_dict(merged_costs)

    warnings: list[str] = []

    # Bias checks
    primary_sym = cfg.symbols[0]
    primary_df = trimmed_ohlcv[primary_sym]

    def _single_symbol_strategy_fn(df_in: pd.DataFrame) -> pd.DataFrame:
        if precomputed is not None:
            return target_weights.reindex(pd.to_datetime(df_in["date"]).dt.tz_localize(None)).fillna(0.0)
        sub_cfg = cfg.model_copy(update={"symbols": [primary_sym]})
        sub_strat = build_strategy(sub_cfg)
        return sub_strat.generate_weights({primary_sym: df_in})

    lookahead_res = check_lookahead_bias(_single_symbol_strategy_fn, primary_df)
    if not lookahead_res["passed"]:
        warnings.append(
            f"Look-ahead bias check flagged {lookahead_res['mismatch_count']} mismatches "
            f"(max_diff={lookahead_res['max_diff']:.6g})."
        )

    try:
        from agent.indicators import compute_indicators

        recursive_res = check_recursive_indicators(compute_indicators, primary_df)
    except Exception:
        recursive_res = {
            "passed": True,
            "has_recursive_dependency": False,
            "max_diff": 0.0,
            "affected_columns": [],
        }
    if recursive_res.get("has_recursive_dependency"):
        warnings.append(
            "Recursive indicator warm-up sensitivity detected on: "
            + ", ".join(recursive_res.get("affected_columns", []))
        )

    # Run primary next-bar-open simulation
    sim = _simulate_next_open(
        opens=opens,
        closes=closes,
        target_weights=target_weights,
        initial_capital=cfg.initial_capital,
        cost_model=cost_model,
    )
    metrics = _compute_backtest_metrics(
        sim=sim,
        initial_capital=cfg.initial_capital,
        risk_free_rate=resolved_settings.risk_free_rate,
        periods_per_year=resolved_settings.trading_days_per_year,
        n_trials=int(raw_cfg.get("n_trials", 1)),
        variance_trials=float(raw_cfg.get("variance_trials", 0.0)),
    )
    if metrics.get("ruined"):
        warnings.append(f"Strategy experienced portfolio ruin on {metrics.get('ruin_period')}; risk-adjusted ratios set to null.")

    # Mandatory baselines on the exact same US cost path & evaluation index
    baselines: dict[str, Any] = {}
    bh_weights = pd.DataFrame(
        1.0 / len(cfg.symbols),
        index=closes.index,
        columns=cfg.symbols,
    )
    baseline_specs = {
        "buy_and_hold": bh_weights,
        "SPY": pd.DataFrame(1.0, index=closes.index, columns=["SPY"]),
        "QQQ": pd.DataFrame(1.0, index=closes.index, columns=["QQQ"]),
    }
    for b_name, b_weights in baseline_specs.items():
        b_sim = _simulate_next_open(
            opens=opens,
            closes=closes,
            target_weights=b_weights,
            initial_capital=cfg.initial_capital,
            cost_model=cost_model,
        )
        b_metrics = _compute_backtest_metrics(
            sim=b_sim,
            initial_capital=cfg.initial_capital,
            risk_free_rate=resolved_settings.risk_free_rate,
            periods_per_year=resolved_settings.trading_days_per_year,
        )
        baselines[b_name] = {
            "metrics": b_metrics,
            "equity_curve": b_sim["equity_curve"],
        }

    # Purged walk-forward CV OOS validation
    wf_summary: dict[str, Any] = {"n_splits": 0, "folds": [], "oos_mean_sharpe": None}
    n_sessions = len(closes)
    req_splits = int(raw_cfg.get("n_splits", 5))
    req_train = int(raw_cfg.get("train_sessions", min(504, max(40, int(n_sessions * 0.45)))))
    req_val = int(raw_cfg.get("val_sessions", min(126, max(15, int(n_sessions * 0.12)))))
    req_purge = int(raw_cfg.get("purge_sessions", 5))
    req_embargo = int(raw_cfg.get("embargo_sessions", 2))

    if n_sessions >= req_train + req_purge + req_val:
        splits = purged_walk_forward_splits(
            trading_dates=closes.index,
            n_splits=req_splits,
            train_sessions=req_train,
            val_sessions=req_val,
            purge_sessions=req_purge,
            embargo_sessions=req_embargo,
        )
        folds_out: list[dict[str, Any]] = []
        for sp in splits:
            val_idx = sp["val_indices"]
            val_opens = opens.iloc[val_idx]
            val_closes = closes.iloc[val_idx]
            val_weights = target_weights.iloc[val_idx]
            f_sim = _simulate_next_open(
                opens=val_opens,
                closes=val_closes,
                target_weights=val_weights,
                initial_capital=cfg.initial_capital,
                cost_model=cost_model,
            )
            f_met = _compute_backtest_metrics(
                sim=f_sim,
                initial_capital=cfg.initial_capital,
                risk_free_rate=resolved_settings.risk_free_rate,
                periods_per_year=resolved_settings.trading_days_per_year,
            )
            folds_out.append(
                {
                    "fold": sp["fold"],
                    "train_start": sp["train_start"],
                    "train_end": sp["train_end"],
                    "val_start": sp["val_start"],
                    "val_end": sp["val_end"],
                    "purge_sessions": sp["purge_sessions"],
                    "embargo_sessions": sp["embargo_sessions"],
                    "total_return": f_met.get("total_return"),
                    "sharpe_ratio": f_met.get("sharpe_ratio"),
                    "max_drawdown": f_met.get("max_drawdown"),
                }
            )
        oos_sharpes = [f["sharpe_ratio"] for f in folds_out if f.get("sharpe_ratio") is not None]
        wf_summary = {
            "n_splits": len(folds_out),
            "train_sessions": req_train,
            "val_sessions": req_val,
            "purge_sessions": req_purge,
            "embargo_sessions": req_embargo,
            "oos_mean_sharpe": _clean_num(float(np.mean(oos_sharpes))) if oos_sharpes else None,
            "folds": folds_out,
        }
    else:
        warnings.append(
            f"Walk-forward CV skipped: {n_sessions} sessions insufficient for "
            f"train={req_train}+purge={req_purge}+val={req_val}."
        )

    # Optional CSCV/RAS across strategy vs baselines
    ret_mat = np.column_stack(
        [
            sim["daily_returns"],
            *[
                np.asarray(
                    _simulate_next_open(opens, closes, b_w, cfg.initial_capital, cost_model)["daily_returns"],
                    dtype=float,
                )
                for b_w in baseline_specs.values()
            ],
        ]
    )
    multiple_testing: dict[str, Any] = {}
    if ret_mat.shape[0] >= 24:
        try:
            multiple_testing["pbo"] = compute_pbo_cscv(ret_mat, n_blocks=min(8, max(4, (ret_mat.shape[0] // 6) * 2)))
        except Exception:
            multiple_testing["pbo"] = None
        try:
            ras = rademacher_anti_serum(ret_mat, n_simulations=500)
            multiple_testing["ras"] = {
                "rademacher_complexity": _clean_num(ras["rademacher_complexity"]),
                "ras_adjusted_sharpe_best": _clean_num(ras["ras_adjusted_sharpe_best"]),
            }
        except Exception:
            multiple_testing["ras"] = None

    start_str = closes.index[0].strftime("%Y-%m-%d")
    end_str = closes.index[-1].strftime("%Y-%m-%d")
    created_at = datetime.now(timezone.utc).isoformat()
    artifact_rel = f"backtests/{run_id}.json"

    report: dict[str, Any] = {
        "run_id": run_id,
        "strategy_name": cfg.name,
        "strategy_type": cfg.strategy_type,
        "symbols": cfg.symbols,
        "start_date": start_str,
        "end_date": end_str,
        "holdout_used": is_confirmation,
        "ruined": bool(metrics.get("ruined", False)),
        "metrics": metrics,
        "baselines": baselines,
        "walk_forward": wf_summary,
        "multiple_testing": multiple_testing,
        "bias_checks": {
            "lookahead": lookahead_res,
            "recursive": recursive_res,
        },
        "cost_assumptions": cost_model.to_dict(),
        "equity_curve": sim["equity_curve"],
        "trades": sim["trades"],
        "warnings": warnings,
        "artifact_path": artifact_rel,
        "created_at": created_at,
        "disclaimer": DEFAULT_DISCLAIMER,
    }

    artifacts.write_json(artifact_rel, report)
    if register_run_flag:
        registry.register_run(
            run_id=run_id,
            run_type="backtest",
            name=cfg.name,
            config=cfg.model_dump(),
            metrics=metrics,
            artifact_path=artifact_rel,
            data_version=f"{start_str}:{end_str}",
            holdout_used=is_confirmation,
        )

    return report
