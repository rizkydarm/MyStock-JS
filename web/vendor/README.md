# `web/vendor/` — Self-Hosted Standalone Browser Assets

## Purpose

Stores pre-built, standalone browser JS and CSS assets loaded locally without Node/npm, bundlers, or external CDN links `[P0]`:

- `charts.js` — Standalone canvas candlestick, line, drawdown, and allocation chart library.
- `puppertino/puppertino-mobile.min.css` + `puppertino/LICENSE` — Self-hosted **Puppertino 2.0.0 mobile CSS bundle** (MIT licence) used for iPadOS 26 functional-layer material thickness levels (`.p-material-*`, `.p-material-chrome-touch`) and mobile/tablet design tokens. Real-time Puppertino Glass (`snapDOM`/`glassworks`) is intentionally omitted in v1.

## What Must NOT Go Here

- `node_modules/`, `package.json`, npm lockfiles, or bundler setups.
- Copied AGPL/GPL frontend code, external CDN links, or real-time WebGL/DOM-snapshot glass plugins (`snapDOM`/`glassworks`) in v1.

## Source Documents

- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
- [06-LISENSI-DAN-RISIKO.md](../../docs/06-LISENSI-DAN-RISIKO.md)
