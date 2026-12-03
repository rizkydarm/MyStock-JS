"""Watchlist CRUD router — the SOLE write API callable from the web browser."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status

from agent.data_service.validators import validate_us_tickers
from api.schemas.watchlist import (
    WatchlistCreateRequest,
    WatchlistItemAddRequest,
    WatchlistReorderRequest,
    WatchlistSchema,
    WatchlistUpdateRequest,
)
from api.storage.watchlists_repo import WatchlistsRepo
from config.settings import Settings, get_settings

router = APIRouter(prefix="/api/watchlists", tags=["watchlists"])


def _get_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def _repo(request: Request) -> WatchlistsRepo:
    return WatchlistsRepo(_get_settings(request))


@router.get("")
def list_watchlists(request: Request) -> dict[str, Any]:
    """List all US stock/ETF watchlists."""
    items = _repo(request).list_watchlists()
    return {"watchlists": items, "count": len(items)}


@router.post("", response_model=WatchlistSchema, status_code=status.HTTP_201_CREATED)
def create_watchlist(payload: WatchlistCreateRequest, request: Request) -> dict[str, Any]:
    """Create a new watchlist with optional initial US stock/ETF tickers."""
    try:
        validated_symbols = validate_us_tickers(payload.symbols) if payload.symbols else []
        created = _repo(request).create_watchlist(
            name=payload.name,
            description=payload.description,
            symbols=validated_symbols,
        )
        return created
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Watchlist '{payload.name.strip()}' already exists.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.patch("/{watchlist_id}", response_model=WatchlistSchema)
def update_watchlist(
    watchlist_id: int,
    payload: WatchlistUpdateRequest,
    request: Request,
) -> dict[str, Any]:
    """Rename or update a watchlist description."""
    try:
        updated = _repo(request).update_watchlist(
            watchlist_id=watchlist_id,
            name=payload.name,
            description=payload.description,
        )
    except sqlite3.IntegrityError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Watchlist name '{payload.name}' already exists.",
        ) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Watchlist {watchlist_id} not found.",
        )
    return updated


@router.delete("/{watchlist_id}")
def delete_watchlist(watchlist_id: int, request: Request) -> dict[str, Any]:
    """Delete a watchlist and its ticker items."""
    deleted = _repo(request).delete_watchlist(watchlist_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Watchlist {watchlist_id} not found.",
        )
    return {"deleted": True, "watchlist_id": watchlist_id}


@router.post(
    "/{watchlist_id}/items",
    response_model=WatchlistSchema,
    status_code=status.HTTP_201_CREATED,
)
def add_watchlist_item(
    watchlist_id: int,
    payload: WatchlistItemAddRequest,
    request: Request,
) -> dict[str, Any]:
    """Add one or more validated US stock/ETF tickers to a watchlist."""
    raw_list: list[str] = []
    if payload.symbol:
        raw_list.append(payload.symbol)
    if payload.symbols:
        raw_list.extend(payload.symbols)

    try:
        validated = validate_us_tickers(raw_list)
        if not validated:
            raise ValueError("No valid US ticker symbols provided.")
        repo = _repo(request)
        updated: dict[str, Any] | None = None
        for sym in validated:
            updated = repo.add_item(
                watchlist_id=watchlist_id,
                symbol=sym,
                notes=payload.notes,
            )
        assert updated is not None
        return updated
    except LookupError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc


@router.put("/{watchlist_id}/items/order", response_model=WatchlistSchema)
def reorder_watchlist_items(
    watchlist_id: int,
    payload: WatchlistReorderRequest,
    request: Request,
) -> dict[str, Any]:
    """Persist custom sort order for tickers in a watchlist."""
    try:
        validated = validate_us_tickers(payload.symbols)
        if not validated:
            raise ValueError("Ordered symbols list cannot be empty.")
        updated = _repo(request).reorder_items(watchlist_id=watchlist_id, symbols=validated)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Watchlist {watchlist_id} not found.",
        )
    return updated


@router.delete("/{watchlist_id}/items/{ticker}")
def remove_watchlist_item(
    watchlist_id: int,
    ticker: str,
    request: Request,
) -> dict[str, Any]:
    """Remove a ticker from a watchlist."""
    clean_ticker = ticker.strip().upper()
    removed = _repo(request).remove_item(watchlist_id=watchlist_id, symbol=clean_ticker)
    if not removed:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticker '{clean_ticker}' not found in watchlist {watchlist_id}.",
        )
    return {"deleted": True, "watchlist_id": watchlist_id, "symbol": clean_ticker}
