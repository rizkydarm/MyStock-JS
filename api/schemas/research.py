"""Screener and cited AI research report schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from api.schemas.common import DisclaimerMixin


class ScreenerRowSchema(BaseModel):
    """Single screened US equity or ETF row."""

    model_config = ConfigDict(extra="allow")

    symbol: str
    name: str | None = None
    sector: str | None = None
    price: float | None = None
    momentum_20d_pct: float | None = None
    momentum_60d_pct: float | None = None
    rsi_14: float | None = None
    annualized_vol: float | None = None
    pe_ratio: float | None = None
    roe: float | None = None
    as_of_date: str | None = None


class ScreenerRunSchema(DisclaimerMixin):
    """Screener run output snapshot."""

    model_config = ConfigDict(extra="allow")

    run_id: str | None = None
    created_at: str | None = None
    criteria: dict[str, Any] = Field(default_factory=dict)
    total_scanned: int = 0
    matched_count: int = 0
    results: list[dict[str, Any]] = Field(default_factory=list)
    artifact_path: str | None = None


class CitationSchema(BaseModel):
    """Numbered provenance citation attached to deterministic research facts."""

    model_config = ConfigDict(extra="allow")

    id: int
    tool: str
    provider: str = "yahoo_finance"
    query: str = ""
    as_of_date: str | None = None
    value_summary: str = ""


class ResearchReportSchema(DisclaimerMixin):
    """Cited research report saved as Markdown/PDF and indexed in RegistryRepo."""

    model_config = ConfigDict(extra="allow")

    report_id: str
    symbol_or_topic: str
    question: str = ""
    skill: str = "company_snapshot"
    summary: str = ""
    markdown: str = ""
    citations: list[CitationSchema] = Field(default_factory=list)
    flagged_opinions: list[str] = Field(default_factory=list)
    md_path: str | None = None
    pdf_path: str | None = None
    created_at: str | None = None
