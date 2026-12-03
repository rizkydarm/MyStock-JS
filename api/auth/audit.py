"""Audit logger persisted to isolated data/db/audit_log.db."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class AuditLogger:
    """Append-only audit trail for agent-tool calls and security rejections."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path: Path = self.settings.audit_log_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS audit_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    action TEXT NOT NULL,
                    endpoint TEXT NOT NULL,
                    status TEXT NOT NULL,
                    detail_json TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            conn.commit()

    def log(
        self,
        actor: str,
        action: str,
        endpoint: str,
        status: str,
        detail: dict[str, Any] | None = None,
    ) -> int:
        """Record an audit entry and return the inserted row id."""
        now = _utc_now()
        payload = json.dumps(detail or {}, sort_keys=True, default=str)
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO audit_log (timestamp, actor, action, endpoint, status, detail_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (now, actor, action, endpoint, status, payload),
            )
            conn.commit()
            return int(cursor.lastrowid)

    def list_recent(self, limit: int = 50) -> list[dict[str, Any]]:
        """Return recent audit entries newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM audit_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        results: list[dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "id": row["id"],
                    "timestamp": row["timestamp"],
                    "actor": row["actor"],
                    "action": row["action"],
                    "endpoint": row["endpoint"],
                    "status": row["status"],
                    "detail": json.loads(row["detail_json"] or "{}"),
                }
            )
        return results
