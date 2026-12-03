/**
 * Chart bindings bridging API response objects to window.MyStockCharts (web/vendor/charts.js).
 */

function chartsLib() {
  if (!window.MyStockCharts) {
    throw new Error("MyStockCharts vendor script failed to load.");
  }
  return window.MyStockCharts;
}

export function renderPriceLine(containerEl, bars, indicators = {}, options = {}) {
  if (!containerEl) return;
  chartsLib().renderPriceLineChart(containerEl, bars || [], indicators || {}, options);
}

export function renderPriceCandles(containerEl, bars, indicators = {}, options = {}) {
  if (!containerEl) return;
  chartsLib().renderCandlestickChart(containerEl, bars || [], indicators || {}, options);
}

export function renderRsiChart(containerEl, dates, rsiSeries) {
  if (!containerEl) return;
  chartsLib().renderLineChart(
    containerEl,
    dates || [],
    [{ name: "RSI (14)", data: rsiSeries || [], color: "purple" }],
    { height: 180, minY: 0, maxY: 100, refLines: [30, 70], decimals: 1, emptyMessage: "No RSI data" }
  );
}

export function renderMacdChart(containerEl, dates, macd, signal) {
  if (!containerEl) return;
  chartsLib().renderLineChart(
    containerEl,
    dates || [],
    [
      { name: "MACD", data: macd || [], color: "primary" },
      { name: "Signal", data: signal || [], color: "warning", dash: [4, 3] },
    ],
    { height: 180, decimals: 2, emptyMessage: "No MACD data" }
  );
}

export function renderEquityVsBenchmarks(containerEl, dates, seriesList) {
  if (!containerEl) return;
  chartsLib().renderLineChart(containerEl, dates || [], seriesList || [], {
    height: 290,
    prefix: "$",
    decimals: 0,
    emptyMessage: "No equity curve available",
  });
}

export function renderDrawdownChart(containerEl, dates, drawdownPctSeries) {
  if (!containerEl) return;
  chartsLib().renderLineChart(
    containerEl,
    dates || [],
    [{ name: "Drawdown (%)", data: drawdownPctSeries || [], color: "negative" }],
    { height: 190, maxY: 0, decimals: 2, emptyMessage: "No drawdown series" }
  );
}

export function renderAllocationChart(containerEl, items, emptyMessage = "No allocation data") {
  if (!containerEl) return;
  chartsLib().renderAllocationBarChart(containerEl, items || [], { emptyMessage });
}
