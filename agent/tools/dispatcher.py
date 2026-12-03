"""Unified server-side / CLI Python tool dispatcher for MyStockApp."""

from __future__ import annotations

from typing import Any

import pandas as pd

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
from agent.indicators.engine import compute_indicators, compute_technical_summary
from agent.indicators.regime import assess_market_regime
from agent.ml.colab_runner import build_colab_gpu_job
from agent.ml.lab import run_ml_strategy_lab
from agent.paper_trading.dca_engine import PaperDcaEngine
from agent.real_portfolio.tracker import RealPortfolioTracker
from agent.research.reporter import create_research_report
from agent.screener.screener import run_screener
from agent.skills.loader import load_skills
from agent.specialists.loader import load_specialists
from api.storage.theses_repo import ThesesRepo
from api.storage.watchlists_repo import WatchlistsRepo
from config.settings import Settings, get_settings


def _serialize_ohlcv(df: pd.DataFrame) -> list[dict[str, Any]]:
    if df is None or df.empty:
        return []
    out = df.copy()
    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    return out.where(pd.notna(out), None).to_dict(orient="records")


def dispatch_tool(
    tool_name: str,
    payload: dict[str, Any] | None = None,
    settings: Settings | None = None,
    data_hub: DataHub | None = None,
) -> dict[str, Any]:
    """Dispatch a named MyStockApp agent tool with a JSON-compatible payload."""
    name = str(tool_name or "").strip().lower()
    args = dict(payload or {})
    resolved_settings = settings or get_settings()
    resolved_settings.ensure_dirs()
    hub = data_hub or DataHub(settings=resolved_settings)

    if name == "quote":
        if "symbols" in args and args["symbols"] is not None:
            syms = [str(s) for s in args["symbols"]]
            quotes = hub.get_quotes(
                syms,
                force_refresh=bool(args.get("force_refresh", False)),
                allow_index=bool(args.get("allow_index", False)),
            )
            return {"quotes": quotes}
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("quote requires 'symbol' or 'symbols'")
        return hub.get_quote(
            symbol,
            force_refresh=bool(args.get("force_refresh", False)),
            allow_index=bool(args.get("allow_index", False)),
        )

    if name == "ohlcv":
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("ohlcv requires 'symbol'")
        df, meta = hub.get_ohlcv(
            symbol,
            start=args.get("start"),
            end=args.get("end"),
            period=str(args.get("period", "5y")),
            force_refresh=bool(args.get("force_refresh", False)),
            allow_index=bool(args.get("allow_index", False)),
        )
        return {"meta": meta, "bars": _serialize_ohlcv(df)}

    if name == "fundamentals":
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("fundamentals requires 'symbol'")
        return hub.get_fundamentals_snapshot(
            symbol,
            force_refresh=bool(args.get("force_refresh", False)),
        )

    if name == "issuer":
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("issuer requires 'symbol'")
        return hub.get_issuer_snapshot(symbol)

    if name in {"etf_holdings", "fund_data"}:
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError(f"{name} requires 'symbol'")
        force = bool(args.get("force_refresh", False))
        return {
            "etf_fund_data": hub.get_etf_fund_data(symbol, force_refresh=force),
            "dividends_splits": hub.get_dividends_and_splits(symbol, force_refresh=force),
        }

    if name == "financials":
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("financials requires 'symbol'")
        force = bool(args.get("force_refresh", False))
        return {
            "financials": hub.get_financial_statements(symbol, force_refresh=force),
            "dividends_splits": hub.get_dividends_and_splits(symbol, force_refresh=force),
        }

    if name == "earnings":
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("earnings requires 'symbol'")
        return hub.get_earnings_and_analysts(
            symbol,
            force_refresh=bool(args.get("force_refresh", False)),
        )

    if name == "news":
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("news requires 'symbol'")
        return hub.get_ticker_news(
            symbol,
            limit=int(args.get("limit", 15)),
            force_refresh=bool(args.get("force_refresh", False)),
        )

    if name == "sec_filings":
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("sec_filings requires 'symbol'")
        raw_forms = args.get("forms")
        forms = tuple(str(f).strip().upper() for f in raw_forms) if raw_forms else ("10-K", "10-Q", "8-K")
        return hub.get_sec_filings(
            symbol,
            forms=forms,
            limit=int(args.get("limit", 15)),
            include_xbrl=bool(args.get("include_xbrl", False)),
            force_refresh=bool(args.get("force_refresh", False)),
        )

    if name == "macro":
        force = bool(args.get("force_refresh", False))
        raw_series = args.get("series_ids")
        series_ids = [str(s) for s in raw_series] if isinstance(raw_series, list) else None
        return {
            "treasury_yield_curve": hub.get_treasury_yield_curve(force_refresh=force),
            "fred_macro": hub.get_fred_macro_snapshot(series_ids=series_ids, force_refresh=force),
            "regime": assess_market_regime(hub),
        }

    if name == "indicators":
        symbol = str(args.get("symbol") or "").strip()
        if not symbol:
            raise ValueError("indicators requires 'symbol'")
        df, meta = hub.get_ohlcv(
            symbol,
            start=args.get("start"),
            end=args.get("end"),
            period=str(args.get("period", "2y")),
            allow_index=bool(args.get("allow_index", False)),
        )
        ind_df = compute_indicators(df)
        summary = compute_technical_summary(ind_df, source=meta.get("source", "yahoo_finance"))
        result: dict[str, Any] = {"symbol": meta["symbol"], "summary": summary, "meta": meta}
        if args.get("include_regime", False):
            result["regime"] = assess_market_regime(hub)
        if args.get("include_series", False):
            tail_n = int(args.get("tail", 120))
            result["series"] = _serialize_ohlcv(ind_df.tail(tail_n))
        return result

    if name == "calc":
        expression = args.get("expression")
        if not expression:
            raise ValueError("calc requires 'expression'")
        return evaluate_calc(
            expression=str(expression),
            variables=args.get("variables"),
            as_of_date=args.get("as_of_date"),
        )

    if name == "dcf":
        symbol_arg = str(args.get("symbol") or args.get("ticker") or "").strip()
        if args.get("base_fcf") is not None:
            dcf_res = compute_dcf(
                base_fcf=float(args["base_fcf"]),
                growth_rate=float(args.get("growth_rate", 0.08)),
                terminal_growth=float(args.get("terminal_growth", 0.025)),
                discount_rate=float(args.get("discount_rate", 0.09)),
                years=int(args.get("years", 10)),
                shares_outstanding=float(args.get("shares_outstanding", 1.0)),
                net_debt=float(args.get("net_debt", 0.0)),
                stage2_growth=float(args["stage2_growth"]) if args.get("stage2_growth") is not None else None,
                stage1_years=int(args["stage1_years"]) if args.get("stage1_years") is not None else None,
                fade_to_terminal=bool(args.get("fade_to_terminal", False)),
                mid_year=bool(args.get("mid_year", False)),
                current_price=float(args["current_price"]) if args.get("current_price") is not None else None,
                as_of_date=args.get("as_of_date"),
            )
            return {"symbol": symbol_arg.upper(), **dcf_res} if symbol_arg else dcf_res

        if not symbol_arg:
            raise ValueError("dcf requires 'base_fcf' or 'symbol'")
        fund = hub.get_fundamentals_snapshot(
            symbol_arg,
            force_refresh=bool(args.get("force_refresh", False)),
        )
        fcf_raw = fund.get("free_cash_flow")
        if fcf_raw is None or float(fcf_raw) <= 0.0:
            raise ValueError(
                f"dcf requires positive free_cash_flow for {fund.get('symbol', symbol_arg.upper())}; pass 'base_fcf' explicitly"
            )
        shares = float(args.get("shares_outstanding") or fund.get("shares_outstanding") or 1.0)
        total_debt = float(fund.get("total_debt") or 0.0)
        total_cash = float(fund.get("total_cash") or 0.0)
        net_debt = float(args["net_debt"]) if args.get("net_debt") is not None else (total_debt - total_cash)
        cur_px = args.get("current_price")
        if cur_px is None:
            cur_px = fund.get("current_price")
        dcf_res = compute_dcf(
            base_fcf=float(fcf_raw),
            growth_rate=float(args.get("growth_rate", 0.08)),
            terminal_growth=float(args.get("terminal_growth", 0.025)),
            discount_rate=float(args.get("discount_rate", 0.09)),
            years=int(args.get("years", 10)),
            shares_outstanding=shares,
            net_debt=net_debt,
            stage2_growth=float(args["stage2_growth"]) if args.get("stage2_growth") is not None else None,
            stage1_years=int(args["stage1_years"]) if args.get("stage1_years") is not None else None,
            fade_to_terminal=bool(args.get("fade_to_terminal", False)),
            mid_year=bool(args.get("mid_year", False)),
            current_price=float(cur_px) if cur_px is not None else None,
            as_of_date=args.get("as_of_date") or fund.get("as_of_date"),
        )
        return {"symbol": fund.get("symbol", symbol_arg.upper()), **dcf_res}

    if name == "ratios":
        if args.get("current") is not None:
            return compute_financial_scores(
                current=dict(args["current"]),
                prior=dict(args["prior"]) if args.get("prior") is not None else None,
                as_of_date=args.get("as_of_date"),
            )
        if args.get("target") is not None and args.get("peers") is not None:
            return compute_comps(
                target=dict(args["target"]),
                peers=list(args["peers"]),
                as_of_date=args.get("as_of_date"),
            )
        symbol_arg = str(args.get("symbol") or args.get("ticker") or "").strip()
        if not symbol_arg:
            raise ValueError("ratios requires 'symbol', 'current', or 'target' with 'peers'")
        fund = hub.get_fundamentals_snapshot(
            symbol_arg,
            force_refresh=bool(args.get("force_refresh", False)),
        )
        pe = fund.get("pe_ratio")
        mc = fund.get("market_cap")
        fcf = fund.get("free_cash_flow")
        debt = fund.get("total_debt")
        cash = fund.get("total_cash")
        earnings_yield = round(1.0 / float(pe), 6) if pe is not None and float(pe) > 0.0 else None
        fcf_yield = round(float(fcf) / float(mc), 6) if fcf is not None and mc is not None and float(mc) > 0.0 else None
        net_debt = round(float(debt or 0.0) - float(cash or 0.0), 2) if (debt is not None or cash is not None) else None
        ratios_map = {
            "pe_ratio": pe,
            "forward_pe": fund.get("forward_pe"),
            "pb_ratio": fund.get("pb_ratio"),
            "ps_ratio": fund.get("ps_ratio"),
            "ev_ebitda": fund.get("ev_ebitda"),
            "peg_ratio": fund.get("peg_ratio"),
            "roe": fund.get("roe"),
            "profit_margin": fund.get("profit_margin"),
            "debt_to_equity": fund.get("debt_to_equity"),
            "dividend_yield": fund.get("dividend_yield"),
            "net_expense_ratio": fund.get("net_expense_ratio"),
            "earnings_yield": earnings_yield,
            "fcf_yield": fcf_yield,
            "net_debt": net_debt,
            "free_cash_flow": fcf,
            "operating_cash_flow": fund.get("operating_cash_flow"),
            "market_cap": mc,
            "current_price": fund.get("current_price"),
        }
        return {
            "symbol": fund.get("symbol", symbol_arg.upper()),
            "quote_type": fund.get("quote_type", "EQUITY"),
            "ratios": ratios_map,
            "source": "yahoo_finance + local_compute",
            "as_of_date": fund.get("as_of_date"),
            "label": "computed",
        }

    if name == "valuation":
        mode = str(args.get("mode") or "").strip().lower()
        if not mode:
            if "base_fcf" in args:
                mode = "dcf"
            elif "peers" in args:
                mode = "comps"
            elif "current" in args:
                mode = "scores"
            else:
                mode = "wacc"

        if mode == "wacc":
            return compute_wacc(
                risk_free_rate=float(args.get("risk_free_rate", resolved_settings.risk_free_rate)),
                beta=float(args.get("beta", 1.0)),
                equity_risk_premium=float(args.get("equity_risk_premium", 0.05)),
                cost_of_debt=float(args.get("cost_of_debt", 0.05)),
                tax_rate=float(args.get("tax_rate", 0.21)),
                market_cap=float(args.get("market_cap", 1.0)),
                total_debt=float(args.get("total_debt", 0.0)),
                as_of_date=args.get("as_of_date"),
            )
        if mode == "dcf":
            return compute_dcf(
                base_fcf=float(args["base_fcf"]),
                growth_rate=float(args.get("growth_rate", 0.08)),
                terminal_growth=float(args.get("terminal_growth", 0.025)),
                discount_rate=float(args.get("discount_rate", 0.09)),
                years=int(args.get("years", 10)),
                shares_outstanding=float(args.get("shares_outstanding", 1.0)),
                net_debt=float(args.get("net_debt", 0.0)),
                stage2_growth=float(args["stage2_growth"]) if args.get("stage2_growth") is not None else None,
                stage1_years=int(args["stage1_years"]) if args.get("stage1_years") is not None else None,
                fade_to_terminal=bool(args.get("fade_to_terminal", False)),
                mid_year=bool(args.get("mid_year", False)),
                current_price=float(args["current_price"]) if args.get("current_price") is not None else None,
                as_of_date=args.get("as_of_date"),
            )
        if mode == "comps":
            return compute_comps(
                target=dict(args["target"]),
                peers=list(args["peers"]),
                as_of_date=args.get("as_of_date"),
            )
        if mode in {"scores", "financial_scores"}:
            return compute_financial_scores(
                current=dict(args["current"]),
                prior=dict(args["prior"]) if args.get("prior") is not None else None,
                as_of_date=args.get("as_of_date"),
            )
        raise ValueError(f"Unsupported valuation mode: {mode!r}")

    if name == "risk":
        mode = str(args.get("mode") or "").strip().lower()
        if mode == "portfolio" or "holdings_valued" in args:
            return compute_portfolio_analytics(
                holdings_valued=list(args.get("holdings_valued", [])),
                nav_series=args.get("nav_series"),
                cash_flows=args.get("cash_flows"),
                risk_free_rate=float(args.get("risk_free_rate", resolved_settings.risk_free_rate)),
                as_of_date=args.get("as_of_date"),
            )
        if mode == "optimize":
            symbols = [str(s) for s in args.get("symbols", [])]
            if len(symbols) < 2:
                raise ValueError("risk optimize mode requires at least 2 symbols")
            rets_map: dict[str, pd.Series] = {}
            for sym in symbols:
                df, _ = hub.get_ohlcv(sym, period=str(args.get("period", "2y")))
                rets_map[sym] = pd.Series(
                    df["close"].to_numpy(dtype=float),
                    index=pd.to_datetime(df["date"]),
                ).pct_change().dropna()
            returns_df = pd.DataFrame(rets_map).dropna(how="any")
            return optimize_portfolio_weights(
                returns_df=returns_df,
                method=str(args.get("method", "min_variance")),
                max_weight=float(args.get("max_weight", 0.35)),
                risk_free_rate=float(args.get("risk_free_rate", resolved_settings.risk_free_rate)),
            )

        prices = args.get("prices")
        benchmark = args.get("benchmark")
        if prices is None:
            symbol = str(args.get("symbol") or "").strip()
            if not symbol:
                raise ValueError("risk requires 'symbol' or 'prices'")
            prices, _ = hub.get_ohlcv(
                symbol,
                start=args.get("start"),
                end=args.get("end"),
                period=str(args.get("period", "2y")),
            )
        bench_sym = args.get("benchmark_symbol")
        if benchmark is None and bench_sym:
            benchmark, _ = hub.get_ohlcv(
                str(bench_sym),
                start=args.get("start"),
                end=args.get("end"),
                period=str(args.get("period", "2y")),
            )
        return compute_returns_and_risk(
            prices=prices,
            benchmark=benchmark,
            risk_free_rate=float(args.get("risk_free_rate", resolved_settings.risk_free_rate)),
            as_of_date=args.get("as_of_date"),
        )

    if name == "screener":
        return run_screener(
            criteria=args.get("criteria"),
            symbols=args.get("symbols"),
            data_hub=hub,
            settings=resolved_settings,
        )

    if name == "research_report":
        topic = str(args.get("symbol_or_topic") or args.get("symbol") or "").strip()
        if not topic:
            raise ValueError("research_report requires 'symbol_or_topic' or 'symbol'")
        return create_research_report(
            symbol_or_topic=topic,
            question=str(args.get("question") or ""),
            skill=str(args.get("skill") or "company_snapshot"),
            thesis_notes=str(args.get("thesis_notes") or ""),
            custom_claims=args.get("custom_claims"),
            data_hub=hub,
            settings=resolved_settings,
            topic_mode=str(args.get("topic_mode") or "auto"),
            benchmark_symbol=args.get("benchmark_symbol"),
            structured_sections=args.get("structured_sections"),
            include_macro=args.get("include_macro"),
            include_news=bool(args.get("include_news", True)),
        )

    if name == "thesis_create":
        repo = ThesesRepo(resolved_settings)
        return repo.create_thesis(
            symbol_or_topic=str(args.get("symbol_or_topic") or args.get("symbol") or args.get("ticker") or ""),
            title=str(args.get("title") or ""),
            thesis_type=str(args.get("thesis_type") or "equity"),
            status=str(args.get("status") or "IDEA"),
            conviction=str(args.get("conviction") or "medium"),
            summary=str(args.get("summary") or args.get("thesis_text") or ""),
            entry_criteria=args.get("entry_criteria"),
            invalidation_triggers=args.get("invalidation_triggers"),
            catalysts=args.get("catalysts"),
            target_price=args.get("target_price"),
            stop_price=args.get("stop_price"),
            review_due_date=str(args.get("review_due_date") or ""),
            linked_report_ids=args.get("linked_report_ids"),
            outcome_notes=str(args.get("outcome_notes") or ""),
        )

    if name == "thesis_update":
        repo = ThesesRepo(resolved_settings)
        thesis_id = str(args.get("thesis_id") or "").strip()
        if not thesis_id:
            raise ValueError("thesis_update requires 'thesis_id'")
        fields = {k: v for k, v in args.items() if k != "thesis_id"}
        return repo.update_thesis(thesis_id, **fields)

    if name == "thesis_transition":
        repo = ThesesRepo(resolved_settings)
        thesis_id = str(args.get("thesis_id") or "").strip()
        new_status = str(args.get("new_status") or args.get("status") or "").strip()
        if not thesis_id or not new_status:
            raise ValueError("thesis_transition requires 'thesis_id' and 'new_status'")
        return repo.transition_status(
            thesis_id=thesis_id,
            new_status=new_status,
            note=str(args.get("note") or ""),
            outcome_notes=args.get("outcome_notes"),
        )

    if name == "thesis_list":
        repo = ThesesRepo(resolved_settings)
        items = repo.list_theses(
            status=args.get("status"),
            symbol=args.get("symbol") or args.get("ticker"),
            limit=int(args.get("limit", 100)),
        )
        return {"theses": items, "count": len(items)}

    if name == "thesis_get":
        repo = ThesesRepo(resolved_settings)
        thesis_id = str(args.get("thesis_id") or "").strip()
        if not thesis_id:
            raise ValueError("thesis_get requires 'thesis_id'")
        item = repo.get_thesis(thesis_id)
        if item is None:
            raise LookupError(f"Thesis '{thesis_id}' not found")
        return item

    if name == "thesis_delete":
        repo = ThesesRepo(resolved_settings)
        thesis_id = str(args.get("thesis_id") or "").strip()
        if not thesis_id:
            raise ValueError("thesis_delete requires 'thesis_id'")
        return repo.delete_thesis(thesis_id)

    if name == "backtest":
        return run_backtest(args, data_hub=hub, settings=resolved_settings)

    if name == "paper_dca_configure":
        engine = PaperDcaEngine(data_hub=hub, settings=resolved_settings)
        return engine.configure(
            monthly_contribution_usd=float(
                args.get("monthly_contribution_usd", resolved_settings.default_dca_monthly_usd)
            ),
            contribution_day=int(
                args.get("contribution_day", resolved_settings.default_dca_day_of_month)
            ),
            target_weights=args.get("target_weights"),
        )

    if name == "paper_dca_execute":
        engine = PaperDcaEngine(data_hub=hub, settings=resolved_settings)
        if args.get("scheduled_only"):
            return engine.run_scheduled_if_due(as_of_date=args.get("as_of_date"))
        return engine.contribute_and_buy(
            as_of_date=args.get("as_of_date"),
            amount_usd=float(args["amount_usd"]) if args.get("amount_usd") is not None else None,
            target_weights=args.get("target_weights"),
        )

    if name == "paper_dca_replay":
        engine = PaperDcaEngine(data_hub=hub, settings=resolved_settings)
        return engine.replay_historical_dca(
            start_date=args["start_date"],
            end_date=args["end_date"],
            target_weights=args.get("target_weights"),
            monthly_contribution_usd=float(
                args.get("monthly_contribution_usd", resolved_settings.default_dca_monthly_usd)
            ),
            contribution_day=int(
                args.get("contribution_day", resolved_settings.default_dca_day_of_month)
            ),
        )

    if name == "paper_dca_kill_switch":
        engine = PaperDcaEngine(data_hub=hub, settings=resolved_settings)
        return engine.set_kill_switch(
            active=bool(args.get("active", False)),
            reason=str(args.get("reason") or ""),
        )

    if name == "watchlist_list":
        repo = WatchlistsRepo(resolved_settings)
        items = repo.list_watchlists()
        return {"watchlists": items, "count": len(items)}

    if name == "real_portfolio_get":
        tracker = RealPortfolioTracker(data_hub=hub, settings=resolved_settings)
        return tracker.get_portfolio_view()

    if name == "real_portfolio_upsert":
        tracker = RealPortfolioTracker(data_hub=hub, settings=resolved_settings)
        holding = tracker.upsert_holding(
            ticker=str(args["ticker"]),
            shares=float(args["shares"]),
            average_cost=float(args["average_cost"]),
            purchase_date=str(args["purchase_date"]),
            sector=str(args.get("sector") or ""),
            notes=str(args.get("notes") or ""),
            holding_id=int(args["holding_id"]) if args.get("holding_id") is not None else None,
        )
        return {"holding": holding, "portfolio": tracker.get_portfolio_view()}

    if name == "real_portfolio_sell":
        tracker = RealPortfolioTracker(data_hub=hub, settings=resolved_settings)
        sale = tracker.record_sale(
            ticker=str(args["ticker"]),
            shares_sold=float(args["shares_sold"]),
            sell_price=float(args["sell_price"]),
            sell_date=str(args["sell_date"]),
            notes=str(args.get("notes") or ""),
        )
        return {"sale": sale, "portfolio": tracker.get_portfolio_view()}

    if name == "real_portfolio_delete":
        tracker = RealPortfolioTracker(data_hub=hub, settings=resolved_settings)
        deleted = tracker.delete_holding(int(args["holding_id"]))
        return {**deleted, "portfolio": tracker.get_portfolio_view()}

    if name == "real_portfolio_import_csv":
        tracker = RealPortfolioTracker(data_hub=hub, settings=resolved_settings)
        imported = tracker.import_csv_text(
            csv_text=str(args["csv_text"]),
            replace=bool(args.get("replace", False)),
        )
        return {**imported, "portfolio": tracker.get_portfolio_view()}

    if name == "ml_lab_run":
        return run_ml_strategy_lab(config=args, data_hub=hub, settings=resolved_settings)

    if name == "ml_colab_job":
        return build_colab_gpu_job(config=args, settings=resolved_settings)

    if name == "list_skills":
        skills = load_skills()
        return {"count": len(skills), "skills": skills}

    if name == "list_specialists":
        specialists = load_specialists()
        return {"count": len(specialists), "specialists": specialists}

    raise ValueError(f"Unknown tool_name: {tool_name!r}")
