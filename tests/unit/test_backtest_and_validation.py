"""Unit tests for purged walk-forward CV, DSR/PBO/RAS, bias detectors, cost model, and HoldoutSpentError."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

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
from agent.data_service.data_hub import DataHub
from agent.indicators.engine import compute_indicators
from agent.strategies.pipeline import apply_risk_limits
from api.storage.registry_repo import HoldoutSpentError
from config.settings import Settings
from tests.conftest import make_nyse_trading_dates


def test_purged_walk_forward_splits_trading_day_gap_and_holdout() -> None:
    dates = make_nyse_trading_dates(n_days=750)
    holdout_cutoff = dates[-100].strftime("%Y-%m-%d")

    splits = purged_walk_forward_splits(
        trading_dates=dates,
        n_splits=5,
        train_sessions=252,
        val_sessions=63,
        purge_sessions=5,
        embargo_sessions=2,
        holdout_start=holdout_cutoff,
    )
    assert len(splits) == 5
    for sp in splits:
        # Strict purge gap in NYSE trading sessions: val_start_idx - train_end_idx - 1 == purge_sessions
        assert sp["val_start_idx"] - sp["train_end_idx"] - 1 >= 5
        assert sp["purge_sessions"] == 5
        assert sp["embargo_sessions"] == 2
        assert sp["val_end"] < holdout_cutoff


def test_dsr_psr_mintrl_pbo_and_ras() -> None:
    psr = probabilistic_sharpe_ratio(observed_sr=1.6, benchmark_sr=0.0, n_observations=252)
    assert 0.5 < psr["psr"] <= 1.0

    dsr_single = deflated_sharpe_ratio(observed_sharpe=1.5, n_samples=252, n_trials=1, variance_trials=0.2)
    dsr_many = deflated_sharpe_ratio(observed_sharpe=1.5, n_samples=252, n_trials=100, variance_trials=0.2)
    assert dsr_single["dsr"] > dsr_many["dsr"]
    assert dsr_many["expected_max_sharpe"] > 0.0

    mintrl = minimum_track_record_length(target_sr=1.5, benchmark_sr=0.0)
    assert mintrl["min_trl_sessions"] > 0.0 and np.isfinite(mintrl["min_trl_sessions"])

    rng = np.random.default_rng(7)
    ret_mat = rng.normal(0.0005, 0.012, size=(240, 4))
    pbo = compute_pbo_cscv(ret_mat, n_blocks=8)
    assert 0.0 <= pbo["pbo"] <= 1.0
    assert pbo["n_combinations"] == 70

    ras = rademacher_anti_serum(ret_mat, n_simulations=200, seed=7)
    assert ras["rademacher_complexity"] >= 0.0
    assert ras["ras_adjusted_sharpe_best"] <= ras["observed_sharpe_best"]


def test_lookahead_bias_detector_catches_leaky_shifted_signal(
    synthetic_ohlcv_map: dict[str, pd.DataFrame],
) -> None:
    df = synthetic_ohlcv_map["AAPL"].copy()

    def causal_fn(frame: pd.DataFrame) -> pd.DataFrame:
        sma20 = frame["close"].rolling(20, min_periods=1).mean()
        return pd.DataFrame({"AAPL": (frame["close"] > sma20).astype(float)})

    def leaky_fn(frame: pd.DataFrame) -> pd.DataFrame:
        # Future leak: uses close.shift(-5) and global sample mean
        future_ret = frame["close"].shift(-5) / frame["close"] - 1.0
        sig = (future_ret.fillna(0.0) > frame["close"].pct_change().mean()).astype(float)
        return pd.DataFrame({"AAPL": sig})

    clean_res = check_lookahead_bias(causal_fn, df)
    assert clean_res["passed"] is True
    assert clean_res["lookahead_detected"] is False

    leaky_res = check_lookahead_bias(leaky_fn, df)
    assert leaky_res["passed"] is False
    assert leaky_res["lookahead_detected"] is True
    assert leaky_res["mismatch_count"] > 0


def test_recursive_indicator_check(synthetic_ohlcv_map: dict[str, pd.DataFrame]) -> None:
    df = synthetic_ohlcv_map["MSFT"].copy()

    # Finite-window & settled indicators pass without recursive warm-up drift
    def non_cumulative_fn(frame: pd.DataFrame) -> pd.DataFrame:
        return compute_indicators(frame).drop(columns=["obv"])

    clean_rec = check_recursive_indicators(non_cumulative_fn, df, startup_trim=30, tail_check=20, tol=1e-2)
    assert clean_rec["passed"] is True
    assert clean_rec["has_recursive_dependency"] is False

    # Cumulative OBV starts from bar 0, so check_recursive_indicators detects warm-up sensitivity on 'obv'
    full_rec = check_recursive_indicators(compute_indicators, df, startup_trim=30, tail_check=20, tol=1e-2)
    assert full_rec["has_recursive_dependency"] is True
    assert full_rec["affected_columns"] == ["obv"]


def test_us_cost_model_and_risk_limits() -> None:
    cm = USCostModel(commission_pct=0.0, sec_taf_bps=0.2, half_spread_bps=2.0, slippage_bps=3.0)
    buy_fill = cm.fill_order("buy", quantity=10.0, reference_price=100.0)
    sell_fill = cm.fill_order("sell", quantity=10.0, reference_price=100.0)
    assert buy_fill["fill_price"] > 100.0
    assert sell_fill["fill_price"] < 100.0
    assert buy_fill["commission"] == 0.0
    assert sell_fill["commission"] > 0.0  # SEC/TAF sell fee

    assert breakeven_cost_bps(500.0, 100_000.0) == pytest.approx(50.0, abs=1e-6)
    assert breakeven_cost_bps(-10.0, 100_000.0) is None

    capped, actions = apply_risk_limits(
        {"AAPL": 0.6, "MSFT": 0.3, "XOM": 0.1},
        max_stock_weight=0.35,
        max_sector_weight=0.50,
        sector_map={"AAPL": "Technology", "MSFT": "Technology", "XOM": "Energy"},
    )
    assert sum(capped.values()) <= 1.0 + 1e-8
    assert capped.get("AAPL", 0.0) <= 0.35 + 1e-6
    assert (capped.get("AAPL", 0.0) + capped.get("MSFT", 0.0)) <= 0.50 + 1e-6
    assert len(actions) > 0


def test_run_backtest_baselines_and_holdout_spent_error(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    report = run_backtest(
        {
            "name": "sma_crossover_test",
            "strategy_type": "sma_crossover",
            "symbols": ["AAPL", "MSFT"],
            "params": {"fast_window": 20, "slow_window": 50},
            "rebalance_frequency": "weekly",
            "n_splits": 3,
            "train_sessions": 120,
            "val_sessions": 40,
            "purge_sessions": 5,
            "embargo_sessions": 2,
        },
        data_hub=offline_data_hub,
        settings=isolated_settings,
    )
    assert "metrics" in report
    assert "sharpe_ratio" in report["metrics"]
    assert "dsr" in report["metrics"]
    assert "SPY" in report["baselines"]
    assert "QQQ" in report["baselines"]
    assert "buy_and_hold" in report["baselines"]
    assert report["bias_checks"]["lookahead"]["passed"] is True
    assert "disclaimer" in report
    assert (isolated_settings.artifacts_dir / report["artifact_path"]).exists()

    # Confirmation holdout: first look succeeds, second look raises HoldoutSpentError
    confirm_cfg = {
        "name": "sma_confirm",
        "strategy_type": "sma_crossover",
        "symbols": ["AAPL"],
        "holdout_start": "2025-07-01",
        "is_confirmation": True,
        "holdout_key": "holdout:aapl-sma-v1",
    }
    res1 = run_backtest(confirm_cfg, data_hub=offline_data_hub, settings=isolated_settings)
    assert res1["holdout_used"] is True

    with pytest.raises(HoldoutSpentError):
        run_backtest(confirm_cfg, data_hub=offline_data_hub, settings=isolated_settings)
