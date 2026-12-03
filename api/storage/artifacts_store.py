"""Artifact storage under data/artifacts/ with strict path-traversal guards."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings


class ArtifactsStore:
    """Safe reader/writer for screener, research, backtest, ML, and Colab artifacts."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.artifacts_dir: Path = self.settings.artifacts_dir.resolve()
        self.artifacts_dir.mkdir(parents=True, exist_ok=True)

    def resolve_artifact_path(self, rel_path: str | Path) -> Path:
        """Resolve a relative path inside artifacts_dir, blocking any directory traversal."""
        raw = Path(rel_path)
        if raw.is_absolute():
            raise ValueError(f"Absolute artifact paths are forbidden: {rel_path}")
        if ".." in raw.parts:
            raise ValueError(f"Path traversal is forbidden in artifact path: {rel_path}")
        resolved = (self.artifacts_dir / raw).resolve()
        try:
            resolved.relative_to(self.artifacts_dir)
        except ValueError as exc:
            raise ValueError(f"Artifact path escapes artifacts directory: {rel_path}") from exc
        if resolved == self.artifacts_dir:
            raise ValueError("Artifact path must reference a file inside artifacts directory")
        return resolved

    def write_json(self, rel_path: str | Path, payload: Any) -> Path:
        """Write JSON payload to a safe relative path inside artifacts_dir."""
        target = self.resolve_artifact_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2, default=str)
        return target

    def read_json(self, rel_path: str | Path) -> Any:
        """Read JSON payload from a safe relative path inside artifacts_dir."""
        target = self.resolve_artifact_path(rel_path)
        with target.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def write_text(self, rel_path: str | Path, content: str) -> Path:
        """Write UTF-8 text (e.g. Markdown or Colab script) inside artifacts_dir."""
        target = self.resolve_artifact_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return target

    def write_bytes(self, rel_path: str | Path, content: bytes) -> Path:
        """Write binary bytes (e.g. PDF export) inside artifacts_dir."""
        target = self.resolve_artifact_path(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
        return target
