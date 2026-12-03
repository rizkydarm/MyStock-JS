"""Typed application settings for MyStockApp."""

from __future__ import annotations

from pathlib import Path

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


def _default_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Single-user local configuration loaded from environment or `.env`."""

    model_config = SettingsConfigDict(
        env_prefix="MYSTOCK_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    project_root: Path = Field(default_factory=_default_project_root)
    data_dir: Path | None = None

    agent_secret: SecretStr = SecretStr("mystock-local-agent-secret")
    web_token: SecretStr = SecretStr("mystock-single-user-local")

    default_dca_monthly_usd: float = 100.0
    default_dca_day_of_month: int = 1
    risk_free_rate: float = 0.04
    trading_days_per_year: int = 252
    cache_ttl_seconds: int = 900
    ohlcv_cache_ttl_seconds: int = 86400
    ohlcv_retry_cooldown_seconds: int = 1800
    fundamentals_cache_ttl_seconds: int = 86400
    news_cache_ttl_seconds: int = 1800
    macro_cache_ttl_seconds: int = 21600
    filings_cache_ttl_seconds: int = 21600
    extended_data_cache_ttl_seconds: int = 86400
    timeline_cold_fetch_period: str = "5y"
    timeline_auto_refresh_enabled: bool = True
    timeline_check_interval_seconds: int = 3600
    timeline_refresh_delay_seconds: float = 0.5

    sec_user_agent: str = "MyStockApp/1.0 (personal-research@localhost)"
    fred_api_key: SecretStr = SecretStr("")

    api_host: str = "127.0.0.1"
    api_port: int = 8765

    @model_validator(mode="after")
    def _resolve_paths(self) -> "Settings":
        self.project_root = Path(self.project_root).resolve()
        if self.data_dir is None:
            self.data_dir = self.project_root / "data"
        else:
            candidate = Path(self.data_dir)
            if not candidate.is_absolute():
                candidate = (self.project_root / candidate).resolve()
            self.data_dir = candidate
        return self

    @property
    def db_dir(self) -> Path:
        assert self.data_dir is not None
        return self.data_dir / "db"

    @property
    def parquet_dir(self) -> Path:
        assert self.data_dir is not None
        return self.data_dir / "parquet"

    @property
    def cache_dir(self) -> Path:
        assert self.data_dir is not None
        return self.data_dir / "cache"

    @property
    def artifacts_dir(self) -> Path:
        assert self.data_dir is not None
        return self.data_dir / "artifacts"

    @property
    def watchlists_db_path(self) -> Path:
        return self.db_dir / "watchlists.db"

    @property
    def paper_dca_db_path(self) -> Path:
        return self.db_dir / "paper_dca.db"

    @property
    def real_portfolio_db_path(self) -> Path:
        return self.db_dir / "real_portfolio.db"

    @property
    def run_registry_db_path(self) -> Path:
        return self.db_dir / "run_registry.db"

    @property
    def audit_log_db_path(self) -> Path:
        return self.db_dir / "audit_log.db"

    @property
    def theses_db_path(self) -> Path:
        return self.db_dir / "theses.db"

    def ensure_dirs(self) -> None:
        """Create local storage directories if they do not exist."""
        for directory in (
            self.data_dir,
            self.db_dir,
            self.parquet_dir,
            self.cache_dir,
            self.artifacts_dir,
            self.artifacts_dir / "screener",
            self.artifacts_dir / "research",
            self.artifacts_dir / "backtests",
            self.artifacts_dir / "ml",
            self.artifacts_dir / "colab",
        ):
            if directory is not None:
                directory.mkdir(parents=True, exist_ok=True)


def get_settings() -> Settings:
    """Return a fresh Settings instance so MYSTOCK_* env overrides always apply."""
    return Settings()


def reset_settings_cache() -> None:
    """Compatibility hook for callers/tests resetting cached settings."""
    return None
