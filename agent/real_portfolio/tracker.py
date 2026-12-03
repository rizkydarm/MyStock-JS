"""Real Portfolio Tracker engine (real_portfolio.db ONLY, tracking-only, zero broker)."""

from __future__ import annotations

import csv
from datetime import date
import io
from typing import Any

import pandas as pd

from agent.compute.portfolio import compute_portfolio_analytics
from agent.data_service.validators import validate_us_ticker
from api.schemas.common import DEFAULT_DISCLAIMER
from api.storage.real_portfolio_repo import RealPortfolioRepo
from config.presets import load_universe_config
from config.settings import Settings, get_settings


def _universe_sector_map(settings: Settings) -> dict[str, str]:
    try:
        cfg = load_universe_config(settings.project_root / "config" / "universe.yaml")
        return {
            str(item.get("symbol", "")).upper(): str(item.get("sector", "") or "")
            for item in cfg.get("instruments", [])
            if item.get("symbol")
        }
    except Exception:
        return {}


class RealPortfolioTracker:
    """Isolated tracker for manually entered or CSV-imported real US holdings (no orders/broker)."""

    def __init__(self, data_hub: Any | None = None, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self.settings.ensure_dirs()
        self.repo = RealPortfolioRepo(settings=self.settings)
        self._data_hub = data_hub
        self._sector_map = _universe_sector_map(self.settings)

    @property
    def data_hub(self) -> Any:
        """Lazily construct DataHub when needed."""
        if self._data_hub is None:
            from agent.data_service.data_hub import DataHub

            self._data_hub = DataHub(settings=self.settings)
        return self._data_hub

    @staticmethod
    def _validate_iso_date(raw_date: str) -> str:
        clean = str(raw_date or "").strip()
        if not clean:
            raise ValueError("Date cannot be empty; expected YYYY-MM-DD")
        date.fromisoformat(clean[:10])
        return clean[:10]

    def upsert_holding(
        self,
        ticker: str,
        shares: float,
        average_cost: float,
        purchase_date: str,
        sector: str = "",
        notes: str = "",
        holding_id: int | None = None,
    ) -> dict[str, Any]:
        """Insert or update a real US equity/ETF holding in real_portfolio.db."""
        sym = validate_us_ticker(ticker, allow_index=False)
        clean_date = self._validate_iso_date(purchase_date)
        resolved_sector = str(sector or "").strip() or self._sector_map.get(sym, "")
        return self.repo.upsert_holding(
            ticker=sym,
            shares=float(shares),
            average_cost=float(average_cost),
            purchase_date=clean_date,
            sector=resolved_sector,
            notes=str(notes or ""),
            holding_id=holding_id,
        )

    def record_sale(
        self,
        ticker: str,
        shares_sold: float,
        sell_price: float,
        sell_date: str,
        notes: str = "",
    ) -> dict[str, Any]:
        """Record a manual sale of a real holding and persist realised P&L."""
        sym = validate_us_ticker(ticker, allow_index=False)
        clean_date = self._validate_iso_date(sell_date)
        return self.repo.record_sale(
            ticker=sym,
            shares_sold=float(shares_sold),
            sell_price=float(sell_price),
            sell_date=clean_date,
            notes=str(notes or ""),
        )

    def delete_holding(self, holding_id: int) -> dict[str, Any]:
        """Delete a holding row from real_portfolio.db by ID."""
        deleted = self.repo.delete_holding(int(holding_id))
        return {"deleted": deleted, "holding_id": int(holding_id)}

    def import_csv_text(self, csv_text: str, replace: bool = False) -> dict[str, Any]:
        """Parse CSV holding rows (ticker,shares,average_cost,purchase_date,sector,notes) and import."""
        text = str(csv_text or "").strip()
        if not text:
            raise ValueError("CSV text cannot be empty")
        reader = csv.DictReader(io.StringIO(text))
        if not reader.fieldnames:
            raise ValueError("CSV must contain a header row")

        norm_fields = {name.strip().lower(): name for name in reader.fieldnames if name}
        required = {"ticker", "shares", "average_cost", "purchase_date"}
        missing = sorted(required - set(norm_fields))
        if missing:
            raise ValueError(f"CSV missing required columns: {', '.join(missing)}")

        parsed_rows: list[dict[str, Any]] = []
        for idx, raw_row in enumerate(reader, start=2):
            row_lower = {k.strip().lower(): (v or "").strip() for k, v in raw_row.items() if k}
            if not any(row_lower.values()):
                continue
            sym = validate_us_ticker(row_lower["ticker"], allow_index=False)
            try:
                shares = float(row_lower["shares"])
                avg_cost = float(row_lower["average_cost"])
            except ValueError as exc:
                raise ValueError(f"Invalid numeric value in CSV row {idx}: {exc}") from exc
            p_date = self._validate_iso_date(row_lower["purchase_date"])
            sector = row_lower.get("sector", "") or self._sector_map.get(sym, "")
            notes = row_lower.get("notes", "")
            parsed_rows.append(
                {
                    "ticker": sym,
                    "shares": shares,
                    "average_cost": avg_cost,
                    "purchase_date": p_date,
                    "sector": sector,
                    "notes": notes,
                }
            )

        if not parsed_rows:
            raise ValueError("No valid holding rows found in CSV")

        imported = self.repo.import_rows(parsed_rows, replace=bool(replace))
        return {
            "imported_count": len(imported),
            "replaced": bool(replace),
            "holdings": imported,
        }

    def get_portfolio_view(self) -> dict[str, Any]:
        """Compute Yahoo Finance mark-to-market valuation, P&L, allocation, and portfolio risk."""
        raw_holdings = self.repo.list_holdings()
        realised_sales = self.repo.list_realised_sales()

        valued_holdings: list[dict[str, Any]] = []
        analytics_input: list[dict[str, Any]] = []
        returns_cols: dict[str, pd.Series] = {}

        total_cost_basis = 0.0
        total_market_value = 0.0

        for h in raw_holdings:
            sym = str(h["ticker"]).upper()
            shares = float(h["shares"])
            avg_cost = float(h["average_cost"])
            cost_basis = shares * avg_cost
            sector = str(h.get("sector") or self._sector_map.get(sym, "") or "Unknown")

            current_px = avg_cost
            try:
                quote = self.data_hub.get_quote(sym)
                q_px = float(quote.get("price") or quote.get("close") or 0.0)
                if q_px > 0.0:
                    current_px = q_px
            except Exception:
                pass

            try:
                ohlcv_df, _meta = self.data_hub.get_ohlcv(sym, period="1y")
                if ohlcv_df is not None and len(ohlcv_df) >= 20:
                    ser = pd.Series(
                        pd.to_numeric(ohlcv_df["close"], errors="coerce").to_numpy(dtype=float),
                        index=pd.to_datetime(ohlcv_df["date"]),
                    ).pct_change().dropna()
                    if len(ser) >= 10:
                        returns_cols[sym] = ser
            except Exception:
                pass

            market_value = shares * current_px
            unrealised_pnl = market_value - cost_basis
            unrealised_pct = (unrealised_pnl / cost_basis) if cost_basis > 0.0 else None

            total_cost_basis += cost_basis
            total_market_value += market_value

            valued_holdings.append(
                {
                    "id": h["id"],
                    "ticker": sym,
                    "shares": round(shares, 6),
                    "average_cost": round(avg_cost, 4),
                    "purchase_date": h["purchase_date"],
                    "sector": sector,
                    "notes": h.get("notes", ""),
                    "current_price_usd": round(current_px, 4),
                    "cost_basis_usd": round(cost_basis, 2),
                    "market_value_usd": round(market_value, 2),
                    "unrealised_pnl_usd": round(unrealised_pnl, 2),
                    "unrealised_pnl_pct": round(unrealised_pct, 6) if unrealised_pct is not None else None,
                    "weight_pct": 0.0,
                }
            )
            analytics_input.append(
                {
                    "ticker": sym,
                    "sector": sector,
                    "market_value": market_value,
                }
            )

        allocation_by_ticker: dict[str, float] = {}
        allocation_by_sector: dict[str, float] = {}
        for item in valued_holdings:
            weight_pct = (item["market_value_usd"] / total_market_value * 100.0) if total_market_value > 0 else 0.0
            item["weight_pct"] = round(weight_pct, 2)
            sym = item["ticker"]
            sec = item["sector"] or "Unknown"
            allocation_by_ticker[sym] = round(allocation_by_ticker.get(sym, 0.0) + weight_pct, 2)
            allocation_by_sector[sec] = round(allocation_by_sector.get(sec, 0.0) + weight_pct, 2)

        returns_df = pd.DataFrame(returns_cols).dropna(how="any") if returns_cols else None
        risk_analytics = compute_portfolio_analytics(
            holdings_valued=analytics_input,
            returns_df=returns_df,
            risk_free_rate=self.settings.risk_free_rate,
        )

        unrealised_total = total_market_value - total_cost_basis
        unrealised_total_pct = (unrealised_total / total_cost_basis) if total_cost_basis > 0 else None
        realised_total = sum(float(s.get("realised_pnl_usd", 0.0) or 0.0) for s in realised_sales)

        return {
            "ledger_type": "real_portfolio",
            "currency": "USD",
            "total_cost_basis_usd": round(total_cost_basis, 2),
            "total_market_value_usd": round(total_market_value, 2),
            "unrealised_pnl_usd": round(unrealised_total, 2),
            "unrealised_pnl_pct": round(unrealised_total_pct, 6) if unrealised_total_pct is not None else None,
            "realised_pnl_usd": round(realised_total, 2),
            "holdings": valued_holdings,
            "realised_sales": realised_sales,
            "allocation_by_ticker": allocation_by_ticker,
            "allocation_by_sector": allocation_by_sector,
            "risk_metrics": risk_analytics,
            "broker_connected": False,
            "live_trading_enabled": False,
            "disclaimer": DEFAULT_DISCLAIMER,
        }
