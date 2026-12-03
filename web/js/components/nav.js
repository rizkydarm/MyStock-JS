/**
 * Shared iPadOS 26 floating left-sidebar navigation + floating mobile menu pill
 * + synced light/dark theme toggle (tokens.css + Puppertino 2.0.0 mobile bundle).
 * Pure vanilla JS with crisp inline outline SVG icons (zero emojis, zero gradients).
 */

import { readApi } from "../api/client.js";
import { initFluidShell } from "./fluid.js";

const THEME_STORAGE_KEY = "mystock_theme";
const SIDEBAR_STORAGE_KEY = "mystock_sidebar";

const ICONS = {
  dashboard:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="3" width="7" height="9" rx="1.5"/><rect x="14" y="3" width="7" height="5" rx="1.5"/><rect x="14" y="12" width="7" height="9" rx="1.5"/><rect x="3" y="16" width="7" height="5" rx="1.5"/></svg>',
  watchlists:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><line x1="8" y1="6" x2="21" y2="6"/><line x1="8" y1="12" x2="21" y2="12"/><line x1="8" y1="18" x2="21" y2="18"/><circle cx="4" cy="6" r="1"/><circle cx="4" cy="12" r="1"/><circle cx="4" cy="18" r="1"/></svg>',
  issuer:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/></svg>',
  screener:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/></svg>',
  research:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><polyline points="14 2 14 8 20 8"/><line x1="16" y1="13" x2="8" y2="13"/><line x1="16" y1="17" x2="8" y2="17"/></svg>',
  theses:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 11l3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/></svg>',
  backtests:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><line x1="18" y1="20" x2="18" y2="10"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="6" y1="20" x2="6" y2="14"/></svg>',
  paper:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M14.5 9a2.5 2.5 0 0 0-5 0c0 2 5 1.5 5 4a2.5 2.5 0 0 1-5 0"/><line x1="12" y1="6" x2="12" y2="18"/></svg>',
  real:
    '<svg class="nav-icon" viewBox="0 0 24 24" aria-hidden="true"><rect x="2" y="7" width="20" height="14" rx="2"/><path d="M16 7V5a2 2 0 0 0-2-2h-4a2 2 0 0 0-2 2v2"/></svg>',
  sun:
    '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true"><circle cx="12" cy="12" r="4"/><line x1="12" y1="2" x2="12" y2="4"/><line x1="12" y1="20" x2="12" y2="22"/><line x1="4.93" y1="4.93" x2="6.34" y2="6.34"/><line x1="17.66" y1="17.66" x2="19.07" y2="19.07"/><line x1="2" y1="12" x2="4" y2="12"/><line x1="20" y1="12" x2="22" y2="12"/><line x1="4.93" y1="19.07" x2="6.34" y2="17.66"/><line x1="17.66" y1="6.34" x2="19.07" y2="4.93"/></svg>',
  moon:
    '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z"/></svg>',
  collapse:
    '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true"><rect x="3" y="3" width="18" height="18" rx="3"/><line x1="9" y1="3" x2="9" y2="21"/></svg>',
  menu:
    '<svg class="nav-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" aria-hidden="true"><line x1="3" y1="6" x2="21" y2="6"/><line x1="3" y1="12" x2="21" y2="12"/><line x1="3" y1="18" x2="21" y2="18"/></svg>',
};

const NAV_GROUPS = [
  {
    label: "Markets",
    items: [
      { id: "dashboard", label: "Dashboard", href: "/web/pages/dashboard.html", icon: ICONS.dashboard },
      { id: "watchlists", label: "Watchlists", href: "/web/pages/watchlists.html", icon: ICONS.watchlists },
      { id: "issuer", label: "Issuer / ETF", href: "/web/pages/issuer.html", icon: ICONS.issuer },
      { id: "screener", label: "Screener", href: "/web/pages/screener.html", icon: ICONS.screener },
    ],
  },
  {
    label: "Analysis",
    items: [
      { id: "research", label: "AI Research", href: "/web/pages/research.html", icon: ICONS.research },
      { id: "theses", label: "Theses", href: "/web/pages/theses.html", icon: ICONS.theses },
      { id: "backtests", label: "Backtests & ML", href: "/web/pages/backtests.html", icon: ICONS.backtests },
    ],
  },
  {
    label: "Portfolios",
    items: [
      {
        id: "paper-dca",
        label: "Paper DCA",
        href: "/web/pages/paper-dca.html",
        icon: ICONS.paper,
        cls: "nav-paper",
        tag: "$100/mo",
        dot: "nav-dot-paper",
      },
      {
        id: "real-portfolio",
        label: "Real Portfolio",
        href: "/web/pages/real-portfolio.html",
        icon: ICONS.real,
        cls: "nav-real",
        dot: "nav-dot-real",
      },
    ],
  },
];

function getCurrentTheme() {
  return document.documentElement.dataset.theme === "dark" ? "dark" : "light";
}

function syncThemeAttributes(theme) {
  const isDark = theme === "dark";
  document.documentElement.classList.toggle("p-dark-mode", isDark);
  if (isDark) {
    document.documentElement.dataset.theme = "dark";
    document.documentElement.dataset.pTheme = "darkmode";
  } else {
    delete document.documentElement.dataset.theme;
    delete document.documentElement.dataset.pTheme;
  }
}

function applyTheme(theme) {
  syncThemeAttributes(theme);
  try {
    localStorage.setItem(THEME_STORAGE_KEY, theme);
  } catch {
    // Ignore storage restrictions
  }
  window.dispatchEvent(new CustomEvent("mystock:themechange", { detail: { theme } }));
}

function updateThemeButton(btn) {
  if (!btn) return;
  const isDark = getCurrentTheme() === "dark";
  btn.innerHTML = `${isDark ? ICONS.sun : ICONS.moon}<span class="utility-label">${isDark ? "Light" : "Dark"}</span>`;
  btn.setAttribute("aria-label", isDark ? "Switch to Light theme" : "Switch to Dark theme");
  btn.title = isDark ? "Switch to Light theme" : "Switch to Dark theme";
}

async function loadNavHealth() {
  const pill = document.getElementById("health-pill");
  if (!pill) return;
  try {
    const health = await readApi.health();
    const statusText = health?.status === "ok" ? "OK" : (health?.status || "OK");
    pill.textContent = `API: ${statusText}`;
    pill.className = "badge badge-pos";
  } catch {
    pill.textContent = "API: Offline";
    pill.className = "badge badge-neg";
  }
}

export function renderNav(activeId, targetId = "app-nav") {
  const el = document.getElementById(targetId);
  if (!el) return;

  // Sync saved theme (both MyStockApp tokens & Puppertino dark materials) and sidebar state
  try {
    const savedTheme = localStorage.getItem(THEME_STORAGE_KEY);
    syncThemeAttributes(savedTheme === "dark" ? "dark" : "light");
    if (localStorage.getItem(SIDEBAR_STORAGE_KEY) === "collapsed") {
      document.body.classList.add("sidebar-collapsed");
    }
  } catch {
    // Ignore storage restrictions
  }

  const groupsHtml = NAV_GROUPS.map((group) => {
    const linksHtml = group.items
      .map((item) => {
        const isActive = item.id === activeId;
        const activeCls = isActive ? "active" : "";
        const extraCls = item.cls || "";
        const ariaCurr = isActive ? ' aria-current="page"' : "";
        const tagHtml = item.tag
          ? `<span class="nav-tag">${item.tag}</span>`
          : item.dot
            ? `<span class="nav-dot ${item.dot}" aria-hidden="true"></span>`
            : "";

        return `
          <a class="nav-link ${extraCls} ${activeCls}" href="${item.href}" title="${item.label}"${ariaCurr}>
            ${item.icon}
            <span class="nav-label">${item.label}</span>
            ${tagHtml}
          </a>
        `;
      })
      .join("");

    return `
      <div class="nav-group">
        <div class="nav-group-label">${group.label}</div>
        ${linksHtml}
      </div>
    `;
  }).join("");

  // Floating iPadOS 26 Sidebar uses Puppertino Liquid Glass
  el.innerHTML = `
    <div class="sidebar-backdrop" id="sidebar-backdrop"></div>
    <aside class="sidebar p-glass-md" id="app-sidebar" aria-label="Primary Sidebar">
      <a class="sidebar-brand" href="/web/pages/dashboard.html" title="MyStockApp">
        <span class="brand-mark">MS</span>
        <span class="brand-text">
          <span class="brand-name">MyStockApp</span>
        </span>
      </a>

      <nav class="sidebar-nav" aria-label="Primary Navigation">
        ${groupsHtml}
      </nav>

      <div class="sidebar-footer">
        <div class="sidebar-status-row">
          <span id="health-pill" class="badge badge-neutral">API: Checking...</span>
        </div>
        <div class="sidebar-utility-row">
          <button type="button" id="btn-theme-toggle" class="utility-btn utility-btn-grow p-button p-button-glass"></button>
          <button type="button" id="btn-sidebar-collapse" class="utility-btn p-button p-button-glass p-button-icon-only" title="Collapse / expand sidebar" aria-label="Toggle sidebar width">
            ${ICONS.collapse}
          </button>
        </div>
      </div>
    </aside>
  `;

  // Compact/Mobile Floating Liquid Glass Sidebar Toggle Pill
  const appMain = document.querySelector(".app-main");
  if (appMain && !document.getElementById("btn-mobile-menu")) {
    const fab = document.createElement("button");
    fab.type = "button";
    fab.id = "btn-mobile-menu";
    fab.className = "mobile-menu-fab p-glass-sm";
    fab.setAttribute("aria-label", "Open navigation menu");
    fab.setAttribute("aria-expanded", "false");
    fab.innerHTML = ICONS.menu;
    appMain.prepend(fab);
  }

  const themeBtn = document.getElementById("btn-theme-toggle");
  updateThemeButton(themeBtn);

  const handleThemeToggle = () => {
    const next = getCurrentTheme() === "dark" ? "light" : "dark";
    applyTheme(next);
    updateThemeButton(themeBtn);
  };

  if (themeBtn) themeBtn.addEventListener("click", handleThemeToggle);

  const collapseBtn = document.getElementById("btn-sidebar-collapse");
  if (collapseBtn) {
    collapseBtn.addEventListener("click", () => {
      const collapsed = document.body.classList.toggle("sidebar-collapsed");
      try {
        localStorage.setItem(SIDEBAR_STORAGE_KEY, collapsed ? "collapsed" : "expanded");
      } catch {
        // Ignore storage errors
      }
      setTimeout(() => {
        window.dispatchEvent(new CustomEvent("mystock:layoutchange"));
      }, 260);
    });
  }

  const mobileMenuBtn = document.getElementById("btn-mobile-menu");
  const backdrop = document.getElementById("sidebar-backdrop");
  const syncMobileAria = () => {
    if (!mobileMenuBtn) return;
    const isOpen = document.body.classList.contains("sidebar-mobile-open");
    mobileMenuBtn.setAttribute("aria-expanded", String(isOpen));
  };
  const closeMobile = () => {
    document.body.classList.remove("sidebar-mobile-open");
    syncMobileAria();
  };

  if (mobileMenuBtn) {
    mobileMenuBtn.addEventListener("click", () => {
      document.body.classList.toggle("sidebar-mobile-open");
      syncMobileAria();
    });
  }
  if (backdrop) {
    backdrop.addEventListener("click", closeMobile);
  }
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.body.classList.contains("sidebar-mobile-open")) {
      closeMobile();
    }
  });
  el.querySelectorAll(".nav-link").forEach((link) => {
    link.addEventListener("click", closeMobile);
  });

  // Update shared API status pill in sidebar footer
  loadNavHealth();

  // Activate iPadOS 26 fluid gestures, spring segmented controls, and sheet physics
  initFluidShell();
}
