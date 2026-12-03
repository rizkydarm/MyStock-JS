"""Virtual $100/month DCA paper-trading engine (paper_dca.db ONLY, starts from $0.00)."""

from __future__ import annotations

from datetime import date, datetime
import uuid
from typing import Any

import pandas as pd

from api.schemas.common import DEFAULT_DISCLAIMER
from api.storage.paper_dca_repo import PaperDcaRepo
from config.settings import Settings, get_settings
from agent.data_service.validators import validate_us_ticker


class KillSwitchActiveError(RuntimeError):
    """Raised when attempting a paper DCA buy while the kill switch is active."""


def _parse_iso_date(value: str | date | None) -> date:
    if value is None:
        return date.today()
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value).strip()[:10])


def _month_schedule_dates(start: date, end: date, contribution_day: int) -> list[date]:
    """Generate monthly contribution target dates between start and end inclusive."""
    dates: list[date] = []
    year, month = start.year, start.month
    while (year, month) <= (end.year, end.month):
        day = min(int(contribution_day), 28)
        candidate = date(year, month, day)
        if start <= candidate <= end:
            dates.append(candidate)
        if month == 12:
            year += 1
            month = 1
        else:
            month += 1
    return dates


class PaperDcaEngine:
    """Dollar-Cost Averaging virtual paper-trading engine isolated to paper_dca.db."""

    def __init__(self, data_hub: Any | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_dirs()
        self.repo = PaperDcaRepo(settings=self.settings)
        self._data_hub = data_hub

    @property
    def data_hub(self) -> Any:
        """Lazily construct DataHub when needed."""
        if self._data_hub is None:
            from agent.data_service.data_hub import DataHub

            self._data_hub = DataHub(settings=self.settings)
        return self._data_hub

    @staticmethod
    def _normalize_weights(target_weights: dict[str, float] | None) -> dict[str, float]:
        if not target_weights:
            return {"SPY": 1.0}
        cleaned: dict[str, float] = {}
        for raw_sym, raw_w in target_weights.items():
            sym = validate_us_ticker(str(raw_sym), allow_index=False)
            w = float(raw_w)
            if w <= 0.0:
                raise ValueError(f"Weight for {sym} must be positive, got {w}")
            cleaned[sym] = cleaned.get(sym, 0.0) + w
        total = sum(cleaned.values())
        if total <= 0.0:
            raise ValueError("Target weights must sum to a positive value")
        return {sym: round(w / total, 6) for sym, w in cleaned.items()}

    def _get_price_as_of(self, symbol: str, as_of: date) -> tuple[float, str]:
        """Resolve USD execution price for a US ticker on or before as_of date."""
        sym = validate_us_ticker(symbol, allow_index=False)
        today = date.today()
        if as_of < today:
            start_str = (pd.Timestamp(as_of) - pd.Timedelta(days=14)).strftime("%Y-%m-%d")
            end_str = as_of.isoformat()
            df, _meta = self.data_hub.get_ohlcv(sym, start=start_str, end=end_str)
            if df is not None and not df.empty:
                eligible = df[pd.to_datetime(df["date"]).dt.date <= as_of]
                if not eligible.empty:
                    row = eligible.iloc[-1]
                    price = float(row["close"])
                    bar_date = pd.Timestamp(row["date"]).strftime("%Y-%m-%d")
                    return price, bar_date

        quote = self.data_hub.get_quote(sym)
        price = float(quote.get("price") or quote.get("close") or 0.0)
        if price <= 0.0:
            raise ValueError(f"Unable to obtain positive USD price for {sym}")
        quote_date = str(quote.get("as_of_date") or as_of.isoformat())
        return price, quote_date

    def configure(
        self,
        monthly_contribution_usd: float = 100.0,
        contribution_day: int = 1,
        target_weights: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        """Update DCA schedule, monthly contribution amount, and US ticker allocation weights."""
        current = self.repo.get_config()
        weights = self._normalize_weights(
            target_weights if target_weights is not None else current.get("target_weights")
        )
        saved = self.repo.save_config(
            monthly_contribution_usd=float(monthly_contribution_usd),
            contribution_day=int(contribution_day),
            target_weights=weights,
        )
        return {
            "config": saved,
            "portfolio": self.get_portfolio_view(),
        }

    def set_kill_switch(self, active: bool, reason: str = "") -> dict[str, Any]:
        """Enable or disable the manual paper-trading kill switch."""
        saved = self.repo.set_kill_switch(active=bool(active), reason=str(reason or ""))
        return {
            "config": saved,
            "portfolio": self.get_portfolio_view(),
        }

    def contribute_and_buy(
        self,
        as_of_date: str | date | None = None,
        amount_usd: float | None = None,
        target_weights: dict[str, float] | None = None,
    ) -> dict[str, Any]:
        """Credit a virtual USD contribution (from $0 base) and buy target US stocks/ETFs."""
        cfg = self.repo.get_config()
        if cfg["kill_switch_active"]:
            raise KillSwitchActiveError(
                f"Paper DCA kill switch is active ({cfg['kill_switch_reason'] or 'manual stop'}); "
                "new buys are blocked."
            )

        trade_dt = _parse_iso_date(as_of_date)
        trade_date_str = trade_dt.isoformat()
        amount = float(amount_usd if amount_usd is not None else cfg["monthly_contribution_usd"])
        if amount <= 0.0:
            raise ValueError("Contribution amount_usd must be positive")

        weights = self._normalize_weights(
            target_weights if target_weights is not None else cfg.get("target_weights")
        )

        # Fetch prices before mutating ledger so failures leave the ledger untouched
        priced_allocations: list[tuple[str, float, float, float]] = []
        items = list(weights.items())
        allocated_so_far = 0.0
        for idx, (sym, weight) in enumerate(items):
            if idx == len(items) - 1:
                notional = round(amount - allocated_so_far, 6)
            else:
                notional = round(amount * weight, 6)
                allocated_so_far += notional
            if notional <= 0.0:
                continue
            price_usd, _price_date = self._get_price_as_of(sym, trade_dt)
            shares = notional / price_usd
            priced_allocations.append((sym, shares, price_usd, notional))

        contribution = self.repo.record_contribution(
            contribution_date=trade_date_str,
            amount_usd=amount,
            status="completed",
            notes="Virtual monthly DCA contribution",
        )

        trades: list[dict[str, Any]] = []
        for sym, shares, price_usd, notional in priced_allocations:
            trades.append(
                self.repo.record_trade(
                    trade_date=trade_date_str,
                    symbol=sym,
                    shares=shares,
                    price_usd=price_usd,
                    notional_usd=notional,
                    cost_usd=0.0,
                    side="BUY",
                )
            )

        portfolio = self.get_portfolio_view()
        self.repo.save_snapshot(
            snapshot_date=trade_date_str,
            cash_usd=portfolio["cash_usd"],
            holdings_value_usd=portfolio["holdings_value_usd"],
            total_value_usd=portfolio["total_value_usd"],
            total_contributed_usd=portfolio["total_contributed_usd"],
            unrealised_pnl_usd=portfolio["unrealised_pnl_usd"],
            positions=portfolio["positions"],
        )

        return {
            "executed": True,
            "contribution": contribution,
            "trades": trades,
            "portfolio": portfolio,
        }

    def run_scheduled_if_due(self, as_of_date: str | date | None = None) -> dict[str, Any]:
        """Execute monthly DCA buy if due on or after contribution_day and not yet run this month."""
        cfg = self.repo.get_config()
        if cfg["kill_switch_active"]:
            return {
                "executed": False,
                "reason": "kill_switch_active",
                "kill_switch_reason": cfg["kill_switch_reason"],
                "portfolio": self.get_portfolio_view(),
            }

        target_dt = _parse_iso_date(as_of_date)
        due_day = min(int(cfg["contribution_day"]), 28)
        if target_dt.day < due_day:
            return {
                "executed": False,
                "reason": f"before_contribution_day_{due_day}",
                "portfolio": self.get_portfolio_view(),
            }

        month_prefix = target_dt.strftime("%Y-%m")
        ledger = self.repo.get_raw_ledger()
        already_ran = any(
            str(c.get("contribution_date", "")).startswith(month_prefix)
            for c in ledger["contributions"]
        )
        if already_ran:
            return {
                "executed": False,
                "reason": f"already_contributed_{month_prefix}",
                "portfolio": self.get_portfolio_view(),
            }

        return self.contribute_and_buy(as_of_date=target_dt)

    def replay_historical_dca(
        self,
        start_date: str | date,
        end_date: str | date,
        target_weights: dict[str, float] | None = None,
        monthly_contribution_usd: float = 100.0,
        contribution_day: int = 1,
    ) -> dict[str, Any]:
        """Accelerated historical DCA replay starting from $0.00 using Yahoo OHLCV prices."""
        start_dt = _parse_iso_date(start_date)
        end_dt = _parse_iso_date(end_date)
        if start_dt > end_dt:
            raise ValueError("start_date must be on or before end_date")
        if monthly_contribution_usd <= 0.0:
            raise ValueError("monthly_contribution_usd must be positive")
        if not 1 <= int(contribution_day) <= 28:
            raise ValueError("contribution_day must be between 1 and 28")

        cfg = self.repo.get_config()
        weights = self._normalize_weights(
            target_weights if target_weights is not None else cfg.get("target_weights")
        )
        schedule = _month_schedule_dates(start_dt, end_dt, int(contribution_day))
        if not schedule:
            raise ValueError("No monthly contribution dates fall inside the requested range")

        ohlcv_by_symbol: dict[str, pd.DataFrame] = {}
        fetch_start = (pd.Timestamp(start_dt) - pd.Timedelta(days=10)).strftime("%Y-%m-%d")
        fetch_end = (pd.Timestamp(end_dt) + pd.Timedelta(days=10)).strftime("%Y-%m-%d")
        for sym in weights:
            df, _meta = self.data_hub.get_ohlcv(sym, start=fetch_start, end=fetch_end)
            if df is None or df.empty:
                raise ValueError(f"No historical OHLCV available for {sym} in replay window")
            clean = df.copy()
            clean["date_only"] = pd.to_datetime(clean["date"]).dt.date
            clean = clean.sort_values("date_only").reset_index(drop=True)
            ohlcv_by_symbol[sym] = clean

        shares_held: dict[str, float] = {sym: 0.0 for sym in weights}
        cost_basis: dict[str, float] = {sym: 0.0 for sym in weights}
        total_contributed = 0.0
        steps: list[dict[str, Any]] = []
        equity_curve: list[dict[str, Any]] = []

        for sched_dt in schedule:
            # Find first trading date >= sched_dt and <= end_dt across symbols
            fill_prices: dict[str, tuple[float, date]] = {}
            for sym, df in ohlcv_by_symbol.items():
                eligible = df[(df["date_only"] >= sched_dt) & (df["date_only"] <= end_dt)]
                if eligible.empty:
                    eligible = df[df["date_only"] <= end_dt]
                if eligible.empty:
                    continue
                row = eligible.iloc[0]
                fill_prices[sym] = (float(row["close"]), row["date_only"])

            if len(fill_prices) != len(weights):
                continue

            total_contributed += float(monthly_contribution_usd)
            exec_date = max(dt for _, dt in fill_prices.values())
            step_buys: list[dict[str, Any]] = []

            for sym, weight in weights.items():
                alloc = float(monthly_contribution_usd) * weight
                px, bar_dt = fill_prices[sym]
                qty = alloc / px
                shares_held[sym] += qty
                cost_basis[sym] += alloc
                step_buys.append(
                    {
                        "symbol": sym,
                        "trade_date": bar_dt.isoformat(),
                        "price_usd": round(px, 4),
                        "shares": round(qty, 6),
                        "notional_usd": round(alloc, 2),
                    }
                )

            step_val = sum(shares_held[s] * fill_prices[s][0] for s in weights)
            step_pnl = step_val - total_contributed
            steps.append(
                {
                    "scheduled_date": sched_dt.isoformat(),
                    "execution_date": exec_date.isoformat(),
                    "contribution_usd": round(float(monthly_contribution_usd), 2),
                    "total_contributed_usd": round(total_contributed, 2),
                    "portfolio_value_usd": round(step_val, 2),
                    "unrealised_pnl_usd": round(step_pnl, 2),
                    "buys": step_buys,
                }
            )
            equity_curve.append(
                {
                    "date": exec_date.isoformat(),
                    "contributed_usd": round(total_contributed, 2),
                    "value_usd": round(step_val, 2),
                }
            )

        # Final mark-to-market at end_dt
        final_prices: dict[str, float] = {}
        for sym, df in ohlcv_by_symbol.items():
            eligible = df[df["date_only"] <= end_dt]
            last_row = eligible.iloc[-1] if not eligible.empty else df.iloc[-1]
            final_prices[sym] = float(last_row["close"])

        final_value = sum(shares_held[s] * final_prices[s] for s in weights)
        pnl_usd = final_value - total_contributed
        total_return_pct = (pnl_usd / total_contributed) if total_contributed > 0.0 else 0.0

        positions = []
        for sym in weights:
            sh = shares_held[sym]
            cb = cost_basis[sym]
            px = final_prices[sym]
            mv = sh * px
            positions.append(
                {
                    "symbol": sym,
                    "shares": round(sh, 6),
                    "average_cost_usd": round((cb / sh) if sh > 0 else 0.0, 4),
                    "current_price_usd": round(px, 4),
                    "market_value_usd": round(mv, 2),
                    "unrealised_pnl_usd": round(mv - cb, 2),
                }
            )

        replay_id = f"dca-replay-{uuid.uuid4().hex[:10]}"
        summary = {
            "months_executed": len(steps),
            "initial_balance_usd": 0.0,
            "positions": positions,
            "steps": steps,
            "equity_curve": equity_curve,
            "unrealised_pnl_usd": round(pnl_usd, 2),
            "disclaimer": DEFAULT_DISCLAIMER,
        }
        saved = self.repo.save_replay_result(
            replay_id=replay_id,
            start_date=start_dt.isoformat(),
            end_date=end_dt.isoformat(),
            monthly_contribution_usd=float(monthly_contribution_usd),
            contribution_day=int(contribution_day),
            target_weights=weights,
            total_contributed_usd=round(total_contributed, 2),
            final_value_usd=round(final_value, 2),
            total_return_pct=round(total_return_pct, 6),
            summary=summary,
        )
        return {**saved, "disclaimer": DEFAULT_DISCLAIMER}

    def get_portfolio_view(self) -> dict[str, Any]:
        """Return isolated read-only summary of the $100/month virtual DCA portfolio."""
        ledger = self.repo.get_raw_ledger()
        cfg = ledger["config"]
        contributions = ledger["contributions"]
        trades = ledger["trades"]
        replays = ledger["replays"]

        total_contributed = sum(float(c["amount_usd"]) for c in contributions)
        pos_agg: dict[str, dict[str, float]] = {}
        total_cash_outflow = 0.0

        for tr in trades:
            sym = str(tr["symbol"]).upper()
            side = str(tr["side"]).upper()
            shares = float(tr["shares"])
            notional = float(tr["notional_usd"])
            cost = float(tr.get("cost_usd", 0.0) or 0.0)
            entry = pos_agg.setdefault(sym, {"shares": 0.0, "cost_total": 0.0, "last_price": float(tr["price_usd"])})
            if side == "BUY":
                entry["shares"] += shares
                entry["cost_total"] += notional + cost
                entry["last_price"] = float(tr["price_usd"])
                total_cash_outflow += notional + cost
            elif side == "SELL":
                avg_c = (entry["cost_total"] / entry["shares"]) if entry["shares"] > 0 else 0.0
                entry["shares"] = max(0.0, entry["shares"] - shares)
                entry["cost_total"] = max(0.0, entry["cost_total"] - avg_c * shares)
                total_cash_outflow -= notional - cost

        cash_usd = max(0.0, total_contributed - total_cash_outflow)
        raw_positions: list[dict[str, Any]] = []
        holdings_value = 0.0

        for sym, entry in sorted(pos_agg.items()):
            sh = entry["shares"]
            if sh <= 1e-9:
                continue
            avg_cost = entry["cost_total"] / sh
            current_px = entry["last_price"]
            try:
                quote = self.data_hub.get_quote(sym)
                q_px = float(quote.get("price") or quote.get("close") or 0.0)
                if q_px > 0.0:
                    current_px = q_px
            except Exception:
                pass
            mv = sh * current_px
            pnl = mv - entry["cost_total"]
            pnl_pct = (pnl / entry["cost_total"]) if entry["cost_total"] > 0 else None
            holdings_value += mv
            raw_positions.append(
                {
                    "symbol": sym,
                    "shares": round(sh, 6),
                    "average_cost_usd": round(avg_cost, 4),
                    "current_price_usd": round(current_px, 4),
                    "market_value_usd": round(mv, 2),
                    "unrealised_pnl_usd": round(pnl, 2),
                    "unrealised_pnl_pct": round(pnl_pct, 6) if pnl_pct is not None else None,
                    "weight_pct": 0.0,
                }
            )

        total_value = cash_usd + holdings_value
        for pos in raw_positions:
            pos["weight_pct"] = round((pos["market_value_usd"] / holdings_value * 100.0) if holdings_value > 0 else 0.0, 2)

        unrealised_pnl = total_value - total_contributed
        unrealised_pnl_pct = (unrealised_pnl / total_contributed) if total_contributed > 0 else None

        return {
            "ledger_type": "paper_dca",
            "currency": "USD",
            "initial_balance_usd": 0.0,
            "monthly_contribution_usd": float(cfg["monthly_contribution_usd"]),
            "contribution_day": int(cfg["contribution_day"]),
            "target_weights": cfg["target_weights"],
            "total_contributed_usd": round(total_contributed, 2),
            "cash_usd": round(cash_usd, 2),
            "holdings_value_usd": round(holdings_value, 2),
            "total_value_usd": round(total_value, 2),
            "unrealised_pnl_usd": round(unrealised_pnl, 2),
            "unrealised_pnl_pct": round(unrealised_pnl_pct, 6) if unrealised_pnl_pct is not None else None,
            "kill_switch_active": bool(cfg["kill_switch_active"]),
            "kill_switch_reason": str(cfg["kill_switch_reason"]),
            "positions": raw_positions,
            "contributions": contributions,
            "trades": trades,
            "replays": replays,
            "broker_connected": False,
            "live_trading_enabled": False,
            "disclaimer": DEFAULT_DISCLAIMER,
        }
