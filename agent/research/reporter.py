"""Cited Markdown and PDF research report generator backed by deterministic tools."""

from __future__ import annotations

from datetime import datetime, timezone
import uuid
from typing import Any

from agent.compute.risk import compute_returns_and_risk
from agent.data_service.data_hub import DataHub
from agent.data_service.validators import ALLOWED_US_INDICES, validate_us_ticker
from agent.indicators.engine import compute_technical_summary
from agent.indicators.regime import assess_market_regime
from agent.research.evidence import EvidenceStore, format_unsourced_claim
from agent.research.pdf_export import write_markdown_report, write_pdf_report
from agent.skills.loader import load_skills
from api.schemas.common import DEFAULT_DISCLAIMER
from api.storage.artifacts_store import ArtifactsStore
from api.storage.registry_repo import RegistryRepo
from config.settings import Settings, get_settings

KNOWN_MACRO_KEYWORDS: frozenset[str] = frozenset(
    {
        "FED",
        "FOMC",
        "INFLATION",
        "CPI",
        "PCE",
        "GDP",
        "RATES",
        "MACRO",
        "GEOPOLITICS",
        "RECESSION",
        "TARIFFS",
        "YIELD",
        "TREASURY",
        "JOBS",
        "NFP",
        "MARKET",
        "ECONOMY",
    }
)

STRUCTURED_SECTION_TITLES: dict[str, str] = {
    "macro": "Macro & Economic Growth",
    "fed_rates": "Federal Reserve & Interest Rates",
    "geopolitics": "Geopolitics & Policy Catalysts",
    "news_timeline": "Recent News & Event Timeline",
    "sentiment": "Sentiment & Positioning Synthesis",
    "thesis_triggers": "Thesis Triggers & Invalidation Conditions",
}


def _fmt_num(val: Any, fmt: str = ".2f", suffix: str = "") -> str:
    if val is None:
        return "N/A"
    try:
        return f"{float(val):{fmt}}{suffix}"
    except (TypeError, ValueError):
        return str(val)


def _fmt_pct(val: Any) -> str:
    if val is None:
        return "N/A"
    try:
        return f"{float(val) * 100.0:.2f}%"
    except (TypeError, ValueError):
        return str(val)


def _resolve_research_target(
    symbol_or_topic: str,
    topic_mode: str = "auto",
    benchmark_symbol: str | None = None,
) -> tuple[str, str, bool]:
    """Resolve input into `(target_symbol, resolved_mode, is_index)` without misclassifying macro topics."""
    raw = str(symbol_or_topic or "").strip()
    if not raw:
        raise ValueError("symbol_or_topic cannot be empty")

    mode = str(topic_mode or "auto").strip().lower()
    bench = validate_us_ticker(benchmark_symbol or "SPY", allow_index=True)

    if mode == "macro_topic":
        return bench, "macro_topic", bench.startswith("^")
    if mode == "index":
        sym = validate_us_ticker(raw, allow_index=True)
        return sym, "index", sym.startswith("^")
    if mode == "ticker":
        sym = validate_us_ticker(raw, allow_index=False)
        return sym, "ticker", False
    if mode != "auto":
        raise ValueError(f"Unsupported topic_mode: {topic_mode!r}")

    upper = raw.upper()
    if " " in raw or upper in KNOWN_MACRO_KEYWORDS:
        return bench, "macro_topic", bench.startswith("^")

    if upper.startswith("^") and upper in ALLOWED_US_INDICES:
        return upper, "index", True

    try:
        sym = validate_us_ticker(upper, allow_index=False)
        return sym, "ticker", False
    except ValueError:
        return bench, "macro_topic", bench.startswith("^")


def _render_structured_section_lines(structured_sections: dict[str, Any] | None) -> list[str]:
    if not isinstance(structured_sections, dict) or not structured_sections:
        return []
    out: list[str] = ["", "## Thematic & Structured Analysis"]
    for key, val in structured_sections.items():
        if val is None or val == "" or val == []:
            continue
        heading = STRUCTURED_SECTION_TITLES.get(key, key.replace("_", " ").title())
        out.append(f"### {heading}")
        if isinstance(val, list):
            for entry in val:
                out.append(f"- {format_unsourced_claim(str(entry))}")
        elif isinstance(val, dict):
            for sub_k, sub_v in val.items():
                out.append(f"- **{sub_k}:** {sub_v}")
        else:
            out.append(format_unsourced_claim(str(val)))
        out.append("")
    return out


def create_research_report(
    symbol_or_topic: str,
    question: str = "",
    skill: str = "company_snapshot",
    thesis_notes: str = "",
    custom_claims: list[str] | str | None = None,
    data_hub: DataHub | None = None,
    settings: Settings | None = None,
    topic_mode: str = "auto",
    benchmark_symbol: str | None = None,
    structured_sections: dict[str, Any] | None = None,
    include_macro: bool | None = None,
    include_news: bool = True,
) -> dict[str, Any]:
    """Generate a cited research report (.md and .pdf) for a US ticker, index, or macro/geopolitics topic."""
    resolved_settings = settings or get_settings()
    resolved_settings.ensure_dirs()
    hub = data_hub or DataHub(settings=resolved_settings)
    artifacts = ArtifactsStore(resolved_settings)
    registry = RegistryRepo(resolved_settings)

    target_symbol, resolved_mode, is_index = _resolve_research_target(
        symbol_or_topic,
        topic_mode=topic_mode,
        benchmark_symbol=benchmark_symbol,
    )
    want_macro = bool(include_macro) if include_macro is not None else (resolved_mode == "macro_topic")

    skills_catalog = load_skills()
    skill_key = str(skill or ("macro_overview" if resolved_mode == "macro_topic" else "company_snapshot")).strip()
    skill_meta = skills_catalog.get(skill_key, {})
    specialist = str(skill_meta.get("specialist") or ("macro" if resolved_mode == "macro_topic" else "equity"))

    evidence = EvidenceStore()

    # 1. Quote + OHLCV + Technicals for benchmark/target symbol
    quote = hub.get_quote(target_symbol, allow_index=is_index)
    quote_date = str(quote.get("as_of_date") or datetime.now(timezone.utc).date().isoformat())
    c_quote = evidence.add(
        tool="quote",
        provider=str(quote.get("provider") or "yahoo_finance"),
        query=target_symbol,
        as_of_date=quote_date,
        value_summary=(
            f"{target_symbol} USD price={_fmt_num(quote.get('price'))}, "
            f"prev_close={_fmt_num(quote.get('previous_close'))}, "
            f"change_pct={_fmt_num(quote.get('change_pct'), '.2f', '%')}"
        ),
    )

    ohlcv_df, ohlcv_meta = hub.get_ohlcv(target_symbol, period="2y", allow_index=is_index)
    ohlcv_date = str(ohlcv_meta.get("as_of_date") or quote_date)
    c_ohlcv = evidence.add(
        tool="ohlcv",
        provider=str(ohlcv_meta.get("provider") or "yahoo_finance"),
        query=f"{target_symbol} period=2y",
        as_of_date=ohlcv_date,
        value_summary=(
            f"{len(ohlcv_df)} daily NYSE bars ending {ohlcv_date}; "
            f"latest close=${_fmt_num(ohlcv_df['close'].iloc[-1])}"
        ),
    )

    ta_summary = compute_technical_summary(ohlcv_df, source="local_compute")
    ta_latest = ta_summary.get("latest", {})
    c_ta = evidence.add(
        tool="indicators",
        provider="computed",
        query=f"{target_symbol} technical_summary",
        as_of_date=str(ta_summary.get("as_of_date") or ohlcv_date),
        value_summary=(
            f"signal={ta_summary.get('signal')}, RSI14={_fmt_num(ta_latest.get('rsi_14'))}, "
            f"SMA50={_fmt_num(ta_latest.get('sma_50'))}, SMA200={_fmt_num(ta_latest.get('sma_200'))}, "
            f"MACD={_fmt_num(ta_latest.get('macd'), '.4f')}"
        ),
    )

    benchmark_df = None
    if target_symbol != "SPY":
        try:
            benchmark_df, _ = hub.get_ohlcv("SPY", period="2y")
        except Exception:
            benchmark_df = None
    risk_summary = compute_returns_and_risk(
        ohlcv_df,
        benchmark=benchmark_df,
        risk_free_rate=resolved_settings.risk_free_rate,
    )
    bench_metrics = risk_summary.get("benchmark_metrics") or {}
    c_risk = evidence.add(
        tool="risk",
        provider="computed",
        query=f"{target_symbol} vs SPY",
        as_of_date=str(risk_summary.get("as_of_date") or ohlcv_date),
        value_summary=(
            f"ann_return={_fmt_pct(risk_summary.get('annualised_return'))}, "
            f"ann_vol={_fmt_pct(risk_summary.get('annualised_volatility'))}, "
            f"sharpe={_fmt_num(risk_summary.get('sharpe_ratio'))}, "
            f"max_dd={_fmt_pct(risk_summary.get('max_drawdown'))}, "
            f"var95={_fmt_pct(risk_summary.get('var_95'))}"
        ),
    )

    # 2. Fundamentals + Optional ETF Holdings (equity / ETF mode only)
    fundamentals: dict[str, Any] = {}
    c_fund = None
    etf_data: dict[str, Any] | None = None
    if resolved_mode == "ticker" and not is_index:
        fundamentals = hub.get_fundamentals_snapshot(target_symbol)
        fund_date = str(fundamentals.get("as_of_date") or quote_date)
        c_fund = evidence.add(
            tool="fundamentals",
            provider=str(fundamentals.get("provider") or "yahoo_finance"),
            query=target_symbol,
            as_of_date=fund_date,
            value_summary=(
                f"name={fundamentals.get('name', target_symbol)}, sector={fundamentals.get('sector', 'Unknown')}, "
                f"pe={_fmt_num(fundamentals.get('pe_ratio'))}, roe={_fmt_pct(fundamentals.get('roe'))}"
            ),
        )
        if str(fundamentals.get("quote_type") or "").upper() == "ETF":
            try:
                etf_data = hub.get_etf_fund_data(target_symbol)
            except Exception:
                etf_data = None

    # 3. Market Regime Context
    regime_info: dict[str, Any] = {}
    c_regime = None
    try:
        regime_info = assess_market_regime(hub)
        vol_key = str(regime_info.get("volatility_indicator_name") or "vix")
        c_regime = evidence.add(
            tool="market_regime",
            provider="computed",
            query=f"{vol_key.upper()} & cross-asset basket",
            as_of_date=str(regime_info.get("as_of_date") or ohlcv_date),
            value_summary=(
                f"regime={regime_info.get('regime')}, "
                f"{vol_key}={_fmt_num(regime_info.get(vol_key))}, "
                f"turbulence={_fmt_num(regime_info.get('turbulence'))}"
            ),
        )
    except Exception:
        regime_info = {"regime": "unavailable"}

    # 4. Macro / Treasury Yield Curve + FRED Context (when macro_topic or requested)
    yield_curve: dict[str, Any] = {}
    fred_macro: dict[str, Any] = {}
    c_macro = None
    if want_macro:
        try:
            yield_curve = hub.get_treasury_yield_curve()
        except Exception:
            yield_curve = {}
        try:
            fred_macro = hub.get_fred_macro_snapshot()
        except Exception:
            fred_macro = {}
        fred_series = fred_macro.get("series") or {}
        if (yield_curve.get("yields") or fred_series):
            c_macro = evidence.add(
                tool="macro",
                provider="fred + yahoo_finance" if fred_series else "yahoo_finance",
                query="US Treasury Yield Curve & FRED Macro",
                as_of_date=str(fred_macro.get("as_of_date") or yield_curve.get("as_of_date") or ohlcv_date),
                value_summary=(
                    f"10Y-3M_spread={_fmt_num(yield_curve.get('spread_10y_3m'))}, "
                    f"FEDFUNDS={_fmt_num((fred_series.get('FEDFUNDS') or {}).get('latest_value'))}, "
                    f"CPI_YoY={_fmt_num((fred_series.get('CPIAUCSL') or {}).get('yoy_pct'))}%"
                ),
            )

    # 5. News & Deterministic Sentiment
    news_payload: dict[str, Any] = {}
    c_news = None
    if include_news:
        try:
            news_payload = hub.get_ticker_news(target_symbol, limit=8)
            news_sum = news_payload.get("summary") or {}
            if news_sum.get("count"):
                c_news = evidence.add(
                    tool="news",
                    provider="yahoo_finance + lexicon",
                    query=target_symbol,
                    as_of_date=str(news_payload.get("as_of_date") or quote_date),
                    value_summary=(
                        f"{news_sum.get('count')} headlines, avg_sentiment={news_sum.get('avg_score')} "
                        f"({news_sum.get('overall_label')})"
                    ),
                )
        except Exception:
            news_payload = {}

    # 6. Unsourced claims & qualitative thesis notes -> [opinion/estimate]
    raw_claims: list[str] = []
    if isinstance(custom_claims, str):
        if custom_claims.strip():
            raw_claims.append(custom_claims.strip())
    elif isinstance(custom_claims, list):
        raw_claims.extend(str(item).strip() for item in custom_claims if str(item).strip())
    if thesis_notes and str(thesis_notes).strip():
        raw_claims.append(str(thesis_notes).strip())

    flagged_opinions = [format_unsourced_claim(claim) for claim in raw_claims]

    report_id = f"res-{uuid.uuid4().hex[:12]}"
    created_at = datetime.now(timezone.utc).isoformat()
    display_title = (
        f"{symbol_or_topic} ({skill_key})" if resolved_mode == "ticker" else f"{symbol_or_topic}"
    )

    if resolved_mode == "macro_topic":
        summary = (
            f"Macro / Thematic brief for {symbol_or_topic} anchored to US benchmark {target_symbol} "
            f"(${_fmt_num(quote.get('price'))} as of {quote_date}) [{c_quote.id}]. "
            f"Market regime is `{regime_info.get('regime', 'unknown')}`"
            + (f" [{c_regime.id}]" if c_regime else "")
            + (f"; macro indicators referenced [{c_macro.id}]." if c_macro else ".")
        )
    else:
        summary = (
            f"{target_symbol} closed at ${_fmt_num(quote.get('price'))} USD as of {quote_date} [{c_quote.id}]. "
            f"Technical signal is {ta_summary.get('signal')} with RSI(14)={_fmt_num(ta_latest.get('rsi_14'))} [{c_ta.id}]. "
            f"Annualised return is {_fmt_pct(risk_summary.get('annualised_return'))}, "
            f"Sharpe {_fmt_num(risk_summary.get('sharpe_ratio'))}, and max drawdown {_fmt_pct(risk_summary.get('max_drawdown'))} [{c_risk.id}]."
        )

    lines: list[str] = [
        f"# Research Report: {display_title}",
        "",
        f"- **Report ID:** `{report_id}`",
        f"- **Topic / Ticker:** `{symbol_or_topic}` (Mode: `{resolved_mode}`, Market Ref: `{target_symbol}`)",
        f"- **Skill Playbook:** `{skill_key}` | **Specialist Focus:** `{specialist}`",
        f"- **Generated (UTC):** `{created_at}`",
    ]
    if question:
        lines.append(f"- **Research Question:** {question}")
    lines.extend(["", "## Executive Summary", summary, ""])

    if resolved_mode == "macro_topic":
        lines.append("## 1. Macro Rates, Inflation & Treasury Yield Curve")
        fred_series = fred_macro.get("series") or {}
        if c_macro is not None:
            for sid in ("FEDFUNDS", "CPIAUCSL", "CPILFESL", "PCEPI", "UNRATE", "PAYEMS", "GDP"):
                s = fred_series.get(sid)
                if s:
                    yoy_part = f" (YoY: {s['yoy_pct']}%)" if s.get("yoy_pct") is not None else ""
                    lines.append(
                        f"- **{s.get('name', sid)} (`{sid}`):** `{s.get('latest_value')}` {s.get('unit', '')}{yoy_part} as of `{s.get('latest_date')}` [{c_macro.id}]"
                    )
            if yield_curve.get("yields"):
                y10 = (yield_curve["yields"].get("^TNX") or {}).get("yield_pct")
                y3m = (yield_curve["yields"].get("^IRX") or {}).get("yield_pct")
                lines.append(
                    f"- **US Treasury Curve:** 10Y (`^TNX`) `{_fmt_num(y10)}%`, 3M (`^IRX`) `{_fmt_num(y3m)}%`, "
                    f"Spread `10Y-3M` = `{_fmt_num(yield_curve.get('spread_10y_3m'))}%` [{c_macro.id}]"
                )
        else:
            lines.append("- Live FRED / Treasury series unavailable in current offline snapshot.")

        lines.extend(
            [
                "",
                f"## 2. Benchmark Market Reaction ({target_symbol})",
                f"- **Last Price (USD):** ${_fmt_num(quote.get('price'))} (Daily Change: {_fmt_num(quote.get('change_pct'), '.2f', '%')}) [{c_quote.id}]",
                f"- **Technical Signal:** `{ta_summary.get('signal')}`, RSI(14) `{_fmt_num(ta_latest.get('rsi_14'))}`, Sharpe `{_fmt_num(risk_summary.get('sharpe_ratio'))}` [{c_ta.id}][{c_risk.id}]",
            ]
        )
    else:
        lines.extend(
            [
                "## 1. Price & Market Snapshot",
                f"- **Last Price (USD):** ${_fmt_num(quote.get('price'))} (Prev Close: ${_fmt_num(quote.get('previous_close'))}, Daily Change: {_fmt_num(quote.get('change_pct'), '.2f', '%')}) [{c_quote.id}]",
                f"- **OHLCV History:** {len(ohlcv_df)} trading sessions ending `{ohlcv_date}` (Close: ${_fmt_num(ohlcv_df['close'].iloc[-1])}) [{c_ohlcv.id}]",
                "",
            ]
        )
        if c_fund is not None:
            lines.extend(
                [
                    "## 2. Fundamentals Overview",
                    f"- **Issuer / Instrument:** {fundamentals.get('name', target_symbol)} (`{fundamentals.get('quote_type', 'EQUITY')}`) | **Sector:** {fundamentals.get('sector', 'Unknown')} [{c_fund.id}]",
                    f"- **Valuation & Profitability:** P/E `{_fmt_num(fundamentals.get('pe_ratio'))}`, Forward P/E `{_fmt_num(fundamentals.get('forward_pe'))}`, P/B `{_fmt_num(fundamentals.get('pb_ratio'))}`, ROE `{_fmt_pct(fundamentals.get('roe'))}`, Profit Margin `{_fmt_pct(fundamentals.get('profit_margin'))}` [{c_fund.id}]",
                    "",
                ]
            )
            if etf_data and etf_data.get("top_holdings"):
                top_names = ", ".join(h.get("symbol", "") for h in etf_data["top_holdings"][:5])
                lines.append(
                    f"- **ETF Top Holdings (Top 10 Scope):** {top_names} (Expense Ratio: `{_fmt_num(fundamentals.get('net_expense_ratio'), '.2f', '%')}`) [{c_fund.id}]"
                )
                lines.append("")

        lines.extend(
            [
                "## 3. Technical Indicators & Signal Vote",
                f"- **Composite Signal:** `{ta_summary.get('signal')}` (MA Vote: `{_fmt_num(ta_summary.get('ma_vote'))}`, Oscillator Vote: `{_fmt_num(ta_summary.get('oscillator_vote'))}`) [{c_ta.id}]",
                f"- **Trend & Momentum:** SMA20 `${_fmt_num(ta_latest.get('sma_20'))}`, SMA50 `${_fmt_num(ta_latest.get('sma_50'))}`, SMA200 `${_fmt_num(ta_latest.get('sma_200'))}`, RSI(14) `{_fmt_num(ta_latest.get('rsi_14'))}`, MACD `{_fmt_num(ta_latest.get('macd'), '.4f')}` [{c_ta.id}]",
                "",
                "## 4. Quantitative Risk Profile",
                f"- **Annualised Return / Volatility:** `{_fmt_pct(risk_summary.get('annualised_return'))}` / `{_fmt_pct(risk_summary.get('annualised_volatility'))}` [{c_risk.id}]",
                f"- **Risk-Adjusted Ratios:** Sharpe `{_fmt_num(risk_summary.get('sharpe_ratio'))}`, Sortino `{_fmt_num(risk_summary.get('sortino_ratio'))}`, Calmar `{_fmt_num(risk_summary.get('calmar_ratio'))}` [{c_risk.id}]",
                f"- **Tail Risk & Drawdown:** Max Drawdown `{_fmt_pct(risk_summary.get('max_drawdown'))}`, 95% VaR `{_fmt_pct(risk_summary.get('var_95'))}`, 95% CVaR `{_fmt_pct(risk_summary.get('cvar_95'))}` [{c_risk.id}]",
            ]
        )
        if bench_metrics:
            lines.append(
                f"- **Benchmark Sensitivity (vs SPY):** Beta `{_fmt_num(bench_metrics.get('beta'))}`, Alpha `{_fmt_pct(bench_metrics.get('alpha'))}`, R-Squared `{_fmt_num(bench_metrics.get('r_squared'))}` [{c_risk.id}]"
            )

    if c_regime is not None:
        vol_key = str(regime_info.get("volatility_indicator_name") or "vix")
        lines.extend(
            [
                "",
                "## Market Regime Context",
                f"- **Regime Classification:** `{regime_info.get('regime')}` | `{vol_key.upper()}` = `{_fmt_num(regime_info.get(vol_key))}` | Turbulence = `{_fmt_num(regime_info.get('turbulence'))}` [{c_regime.id}]",
            ]
        )

    if c_news is not None:
        news_sum = news_payload.get("summary") or {}
        lines.extend(
            [
                "",
                "## Recent News & Sentiment",
                f"- **Headline Sentiment ({news_sum.get('count', 0)} items):** `{news_sum.get('overall_label', 'neutral')}` (score `{news_sum.get('avg_score', 0.0)}`) [{c_news.id}]",
            ]
        )
        for item in (news_payload.get("items") or [])[:5]:
            sent_lbl = (item.get("sentiment") or {}).get("label", "neutral")
            lines.append(f"- [{sent_lbl}] {item.get('title')} — *{item.get('publisher')}* [{c_news.id}]")

    lines.extend(_render_structured_section_lines(structured_sections))

    lines.extend(["", "## Unsourced Claims & Qualitative Notes"])
    if flagged_opinions:
        lines.extend(f"- {item}" for item in flagged_opinions)
    else:
        lines.append("- None provided.")

    lines.extend(
        [
            "",
            "## Sources & Citations",
            evidence.format_sources_markdown(),
            "",
            "---",
            f"**Disclaimer:** {DEFAULT_DISCLAIMER}",
            "",
        ]
    )

    markdown_text = "\n".join(lines)
    md_rel = f"research/{report_id}.md"
    pdf_rel = f"research/{report_id}.pdf"
    md_abs = artifacts.resolve_artifact_path(md_rel)
    pdf_abs = artifacts.resolve_artifact_path(pdf_rel)

    write_markdown_report(md_abs, markdown_text)
    write_pdf_report(pdf_abs, title=f"MyStockApp Research Report - {display_title}", markdown_text=markdown_text)

    citations_list = evidence.to_list()
    report_payload: dict[str, Any] = {
        "report_id": report_id,
        "symbol_or_topic": symbol_or_topic,
        "target_symbol": target_symbol,
        "topic_mode": resolved_mode,
        "question": question,
        "skill": skill_key,
        "specialist": specialist,
        "summary": summary,
        "markdown": markdown_text,
        "citations": citations_list,
        "flagged_opinions": flagged_opinions,
        "structured_sections": structured_sections or {},
        "md_path": md_rel,
        "pdf_path": pdf_rel,
        "created_at": created_at,
        "disclaimer": DEFAULT_DISCLAIMER,
        "metrics": {
            "quote": quote,
            "technical_summary": ta_summary,
            "risk_summary": risk_summary,
            "fundamentals": fundamentals,
            "etf_fund_data": etf_data,
            "regime": regime_info,
            "yield_curve": yield_curve,
            "fred_macro": fred_macro,
            "news": news_payload,
        },
    }

    registry.save_research_report(
        report_id=report_id,
        symbol_or_topic=symbol_or_topic,
        question=question,
        skill=skill_key,
        summary=summary,
        citations=citations_list,
        md_path=md_rel,
        pdf_path=pdf_rel,
        report_data=report_payload,
    )
    return report_payload
