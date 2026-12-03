"""Unit tests for deterministic technical indicators, regime, safe AST calc, valuation, risk, and portfolio math."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from agent.compute.calc import evaluate_calc
from agent.compute.portfolio import compute_portfolio_analytics, optimize_portfolio_weights
from agent.compute.risk import compute_returns_and_risk
from agent.compute.valuation import compute_comps, compute_dcf, compute_financial_scores, compute_wacc
from agent.data_service.data_hub import DataHub
from agent.indicators.engine import INDICATOR_COLUMNS, compute_indicators, compute_technical_summary
from agent.indicators.regime import assess_market_regime, compute_turbulence


def test_indicators_accuracy_and_causality(synthetic_ohlcv_map: dict[str, pd.DataFrame]) -> None:
    df = synthetic_ohlcv_map["AAPL"].copy()
    ind = compute_indicators(df)

    for col in INDICATOR_COLUMNS:
        assert col in ind.columns

    # Exact SMA_20 check against manual rolling mean on last bar
    expected_sma20 = float(df["close"].iloc[-20:].mean())
    assert ind["sma_20"].iloc[-1] == pytest.approx(expected_sma20, rel=1e-6)

    # Exact Bollinger Bands (20, 2sd population std ddof=0) check
    expected_bb_std = float(df["close"].iloc[-20:].std(ddof=0))
    assert ind["bb_middle"].iloc[-1] == pytest.approx(expected_sma20, rel=1e-6)
    assert ind["bb_upper"].iloc[-1] == pytest.approx(expected_sma20 + 2.0 * expected_bb_std, rel=1e-6)
    assert ind["bb_lower"].iloc[-1] == pytest.approx(expected_sma20 - 2.0 * expected_bb_std, rel=1e-6)

    # RSI bounded [0, 100], ATR > 0, ADX bounded [0, 100]
    valid_rsi = ind["rsi_14"].dropna()
    assert ((valid_rsi >= 0.0) & (valid_rsi <= 100.0)).all()
    assert (ind["atr_14"].dropna() > 0.0).all()
    valid_adx = ind["adx_14"].dropna()
    assert ((valid_adx >= 0.0) & (valid_adx <= 100.0)).all()

    # MACD identity: macd_hist == macd - macd_signal
    valid_macd = ind.dropna(subset=["macd", "macd_signal", "macd_hist"])
    np.testing.assert_allclose(
        valid_macd["macd_hist"].to_numpy(),
        (valid_macd["macd"] - valid_macd["macd_signal"]).to_numpy(),
        rtol=1e-6,
        atol=1e-8,
    )

    # Causality check: modifying last bar must not alter prior bar indicators
    df_mod = df.copy()
    df_mod.loc[df_mod.index[-1], "close"] *= 1.25
    df_mod.loc[df_mod.index[-1], "high"] *= 1.25
    ind_mod = compute_indicators(df_mod)
    for col in INDICATOR_COLUMNS:
        assert ind[col].iloc[-2] == pytest.approx(ind_mod[col].iloc[-2], rel=1e-9)

    summary = compute_technical_summary(ind)
    assert summary["label"] == "computed"
    assert -1.0 <= summary["ma_vote"] <= 1.0
    assert -1.0 <= summary["oscillator_vote"] <= 1.0
    assert summary["signal"] in {"strong_buy", "buy", "neutral", "sell", "strong_sell"}


def test_turbulence_and_market_regime(offline_data_hub: DataHub, synthetic_ohlcv_map: dict[str, pd.DataFrame]) -> None:
    closes = pd.DataFrame(
        {
            sym: pd.Series(df["close"].to_numpy(), index=pd.to_datetime(df["date"]))
            for sym, df in synthetic_ohlcv_map.items()
            if sym in ("SPY", "QQQ", "IWM", "TLT", "GLD")
        }
    )
    rets = closes.pct_change().dropna()
    turb = compute_turbulence(rets, window=60)
    assert len(turb) == len(rets)
    assert (turb.iloc[:60] == 0.0).all()
    assert (turb.iloc[60:] >= 0.0).all()

    regime = assess_market_regime(offline_data_hub, turbulence_window=60)
    assert regime["label"] == "computed"
    assert regime["volatility_indicator_name"] == "vix"
    assert regime["volatility_symbol"] == "^VIX"
    assert "vix" in regime and regime["vix"] is not None
    assert regime["regime"] in {"calm", "normal", "elevated", "crisis"}


def test_evaluate_calc_safe_ast_and_rejection() -> None:
    res = evaluate_calc(
        "round(sqrt(mean(xs)^2 + stdev(xs)^2), 4) + pct_change(120, 100)",
        variables={"xs": [10.0, 20.0, 30.0]},
    )
    assert res["label"] == "computed"
    assert res["result"] == pytest.approx(22.5607, rel=1e-4)

    res_ln = evaluate_calc("ln(exp(2)) + log(100, 10) + abs(-3) + min(4, 2) + max(1, 5)")
    assert res_ln["result"] == pytest.approx(2.0 + 2.0 + 3.0 + 2.0 + 5.0, rel=1e-6)

    for unsafe in ("__import__('os').system('echo hi')", "open('/etc/passwd')", "1 / 0"):
        with pytest.raises(ValueError):
            evaluate_calc(unsafe)


def test_wacc_dcf_comps_and_financial_scores() -> None:
    wacc_res = compute_wacc(
        risk_free_rate=0.04,
        beta=1.2,
        equity_risk_premium=0.05,
        cost_of_debt=0.05,
        tax_rate=0.20,
        market_cap=800.0,
        total_debt=200.0,
    )
    # Ke = 0.04 + 1.2*0.05 = 0.10; Kd_after_tax = 0.05*(1-0.20) = 0.04; WACC = 0.8*0.10 + 0.2*0.04 = 0.088
    assert wacc_res["cost_of_equity"] == pytest.approx(0.10, abs=1e-6)
    assert wacc_res["after_tax_cost_of_debt"] == pytest.approx(0.04, abs=1e-6)
    assert wacc_res["wacc"] == pytest.approx(0.088, abs=1e-6)

    dcf = compute_dcf(
        base_fcf=100.0,
        growth_rate=0.08,
        terminal_growth=0.025,
        discount_rate=0.09,
        years=10,
        shares_outstanding=10.0,
        net_debt=50.0,
        current_price=150.0,
    )
    assert dcf["label"] == "computed"
    assert len(dcf["schedule"]) == 10
    assert len(dcf["sensitivity_grid"]) == 9
    assert dcf["intrinsic_value_per_share"] > 0

    comps = compute_comps(
        target={"symbol": "AAPL", "pe": 28.0, "ev_ebitda": 20.0},
        peers=[
            {"symbol": "MSFT", "pe": 32.0, "ev_ebitda": 22.0},
            {"symbol": "GOOGL", "pe": 24.0, "ev_ebitda": 16.0},
            {"symbol": "META", "pe": 26.0, "ev_ebitda": 18.0},
        ],
    )
    assert comps["multiples"]["pe"]["peer_median"] == pytest.approx(26.0, abs=1e-4)

    current = {
        "total_assets": 1000.0,
        "total_liabilities": 400.0,
        "current_assets": 450.0,
        "current_liabilities": 200.0,
        "retained_earnings": 300.0,
        "ebit": 150.0,
        "market_cap": 1500.0,
        "book_equity": 600.0,
        "revenue": 1200.0,
        "gross_profit": 500.0,
        "net_income": 110.0,
        "operating_cash_flow": 140.0,
        "long_term_debt": 150.0,
        "shares_outstanding": 100.0,
        "receivables": 100.0,
        "ppe": 350.0,
        "depreciation": 35.0,
        "sga": 180.0,
    }
    prior = {
        "total_assets": 950.0,
        "total_liabilities": 420.0,
        "current_assets": 400.0,
        "current_liabilities": 210.0,
        "retained_earnings": 250.0,
        "ebit": 120.0,
        "market_cap": 1200.0,
        "book_equity": 530.0,
        "revenue": 1050.0,
        "gross_profit": 420.0,
        "net_income": 90.0,
        "operating_cash_flow": 100.0,
        "long_term_debt": 180.0,
        "shares_outstanding": 100.0,
        "receivables": 95.0,
        "ppe": 340.0,
        "depreciation": 34.0,
        "sga": 165.0,
    }
    scores = compute_financial_scores(current, prior)
    assert scores["altman"]["z_score"] > 2.99
    assert scores["altman"]["z_zone"] == "safe"
    assert scores["piotroski"]["score"] == 9
    assert scores["beneish"]["m_score"] is not None
    assert scores["beneish"]["manipulation_risk"] is False


def test_risk_metrics_and_ledoit_wolf_optimization(synthetic_ohlcv_map: dict[str, pd.DataFrame]) -> None:
    aapl = synthetic_ohlcv_map["AAPL"]
    spy = synthetic_ohlcv_map["SPY"]

    risk = compute_returns_and_risk(aapl, benchmark=spy, risk_free_rate=0.04)
    assert risk["label"] == "computed"
    assert risk["annualised_volatility"] > 0.0
    assert risk["var_95"] >= 0.0
    assert risk["cvar_95"] >= risk["var_95"]
    assert risk["max_drawdown"] <= 0.0
    assert risk["sharpe_ratio"] is not None
    assert risk["sortino_ratio"] is not None
    assert risk["calmar_ratio"] is not None
    assert risk["benchmark_metrics"]["beta"] is not None
    assert 0.0 <= risk["benchmark_metrics"]["r_squared"] <= 1.0

    # Min observation guard (< 20 obs returns warnings and None vol/var)
    short_risk = compute_returns_and_risk(aapl.iloc[:10])
    assert short_risk["annualised_volatility"] is None
    assert short_risk["var_95"] is None
    assert len(short_risk["warnings"]) >= 2

    # Ledoit-Wolf portfolio optimization across 4 methods
    panel = pd.DataFrame(
        {
            sym: pd.Series(synthetic_ohlcv_map[sym]["close"].to_numpy(), index=synthetic_ohlcv_map[sym]["date"])
            for sym in ("AAPL", "MSFT", "NVDA", "SPY", "QQQ")
        }
    )
    ret_df = panel.pct_change().dropna()
    for method in ("min_variance", "max_sharpe", "risk_parity", "hrp"):
        opt = optimize_portfolio_weights(ret_df, method=method, max_weight=0.35, risk_free_rate=0.04)
        w = opt["weights"]
        assert sum(w.values()) == pytest.approx(1.0, abs=1e-4)
        assert all(0.0 <= val <= 0.35 + 1e-5 for val in w.values())
        assert 0.0 <= opt["shrinkage_alpha"] <= 1.0

    # Portfolio analytics (HHI, effective N, XIRR, TWR)
    holdings = [
        {"ticker": "AAPL", "sector": "Technology", "market_value": 5000.0},
        {"ticker": "MSFT", "sector": "Technology", "market_value": 3000.0},
        {"ticker": "SPY", "sector": "ETF", "market_value": 2000.0},
    ]
    nav = pd.Series(
        [1000.0, 5200.0, 10000.0],
        index=pd.to_datetime(["2025-01-01", "2025-06-01", "2025-12-31"]),
    )
    flows = [
        {"date": "2025-01-01", "amount": 1000.0},
        {"date": "2025-06-01", "amount": 4000.0},
        {"date": "2025-09-01", "amount": 4000.0},
    ]
    pa = compute_portfolio_analytics(holdings, nav_series=nav, cash_flows=flows, returns_df=ret_df)
    assert pa["total_value"] == pytest.approx(10000.0, abs=0.01)
    assert pa["concentration"]["hhi"] == pytest.approx(0.5**2 + 0.3**2 + 0.2**2, abs=1e-4)
    assert pa["concentration"]["effective_n"] == pytest.approx(1.0 / 0.38, abs=1e-2)
    assert pa["twr"] is not None
    assert pa["xirr"] is not None
