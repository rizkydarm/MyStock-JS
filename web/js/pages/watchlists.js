import { readApi, watchlistApi } from "../api/client.js";
import { renderNav } from "../components/nav.js";
import { escapeHtml, fmtUsd, fmtPct, fmtCompactUsd, pnlClass, showToast } from "../components/utils.js";

renderNav("watchlists");

const GRIP_SVG =
  '<svg width="14" height="14" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">' +
  '<circle cx="5.5" cy="3.5" r="1.2"/><circle cx="10.5" cy="3.5" r="1.2"/>' +
  '<circle cx="5.5" cy="8" r="1.2"/><circle cx="10.5" cy="8" r="1.2"/>' +
  '<circle cx="5.5" cy="12.5" r="1.2"/><circle cx="10.5" cy="12.5" r="1.2"/>' +
  "</svg>";

const TRASH_SVG =
  '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
  '<polyline points="3 6 5 6 21 6"/>' +
  '<path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/>' +
  '<path d="M10 11v6"/><path d="M14 11v6"/>' +
  '<path d="M9 6V4a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2"/>' +
  "</svg>";

let state = {
  watchlists: [],
  activeId: null,
  modalMode: "create", // "create" | "rename"
};

const sidebarList = document.getElementById("wl-sidebar-list");
const countBadge = document.getElementById("wl-count-badge");
const activeTitle = document.getElementById("wl-active-title");
const activeDesc = document.getElementById("wl-active-desc");
const headerActions = document.getElementById("wl-header-actions");
const addTickerForm = document.getElementById("form-add-ticker");
const addTickerInput = document.getElementById("input-add-ticker");
const quotesContainer = document.getElementById("wl-quotes-container");

const modal = document.getElementById("wl-modal");
const modalTitle = document.getElementById("wl-modal-title");
const modalForm = document.getElementById("wl-modal-form");
const modalName = document.getElementById("wl-modal-name");
const modalDesc = document.getElementById("wl-modal-desc");
const modalSymbolsWrap = document.getElementById("wl-modal-symbols-wrap");
const modalSymbols = document.getElementById("wl-modal-symbols");

function getActiveWatchlist() {
  return state.watchlists.find((w) => String(w.watchlist_id ?? w.id) === String(state.activeId)) || null;
}

function renderSidebar() {
  countBadge.textContent = String(state.watchlists.length);
  if (!state.watchlists.length) {
    sidebarList.innerHTML = `<div class="empty-state">No watchlists found. Click "+ New Watchlist".</div>`;
    return;
  }

  sidebarList.innerHTML = state.watchlists.map((w) => {
    const id = w.watchlist_id ?? w.id;
    const isActive = String(id) === String(state.activeId);
    const syms = w.symbols || w.items || [];
    return `
      <button type="button" class="wl-group-pill p-button p-button-glass ${isActive ? "active" : ""}" data-wl-id="${escapeHtml(id)}" aria-pressed="${isActive ? "true" : "false"}">
        <span>${escapeHtml(w.name)}</span>
        <span class="badge badge-neutral">${syms.length}</span>
      </button>
    `;
  }).join("");

  sidebarList.querySelectorAll("[data-wl-id]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.activeId = btn.dataset.wlId;
      renderSidebar();
      renderActiveWatchlist();
    });
  });
}

async function renderActiveWatchlist() {
  const wl = getActiveWatchlist();
  if (!wl) {
    activeTitle.textContent = "Select a Watchlist";
    activeDesc.textContent = "";
    headerActions.style.display = "none";
    addTickerForm.style.display = "none";
    quotesContainer.innerHTML = `<div class="empty-state">Select or create a watchlist to manage US tickers.</div>`;
    return;
  }

  activeTitle.textContent = wl.name;
  activeDesc.textContent = wl.description || "Personal US stocks & ETFs watchlist";
  headerActions.style.display = "flex";
  addTickerForm.style.display = "flex";

  const rawSymbols = wl.symbols || wl.items || [];
  const symbols = rawSymbols.map((s) => (typeof s === "string" ? s : s.symbol || s.ticker));

  if (!symbols.length) {
    quotesContainer.innerHTML = `<div class="empty-state">This watchlist is empty. Add a US ticker (e.g., AAPL, MSFT, SPY) above.</div>`;
    return;
  }

  quotesContainer.innerHTML = `<div class="empty-state">Fetching quotes for ${symbols.length} symbols...</div>`;

  let quoteMap = {};
  try {
    const qRes = await readApi.quotes(symbols);
    const qArr = qRes?.quotes || qRes?.items || (Array.isArray(qRes) ? qRes : []);
    qArr.forEach((q) => {
      quoteMap[String(q.symbol || q.ticker).toUpperCase()] = q;
    });
  } catch (err) {
    showToast(`Quote lookup warning: ${err.message}`, "err");
  }

  const rows = symbols.map((sym) => {
    const q = quoteMap[sym.toUpperCase()] || {};
    const px = q.price ?? q.last_price ?? q.close;
    const chgDay = q.change_pct ?? q.day_change_pct;
    const chg7d = q.change_7d_pct;
    const chg1m = q.change_1m_pct;
    const vol = q.volume;
    const mcap = q.market_cap;
    return `
      <tr data-symbol="${escapeHtml(sym)}">
        <td class="drag-handle-col">
          <button
            type="button"
            class="drag-handle-btn"
            data-drag-handle
            aria-label="Drag or use Arrow Up/Down to reorder ${escapeHtml(sym)}"
            title="Drag or press Arrow Up/Down to reorder"
          >${GRIP_SVG}</button>
        </td>
        <td>
          <a class="mono" href="/web/pages/issuer.html?symbol=${encodeURIComponent(sym)}"><strong>${escapeHtml(sym)}</strong></a>
        </td>
        <td>${escapeHtml(q.name || "—")}</td>
        <td class="num">${fmtUsd(px)}</td>
        <td class="num ${pnlClass(chgDay)}">${chgDay != null ? fmtPct(chgDay, false) : "—"}</td>
        <td class="num ${pnlClass(chg7d)}">${chg7d != null ? fmtPct(chg7d, false) : "—"}</td>
        <td class="num ${pnlClass(chg1m)}">${chg1m != null ? fmtPct(chg1m, false) : "—"}</td>
        <td class="num">${vol != null ? Number(vol).toLocaleString() : "—"}</td>
        <td class="num">${fmtCompactUsd(mcap)}</td>
        <td class="num">
          <button
            type="button"
            class="btn btn-sm btn-danger p-button p-button-glass p-button-destructive p-button-icon-only p-button-touch-small"
            data-remove-ticker="${escapeHtml(sym)}"
            aria-label="Remove ${escapeHtml(sym)}"
            title="Remove ${escapeHtml(sym)}"
          >${TRASH_SVG}</button>
        </td>
      </tr>
    `;
  }).join("");

  quotesContainer.innerHTML = `
    <div class="table-wrap">
      <table class="data-table">
        <thead>
          <tr>
            <th class="drag-handle-col" aria-label="Reorder"></th>
            <th>Symbol</th>
            <th>Name</th>
            <th class="num">Last (USD)</th>
            <th class="num">1D %</th>
            <th class="num">7D %</th>
            <th class="num">1M %</th>
            <th class="num">Volume</th>
            <th class="num">Mkt Cap</th>
            <th class="num">Action</th>
          </tr>
        </thead>
        <tbody>${rows}</tbody>
      </table>
    </div>
  `;

  quotesContainer.querySelectorAll("[data-remove-ticker]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const ticker = btn.dataset.removeTicker;
      try {
        await watchlistApi.removeItem(wl.watchlist_id ?? wl.id, ticker);
        showToast(`Removed ${ticker} from ${wl.name}`);
        await loadWatchlists();
      } catch (err) {
        showToast(err.message, "err");
      }
    });
  });

  bindRowReordering(wl);
}

function getRowSymbols(tbody) {
  return Array.from(tbody.querySelectorAll("tr[data-symbol]")).map((tr) => tr.dataset.symbol);
}

async function persistWatchlistOrder(wl, tbody, previousOrder) {
  const nextOrder = getRowSymbols(tbody);
  if (nextOrder.join(",") === previousOrder.join(",")) return;

  const wlId = wl.watchlist_id ?? wl.id;
  wl.symbols = nextOrder;
  if (Array.isArray(wl.items)) {
    const bySym = new Map(wl.items.map((item) => [String(item.symbol || item.ticker).toUpperCase(), item]));
    wl.items = nextOrder.map((sym, idx) => ({ ...(bySym.get(sym.toUpperCase()) || { symbol: sym }), sort_order: idx }));
  }

  try {
    let updated = null;
    if (typeof watchlistApi.reorderItems === "function") {
      updated = await watchlistApi.reorderItems(wlId, nextOrder);
    } else {
      const resp = await fetch(`/api/watchlists/${encodeURIComponent(wlId)}/items/order`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ symbols: nextOrder }),
      });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      updated = await resp.json();
    }
    if (updated?.symbols) {
      wl.symbols = updated.symbols;
      wl.items = updated.items || wl.items;
    }
    showToast(`Updated order for ${wl.name}`);
  } catch (err) {
    showToast(`Reorder failed: ${err.message}`, "err");
    wl.symbols = previousOrder;
    await loadWatchlists();
  }
}

function bindRowReordering(wl) {
  const tbody = quotesContainer.querySelector(".data-table tbody");
  if (!tbody) return;

  const clearIndicators = () => {
    tbody.querySelectorAll("tr").forEach((tr) => {
      tr.classList.remove("is-dragging", "drag-over-before", "drag-over-after");
    });
  };

  tbody.querySelectorAll("[data-drag-handle]").forEach((handle) => {
    handle.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      const sourceRow = handle.closest("tr[data-symbol]");
      if (!sourceRow) return;

      e.preventDefault();
      const previousOrder = getRowSymbols(tbody);
      let targetRow = null;
      let insertBefore = true;

      sourceRow.classList.add("is-dragging");
      try {
        handle.setPointerCapture(e.pointerId);
      } catch {
        // Ignore capture failure on unsupported browsers
      }

      const updateDropTarget = (clientY) => {
        tbody.querySelectorAll("tr").forEach((tr) => {
          tr.classList.remove("drag-over-before", "drag-over-after");
        });
        targetRow = null;

        const rows = Array.from(tbody.querySelectorAll("tr[data-symbol]"));
        if (!rows.length) return;

        const firstRect = rows[0].getBoundingClientRect();
        if (clientY < firstRect.top) {
          if (rows[0] !== sourceRow) {
            targetRow = rows[0];
            insertBefore = true;
            rows[0].classList.add("drag-over-before");
          }
          return;
        }

        const lastRow = rows[rows.length - 1];
        const lastRect = lastRow.getBoundingClientRect();
        if (clientY > lastRect.bottom) {
          if (lastRow !== sourceRow) {
            targetRow = lastRow;
            insertBefore = false;
            lastRow.classList.add("drag-over-after");
          }
          return;
        }

        for (const candidate of rows) {
          const rect = candidate.getBoundingClientRect();
          if (clientY >= rect.top && clientY <= rect.bottom) {
            if (candidate === sourceRow) return;
            targetRow = candidate;
            insertBefore = clientY < rect.top + rect.height / 2;
            candidate.classList.add(insertBefore ? "drag-over-before" : "drag-over-after");
            return;
          }
        }
      };

      const cleanup = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
        window.removeEventListener("pointercancel", onCancel);
        clearIndicators();
      };

      const onMove = (ev) => {
        updateDropTarget(ev.clientY);
      };

      const onUp = () => {
        const chosenTarget = targetRow;
        const beforeFlag = insertBefore;
        cleanup();
        if (chosenTarget && chosenTarget !== sourceRow) {
          if (beforeFlag) {
            tbody.insertBefore(sourceRow, chosenTarget);
          } else {
            tbody.insertBefore(sourceRow, chosenTarget.nextElementSibling);
          }
          persistWatchlistOrder(wl, tbody, previousOrder);
        }
      };

      const onCancel = () => {
        cleanup();
      };

      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
      window.addEventListener("pointercancel", onCancel);
    });

    handle.addEventListener("keydown", async (e) => {
      if (e.key !== "ArrowUp" && e.key !== "ArrowDown") return;
      const row = handle.closest("tr[data-symbol]");
      if (!row) return;
      e.preventDefault();

      const previousOrder = getRowSymbols(tbody);
      if (e.key === "ArrowUp" && row.previousElementSibling) {
        tbody.insertBefore(row, row.previousElementSibling);
      } else if (e.key === "ArrowDown" && row.nextElementSibling) {
        tbody.insertBefore(row.nextElementSibling, row);
      } else {
        return;
      }

      handle.focus();
      await persistWatchlistOrder(wl, tbody, previousOrder);
    });
  });
}

async function loadWatchlists() {
  try {
    const res = await watchlistApi.list();
    state.watchlists = res?.watchlists || res?.items || (Array.isArray(res) ? res : []);
    if (!state.activeId || !getActiveWatchlist()) {
      const first = state.watchlists[0];
      state.activeId = first ? (first.watchlist_id ?? first.id) : null;
    }
    renderSidebar();
    await renderActiveWatchlist();
  } catch (err) {
    sidebarList.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

function openModal(mode) {
  state.modalMode = mode;
  const wl = getActiveWatchlist();
  if (mode === "create") {
    modalTitle.textContent = "Create Watchlist";
    modalName.value = "";
    modalDesc.value = "";
    modalSymbols.value = "";
    modalSymbolsWrap.style.display = "block";
  } else if (wl) {
    modalTitle.textContent = `Rename "${wl.name}"`;
    modalName.value = wl.name || "";
    modalDesc.value = wl.description || "";
    modalSymbolsWrap.style.display = "none";
  }
  modal.classList.add("open");
}

function closeModal() {
  modal.classList.remove("open");
}

document.getElementById("btn-open-create-wl").addEventListener("click", () => openModal("create"));
document.getElementById("btn-rename-wl").addEventListener("click", () => openModal("rename"));
document.getElementById("wl-modal-close").addEventListener("click", closeModal);
document.getElementById("wl-modal-cancel").addEventListener("click", closeModal);

document.getElementById("btn-delete-wl").addEventListener("click", async () => {
  const wl = getActiveWatchlist();
  if (!wl) return;
  if (!window.confirm(`Delete watchlist "${wl.name}"?`)) return;
  try {
    await watchlistApi.remove(wl.watchlist_id ?? wl.id);
    showToast(`Deleted watchlist "${wl.name}"`);
    state.activeId = null;
    await loadWatchlists();
  } catch (err) {
    showToast(err.message, "err");
  }
});

modalForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const name = modalName.value.trim();
  const desc = modalDesc.value.trim();
  if (!name) return;

  try {
    if (state.modalMode === "create") {
      const syms = modalSymbols.value
        .split(",")
        .map((s) => s.trim().toUpperCase())
        .filter(Boolean);
      const created = await watchlistApi.create(name, desc, syms);
      state.activeId = created?.watchlist_id ?? created?.id ?? state.activeId;
      showToast(`Created watchlist "${name}"`);
    } else {
      const wl = getActiveWatchlist();
      await watchlistApi.rename(wl.watchlist_id ?? wl.id, name, desc);
      showToast(`Updated watchlist "${name}"`);
    }
    closeModal();
    await loadWatchlists();
  } catch (err) {
    showToast(err.message, "err");
  }
});

addTickerForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const wl = getActiveWatchlist();
  const seen = new Set();
  const tickers = addTickerInput.value
    .split(/[\s,]+/)
    .map((s) => s.trim().toUpperCase())
    .filter((s) => {
      if (!s || seen.has(s)) return false;
      seen.add(s);
      return true;
    });
  if (!wl || !tickers.length) return;

  const submitBtn = addTickerForm.querySelector('button[type="submit"]');
  if (submitBtn) submitBtn.disabled = true;

  const wlId = wl.watchlist_id ?? wl.id;
  const added = [];
  const failed = [];
  for (const sym of tickers) {
    try {
      await watchlistApi.addItem(wlId, sym);
      added.push(sym);
    } catch (err) {
      failed.push({ sym, message: err.message });
    }
  }

  if (submitBtn) submitBtn.disabled = false;

  if (failed.length === 0) {
    addTickerInput.value = "";
    const summary = added.length === 1 ? added[0] : `${added.length} tickers (${added.join(", ")})`;
    showToast(`Added ${summary} to ${wl.name}`);
  } else if (added.length > 0) {
    addTickerInput.value = failed.map((f) => f.sym).join(", ");
    const failSummary = failed.map((f) => `${f.sym} (${f.message})`).join("; ");
    showToast(`Added ${added.join(", ")} · Failed: ${failSummary}`, "err");
  } else {
    const failSummary = failed.map((f) => `${f.sym}: ${f.message}`).join("; ");
    showToast(`Failed to add ${failSummary}`, "err");
  }

  if (added.length > 0) {
    await loadWatchlists();
  }
});

loadWatchlists();
