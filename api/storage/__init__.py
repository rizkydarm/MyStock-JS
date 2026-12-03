"""Local-first persistence repositories for MyStockApp."""

from api.storage.artifacts_store import ArtifactsStore
from api.storage.cache_store import CacheStore
from api.storage.init_db import init_all_databases
from api.storage.paper_dca_repo import PaperDcaRepo
from api.storage.parquet_store import ParquetStore
from api.storage.real_portfolio_repo import RealPortfolioRepo
from api.storage.registry_repo import HoldoutSpentError, RegistryRepo
from api.storage.theses_repo import ThesesRepo
from api.storage.watchlists_repo import WatchlistsRepo

__all__ = [
    "ArtifactsStore",
    "CacheStore",
    "HoldoutSpentError",
    "PaperDcaRepo",
    "ParquetStore",
    "RealPortfolioRepo",
    "RegistryRepo",
    "ThesesRepo",
    "WatchlistsRepo",
    "init_all_databases",
]
