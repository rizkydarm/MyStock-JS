"""Experiment run registry, confirmation holdout lock, and research report store."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings


class HoldoutSpentError(ValueError):
    """Raised when attempting a second look on a spent confirmation holdout period."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RegistryRepo:
    """SQLite repository backed by run_registry.db."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path: Path = self.settings.run_registry_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    run_type TEXT NOT NULL,
                    name TEXT NOT NULL,
                    config_hash TEXT NOT NULL,
                    data_version TEXT NOT NULL DEFAULT '',
                    code_version TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'completed',
                    config_json TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    artifact_path TEXT NOT NULL DEFAULT '',
                    holdout_used INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS holdout_locks (
                    holdout_key TEXT PRIMARY KEY,
                    first_run_id TEXT NOT NULL,
                    config_hash TEXT NOT NULL,
                    holdout_start TEXT NOT NULL DEFAULT '',
                    locked_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS research_reports (
                    report_id TEXT PRIMARY KEY,
                    symbol_or_topic TEXT NOT NULL,
                    question TEXT NOT NULL DEFAULT '',
                    skill TEXT NOT NULL DEFAULT '',
                    summary TEXT NOT NULL DEFAULT '',
                    citations_json TEXT NOT NULL DEFAULT '[]',
                    md_path TEXT NOT NULL DEFAULT '',
                    pdf_path TEXT NOT NULL DEFAULT '',
                    report_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()

    @staticmethod
    def canonical_config_hash(config: dict[str, Any]) -> str:
        """Compute deterministic SHA-256 hex digest of a configuration dictionary."""
        canonical = json.dumps(config, sort_keys=True, separators=(",", ":"), default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _row_to_run(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "run_id": row["run_id"],
            "run_type": row["run_type"],
            "name": row["name"],
            "config_hash": row["config_hash"],
            "data_version": row["data_version"],
            "code_version": row["code_version"],
            "status": row["status"],
            "config": json.loads(row["config_json"] or "{}"),
            "metrics": json.loads(row["metrics_json"] or "{}"),
            "artifact_path": row["artifact_path"],
            "holdout_used": bool(row["holdout_used"]),
            "created_at": row["created_at"],
        }

    def register_run(
        self,
        run_id: str | None = None,
        run_type: str = "backtest",
        name: str = "",
        config: dict[str, Any] | None = None,
        metrics: dict[str, Any] | None = None,
        artifact_path: str = "",
        data_version: str = "",
        code_version: str = "",
        status: str = "completed",
        holdout_used: bool = False,
        config_hash: str | None = None,
    ) -> dict[str, Any]:
        """Record an immutable experiment run in run_registry.db."""
        cfg = config or {}
        met = metrics or {}
        resolved_run_id = run_id or f"{run_type}-{uuid.uuid4().hex[:12]}"
        resolved_hash = config_hash or self.canonical_config_hash(cfg)
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO runs (
                    run_id, run_type, name, config_hash, data_version, code_version,
                    status, config_json, metrics_json, artifact_path, holdout_used, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    resolved_run_id,
                    run_type,
                    name or resolved_run_id,
                    resolved_hash,
                    data_version,
                    code_version,
                    status,
                    json.dumps(cfg, sort_keys=True, default=str),
                    json.dumps(met, sort_keys=True, default=str),
                    artifact_path,
                    1 if holdout_used else 0,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM runs WHERE run_id = ?", (resolved_run_id,)
            ).fetchone()
            assert row is not None
            return self._row_to_run(row)

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        """Fetch a registered run by run_id."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
            if row is None:
                return None
            return self._row_to_run(row)

    def list_runs(self, run_type: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        """List registered runs, optionally filtered by run_type, newest first."""
        with self._connect() as conn:
            if run_type is not None:
                rows = conn.execute(
                    "SELECT * FROM runs WHERE run_type = ? ORDER BY created_at DESC LIMIT ?",
                    (run_type, limit),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM runs ORDER BY created_at DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            return [self._row_to_run(row) for row in rows]

    def is_holdout_spent(self, holdout_key: str) -> bool:
        """Return True if the confirmation holdout key has already been evaluated."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT holdout_key FROM holdout_locks WHERE holdout_key = ?",
                (holdout_key,),
            ).fetchone()
            return row is not None

    def check_and_lock_holdout(
        self,
        holdout_key: str,
        run_id: str,
        config: dict[str, Any] | None = None,
        holdout_start: str = "",
    ) -> dict[str, Any]:
        """Enforce single-use confirmation holdout; raise HoldoutSpentError on second look."""
        cfg_hash = self.canonical_config_hash(config or {})
        now = _utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM holdout_locks WHERE holdout_key = ?",
                (holdout_key,),
            ).fetchone()
            if existing is not None:
                raise HoldoutSpentError(
                    f"Confirmation holdout '{holdout_key}' was already spent on run "
                    f"'{existing['first_run_id']}' at {existing['locked_at']}. "
                    "Second looks on a spent holdout are prohibited."
                )
            conn.execute(
                """
                INSERT INTO holdout_locks (
                    holdout_key, first_run_id, config_hash, holdout_start, locked_at
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (holdout_key, run_id, cfg_hash, holdout_start, now),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM holdout_locks WHERE holdout_key = ?",
                (holdout_key,),
            ).fetchone()
            assert row is not None
            return dict(row)

    def _row_to_report(self, row: sqlite3.Row) -> dict[str, Any]:
        report_data = json.loads(row["report_json"] or "{}")
        return {
            "report_id": row["report_id"],
            "symbol_or_topic": row["symbol_or_topic"],
            "question": row["question"],
            "skill": row["skill"],
            "summary": row["summary"],
            "citations": json.loads(row["citations_json"] or "[]"),
            "md_path": row["md_path"],
            "pdf_path": row["pdf_path"],
            "report_data": report_data,
            "created_at": row["created_at"],
        }

    def save_research_report(
        self,
        report_id: str,
        symbol_or_topic: str,
        question: str = "",
        skill: str = "",
        summary: str = "",
        citations: list[dict[str, Any]] | None = None,
        md_path: str = "",
        pdf_path: str = "",
        report_data: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Store research report metadata and citations in run_registry.db."""
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO research_reports (
                    report_id, symbol_or_topic, question, skill, summary,
                    citations_json, md_path, pdf_path, report_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    report_id,
                    symbol_or_topic,
                    question,
                    skill,
                    summary,
                    json.dumps(citations or [], default=str),
                    md_path,
                    pdf_path,
                    json.dumps(report_data or {}, default=str),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM research_reports WHERE report_id = ?",
                (report_id,),
            ).fetchone()
            assert row is not None
            return self._row_to_report(row)

    def list_research_reports(self, limit: int = 50) -> list[dict[str, Any]]:
        """List stored research reports newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM research_reports ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [self._row_to_report(row) for row in rows]

    def get_research_report(self, report_id: str) -> dict[str, Any] | None:
        """Fetch a single research report by report_id."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM research_reports WHERE report_id = ?",
                (report_id,),
            ).fetchone()
            if row is None:
                return None
            return self._row_to_report(row)
