"""Honest event-driven backtest engine, US cost model, and validation suite."""

from agent.backtest.costs import USCostModel, breakeven_cost_bps
from agent.backtest.engine import run_backtest
from agent.backtest.validation import (
    check_lookahead_bias,
    check_recursive_indicators,
    compute_pbo_cscv,
    deflated_sharpe_ratio,
    minimum_track_record_length,
    probabilistic_sharpe_ratio,
    purged_walk_forward_splits,
    rademacher_anti_serum,
)

__all__ = [
    "USCostModel",
    "breakeven_cost_bps",
    "check_lookahead_bias",
    "check_recursive_indicators",
    "compute_pbo_cscv",
    "deflated_sharpe_ratio",
    "minimum_track_record_length",
    "probabilistic_sharpe_ratio",
    "purged_walk_forward_splits",
    "rademacher_anti_serum",
    "run_backtest",
]
