"""Watchlist CRUD schemas (sole write surface callable from the web UI)."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WatchlistItemSchema(BaseModel):
    """Single US ticker entry inside a watchlist."""

    model_config = ConfigDict(extra="ignore")

    symbol: str
    notes: str = ""
    sort_order: int = 0
    added_at: str | None = None


class WatchlistSchema(BaseModel):
    """Watchlist representation returned to web and agent callers."""

    model_config = ConfigDict(extra="allow")

    id: int
    name: str
    description: str = ""
    symbols: list[str] = Field(default_factory=list)
    items: list[WatchlistItemSchema] = Field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None


class WatchlistCreateRequest(BaseModel):
    """Request payload to create a watchlist."""

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(default="", max_length=240)
    symbols: list[str] = Field(default_factory=list)


class WatchlistUpdateRequest(BaseModel):
    """Request payload to rename or update a watchlist description."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=240)


class WatchlistItemAddRequest(BaseModel):
    """Request payload to add one or multiple US stock/ETF tickers to a watchlist."""

    symbol: str | None = Field(default=None, min_length=1, max_length=12)
    symbols: list[str] | None = Field(default=None, min_length=1, max_length=50)
    notes: str = Field(default="", max_length=240)

    @model_validator(mode="after")
    def _require_symbol_or_symbols(self) -> WatchlistItemAddRequest:
        if not self.symbol and not self.symbols:
            raise ValueError("Provide either 'symbol' or a non-empty 'symbols' list.")
        return self


class WatchlistReorderRequest(BaseModel):
    """Request payload to reorder ticker items inside a watchlist."""

    symbols: list[str] = Field(min_length=1, max_length=200)
