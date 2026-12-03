# `agent/real_portfolio/` — Real Portfolio Tracker (Isolated Ledger)

## Purpose

Tracks the user's real US stock and ETF holdings entered manually (`ticker`, `shares`, `average_cost`, `purchase_date`) or via CSV import through the AI agent `[P0]`. Marks holdings to market with Yahoo Finance prices and computes current value, unrealised/realised P&L, allocation, sector exposure, and risk metrics inside the isolated `data/db/real_portfolio.db` ledger.

## What Must NOT Go Here

- Any mixing with `data/db/paper_dca.db` or `$100/month` virtual DCA paper-trading records.
- Order placement, execution engines, broker API connections, or credential vaults (tracking only).
- Direct write endpoints exposed to `web/` (web displays Real Portfolio Tracker read-only).

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../docs/01-VISI-DAN-RUANG-LINGKUP.md) (v1 scope item 10)
- [03-FITUR-DAN-PRIORITAS.md](../../docs/03-FITUR-DAN-PRIORITAS.md) (D2, D7)
- [07-KEBUTUHAN-DAN-KEPUTUSAN.md](../../docs/07-KEBUTUHAN-DAN-KEPUTUSAN.md)
