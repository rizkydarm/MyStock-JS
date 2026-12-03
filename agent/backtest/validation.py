"""Walk-forward validation, multiple-testing corrections (DSR, PSR, MinTRL, PBO, RAS), and bias guards."""

from __future__ import annotations

from collections.abc import Callable
from itertools import combinations
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

EULER_MASCHERONI = 0.5772156649015329


def purged_walk_forward_splits(
    trading_dates: pd.DatetimeIndex | list[Any] | pd.Series,
    n_splits: int = 5,
    train_sessions: int = 504,
    val_sessions: int = 126,
    purge_sessions: int = 5,
    embargo_sessions: int = 2,
    holdout_start: str | pd.Timestamp | None = None,
) -> list[dict[str, Any]]:
    """Generate chronological purged walk-forward CV splits counted strictly in NYSE trading sessions.

    Enforces `train_end_idx <= val_start_idx - purge_sessions - 1` so there are at least
    `purge_sessions` trading sessions strictly between the end of training and start of validation.
    If `holdout_start` is provided, all sessions on or after `holdout_start` are excluded from CV.
    """
    if n_splits < 1:
        raise ValueError("n_splits must be >= 1")
    if train_sessions < 2 or val_sessions < 1:
        raise ValueError("train_sessions must be >= 2 and val_sessions >= 1")
    if purge_sessions < 0 or embargo_sessions < 0:
        raise ValueError("purge_sessions and embargo_sessions must be >= 0")

    idx = pd.DatetimeIndex(pd.to_datetime(list(trading_dates))).tz_localize(None).unique().sort_values()
    if holdout_start is not None:
        cutoff = pd.Timestamp(holdout_start).tz_localize(None)
        idx = idx[idx < cutoff]

    n_total = len(idx)
    min_required = train_sessions + purge_sessions + val_sessions
    if n_total < min_required:
        raise ValueError(
            f"Insufficient pre-holdout trading sessions ({n_total}) for "
            f"train={train_sessions} + purge={purge_sessions} + val={val_sessions} (need {min_required})"
        )

    # Place validation windows chronologically ending at the pre-holdout end
    first_possible_val_start = train_sessions + purge_sessions
    last_possible_val_start = n_total - val_sessions

    if n_splits == 1:
        val_starts = [last_possible_val_start]
    else:
        available_span = last_possible_val_start - first_possible_val_start
        if available_span >= (n_splits - 1) * val_sessions:
            # Non-overlapping validation windows anchored backward from pre-holdout boundary
            val_starts = [
                last_possible_val_start - (n_splits - 1 - k) * (val_sessions + embargo_sessions)
                for k in range(n_splits)
            ]
            if val_starts[0] < first_possible_val_start:
                val_starts = [
                    last_possible_val_start - (n_splits - 1 - k) * val_sessions
                    for k in range(n_splits)
                ]
        else:
            # Evenly spaced chronological walk-forward folds when history is shorter
            val_starts = [
                int(round(pos))
                for pos in np.linspace(first_possible_val_start, last_possible_val_start, n_splits)
            ]

    splits: list[dict[str, Any]] = []
    for fold_id, val_start_idx in enumerate(val_starts):
        val_end_idx = val_start_idx + val_sessions - 1
        train_end_idx = val_start_idx - purge_sessions - 1
        train_start_idx = max(0, train_end_idx - train_sessions + 1)
        embargo_end_idx = min(n_total - 1, val_end_idx + embargo_sessions)

        if train_end_idx <= train_start_idx:
            raise ValueError(f"Fold {fold_id} has invalid train window")

        splits.append(
            {
                "fold": fold_id,
                "train_start_idx": int(train_start_idx),
                "train_end_idx": int(train_end_idx),
                "val_start_idx": int(val_start_idx),
                "val_end_idx": int(val_end_idx),
                "embargo_end_idx": int(embargo_end_idx),
                "train_indices": list(range(train_start_idx, train_end_idx + 1)),
                "val_indices": list(range(val_start_idx, val_end_idx + 1)),
                "train_start": idx[train_start_idx].strftime("%Y-%m-%d"),
                "train_end": idx[train_end_idx].strftime("%Y-%m-%d"),
                "val_start": idx[val_start_idx].strftime("%Y-%m-%d"),
                "val_end": idx[val_end_idx].strftime("%Y-%m-%d"),
                "purge_sessions": int(val_start_idx - train_end_idx - 1),
                "embargo_sessions": int(embargo_sessions),
            }
        )
    return splits


def _expected_max_sharpe_native(variance_trials_native: float, n_trials: int) -> float:
    """Expected maximum native Sharpe ratio under K independent null trials."""
    if n_trials <= 1 or variance_trials_native <= 0.0:
        return 0.0
    p1 = max(1e-12, min(1.0 - 1e-12, 1.0 - 1.0 / n_trials))
    p2 = max(1e-12, min(1.0 - 1e-12, 1.0 - np.exp(-1.0) / n_trials))
    return float(
        np.sqrt(variance_trials_native)
        * ((1.0 - EULER_MASCHERONI) * stats.norm.ppf(p1) + EULER_MASCHERONI * stats.norm.ppf(p2))
    )


def probabilistic_sharpe_ratio(
    observed_sr: float,
    benchmark_sr: float = 0.0,
    n_observations: int = 252,
    skewness: float = 0.0,
    kurtosis: float = 3.0,
    periods_per_year: int = 252,
) -> dict[str, float]:
    """Compute Mertens (2002) Probabilistic Sharpe Ratio (PSR) with non-normality adjustment."""
    if not np.isfinite(observed_sr) or n_observations < 2:
        return {"psr": 0.0, "z_score": 0.0, "standard_error": float("nan"), "p_value": 1.0}

    scale = np.sqrt(periods_per_year)
    sr_p = float(observed_sr) / scale
    bench_p = float(benchmark_sr) / scale

    var_p = (
        1.0 - skewness * sr_p + 0.25 * (kurtosis - 1.0) * (sr_p ** 2)
    ) / max(n_observations - 1, 1)
    se_p = float(np.sqrt(max(var_p, 1e-12)))
    z_score = float((sr_p - bench_p) / se_p)
    psr = float(stats.norm.cdf(z_score))
    return {
        "psr": psr,
        "z_score": z_score,
        "standard_error": float(se_p * scale),
        "p_value": float(1.0 - psr),
    }


def deflated_sharpe_ratio(
    observed_sharpe: float,
    skewness: float = 0.0,
    kurtosis: float = 3.0,
    n_samples: int = 252,
    n_trials: int = 1,
    variance_trials: float = 0.0,
    confidence_level: float = 0.95,
    periods_per_year: int = 252,
) -> dict[str, Any]:
    """Compute Deflated Sharpe Ratio (DSR) adjusting for non-normality and multiple testing."""
    if not np.isfinite(observed_sharpe) or n_samples < 2:
        return {
            "dsr": 0.0,
            "z_score": 0.0,
            "p_value": 1.0,
            "expected_max_sharpe": 0.0,
            "adjusted_sharpe": float("nan"),
            "is_significant": False,
        }

    scale = np.sqrt(periods_per_year)
    sr_p = float(observed_sharpe) / scale
    var_trials_p = max(0.0, float(variance_trials)) / periods_per_year
    exp_max_p = _expected_max_sharpe_native(var_trials_p, max(1, int(n_trials)))

    denom_var = (
        1.0 - skewness * sr_p + 0.25 * (kurtosis - 1.0) * (sr_p ** 2)
    ) / max(n_samples - 1, 1)
    se_p = float(np.sqrt(max(denom_var, 1e-12)))
    z_score = float((sr_p - exp_max_p) / se_p)
    dsr = float(stats.norm.cdf(z_score))
    exp_max_ann = float(exp_max_p * scale)
    return {
        "dsr": dsr,
        "z_score": z_score,
        "p_value": float(1.0 - dsr),
        "expected_max_sharpe": exp_max_ann,
        "adjusted_sharpe": float(observed_sharpe - exp_max_ann),
        "is_significant": bool(dsr >= confidence_level),
    }


def minimum_track_record_length(
    target_sr: float,
    benchmark_sr: float = 0.0,
    alpha: float = 0.05,
    power: float = 0.80,
    skewness: float = 0.0,
    kurtosis: float = 3.0,
    periods_per_year: int = 252,
) -> dict[str, float]:
    """Compute Minimum Track Record Length (MinTRL) in trading sessions and years."""
    scale = np.sqrt(periods_per_year)
    sr_p = float(target_sr) / scale
    bench_p = float(benchmark_sr) / scale
    if not np.isfinite(sr_p) or sr_p <= bench_p:
        return {
            "min_trl_sessions": float("inf"),
            "min_trl_years": float("inf"),
            "planning_length_sessions": float("inf"),
        }

    z_alpha = float(stats.norm.ppf(1.0 - alpha))
    z_beta = float(stats.norm.ppf(power))
    non_norm = max(1.0 - skewness * sr_p + 0.25 * (kurtosis - 1.0) * (sr_p ** 2), 1e-9)
    diff_sq = (sr_p - bench_p) ** 2
    min_trl = 1.0 + (z_alpha ** 2) * non_norm / diff_sq
    plan_len = 1.0 + ((z_alpha + z_beta) ** 2) * non_norm / diff_sq
    return {
        "min_trl_sessions": float(min_trl),
        "min_trl_years": float(min_trl / periods_per_year),
        "planning_length_sessions": float(plan_len),
    }


def compute_pbo_cscv(
    returns_matrix: np.ndarray | pd.DataFrame,
    n_blocks: int = 8,
    periods_per_year: int = 252,
) -> dict[str, Any]:
    """Compute Probability of Backtest Overfitting (PBO) via Combinatorially Symmetric CV."""
    arr = np.asarray(returns_matrix, dtype=float)
    if arr.ndim != 2 or arr.shape[1] < 2:
        raise ValueError("returns_matrix must be 2D with at least 2 candidate strategies")

    t_len, n_strats = arr.shape
    blocks = int(n_blocks)
    if blocks % 2 != 0:
        blocks -= 1
    while blocks >= 4 and t_len // blocks < 2:
        blocks -= 2
    if blocks < 4:
        raise ValueError("Insufficient observations for CSCV blocks")

    usable = (t_len // blocks) * blocks
    trimmed = arr[-usable:]
    block_chunks = np.array_split(trimmed, blocks, axis=0)
    block_sums = np.array([b.sum(axis=0) for b in block_chunks])
    block_sq = np.array([(b ** 2).sum(axis=0) for b in block_chunks])
    block_counts = np.array([b.shape[0] for b in block_chunks])

    half = blocks // 2
    all_idx = set(range(blocks))
    scale = np.sqrt(periods_per_year)

    overfit_count = 0
    oos_ranks_pct: list[float] = []
    degradations: list[float] = []
    logits: list[float] = []

    def _sharpe_from_moments(subset: tuple[int, ...]) -> np.ndarray:
        idx_list = list(subset)
        cnt = float(block_counts[idx_list].sum())
        s1 = block_sums[idx_list].sum(axis=0)
        s2 = block_sq[idx_list].sum(axis=0)
        mean = s1 / cnt
        var = np.maximum((s2 - (s1 ** 2) / cnt) / max(cnt - 1.0, 1.0), 1e-16)
        return (mean / np.sqrt(var)) * scale

    combos = list(combinations(range(blocks), half))
    for is_blocks in combos:
        oos_blocks = tuple(sorted(all_idx - set(is_blocks)))
        is_sr = _sharpe_from_moments(is_blocks)
        oos_sr = _sharpe_from_moments(oos_blocks)

        best_is = int(np.argmax(is_sr))
        # Rank 1 = worst, N = best
        ranks = stats.rankdata(oos_sr, method="average")
        rank_pct = float(ranks[best_is] / (n_strats + 1.0))
        oos_ranks_pct.append(rank_pct)
        if rank_pct <= 0.5:
            overfit_count += 1
        clipped = float(np.clip(rank_pct, 1e-6, 1.0 - 1e-6))
        logits.append(float(np.log(clipped / (1.0 - clipped))))
        degradations.append(float(is_sr[best_is] - oos_sr[best_is]))

    pbo = float(overfit_count / len(combos))
    return {
        "pbo": pbo,
        "n_combinations": len(combos),
        "n_blocks": blocks,
        "oos_median_rank_pct": float(np.median(oos_ranks_pct)),
        "degradation_mean": float(np.mean(degradations)),
        "logit_median": float(np.median(logits)),
        "is_overfit": bool(pbo > 0.25),
    }


def rademacher_anti_serum(
    returns_matrix: np.ndarray | pd.DataFrame,
    n_simulations: int = 1000,
    delta: float = 0.05,
    periods_per_year: int = 252,
    seed: int = 42,
) -> dict[str, Any]:
    """Compute Rademacher Anti-Serum (RAS) finite-sample Sharpe lower bound."""
    arr = np.asarray(returns_matrix, dtype=float)
    if arr.ndim == 1:
        arr = arr[:, None]
    if arr.ndim != 2 or arr.shape[0] < 5:
        raise ValueError("returns_matrix must have at least 5 observations")

    t_len, n_strats = arr.shape
    stds = np.std(arr, axis=0, ddof=1)
    stds = np.where(stds > 1e-12, stds, 1.0)
    standardized = arr / stds

    rng = np.random.default_rng(seed)
    max_corrs = np.empty(n_simulations, dtype=float)
    for s in range(n_simulations):
        eps = rng.choice([-1.0, 1.0], size=t_len)
        scores = (eps @ standardized) / t_len
        max_corrs[s] = float(np.max(scores))

    r_hat = float(np.mean(max_corrs))
    theta_hat = np.mean(standardized, axis=0)
    penalty = 2.0 * r_hat + 3.0 * np.sqrt(2.0 * np.log(2.0 / delta) / t_len) + np.sqrt(
        2.0 * np.log(2.0 * n_strats / delta) / t_len
    )
    theta_adj = theta_hat - penalty
    scale = float(np.sqrt(periods_per_year))

    col_norms = np.linalg.norm(standardized, axis=0)
    massart_bound = float(np.max(col_norms) * np.sqrt(2.0 * np.log(max(n_strats, 2))) / t_len)

    return {
        "rademacher_complexity": r_hat,
        "massart_bound": massart_bound,
        "data_snooping_penalty_annualized": float(penalty * scale),
        "observed_sharpe_best": float(np.max(theta_hat) * scale),
        "ras_adjusted_sharpe_best": float(np.max(theta_adj) * scale),
        "adjusted_sharpes": [float(x * scale) for x in theta_adj],
    }


def check_lookahead_bias(
    strategy_fn: Callable[[pd.DataFrame], pd.Series | pd.DataFrame],
    df: pd.DataFrame,
    cutoff_frac: float | tuple[float, ...] | list[float] = (0.55, 0.65, 0.75, 0.85, 0.92),
    tol: float = 1e-8,
) -> dict[str, Any]:
    """Detect look-ahead bias by verifying signals on truncated prefixes match full-history signals."""
    if len(df) < 20:
        return {
            "passed": True,
            "lookahead_detected": False,
            "max_diff": 0.0,
            "mismatch_count": 0,
            "checked_rows": len(df),
        }

    fracs = [cutoff_frac] if isinstance(cutoff_frac, (int, float)) else list(cutoff_frac)
    full_df_out = pd.DataFrame(strategy_fn(df.copy()))
    cutoffs = sorted(
        {max(10, min(len(df) - 1, int(len(df) * float(f)))) for f in fracs}
    )

    max_diff = 0.0
    total_mismatches = 0
    max_checked = 0

    for cutoff in cutoffs:
        trunc_out = pd.DataFrame(strategy_fn(df.iloc[:cutoff].copy()))
        full_sub = full_df_out.iloc[:cutoff].to_numpy(dtype=float)
        trunc_sub = trunc_out.iloc[:cutoff].to_numpy(dtype=float)

        valid_mask = np.isfinite(full_sub) & np.isfinite(trunc_sub)
        nan_mismatch = int(np.sum(np.isfinite(full_sub) != np.isfinite(trunc_sub)))
        diffs = (
            np.abs(full_sub[valid_mask] - trunc_sub[valid_mask])
            if np.any(valid_mask)
            else np.array([0.0])
        )
        c_max = float(np.max(diffs)) if diffs.size else 0.0
        if c_max > max_diff:
            max_diff = c_max
        total_mismatches += nan_mismatch + int(np.sum(diffs > tol))
        max_checked = max(max_checked, cutoff)

    detected = total_mismatches > 0
    return {
        "passed": not detected,
        "lookahead_detected": detected,
        "max_diff": max_diff,
        "mismatch_count": total_mismatches,
        "checked_rows": max_checked,
    }


def check_recursive_indicators(
    indicator_fn: Callable[[pd.DataFrame], pd.DataFrame],
    df: pd.DataFrame,
    startup_trim: int = 30,
    tail_check: int = 20,
    tol: float = 1e-3,
) -> dict[str, Any]:
    """Detect recursive-indicator warm-up sensitivity (full history vs trimmed start)."""
    if len(df) <= startup_trim + tail_check:
        return {
            "passed": True,
            "has_recursive_dependency": False,
            "max_diff": 0.0,
            "affected_columns": [],
        }

    full_ind = indicator_fn(df.copy())
    trimmed_ind = indicator_fn(df.iloc[startup_trim:].copy())

    numeric_cols = [
        c for c in full_ind.columns
        if c in trimmed_ind.columns and pd.api.types.is_numeric_dtype(full_ind[c])
    ]
    affected: list[str] = []
    max_diff = 0.0

    for col in numeric_cols:
        a = full_ind[col].iloc[-tail_check:].to_numpy(dtype=float)
        b = trimmed_ind[col].iloc[-tail_check:].to_numpy(dtype=float)
        mask = np.isfinite(a) & np.isfinite(b)
        if not np.any(mask):
            continue
        col_diff = float(np.max(np.abs(a[mask] - b[mask])))
        if col_diff > max_diff:
            max_diff = col_diff
        if col_diff > tol:
            affected.append(col)

    return {
        "passed": len(affected) == 0,
        "has_recursive_dependency": len(affected) > 0,
        "max_diff": max_diff,
        "affected_columns": affected,
    }
