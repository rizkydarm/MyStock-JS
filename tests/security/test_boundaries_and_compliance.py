"""Negative security boundary tests and static repository compliance checks."""

from __future__ import annotations

import ast
import re
import sqlite3
from pathlib import Path

import pytest

from agent.paper_trading.dca_engine import PaperDcaEngine
from agent.real_portfolio.tracker import RealPortfolioTracker
from config.settings import Settings

PROJECT_ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN_IMPORT_ROOTS = {
    "openai",
    "anthropic",
    "litellm",
    "openrouter",
    "alpaca",
    "alpaca_py",
    "ccxt",
    "ib_insync",
    "pyfolio",
    "rea",
    "polygon",
    "tiingo",
}


def test_agent_tools_rejects_browser_headers_with_403(
    api_client,
    isolated_settings: Settings,
) -> None:
    valid_secret = isolated_settings.agent_secret.get_secret_value()
    browser_header_cases = [
        {"Origin": "http://127.0.0.1:8765"},
        {"Referer": "http://127.0.0.1:8765/web/pages/dashboard.html"},
        {"Sec-Fetch-Site": "same-origin"},
        {"Sec-Fetch-Mode": "cors"},
        {"Sec-Fetch-Dest": "empty"},
    ]
    endpoints = [
        ("POST", "/api/agent-tools/dispatch", {"tool": "calc", "payload": {"expression": "1+1"}}),
        ("POST", "/api/agent-tools/screener/run", {"symbols": ["SPY"]}),
        ("POST", "/api/agent-tools/backtest/run", {"strategy_type": "buy_and_hold", "symbols": ["SPY"]}),
        ("POST", "/api/agent-tools/paper-dca/execute", {"amount_usd": 100.0}),
        ("POST", "/api/agent-tools/real-portfolio/holdings", {"ticker": "AAPL", "shares": 1, "average_cost": 100.0, "purchase_date": "2025-01-01"}),
        ("POST", "/api/agent-tools/theses", {"symbol_or_topic": "AAPL", "title": "Core thesis"}),
        ("POST", "/api/agent-tools/ml/run", {"symbols": ["SPY"]}),
    ]
    for method, url, body in endpoints:
        for hdr in browser_header_cases:
            resp = api_client.request(
                method,
                url,
                json=body,
                headers={"X-Agent-Secret": valid_secret, **hdr},
            )
            assert resp.status_code == 403, f"Expected 403 on {url} with {hdr}, got {resp.status_code}"


def test_agent_tools_rejects_missing_or_wrong_secret_with_401(api_client) -> None:
    for bad_headers in ({}, {"X-Agent-Secret": "wrong-secret"}):
        resp = api_client.post(
            "/api/agent-tools/dispatch",
            json={"tool": "calc", "payload": {"expression": "1+1"}},
            headers=bad_headers,
        )
        assert resp.status_code == 401


def test_read_endpoints_reject_mutating_methods_405(api_client) -> None:
    for method in ("POST", "PUT", "PATCH", "DELETE"):
        resp = api_client.request(method, "/api/read/health")
        assert resp.status_code == 405
        resp_wl = api_client.request(method, "/api/read/watchlists")
        assert resp_wl.status_code == 405


def test_artifact_path_traversal_blocked(api_client, isolated_settings: Settings) -> None:
    from api.storage.artifacts_store import ArtifactsStore

    store = ArtifactsStore(isolated_settings)
    with pytest.raises(ValueError):
        store.resolve_artifact_path("../../etc/passwd")

    resp = api_client.get("/api/read/artifacts/%2e%2e/%2e%2e/AGENTS.md")
    assert resp.status_code in (403, 404)


def test_paper_dca_and_real_portfolio_dbs_physically_isolated(
    isolated_settings: Settings,
    offline_data_hub,
) -> None:
    assert isolated_settings.paper_dca_db_path != isolated_settings.real_portfolio_db_path
    assert isolated_settings.paper_dca_db_path.exists()
    assert isolated_settings.real_portfolio_db_path.exists()

    paper = PaperDcaEngine(data_hub=offline_data_hub, settings=isolated_settings)
    real = RealPortfolioTracker(data_hub=offline_data_hub, settings=isolated_settings)

    paper.contribute_and_buy(as_of_date="2025-11-03", amount_usd=100.0, target_weights={"SPY": 1.0})
    real.upsert_holding(ticker="NVDA", shares=5, average_cost=110.0, purchase_date="2025-02-01")

    with sqlite3.connect(isolated_settings.paper_dca_db_path) as p_conn:
        p_tables = {r[0] for r in p_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "holdings" not in p_tables
        assert "realised_sales" not in p_tables

    with sqlite3.connect(isolated_settings.real_portfolio_db_path) as r_conn:
        r_tables = {r[0] for r in r_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert "dca_config" not in r_tables
        assert "dca_contributions" not in r_tables
        assert "dca_trades" not in r_tables

    assert isolated_settings.theses_db_path.exists()
    assert isolated_settings.theses_db_path not in {
        isolated_settings.paper_dca_db_path,
        isolated_settings.real_portfolio_db_path,
    }
    with sqlite3.connect(isolated_settings.theses_db_path) as t_conn:
        t_tables = {r[0] for r in t_conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
        assert {"theses", "thesis_events"}.issubset(t_tables)
        assert "holdings" not in t_tables
        assert "dca_config" not in t_tables


def test_static_scan_zero_forbidden_imports_or_google_genai() -> None:
    py_dirs = [PROJECT_ROOT / "agent", PROJECT_ROOT / "api", PROJECT_ROOT / "config"]
    violations: list[str] = []

    for base_dir in py_dirs:
        for py_file in sorted(base_dir.rglob("*.py")):
            source = py_file.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        root = alias.name.split(".")[0].lower()
                        if root in FORBIDDEN_IMPORT_ROOTS or alias.name.lower().startswith("google.genai"):
                            violations.append(f"{py_file.relative_to(PROJECT_ROOT)}: import {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    mod_l = node.module.lower()
                    root = mod_l.split(".")[0]
                    if root in FORBIDDEN_IMPORT_ROOTS or mod_l.startswith("google.genai"):
                        violations.append(f"{py_file.relative_to(PROJECT_ROOT)}: from {node.module}")

    assert violations == [], f"Forbidden imports detected: {violations}"


def test_static_scan_web_vanilla_only_and_no_agent_tools() -> None:
    web_dir = PROJECT_ROOT / "web"
    assert web_dir.is_dir()

    # Zero Node/npm/bundler/React artifacts in web/
    for forbidden_name in ("package.json", "package-lock.json", "yarn.lock", "pnpm-lock.yaml"):
        assert not (web_dir / forbidden_name).exists(), f"Forbidden file in web/: {forbidden_name}"
        assert not (PROJECT_ROOT / forbidden_name).exists(), f"Forbidden file in root: {forbidden_name}"
    assert not list(web_dir.rglob("node_modules"))
    assert not list(web_dir.rglob("*.ts"))
    assert not list(web_dir.rglob("*.tsx"))
    assert not list(web_dir.rglob("*.jsx"))

    # Zero /api/agent-tools references in web/
    for web_file in sorted(web_dir.rglob("*")):
        if web_file.is_file() and web_file.suffix in {".html", ".js", ".css"}:
            text = web_file.read_text(encoding="utf-8")
            assert "/api/agent-tools" not in text, f"Forbidden /api/agent-tools ref in {web_file}"
            assert "agent_tools" not in text, f"Forbidden agent_tools ref in {web_file}"


def test_repo_structure_agents_md_readmes_and_docs_untouched() -> None:
    # Exclude third-party .venv, .git, and .agents skills directories from root AGENTS.md check
    agents_files = [
        p
        for p in PROJECT_ROOT.rglob("AGENTS.md")
        if ".venv" not in p.parts and ".git" not in p.parts and ".agents" not in p.parts
    ]
    assert len(agents_files) == 1
    assert agents_files[0] == PROJECT_ROOT / "AGENTS.md"
    line_count = len(agents_files[0].read_text(encoding="utf-8").splitlines())
    assert line_count < 250, f"AGENTS.md must stay under 250 lines (got {line_count})"

    # Every folder inside the 6 top-level app/test/data/config trees has its README.md (40+ folders)
    expected_readme_dirs = [
        PROJECT_ROOT,
        PROJECT_ROOT / "agent",
        PROJECT_ROOT / "agent" / "specialists",
        PROJECT_ROOT / "agent" / "skills",
        PROJECT_ROOT / "agent" / "tools",
        PROJECT_ROOT / "agent" / "data_service",
        PROJECT_ROOT / "agent" / "indicators",
        PROJECT_ROOT / "agent" / "compute",
        PROJECT_ROOT / "agent" / "screener",
        PROJECT_ROOT / "agent" / "research",
        PROJECT_ROOT / "agent" / "strategies",
        PROJECT_ROOT / "agent" / "backtest",
        PROJECT_ROOT / "agent" / "paper_trading",
        PROJECT_ROOT / "agent" / "real_portfolio",
        PROJECT_ROOT / "agent" / "registry",
        PROJECT_ROOT / "agent" / "ml",
        PROJECT_ROOT / "api",
        PROJECT_ROOT / "api" / "auth",
        PROJECT_ROOT / "api" / "schemas",
        PROJECT_ROOT / "api" / "storage",
        PROJECT_ROOT / "api" / "routes",
        PROJECT_ROOT / "api" / "routes" / "read",
        PROJECT_ROOT / "api" / "routes" / "watchlist",
        PROJECT_ROOT / "api" / "routes" / "agent_tools",
        PROJECT_ROOT / "web",
        PROJECT_ROOT / "web" / "pages",
        PROJECT_ROOT / "web" / "css",
        PROJECT_ROOT / "web" / "js",
        PROJECT_ROOT / "web" / "js" / "api",
        PROJECT_ROOT / "web" / "js" / "components",
        PROJECT_ROOT / "web" / "vendor",
        PROJECT_ROOT / "config",
        PROJECT_ROOT / "data",
        PROJECT_ROOT / "data" / "db",
        PROJECT_ROOT / "data" / "parquet",
        PROJECT_ROOT / "data" / "cache",
        PROJECT_ROOT / "data" / "artifacts",
        PROJECT_ROOT / "tests",
        PROJECT_ROOT / "tests" / "unit",
        PROJECT_ROOT / "tests" / "integration",
        PROJECT_ROOT / "tests" / "security",
    ]
    for folder in expected_readme_dirs:
        assert (folder / "README.md").is_file(), f"Missing README.md in {folder.relative_to(PROJECT_ROOT)}"

    # docs/ untouched at 20 markdown files
    docs_files = sorted((PROJECT_ROOT / "docs").rglob("*.md"))
    assert len(docs_files) == 20
