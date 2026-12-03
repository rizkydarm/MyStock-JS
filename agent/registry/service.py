"""Experiment registry service wrapping RegistryRepo with holdout enforcement."""

from __future__ import annotations

import subprocess
from typing import Any

from api.storage.artifacts_store import ArtifactsStore
from api.storage.registry_repo import HoldoutSpentError, RegistryRepo
from config.settings import Settings, get_settings

_SECRET_SUBSTRINGS = ("secret", "token", "password", "api_key", "apikey")


def sanitize_config(config: dict[str, Any]) -> dict[str, Any]:
    """Recursively redact sensitive keys before hashing or persisting experiment configs."""
    cleaned: dict[str, Any] = {}
    for key, val in config.items():
        key_l = str(key).lower()
        if any(s in key_l for s in _SECRET_SUBSTRINGS):
            continue
        if isinstance(val, dict):
            cleaned[key] = sanitize_config(val)
        else:
            cleaned[key] = val
    return cleaned


def _detect_code_version(settings: Settings) -> str:
    """Return short git commit hash when available, else static fallback version."""
    try:
        out = subprocess.check_output(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=settings.project_root,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2,
        ).strip()
        if out:
            return out
    except Exception:
        pass
    return "v1-local"


class ExperimentRegistry:
    """Content-addressed experiment registry with single-use confirmation holdout lock."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.repo = RegistryRepo(self.settings)
        self.artifacts = ArtifactsStore(self.settings)

    def canonical_config_hash(self, config: dict[str, Any]) -> str:
        """Compute deterministic SHA-256 hash of a sanitized config dict."""
        return self.repo.canonical_config_hash(sanitize_config(config))

    def is_holdout_spent(self, holdout_key: str) -> bool:
        """Return True if the confirmation holdout key has already been consumed."""
        return self.repo.is_holdout_spent(holdout_key)

    def enforce_holdout_lock(
        self,
        holdout_key: str,
        run_id: str,
        config: dict[str, Any] | None = None,
        holdout_start: str = "",
    ) -> dict[str, Any]:
        """Lock confirmation holdout on first use; raise HoldoutSpentError on second look."""
        safe_cfg = sanitize_config(config or {})
        return self.repo.check_and_lock_holdout(
            holdout_key=holdout_key,
            run_id=run_id,
            config=safe_cfg,
            holdout_start=holdout_start,
        )

    def register_run(
        self,
        run_id: str | None = None,
        run_type: str = "backtest",
        name: str = "",
        config: dict[str, Any] | None = None,
        metrics: dict[str, Any] | None = None,
        artifact_path: str = "",
        data_version: str = "",
        code_version: str | None = None,
        status: str = "completed",
        holdout_used: bool = False,
    ) -> dict[str, Any]:
        """Register an immutable experiment run with sanitized config and provenance."""
        safe_cfg = sanitize_config(config or {})
        cfg_hash = self.canonical_config_hash(safe_cfg)
        resolved_code_version = code_version or _detect_code_version(self.settings)
        return self.repo.register_run(
            run_id=run_id,
            run_type=run_type,
            name=name,
            config=safe_cfg,
            metrics=metrics or {},
            artifact_path=artifact_path,
            data_version=data_version,
            code_version=resolved_code_version,
            status=status,
            holdout_used=holdout_used,
            config_hash=cfg_hash,
        )

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        """Retrieve a registered experiment run by ID."""
        return self.repo.get_run(run_id)

    def list_runs(self, run_type: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """List registered runs newest first."""
        return self.repo.list_runs(run_type=run_type, limit=limit)
