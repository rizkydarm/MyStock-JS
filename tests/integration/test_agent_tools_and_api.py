"""Integration tests for agent tool dispatcher, CLI, Watchlist CRUD, /api/read/*, and /api/agent-tools/*."""

from __future__ import annotations

import json
import subprocess
import sys

import pytest

from agent.data_service.data_hub import DataHub
from agent.tools.cli import main as cli_main
from agent.tools.dispatcher import dispatch_tool
from config.settings import Settings


def test_dispatch_tool_and_cli_roundtrip(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
    capsys,
) -> None:
    calc_res = dispatch_tool("calc", {"expression": "(150 - 100) / 100"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert calc_res["result"] == pytest.approx(0.5)
    assert calc_res["label"] == "computed"

    specs = dispatch_tool("list_specialists", {}, settings=isolated_settings, data_hub=offline_data_hub)
    assert specs["count"] >= 4

    skills = dispatch_tool("list_skills", {}, settings=isolated_settings, data_hub=offline_data_hub)
    assert skills["count"] >= 6

    q = dispatch_tool("quote", {"symbol": "AAPL"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert q["symbol"] == "AAPL"
    assert q["currency"] == "USD"

    ind = dispatch_tool("indicators", {"symbol": "AAPL", "include_regime": True}, settings=isolated_settings, data_hub=offline_data_hub)
    assert ind["symbol"] == "AAPL"
    assert ind["summary"]["label"] == "computed"
    assert ind["regime"]["volatility_indicator_name"] == "vix"

    # In-process CLI test
    exit_code = cli_main(["calc", "--json", '{"expression": "mean([10, 20, 30])"}'])
    assert exit_code == 0
    captured = json.loads(capsys.readouterr().out)
    assert captured["result"] == pytest.approx(20.0)

    # Subprocess CLI smoke test (zero network required)
    proc = subprocess.run(
        [sys.executable, "-m", "agent.tools.cli", "list_specialists"],
        capture_output=True,
        text=True,
        check=True,
    )
    sub_out = json.loads(proc.stdout)
    assert sub_out["count"] >= 4


def test_watchlist_crud_lifecycle_and_ticker_validation(api_client) -> None:
    # Default seeded "US Core" watchlist exists
    list_res = api_client.get("/api/watchlists")
    assert list_res.status_code == 200
    initial_names = [w["name"] for w in list_res.json()["watchlists"]]
    assert "US Core" in initial_names

    # Create new watchlist
    create_res = api_client.post(
        "/api/watchlists",
        json={"name": "Tech Leaders", "description": "US large-cap tech", "symbols": ["AAPL", "MSFT"]},
    )
    assert create_res.status_code == 201
    wl = create_res.json()
    wl_id = wl["id"]
    assert [item["symbol"] for item in wl["items"]] == ["AAPL", "MSFT"]

    # Reject non-US ticker on creation & item add
    bad_create = api_client.post(
        "/api/watchlists",
        json={"name": "Bad WL", "symbols": ["BBCA.JK"]},
    )
    assert bad_create.status_code == 422

    bad_add = api_client.post(f"/api/watchlists/{wl_id}/items", json={"symbol": "BTC-USD"})
    assert bad_add.status_code == 422

    # Add valid US ticker
    add_res = api_client.post(f"/api/watchlists/{wl_id}/items", json={"symbol": "NVDA", "notes": "AI chip leader"})
    assert add_res.status_code == 201
    assert "NVDA" in [item["symbol"] for item in add_res.json()["items"]]

    # Rename watchlist
    patch_res = api_client.patch(f"/api/watchlists/{wl_id}", json={"name": "US Mega Tech"})
    assert patch_res.status_code == 200
    assert patch_res.json()["name"] == "US Mega Tech"

    # Remove ticker item
    del_item = api_client.delete(f"/api/watchlists/{wl_id}/items/MSFT")
    assert del_item.status_code == 200

    # Delete watchlist
    del_wl = api_client.delete(f"/api/watchlists/{wl_id}")
    assert del_wl.status_code == 200


def test_agent_tools_http_roundtrip_and_read_endpoints_isolation(
    api_client,
    isolated_settings: Settings,
) -> None:
    headers = {"X-Agent-Secret": isolated_settings.agent_secret.get_secret_value()}

    # 1. Seed via /api/agent-tools/* (server-side secret, zero browser headers)
    scr_res = api_client.post(
        "/api/agent-tools/screener/run",
        json={"symbols": ["AAPL", "MSFT", "SPY"], "criteria": {"limit": 5}},
        headers=headers,
    )
    assert scr_res.status_code == 200
    assert scr_res.json()["matched_count"] >= 1

    rep_res = api_client.post(
        "/api/agent-tools/research/report",
        json={"symbol_or_topic": "AAPL", "question": "Valuation and trend check"},
        headers=headers,
    )
    assert rep_res.status_code == 200
    rep_data = rep_res.json()
    report_id = rep_data["report_id"]

    bt_res = api_client.post(
        "/api/agent-tools/backtest/run",
        json={
            "name": "integration_sma",
            "strategy_type": "sma_crossover",
            "symbols": ["AAPL", "SPY"],
            "n_splits": 2,
            "train_sessions": 120,
            "val_sessions": 40,
        },
        headers=headers,
    )
    assert bt_res.status_code == 200
    run_id = bt_res.json()["run_id"]

    # Paper DCA execute ($100/mo from $0)
    dca_res = api_client.post(
        "/api/agent-tools/paper-dca/execute",
        json={"as_of_date": "2025-11-03", "amount_usd": 100.0, "target_weights": {"SPY": 1.0}},
        headers=headers,
    )
    assert dca_res.status_code == 200
    assert dca_res.json()["portfolio"]["total_contributed_usd"] == pytest.approx(100.0)

    # Real Portfolio upsert (separate ledger)
    real_res = api_client.post(
        "/api/agent-tools/real-portfolio/holdings",
        json={"ticker": "MSFT", "shares": 8, "average_cost": 350.0, "purchase_date": "2024-05-01"},
        headers=headers,
    )
    assert real_res.status_code == 200
    assert real_res.json()["portfolio"]["total_cost_basis_usd"] == pytest.approx(2800.0)

    # Generic /dispatch endpoint for P1 ML Lab
    ml_res = api_client.post(
        "/api/agent-tools/dispatch",
        json={
            "tool": "ml_lab_run",
            "payload": {
                "symbols": ["AAPL", "MSFT", "SPY", "QQQ"],
                "n_splits": 2,
                "train_sessions": 120,
                "val_sessions": 40,
            },
        },
        headers=headers,
    )
    assert ml_res.status_code == 200

    # 2. Verify all /api/read/* GET endpoints return HTTP 200
    read_paths = [
        "/",
        "/api/read/health",
        "/api/read/universe",
        "/api/read/quotes?symbols=AAPL,SPY,^VIX",
        "/api/read/candles/AAPL?period=1y",
        "/api/read/issuer/AAPL",
        "/api/read/watchlists",
        "/api/read/screener/latest",
        "/api/read/screener/runs",
        "/api/read/research/reports",
        f"/api/read/research/reports/{report_id}",
        f"/api/read/artifacts/{rep_data['pdf_path']}",
        "/api/read/backtests",
        f"/api/read/backtests/{run_id}",
        "/api/read/paper-dca",
        "/api/read/real-portfolio",
        "/api/read/ml/runs",
        "/api/read/registry/runs",
    ]
    for path in read_paths:
        resp = api_client.get(path)
        assert resp.status_code == 200, f"GET {path} returned {resp.status_code}: {resp.text}"

    # Verify strict ledger payload isolation between /api/read/paper-dca and /api/read/real-portfolio
    paper_view = api_client.get("/api/read/paper-dca").json()
    real_view = api_client.get("/api/read/real-portfolio").json()
    assert paper_view["ledger_type"] == "paper_dca"
    assert real_view["ledger_type"] == "real_portfolio"
    assert paper_view["initial_balance_usd"] == 0.0
    assert {p["symbol"] for p in paper_view["positions"]} == {"SPY"}
    assert {h["ticker"] for h in real_view["holdings"]} == {"MSFT"}
    assert "holdings" not in paper_view
    assert "monthly_contribution_usd" not in real_view


def test_read_quotes_trailing_returns_candles_periods_and_universe(api_client) -> None:
    # 1. Universe includes Top 5 Benchmark ETFs including ACWI and VT
    uni_resp = api_client.get("/api/read/universe")
    assert uni_resp.status_code == 200
    uni_symbols = {item["symbol"] for item in uni_resp.json()["instruments"]}
    assert {"VOO", "QQQ", "SPY", "ACWI", "VT"}.issubset(uni_symbols)

    # 2. Quotes include deterministic Day %, 7D %, and 1M % trailing returns
    quotes_resp = api_client.get("/api/read/quotes?symbols=AAPL,SPY,ACWI,VT")
    assert quotes_resp.status_code == 200
    quotes_by_sym = {q["symbol"]: q for q in quotes_resp.json()["quotes"]}
    for sym in ("AAPL", "SPY", "ACWI", "VT"):
        q = quotes_by_sym[sym]
        assert isinstance(q["change_pct"], float)
        assert isinstance(q["change_7d_pct"], float)
        assert isinstance(q["change_1m_pct"], float)

    mc_resp = api_client.get("/api/read/quotes?symbols=AAPL,SPY")
    assert mc_resp.status_code == 200
    mc_by_sym = {q["symbol"]: q for q in mc_resp.json()["quotes"]}
    for sym in ("AAPL", "SPY"):
        assert isinstance(mc_by_sym[sym]["market_cap"], (int, float))
        assert mc_by_sym[sym]["market_cap"] > 0

    # 3. Candles slice properly across 1mo, 3mo, 6mo, ytd, 1y, 3y and reject invalid periods
    counts: dict[str, int] = {}
    for period in ("1mo", "3mo", "6mo", "ytd", "1y", "3y"):
        resp = api_client.get(f"/api/read/candles/AAPL?period={period}")
        assert resp.status_code == 200, f"period={period} failed: {resp.text}"
        payload = resp.json()
        assert payload["period"] == period
        counts[period] = len(payload["bars"])

    assert counts["1mo"] < counts["3mo"] < counts["6mo"] < counts["1y"] <= counts["3y"]
    assert counts["6mo"] < counts["ytd"] <= counts["1y"]

    bad_period = api_client.get("/api/read/candles/AAPL?period=invalid")
    assert bad_period.status_code == 422


def test_watchlist_reorder_migration_and_batch_add(
    api_client,
    isolated_settings: Settings,
) -> None:
    import sqlite3

    from api.storage.watchlists_repo import WatchlistsRepo

    # 1. Verify safe migration when an existing watchlist_items table lacks sort_order
    with sqlite3.connect(isolated_settings.watchlists_db_path) as conn:
        conn.executescript(
            """
            DROP TABLE IF EXISTS watchlist_items;
            DROP TABLE IF EXISTS watchlists;
            DROP TABLE IF EXISTS watchlist_meta;
            CREATE TABLE watchlist_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE watchlists (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE watchlist_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                watchlist_id INTEGER NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
                symbol TEXT NOT NULL,
                notes TEXT NOT NULL DEFAULT '',
                added_at TEXT NOT NULL,
                UNIQUE(watchlist_id, symbol)
            );
            INSERT INTO watchlists (id, name, description, created_at, updated_at)
            VALUES (1, 'LegacyETF', 'No sort_order column yet', '2026-01-01', '2026-01-01');
            INSERT INTO watchlist_items (watchlist_id, symbol, notes, added_at) VALUES
                (1, 'VOO', '', '2026-01-01'),
                (1, 'QQQM', '', '2026-01-01'),
                (1, 'SCHD', '', '2026-01-01');
            INSERT INTO watchlist_meta (key, value) VALUES ('default_seeded', '1');
            """
        )
        conn.commit()

    repo = WatchlistsRepo(isolated_settings)
    migrated = repo.get_watchlist(1)
    assert migrated is not None
    assert migrated["symbols"] == ["VOO", "QQQM", "SCHD"]
    assert [i["sort_order"] for i in migrated["items"]] == [0, 1, 2]

    # 2. Batch add via symbols list (VT, IEFA, VYM)
    batch_res = api_client.post(
        "/api/watchlists/1/items",
        json={"symbols": ["VT", "IEFA", "VYM"]},
    )
    assert batch_res.status_code == 201
    assert batch_res.json()["symbols"] == ["VOO", "QQQM", "SCHD", "VT", "IEFA", "VYM"]

    # 3. Reorder items and confirm persistence on both /api/watchlists and /api/read/watchlists
    new_order = ["SCHD", "VYM", "VOO", "VT", "IEFA", "QQQM"]
    order_res = api_client.put("/api/watchlists/1/items/order", json={"symbols": new_order})
    assert order_res.status_code == 200
    assert order_res.json()["symbols"] == new_order

    read_wl = api_client.get("/api/read/watchlists").json()["watchlists"]
    assert read_wl[0]["symbols"] == new_order

    # 4. 404 for missing watchlist & 422 for unknown symbol
    missing_res = api_client.put("/api/watchlists/9999/items/order", json={"symbols": ["VOO"]})
    assert missing_res.status_code == 404

    unknown_sym = api_client.put("/api/watchlists/1/items/order", json={"symbols": ["VOO", "MSFT"]})
    assert unknown_sym.status_code == 422


def test_web_static_assets_send_no_cache_header(api_client) -> None:
    root_resp = api_client.get("/")
    assert root_resp.status_code == 200
    assert root_resp.headers.get("cache-control") == "no-cache, must-revalidate"

    js_resp = api_client.get("/web/js/api/client.js")
    assert js_resp.status_code == 200
    assert js_resp.headers.get("cache-control") == "no-cache, must-revalidate"


def test_api_lifespan_daily_timeline_updater_and_swr_candles(
    isolated_settings: Settings,
    fake_fetcher,
    monkeypatch,
) -> None:
    import time

    from fastapi.testclient import TestClient

    from api.app import create_app

    isolated_settings.timeline_auto_refresh_enabled = True
    isolated_settings.timeline_refresh_delay_seconds = 0.0
    isolated_settings.timeline_check_interval_seconds = 3600
    monkeypatch.setattr("agent.data_service.data_hub.YahooClient", lambda *a, **kw: fake_fetcher)

    app = create_app(settings=isolated_settings)
    with TestClient(app) as client:
        status_payload = {}
        for _ in range(40):
            health_resp = client.get("/api/read/health")
            assert health_resp.status_code == 200
            status_payload = health_resp.json().get("timeline_updater", {})
            if status_payload.get("last_sweep_at"):
                break
            time.sleep(0.05)

        assert status_payload.get("enabled") is True
        assert status_payload.get("running") is True
        assert status_payload.get("last_sweep_at") is not None
        assert status_payload.get("error_count") == 0

        # AAPL was pre-warmed by startup catch-up sweep -> instant cache hit on 6mo
        calls_before = len(fake_fetcher.calls)
        candles_resp = client.get("/api/read/candles/AAPL?period=6mo")
        assert candles_resp.status_code == 200
        body = candles_resp.json()
        assert body["cache_hit"] is True
        assert len(body["bars"]) > 0
        assert len(fake_fetcher.calls) == calls_before


def test_new_cli_tools_read_extended_macro_theses_and_issuer_ui_key_parity(
    api_client,
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    from pathlib import Path

    # 1. Verify new agent tools via dispatch_tool
    fund_res = dispatch_tool("fundamentals", {"symbol": "AAPL"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert fund_res["symbol"] == "AAPL"
    assert "roe" in fund_res and "profit_margin" in fund_res

    issuer_etf = dispatch_tool("issuer", {"symbol": "SCHD"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert issuer_etf["quote_type"] == "ETF"
    assert len(issuer_etf["etf_fund_data"]["top_holdings"]) >= 1

    etf_res = dispatch_tool("etf_holdings", {"symbol": "SCHD"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert etf_res["etf_fund_data"]["is_etf"] is True

    fin_res = dispatch_tool("financials", {"symbol": "AAPL"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert len(fin_res["financials"]["income_annual"]["periods"]) >= 1

    earn_res = dispatch_tool("earnings", {"symbol": "AAPL"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert len(earn_res["earnings_dates"]) >= 1

    news_res = dispatch_tool("news", {"symbol": "AAPL"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert news_res["summary"]["count"] >= 1
    assert news_res["items"][0]["sentiment"]["label"] == "bullish"

    sec_res = dispatch_tool("sec_filings", {"symbol": "AAPL"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert sec_res["cik"] == "0000320193"

    macro_res = dispatch_tool("macro", {}, settings=isolated_settings, data_hub=offline_data_hub)
    assert "FEDFUNDS" in macro_res["fred_macro"]["series"]
    assert "spread_10y_3m" in macro_res["treasury_yield_curve"]

    # 2. Verify Read API endpoints (/issuer/{sym}, /issuer/{sym}/extended, /macro, /theses)
    eq_resp = api_client.get("/api/read/issuer/AAPL")
    assert eq_resp.status_code == 200
    assert eq_resp.json()["quote_type"] == "EQUITY"

    schd_resp = api_client.get("/api/read/issuer/SCHD")
    assert schd_resp.status_code == 200
    schd_json = schd_resp.json()
    assert schd_json["quote_type"] == "ETF"
    assert schd_json["etf_fund_data"]["top_holdings"]

    ext_eq = api_client.get("/api/read/issuer/AAPL/extended")
    assert ext_eq.status_code == 200
    ext_json = ext_eq.json()
    assert ext_json["financials"]["income_annual"]["periods"]
    assert ext_json["sec_filings"]["filings"]
    assert ext_json["news"]["items"]

    macro_resp = api_client.get("/api/read/macro")
    assert macro_resp.status_code == 200
    assert "FEDFUNDS" in macro_resp.json()["fred_macro"]["series"]

    # 3. Verify Thesis server-side CRUD + /api/read/theses
    headers = {"X-Agent-Secret": isolated_settings.agent_secret.get_secret_value()}
    t_create = api_client.post(
        "/api/agent-tools/theses",
        json={"symbol_or_topic": "SCHD", "title": "Quality dividend growth", "thesis_type": "etf"},
        headers=headers,
    )
    assert t_create.status_code == 200
    tid = t_create.json()["thesis_id"]

    t_list = api_client.get("/api/read/theses")
    assert t_list.status_code == 200
    assert any(t["thesis_id"] == tid for t in t_list.json()["theses"])

    t_detail = api_client.get(f"/api/read/theses/{tid}")
    assert t_detail.status_code == 200
    assert t_detail.json()["symbol_or_topic"] == "SCHD"

    # 4. Regression check for Gap #1 key parity & ETF formatting in web/js/pages/issuer.js
    issuer_js = (Path(__file__).resolve().parents[2] / "web" / "js" / "pages" / "issuer.js").read_text(encoding="utf-8")
    assert "fund.roe" in issuer_js
    assert "fund.profit_margin" in issuer_js
    assert "resolveExpenseRatioDisplay" in issuer_js
    assert "pickFundOpValue" in issuer_js
    assert "Math.abs(fund.net_expense_ratio) <= 0.25" not in issuer_js


def test_skill_aligned_cli_tools_watchlist_real_portfolio_dcf_ratios_and_thesis_aliases(
    isolated_settings: Settings,
    offline_data_hub: DataHub,
) -> None:
    from agent.paper_trading.dca_engine import PaperDcaEngine

    # Seed isolated Paper DCA ($100/mo) and Real Portfolio separately to verify ledger isolation
    PaperDcaEngine(data_hub=offline_data_hub, settings=isolated_settings).contribute_and_buy(
        as_of_date="2025-11-03",
        amount_usd=100.0,
        target_weights={"SPY": 1.0},
    )
    dispatch_tool(
        "real_portfolio_upsert",
        {"ticker": "AAPL", "shares": 3, "average_cost": 180.0, "purchase_date": "2025-01-15"},
        settings=isolated_settings,
        data_hub=offline_data_hub,
    )

    wl_res = dispatch_tool("watchlist_list", {}, settings=isolated_settings, data_hub=offline_data_hub)
    assert wl_res["count"] >= 1
    assert any(w["name"] == "US Core" for w in wl_res["watchlists"])

    rp_res = dispatch_tool("real_portfolio_get", {}, settings=isolated_settings, data_hub=offline_data_hub)
    assert rp_res["ledger_type"] == "real_portfolio"
    assert {h["ticker"] for h in rp_res["holdings"]} == {"AAPL"}
    assert "monthly_contribution_usd" not in rp_res

    # dcf supports both symbol auto-lookup and explicit base_fcf
    dcf_sym = dispatch_tool("dcf", {"symbol": "AAPL"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert dcf_sym["symbol"] == "AAPL"
    assert dcf_sym["intrinsic_value_per_share"] > 0
    assert dcf_sym["label"] == "computed"

    dcf_explicit = dispatch_tool(
        "dcf",
        {"base_fcf": 100.0, "growth_rate": 0.08, "discount_rate": 0.10, "shares_outstanding": 10.0},
        settings=isolated_settings,
        data_hub=offline_data_hub,
    )
    assert dcf_explicit["intrinsic_value_per_share"] > 0

    with pytest.raises(ValueError):
        dispatch_tool("dcf", {}, settings=isolated_settings, data_hub=offline_data_hub)

    # ratios supports symbol, financial scores (current), and comps (target + peers)
    rat_sym = dispatch_tool("ratios", {"symbol": "AAPL"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert rat_sym["symbol"] == "AAPL"
    assert rat_sym["ratios"]["pe_ratio"] == pytest.approx(26.5)
    assert rat_sym["ratios"]["earnings_yield"] == pytest.approx(1.0 / 26.5, rel=1e-4)
    assert rat_sym["ratios"]["fcf_yield"] > 0

    rat_scores = dispatch_tool(
        "ratios",
        {
            "current": {
                "total_assets": 1000.0,
                "total_liabilities": 400.0,
                "current_assets": 300.0,
                "current_liabilities": 150.0,
                "retained_earnings": 250.0,
                "ebit": 120.0,
                "market_cap": 2000.0,
                "revenue": 900.0,
                "net_income": 90.0,
                "operating_cash_flow": 110.0,
            }
        },
        settings=isolated_settings,
        data_hub=offline_data_hub,
    )
    assert "altman" in rat_scores and "piotroski" in rat_scores

    rat_comps = dispatch_tool(
        "ratios",
        {
            "target": {"symbol": "AAPL", "pe": 26.5},
            "peers": [{"symbol": "MSFT", "pe": 32.0}, {"symbol": "GOOGL", "pe": 22.0}],
        },
        settings=isolated_settings,
        data_hub=offline_data_hub,
    )
    assert rat_comps["multiples"]["pe"]["peer_median"] == pytest.approx(27.0)

    with pytest.raises(ValueError):
        dispatch_tool("ratios", {}, settings=isolated_settings, data_hub=offline_data_hub)

    # thesis_create & thesis_list accept skill-style ticker/thesis_text aliases
    created = dispatch_tool(
        "thesis_create",
        {"ticker": "NVDA", "title": "CUDA ecosystem moat", "thesis_text": "Developer lock-in sustains margins"},
        settings=isolated_settings,
        data_hub=offline_data_hub,
    )
    assert created["symbol_or_topic"] == "NVDA"
    assert "Developer lock-in" in created["summary"]

    listed = dispatch_tool("thesis_list", {"ticker": "NVDA"}, settings=isolated_settings, data_hub=offline_data_hub)
    assert listed["count"] == 1
    assert listed["theses"][0]["symbol_or_topic"] == "NVDA"
