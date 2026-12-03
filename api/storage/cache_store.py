"""Local JSON TTL cache with last-known-good fallback."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings


class CacheStore:
    """File-backed TTL cache stored under data/cache/."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.cache_dir: Path = self.settings.cache_dir
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _entry_path(self, key: str) -> Path:
        digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
        return self.cache_dir / f"{digest}.json"

    def _read_entry(self, key: str) -> dict[str, Any] | None:
        path = self._entry_path(key)
        if not path.exists():
            return None
        try:
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, dict) else None
        except (OSError, json.JSONDecodeError):
            return None

    def get(self, key: str, max_age_seconds: int | None = None) -> Any | None:
        """Return cached value if present and within TTL, otherwise None."""
        entry = self._read_entry(key)
        if entry is None:
            return None
        stored_at = float(entry.get("stored_at", 0.0))
        entry_ttl = entry.get("ttl_seconds")
        ttl = (
            max_age_seconds
            if max_age_seconds is not None
            else (
                int(entry_ttl)
                if entry_ttl is not None
                else int(self.settings.cache_ttl_seconds)
            )
        )
        if ttl <= 0 or (time.time() - stored_at) > ttl:
            return None
        return entry.get("value")

    def get_last_known_good(self, key: str) -> Any | None:
        """Return cached value regardless of TTL expiration for fallback resilience."""
        entry = self._read_entry(key)
        if entry is None:
            return None
        return entry.get("value")

    def set(self, key: str, value: Any, ttl_seconds: int | None = None) -> Path:
        """Atomically persist a JSON-serializable value into the TTL cache."""
        target = self._entry_path(key)
        payload = {
            "key": key,
            "stored_at": time.time(),
            "ttl_seconds": (
                int(ttl_seconds)
                if ttl_seconds is not None
                else int(self.settings.cache_ttl_seconds)
            ),
            "value": value,
        }
        fd, tmp_name = tempfile.mkstemp(dir=self.cache_dir, prefix=".tmp_cache_", suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, default=str)
            os.replace(tmp_name, target)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise
        return target
