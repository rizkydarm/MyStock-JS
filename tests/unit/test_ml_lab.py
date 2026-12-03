"""Unit tests for P1 ML Strategy Lab: triple-barrier, MFE/MAE, y_return, features/FDR, cascade, Colab."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from agent.data_service.data_hub import DataHub
from agent.ml.colab_runner import build_colab_gpu_job
from agent.ml.features import build_feature_matrix, select_features_ic_fdr
from agent.ml.lab import run_ml_strategy_lab
from agent.ml.labeling import (
    calibrate_mfe_mae_barriers,
    compute_trade_date_y_return,
    label_uniqueness_weights,
    triple_barrier_labels,
)
from config.settings import Settings


def test_triple_barrier_and_uniqueness_weights(synthetic_ohlcv_map: dict[str, pd.DataFrame]) -> None:
    df = synthetic_ohlcv_map["AAPL"].iloc[:80].copy()
    labeled = triple_barrier_labels(
        df,
        upper_barrier=0.03,
        lower_barrier=0.02,
        max_holding_period=10,
        calculate_uniqueness=True,
    )
    assert set(labeled["label"].dropna().unique()).issubset({-1.0, 0.0, 1.0})
    assert set(labeled["barrier_hit"].iloc[:-1].unique()).issubset({"upper", "lower", "time"})
    sw = labeled["sample_weight"].dropna()
    assert ((sw > 0.0) & (sw <= 1.0)).all()

    w = label_uniqueness_weights([0, 2, 5], [4, 6, 8], n_bars=10)
    assert len(w) == 3
    assert np.all((w > 0.0) & (w <= 1.0))


def test_mfe_mae_calibration_and_trade_date_y_return(
    synthetic_ohlcv_map: dict[str, pd.DataFrame],
) -> None:
    df = synthetic_ohlcv_map["MSFT"].copy()
    cal = calibrate_mfe_mae_barriers(df, horizon_bars=21, atr_period=14)
    assert cal["n_samples"] > 100
    assert "p75" in cal["quantiles"]
    assert cal["recommended_medium"]["upper_barrier"] > 0.0
    assert cal["recommended_medium"]["lower_barrier"] > 0.0

    # Point-in-time trade-date y_return verification (zero mismatches, zero frozen returns)
    price_df = pd.concat(
        [synthetic_ohlcv_map["AAPL"], synthetic_ohlcv_map["MSFT"]],
        ignore_index=True,
    )
    dates = pd.to_datetime(synthetic_ohlcv_map["AAPL"]["date"]).dt.normalize()
    q_dates = [dates.iloc[20], dates.iloc[85], dates.iloc[150], dates.iloc[215]]
    fund_rows = [
        {"symbol": sym, "datadate": qd}
        for sym in ("AAPL", "MSFT")
        for qd in q_dates
    ]
    fund_df = pd.DataFrame(fund_rows)
    res_df, verification = compute_trade_date_y_return(fund_df, price_df, lag_months=2)
    assert verification["verified"] is True
    assert verification["mismatch_count"] == 0
    assert verification["frozen_count"] == 0
    assert len(res_df) >= 4
    expected = np.log(res_df["next_trade_price"] / res_df["trade_price"])
    np.testing.assert_allclose(res_df["y_return"].to_numpy(), expected.to_numpy(), atol=1e-8)


def test_expanding_window_features_and_ic_fdr(synthetic_ohlcv_map: dict[str, pd.DataFrame]) -> None:
    sub = {k: synthetic_ohlcv_map[k].copy() for k in ("AAPL", "MSFT", "NVDA")}
    feat = build_feature_matrix(sub, min_history=40)
    assert not feat.empty
    assert "mom_21d" in feat.columns
    assert "vol_21d" in feat.columns

    # Causality check: perturbing the final bar must not alter earlier expanding z-scores
    sub_pert = {k: v.copy() for k, v in sub.items()}
    sub_pert["AAPL"].loc[sub_pert["AAPL"].index[-1], "close"] *= 1.4
    feat_pert = build_feature_matrix(sub_pert, min_history=40)
    aapl_orig = feat[feat["symbol"] == "AAPL"].reset_index(drop=True)
    aapl_pert = feat_pert[feat_pert["symbol"] == "AAPL"].reset_index(drop=True)
    pd.testing.assert_series_equal(
        aapl_orig["mom_21d"].iloc[:-1],
        aapl_pert["mom_21d"].iloc[:-1],
        rtol=1e-9,
        atol=1e-9,
    )

    # Create synthetic target strongly correlated with mom_21d + redundant duplicate feature
    rng = np.random.default_rng(11)
    test_df = feat.dropna(subset=["mom_21d", "vol_21d"]).copy()
    test_df["mom_21d_dup"] = test_df["mom_21d"] * 1.001
    target = 0.6 * test_df["mom_21d"] + rng.normal(0.0, 0.1, size=len(test_df))
    sel = select_features_ic_fdr(test_df, target, corr_threshold=0.9, fdr_alpha=0.05)
    assert "mom_21d" in sel["selected_features"] or "mom_21d_dup" in sel["selected_features"]
    assert len(sel["dropped_correlated"]) >= 1


def test_run_ml_strategy_lab_cascade_and_colab_manifest(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    ml_res = run_ml_strategy_lab(
        {
            "symbols": ["AAPL", "MSFT", "NVDA", "SPY", "QQQ"],
            "horizon_sessions": 5,
            "n_splits": 3,
            "train_sessions": 120,
            "val_sessions": 40,
            "purge_sessions": 5,
            "embargo_sessions": 2,
            "generate_colab_job": True,
        },
        data_hub=offline_data_hub,
        settings=isolated_settings,
    )
    assert ml_res["model_family"] in {"lightgbm", "hist_gradient_boosting"}
    assert len(ml_res["fold_metrics"]) == 3
    assert "ridge_oos_ic" in ml_res and "gbdt_oos_ic" in ml_res
    assert "backtest" in ml_res
    assert "SPY" in ml_res["backtest"]["baselines"]
    assert (isolated_settings.artifacts_dir / ml_res["artifact_path"]).exists()

    # Colab script + manifest checks
    manifest = ml_res["colab_manifest"]
    assert manifest is not None
    assert manifest["executed"] is False
    assert "colab run --gpu T4" in manifest["command"]
    script_path = Path(manifest["script_path"])
    assert script_path.exists()
    script_src = script_path.read_text(encoding="utf-8")
    assert "yfinance" in script_src
    assert "openai" not in script_src.lower()

    standalone = build_colab_gpu_job({"symbols": ["AAPL", "SPY"]}, settings=isolated_settings)
    assert Path(standalone["manifest_path"]).exists()
