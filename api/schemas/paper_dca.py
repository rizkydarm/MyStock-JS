"""Paper DCA virtual ledger schemas (strictly isolated from Real Portfolio Tracker)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import DisclaimerMixin


class PaperDcaPositionSchema(BaseModel):
    """Virtual position accumulated via $100/month DCA contributions."""

    model_config = ConfigDict(extra="allow")

    symbol: str
    shares: float
    average_cost_usd: float
    current_price_usd: float | None = None
    market_value_usd: float | None = None
    unrealised_pnl_usd: float | None = None
    unrealised_pnl_pct: float | None = None
    weight_pct: float | None = None


class PaperDcaViewSchema(DisclaimerMixin):
    """Read-only view of the $100/month virtual DCA paper-trading ledger."""

    model_config = ConfigDict(extra="allow")

    ledger_type: Literal["paper_dca"] = "paper_dca"
    currency: Literal["USD"] = "USD"
    initial_balance_usd: float = 0.0
    monthly_contribution_usd: float = 100.0
    contribution_day: int = 1
    target_weights: dict[str, float] = Field(default_factory=dict)
    total_contributed_usd: float = 0.0
    cash_usd: float = 0.0
    holdings_value_usd: float = 0.0
    total_value_usd: float = 0.0
    unrealised_pnl_usd: float = 0.0
    unrealised_pnl_pct: float | None = None
    kill_switch_active: bool = False
    kill_switch_reason: str = ""
    positions: list[PaperDcaPositionSchema | dict[str, Any]] = Field(default_factory=list)
    contributions: list[dict[str, Any]] = Field(default_factory=list)
    trades: list[dict[str, Any]] = Field(default_factory=list)
    replays: list[dict[str, Any]] = Field(default_factory=list)
    broker_connected: Literal[False] = False
    live_trading_enabled: Literal[False] = False
