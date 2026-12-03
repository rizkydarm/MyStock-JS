"""[P1 - Phase 5] ML Strategy Lab: Ridge baseline vs LightGBM (with HistGradientBoosting fallback)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from agent.backtest.engine import run_backtest
from agent.backtest.validation import purged_walk_forward_splits
from agent.ml.colab_runner import build_colab_gpu_job
from agent.ml.features import build_feature_matrix, select_features_ic_fdr
from agent.registry.service import ExperimentRegistry
from agent.strategies.pipeline import apply_risk_limits
from api.schemas.common import DEFAULT_DISCLAIMER
from api.storage.artifacts_store import ArtifactsStore
from config.presets import load_strategies_config, load_universe_config
from config.settings import Settings, get_settings


def _create_gbdt_regressor(random_state: int = 42) -> tuple[Any, str, str | None]:
    """Instantiate LightGBM regressor, falling back cleanly to HistGradientBoostingRegressor on macOS."""
    try:
        import lightgbm as lgb

        model = lgb.LGBMRegressor(
            n_estimators=120,
            learning_rate=0.05,
            num_leaves=15,
            min_child_samples=20,
            subsample=0.8,
            colsample_bytree=0.8,
            random_state=random_state,
            verbose=-1,
        )
        return model, "lightgbm", None
    except Exception as exc:
        model = HistGradientBoostingRegressor(
            max_iter=120,
            learning_rate=0.05,
            max_leaf_nodes=15,
            min_samples_leaf=20,
            random_state=random_state,
        )
        return model, "hist_gradient_boosting", f"{type(exc).__name__}: {exc}"


def _compute_oos_spearman_ic(df_preds: pd.DataFrame, pred_col: str, target_col: str = "target") -> float:
    """Compute cross-sectional (or pooled fallback) OOS Spearman IC."""
    if df_preds.empty:
        return 0.0
    daily_ics: list[float] = []
    for _dt, grp in df_preds.groupby("date"):
        if len(grp) >= 3 and grp[pred_col].nunique() >= 2 and grp[target_col].nunique() >= 2:
            rho = stats.spearmanr(grp[pred_col], grp[target_col]).statistic
            if np.isfinite(rho):
                daily_ics.append(float(rho))
    if daily_ics:
        return float(np.mean(daily_ics))
    valid = df_preds[[pred_col, target_col]].dropna()
    if len(valid) >= 5 and valid[pred_col].nunique() >= 2 and valid[target_col].nunique() >= 2:
        rho = stats.spearmanr(valid[pred_col], valid[target_col]).statistic
        return float(rho) if np.isfinite(rho) else 0.0
    return 0.0


def _predictions_to_long_only_weights(
    oos_df: pd.DataFrame,
    symbols: list[str],
    pred_col: str = "gbdt_pred",
    top_quantile: float = 0.3,
    rebalance_frequency: str = "weekly",
    max_stock_weight: float = 0.30,
    max_sector_weight: float = 0.50,
    sector_map: dict[str, str] | None = None,
) -> pd.DataFrame:
    """Convert OOS model scores into top-quantile long-only weights respecting risk caps."""
    if oos_df.empty:
        return pd.DataFrame(columns=symbols)

    score_panel = oos_df.pivot(index="date", columns="symbol", values=pred_col).sort_index()
    for sym in symbols:
        if sym not in score_panel.columns:
            score_panel[sym] = np.nan
    score_panel = score_panel[symbols]

    dates = pd.DatetimeIndex(score_panel.index)
    if rebalance_frequency == "weekly":
        periods = dates.to_period("W-FRI")
    elif rebalance_frequency == "monthly":
        periods = dates.to_period("M")
    else:
        periods = None

    current_w = {sym: 0.0 for sym in symbols}
    rows: list[dict[str, float]] = []

    for i, dt in enumerate(dates):
        do_rebal = periods is None or i == 0 or periods[i] != periods[i - 1]
        if do_rebal:
            row_scores = score_panel.iloc[i].dropna()
            if row_scores.empty:
                final_w = {}
            else:
                k = max(1, int(np.ceil(len(row_scores) * top_quantile)))
                top_syms = list(row_scores.sort_values(ascending=False).head(k).index)
                raw_w = {sym: 1.0 / len(top_syms) for sym in top_syms}
                final_w, _ = apply_risk_limits(
                    raw_w,
                    max_stock_weight=max_stock_weight,
                    max_sector_weight=max_sector_weight,
                    sector_map=sector_map,
                )
            current_w = {sym: float(final_w.get(sym, 0.0)) for sym in symbols}
        rows.append(dict(current_w))

    return pd.DataFrame(rows, index=dates, columns=symbols).fillna(0.0)


def run_ml_strategy_lab(
    config: dict[str, Any] | None = None,
    data_hub: Any | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Run P1 ML Strategy Lab: causal features, IC/FDR selection, Ridge vs GBDT across purged CV,
    top-quantile long-only backtest on US cost path, artifact export, and run_type='ml' registry.
    """
    resolved_settings = settings or get_settings()
    resolved_settings.ensure_dirs()
    registry = ExperimentRegistry(resolved_settings)
    artifacts = ArtifactsStore(resolved_settings)

    preset = load_strategies_config().get("strategies", {}).get("ml_gbm_walkforward", {})
    preset_params = preset.get("params", {})
    preset_limits = preset.get("risk_limits", {})

    cfg = dict(config or {})
    symbols = [str(s).strip().upper() for s in cfg.get("symbols") or preset.get("default_symbols") or ["AAPL", "MSFT", "NVDA", "SPY", "QQQ"]]
    horizon = int(cfg.get("horizon_sessions", preset_params.get("horizon_sessions", 5)))
    top_quantile = float(cfg.get("top_quantile", preset_params.get("top_quantile", 0.3)))
    rebalance_freq = str(cfg.get("rebalance_frequency", preset.get("rebalance_frequency", "weekly")))
    max_stock_weight = float(cfg.get("max_stock_weight", preset_limits.get("max_position_weight", 0.30)))
    max_sector_weight = float(cfg.get("max_sector_weight", preset_limits.get("max_sector_weight", 0.50)))
    fdr_alpha = float(cfg.get("fdr_alpha", 0.05))
    corr_threshold = float(cfg.get("corr_threshold", 0.9))

    universe = load_universe_config()
    sector_map = {
        str(item["symbol"]).upper(): str(item.get("sector", "Unknown"))
        for item in universe.get("instruments", [])
        if item.get("symbol")
    }

    ohlcv_by_symbol: dict[str, pd.DataFrame] = dict(cfg.get("ohlcv_by_symbol") or {})
    needed = list(dict.fromkeys([*symbols, "SPY", "QQQ"]))
    missing = [s for s in needed if s not in ohlcv_by_symbol]
    if missing:
        if data_hub is None:
            from agent.data_service import DataHub

            data_hub = DataHub(settings=resolved_settings)
        period = str(cfg.get("period", "5y"))
        for sym in missing:
            df_sym, _ = data_hub.get_ohlcv(sym, start=cfg.get("start_date"), end=cfg.get("end_date"), period=period)
            ohlcv_by_symbol[sym] = df_sym

    # Build causal features + forward return target per symbol
    strategy_ohlcv = {s: ohlcv_by_symbol[s] for s in symbols if s in ohlcv_by_symbol}
    feat_df = build_feature_matrix(strategy_ohlcv)
    if feat_df.empty:
        raise ValueError("Feature matrix is empty; cannot run ML Strategy Lab")

    target_frames: list[pd.DataFrame] = []
    for sym, df_s in strategy_ohlcv.items():
        frame = df_s.copy()
        frame["date"] = pd.to_datetime(frame["date"]).dt.tz_localize(None)
        frame = frame.sort_values("date").drop_duplicates(subset=["date"])
        close_col = "adj_close" if "adj_close" in frame.columns else "close"
        px = pd.to_numeric(frame[close_col], errors="coerce")
        fwd = px.shift(-horizon) / px - 1.0
        target_frames.append(pd.DataFrame({"date": frame["date"], "symbol": sym, "target": fwd}))

    panel = feat_df.merge(pd.concat(target_frames, ignore_index=True), on=["date", "symbol"], how="inner")
    feature_cols = [c for c in feat_df.columns if c not in {"date", "symbol"}]
    panel = panel.dropna(subset=["target"]).sort_values(["date", "symbol"]).reset_index(drop=True)

    unique_dates = pd.DatetimeIndex(panel["date"].unique()).sort_values()
    n_dates = len(unique_dates)
    n_splits = int(cfg.get("n_splits", preset_params.get("n_splits", 5)))
    purge_sessions = int(cfg.get("purge_sessions", max(horizon, preset_params.get("purge_sessions", 5))))
    embargo_sessions = int(cfg.get("embargo_sessions", preset_params.get("embargo_sessions", 2)))
    train_sessions = int(cfg.get("train_sessions", min(504, max(40, int(n_dates * 0.45)))))
    val_sessions = int(cfg.get("val_sessions", min(126, max(15, int(n_dates * 0.12)))))

    splits = purged_walk_forward_splits(
        trading_dates=unique_dates,
        n_splits=n_splits,
        train_sessions=train_sessions,
        val_sessions=val_sessions,
        purge_sessions=purge_sessions,
        embargo_sessions=embargo_sessions,
        holdout_start=cfg.get("holdout_start"),
    )

    oos_records: list[pd.DataFrame] = []
    fold_metrics: list[dict[str, Any]] = []
    selected_feature_union: list[str] = []
    model_family_used = "lightgbm"
    fallback_reason: str | None = None

    for sp in splits:
        train_dates = set(unique_dates[sp["train_indices"]])
        val_dates = set(unique_dates[sp["val_indices"]])
        train_df = panel[panel["date"].isin(train_dates)].copy()
        val_df = panel[panel["date"].isin(val_dates)].copy()
        if train_df.empty or val_df.empty:
            continue

        # Strictly inside training fold: IC + greedy corr>0.9 + BH-FDR selection
        sel_res = select_features_ic_fdr(
            train_df,
            train_df["target"],
            feature_cols=feature_cols,
            corr_threshold=corr_threshold,
            fdr_alpha=fdr_alpha,
        )
        fold_feats = sel_res["selected_features"]
        if not fold_feats:
            # Keep top uncorrelated features by |IC| if strict BH-FDR yields empty set on short horizon
            uncorr_ranked = [r["feature"] for r in sel_res["ic_table"] if r["feature"] not in sel_res["dropped_correlated"]]
            fold_feats = uncorr_ranked[: min(5, len(uncorr_ranked))] or feature_cols[:5]
        selected_feature_union = list(dict.fromkeys([*selected_feature_union, *fold_feats]))

        x_train = train_df[fold_feats]
        y_train = train_df["target"].to_numpy(dtype=float)
        x_val = val_df[fold_feats]

        # 1. Linear baseline (Ridge)
        ridge_pipe = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("scaler", StandardScaler()),
                ("model", Ridge(alpha=10.0)),
            ]
        )
        ridge_pipe.fit(x_train, y_train)
        ridge_pred = ridge_pipe.predict(x_val)

        # 2. Tabular GBDT (LightGBM with HistGradientBoosting fallback)
        gbdt_est, model_family_used, fallback_reason = _create_gbdt_regressor(random_state=42)
        gbdt_pipe = Pipeline(
            [
                ("imputer", SimpleImputer(strategy="median")),
                ("model", gbdt_est),
            ]
        )
        gbdt_pipe.fit(x_train, y_train)
        gbdt_pred = gbdt_pipe.predict(x_val)

        fold_oos = val_df[["date", "symbol", "target"]].copy()
        fold_oos["ridge_pred"] = ridge_pred
        fold_oos["gbdt_pred"] = gbdt_pred
        fold_oos["fold"] = sp["fold"]
        oos_records.append(fold_oos)

        fold_metrics.append(
            {
                "fold": sp["fold"],
                "train_start": sp["train_start"],
                "train_end": sp["train_end"],
                "val_start": sp["val_start"],
                "val_end": sp["val_end"],
                "n_features_selected": len(fold_feats),
                "fdr_significant_count": len(sel_res["selected_features"]),
                "ridge_oos_ic": round(_compute_oos_spearman_ic(fold_oos, "ridge_pred"), 6),
                "gbdt_oos_ic": round(_compute_oos_spearman_ic(fold_oos, "gbdt_pred"), 6),
            }
        )

    if not oos_records:
        raise ValueError("No out-of-sample predictions generated across purged walk-forward splits")

    oos_all = pd.concat(oos_records, ignore_index=True).sort_values(["date", "symbol"]).reset_index(drop=True)
    ridge_oos_ic = _compute_oos_spearman_ic(oos_all, "ridge_pred")
    gbdt_oos_ic = _compute_oos_spearman_ic(oos_all, "gbdt_pred")

    # Convert winning or GBDT OOS scores to top-quantile long-only weights and run backtest
    oos_weights = _predictions_to_long_only_weights(
        oos_all,
        symbols=symbols,
        pred_col="gbdt_pred",
        top_quantile=top_quantile,
        rebalance_frequency=rebalance_freq,
        max_stock_weight=max_stock_weight,
        max_sector_weight=max_sector_weight,
        sector_map=sector_map,
    )

    run_id = str(cfg.get("run_id") or f"ml-{uuid.uuid4().hex[:12]}")
    oos_start = pd.Timestamp(oos_weights.index[0]).strftime("%Y-%m-%d")
    oos_end = pd.Timestamp(oos_weights.index[-1]).strftime("%Y-%m-%d")

    bt_report = run_backtest(
        {
            "run_id": f"{run_id}-bt",
            "name": f"ml_{model_family_used}_walkforward",
            "strategy_type": "buy_and_hold",
            "symbols": symbols,
            "sector_map": sector_map,
            "start_date": oos_start,
            "end_date": oos_end,
            "rebalance_frequency": rebalance_freq,
            "max_stock_weight": max_stock_weight,
            "max_sector_weight": max_sector_weight,
            "cost_config": cfg.get("cost_config", {}),
            "ohlcv_by_symbol": ohlcv_by_symbol,
            "precomputed_weights": oos_weights,
            "n_trials": 2,
            "register_run": False,
        },
        data_hub=data_hub,
        settings=resolved_settings,
    )

    colab_manifest = None
    if cfg.get("generate_colab_job"):
        colab_manifest = build_colab_gpu_job(
            {"symbols": symbols, "model_family": model_family_used, "params": {"horizon_sessions": horizon}},
            settings=resolved_settings,
        )

    artifact_rel = f"ml/{run_id}.json"
    created_at = datetime.now(timezone.utc).isoformat()
    result = {
        "run_id": run_id,
        "model_family": model_family_used,
        "lightgbm_fallback_reason": fallback_reason,
        "symbols": symbols,
        "horizon_sessions": horizon,
        "ridge_oos_ic": round(float(ridge_oos_ic), 6),
        "gbdt_oos_ic": round(float(gbdt_oos_ic), 6),
        "gbdt_beats_ridge": bool(gbdt_oos_ic > ridge_oos_ic),
        "selected_features": selected_feature_union,
        "fold_metrics": fold_metrics,
        "backtest": bt_report,
        "colab_manifest": colab_manifest,
        "artifact_path": artifact_rel,
        "created_at": created_at,
        "disclaimer": DEFAULT_DISCLAIMER,
    }

    artifacts.write_json(artifact_rel, result)
    registry.register_run(
        run_id=run_id,
        run_type="ml",
        name=f"ml_{model_family_used}_walkforward",
        config={"symbols": symbols, "horizon_sessions": horizon, "top_quantile": top_quantile, "n_splits": n_splits},
        metrics={
            "ridge_oos_ic": result["ridge_oos_ic"],
            "gbdt_oos_ic": result["gbdt_oos_ic"],
            "sharpe_ratio": bt_report["metrics"].get("sharpe_ratio"),
            "total_return": bt_report["metrics"].get("total_return"),
        },
        artifact_path=artifact_rel,
        data_version=f"{oos_start}:{oos_end}",
        holdout_used=False,
    )
    return result
