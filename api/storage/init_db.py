"""Database initialization entrypoint creating all isolated SQLite DBs."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from api.storage.paper_dca_repo import PaperDcaRepo
from api.storage.real_portfolio_repo import RealPortfolioRepo
from api.storage.registry_repo import RegistryRepo
from api.storage.theses_repo import ThesesRepo
from api.storage.watchlists_repo import WatchlistsRepo
from config.settings import Settings, get_settings


def _init_audit_log_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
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


def init_all_databases(settings: Settings | None = None) -> dict[str, Path]:
    """Ensure local data directories exist and initialize all isolated SQLite databases."""
    resolved = settings or get_settings()
    resolved.ensure_dirs()

    watchlists = WatchlistsRepo(resolved)
    paper_dca = PaperDcaRepo(resolved)
    real_portfolio = RealPortfolioRepo(resolved)
    registry = RegistryRepo(resolved)
    theses = ThesesRepo(resolved)
    _init_audit_log_db(resolved.audit_log_db_path)

    return {
        "watchlists": watchlists.db_path,
        "paper_dca": paper_dca.db_path,
        "real_portfolio": real_portfolio.db_path,
        "run_registry": registry.db_path,
        "theses": theses.db_path,
        "audit_log": resolved.audit_log_db_path,
    }


if __name__ == "__main__":
    paths = init_all_databases()
    for name, path in paths.items():
        print(f"Initialized {name}: {path}")
