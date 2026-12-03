"""Unit tests for $100/mo DCA paper trading, Real Portfolio Tracker, and cited PDF/MD research reports."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent.data_service.data_hub import DataHub
from agent.paper_trading.dca_engine import KillSwitchActiveError, PaperDcaEngine
from agent.real_portfolio.tracker import RealPortfolioTracker
from agent.research.reporter import create_research_report
from config.settings import Settings


def test_paper_dca_starts_at_zero_and_enforces_kill_switch(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    engine = PaperDcaEngine(data_hub=offline_data_hub, settings=isolated_settings)

    initial_view = engine.get_portfolio_view()
    assert initial_view["ledger_type"] == "paper_dca"
    assert initial_view["currency"] == "USD"
    assert initial_view["initial_balance_usd"] == 0.0
    assert initial_view["total_contributed_usd"] == 0.0
    assert initial_view["total_value_usd"] == 0.0
    assert initial_view["monthly_contribution_usd"] == pytest.approx(100.0)
    assert initial_view["broker_connected"] is False
    assert initial_view["live_trading_enabled"] is False

    # Configure $100/mo split 50% SPY / 50% QQQ
    engine.configure(monthly_contribution_usd=100.0, contribution_day=1, target_weights={"SPY": 0.5, "QQQ": 0.5})
    buy_res = engine.contribute_and_buy(as_of_date="2025-11-03")
    assert buy_res["executed"] is True
    assert len(buy_res["trades"]) == 2
    after_view = buy_res["portfolio"]
    assert after_view["total_contributed_usd"] == pytest.approx(100.0, abs=0.01)
    assert len(after_view["positions"]) == 2

    # Kill-switch blocks subsequent buys
    engine.set_kill_switch(active=True, reason="Volatility spike")
    with pytest.raises(KillSwitchActiveError):
        engine.contribute_and_buy(as_of_date="2025-12-01")

    sched_res = engine.run_scheduled_if_due(as_of_date="2025-12-02")
    assert sched_res["executed"] is False
    assert sched_res["reason"] == "kill_switch_active"

    # Re-enable and run accelerated historical DCA replay
    engine.set_kill_switch(active=False, reason="Cleared")
    replay = engine.replay_historical_dca(
        start_date="2025-01-01",
        end_date="2025-06-30",
        target_weights={"SPY": 0.6, "AAPL": 0.4},
        monthly_contribution_usd=100.0,
        contribution_day=1,
    )
    assert replay["total_contributed_usd"] == pytest.approx(600.0, abs=0.01)
    assert replay["final_value_usd"] > 0.0
    assert replay["summary"]["months_executed"] == 6
    assert replay["summary"]["initial_balance_usd"] == 0.0


def test_real_portfolio_csv_import_pnl_and_isolation(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    tracker = RealPortfolioTracker(data_hub=offline_data_hub, settings=isolated_settings)
    csv_text = (
        "ticker,shares,average_cost,purchase_date,sector,notes\n"
        "AAPL,10,150.00,2024-06-01,Technology,Core lot\n"
        "SPY,5,450.00,2024-07-01,ETF,Index anchor\n"
    )
    imp = tracker.import_csv_text(csv_text, replace=True)
    assert imp["imported_count"] == 2

    view = tracker.get_portfolio_view()
    assert view["ledger_type"] == "real_portfolio"
    assert view["currency"] == "USD"
    assert view["broker_connected"] is False
    assert view["live_trading_enabled"] is False
    assert view["total_cost_basis_usd"] == pytest.approx(10 * 150.0 + 5 * 450.0, abs=0.01)
    assert view["total_market_value_usd"] > 0.0
    assert len(view["holdings"]) == 2
    assert "allocation_by_sector" in view

    # Record partial sale and verify realised P&L
    sale = tracker.record_sale(ticker="AAPL", shares_sold=4, sell_price=190.0, sell_date="2025-10-01")
    assert sale["realised_pnl_usd"] == pytest.approx(4 * (190.0 - 150.0), abs=0.01)

    view_after = tracker.get_portfolio_view()
    assert view_after["realised_pnl_usd"] == pytest.approx(160.0, abs=0.01)

    # Confirm invalid non-US ticker in CSV is rejected
    with pytest.raises(ValueError):
        tracker.import_csv_text("ticker,shares,average_cost,purchase_date\nBBCA.JK,100,9000,2025-01-01\n")


def test_research_report_citations_opinion_tagging_and_pdf_export(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    report = create_research_report(
        symbol_or_topic="AAPL",
        question="How does AAPL's trend and risk profile look?",
        skill="company_snapshot",
        thesis_notes="Services recurring revenue provides durable margin support.",
        custom_claims=["Management could accelerate buybacks next year."],
        data_hub=offline_data_hub,
        settings=isolated_settings,
    )
    assert report["target_symbol"] == "AAPL"
    assert len(report["citations"]) >= 4
    for idx, cit in enumerate(report["citations"], start=1):
        assert cit["id"] == idx
        assert f"[{idx}]" in report["markdown"]

    assert any("[opinion/estimate]" in item for item in report["flagged_opinions"])
    assert "[opinion/estimate]" in report["markdown"]
    assert "not financial advice" in report["disclaimer"].lower()

    md_path = isolated_settings.artifacts_dir / report["md_path"]
    pdf_path = isolated_settings.artifacts_dir / report["pdf_path"]
    assert md_path.exists()
    assert pdf_path.exists()

    pdf_bytes = pdf_path.read_bytes()
    assert pdf_bytes.startswith(b"%PDF-1.4")
    assert b"%%EOF" in pdf_bytes


def test_research_report_supports_macro_topics_indices_and_structured_sections(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    for topic in ("Fed", "Inflation", "Geopolitics", "^VIX"):
        rep = create_research_report(
            symbol_or_topic=topic,
            question=f"Assess {topic} impact on US equities",
            skill="macro_overview",
            structured_sections={
                "macro": "Growth remains resilient while disinflation stalls.",
                "fed_rates": ["Market pricing higher-for-longer policy path."],
                "geopolitics": "Supply chain tariff sensitivity elevated.",
            },
            data_hub=offline_data_hub,
            settings=isolated_settings,
        )
        assert rep["report_id"].startswith("res-")
        assert rep["citations"]
        if topic == "^VIX":
            assert rep["target_symbol"] == "^VIX"
            assert rep["topic_mode"] == "index"
        else:
            assert rep["target_symbol"] == "SPY"
            assert rep["topic_mode"] == "macro_topic"
            assert "FEDFUNDS" in rep["markdown"] or "CPIAUCSL" in rep["markdown"]


def test_theses_repo_lifecycle_and_validation(isolated_settings: Settings) -> None:
    from api.storage.theses_repo import ThesesRepo

    repo = ThesesRepo(isolated_settings)
    created = repo.create_thesis(
        symbol_or_topic="AAPL",
        title="Services margin compounding",
        thesis_type="equity",
        conviction="high",
        summary="Installed base drives recurring services gross margin expansion.",
        entry_criteria=["RSI(14) < 45", "P/E < 30"],
        invalidation_triggers=["Services growth < 5% YoY"],
        catalysts=["WWDC AI rollout"],
        target_price=260.0,
        stop_price=195.0,
        review_due_date="2026-03-01",
    )
    tid = created["thesis_id"]
    assert created["status"] == "IDEA"
    assert len(created["events"]) == 1

    updated = repo.update_thesis(tid, target_price=275.0, note="Raised target post-earnings")
    assert updated["target_price"] == pytest.approx(275.0)

    active = repo.transition_status(tid, "ACTIVE", note="Entered core position")
    assert active["status"] == "ACTIVE"
    assert len(active["events"]) >= 3

    closed = repo.transition_status(tid, "CLOSED", note="Target reached", outcome_notes="+25% realised")
    assert closed["status"] == "CLOSED"
    assert closed["outcome_notes"] == "+25% realised"
    assert len(repo.list_theses(status="CLOSED")) == 1

    with pytest.raises(ValueError):
        repo.create_thesis(symbol_or_topic="MSFT", title="Bad", status="INVALID")


def test_research_report_formats_etf_expense_ratio_without_multiplying_by_100(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    report = create_research_report(
        symbol_or_topic="SCHD",
        question="Summarize SCHD ETF expense ratio and top holdings.",
        skill="company_snapshot",
        data_hub=offline_data_hub,
        settings=isolated_settings,
    )
    assert "Expense Ratio: `0.06%`" in report["markdown"]
    assert "Expense Ratio: `6.00%`" not in report["markdown"]
