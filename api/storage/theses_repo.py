"""Isolated SQLite repository for Investment Thesis Tracking (theses.db ONLY)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings

VALID_THESIS_STATUSES: tuple[str, ...] = ("IDEA", "ENTRY_READY", "ACTIVE", "CLOSED")
VALID_CONVICTIONS: tuple[str, ...] = ("low", "medium", "high")


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _normalize_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [line.strip() for line in value.splitlines() if line.strip()]
    if isinstance(value, (list, tuple)):
        return [str(v).strip() for v in value if str(v).strip()]
    return [str(value).strip()] if str(value).strip() else []


class ThesesRepo:
    """Repository managing investment thesis lifecycles in isolated data/db/theses.db."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path: Path = self.settings.theses_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS theses (
                    thesis_id TEXT PRIMARY KEY,
                    symbol_or_topic TEXT NOT NULL,
                    title TEXT NOT NULL,
                    thesis_type TEXT NOT NULL DEFAULT 'equity',
                    status TEXT NOT NULL DEFAULT 'IDEA',
                    conviction TEXT NOT NULL DEFAULT 'medium',
                    summary TEXT NOT NULL DEFAULT '',
                    entry_criteria_json TEXT NOT NULL DEFAULT '[]',
                    invalidation_triggers_json TEXT NOT NULL DEFAULT '[]',
                    catalysts_json TEXT NOT NULL DEFAULT '[]',
                    target_price REAL,
                    stop_price REAL,
                    review_due_date TEXT NOT NULL DEFAULT '',
                    linked_report_ids_json TEXT NOT NULL DEFAULT '[]',
                    outcome_notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS thesis_events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    thesis_id TEXT NOT NULL REFERENCES theses(thesis_id) ON DELETE CASCADE,
                    event_type TEXT NOT NULL,
                    from_status TEXT NOT NULL DEFAULT '',
                    to_status TEXT NOT NULL DEFAULT '',
                    note TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()

    def _row_to_thesis(self, row: sqlite3.Row, events: list[dict[str, Any]] | None = None) -> dict[str, Any]:
        item = {
            "thesis_id": row["thesis_id"],
            "symbol_or_topic": row["symbol_or_topic"],
            "title": row["title"],
            "thesis_type": row["thesis_type"],
            "status": row["status"],
            "conviction": row["conviction"],
            "summary": row["summary"],
            "entry_criteria": json.loads(row["entry_criteria_json"] or "[]"),
            "invalidation_triggers": json.loads(row["invalidation_triggers_json"] or "[]"),
            "catalysts": json.loads(row["catalysts_json"] or "[]"),
            "target_price": float(row["target_price"]) if row["target_price"] is not None else None,
            "stop_price": float(row["stop_price"]) if row["stop_price"] is not None else None,
            "review_due_date": row["review_due_date"],
            "linked_report_ids": json.loads(row["linked_report_ids_json"] or "[]"),
            "outcome_notes": row["outcome_notes"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        if events is not None:
            item["events"] = events
        return item

    def create_thesis(
        self,
        symbol_or_topic: str,
        title: str,
        thesis_type: str = "equity",
        status: str = "IDEA",
        conviction: str = "medium",
        summary: str = "",
        entry_criteria: list[str] | str | None = None,
        invalidation_triggers: list[str] | str | None = None,
        catalysts: list[str] | str | None = None,
        target_price: float | None = None,
        stop_price: float | None = None,
        review_due_date: str = "",
        linked_report_ids: list[str] | str | None = None,
        outcome_notes: str = "",
    ) -> dict[str, Any]:
        """Create a new investment thesis in IDEA/ENTRY_READY/ACTIVE/CLOSED state."""
        clean_sym = str(symbol_or_topic or "").strip()
        clean_title = str(title or "").strip()
        if not clean_sym:
            raise ValueError("symbol_or_topic cannot be empty")
        if not clean_title:
            raise ValueError("title cannot be empty")

        norm_status = str(status or "IDEA").strip().upper()
        if norm_status not in VALID_THESIS_STATUSES:
            raise ValueError(f"Invalid thesis status {status!r}; expected one of {VALID_THESIS_STATUSES}")

        norm_conviction = str(conviction or "medium").strip().lower()
        if norm_conviction not in VALID_CONVICTIONS:
            raise ValueError(f"Invalid conviction {conviction!r}; expected one of {VALID_CONVICTIONS}")

        thesis_id = f"ths-{uuid.uuid4().hex[:12]}"
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO theses (
                    thesis_id, symbol_or_topic, title, thesis_type, status, conviction,
                    summary, entry_criteria_json, invalidation_triggers_json, catalysts_json,
                    target_price, stop_price, review_due_date, linked_report_ids_json,
                    outcome_notes, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    thesis_id,
                    clean_sym,
                    clean_title,
                    str(thesis_type or "equity").strip().lower(),
                    norm_status,
                    norm_conviction,
                    str(summary or "").strip(),
                    json.dumps(_normalize_list(entry_criteria)),
                    json.dumps(_normalize_list(invalidation_triggers)),
                    json.dumps(_normalize_list(catalysts)),
                    float(target_price) if target_price is not None else None,
                    float(stop_price) if stop_price is not None else None,
                    str(review_due_date or "").strip(),
                    json.dumps(_normalize_list(linked_report_ids)),
                    str(outcome_notes or "").strip(),
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO thesis_events (thesis_id, event_type, from_status, to_status, note, created_at)
                VALUES (?, 'created', '', ?, ?, ?)
                """,
                (thesis_id, norm_status, "Thesis created", now),
            )
            conn.commit()
        created = self.get_thesis(thesis_id)
        assert created is not None
        return created

    def get_thesis(self, thesis_id: str) -> dict[str, Any] | None:
        """Return a thesis and its full transition/review event timeline."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM theses WHERE thesis_id = ?", (thesis_id,)).fetchone()
            if row is None:
                return None
            ev_rows = conn.execute(
                "SELECT id, event_type, from_status, to_status, note, created_at FROM thesis_events WHERE thesis_id = ? ORDER BY id DESC",
                (thesis_id,),
            ).fetchall()
            events = [dict(r) for r in ev_rows]
            return self._row_to_thesis(row, events=events)

    def list_theses(
        self,
        status: str | None = None,
        symbol: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        """List stored theses filtered optionally by status or symbol_or_topic."""
        clauses: list[str] = []
        params: list[Any] = []
        if status:
            norm_status = status.strip().upper()
            if norm_status not in VALID_THESIS_STATUSES:
                raise ValueError(f"Invalid thesis status filter: {status!r}")
            clauses.append("status = ?")
            params.append(norm_status)
        if symbol:
            clauses.append("UPPER(symbol_or_topic) = ?")
            params.append(symbol.strip().upper())

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM theses {where_sql} ORDER BY updated_at DESC LIMIT ?"
        params.append(int(limit))
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
            return [self._row_to_thesis(row) for row in rows]

    def update_thesis(self, thesis_id: str, **fields: Any) -> dict[str, Any]:
        """Update editable fields on an existing thesis without changing status directly."""
        existing = self.get_thesis(thesis_id)
        if existing is None:
            raise LookupError(f"Thesis '{thesis_id}' not found")

        updates: dict[str, Any] = {}
        if "title" in fields and fields["title"] is not None:
            t = str(fields["title"]).strip()
            if not t:
                raise ValueError("title cannot be empty")
            updates["title"] = t
        if "thesis_type" in fields and fields["thesis_type"] is not None:
            updates["thesis_type"] = str(fields["thesis_type"]).strip().lower()
        if "conviction" in fields and fields["conviction"] is not None:
            conv = str(fields["conviction"]).strip().lower()
            if conv not in VALID_CONVICTIONS:
                raise ValueError(f"Invalid conviction {conv!r}")
            updates["conviction"] = conv
        if "summary" in fields and fields["summary"] is not None:
            updates["summary"] = str(fields["summary"]).strip()
        if "entry_criteria" in fields:
            updates["entry_criteria_json"] = json.dumps(_normalize_list(fields["entry_criteria"]))
        if "invalidation_triggers" in fields:
            updates["invalidation_triggers_json"] = json.dumps(_normalize_list(fields["invalidation_triggers"]))
        if "catalysts" in fields:
            updates["catalysts_json"] = json.dumps(_normalize_list(fields["catalysts"]))
        if "linked_report_ids" in fields:
            updates["linked_report_ids_json"] = json.dumps(_normalize_list(fields["linked_report_ids"]))
        if "target_price" in fields:
            updates["target_price"] = float(fields["target_price"]) if fields["target_price"] is not None else None
        if "stop_price" in fields:
            updates["stop_price"] = float(fields["stop_price"]) if fields["stop_price"] is not None else None
        if "review_due_date" in fields and fields["review_due_date"] is not None:
            updates["review_due_date"] = str(fields["review_due_date"]).strip()
        if "outcome_notes" in fields and fields["outcome_notes"] is not None:
            updates["outcome_notes"] = str(fields["outcome_notes"]).strip()

        now = _utc_now()
        if updates:
            updates["updated_at"] = now
            set_sql = ", ".join(f"{k} = ?" for k in updates)
            vals = list(updates.values()) + [thesis_id]
            with self._connect() as conn:
                conn.execute(f"UPDATE theses SET {set_sql} WHERE thesis_id = ?", vals)
                conn.execute(
                    """
                    INSERT INTO thesis_events (thesis_id, event_type, from_status, to_status, note, created_at)
                    VALUES (?, 'updated', ?, ?, ?, ?)
                    """,
                    (thesis_id, existing["status"], existing["status"], str(fields.get("note") or "Fields updated"), now),
                )
                conn.commit()
        updated = self.get_thesis(thesis_id)
        assert updated is not None
        return updated

    def transition_status(
        self,
        thesis_id: str,
        new_status: str,
        note: str = "",
        outcome_notes: str | None = None,
    ) -> dict[str, Any]:
        """Transition thesis lifecycle state (IDEA -> ENTRY_READY -> ACTIVE -> CLOSED) with event log."""
        existing = self.get_thesis(thesis_id)
        if existing is None:
            raise LookupError(f"Thesis '{thesis_id}' not found")

        target = str(new_status or "").strip().upper()
        if target not in VALID_THESIS_STATUSES:
            raise ValueError(f"Invalid thesis status {new_status!r}; expected one of {VALID_THESIS_STATUSES}")

        now = _utc_now()
        with self._connect() as conn:
            if outcome_notes is not None:
                conn.execute(
                    "UPDATE theses SET status = ?, outcome_notes = ?, updated_at = ? WHERE thesis_id = ?",
                    (target, str(outcome_notes).strip(), now, thesis_id),
                )
            else:
                conn.execute(
                    "UPDATE theses SET status = ?, updated_at = ? WHERE thesis_id = ?",
                    (target, now, thesis_id),
                )
            conn.execute(
                """
                INSERT INTO thesis_events (thesis_id, event_type, from_status, to_status, note, created_at)
                VALUES (?, 'transition', ?, ?, ?, ?)
                """,
                (thesis_id, existing["status"], target, str(note or f"Transitioned to {target}").strip(), now),
            )
            conn.commit()
        updated = self.get_thesis(thesis_id)
        assert updated is not None
        return updated

    def delete_thesis(self, thesis_id: str) -> dict[str, Any]:
        """Delete a thesis by ID."""
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM theses WHERE thesis_id = ?", (thesis_id,))
            conn.commit()
            return {"thesis_id": thesis_id, "deleted": cur.rowcount > 0}
