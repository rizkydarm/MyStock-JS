"""Realistic US equities & ETFs transaction cost and slippage model."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any


@dataclass
class USCostModel:
    """US equity/ETF execution cost model (commission, SEC/TAF, half-spread, slippage)."""

    commission_pct: float = 0.0
    sec_taf_bps: float = 0.2
    half_spread_bps: float = 2.0
    slippage_bps: float = 3.0
    atr_slippage_frac: float = 0.0

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> USCostModel:
        """Create a USCostModel from a config dictionary."""
        if not data:
            return cls()
        return cls(
            commission_pct=float(data.get("commission_pct", 0.0)),
            sec_taf_bps=float(data.get("sec_taf_bps", 0.2)),
            half_spread_bps=float(data.get("half_spread_bps", 2.0)),
            slippage_bps=float(data.get("slippage_bps", 3.0)),
            atr_slippage_frac=float(data.get("atr_slippage_frac", 0.0)),
        )

    def to_dict(self) -> dict[str, float]:
        """Serialize cost assumptions for backtest reports."""
        return asdict(self)

    def one_way_impact_bps(self, reference_price: float = 100.0, atr: float | None = None) -> float:
        """Return adverse execution impact in basis points (half-spread + slippage + optional ATR)."""
        atr_bps = 0.0
        if atr is not None and atr > 0.0 and reference_price > 0.0 and self.atr_slippage_frac > 0.0:
            atr_bps = (self.atr_slippage_frac * atr / reference_price) * 10_000.0
        return float(self.half_spread_bps + self.slippage_bps + atr_bps)

    def round_trip_cost_bps(self) -> float:
        """Approximate round-trip friction in basis points."""
        comm_bps = self.commission_pct * 10_000.0
        return float(2.0 * (self.half_spread_bps + self.slippage_bps + comm_bps) + self.sec_taf_bps)

    def fill_order(
        self,
        side: str,
        quantity: float,
        reference_price: float,
        atr: float | None = None,
    ) -> dict[str, float | str]:
        """Simulate a US stock/ETF fill with spread, slippage, commission, and sell-side SEC/TAF."""
        side_norm = side.strip().lower()
        if side_norm not in {"buy", "sell"}:
            raise ValueError(f"Unsupported order side '{side}'; expected 'buy' or 'sell'")
        if quantity < 0.0:
            raise ValueError("Order quantity must be non-negative")
        if reference_price <= 0.0:
            raise ValueError("Reference price must be positive")

        impact_bps = self.one_way_impact_bps(reference_price=reference_price, atr=atr)
        impact_frac = impact_bps / 10_000.0

        if side_norm == "buy":
            fill_price = reference_price * (1.0 + impact_frac)
        else:
            fill_price = max(1e-6, reference_price * (1.0 - impact_frac))

        reference_notional = reference_price * quantity
        notional = fill_price * quantity
        slippage_cost = abs(fill_price - reference_price) * quantity

        commission = notional * self.commission_pct
        if side_norm == "sell":
            commission += notional * (self.sec_taf_bps / 10_000.0)

        total_cost = slippage_cost + commission
        effective_cost_bps = (total_cost / reference_notional * 10_000.0) if reference_notional > 0.0 else 0.0

        return {
            "side": side_norm,
            "quantity": float(quantity),
            "reference_price": float(reference_price),
            "fill_price": float(fill_price),
            "reference_notional": float(reference_notional),
            "notional": float(notional),
            "slippage_cost": float(slippage_cost),
            "commission": float(commission),
            "total_cost": float(total_cost),
            "effective_cost_bps": float(effective_cost_bps),
        }


def breakeven_cost_bps(gross_pnl: float, total_reference_notional: float) -> float | None:
    """Compute fixed-path break-even transaction cost in bps per one-way notional traded.

    Returns None when notional is zero or gross PnL is non-positive (cost-unviable path).
    """
    if total_reference_notional <= 0.0 or gross_pnl <= 0.0:
        return None
    return float((gross_pnl / total_reference_notional) * 10_000.0)
