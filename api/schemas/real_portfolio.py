"""Real Portfolio Tracker schemas (strictly isolated from Paper DCA ledger)."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import DisclaimerMixin


class RealHoldingSchema(BaseModel):
    """Single manually entered or CSV-imported real portfolio holding."""

    model_config = ConfigDict(extra="allow")

    id: int | None = None
    ticker: str
    shares: float
    average_cost: float
    purchase_date: str
    sector: str = ""
    notes: str = ""
    current_price_usd: float | None = None
    cost_basis_usd: float | None = None
    market_value_usd: float | None = None
    unrealised_pnl_usd: float | None = None
    unrealised_pnl_pct: float | None = None
    weight_pct: float | None = None


class RealPortfolioViewSchema(DisclaimerMixin):
    """Read-only view of the Real Portfolio Tracker (zero broker connection)."""

    model_config = ConfigDict(extra="allow")

    ledger_type: Literal["real_portfolio"] = "real_portfolio"
    currency: Literal["USD"] = "USD"
    total_cost_basis_usd: float = 0.0
    total_market_value_usd: float = 0.0
    unrealised_pnl_usd: float = 0.0
    unrealised_pnl_pct: float | None = None
    realised_pnl_usd: float = 0.0
    holdings: list[RealHoldingSchema | dict[str, Any]] = Field(default_factory=list)
    realised_sales: list[dict[str, Any]] = Field(default_factory=list)
    allocation_by_ticker: dict[str, float] = Field(default_factory=dict)
    allocation_by_sector: dict[str, float] = Field(default_factory=dict)
    risk_metrics: dict[str, Any] = Field(default_factory=dict)
    broker_connected: Literal[False] = False
    live_trading_enabled: Literal[False] = False
