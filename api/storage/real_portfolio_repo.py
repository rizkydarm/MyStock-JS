"""Isolated SQLite repository for Real Portfolio Tracker (real_portfolio.db ONLY)."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RealPortfolioRepo:
    """Repository for manually entered or CSV-imported real holdings (tracking only)."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path: Path = self.settings.real_portfolio_db_path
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
                CREATE TABLE IF NOT EXISTS holdings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    shares REAL NOT NULL,
                    average_cost REAL NOT NULL,
                    purchase_date TEXT NOT NULL,
                    sector TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS realised_sales (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ticker TEXT NOT NULL,
                    shares_sold REAL NOT NULL,
                    sell_price REAL NOT NULL,
                    cost_basis_per_share REAL NOT NULL,
                    realised_pnl_usd REAL NOT NULL,
                    sell_date TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                """
            )
            conn.commit()

    def list_holdings(self) -> list[dict[str, Any]]:
        """Return all real holdings ordered by ticker ascending."""
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM holdings ORDER BY ticker ASC, id ASC").fetchall()
            return [dict(row) for row in rows]

    def upsert_holding(
        self,
        ticker: str,
        shares: float,
        average_cost: float,
        purchase_date: str,
        sector: str = "",
        notes: str = "",
        holding_id: int | None = None,
    ) -> dict[str, Any]:
        """Insert or update a real holding in real_portfolio.db."""
        clean_ticker = ticker.strip().upper()
        if not clean_ticker:
            raise ValueError("ticker cannot be empty")
        if shares <= 0:
            raise ValueError("shares must be positive")
        if average_cost < 0:
            raise ValueError("average_cost cannot be negative")
        now = _utc_now()
        with self._connect() as conn:
            if holding_id is not None:
                existing = conn.execute(
                    "SELECT id FROM holdings WHERE id = ?", (holding_id,)
                ).fetchone()
                if existing is None:
                    raise LookupError(f"Holding {holding_id} not found")
                conn.execute(
                    """
                    UPDATE holdings
                    SET ticker = ?, shares = ?, average_cost = ?, purchase_date = ?,
                        sector = ?, notes = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        clean_ticker,
                        float(shares),
                        float(average_cost),
                        purchase_date,
                        sector.strip(),
                        notes.strip(),
                        now,
                        holding_id,
                    ),
                )
                target_id = holding_id
            else:
                existing = conn.execute(
                    "SELECT id FROM holdings WHERE ticker = ? ORDER BY id ASC LIMIT 1",
                    (clean_ticker,),
                ).fetchone()
                if existing is not None:
                    target_id = int(existing["id"])
                    conn.execute(
                        """
                        UPDATE holdings
                        SET shares = ?, average_cost = ?, purchase_date = ?,
                            sector = ?, notes = ?, updated_at = ?
                        WHERE id = ?
                        """,
                        (
                            float(shares),
                            float(average_cost),
                            purchase_date,
                            sector.strip(),
                            notes.strip(),
                            now,
                            target_id,
                        ),
                    )
                else:
                    cursor = conn.execute(
                        """
                        INSERT INTO holdings (
                            ticker, shares, average_cost, purchase_date,
                            sector, notes, created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            clean_ticker,
                            float(shares),
                            float(average_cost),
                            purchase_date,
                            sector.strip(),
                            notes.strip(),
                            now,
                            now,
                        ),
                    )
                    target_id = int(cursor.lastrowid)
            conn.commit()
            row = conn.execute("SELECT * FROM holdings WHERE id = ?", (target_id,)).fetchone()
            assert row is not None
            return dict(row)

    def record_sale(
        self,
        ticker: str,
        shares_sold: float,
        sell_price: float,
        sell_date: str,
        notes: str = "",
    ) -> dict[str, Any]:
        """Record a manual sale against an existing holding and log realised P&L."""
        clean_ticker = ticker.strip().upper()
        if shares_sold <= 0:
            raise ValueError("shares_sold must be positive")
        if sell_price < 0:
            raise ValueError("sell_price cannot be negative")
        now = _utc_now()
        with self._connect() as conn:
            holding = conn.execute(
                "SELECT * FROM holdings WHERE ticker = ? ORDER BY id ASC LIMIT 1",
                (clean_ticker,),
            ).fetchone()
            if holding is None:
                raise LookupError(f"No holding found for ticker {clean_ticker}")
            held_shares = float(holding["shares"])
            if shares_sold > held_shares + 1e-9:
                raise ValueError(
                    f"Cannot sell {shares_sold} shares of {clean_ticker}; only {held_shares} held"
                )
            avg_cost = float(holding["average_cost"])
            realised_pnl = (float(sell_price) - avg_cost) * float(shares_sold)
            remaining = held_shares - float(shares_sold)
            if remaining <= 1e-9:
                conn.execute("DELETE FROM holdings WHERE id = ?", (holding["id"],))
            else:
                conn.execute(
                    "UPDATE holdings SET shares = ?, updated_at = ? WHERE id = ?",
                    (remaining, now, holding["id"]),
                )
            cursor = conn.execute(
                """
                INSERT INTO realised_sales (
                    ticker, shares_sold, sell_price, cost_basis_per_share,
                    realised_pnl_usd, sell_date, notes, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    clean_ticker,
                    float(shares_sold),
                    float(sell_price),
                    avg_cost,
                    realised_pnl,
                    sell_date,
                    notes.strip(),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM realised_sales WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            assert row is not None
            return dict(row)

    def delete_holding(self, holding_id: int) -> bool:
        """Delete a holding row by ID."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM holdings WHERE id = ?", (holding_id,))
            conn.commit()
            return cursor.rowcount > 0

    def list_realised_sales(self, limit: int = 100) -> list[dict[str, Any]]:
        """List recorded realised sales newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM realised_sales ORDER BY sell_date DESC, id DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(row) for row in rows]

    def import_rows(self, rows: list[dict[str, Any]], replace: bool = False) -> list[dict[str, Any]]:
        """Import multiple holding rows, optionally replacing existing holdings."""
        if replace:
            with self._connect() as conn:
                conn.execute("DELETE FROM holdings")
                conn.commit()
        imported: list[dict[str, Any]] = []
        for item in rows:
            imported.append(
                self.upsert_holding(
                    ticker=str(item["ticker"]),
                    shares=float(item["shares"]),
                    average_cost=float(item["average_cost"]),
                    purchase_date=str(item["purchase_date"]),
                    sector=str(item.get("sector", "") or ""),
                    notes=str(item.get("notes", "") or ""),
                )
            )
        return imported
