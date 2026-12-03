"""Isolated SQLite repository for $100/month DCA paper trading (paper_dca.db ONLY)."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PaperDcaRepo:
    """Repository for the virtual DCA ledger starting from $0.00 balance."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.db_path: Path = self.settings.paper_dca_db_path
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
                CREATE TABLE IF NOT EXISTS dca_config (
                    id INTEGER PRIMARY KEY CHECK (id = 1),
                    monthly_contribution_usd REAL NOT NULL DEFAULT 100.0,
                    contribution_day INTEGER NOT NULL DEFAULT 1,
                    target_weights_json TEXT NOT NULL DEFAULT '{"SPY": 1.0}',
                    kill_switch_active INTEGER NOT NULL DEFAULT 0,
                    kill_switch_reason TEXT NOT NULL DEFAULT '',
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dca_contributions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    contribution_date TEXT NOT NULL,
                    amount_usd REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'completed',
                    notes TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dca_trades (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trade_date TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    side TEXT NOT NULL DEFAULT 'BUY',
                    shares REAL NOT NULL,
                    price_usd REAL NOT NULL,
                    notional_usd REAL NOT NULL,
                    cost_usd REAL NOT NULL DEFAULT 0.0,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dca_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    snapshot_date TEXT NOT NULL,
                    cash_usd REAL NOT NULL,
                    holdings_value_usd REAL NOT NULL,
                    total_value_usd REAL NOT NULL,
                    total_contributed_usd REAL NOT NULL,
                    unrealised_pnl_usd REAL NOT NULL,
                    positions_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS dca_replays (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    replay_id TEXT NOT NULL UNIQUE,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    monthly_contribution_usd REAL NOT NULL,
                    contribution_day INTEGER NOT NULL,
                    target_weights_json TEXT NOT NULL,
                    total_contributed_usd REAL NOT NULL,
                    final_value_usd REAL NOT NULL,
                    total_return_pct REAL NOT NULL,
                    summary_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            existing = conn.execute("SELECT id FROM dca_config WHERE id = 1").fetchone()
            if existing is None:
                conn.execute(
                    """
                    INSERT INTO dca_config (
                        id, monthly_contribution_usd, contribution_day,
                        target_weights_json, kill_switch_active, kill_switch_reason, updated_at
                    ) VALUES (1, ?, ?, ?, 0, '', ?)
                    """,
                    (
                        float(self.settings.default_dca_monthly_usd),
                        int(self.settings.default_dca_day_of_month),
                        json.dumps({"SPY": 1.0}),
                        _utc_now(),
                    ),
                )
            conn.commit()

    def _row_to_config(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "monthly_contribution_usd": float(row["monthly_contribution_usd"]),
            "contribution_day": int(row["contribution_day"]),
            "target_weights": json.loads(row["target_weights_json"] or "{}"),
            "kill_switch_active": bool(row["kill_switch_active"]),
            "kill_switch_reason": row["kill_switch_reason"],
            "updated_at": row["updated_at"],
        }

    def get_config(self) -> dict[str, Any]:
        """Return current DCA schedule and kill-switch configuration."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM dca_config WHERE id = 1").fetchone()
            assert row is not None
            return self._row_to_config(row)

    def save_config(
        self,
        monthly_contribution_usd: float,
        contribution_day: int,
        target_weights: dict[str, float],
    ) -> dict[str, Any]:
        """Persist updated DCA monthly amount, contribution day, and target weights."""
        if monthly_contribution_usd <= 0:
            raise ValueError("monthly_contribution_usd must be positive")
        if not 1 <= int(contribution_day) <= 28:
            raise ValueError("contribution_day must be between 1 and 28")
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE dca_config
                SET monthly_contribution_usd = ?,
                    contribution_day = ?,
                    target_weights_json = ?,
                    updated_at = ?
                WHERE id = 1
                """,
                (
                    float(monthly_contribution_usd),
                    int(contribution_day),
                    json.dumps(target_weights, sort_keys=True),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM dca_config WHERE id = 1").fetchone()
            assert row is not None
            return self._row_to_config(row)

    def set_kill_switch(self, active: bool, reason: str = "") -> dict[str, Any]:
        """Enable or disable the DCA paper-trading kill switch."""
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE dca_config
                SET kill_switch_active = ?, kill_switch_reason = ?, updated_at = ?
                WHERE id = 1
                """,
                (1 if active else 0, reason.strip(), now),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM dca_config WHERE id = 1").fetchone()
            assert row is not None
            return self._row_to_config(row)

    def record_contribution(
        self,
        contribution_date: str,
        amount_usd: float,
        status: str = "completed",
        notes: str = "",
    ) -> dict[str, Any]:
        """Record a virtual USD contribution into the DCA ledger."""
        if amount_usd <= 0:
            raise ValueError("Contribution amount_usd must be positive")
        now = _utc_now()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO dca_contributions (contribution_date, amount_usd, status, notes, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (contribution_date, float(amount_usd), status, notes.strip(), now),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM dca_contributions WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            assert row is not None
            return dict(row)

    def record_trade(
        self,
        trade_date: str,
        symbol: str,
        shares: float,
        price_usd: float,
        notional_usd: float,
        cost_usd: float = 0.0,
        side: str = "BUY",
    ) -> dict[str, Any]:
        """Record a virtual fractional/whole share trade in the DCA ledger."""
        if shares <= 0 or price_usd <= 0 or notional_usd <= 0:
            raise ValueError("Trade shares, price_usd, and notional_usd must be positive")
        now = _utc_now()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO dca_trades (
                    trade_date, symbol, side, shares, price_usd, notional_usd, cost_usd, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trade_date,
                    symbol.strip().upper(),
                    side.strip().upper(),
                    float(shares),
                    float(price_usd),
                    float(notional_usd),
                    float(cost_usd),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM dca_trades WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            assert row is not None
            return dict(row)

    def save_snapshot(
        self,
        snapshot_date: str,
        cash_usd: float,
        holdings_value_usd: float,
        total_value_usd: float,
        total_contributed_usd: float,
        unrealised_pnl_usd: float,
        positions: list[dict[str, Any]] | dict[str, Any],
    ) -> dict[str, Any]:
        """Persist a point-in-time valuation snapshot of the virtual DCA portfolio."""
        now = _utc_now()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO dca_snapshots (
                    snapshot_date, cash_usd, holdings_value_usd, total_value_usd,
                    total_contributed_usd, unrealised_pnl_usd, positions_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    snapshot_date,
                    float(cash_usd),
                    float(holdings_value_usd),
                    float(total_value_usd),
                    float(total_contributed_usd),
                    float(unrealised_pnl_usd),
                    json.dumps(positions),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM dca_snapshots WHERE id = ?", (cursor.lastrowid,)
            ).fetchone()
            assert row is not None
            data = dict(row)
            data["positions"] = json.loads(data.pop("positions_json"))
            return data

    def save_replay_result(
        self,
        replay_id: str,
        start_date: str,
        end_date: str,
        monthly_contribution_usd: float,
        contribution_day: int,
        target_weights: dict[str, float],
        total_contributed_usd: float,
        final_value_usd: float,
        total_return_pct: float,
        summary: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist an accelerated historical DCA replay summary."""
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO dca_replays (
                    replay_id, start_date, end_date, monthly_contribution_usd,
                    contribution_day, target_weights_json, total_contributed_usd,
                    final_value_usd, total_return_pct, summary_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    replay_id,
                    start_date,
                    end_date,
                    float(monthly_contribution_usd),
                    int(contribution_day),
                    json.dumps(target_weights, sort_keys=True),
                    float(total_contributed_usd),
                    float(final_value_usd),
                    float(total_return_pct),
                    json.dumps(summary),
                    now,
                ),
            )
            conn.commit()
            row = conn.execute(
                "SELECT * FROM dca_replays WHERE replay_id = ?", (replay_id,)
            ).fetchone()
            assert row is not None
            return self._row_to_replay(row)

    def _row_to_replay(self, row: sqlite3.Row) -> dict[str, Any]:
        return {
            "replay_id": row["replay_id"],
            "start_date": row["start_date"],
            "end_date": row["end_date"],
            "monthly_contribution_usd": float(row["monthly_contribution_usd"]),
            "contribution_day": int(row["contribution_day"]),
            "target_weights": json.loads(row["target_weights_json"] or "{}"),
            "total_contributed_usd": float(row["total_contributed_usd"]),
            "final_value_usd": float(row["final_value_usd"]),
            "total_return_pct": float(row["total_return_pct"]),
            "summary": json.loads(row["summary_json"] or "{}"),
            "created_at": row["created_at"],
        }

    def list_replays(self, limit: int = 20) -> list[dict[str, Any]]:
        """List stored historical DCA replay runs newest first."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM dca_replays ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [self._row_to_replay(row) for row in rows]

    def get_raw_ledger(self) -> dict[str, Any]:
        """Return complete raw DCA ledger records for engine valuation."""
        with self._connect() as conn:
            config_row = conn.execute("SELECT * FROM dca_config WHERE id = 1").fetchone()
            assert config_row is not None
            contributions = [
                dict(row)
                for row in conn.execute(
                    "SELECT * FROM dca_contributions ORDER BY contribution_date ASC, id ASC"
                ).fetchall()
            ]
            trades = [
                dict(row)
                for row in conn.execute(
                    "SELECT * FROM dca_trades ORDER BY trade_date ASC, id ASC"
                ).fetchall()
            ]
            snapshots = []
            for row in conn.execute(
                "SELECT * FROM dca_snapshots ORDER BY snapshot_date ASC, id ASC"
            ).fetchall():
                item = dict(row)
                item["positions"] = json.loads(item.pop("positions_json") or "[]")
                snapshots.append(item)
            replays = [
                self._row_to_replay(row)
                for row in conn.execute("SELECT * FROM dca_replays ORDER BY id DESC").fetchall()
            ]
            return {
                "initial_balance_usd": 0.0,
                "config": self._row_to_config(config_row),
                "contributions": contributions,
                "trades": trades,
                "snapshots": snapshots,
                "replays": replays,
            }
