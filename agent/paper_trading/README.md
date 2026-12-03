# `agent/paper_trading/` — DCA Paper Trading Simulation ($100/Month Virtual)

## Purpose

Manages the virtual Dollar-Cost Averaging (DCA) paper-trading simulator `[P0]`: starts from a `$0` virtual balance, credits a `$100/month` virtual contribution on a configurable day (default 1st of month), executes simulated US stock/ETF buys at Yahoo Finance prices, tracks total contributed, shares, average cost, P&L, risk/drawdown, and manual kill switch, and writes exclusively to `data/db/paper_dca.db`. Accelerated historical DCA replay is `[P1]`.

## What Must NOT Go Here

- Any read or write access to `data/db/real_portfolio.db` or mixing of paper and real holdings/P&L.
- Legacy `$100,000` lump-sum virtual balance assumptions.
- Live trading, real broker APIs (Alpaca/IBKR), margin, leverage, or short selling.

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (D1, D3, D5)
- [07-KEBUTUHAN-DAN-KEPUTUSAN.md](../../docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md)
- [07-FinceptTerminal-Pemrosesan.md](../../docs/reverse-engineering/07-FinceptTerminal-Pemrosesan.md)
