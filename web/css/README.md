# `web/css/` — Vanilla CSS Stylesheets (iPadOS 26 + Puppertino 2.0.0 Liquid Glass)

## Purpose

Contains plain CSS stylesheets, responsive layout grids, typography, and 3-layer visual tokens for all pages in `web/pages/` `[P0]`, layered on top of the self-hosted Puppertino 2.0.0 mobile bundle (`web/vendor/puppertino/puppertino-mobile.min.css`).

- **Unified Puppertino Liquid Glass:** Uses Puppertino 2.0.0 static Liquid Glass materials and components (`.p-glass-md`, `.p-glass-sm`, `.p-button-glass`, `.p-button-glass-prominent`, `--p-glass-edge`) across sidebar, mobile menu pill, cards, KPI tiles, buttons, modals, drawers, and floating toasts, without WebGL `glass.js`/`snapDOM`.
- **Harmonized Neutral Dark Mode:** Dark theme unifies canvas (`#000000`) and neutral charcoal surfaces (`#1c1c1e` for sidebar & cards, `#2c2c2e` for subtle/inputs) synced with `[data-p-theme="darkmode"]`.
- **Zero Colour Gradients:** Custom surfaces, charts, and indicators remain solid/flat without decorative colour gradients.
- **Data-First Investor UX:** Preserves left-sidebar navigation, tabular numeric alignment (`tabular-nums`), clear visual isolation between Paper DCA (`$100/month`) and Real Portfolio Tracker, and `prefers-reduced-motion` / `prefers-reduced-transparency` / `prefers-contrast` fallbacks.

## What Must NOT Go Here

- CSS-in-JS, Tailwind/PostCSS build pipelines, or SCSS/Sass compilers requiring Node/npm.
- Application logic or inline API credentials.

## Source Documents

- [01-VISI-DAN-RUANG-LINGKUP.md](../../docs/01-VISI-DAN-RUANG-LINGKUP.md)
- [02-ARSITEKTUR-MyStockApp.md](../../docs/02-ARSITEKTUR-MyStockApp.md)
