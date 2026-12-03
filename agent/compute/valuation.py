"""Deterministic corporate valuation and financial health scores (clean-room)."""

from __future__ import annotations

import statistics
from datetime import date
from typing import Any


def compute_wacc(
    risk_free_rate: float = 0.04,
    beta: float = 1.0,
    equity_risk_premium: float = 0.05,
    cost_of_debt: float = 0.05,
    tax_rate: float = 0.21,
    market_cap: float = 1.0,
    total_debt: float = 0.0,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Compute CAPM cost of equity, after-tax cost of debt, and WACC."""
    if market_cap < 0 or total_debt < 0:
        raise ValueError("market_cap and total_debt must be non-negative")
    total_capital = float(market_cap) + float(total_debt)
    if total_capital <= 0.0:
        raise ValueError("market_cap + total_debt must be strictly positive")

    tax_clamped = max(0.0, min(1.0, float(tax_rate)))
    cost_of_equity = float(risk_free_rate) + float(beta) * float(equity_risk_premium)
    after_tax_debt = float(cost_of_debt) * (1.0 - tax_clamped)
    equity_weight = float(market_cap) / total_capital
    debt_weight = float(total_debt) / total_capital
    wacc = equity_weight * cost_of_equity + debt_weight * after_tax_debt

    return {
        "cost_of_equity": round(cost_of_equity, 6),
        "after_tax_cost_of_debt": round(after_tax_debt, 6),
        "equity_weight": round(equity_weight, 6),
        "debt_weight": round(debt_weight, 6),
        "wacc": round(wacc, 6),
        "inputs": {
            "risk_free_rate": float(risk_free_rate),
            "beta": float(beta),
            "equity_risk_premium": float(equity_risk_premium),
            "cost_of_debt": float(cost_of_debt),
            "tax_rate": tax_clamped,
            "market_cap": float(market_cap),
            "total_debt": float(total_debt),
        },
        "source": "local_compute",
        "as_of_date": as_of_date or date.today().isoformat(),
        "label": "computed",
    }


def _project_dcf_core(
    base_fcf: float,
    growth_rate: float,
    terminal_growth: float,
    discount_rate: float,
    years: int,
    shares_outstanding: float,
    net_debt: float,
    stage2_growth: float | None,
    stage1_years: int | None,
    fade_to_terminal: bool,
    mid_year: bool,
) -> dict[str, Any]:
    if discount_rate <= terminal_growth:
        raise ValueError("discount_rate must be strictly greater than terminal_growth")

    fcf = float(base_fcf)
    pv_fcf_sum = 0.0
    schedule: list[dict[str, float | int]] = []
    s1_end = stage1_years if stage1_years is not None else (years // 2 if stage2_growth is not None else years)

    for yr in range(1, years + 1):
        if fade_to_terminal:
            frac = (yr - 1) / max(1, years - 1) if years > 1 else 0.0
            g = growth_rate + (terminal_growth - growth_rate) * frac
        elif stage2_growth is not None and yr > s1_end:
            g = stage2_growth
        else:
            g = growth_rate

        fcf = fcf * (1.0 + g)
        disc_exp = yr - 0.5 if mid_year else float(yr)
        df = 1.0 / ((1.0 + discount_rate) ** disc_exp)
        pv = fcf * df
        pv_fcf_sum += pv
        schedule.append(
            {
                "year": yr,
                "growth_rate": round(g, 6),
                "fcf": round(fcf, 2),
                "discount_factor": round(df, 6),
                "pv_fcf": round(pv, 2),
            }
        )

    terminal_value = fcf * (1.0 + terminal_growth) / (discount_rate - terminal_growth)
    pv_terminal = terminal_value / ((1.0 + discount_rate) ** years)
    enterprise_value = pv_fcf_sum + pv_terminal
    equity_value = enterprise_value - float(net_debt)
    per_share = equity_value / float(shares_outstanding)
    tv_pct = (pv_terminal / enterprise_value) if enterprise_value != 0.0 else 0.0

    return {
        "pv_fcf_sum": round(pv_fcf_sum, 2),
        "terminal_value": round(terminal_value, 2),
        "pv_terminal": round(pv_terminal, 2),
        "enterprise_value": round(enterprise_value, 2),
        "equity_value": round(equity_value, 2),
        "intrinsic_value_per_share": round(per_share, 4),
        "terminal_value_pct": round(tv_pct, 6),
        "schedule": schedule,
    }


def compute_dcf(
    base_fcf: float,
    growth_rate: float = 0.08,
    terminal_growth: float = 0.025,
    discount_rate: float = 0.09,
    years: int = 10,
    shares_outstanding: float = 1.0,
    net_debt: float = 0.0,
    stage2_growth: float | None = None,
    stage1_years: int | None = None,
    fade_to_terminal: bool = False,
    mid_year: bool = False,
    current_price: float | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Compute a deterministic two-stage/fading DCF valuation with a 3x3 sensitivity grid."""
    if years < 1:
        raise ValueError("years must be >= 1")
    if shares_outstanding <= 0:
        raise ValueError("shares_outstanding must be > 0")

    core = _project_dcf_core(
        base_fcf=base_fcf,
        growth_rate=growth_rate,
        terminal_growth=terminal_growth,
        discount_rate=discount_rate,
        years=years,
        shares_outstanding=shares_outstanding,
        net_debt=net_debt,
        stage2_growth=stage2_growth,
        stage1_years=stage1_years,
        fade_to_terminal=fade_to_terminal,
        mid_year=mid_year,
    )

    warnings: list[str] = []
    if core["terminal_value_pct"] > 0.75:
        warnings.append("Terminal value exceeds 75% of enterprise value; valuation is sensitive to terminal assumptions.")

    upside_pct: float | None = None
    if current_price is not None and current_price > 0:
        upside_pct = round((core["intrinsic_value_per_share"] / float(current_price)) - 1.0, 6)

    grid: list[dict[str, Any]] = []
    for dr_delta in (-0.01, 0.0, 0.01):
        dr = round(discount_rate + dr_delta, 6)
        for tg_delta in (-0.005, 0.0, 0.005):
            tg = round(terminal_growth + tg_delta, 6)
            if dr <= tg:
                val = None
            else:
                val = _project_dcf_core(
                    base_fcf=base_fcf,
                    growth_rate=growth_rate,
                    terminal_growth=tg,
                    discount_rate=dr,
                    years=years,
                    shares_outstanding=shares_outstanding,
                    net_debt=net_debt,
                    stage2_growth=stage2_growth,
                    stage1_years=stage1_years,
                    fade_to_terminal=fade_to_terminal,
                    mid_year=mid_year,
                )["intrinsic_value_per_share"]
            grid.append({"discount_rate": dr, "terminal_growth": tg, "intrinsic_value_per_share": val})

    return {
        **core,
        "current_price": float(current_price) if current_price is not None else None,
        "upside_pct": upside_pct,
        "sensitivity_grid": grid,
        "warnings": warnings,
        "source": "local_compute",
        "as_of_date": as_of_date or date.today().isoformat(),
        "label": "computed",
    }


def compute_comps(
    target: dict[str, Any],
    peers: list[dict[str, Any]],
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Compute comparable multiples (median, mean, range, premium/discount) against peers."""
    if not isinstance(target, dict):
        raise ValueError("target must be a dict")
    if not peers:
        raise ValueError("peers must be a non-empty list of dicts")

    multiples = ("pe", "forward_pe", "pb", "ps", "ev_ebitda", "peg")
    summary: dict[str, dict[str, float | int | None]] = {}

    for key in multiples:
        peer_vals = [
            float(p[key])
            for p in peers
            if isinstance(p, dict) and p.get(key) is not None and float(p[key]) > 0
        ]
        target_val_raw = target.get(key)
        target_val = float(target_val_raw) if target_val_raw is not None else None
        if peer_vals:
            med = float(statistics.median(peer_vals))
            avg = float(statistics.mean(peer_vals))
            prem = ((target_val / med) - 1.0) if (target_val is not None and med > 0.0) else None
            implied_upside = ((med / target_val) - 1.0) if (target_val is not None and target_val > 0.0) else None
            summary[key] = {
                "target": round(target_val, 4) if target_val is not None else None,
                "peer_count": len(peer_vals),
                "peer_median": round(med, 4),
                "peer_mean": round(avg, 4),
                "peer_min": round(min(peer_vals), 4),
                "peer_max": round(max(peer_vals), 4),
                "premium_vs_median_pct": round(prem, 6) if prem is not None else None,
                "implied_upside_pct": round(implied_upside, 6) if implied_upside is not None else None,
            }
        else:
            summary[key] = {
                "target": round(target_val, 4) if target_val is not None else None,
                "peer_count": 0,
                "peer_median": None,
                "peer_mean": None,
                "peer_min": None,
                "peer_max": None,
                "premium_vs_median_pct": None,
                "implied_upside_pct": None,
            }

    return {
        "target_symbol": target.get("symbol"),
        "peer_symbols": [p.get("symbol") for p in peers if isinstance(p, dict) and p.get("symbol")],
        "multiples": summary,
        "source": "local_compute",
        "as_of_date": as_of_date or date.today().isoformat(),
        "label": "computed",
    }


def _safe_div(num: float | None, den: float | None) -> float | None:
    if num is None or den is None or den == 0.0:
        return None
    return float(num) / float(den)


def _get_num(d: dict[str, Any], *keys: str) -> float | None:
    for k in keys:
        if k in d and d[k] is not None:
            return float(d[k])
    return None


def _compute_altman(cur: dict[str, Any]) -> dict[str, Any]:
    ta = _get_num(cur, "total_assets")
    tl = _get_num(cur, "total_liabilities")
    ca = _get_num(cur, "current_assets")
    cl = _get_num(cur, "current_liabilities")
    wc = _get_num(cur, "working_capital")
    if wc is None and ca is not None and cl is not None:
        wc = ca - cl
    re = _get_num(cur, "retained_earnings")
    ebit = _get_num(cur, "ebit", "operating_income")
    mve = _get_num(cur, "market_cap", "market_value_equity")
    be = _get_num(cur, "book_equity", "total_equity", "stockholders_equity")
    sales = _get_num(cur, "sales", "revenue", "total_revenue")

    z_score: float | None = None
    z_zone: str | None = None
    if None not in (ta, tl, wc, re, ebit, mve, sales) and ta > 0 and tl > 0:
        z_score = round(
            1.2 * (wc / ta) + 1.4 * (re / ta) + 3.3 * (ebit / ta) + 0.6 * (mve / tl) + 1.0 * (sales / ta),
            4,
        )
        z_zone = "safe" if z_score > 2.99 else ("distress" if z_score < 1.81 else "grey")

    z_double_prime: float | None = None
    z_dp_zone: str | None = None
    eq_val = be if be is not None else mve
    if None not in (ta, tl, wc, re, ebit, eq_val) and ta > 0 and tl > 0:
        z_double_prime = round(
            6.56 * (wc / ta) + 3.26 * (re / ta) + 6.72 * (ebit / ta) + 1.05 * (eq_val / tl),
            4,
        )
        z_dp_zone = "safe" if z_double_prime > 2.60 else ("distress" if z_double_prime < 1.10 else "grey")

    return {
        "z_score": z_score,
        "z_zone": z_zone,
        "z_double_prime": z_double_prime,
        "z_double_prime_zone": z_dp_zone,
    }


def _compute_piotroski(cur: dict[str, Any], prior: dict[str, Any] | None) -> dict[str, Any]:
    ni_c = _get_num(cur, "net_income")
    ta_c = _get_num(cur, "total_assets")
    cfo_c = _get_num(cur, "operating_cash_flow", "cfo")
    ltd_c = _get_num(cur, "long_term_debt")
    ca_c = _get_num(cur, "current_assets")
    cl_c = _get_num(cur, "current_liabilities")
    sh_c = _get_num(cur, "shares_outstanding", "shares")
    gp_c = _get_num(cur, "gross_profit")
    rev_c = _get_num(cur, "revenue", "sales", "total_revenue")

    roa_c = _safe_div(ni_c, ta_c)
    lev_c = _safe_div(ltd_c, ta_c)
    cr_c = _safe_div(ca_c, cl_c)
    gm_c = _safe_div(gp_c, rev_c)
    at_c = _safe_div(rev_c, ta_c)

    tests: dict[str, bool | None] = {
        "positive_roa": (roa_c > 0.0) if roa_c is not None else None,
        "positive_cfo": (cfo_c > 0.0) if cfo_c is not None else None,
        "improving_roa": None,
        "accruals_quality": (cfo_c > ni_c) if (cfo_c is not None and ni_c is not None) else None,
        "lower_leverage": None,
        "higher_liquidity": None,
        "no_dilution": None,
        "higher_gross_margin": None,
        "higher_asset_turnover": None,
    }

    if prior is not None:
        ni_p = _get_num(prior, "net_income")
        ta_p = _get_num(prior, "total_assets")
        ltd_p = _get_num(prior, "long_term_debt")
        ca_p = _get_num(prior, "current_assets")
        cl_p = _get_num(prior, "current_liabilities")
        sh_p = _get_num(prior, "shares_outstanding", "shares")
        gp_p = _get_num(prior, "gross_profit")
        rev_p = _get_num(prior, "revenue", "sales", "total_revenue")

        roa_p = _safe_div(ni_p, ta_p)
        lev_p = _safe_div(ltd_p, ta_p)
        cr_p = _safe_div(ca_p, cl_p)
        gm_p = _safe_div(gp_p, rev_p)
        at_p = _safe_div(rev_p, ta_p)

        if roa_c is not None and roa_p is not None:
            tests["improving_roa"] = roa_c > roa_p
        if lev_c is not None and lev_p is not None:
            tests["lower_leverage"] = (lev_c < lev_p) if lev_p > 0 else (lev_c == 0.0)
        if cr_c is not None and cr_p is not None:
            tests["higher_liquidity"] = cr_c > cr_p
        if sh_c is not None and sh_p is not None:
            tests["no_dilution"] = sh_c <= sh_p
        if gm_c is not None and gm_p is not None:
            tests["higher_gross_margin"] = gm_c > gm_p
        if at_c is not None and at_p is not None:
            tests["higher_asset_turnover"] = at_c > at_p

    computable = [v for v in tests.values() if v is not None]
    score = sum(1 for v in computable if v)
    return {
        "score": int(score),
        "computable_tests": len(computable),
        "max_score": 9,
        "tests": tests,
    }


def _compute_beneish(cur: dict[str, Any], prior: dict[str, Any] | None) -> dict[str, Any]:
    if prior is None:
        return {
            "m_score": None,
            "manipulation_risk": None,
            "threshold": -1.78,
            "imputed_indices": 0,
            "components": {},
        }

    imputed = 0

    def _ratio_pair(num_c: float | None, num_p: float | None) -> float:
        nonlocal imputed
        val = _safe_div(num_c, num_p)
        if val is None or val <= 0:
            imputed += 1
            return 1.0
        return val

    rev_c = _get_num(cur, "revenue", "sales", "total_revenue")
    rev_p = _get_num(prior, "revenue", "sales", "total_revenue")
    rec_c = _get_num(cur, "receivables", "accounts_receivable")
    rec_p = _get_num(prior, "receivables", "accounts_receivable")
    dsri = _ratio_pair(_safe_div(rec_c, rev_c), _safe_div(rec_p, rev_p))

    gp_c = _get_num(cur, "gross_profit")
    gp_p = _get_num(prior, "gross_profit")
    if gp_c is None and rev_c is not None and _get_num(cur, "cogs", "cost_of_revenue") is not None:
        gp_c = rev_c - float(_get_num(cur, "cogs", "cost_of_revenue"))
    if gp_p is None and rev_p is not None and _get_num(prior, "cogs", "cost_of_revenue") is not None:
        gp_p = rev_p - float(_get_num(prior, "cogs", "cost_of_revenue"))
    gmi = _ratio_pair(_safe_div(gp_p, rev_p), _safe_div(gp_c, rev_c))

    ca_c = _get_num(cur, "current_assets")
    ca_p = _get_num(prior, "current_assets")
    ppe_c = _get_num(cur, "ppe", "property_plant_equipment")
    ppe_p = _get_num(prior, "ppe", "property_plant_equipment")
    ta_c = _get_num(cur, "total_assets")
    ta_p = _get_num(prior, "total_assets")
    aq_c = (1.0 - (ca_c + ppe_c) / ta_c) if None not in (ca_c, ppe_c, ta_c) and ta_c > 0 else None
    aq_p = (1.0 - (ca_p + ppe_p) / ta_p) if None not in (ca_p, ppe_p, ta_p) and ta_p > 0 else None
    aqi = _ratio_pair(aq_c, aq_p)

    sgi = _ratio_pair(rev_c, rev_p)

    dep_c = _get_num(cur, "depreciation")
    dep_p = _get_num(prior, "depreciation")
    dr_c = _safe_div(dep_c, (dep_c + ppe_c) if None not in (dep_c, ppe_c) else None)
    dr_p = _safe_div(dep_p, (dep_p + ppe_p) if None not in (dep_p, ppe_p) else None)
    depi = _ratio_pair(dr_p, dr_c)

    sga_c = _get_num(cur, "sga", "sga_expense")
    sga_p = _get_num(prior, "sga", "sga_expense")
    sgai = _ratio_pair(_safe_div(sga_c, rev_c), _safe_div(sga_p, rev_p))

    ltd_c = _get_num(cur, "long_term_debt") or 0.0
    cl_c = _get_num(cur, "current_liabilities")
    ltd_p = _get_num(prior, "long_term_debt") or 0.0
    cl_p = _get_num(prior, "current_liabilities")
    lev_c = _safe_div(ltd_c + cl_c, ta_c) if cl_c is not None else None
    lev_p = _safe_div(ltd_p + cl_p, ta_p) if cl_p is not None else None
    lvgi = _ratio_pair(lev_c, lev_p)

    ni_c = _get_num(cur, "net_income")
    cfo_c = _get_num(cur, "operating_cash_flow", "cfo")
    tata = _safe_div((ni_c - cfo_c) if None not in (ni_c, cfo_c) else None, ta_c)
    if tata is None:
        imputed += 1
        tata = 0.0

    m_score = round(
        -4.84
        + 0.920 * dsri
        + 0.528 * gmi
        + 0.404 * aqi
        + 0.892 * sgi
        + 0.115 * depi
        - 0.172 * sgai
        + 4.679 * tata
        - 0.327 * lvgi,
        4,
    )
    return {
        "m_score": m_score,
        "manipulation_risk": m_score > -1.78,
        "threshold": -1.78,
        "imputed_indices": imputed,
        "components": {
            "DSRI": round(dsri, 4),
            "GMI": round(gmi, 4),
            "AQI": round(aqi, 4),
            "SGI": round(sgi, 4),
            "DEPI": round(depi, 4),
            "SGAI": round(sgai, 4),
            "LVGI": round(lvgi, 4),
            "TATA": round(tata, 4),
        },
    }


def compute_financial_scores(
    current: dict[str, Any],
    prior: dict[str, Any] | None = None,
    as_of_date: str | None = None,
) -> dict[str, Any]:
    """Compute Altman Z/Z'', Piotroski F-Score, and Beneish M-Score from financial statement dicts."""
    if not isinstance(current, dict):
        raise ValueError("current financial dict is required")
    return {
        "altman": _compute_altman(current),
        "piotroski": _compute_piotroski(current, prior),
        "beneish": _compute_beneish(current, prior),
        "source": "local_compute",
        "as_of_date": as_of_date or date.today().isoformat(),
        "label": "computed",
    }
