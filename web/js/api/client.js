/**
 * Thin HTTP client for MyStockApp Web UI.
 * STRICT BOUNDARY: Calls ONLY /api/read/* (GET) and /api/watchlists/* (Watchlist CRUD).
 */

async function requestJson(url, options = {}) {
  const res = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const errBody = await res.json();
      detail = errBody.detail || errBody.message || detail;
    } catch {
      // Ignore non-JSON error bodies
    }
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

function qs(params) {
  const sp = new URLSearchParams();
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") {
      sp.set(k, String(v));
    }
  });
  const str = sp.toString();
  return str ? `?${str}` : "";
}

export const readApi = {
  health: () => requestJson("/api/read/health"),
  universe: () => requestJson("/api/read/universe"),
  quotes: (symbols) => {
    const list = Array.isArray(symbols) ? symbols.join(",") : symbols;
    return requestJson(`/api/read/quotes${qs({ symbols: list })}`);
  },
  candles: (symbol, period = "1y") =>
    requestJson(`/api/read/candles/${encodeURIComponent(symbol)}${qs({ period })}`),
  issuer: (symbol) =>
    requestJson(`/api/read/issuer/${encodeURIComponent(symbol)}`),
  issuerExtended: (symbol) =>
    requestJson(`/api/read/issuer/${encodeURIComponent(symbol)}/extended`),
  macro: () => requestJson("/api/read/macro"),
  theses: (params = {}) =>
    requestJson(`/api/read/theses${qs(params)}`),
  thesis: (thesisId) =>
    requestJson(`/api/read/theses/${encodeURIComponent(thesisId)}`),
  watchlists: () => requestJson("/api/read/watchlists"),
  screenerLatest: () => requestJson("/api/read/screener/latest"),
  screenerRuns: () => requestJson("/api/read/screener/runs"),
  researchReports: () => requestJson("/api/read/research/reports"),
  researchReport: (reportId) =>
    requestJson(`/api/read/research/reports/${encodeURIComponent(reportId)}`),
  artifactUrl: (relPath) =>
    `/api/read/artifacts/${String(relPath || "").replace(/^\/+/, "")}`,
  backtests: () => requestJson("/api/read/backtests"),
  backtest: (runId) =>
    requestJson(`/api/read/backtests/${encodeURIComponent(runId)}`),
  paperDca: () => requestJson("/api/read/paper-dca"),
  realPortfolio: () => requestJson("/api/read/real-portfolio"),
  mlRuns: () => requestJson("/api/read/ml/runs"),
  registryRuns: () => requestJson("/api/read/registry/runs"),
};

export const watchlistApi = {
  list: () => requestJson("/api/watchlists"),
  create: (name, description = "", symbols = []) =>
    requestJson("/api/watchlists", {
      method: "POST",
      body: JSON.stringify({ name, description, symbols }),
    }),
  rename: (watchlistId, name, description) =>
    requestJson(`/api/watchlists/${encodeURIComponent(watchlistId)}`, {
      method: "PATCH",
      body: JSON.stringify({ name, description }),
    }),
  remove: (watchlistId) =>
    requestJson(`/api/watchlists/${encodeURIComponent(watchlistId)}`, {
      method: "DELETE",
    }),
  addItem: (watchlistId, symbol) =>
    requestJson(`/api/watchlists/${encodeURIComponent(watchlistId)}/items`, {
      method: "POST",
      body: JSON.stringify({ symbol: String(symbol || "").trim().toUpperCase() }),
    }),
  reorderItems: (watchlistId, symbols) =>
    requestJson(`/api/watchlists/${encodeURIComponent(watchlistId)}/items/order`, {
      method: "PUT",
      body: JSON.stringify({
        symbols: Array.isArray(symbols) ? symbols.map((s) => String(s || "").trim().toUpperCase()) : [],
      }),
    }),
  removeItem: (watchlistId, ticker) =>
    requestJson(
      `/api/watchlists/${encodeURIComponent(watchlistId)}/items/${encodeURIComponent(
        String(ticker || "").trim().toUpperCase()
      )}`,
      { method: "DELETE" }
    ),
};
