"""Common schema mixins and constants."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

DEFAULT_DISCLAIMER = (
    "Educational and informational use only. Not financial advice. "
    "Past performance does not guarantee future results."
)


class DisclaimerMixin(BaseModel):
    """Mixin attaching mandatory educational/non-financial-advice disclaimer."""

    model_config = ConfigDict(extra="ignore")

    disclaimer: str = Field(default=DEFAULT_DISCLAIMER)
