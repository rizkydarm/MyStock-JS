"""SQLite repository for watchlists and US ticker items (watchlists.db ONLY)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings

DEFAULT_WATCHLIST_NAME = "US Core"
DEFAULT_WATCHLIST_DESCRIPTION = "Default US equities and ETFs core watchlist"
DEFAULT_WATCHLIST_SYMBOLS = ["AAPL", "MSFT", "NVDA", "SPY", "QQQ"]


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class WatchlistsRepo:
    """Repository managing watchlists and US ticker items in watchlists.db."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path: Path = self.settings.watchlists_db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._ensure_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _ensure_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS watchlist_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS watchlists (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS watchlist_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    watchlist_id INTEGER NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
                    symbol TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    sort_order INTEGER NOT NULL DEFAULT 0,
                    added_at TEXT NOT NULL,
                    UNIQUE(watchlist_id, symbol)
                );
                """
            )
            cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(watchlist_items)").fetchall()
            }
            if "sort_order" not in cols:
                conn.execute(
                    "ALTER TABLE watchlist_items ADD COLUMN sort_order INTEGER NOT NULL DEFAULT 0"
                )
                existing_rows = conn.execute(
                    "SELECT id, watchlist_id FROM watchlist_items ORDER BY watchlist_id ASC, id ASC"
                ).fetchall()
                per_wl_idx: dict[int, int] = {}
                for r in existing_rows:
                    wl_id = int(r["watchlist_id"])
                    idx = per_wl_idx.get(wl_id, 0)
                    conn.execute(
                        "UPDATE watchlist_items SET sort_order = ? WHERE id = ?",
                        (idx, r["id"]),
                    )
                    per_wl_idx[wl_id] = idx + 1

            seeded = conn.execute(
                "SELECT value FROM watchlist_meta WHERE key = 'default_seeded'"
            ).fetchone()
            count_row = conn.execute("SELECT COUNT(*) AS cnt FROM watchlists").fetchone()
            if seeded is None and count_row is not None and count_row["cnt"] == 0:
                now = _utc_now()
                cursor = conn.execute(
                    "INSERT INTO watchlists (name, description, created_at, updated_at) VALUES (?, ?, ?, ?)",
                    (DEFAULT_WATCHLIST_NAME, DEFAULT_WATCHLIST_DESCRIPTION, now, now),
                )
                watchlist_id = cursor.lastrowid
                for idx, sym in enumerate(DEFAULT_WATCHLIST_SYMBOLS):
                    conn.execute(
                        "INSERT INTO watchlist_items (watchlist_id, symbol, notes, sort_order, added_at) VALUES (?, ?, ?, ?, ?)",
                        (watchlist_id, sym, "", idx, now),
                    )
                conn.execute(
                    "INSERT OR REPLACE INTO watchlist_meta (key, value) VALUES ('default_seeded', '1')"
                )
            conn.commit()

    def _hydrate(self, conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
        items_rows = conn.execute(
            "SELECT symbol, notes, added_at, sort_order FROM watchlist_items WHERE watchlist_id = ? ORDER BY sort_order ASC, id ASC",
            (row["id"],),
        ).fetchall()
        items = [
            {
                "symbol": item["symbol"],
                "notes": item["notes"],
                "sort_order": item["sort_order"],
                "added_at": item["added_at"],
            }
            for item in items_rows
        ]
        return {
            "id": row["id"],
            "name": row["name"],
            "description": row["description"],
            "symbols": [item["symbol"] for item in items],
            "items": items,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_watchlists(self) -> list[dict[str, Any]]:
        """Return all watchlists ordered by id ascending."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM watchlists ORDER BY id ASC").fetchall()
            return [self._hydrate(conn, row) for row in rows]

    def get_watchlist(self, watchlist_id: int) -> dict[str, Any] | None:
        """Return a single watchlist by ID or None."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)).fetchone()
            if row is None:
                return None
            return self._hydrate(conn, row)

    def create_watchlist(
        self,
        name: str,
        description: str = "",
        symbols: list[str] | None = None,
    ) -> dict[str, Any]:
        """Create a new watchlist with optional initial US ticker symbols."""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Watchlist name cannot be empty")
        now = _utc_now()
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO watchlists (name, description, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (clean_name, description.strip(), now, now),
            )
            watchlist_id = int(cursor.lastrowid)
            if symbols:
                seen: set[str] = set()
                order_idx = 0
                for raw in symbols:
                    sym = str(raw).strip().upper()
                    if sym and sym not in seen:
                        seen.add(sym)
                        conn.execute(
                            """
                            INSERT OR IGNORE INTO watchlist_items (watchlist_id, symbol, notes, sort_order, added_at)
                            VALUES (?, ?, '', ?, ?)
                            """,
                            (watchlist_id, sym, order_idx, now),
                        )
                        order_idx += 1
            conn.commit()
            row = conn.execute("SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)).fetchone()
            assert row is not None
            return self._hydrate(conn, row)

    def update_watchlist(
        self,
        watchlist_id: int,
        name: str | None = None,
        description: str | None = None,
    ) -> dict[str, Any] | None:
        """Rename or update a watchlist description."""
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)
            ).fetchone()
            if existing is None:
                return None
            new_name = existing["name"] if name is None else name.strip()
            if not new_name:
                raise ValueError("Watchlist name cannot be empty")
            new_desc = existing["description"] if description is None else description.strip()
            now = _utc_now()
            conn.execute(
                "UPDATE watchlists SET name = ?, description = ?, updated_at = ? WHERE id = ?",
                (new_name, new_desc, now, watchlist_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)).fetchone()
            assert row is not None
            return self._hydrate(conn, row)

    def delete_watchlist(self, watchlist_id: int) -> bool:
        """Delete a watchlist and all of its items."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM watchlists WHERE id = ?", (watchlist_id,))
            conn.commit()
            return cursor.rowcount > 0

    def add_item(self, watchlist_id: int, symbol: str, notes: str = "") -> dict[str, Any]:
        """Add or update a US ticker inside a watchlist."""
        clean_symbol = symbol.strip().upper()
        if not clean_symbol:
            raise ValueError("Ticker symbol cannot be empty")
        now = _utc_now()
        with self._connect() as conn:
            existing = conn.execute(
                "SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)
            ).fetchone()
            if existing is None:
                raise LookupError(f"Watchlist {watchlist_id} not found")
            max_row = conn.execute(
                "SELECT COALESCE(MAX(sort_order), -1) AS max_order FROM watchlist_items WHERE watchlist_id = ?",
                (watchlist_id,),
            ).fetchone()
            next_order = int(max_row["max_order"]) + 1 if max_row is not None else 0
            conn.execute(
                """
                INSERT INTO watchlist_items (watchlist_id, symbol, notes, sort_order, added_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(watchlist_id, symbol) DO UPDATE SET notes = excluded.notes
                """,
                (watchlist_id, clean_symbol, notes.strip(), next_order, now),
            )
            conn.execute(
                "UPDATE watchlists SET updated_at = ? WHERE id = ?",
                (now, watchlist_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)).fetchone()
            assert row is not None
            return self._hydrate(conn, row)

    def reorder_items(self, watchlist_id: int, symbols: list[str]) -> dict[str, Any] | None:
        """Persist a custom display order for items inside a watchlist."""
        with self._connect() as conn:
            existing_wl = conn.execute(
                "SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)
            ).fetchone()
            if existing_wl is None:
                return None

            current_rows = conn.execute(
                "SELECT symbol FROM watchlist_items WHERE watchlist_id = ? ORDER BY sort_order ASC, id ASC",
                (watchlist_id,),
            ).fetchall()
            current_symbols = [str(r["symbol"]).upper() for r in current_rows]
            current_set = set(current_symbols)

            ordered: list[str] = []
            seen: set[str] = set()
            for raw in symbols:
                sym = str(raw).strip().upper()
                if not sym:
                    continue
                if sym not in current_set:
                    raise ValueError(f"Ticker '{sym}' is not in watchlist {watchlist_id}")
                if sym not in seen:
                    seen.add(sym)
                    ordered.append(sym)

            if not ordered:
                raise ValueError("Ordered symbols list cannot be empty")

            for sym in current_symbols:
                if sym not in seen:
                    ordered.append(sym)

            now = _utc_now()
            for idx, sym in enumerate(ordered):
                conn.execute(
                    "UPDATE watchlist_items SET sort_order = ? WHERE watchlist_id = ? AND symbol = ?",
                    (idx, watchlist_id, sym),
                )
            conn.execute(
                "UPDATE watchlists SET updated_at = ? WHERE id = ?",
                (now, watchlist_id),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM watchlists WHERE id = ?", (watchlist_id,)).fetchone()
            assert row is not None
            return self._hydrate(conn, row)

    def remove_item(self, watchlist_id: int, symbol: str) -> bool:
        """Remove a US ticker from a watchlist."""
        clean_symbol = symbol.strip().upper()
        now = _utc_now()
        with self._connect() as conn:
            cursor = conn.execute(
                "DELETE FROM watchlist_items WHERE watchlist_id = ? AND symbol = ?",
                (watchlist_id, clean_symbol),
            )
            if cursor.rowcount > 0:
                conn.execute(
                    "UPDATE watchlists SET updated_at = ? WHERE id = ?",
                    (now, watchlist_id),
                )
            conn.commit()
            return cursor.rowcount > 0
