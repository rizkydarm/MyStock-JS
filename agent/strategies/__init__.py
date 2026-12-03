"""Weight-centric strategy contract, S->A->T->R pipeline, and built-in P0 templates."""

from agent.strategies.base import AuditLog, BaseStrategy, StrategyConfig, validate_long_only_weights
from agent.strategies.pipeline import StrategyPipeline, apply_risk_limits
from agent.strategies.templates import (
    STRATEGY_REGISTRY,
    BuyAndHoldStrategy,
    DualMomentumEtfStrategy,
    RsiMeanReversionStrategy,
    SmaCrossoverStrategy,
    build_strategy,
)

__all__ = [
    "AuditLog",
    "BaseStrategy",
    "BuyAndHoldStrategy",
    "DualMomentumEtfStrategy",
    "RsiMeanReversionStrategy",
    "STRATEGY_REGISTRY",
    "SmaCrossoverStrategy",
    "StrategyConfig",
    "StrategyPipeline",
    "apply_risk_limits",
    "build_strategy",
    "validate_long_only_weights",
]
