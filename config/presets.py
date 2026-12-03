"""YAML preset loaders for universe, US costs, and strategy configurations."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from config.settings import get_settings


def _config_dir() -> Path:
    return get_settings().project_root / "config"


def _load_yaml(default_filename: str, path: Path | None = None) -> dict[str, Any]:
    target = Path(path) if path is not None else (_config_dir() / default_filename)
    with target.open("r", encoding="utf-8") as handle:
        data = yaml.safe_load(handle) or {}
    if not isinstance(data, dict):
        raise ValueError(f"Expected mapping in YAML file: {target}")
    return data


def load_universe_config(path: Path | None = None) -> dict[str, Any]:
    """Load the US equity and ETF universe configuration."""
    return _load_yaml("universe.yaml", path)


def load_costs_config(path: Path | None = None) -> dict[str, Any]:
    """Load default US equity and ETF transaction cost assumptions."""
    return _load_yaml("costs.yaml", path)


def load_strategies_config(path: Path | None = None) -> dict[str, Any]:
    """Load built-in strategy preset definitions."""
    return _load_yaml("strategies.yaml", path)


def get_universe_symbols(
    asset_type: str | None = None,
    path: Path | None = None,
) -> list[str]:
    """Return ordered uppercase ticker symbols from universe.yaml."""
    universe = load_universe_config(path)
    instruments = universe.get("instruments", [])
    symbols: list[str] = []
    for item in instruments:
        if asset_type is not None and item.get("asset_type") != asset_type:
            continue
        symbol = str(item.get("symbol", "")).strip().upper()
        if symbol:
            symbols.append(symbol)
    return symbols
