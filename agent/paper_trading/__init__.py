"""Virtual $100/month DCA paper-trading simulator (isolated to paper_dca.db)."""

from agent.paper_trading.dca_engine import KillSwitchActiveError, PaperDcaEngine

__all__ = ["KillSwitchActiveError", "PaperDcaEngine"]
