"""[P1 - Phase 5] ML Strategy Lab: labeling, causal features, walk-forward cascade, and Colab GPU manifests."""

from agent.ml.colab_runner import build_colab_gpu_job
from agent.ml.features import build_feature_matrix, select_features_ic_fdr
from agent.ml.lab import run_ml_strategy_lab
from agent.ml.labeling import (
    calibrate_mfe_mae_barriers,
    compute_trade_date_y_return,
    label_uniqueness_weights,
    triple_barrier_labels,
)

__all__ = [
    "build_colab_gpu_job",
    "build_feature_matrix",
    "calibrate_mfe_mae_barriers",
    "compute_trade_date_y_return",
    "label_uniqueness_weights",
    "run_ml_strategy_lab",
    "select_features_ic_fdr",
    "triple_barrier_labels",
]
