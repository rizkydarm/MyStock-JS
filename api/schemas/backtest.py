"""Backtest, ML Strategy Lab, and run registry schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import DisclaimerMixin


class BacktestReportSchema(DisclaimerMixin):
    """Honest backtest report with metrics, baselines, bias checks, and assumptions."""

    model_config = ConfigDict(extra="allow")

    run_id: str
    strategy_name: str
    symbols: list[str] = Field(default_factory=list)
    start_date: str | None = None
    end_date: str | None = None
    holdout_used: bool = False
    ruined: bool = False
    metrics: dict[str, Any] = Field(default_factory=dict)
    baselines: dict[str, Any] = Field(default_factory=dict)
    walk_forward: dict[str, Any] = Field(default_factory=dict)
    bias_checks: dict[str, Any] = Field(default_factory=dict)
    cost_assumptions: dict[str, Any] = Field(default_factory=dict)
    equity_curve: list[dict[str, Any]] = Field(default_factory=list)
    trades: list[dict[str, Any]] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    artifact_path: str | None = None
    created_at: str | None = None


class MlRunSchema(DisclaimerMixin):
    """P1 ML Strategy Lab run output comparing Ridge baseline vs GBDT."""

    model_config = ConfigDict(extra="allow")

    run_id: str
    model_family: str = "lightgbm"
    symbols: list[str] = Field(default_factory=list)
    ridge_oos_ic: float | None = None
    gbdt_oos_ic: float | None = None
    selected_features: list[str] = Field(default_factory=list)
    backtest: dict[str, Any] = Field(default_factory=dict)
    colab_manifest: dict[str, Any] | None = None
    artifact_path: str | None = None
    created_at: str | None = None


class RunRegistryEntrySchema(BaseModel):
    """Content-addressed experiment registry record."""

    model_config = ConfigDict(extra="allow")

    run_id: str
    run_type: str
    name: str = ""
    config_hash: str
    data_version: str = ""
    code_version: str = ""
    status: str = "completed"
    config: dict[str, Any] = Field(default_factory=dict)
    metrics: dict[str, Any] = Field(default_factory=dict)
    artifact_path: str = ""
    holdout_used: bool = False
    created_at: str | None = None
