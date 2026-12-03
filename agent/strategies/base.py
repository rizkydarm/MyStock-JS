"""Weight-centric strategy contract and structured audit logging."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from pydantic import BaseModel, Field, field_validator


class StrategyConfig(BaseModel):
    """Configuration for a long-only US equity/ETF strategy."""

    name: str = Field(default="buy_and_hold", min_length=1)
    strategy_type: str = Field(default="buy_and_hold", min_length=1)
    symbols: list[str] = Field(default_factory=lambda: ["SPY"])
    sector_map: dict[str, str] = Field(default_factory=dict)
    params: dict[str, Any] = Field(default_factory=dict)
    rebalance_frequency: str = Field(default="daily")
    max_stock_weight: float = Field(default=1.0, gt=0.0, le=1.0)
    max_sector_weight: float = Field(default=1.0, gt=0.0, le=1.0)
    start_date: str | None = None
    end_date: str | None = None
    holdout_start: str | None = None
    holdout_end: str | None = None
    is_confirmation: bool = False
    initial_capital: float = Field(default=10_000.0, gt=0.0)
    cost_config: dict[str, Any] = Field(default_factory=dict)

    @field_validator("symbols")
    @classmethod
    def _normalize_symbols(cls, values: list[str]) -> list[str]:
        cleaned = [str(s).strip().upper() for s in values if str(s).strip()]
        if not cleaned:
            raise ValueError("StrategyConfig.symbols must contain at least one US ticker")
        return list(dict.fromkeys(cleaned))

    @field_validator("rebalance_frequency")
    @classmethod
    def _validate_freq(cls, value: str) -> str:
        allowed = {"never", "daily", "weekly", "monthly", "quarterly"}
        norm = value.strip().lower()
        if norm not in allowed:
            raise ValueError(f"rebalance_frequency must be one of {sorted(allowed)}")
        return norm


@dataclass
class AuditLog:
    """Structured decision trace emitted at each strategy evaluation step."""

    date: str
    strategy_name: str
    selected_symbols: list[str] = field(default_factory=list)
    raw_weights: dict[str, float] = field(default_factory=dict)
    timed_weights: dict[str, float] = field(default_factory=dict)
    final_weights: dict[str, float] = field(default_factory=dict)
    risk_actions: list[str] = field(default_factory=list)
    regime: str | None = None
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        """Serialize the audit log entry to a JSON-compatible dict."""
        return asdict(self)


def validate_long_only_weights(weights: pd.DataFrame, tol: float = 1e-6) -> None:
    """Assert that a target weight matrix is finite, long-only, and unleveraged."""
    if weights.empty:
        return
    arr = weights.to_numpy(dtype=float)
    if not np.all(np.isfinite(arr)):
        raise ValueError("Strategy weights contain NaN or infinite values")
    if np.any(arr < -tol):
        raise ValueError("Short selling is forbidden in v1: negative weights detected")
    row_sums = arr.sum(axis=1)
    if np.any(row_sums > 1.0 + tol):
        raise ValueError("Leverage is forbidden in v1: row weight sum exceeds 1.0")


class BaseStrategy(ABC):
    """Abstract base class for weight-centric strategies (S -> A -> T -> R)."""

    def __init__(self, config: StrategyConfig) -> None:
        self.config = config
        self.audit_logs: list[AuditLog] = []

    @abstractmethod
    def generate_weights(
        self,
        ohlcv_by_symbol: dict[str, pd.DataFrame],
        as_of_date: pd.Timestamp | None = None,
    ) -> pd.DataFrame:
        """Return a DataFrame (index=dates, columns=symbols) of long-only target weights."""

    def generate_weights_with_audit(
        self,
        ohlcv_by_symbol: dict[str, pd.DataFrame],
        as_of_date: pd.Timestamp | None = None,
    ) -> tuple[pd.DataFrame, list[AuditLog]]:
        """Generate target weights and return both the weight matrix and audit logs."""
        self.audit_logs = []
        weights = self.generate_weights(ohlcv_by_symbol, as_of_date=as_of_date)
        validate_long_only_weights(weights)
        return weights, list(self.audit_logs)


def align_close_panel(
    ohlcv_by_symbol: dict[str, pd.DataFrame],
    symbols: list[str] | None = None,
    as_of_date: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Build a causal aligned close-price panel from per-symbol OHLCV DataFrames."""
    target_symbols = symbols or list(ohlcv_by_symbol.keys())
    series_map: dict[str, pd.Series] = {}
    for sym in target_symbols:
        df = ohlcv_by_symbol.get(sym)
        if df is None or df.empty:
            continue
        frame = df.copy()
        if "date" in frame.columns:
            idx = pd.to_datetime(frame["date"]).dt.tz_localize(None)
        else:
            idx = pd.to_datetime(frame.index).tz_localize(None)
        close_col = "adj_close" if "adj_close" in frame.columns else "close"
        s = pd.Series(pd.to_numeric(frame[close_col], errors="coerce").to_numpy(), index=idx)
        s = s[~s.index.duplicated(keep="last")].sort_index()
        if as_of_date is not None:
            cutoff = pd.Timestamp(as_of_date).tz_localize(None)
            s = s.loc[s.index <= cutoff]
        series_map[sym] = s
    if not series_map:
        return pd.DataFrame()
    panel = pd.DataFrame(series_map).sort_index().ffill()
    return panel


def rebalance_mask(dates: pd.DatetimeIndex, frequency: str) -> np.ndarray:
    """Return a boolean mask marking rebalance dates for the requested frequency."""
    n = len(dates)
    if n == 0:
        return np.zeros(0, dtype=bool)
    freq = frequency.lower()
    if freq == "daily":
        return np.ones(n, dtype=bool)
    mask = np.zeros(n, dtype=bool)
    mask[0] = True
    if freq == "never":
        return mask
    if freq == "weekly":
        periods = dates.to_period("W-FRI")
    elif freq == "monthly":
        periods = dates.to_period("M")
    elif freq == "quarterly":
        periods = dates.to_period("Q")
    else:
        return np.ones(n, dtype=bool)
    for i in range(1, n):
        if periods[i] != periods[i - 1]:
            mask[i] = True
    return mask
