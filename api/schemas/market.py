"""Market data, OHLCV candle, and technical indicator schemas (US USD only)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class QuoteSchema(BaseModel):
    """Latest quote snapshot for a US equity or ETF."""

    model_config = ConfigDict(extra="allow")

    symbol: str
    price: float | None = None
    previous_close: float | None = None
    change: float | None = None
    change_pct: float | None = None
    change_7d_pct: float | None = None
    change_1m_pct: float | None = None
    volume: int | float | None = None
    market_cap: float | None = None
    currency: str = "USD"
    exchange: str | None = None
    name: str | None = None
    sector: str | None = None
    provider: str = "yahoo_finance"
    as_of_date: str | None = None
    label: str = "market_data"


class CandleBarSchema(BaseModel):
    """Single daily OHLCV candle bar."""

    model_config = ConfigDict(extra="allow")

    date: str
    open: float
    high: float
    low: float
    close: float
    adj_close: float | None = None
    volume: float = 0.0
    symbol: str | None = None


class IndicatorResponseSchema(BaseModel):
    """Deterministic technical indicators and summary response."""

    model_config = ConfigDict(extra="allow")

    symbol: str
    as_of_date: str | None = None
    source: str = "yahoo_finance"
    label: str = "computed"
    latest: dict[str, Any] = Field(default_factory=dict)
    crossings: dict[str, Any] = Field(default_factory=dict)
    signal: str | None = None
    ma_vote: float | None = None
    oscillator_vote: float | None = None
    bars: list[dict[str, Any]] = Field(default_factory=list)
