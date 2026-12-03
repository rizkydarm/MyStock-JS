"""Read-only GET endpoints for MyStockApp web UI and agent inspection."""

from __future__ import annotations

from collections.abc import Callable
import math
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException, Query, Request, status
from fastapi.responses import FileResponse

from agent.compute.risk import compute_returns_and_risk
from agent.data_service.data_hub import DataHub
from agent.data_service.timeline_updater import DailyTimelineUpdater
from agent.data_service.validators import validate_us_ticker, validate_us_tickers
from agent.indicators.engine import compute_indicators, compute_technical_summary
from agent.indicators.regime import assess_market_regime
from agent.paper_trading.dca_engine import PaperDcaEngine
from agent.real_portfolio.tracker import RealPortfolioTracker
from api.schemas.common import DEFAULT_DISCLAIMER
from api.storage.artifacts_store import ArtifactsStore
from api.storage.registry_repo import RegistryRepo
from api.storage.theses_repo import ThesesRepo
from api.storage.watchlists_repo import WatchlistsRepo
from config.presets import load_universe_config
from config.settings import Settings, get_settings

router = APIRouter(prefix="/api/read", tags=["read"])

VALID_CANDLE_PERIODS: set[str] = {
    "1mo",
    "3mo",
    "6mo",
    "ytd",
    "1y",
    "2y",
    "3y",
    "5y",
    "10y",
    "max",
}


def _get_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def _get_timeline_updater(request: Request) -> DailyTimelineUpdater | None:
    updater = getattr(request.app.state, "timeline_updater", None)
    return updater if isinstance(updater, DailyTimelineUpdater) else None


def _stale_callback(request: Request) -> Callable[[str, bool], bool] | None:
    updater = _get_timeline_updater(request)
    if updater is not None and updater.is_running:
        return updater.enqueue_symbol
    return None


def _clean_num(val: Any, digits: int = 6) -> float | None:
    if val is None:
        return None
    try:
        num = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(num) or math.isinf(num):
        return None
    return round(num, digits)


def _vix_regime_from_price(vix_price: float | None) -> dict[str, Any] | None:
    if vix_price is None:
        return None
    if vix_price >= 30.0:
        label = "Crisis"
    elif vix_price >= 20.0:
        label = "Elevated"
    elif vix_price >= 14.0:
        label = "Normal"
    else:
        label = "Calm"
    return {
        "regime": label.lower(),
        "label": label,
        "vix": round(float(vix_price), 2),
        "volatility_indicator_name": "vix",
        "volatility_symbol": "^VIX",
    }


def _enrich_backtest_validation(report: dict[str, Any]) -> dict[str, Any]:
    """Ensure backtest payload exposes convenient validation summary fields."""
    out = dict(report)
    wf = out.get("walk_forward") or {}
    mt = out.get("multiple_testing") or {}
    bias = out.get("bias_checks") or {}
    metrics = out.get("metrics") or {}
    pbo_raw = mt.get("pbo")
    pbo_val = pbo_raw.get("pbo") if isinstance(pbo_raw, dict) else pbo_raw
    ras_raw = mt.get("ras")
    ras_val = ras_raw.get("ras_adjusted_sharpe_best") if isinstance(ras_raw, dict) else ras_raw
    lookahead = bias.get("lookahead") if isinstance(bias, dict) else {}

    out.setdefault(
        "validation",
        {
            "holdout_locked": bool(out.get("holdout_used", False)),
            "lookahead_passed": bool(lookahead.get("passed", True)) if isinstance(lookahead, dict) else True,
            "dsr": metrics.get("dsr") if metrics.get("dsr") is not None else metrics.get("deflated_sharpe"),
            "n_splits": wf.get("n_splits"),
            "purge_days": wf.get("purge_sessions"),
            "embargo_days": wf.get("embargo_sessions"),
            "pbo": pbo_val,
            "ras": ras_val,
        },
    )
    if "symbol" not in out and isinstance(out.get("symbols"), list) and out["symbols"]:
        out["symbol"] = out["symbols"][0]
    return out


@router.get("/health")
def health(request: Request) -> dict[str, Any]:
    """Return service health and boundary compliance metadata."""
    settings = _get_settings(request)
    updater = _get_timeline_updater(request)
    return {
        "status": "ok",
        "service": "MyStockApp",
        "universe": "US_STOCKS_ETFS_USD",
        "provider": "yahoo_finance",
        "live_trading_enabled": False,
        "broker_connected": False,
        "data_dir": str(settings.data_dir),
        "timeline_updater": (
            updater.get_status()
            if updater is not None
            else {"enabled": bool(settings.timeline_auto_refresh_enabled), "running": False}
        ),
        "disclaimer": DEFAULT_DISCLAIMER,
    }


@router.get("/universe")
def get_universe() -> dict[str, Any]:
    """Return configured US equities and ETFs universe from config/universe.yaml."""
    universe = load_universe_config()
    instruments = universe.get("instruments", [])
    return {
        "instruments": instruments,
        "count": len(instruments),
        "currency": "USD",
        "provider": "yahoo_finance",
    }


def _compute_trailing_returns(
    hub: DataHub,
    sym: str,
    q: dict[str, Any],
    allow_index: bool = False,
    on_stale: Callable[[str, bool], bool] | None = None,
) -> dict[str, float | None]:
    """Deterministically compute 7D % and 1M % trailing returns from daily OHLCV bars."""
    result: dict[str, float | None] = {"change_7d_pct": None, "change_1m_pct": None}
    try:
        df, _ = hub.get_ohlcv(
            sym,
            period="3mo",
            allow_index=allow_index,
            allow_stale_while_revalidate=True,
            on_stale=on_stale,
        )
        if df is None or df.empty:
            return result
        dates = pd.to_datetime(df["date"]).dt.tz_localize(None).dt.normalize()
        price_val = q.get("price")
        if price_val is not None and float(price_val) > 0:
            latest_close = float(price_val)
        else:
            latest_close = float(df["close"].iloc[-1])
        as_of = pd.Timestamp(q.get("as_of_date") or dates.iloc[-1]).tz_localize(None).normalize()

        for key, days in (("change_7d_pct", 7), ("change_1m_pct", 30)):
            cutoff = as_of - pd.Timedelta(days=days)
            prior = df[dates <= cutoff]
            if not prior.empty:
                base_close = float(prior["close"].iloc[-1])
                if base_close > 0:
                    result[key] = round(((latest_close / base_close) - 1.0) * 100.0, 4)
    except Exception:  # noqa: BLE001
        return result
    return result


@router.get("/quotes")
def get_quotes(
    request: Request,
    symbols: str = Query(default="SPY,QQQ,VOO,^VIX", description="Comma-separated US tickers"),
) -> dict[str, Any]:
    """Return latest Yahoo Finance USD quotes for validated US tickers."""
    raw_list = [part.strip() for part in symbols.split(",") if part.strip()]
    if not raw_list:
        raise HTTPException(
            status_code=422,
            detail="At least one US ticker symbol is required.",
        )
    try:
        validated = validate_us_tickers(raw_list, allow_index=True)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    settings = _get_settings(request)
    hub = DataHub(settings=settings)
    on_stale = _stale_callback(request)
    quotes: list[dict[str, Any]] = []
    errors: dict[str, str] = {}
    vix_price: float | None = None

    for sym in validated:
        try:
            is_index = sym.startswith("^")
            q = hub.get_quote(sym, allow_index=is_index)
            trailing = _compute_trailing_returns(hub, sym, q, allow_index=is_index, on_stale=on_stale)
            enriched = {**q, **trailing}
            if not is_index and enriched.get("market_cap") is None:
                try:
                    enriched["market_cap"] = hub.get_market_cap(sym)
                except Exception:  # noqa: BLE001
                    pass
            quotes.append(enriched)
            if sym == "^VIX" and enriched.get("price") is not None:
                vix_price = float(enriched["price"])
        except Exception as exc:  # noqa: BLE001
            errors[sym] = str(exc)

    return {
        "quotes": quotes,
        "count": len(quotes),
        "errors": errors,
        "regime": _vix_regime_from_price(vix_price),
        "provider": "yahoo_finance",
        "currency": "USD",
        "disclaimer": DEFAULT_DISCLAIMER,
    }


@router.get("/candles/{symbol}")
def get_candles(
    symbol: str,
    request: Request,
    period: str = Query(default="1y"),
) -> dict[str, Any]:
    """Return daily OHLCV candles and deterministic technical indicators for a US ticker."""
    try:
        sym = validate_us_ticker(symbol, allow_index=True)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    period_norm = period.strip().lower()
    if period_norm not in VALID_CANDLE_PERIODS:
        raise HTTPException(
            status_code=422,
            detail=(
                f"Invalid period '{period}'. "
                f"Allowed periods: {', '.join(sorted(VALID_CANDLE_PERIODS))}."
            ),
        )

    settings = _get_settings(request)
    hub = DataHub(settings=settings)
    try:
        df, meta = hub.get_ohlcv(
            sym,
            period=period_norm,
            allow_index=sym.startswith("^"),
            allow_stale_while_revalidate=True,
            on_stale=_stale_callback(request),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unable to load candles for {sym}: {exc}",
        ) from exc

    if df is None or df.empty:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No candle bars available for {sym}.",
        )

    ind_df = compute_indicators(df)
    summary = compute_technical_summary(ind_df, source=meta.get("source", "yahoo_finance"))

    bars: list[dict[str, Any]] = []
    indicator_cols = [
        "sma_20",
        "sma_50",
        "sma_200",
        "ema_20",
        "bb_upper",
        "bb_middle",
        "bb_lower",
        "rsi_14",
        "macd",
        "macd_signal",
        "macd_hist",
        "atr_14",
    ]
    indicators_series: dict[str, list[float | None]] = {col: [] for col in indicator_cols}

    for _, row in ind_df.iterrows():
        date_str = pd.Timestamp(row["date"]).strftime("%Y-%m-%d")
        bar: dict[str, Any] = {
            "date": date_str,
            "open": _clean_num(row.get("open"), 4),
            "high": _clean_num(row.get("high"), 4),
            "low": _clean_num(row.get("low"), 4),
            "close": _clean_num(row.get("close"), 4),
            "adj_close": _clean_num(row.get("adj_close"), 4),
            "volume": _clean_num(row.get("volume"), 2) or 0.0,
            "symbol": sym,
        }
        for col in indicator_cols:
            val = _clean_num(row.get(col), 4)
            bar[col] = val
            indicators_series[col].append(val)
        bars.append(bar)

    return {
        "symbol": sym,
        "period": period_norm,
        "source": meta.get("source", "yahoo_finance"),
        "as_of_date": meta.get("as_of_date"),
        "cache_hit": bool(meta.get("cache_hit", False)),
        "stale_refresh_queued": bool(meta.get("stale_refresh_queued", False)),
        "label": "computed",
        "bars": bars,
        "indicators": indicators_series,
        "technical_summary": summary,
        "disclaimer": DEFAULT_DISCLAIMER,
    }


@router.get("/issuer/{symbol}")
def get_issuer(symbol: str, request: Request) -> dict[str, Any]:
    """Return Yahoo Finance issuer/ETF profile, quote, ETF fund data, technical summary, and risk metrics."""
    try:
        sym = validate_us_ticker(symbol, allow_index=True)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    settings = _get_settings(request)
    hub = DataHub(settings=settings)
    snap = hub.get_issuer_snapshot(
        sym,
        allow_stale_while_revalidate=True,
        on_stale=_stale_callback(request),
    )
    return {
        **snap,
        "disclaimer": DEFAULT_DISCLAIMER,
    }


@router.get("/issuer/{symbol}/extended")
def get_issuer_extended(
    symbol: str,
    request: Request,
    news_limit: int = Query(default=15, ge=1, le=30),
    filings_limit: int = Query(default=15, ge=1, le=30),
) -> dict[str, Any]:
    """Return extended issuer data: financials, earnings/analysts, dividends, SEC filings, and scored news."""
    try:
        sym = validate_us_ticker(symbol, allow_index=True)
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail=str(exc),
        ) from exc

    settings = _get_settings(request)
    hub = DataHub(settings=settings)
    is_index = sym.startswith("^")

    fundamentals: dict[str, Any] = {}
    quote_type = "INDEX" if is_index else "EQUITY"
    if not is_index:
        try:
            fundamentals = hub.get_fundamentals_snapshot(sym)
        except Exception:  # noqa: BLE001
            fundamentals = {}
        raw_qt = str(fundamentals.get("quote_type") or "").upper()
        if raw_qt in {"ETF", "MUTUALFUND"} or fundamentals.get("fund_family"):
            quote_type = "ETF"
        elif raw_qt:
            quote_type = raw_qt

    dividends_splits: dict[str, Any] | None = None
    financials: dict[str, Any] | None = None
    earnings_analysts: dict[str, Any] | None = None
    sec_filings: dict[str, Any] | None = None

    if not is_index:
        dividends_splits = hub.get_dividends_and_splits(sym)
        if quote_type != "ETF":
            financials = hub.get_financial_statements(sym)
            earnings_analysts = hub.get_earnings_and_analysts(sym)
            sec_filings = hub.get_sec_filings(sym, limit=filings_limit)

    news = hub.get_ticker_news(sym, limit=news_limit)

    return {
        "symbol": sym,
        "quote_type": quote_type,
        "dividends_splits": dividends_splits,
        "financials": financials,
        "earnings_analysts": earnings_analysts,
        "sec_filings": sec_filings,
        "news": news,
        "disclaimer": DEFAULT_DISCLAIMER,
    }


@router.get("/watchlists")
def read_watchlists(request: Request) -> dict[str, Any]:
    """Read-only listing of all personal US watchlists."""
    settings = _get_settings(request)
    items = WatchlistsRepo(settings).list_watchlists()
    return {"watchlists": items, "count": len(items)}


def _enrich_screener_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    enriched: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        item.setdefault("annualised_volatility", item.get("annualized_vol"))
        item.setdefault("momentum_3m", item.get("momentum_60d_pct"))
        enriched.append(item)
    return enriched


@router.get("/screener/latest")
def read_screener_latest(request: Request) -> dict[str, Any]:
    """Return the latest stored US screener snapshot (or empty snapshot if none)."""
    settings = _get_settings(request)
    runs = RegistryRepo(settings).list_runs(run_type="screener", limit=1)
    if not runs:
        return {
            "run_id": None,
            "created_at": None,
            "criteria": {},
            "total_scanned": 0,
            "matched_count": 0,
            "results": [],
            "matches": [],
            "disclaimer": DEFAULT_DISCLAIMER,
        }
    latest = runs[0]
    artifact_path = latest.get("artifact_path")
    if artifact_path:
        try:
            payload = ArtifactsStore(settings).read_json(artifact_path)
            if isinstance(payload, dict):
                rows = _enrich_screener_rows(payload.get("results", []))
                payload["results"] = rows
                payload.setdefault("matches", rows)
                return payload
        except Exception:
            pass
    return {
        "run_id": latest["run_id"],
        "created_at": latest["created_at"],
        "criteria": (latest.get("config") or {}).get("criteria", {}),
        "total_scanned": (latest.get("metrics") or {}).get("total_scanned", 0),
        "matched_count": (latest.get("metrics") or {}).get("matched_count", 0),
        "results": [],
        "matches": [],
        "disclaimer": DEFAULT_DISCLAIMER,
    }


@router.get("/screener/runs")
def read_screener_runs(request: Request) -> dict[str, Any]:
    """List historical screener runs newest first."""
    settings = _get_settings(request)
    runs = RegistryRepo(settings).list_runs(run_type="screener", limit=50)
    artifacts = ArtifactsStore(settings)
    enriched: list[dict[str, Any]] = []
    for run in runs:
        item = dict(run)
        item["match_count"] = (run.get("metrics") or {}).get("matched_count", 0)
        if run.get("artifact_path"):
            try:
                snap = artifacts.read_json(run["artifact_path"])
                if isinstance(snap, dict):
                    rows = _enrich_screener_rows(snap.get("results", []))
                    item["results"] = rows
                    item["matches"] = rows
                    item["criteria"] = snap.get("criteria", {})
            except Exception:
                pass
        enriched.append(item)
    return {"runs": enriched, "count": len(enriched)}


@router.get("/research/reports")
def read_research_reports(request: Request) -> dict[str, Any]:
    """List stored cited AI research reports newest first."""
    settings = _get_settings(request)
    reports = RegistryRepo(settings).list_research_reports(limit=50)
    formatted: list[dict[str, Any]] = []
    for rep in reports:
        data = rep.get("report_data") or {}
        formatted.append(
            {
                **rep,
                "symbol": rep.get("symbol_or_topic"),
                "title": data.get("title") or f"{rep.get('symbol_or_topic')} ({rep.get('skill') or 'research'})",
                "citation_count": len(rep.get("citations") or []),
            }
        )
    return {"reports": formatted, "count": len(formatted)}


@router.get("/research/reports/{report_id}")
def read_research_report_detail(report_id: str, request: Request) -> dict[str, Any]:
    """Return full details, Markdown body, citations, and export paths for a research report."""
    settings = _get_settings(request)
    rep = RegistryRepo(settings).get_research_report(report_id)
    if rep is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Research report '{report_id}' not found.",
        )
    data = rep.get("report_data") or {}
    md_text = data.get("markdown") or data.get("markdown_body") or ""
    if not md_text and rep.get("md_path"):
        try:
            md_file = ArtifactsStore(settings).resolve_artifact_path(rep["md_path"])
            if md_file.is_file():
                md_text = md_file.read_text(encoding="utf-8")
        except Exception:
            pass
    citations = [
        {
            **c,
            "source": c.get("source") or f"{c.get('provider', 'yahoo_finance')} ({c.get('tool', 'tool')})",
            "claim": c.get("claim") or c.get("value_summary") or "",
        }
        for c in (rep.get("citations") or [])
        if isinstance(c, dict)
    ]
    return {
        **data,
        **rep,
        "citations": citations,
        "symbol": rep.get("symbol_or_topic"),
        "title": data.get("title") or f"{rep.get('symbol_or_topic')} Research Report",
        "markdown": md_text,
        "markdown_body": md_text,
        "disclaimer": data.get("disclaimer", DEFAULT_DISCLAIMER),
    }


@router.get("/artifacts/{artifact_rel_path:path}")
def read_artifact(artifact_rel_path: str, request: Request) -> FileResponse:
    """Safely serve a stored artifact (.md, .pdf, .json) inside data/artifacts/."""
    settings = _get_settings(request)
    store = ArtifactsStore(settings)
    try:
        target = store.resolve_artifact_path(artifact_rel_path)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=str(exc),
        ) from exc

    if not target.is_file():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Artifact '{artifact_rel_path}' not found.",
        )
    return FileResponse(path=target, filename=target.name)


@router.get("/backtests")
def read_backtests(request: Request) -> dict[str, Any]:
    """List recorded backtest runs newest first."""
    settings = _get_settings(request)
    runs = RegistryRepo(settings).list_runs(run_type="backtest", limit=50)
    enriched: list[dict[str, Any]] = []
    for run in runs:
        item = dict(run)
        syms = (run.get("config") or {}).get("symbols") or []
        item["strategy_name"] = run.get("name")
        item["symbols"] = syms
        item["symbol"] = syms[0] if syms else "US"
        enriched.append(item)
    return {"runs": enriched, "count": len(enriched)}


@router.get("/backtests/{run_id}")
def read_backtest_detail(run_id: str, request: Request) -> dict[str, Any]:
    """Return full backtest report including equity curve, baselines, bias checks, and trades."""
    settings = _get_settings(request)
    run = RegistryRepo(settings).get_run(run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Backtest run '{run_id}' not found.",
        )
    if run.get("artifact_path"):
        try:
            payload = ArtifactsStore(settings).read_json(run["artifact_path"])
            if isinstance(payload, dict):
                payload.setdefault("config_hash", run.get("config_hash"))
                return _enrich_backtest_validation(payload)
        except Exception:
            pass
    return _enrich_backtest_validation(
        {
            "run_id": run["run_id"],
            "strategy_name": run.get("name", ""),
            "symbols": (run.get("config") or {}).get("symbols", []),
            "holdout_used": run.get("holdout_used", False),
            "metrics": run.get("metrics", {}),
            "config_hash": run.get("config_hash", ""),
            "created_at": run.get("created_at"),
            "disclaimer": DEFAULT_DISCLAIMER,
        }
    )


@router.get("/paper-dca")
def read_paper_dca(request: Request) -> dict[str, Any]:
    """Read-only view of the isolated $100/month virtual DCA ledger (starts at $0.00)."""
    settings = _get_settings(request)
    return PaperDcaEngine(settings=settings).get_portfolio_view()


@router.get("/real-portfolio")
def read_real_portfolio(request: Request) -> dict[str, Any]:
    """Read-only view of the isolated Real Portfolio Tracker (zero broker connection)."""
    settings = _get_settings(request)
    return RealPortfolioTracker(settings=settings).get_portfolio_view()


@router.get("/ml/runs")
def read_ml_runs(request: Request) -> dict[str, Any]:
    """List P1 ML Strategy Lab runs newest first."""
    settings = _get_settings(request)
    runs = RegistryRepo(settings).list_runs(run_type="ml", limit=50)
    artifacts = ArtifactsStore(settings)
    enriched: list[dict[str, Any]] = []
    for run in runs:
        met = run.get("metrics") or {}
        cfg = run.get("config") or {}
        item: dict[str, Any] = {
            **run,
            "model_family": run.get("name", "ml"),
            "symbols": cfg.get("symbols", []),
            "ridge_oos_ic": met.get("ridge_oos_ic"),
            "gbdt_oos_ic": met.get("gbdt_oos_ic"),
            "oos_ic": met.get("gbdt_oos_ic") if met.get("gbdt_oos_ic") is not None else met.get("ridge_oos_ic"),
            "sharpe": met.get("sharpe_ratio"),
        }
        if run.get("artifact_path"):
            try:
                art = artifacts.read_json(run["artifact_path"])
                if isinstance(art, dict):
                    item["model_family"] = art.get("model_family", item["model_family"])
                    item["selected_features"] = art.get("selected_features", [])
                    item["fdr_passed_features"] = len(art.get("selected_features") or [])
                    item["colab_manifest"] = art.get("colab_manifest")
            except Exception:
                pass
        enriched.append(item)
    return {"runs": enriched, "count": len(enriched)}


@router.get("/registry/runs")
def read_registry_runs(
    request: Request,
    run_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    """List content-addressed experiment runs from run_registry.db."""
    settings = _get_settings(request)
    runs = RegistryRepo(settings).list_runs(run_type=run_type, limit=limit)
    return {"runs": runs, "count": len(runs)}


@router.get("/macro")
def read_macro(request: Request) -> dict[str, Any]:
    """Return US Treasury yield curve (^IRX..^TYX), FRED macro indicators, and market regime."""
    settings = _get_settings(request)
    hub = DataHub(settings=settings)
    yield_curve = hub.get_treasury_yield_curve()
    fred_macro = hub.get_fred_macro_snapshot()
    try:
        regime = assess_market_regime(hub)
    except Exception:  # noqa: BLE001
        regime = {"regime": "unavailable"}
    return {
        "treasury_yield_curve": yield_curve,
        "fred_macro": fred_macro,
        "regime": regime,
        "disclaimer": DEFAULT_DISCLAIMER,
    }


@router.get("/theses")
def read_theses(
    request: Request,
    status_filter: str | None = Query(default=None, alias="status"),
    symbol: str | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=200),
) -> dict[str, Any]:
    """Read-only listing of investment theses from theses.db."""
    settings = _get_settings(request)
    try:
        items = ThesesRepo(settings).list_theses(status=status_filter, symbol=symbol, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"theses": items, "count": len(items), "disclaimer": DEFAULT_DISCLAIMER}


@router.get("/theses/{thesis_id}")
def read_thesis_detail(thesis_id: str, request: Request) -> dict[str, Any]:
    """Read-only detail view of a single investment thesis with status transition timeline."""
    settings = _get_settings(request)
    thesis = ThesesRepo(settings).get_thesis(thesis_id)
    if thesis is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Thesis '{thesis_id}' not found.",
        )
    return {**thesis, "disclaimer": DEFAULT_DISCLAIMER}
