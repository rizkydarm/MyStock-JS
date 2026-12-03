"""Parquet storage for Yahoo Finance daily OHLCV series."""

from __future__ import annotations

import os
import tempfile
from datetime import date
from pathlib import Path

import pandas as pd

from config.settings import Settings, get_settings


def _encode_symbol(symbol: str) -> str:
    return symbol.strip().upper().replace("^", "_IDX_").replace("/", "_")


def _decode_symbol(stem: str) -> str:
    if stem.startswith("_IDX_"):
        return "^" + stem[len("_IDX_") :]
    return stem


class ParquetStore:
    """Read and write per-symbol daily OHLCV Parquet datasets."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.parquet_dir: Path = self.settings.parquet_dir
        self.parquet_dir.mkdir(parents=True, exist_ok=True)

    def _path_for(self, symbol: str) -> Path:
        return self.parquet_dir / f"{_encode_symbol(symbol)}.parquet"

    def save_ohlcv(self, symbol: str, df: pd.DataFrame, merge: bool = True) -> Path:
        """Persist normalized OHLCV DataFrame to Parquet, deduplicating on date."""
        path = self._path_for(symbol)
        frame = df.copy()
        if "date" in frame.columns:
            frame["date"] = pd.to_datetime(frame["date"]).dt.tz_localize(None)
        if merge and path.exists():
            existing = pd.read_parquet(path)
            if "date" in existing.columns:
                existing["date"] = pd.to_datetime(existing["date"]).dt.tz_localize(None)
            frame = pd.concat([existing, frame], ignore_index=True)
        if "date" in frame.columns:
            frame = frame.drop_duplicates(subset=["date"], keep="last").sort_values("date")
        frame = frame.reset_index(drop=True)
        fd, tmp_name = tempfile.mkstemp(dir=self.parquet_dir, prefix=".tmp_pq_", suffix=".parquet")
        os.close(fd)
        try:
            frame.to_parquet(tmp_name, index=False, engine="pyarrow")
            os.replace(tmp_name, path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return path

    def get_last_cached_date(self, symbol: str) -> date | None:
        """Return the latest cached NYSE trading date from Parquet without loading OHLCV columns."""
        path = self._path_for(symbol)
        if not path.exists():
            return None
        frame = pd.read_parquet(path, columns=["date"], engine="pyarrow")
        if frame.empty or "date" not in frame.columns:
            return None
        parsed = pd.to_datetime(frame["date"], errors="coerce").dropna()
        if parsed.empty:
            return None
        return parsed.max().date()

    def load_ohlcv(
        self,
        symbol: str,
        start: str | pd.Timestamp | None = None,
        end: str | pd.Timestamp | None = None,
    ) -> pd.DataFrame | None:
        """Load cached OHLCV DataFrame for a symbol, optionally sliced by date range."""
        path = self._path_for(symbol)
        if not path.exists():
            return None
        frame = pd.read_parquet(path, engine="pyarrow")
        if "date" in frame.columns:
            frame["date"] = pd.to_datetime(frame["date"]).dt.tz_localize(None)
            if start is not None:
                start_ts = pd.Timestamp(start).tz_localize(None)
                frame = frame[frame["date"] >= start_ts]
            if end is not None:
                end_ts = pd.Timestamp(end).tz_localize(None)
                frame = frame[frame["date"] <= end_ts]
            frame = frame.sort_values("date").reset_index(drop=True)
        return frame

    def list_cached_symbols(self) -> list[str]:
        """List all ticker symbols currently stored as Parquet files."""
        symbols: list[str] = []
        for path in sorted(self.parquet_dir.glob("*.parquet")):
            symbols.append(_decode_symbol(path.stem))
        return symbols
