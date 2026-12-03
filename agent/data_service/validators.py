"""US stock and ETF ticker validation (D1: US equities & ETFs only, USD)."""

from __future__ import annotations

import re
from collections.abc import Iterable

US_TREASURY_YIELD_INDICES: frozenset[str] = frozenset({"^IRX", "^FVX", "^TNX", "^TYX"})
ALLOWED_US_INDICES: frozenset[str] = frozenset({"^VIX", "^GSPC", "^DJI", "^IXIC"}) | US_TREASURY_YIELD_INDICES
_US_TICKER_RE = re.compile(r"^[A-Z]{1,5}(?:-[A-Z]{1,2})?$")
_OCC_OPTION_RE = re.compile(r"^[A-Z]{1,6}\d{6}[CP]\d{8}$")
_FOREIGN_SUFFIX_RE = re.compile(r"\.[A-Z]{1,4}$")
_CRYPTO_PAIR_RE = re.compile(r"-(?:USD|EUR|GBP|JPY|CAD|AUD|CHF|USDT|USDC|BTC|ETH)$")


def validate_us_ticker(symbol: str, allow_index: bool = False) -> str:
    """Validate and normalize a US stock/ETF ticker (or approved US index if allow_index=True).

    Rejects non-US exchange suffixes (.JK, .L, .HK, etc.), crypto pairs (-USD),
    futures (=F), FX (=X), whitespace, OCC options, and disallowed indices.
    """
    if not isinstance(symbol, str):
        raise ValueError(f"Ticker must be a string, got {type(symbol).__name__}")
    if not symbol:
        raise ValueError("Ticker cannot be empty")
    if any(ch.isspace() for ch in symbol):
        raise ValueError(f"Ticker must not contain whitespace: {symbol!r}")

    sym = symbol.upper()

    if sym.startswith("^"):
        if allow_index and sym in ALLOWED_US_INDICES:
            return sym
        raise ValueError(f"Index symbol not allowed: {symbol!r}")

    if "=F" in sym or sym.endswith("=F"):
        raise ValueError(f"Futures contracts are not supported in v1: {symbol!r}")
    if "=X" in sym or sym.endswith("=X"):
        raise ValueError(f"FX pairs are not supported in v1: {symbol!r}")
    if "=" in sym:
        raise ValueError(f"Invalid symbol character '=' in {symbol!r}")

    if _CRYPTO_PAIR_RE.search(sym):
        raise ValueError(f"Crypto pairs are not supported in v1: {symbol!r}")

    if _FOREIGN_SUFFIX_RE.search(sym) or "." in sym:
        raise ValueError(f"Non-US exchange suffix or dotted ticker not allowed: {symbol!r}")

    if _OCC_OPTION_RE.match(sym):
        raise ValueError(f"OCC options contracts are not supported in v1: {symbol!r}")

    if not _US_TICKER_RE.match(sym):
        raise ValueError(f"Invalid US stock/ETF ticker format: {symbol!r}")

    return sym


def validate_us_tickers(symbols: Iterable[str], allow_index: bool = False) -> list[str]:
    """Validate and deduplicate an iterable of US tickers while preserving order."""
    seen: set[str] = set()
    validated: list[str] = []
    for raw in symbols:
        sym = validate_us_ticker(raw, allow_index=allow_index)
        if sym not in seen:
            seen.add(sym)
            validated.append(sym)
    return validated
