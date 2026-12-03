"""Built-in long-only P0 strategy templates built on the S -> A -> T -> R pipeline."""

from __future__ import annotations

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
from agent.strategies.pipeline import apply_risk_limits
from config.presets import load_strategies_config, load_universe_config


def _wilder_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Compute Wilder-smoothed RSI causally without look-ahead."""
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    rsi = rsi.where(avg_loss > 0.0, 100.0)
    return rsi.where(close.notna())


def _default_sector_map(symbols: list[str]) -> dict[str, str]:
    """Build a symbol -> sector mapping from config/universe.yaml when available."""
    try:
        universe = load_universe_config()
    except Exception:
        return {}
    mapping: dict[str, str] = {}
    for item in universe.get("instruments", []):
        sym = str(item.get("symbol", "")).strip().upper()
        if sym in symbols:
            mapping[sym] = str(item.get("sector", "Unknown"))
    return mapping


class BuyAndHoldStrategy(BaseStrategy):
    """Passive long-only buy-and-hold strategy across target weights or equal weights."""

    def generate_weights(
        self,
        ohlcv_by_symbol: dict[str, pd.DataFrame],
        as_of_date: pd.Timestamp | None = None,
    ) -> pd.DataFrame:
        panel = align_close_panel(ohlcv_by_symbol, self.config.symbols, as_of_date=as_of_date)
        if panel.empty:
            return pd.DataFrame(columns=self.config.symbols)

        dates = pd.DatetimeIndex(panel.index)
        target_cfg = self.config.params.get("target_weights")
        if isinstance(target_cfg, dict) and target_cfg:
            raw_w = {str(k).upper(): float(v) for k, v in target_cfg.items() if str(k).upper() in self.config.symbols}
        else:
            raw_w = {sym: 1.0 / len(self.config.symbols) for sym in self.config.symbols}

        final_w, actions = apply_risk_limits(
            raw_w,
            max_stock_weight=self.config.max_stock_weight,
            max_sector_weight=self.config.max_sector_weight,
            sector_map=self.config.sector_map,
        )
        row = {sym: float(final_w.get(sym, 0.0)) for sym in self.config.symbols}
        self.audit_logs = [
            AuditLog(
                date=dates[0].strftime("%Y-%m-%d"),
                strategy_name=self.config.name,
                selected_symbols=list(final_w.keys()),
                raw_weights=raw_w,
                timed_weights=raw_w,
                final_weights=final_w,
                risk_actions=actions,
            )
        ]
        weights = pd.DataFrame([row] * len(dates), index=dates, columns=self.config.symbols)
        validate_long_only_weights(weights)
        return weights


class SmaCrossoverStrategy(BaseStrategy):
    """Long-only trend-following strategy holding symbols where SMA(fast) > SMA(slow)."""

    def generate_weights(
        self,
        ohlcv_by_symbol: dict[str, pd.DataFrame],
        as_of_date: pd.Timestamp | None = None,
    ) -> pd.DataFrame:
        panel = align_close_panel(ohlcv_by_symbol, self.config.symbols, as_of_date=as_of_date)
        if panel.empty:
            return pd.DataFrame(columns=self.config.symbols)

        fast_w = int(self.config.params.get("fast_window", 20))
        slow_w = int(self.config.params.get("slow_window", 50))
        if fast_w < 1 or slow_w <= fast_w:
            raise ValueError("SmaCrossoverStrategy requires 1 <= fast_window < slow_window")

        for sym in self.config.symbols:
            if sym not in panel.columns:
                panel[sym] = np.nan
        panel = panel[self.config.symbols]

        fast_sma = panel.rolling(fast_w, min_periods=fast_w).mean()
        slow_sma = panel.rolling(slow_w, min_periods=slow_w).mean()

        dates = pd.DatetimeIndex(panel.index)
        rebal = rebalance_mask(dates, self.config.rebalance_frequency)
        current_w = {sym: 0.0 for sym in self.config.symbols}
        rows: list[dict[str, float]] = []
        self.audit_logs = []

        for idx, dt in enumerate(dates):
            if rebal[idx]:
                active = [
                    sym for sym in self.config.symbols
                    if pd.notna(fast_sma.iloc[idx][sym])
                    and pd.notna(slow_sma.iloc[idx][sym])
                    and float(fast_sma.iloc[idx][sym]) > float(slow_sma.iloc[idx][sym])
                ]
                raw_w = {sym: 1.0 / len(active) for sym in active} if active else {}
                final_w, actions = apply_risk_limits(
                    raw_w,
                    max_stock_weight=self.config.max_stock_weight,
                    max_sector_weight=self.config.max_sector_weight,
                    sector_map=self.config.sector_map,
                )
                current_w = {sym: float(final_w.get(sym, 0.0)) for sym in self.config.symbols}
                if idx == 0 or actions != ["no_positive_weights"]:
                    self.audit_logs.append(
                        AuditLog(
                            date=dt.strftime("%Y-%m-%d"),
                            strategy_name=self.config.name,
                            selected_symbols=active,
                            raw_weights=raw_w,
                            timed_weights=raw_w,
                            final_weights=final_w,
                            risk_actions=actions,
                        )
                    )
            rows.append(dict(current_w))

        weights = pd.DataFrame(rows, index=dates, columns=self.config.symbols).fillna(0.0)
        validate_long_only_weights(weights)
        return weights


class RsiMeanReversionStrategy(BaseStrategy):
    """Long-only RSI pullback strategy entering below `entry_rsi` and exiting above `exit_rsi`."""

    def generate_weights(
        self,
        ohlcv_by_symbol: dict[str, pd.DataFrame],
        as_of_date: pd.Timestamp | None = None,
    ) -> pd.DataFrame:
        panel = align_close_panel(ohlcv_by_symbol, self.config.symbols, as_of_date=as_of_date)
        if panel.empty:
            return pd.DataFrame(columns=self.config.symbols)

        rsi_period = int(self.config.params.get("rsi_period", 14))
        entry_rsi = float(self.config.params.get("entry_rsi", 30.0))
        exit_rsi = float(self.config.params.get("exit_rsi", 55.0))

        for sym in self.config.symbols:
            if sym not in panel.columns:
                panel[sym] = np.nan
        panel = panel[self.config.symbols]

        rsi_df = pd.DataFrame(
            {sym: _wilder_rsi(panel[sym], period=rsi_period) for sym in self.config.symbols},
            index=panel.index,
        )

        dates = pd.DatetimeIndex(panel.index)
        rebal = rebalance_mask(dates, self.config.rebalance_frequency)
        in_position = {sym: False for sym in self.config.symbols}
        current_w = {sym: 0.0 for sym in self.config.symbols}
        rows: list[dict[str, float]] = []
        self.audit_logs = []

        for idx, dt in enumerate(dates):
            for sym in self.config.symbols:
                val = rsi_df.iloc[idx][sym]
                if pd.isna(val):
                    continue
                if not in_position[sym] and float(val) <= entry_rsi:
                    in_position[sym] = True
                elif in_position[sym] and float(val) >= exit_rsi:
                    in_position[sym] = False

            if rebal[idx]:
                active = [sym for sym in self.config.symbols if in_position[sym]]
                raw_w = {sym: 1.0 / len(active) for sym in active} if active else {}
                final_w, actions = apply_risk_limits(
                    raw_w,
                    max_stock_weight=self.config.max_stock_weight,
                    max_sector_weight=self.config.max_sector_weight,
                    sector_map=self.config.sector_map,
                )
                current_w = {sym: float(final_w.get(sym, 0.0)) for sym in self.config.symbols}
                if active:
                    self.audit_logs.append(
                        AuditLog(
                            date=dt.strftime("%Y-%m-%d"),
                            strategy_name=self.config.name,
                            selected_symbols=active,
                            raw_weights=raw_w,
                            timed_weights=raw_w,
                            final_weights=final_w,
                            risk_actions=actions,
                        )
                    )
            rows.append(dict(current_w))

        weights = pd.DataFrame(rows, index=dates, columns=self.config.symbols).fillna(0.0)
        validate_long_only_weights(weights)
        return weights


class DualMomentumEtfStrategy(BaseStrategy):
    """Long-only relative + absolute dual momentum ETF rotation with defensive fallback."""

    def generate_weights(
        self,
        ohlcv_by_symbol: dict[str, pd.DataFrame],
        as_of_date: pd.Timestamp | None = None,
    ) -> pd.DataFrame:
        panel = align_close_panel(ohlcv_by_symbol, self.config.symbols, as_of_date=as_of_date)
        if panel.empty:
            return pd.DataFrame(columns=self.config.symbols)

        lookback = int(self.config.params.get("lookback_sessions", 126))
        top_n = int(self.config.params.get("top_n", 2))
        defensive = str(self.config.params.get("defensive_symbol", "TLT")).strip().upper()
        if defensive not in self.config.symbols:
            defensive = self.config.symbols[-1]

        for sym in self.config.symbols:
            if sym not in panel.columns:
                panel[sym] = np.nan
        panel = panel[self.config.symbols]

        momentum = panel / panel.shift(lookback) - 1.0
        dates = pd.DatetimeIndex(panel.index)
        rebal = rebalance_mask(dates, self.config.rebalance_frequency or "monthly")
        current_w = {sym: 0.0 for sym in self.config.symbols}
        rows: list[dict[str, float]] = []
        self.audit_logs = []

        risk_assets = [s for s in self.config.symbols if s != defensive] or list(self.config.symbols)

        for idx, dt in enumerate(dates):
            if rebal[idx]:
                if idx < lookback:
                    raw_w = {defensive: 1.0}
                    regime = "warmup_defensive"
                    selected = [defensive]
                else:
                    mom_row = momentum.iloc[idx][risk_assets].dropna()
                    positive = mom_row[mom_row > 0.0].sort_values(ascending=False)
                    chosen = list(positive.head(top_n).index)
                    if not chosen:
                        raw_w = {defensive: 1.0}
                        regime = "risk_off_defensive"
                        selected = [defensive]
                    else:
                        slot_w = 1.0 / top_n
                        raw_w = {sym: slot_w for sym in chosen}
                        if len(chosen) < top_n:
                            raw_w[defensive] = raw_w.get(defensive, 0.0) + (top_n - len(chosen)) * slot_w
                        regime = "risk_on" if len(chosen) == top_n else "partial_defensive"
                        selected = list(raw_w.keys())

                final_w, actions = apply_risk_limits(
                    raw_w,
                    max_stock_weight=self.config.max_stock_weight,
                    max_sector_weight=self.config.max_sector_weight,
                    sector_map=self.config.sector_map,
                )
                current_w = {sym: float(final_w.get(sym, 0.0)) for sym in self.config.symbols}
                self.audit_logs.append(
                    AuditLog(
                        date=dt.strftime("%Y-%m-%d"),
                        strategy_name=self.config.name,
                        selected_symbols=selected,
                        raw_weights=raw_w,
                        timed_weights=raw_w,
                        final_weights=final_w,
                        risk_actions=actions,
                        regime=regime,
                    )
                )
            rows.append(dict(current_w))

        weights = pd.DataFrame(rows, index=dates, columns=self.config.symbols).fillna(0.0)
        validate_long_only_weights(weights)
        return weights


STRATEGY_REGISTRY: dict[str, type[BaseStrategy]] = {
    "buy_and_hold": BuyAndHoldStrategy,
    "sma_crossover": SmaCrossoverStrategy,
    "rsi_mean_reversion": RsiMeanReversionStrategy,
    "dual_momentum_etf": DualMomentumEtfStrategy,
}


def build_strategy(
    config: StrategyConfig | dict[str, Any] | str,
    symbols: list[str] | None = None,
    params: dict[str, Any] | None = None,
    **overrides: Any,
) -> BaseStrategy:
    """Instantiate a built-in strategy template from a template name, dict, or StrategyConfig."""
    if isinstance(config, str):
        template_key = config.strip().lower()
        presets = load_strategies_config().get("strategies", {})
        preset = presets.get(template_key, {})
        risk_limits = preset.get("risk_limits", {})
        resolved_symbols = symbols or preset.get("default_symbols") or ["SPY"]
        merged_params = dict(preset.get("params", {}))
        if "defensive_symbol" in preset:
            merged_params.setdefault("defensive_symbol", preset["defensive_symbol"])
        if params:
            merged_params.update(params)

        cfg_data: dict[str, Any] = {
            "name": template_key,
            "strategy_type": template_key,
            "symbols": resolved_symbols,
            "sector_map": _default_sector_map([s.upper() for s in resolved_symbols]),
            "params": merged_params,
            "rebalance_frequency": preset.get("rebalance_frequency", "daily"),
            "max_stock_weight": float(risk_limits.get("max_position_weight", 1.0)),
            "max_sector_weight": float(risk_limits.get("max_sector_weight", 1.0)),
        }
        cfg_data.update(overrides)
        cfg = StrategyConfig(**cfg_data)
    elif isinstance(config, dict):
        cfg_data = dict(config)
        if symbols is not None:
            cfg_data["symbols"] = symbols
        if params is not None:
            cfg_data["params"] = {**cfg_data.get("params", {}), **params}
        cfg_data.update(overrides)
        if not cfg_data.get("sector_map") and cfg_data.get("symbols"):
            cfg_data["sector_map"] = _default_sector_map([s.upper() for s in cfg_data["symbols"]])
        cfg = StrategyConfig(**cfg_data)
    else:
        cfg = config

    key = cfg.strategy_type.strip().lower()
    if key not in STRATEGY_REGISTRY:
        raise ValueError(
            f"Unknown strategy template '{cfg.strategy_type}'. Available: {sorted(STRATEGY_REGISTRY)}"
        )
    return STRATEGY_REGISTRY[key](cfg)
