"""Composable S -> A -> T -> R strategy pipeline and risk-limit overlay."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import numpy as np
import pandas as pd

from agent.strategies.base import (
    AuditLog,
    BaseStrategy,
    StrategyConfig,
    align_close_panel,
    rebalance_mask,
    validate_long_only_weights,
)

SelectorFn = Callable[[pd.DataFrame, pd.Timestamp, dict[str, Any]], list[str]]
AllocatorFn = Callable[[list[str], pd.DataFrame, pd.Timestamp, dict[str, Any]], dict[str, float]]
TimerFn = Callable[[dict[str, float], pd.DataFrame, pd.Timestamp, dict[str, Any]], tuple[dict[str, float], str | None]]


def apply_risk_limits(
    weights: dict[str, float] | pd.Series,
    max_stock_weight: float = 0.25,
    max_sector_weight: float = 0.50,
    sector_map: dict[str, str] | None = None,
) -> tuple[dict[str, float], list[str]]:
    """Enforce per-stock and per-sector caps with iterative redistribution and renormalisation.

    Long-only invariant: all output weights are >= 0.0 and their sum is <= 1.0.
    If caps prevent reaching sum == 1.0, unallocated capacity remains in cash.
    """
    actions: list[str] = []
    if isinstance(weights, pd.Series):
        raw = {str(k): float(v) for k, v in weights.items()}
    else:
        raw = {str(k): float(v) for k, v in weights.items()}

    clean: dict[str, float] = {
        sym: val for sym, val in raw.items() if np.isfinite(val) and val > 0.0
    }
    if not clean:
        return {}, ["no_positive_weights"]

    total = sum(clean.values())
    if total <= 0.0:
        return {}, ["zero_total_weight"]
    w = {sym: val / total for sym, val in clean.items()}
    sectors = sector_map or {}

    max_stock = float(np.clip(max_stock_weight, 1e-6, 1.0))
    max_sector = float(np.clip(max_sector_weight, 1e-6, 1.0))

    for _ in range(50):
        changed = False
        # 1. Per-stock cap
        for sym in list(w.keys()):
            if w[sym] > max_stock + 1e-9:
                actions.append(f"cap_stock:{sym}:{w[sym]:.4f}->{max_stock:.4f}")
                w[sym] = max_stock
                changed = True

        # 2. Per-sector cap
        if sectors:
            sector_totals: dict[str, float] = {}
            for sym, val in w.items():
                sec = sectors.get(sym, f"__unknown_{sym}")
                sector_totals[sec] = sector_totals.get(sec, 0.0) + val
            for sec, sec_total in sector_totals.items():
                if sec_total > max_sector + 1e-9:
                    scale = max_sector / sec_total
                    actions.append(f"cap_sector:{sec}:{sec_total:.4f}->{max_sector:.4f}")
                    for sym in list(w.keys()):
                        if sectors.get(sym, f"__unknown_{sym}") == sec:
                            w[sym] *= scale
                    changed = True

        # 3. Redistribute slack to uncapped positions while respecting both caps
        current_sum = sum(w.values())
        slack = 1.0 - current_sum
        if slack <= 1e-9:
            if not changed:
                break
            continue

        sector_totals = {}
        if sectors:
            for sym, val in w.items():
                sec = sectors.get(sym, f"__unknown_{sym}")
                sector_totals[sec] = sector_totals.get(sec, 0.0) + val

        headroom: dict[str, float] = {}
        for sym, val in w.items():
            stock_room = max(0.0, max_stock - val)
            if sectors:
                sec = sectors.get(sym, f"__unknown_{sym}")
                sec_room = max(0.0, max_sector - sector_totals.get(sec, 0.0))
                room = min(stock_room, sec_room)
            else:
                room = stock_room
            if room > 1e-9:
                headroom[sym] = room

        if not headroom:
            break

        eligible_weight = sum(w[sym] for sym in headroom)
        if eligible_weight <= 1e-12:
            share = slack / len(headroom)
            for sym, room in headroom.items():
                w[sym] += min(share, room)
        else:
            for sym, room in headroom.items():
                add = slack * (w[sym] / eligible_weight)
                w[sym] += min(add, room)
        changed = True

        if not changed:
            break

    # Final numerical guard against tiny floating overshoot
    final_sum = sum(w.values())
    if final_sum > 1.0 + 1e-9:
        w = {sym: val / final_sum for sym, val in w.items()}
        actions.append("renormalized_overshoot")

    w = {sym: round(float(val), 8) for sym, val in w.items() if val > 1e-9}
    final_sum = sum(w.values())
    if final_sum > 1.0:
        top_sym = max(w, key=lambda k: w[k])
        w[top_sym] = round(max(0.0, w[top_sym] - (final_sum - 1.0)), 8)

    if actions:
        # Deduplicate preserving order
        actions = list(dict.fromkeys(actions))
    return w, actions


def default_selector(panel: pd.DataFrame, date: pd.Timestamp, params: dict[str, Any]) -> list[str]:
    """Select all symbols with a valid non-NaN price on or before `date`."""
    row = panel.loc[date]
    valid = [str(sym) for sym, px in row.items() if pd.notna(px) and float(px) > 0.0]
    top_n = params.get("top_n")
    if top_n is not None and len(valid) > int(top_n):
        lookback = int(params.get("lookback", 63))
        hist = panel.loc[:date, valid]
        if len(hist) > lookback:
            mom = (hist.iloc[-1] / hist.iloc[-lookback - 1] - 1.0).dropna()
            valid = [str(s) for s in mom.sort_values(ascending=False).head(int(top_n)).index]
        else:
            valid = valid[: int(top_n)]
    return valid


def equal_allocator(
    selected: list[str],
    panel: pd.DataFrame,
    date: pd.Timestamp,
    params: dict[str, Any],
) -> dict[str, float]:
    """Assign equal long-only weights across selected symbols."""
    if not selected:
        return {}
    weight = 1.0 / len(selected)
    return {sym: weight for sym in selected}


def passthrough_timer(
    weights: dict[str, float],
    panel: pd.DataFrame,
    date: pd.Timestamp,
    params: dict[str, Any],
) -> tuple[dict[str, float], str | None]:
    """Pass weights through unchanged (no timing overlay)."""
    return dict(weights), None


class StrategyPipeline(BaseStrategy):
    """Composable S -> A -> T -> R strategy pipeline producing long-only weights."""

    def __init__(
        self,
        config: StrategyConfig,
        selector: SelectorFn | None = None,
        allocator: AllocatorFn | None = None,
        timer: TimerFn | None = None,
    ) -> None:
        super().__init__(config)
        self.selector = selector or default_selector
        self.allocator = allocator or equal_allocator
        self.timer = timer or passthrough_timer

    def generate_weights(
        self,
        ohlcv_by_symbol: dict[str, pd.DataFrame],
        as_of_date: pd.Timestamp | None = None,
    ) -> pd.DataFrame:
        panel = align_close_panel(ohlcv_by_symbol, self.config.symbols, as_of_date=as_of_date)
        if panel.empty:
            return pd.DataFrame(columns=self.config.symbols)

        for sym in self.config.symbols:
            if sym not in panel.columns:
                panel[sym] = np.nan
        panel = panel[self.config.symbols]

        dates = pd.DatetimeIndex(panel.index)
        rebal = rebalance_mask(dates, self.config.rebalance_frequency)
        weight_rows: list[dict[str, float]] = []
        current_weights: dict[str, float] = {sym: 0.0 for sym in self.config.symbols}
        self.audit_logs = []

        for idx, dt in enumerate(dates):
            if rebal[idx]:
                # Causal slice: only prices strictly <= dt
                causal_panel = panel.iloc[: idx + 1]
                selected = self.selector(causal_panel, dt, self.config.params)
                raw_w = self.allocator(selected, causal_panel, dt, self.config.params)
                timed_w, regime = self.timer(raw_w, causal_panel, dt, self.config.params)
                final_w, actions = apply_risk_limits(
                    timed_w,
                    max_stock_weight=self.config.max_stock_weight,
                    max_sector_weight=self.config.max_sector_weight,
                    sector_map=self.config.sector_map,
                )
                current_weights = {sym: float(final_w.get(sym, 0.0)) for sym in self.config.symbols}
                self.audit_logs.append(
                    AuditLog(
                        date=dt.strftime("%Y-%m-%d"),
                        strategy_name=self.config.name,
                        selected_symbols=selected,
                        raw_weights={k: round(float(v), 6) for k, v in raw_w.items()},
                        timed_weights={k: round(float(v), 6) for k, v in timed_w.items()},
                        final_weights={k: round(float(v), 6) for k, v in final_w.items()},
                        risk_actions=actions,
                        regime=regime,
                    )
                )
            weight_rows.append(dict(current_weights))

        result = pd.DataFrame(weight_rows, index=dates, columns=self.config.symbols).fillna(0.0)
        validate_long_only_weights(result)
        return result
