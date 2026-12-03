"""Google Colab GPU job script and command manifest generator (local-first, no remote execution)."""

from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import Settings, get_settings


def _render_colab_script(job_id: str, symbols: list[str], model_family: str, params: dict[str, Any]) -> str:
    """Generate a self-contained standalone Python script for Colab T4 GPU execution."""
    symbols_json = json.dumps(symbols)
    params_json = json.dumps(params, indent=2)
    return f'''"""Standalone MyStockApp ML Strategy Lab GPU training script ({job_id}).

Generated for execution on Google Colab via:
    colab run --gpu T4 <script_path>
Uses Yahoo Finance (yfinance) only, zero LLM API keys, long-only US equities/ETFs.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from scipy.stats import spearmanr

JOB_ID = {json.dumps(job_id)}
SYMBOLS = {symbols_json}
MODEL_FAMILY = {json.dumps(model_family)}
PARAMS = {params_json}


def main() -> None:
    try:
        import torch
        device = "cuda" if torch.cuda.is_available() else "cpu"
    except Exception:
        device = "cpu"
    print(f"[MyStockApp Colab Job {{JOB_ID}}] device={{device}}, symbols={{SYMBOLS}}")

    frames = []
    for sym in SYMBOLS:
        hist = yf.download(sym, period=PARAMS.get("period", "5y"), auto_adjust=False, progress=False)
        if hist.empty:
            continue
        close = hist["Close"].squeeze()
        ret_1d = close.pct_change()
        df = pd.DataFrame({{
            "date": hist.index,
            "symbol": sym,
            "mom_5d": close.pct_change(5),
            "mom_21d": close.pct_change(21),
            "vol_21d": ret_1d.rolling(21).std() * np.sqrt(252.0),
            "target": close.shift(-int(PARAMS.get("horizon_sessions", 5))) / close - 1.0,
        }}).dropna()
        frames.append(df)

    panel = pd.concat(frames, ignore_index=True).sort_values(["date", "symbol"])
    feature_cols = ["mom_5d", "mom_21d", "vol_21d"]
    split = int(len(panel) * 0.7)
    train_df, val_df = panel.iloc[:split], panel.iloc[split:]

    ridge = Ridge(alpha=10.0).fit(train_df[feature_cols], train_df["target"])
    ridge_pred = ridge.predict(val_df[feature_cols])
    ridge_ic = float(spearmanr(val_df["target"], ridge_pred).statistic)

    gbdt = HistGradientBoostingRegressor(max_depth=4, learning_rate=0.05, random_state=42)
    gbdt.fit(train_df[feature_cols], train_df["target"])
    gbdt_pred = gbdt.predict(val_df[feature_cols])
    gbdt_ic = float(spearmanr(val_df["target"], gbdt_pred).statistic)

    summary = {{
        "job_id": JOB_ID,
        "device": device,
        "model_family": MODEL_FAMILY,
        "ridge_oos_ic": ridge_ic,
        "gbdt_oos_ic": gbdt_ic,
        "n_train": int(len(train_df)),
        "n_val": int(len(val_df)),
    }}
    out_path = Path(f"colab_result_{{JOB_ID}}.json")
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
'''


def build_colab_gpu_job(
    config: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Generate a standalone Colab GPU training script and command manifest in data/artifacts/colab/."""
    cfg = dict(config or {})
    resolved_settings = settings or get_settings()
    resolved_settings.ensure_dirs()

    colab_dir = resolved_settings.artifacts_dir / "colab"
    colab_dir.mkdir(parents=True, exist_ok=True)

    job_id = str(cfg.get("job_id") or f"colab_{uuid.uuid4().hex[:10]}")
    symbols = [str(s).strip().upper() for s in cfg.get("symbols", ["AAPL", "MSFT", "NVDA", "SPY", "QQQ"])]
    model_family = str(cfg.get("model_family", "lightgbm"))
    gpu_type = str(cfg.get("gpu", "T4"))
    params = dict(cfg.get("params", {"horizon_sessions": 5, "period": "5y"}))

    script_path = colab_dir / f"{job_id}_train.py"
    manifest_path = colab_dir / f"{job_id}_manifest.json"

    script_text = _render_colab_script(job_id=job_id, symbols=symbols, model_family=model_family, params=params)
    script_path.write_text(script_text, encoding="utf-8")

    rel_script = str(script_path.relative_to(resolved_settings.artifacts_dir))
    rel_manifest = str(manifest_path.relative_to(resolved_settings.artifacts_dir))
    command = f"colab run --gpu {gpu_type} {script_path}"

    manifest = {
        "job_id": job_id,
        "status": "generated_local_only",
        "executed": False,
        "gpu": gpu_type,
        "model_family": model_family,
        "symbols": symbols,
        "script_path": str(script_path),
        "script_rel_path": rel_script,
        "manifest_path": str(manifest_path),
        "manifest_rel_path": rel_manifest,
        "command": command,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "notes": "Generated locally; run via colab-cli when user explicitly approves GPU compute units.",
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
