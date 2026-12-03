"""Server-side-only Agent Tools API router (strictly forbidden to browser origins)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field

from agent.backtest.engine import run_backtest
from agent.compute.calc import evaluate_calc
from agent.compute.portfolio import compute_portfolio_analytics, optimize_portfolio_weights
from agent.compute.risk import compute_returns_and_risk
from agent.compute.valuation import (
    compute_comps,
    compute_dcf,
    compute_financial_scores,
    compute_wacc,
)
from agent.data_service.data_hub import DataHub
from agent.data_service.validators import validate_us_ticker, validate_us_tickers
from agent.indicators.engine import compute_indicators, compute_technical_summary
from agent.ml.colab_runner import build_colab_gpu_job
from agent.ml.lab import run_ml_strategy_lab
from agent.paper_trading.dca_engine import KillSwitchActiveError, PaperDcaEngine
from agent.real_portfolio.tracker import RealPortfolioTracker
from agent.screener.screener import run_screener
from api.auth.guard import require_agent_auth
from api.storage.registry_repo import HoldoutSpentError
from api.storage.theses_repo import ThesesRepo
from config.settings import Settings, get_settings

router = APIRouter(
    prefix="/api/agent-tools",
    tags=["agent-tools"],
    dependencies=[Depends(require_agent_auth)],
)


class DispatchRequest(BaseModel):
    """Generic agent tool dispatch payload."""

    model_config = ConfigDict(extra="allow")

    tool: str = Field(min_length=1)
    payload: dict[str, Any] = Field(default_factory=dict)


class GenericPayload(BaseModel):
    """Flexible JSON payload wrapper for dedicated agent tool endpoints."""

    model_config = ConfigDict(extra="allow")


def _get_settings(request: Request) -> Settings:
    app_settings = getattr(request.app.state, "settings", None)
    return app_settings if isinstance(app_settings, Settings) else get_settings()


def _map_domain_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (HoldoutSpentError, KillSwitchActiveError)):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, LookupError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, ValueError):
        return HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_CONTENT, detail=str(exc))
    return HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc))


@router.post("/dispatch")
def dispatch_agent_tool(body: DispatchRequest, request: Request) -> dict[str, Any]:
    """Dispatch a named agent tool via agent.tools.dispatch_tool."""
    settings = _get_settings(request)
    try:
        from agent.tools.dispatcher import dispatch_tool

        return dispatch_tool(body.tool, body.payload, settings=settings)
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/data/fetch")
def fetch_market_data(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Fetch and cache US market data (quotes, OHLCV, fundamentals, ETF, news, SEC, FRED) from approved providers."""
    settings = _get_settings(request)
    data = body.model_dump()
    hub = DataHub(settings=settings)
    kind = str(data.get("kind", "ohlcv")).lower()
    force_refresh = bool(data.get("force_refresh", False))
    allow_index = bool(data.get("allow_index", False))

    try:
        if kind == "macro":
            raw_series = data.get("series_ids")
            series_ids = [str(s) for s in raw_series] if isinstance(raw_series, list) else None
            return {
                "treasury_yield_curve": hub.get_treasury_yield_curve(force_refresh=force_refresh),
                "fred_macro": hub.get_fred_macro_snapshot(series_ids=series_ids, force_refresh=force_refresh),
            }

        if kind == "quotes" or "symbols" in data:
            raw_syms = data.get("symbols") or ([data["symbol"]] if data.get("symbol") else [])
            syms = validate_us_tickers(raw_syms, allow_index=allow_index or any(str(s).startswith("^") for s in raw_syms))
            quotes = [
                hub.get_quote(s, force_refresh=force_refresh, allow_index=s.startswith("^"))
                for s in syms
            ]
            return {"kind": "quotes", "quotes": quotes, "count": len(quotes)}

        symbol = validate_us_ticker(str(data.get("symbol", "")), allow_index=allow_index)
        if kind == "quote":
            return hub.get_quote(symbol, force_refresh=force_refresh, allow_index=allow_index)
        if kind == "fundamentals":
            return hub.get_fundamentals_snapshot(symbol, force_refresh=force_refresh)
        if kind in {"etf_holdings", "fund_data"}:
            return hub.get_etf_fund_data(symbol, force_refresh=force_refresh)
        if kind == "financials":
            return hub.get_financial_statements(symbol, force_refresh=force_refresh)
        if kind == "earnings":
            return hub.get_earnings_and_analysts(symbol, force_refresh=force_refresh)
        if kind == "news":
            return hub.get_ticker_news(symbol, limit=int(data.get("limit", 15)), force_refresh=force_refresh)
        if kind == "sec_filings":
            return hub.get_sec_filings(
                symbol,
                limit=int(data.get("limit", 15)),
                include_xbrl=bool(data.get("include_xbrl", False)),
                force_refresh=force_refresh,
            )

        df, meta = hub.get_ohlcv(
            symbol,
            start=data.get("start"),
            end=data.get("end"),
            period=str(data.get("period", "1y")),
            force_refresh=force_refresh,
            allow_index=allow_index,
        )
        rows = df.copy()
        rows["date"] = rows["date"].dt.strftime("%Y-%m-%d")
        return {
            "symbol": symbol,
            "meta": meta,
            "rows": rows.to_dict(orient="records"),
        }
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/compute/indicators")
def compute_symbol_indicators(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Compute deterministic technical indicators and two-group vote for a US ticker."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        symbol = validate_us_ticker(str(data.get("symbol", "")), allow_index=bool(data.get("allow_index", False)))
        hub = DataHub(settings=settings)
        df, meta = hub.get_ohlcv(
            symbol,
            start=data.get("start"),
            end=data.get("end"),
            period=str(data.get("period", "1y")),
            allow_index=symbol.startswith("^"),
        )
        ind_df = compute_indicators(df)
        return compute_technical_summary(ind_df, source=meta.get("source", "yahoo_finance"))
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/compute/valuation")
def compute_valuation_endpoint(body: GenericPayload) -> dict[str, Any]:
    """Run deterministic financial math: calc, wacc, dcf, comps, or financial scores."""
    data = body.model_dump()
    method = str(data.get("method", "dcf")).lower()
    params = dict(data.get("params") or data)
    params.pop("method", None)
    try:
        if method == "calc":
            return evaluate_calc(
                expression=str(params.get("expression", "")),
                variables=params.get("variables"),
            )
        if method == "wacc":
            return compute_wacc(**params)
        if method == "comps":
            return compute_comps(**params)
        if method == "scores":
            return compute_financial_scores(**params)
        return compute_dcf(**params)
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/compute/risk")
def compute_risk_endpoint(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Run deterministic return/risk metrics or portfolio optimization."""
    settings = _get_settings(request)
    data = body.model_dump()
    mode = str(data.get("mode", "asset")).lower()
    try:
        if mode == "optimize":
            hub = DataHub(settings=settings)
            symbols = validate_us_tickers(data.get("symbols") or ["AAPL", "MSFT", "SPY"])
            closes: dict[str, Any] = {}
            for sym in symbols:
                df, _ = hub.get_ohlcv(sym, period=str(data.get("period", "2y")))
                closes[sym] = df.set_index("date")["close"]
            import pandas as pd

            ret_df = pd.DataFrame(closes).pct_change().dropna()
            return optimize_portfolio_weights(
                ret_df,
                method=str(data.get("method", "min_variance")),
                max_weight=float(data.get("max_weight", 0.35)),
                risk_free_rate=float(data.get("risk_free_rate", settings.risk_free_rate)),
            )

        if mode == "portfolio":
            return compute_portfolio_analytics(
                holdings_valued=data.get("holdings_valued", []),
                nav_series=data.get("nav_series"),
                cash_flows=data.get("cash_flows"),
                risk_free_rate=float(data.get("risk_free_rate", settings.risk_free_rate)),
            )

        if "prices" in data:
            return compute_returns_and_risk(
                prices=data["prices"],
                benchmark=data.get("benchmark"),
                risk_free_rate=float(data.get("risk_free_rate", settings.risk_free_rate)),
            )

        symbol = validate_us_ticker(str(data.get("symbol", "SPY")), allow_index=True)
        hub = DataHub(settings=settings)
        df, meta = hub.get_ohlcv(symbol, period=str(data.get("period", "1y")), allow_index=symbol.startswith("^"))
        bench_df = None
        bench_sym = data.get("benchmark_symbol")
        if bench_sym:
            b_sym = validate_us_ticker(str(bench_sym), allow_index=True)
            bench_df, _ = hub.get_ohlcv(b_sym, period=str(data.get("period", "1y")), allow_index=b_sym.startswith("^"))
        return compute_returns_and_risk(
            prices=df,
            benchmark=bench_df,
            risk_free_rate=float(data.get("risk_free_rate", settings.risk_free_rate)),
            source=meta.get("source", "yahoo_finance"),
            as_of_date=meta.get("as_of_date"),
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/screener/run")
def run_screener_endpoint(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Run US equity/ETF screener and persist snapshot artifact + registry entry."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        return run_screener(
            criteria=data.get("criteria"),
            symbols=data.get("symbols"),
            settings=settings,
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/research/report")
def create_research_report_endpoint(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Create a cited research report with Markdown & PDF exports."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        from agent.research.reporter import create_research_report

        return create_research_report(
            symbol_or_topic=str(data.get("symbol_or_topic") or data.get("symbol") or ""),
            question=str(data.get("question", "")),
            skill=str(data.get("skill", "company_snapshot")),
            thesis_notes=str(data.get("thesis_notes", "")),
            custom_claims=data.get("custom_claims"),
            settings=settings,
            topic_mode=str(data.get("topic_mode", "auto")),
            benchmark_symbol=data.get("benchmark_symbol"),
            structured_sections=data.get("structured_sections"),
            include_macro=data.get("include_macro"),
            include_news=bool(data.get("include_news", True)),
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/backtest/run")
def run_backtest_endpoint(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Run an honest event-driven US backtest with SPY/QQQ baselines and holdout lock."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        return run_backtest(data, settings=settings)
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/paper-dca/configure")
def configure_paper_dca(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Configure $100/month Paper DCA schedule and target weights (paper_dca.db ONLY)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        engine = PaperDcaEngine(settings=settings)
        return engine.configure(
            monthly_contribution_usd=float(data.get("monthly_contribution_usd", settings.default_dca_monthly_usd)),
            contribution_day=int(data.get("contribution_day", settings.default_dca_day_of_month)),
            target_weights=data.get("target_weights"),
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/paper-dca/execute")
def execute_paper_dca(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Execute a virtual DCA contribution & buy cycle (paper_dca.db ONLY)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        engine = PaperDcaEngine(settings=settings)
        return engine.contribute_and_buy(
            as_of_date=data.get("as_of_date"),
            amount_usd=data.get("amount_usd"),
            target_weights=data.get("target_weights"),
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/paper-dca/replay")
def replay_paper_dca(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Run an accelerated historical $100/month DCA replay (paper_dca.db ONLY)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        engine = PaperDcaEngine(settings=settings)
        return engine.replay_historical_dca(
            start_date=data["start_date"],
            end_date=data["end_date"],
            target_weights=data.get("target_weights"),
            monthly_contribution_usd=float(data.get("monthly_contribution_usd", settings.default_dca_monthly_usd)),
            contribution_day=int(data.get("contribution_day", settings.default_dca_day_of_month)),
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Missing required field: {exc}",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/paper-dca/kill-switch")
def toggle_paper_dca_kill_switch(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Toggle the Paper DCA kill switch (paper_dca.db ONLY)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        engine = PaperDcaEngine(settings=settings)
        return engine.set_kill_switch(
            active=bool(data.get("active", True)),
            reason=str(data.get("reason", "")),
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/real-portfolio/holdings")
def upsert_real_holding(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Upsert a manual holding in Real Portfolio Tracker (real_portfolio.db ONLY)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        tracker = RealPortfolioTracker(settings=settings)
        holding = tracker.upsert_holding(
            ticker=str(data["ticker"]),
            shares=float(data["shares"]),
            average_cost=float(data["average_cost"]),
            purchase_date=str(data["purchase_date"]),
            sector=str(data.get("sector", "")),
            notes=str(data.get("notes", "")),
            holding_id=data.get("holding_id"),
        )
        return {"holding": holding, "portfolio": tracker.get_portfolio_view()}
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Missing required field: {exc}",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/real-portfolio/sell")
def record_real_sale(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Record a manual sale in Real Portfolio Tracker (real_portfolio.db ONLY)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        tracker = RealPortfolioTracker(settings=settings)
        sale = tracker.record_sale(
            ticker=str(data["ticker"]),
            shares_sold=float(data["shares_sold"]),
            sell_price=float(data["sell_price"]),
            sell_date=str(data["sell_date"]),
            notes=str(data.get("notes", "")),
        )
        return {"sale": sale, "portfolio": tracker.get_portfolio_view()}
    except KeyError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Missing required field: {exc}",
        ) from exc
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.delete("/real-portfolio/holdings/{holding_id}")
def delete_real_holding(holding_id: int, request: Request) -> dict[str, Any]:
    """Delete a holding row from Real Portfolio Tracker (real_portfolio.db ONLY)."""
    settings = _get_settings(request)
    try:
        tracker = RealPortfolioTracker(settings=settings)
        res = tracker.delete_holding(holding_id)
        if not res.get("deleted"):
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Holding {holding_id} not found.",
            )
        return res
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/real-portfolio/import-csv")
def import_real_portfolio_csv(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Import CSV holdings into Real Portfolio Tracker (real_portfolio.db ONLY)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        tracker = RealPortfolioTracker(settings=settings)
        return tracker.import_csv_text(
            csv_text=str(data.get("csv_text", "")),
            replace=bool(data.get("replace", False)),
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/ml/run")
def run_ml_lab_endpoint(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Run P1 ML Strategy Lab walk-forward experiment (Ridge vs GBDT)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        return run_ml_strategy_lab(data, settings=settings)
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/ml/colab-job")
def build_colab_job_endpoint(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Generate a standalone Google Colab GPU script and command manifest."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        return build_colab_gpu_job(data, settings=settings)
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/theses")
def create_thesis_endpoint(body: GenericPayload, request: Request) -> dict[str, Any]:
    """Create a new investment thesis in isolated theses.db (server-side ONLY)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        return ThesesRepo(settings).create_thesis(
            symbol_or_topic=str(data.get("symbol_or_topic") or data.get("symbol") or ""),
            title=str(data.get("title") or ""),
            thesis_type=str(data.get("thesis_type") or "equity"),
            status=str(data.get("status") or "IDEA"),
            conviction=str(data.get("conviction") or "medium"),
            summary=str(data.get("summary") or ""),
            entry_criteria=data.get("entry_criteria"),
            invalidation_triggers=data.get("invalidation_triggers"),
            catalysts=data.get("catalysts"),
            target_price=data.get("target_price"),
            stop_price=data.get("stop_price"),
            review_due_date=str(data.get("review_due_date") or ""),
            linked_report_ids=data.get("linked_report_ids"),
            outcome_notes=str(data.get("outcome_notes") or ""),
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.patch("/theses/{thesis_id}")
def update_thesis_endpoint(thesis_id: str, body: GenericPayload, request: Request) -> dict[str, Any]:
    """Update editable fields on an existing thesis (server-side ONLY)."""
    settings = _get_settings(request)
    try:
        return ThesesRepo(settings).update_thesis(thesis_id, **body.model_dump())
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.post("/theses/{thesis_id}/transition")
def transition_thesis_endpoint(thesis_id: str, body: GenericPayload, request: Request) -> dict[str, Any]:
    """Transition a thesis status (IDEA -> ENTRY_READY -> ACTIVE -> CLOSED)."""
    settings = _get_settings(request)
    data = body.model_dump()
    try:
        return ThesesRepo(settings).transition_status(
            thesis_id=thesis_id,
            new_status=str(data.get("new_status") or data.get("status") or ""),
            note=str(data.get("note") or ""),
            outcome_notes=data.get("outcome_notes"),
        )
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc


@router.delete("/theses/{thesis_id}")
def delete_thesis_endpoint(thesis_id: str, request: Request) -> dict[str, Any]:
    """Delete a thesis by ID (server-side ONLY)."""
    settings = _get_settings(request)
    try:
        return ThesesRepo(settings).delete_thesis(thesis_id)
    except Exception as exc:  # noqa: BLE001
        raise _map_domain_error(exc) from exc
