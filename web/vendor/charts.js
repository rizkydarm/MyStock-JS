/**
 * MyStockCharts — Pure Vanilla JS / HTML5 Canvas Financial Charting Library.
 * Zero npm, zero external CDN dependencies (100% offline-capable).
 * Reads live CSS semantic tokens (--chart-*) for Light and Dark themes.
 */
(function (global) {
  "use strict";

  const mountedCharts = new Map();

  function cssVar(styles, name, fallback) {
    const val = styles.getPropertyValue(name);
    return val && val.trim() ? val.trim() : fallback;
  }

  function getPalette() {
    const styles = getComputedStyle(document.documentElement);
    const s1 = cssVar(styles, "--chart-s1", "#1d4ed8");
    const s2 = cssVar(styles, "--chart-s2", "#15803d");
    const s3 = cssVar(styles, "--chart-s3", "#b45309");
    const s4 = cssVar(styles, "--chart-s4", "#7c3aed");
    const s5 = cssVar(styles, "--chart-s5", "#0e7490");
    const s6 = cssVar(styles, "--chart-s6", "#b91c1c");

    return {
      bg: cssVar(styles, "--chart-bg", "#ffffff"),
      grid: cssVar(styles, "--chart-grid", "#e5e9f0"),
      axisText: cssVar(styles, "--chart-axis", "#64748b"),
      legendText: cssVar(styles, "--chart-legend", "#334155"),
      crosshair: cssVar(styles, "--chart-crosshair", "#94a3b8"),
      tooltipBg: cssVar(styles, "--chart-tooltip-bg", "#111317"),
      tooltipText: cssVar(styles, "--chart-tooltip-text", "#f8fafc"),
      tooltipBorder: cssVar(styles, "--chart-tooltip-border", "#334155"),
      up: cssVar(styles, "--chart-up", "#15803d"),
      down: cssVar(styles, "--chart-down", "#b91c1c"),
      volUp: cssVar(styles, "--chart-vol-up", "rgba(21, 128, 61, 0.28)"),
      volDown: cssVar(styles, "--chart-vol-down", "rgba(185, 28, 28, 0.28)"),
      sma20: cssVar(styles, "--chart-sma20", "#1d4ed8"),
      sma50: cssVar(styles, "--chart-sma50", "#b45309"),
      sma200: cssVar(styles, "--chart-sma200", "#7c3aed"),
      bb: cssVar(styles, "--chart-bb", "#94a3b8"),
      bbFill: cssVar(styles, "--chart-bb-fill", "rgba(29, 78, 216, 0.06)"),
      barTrack: cssVar(styles, "--chart-bar-track", "#eceff3"),
      refLine: cssVar(styles, "--chart-ref-line", "#d97706"),
      series: [s1, s2, s3, s4, s5, s6],
      semantic: {
        primary: s1,
        positive: s2,
        warning: s3,
        purple: s4,
        cyan: s5,
        negative: s6,
      },
    };
  }

  function resolveSeriesColor(colorSpec, idx, palette) {
    if (!colorSpec) return palette.series[idx % palette.series.length];
    if (palette.semantic[colorSpec]) return palette.semantic[colorSpec];
    return colorSpec;
  }

  function setupCanvas(container, heightPx, palette) {
    container.innerHTML = "";
    const width = Math.max(container.clientWidth || 640, 300);
    const height = heightPx || 340;
    const dpr = Math.min(global.devicePixelRatio || 1, 2);

    const canvas = document.createElement("canvas");
    canvas.style.width = "100%";
    canvas.style.height = height + "px";
    canvas.style.display = "block";
    canvas.width = Math.floor(width * dpr);
    canvas.height = Math.floor(height * dpr);
    container.appendChild(canvas);

    const tooltip = document.createElement("div");
    tooltip.style.cssText =
      "position:absolute;top:8px;left:12px;pointer-events:none;font-family:ui-monospace,monospace;" +
      "font-size:11px;padding:4px 8px;border-radius:4px;display:none;z-index:5;" +
      `color:${palette.tooltipText};background:${palette.tooltipBg};border:1px solid ${palette.tooltipBorder};`;
    container.appendChild(tooltip);

    const ctx = canvas.getContext("2d");
    ctx.scale(dpr, dpr);
    return { canvas, ctx, width, height, tooltip };
  }

  const MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function parseIsoDateParts(raw) {
    if (!raw) return null;
    const m = String(raw).trim().match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return null;
    const year = Number(m[1]);
    const monthIdx = Number(m[2]) - 1;
    const day = Number(m[3]);
    if (monthIdx < 0 || monthIdx > 11 || day < 1 || day > 31) return null;
    return { year, monthIdx, day, utcMs: Date.UTC(year, monthIdx, day) };
  }

  function formatTooltipDate(raw) {
    const p = parseIsoDateParts(raw);
    if (!p) return raw ? String(raw).slice(0, 10) : "-";
    return `${p.day} ${MONTHS_EN[p.monthIdx]} ${p.year}`;
  }

  function formatAxisDate(raw, spanDays) {
    const p = parseIsoDateParts(raw);
    if (!p) return raw ? String(raw).slice(0, 10) : "";
    if (spanDays <= 275) {
      return `${p.day} ${MONTHS_EN[p.monthIdx]}`;
    }
    return `${MONTHS_EN[p.monthIdx]} '${String(p.year).slice(-2)}`;
  }

  function computeSpanDays(dateList) {
    if (!Array.isArray(dateList) || dateList.length < 2) return 0;
    let firstMs = null;
    let lastMs = null;
    for (let i = 0; i < dateList.length; i++) {
      const p = parseIsoDateParts(dateList[i]);
      if (p) {
        firstMs = p.utcMs;
        break;
      }
    }
    for (let i = dateList.length - 1; i >= 0; i--) {
      const p = parseIsoDateParts(dateList[i]);
      if (p) {
        lastMs = p.utcMs;
        break;
      }
    }
    if (firstMs === null || lastMs === null) return 0;
    return Math.abs(lastMs - firstMs) / 86400000;
  }

  function drawXAxisTicks(ctx, dateList, xFor, pad, plotW, height, spanDays) {
    if (!Array.isArray(dateList) || dateList.length === 0) return;
    ctx.textAlign = "center";
    const maxTicks = Math.max(3, Math.min(6, Math.floor(plotW / 72)));
    const step = Math.max(1, Math.floor(dateList.length / maxTicks));
    let lastRightEdge = -Infinity;
    for (let i = 0; i < dateList.length; i += step) {
      const dt = formatAxisDate(dateList[i], spanDays);
      if (!dt) continue;
      const halfW = ctx.measureText(dt).width / 2;
      const x = Math.max(pad.left + halfW, Math.min(pad.left + plotW - halfW, xFor(i)));
      if (x - halfW < lastRightEdge + 8) continue;
      ctx.fillText(dt, x, height - 7);
      lastRightEdge = x + halfW;
    }
  }

  function fmtNum(v, decimals) {
    if (v === null || v === undefined || Number.isNaN(Number(v))) return "-";
    return Number(v).toFixed(decimals === undefined ? 2 : decimals);
  }

  function drawEmpty(ctx, width, height, message, palette) {
    ctx.fillStyle = palette.bg;
    ctx.fillRect(0, 0, width, height);
    ctx.fillStyle = palette.axisText;
    ctx.font = "12px -apple-system, sans-serif";
    ctx.textAlign = "center";
    ctx.fillText(message || "No data available", width / 2, height / 2);
  }

  function drawLineSeries(ctx, values, xFor, yFor, color, lineWidth, dash) {
    if (!values) return;
    ctx.save();
    ctx.strokeStyle = color;
    ctx.lineWidth = lineWidth || 1.5;
    if (Array.isArray(dash) && dash.length) {
      ctx.setLineDash(dash);
    }
    ctx.beginPath();
    let started = false;
    for (let i = 0; i < values.length; i++) {
      const v = values[i];
      if (v === null || v === undefined || Number.isNaN(Number(v))) {
        started = false;
        continue;
      }
      const x = xFor(i);
      const y = yFor(Number(v));
      if (!started) {
        ctx.moveTo(x, y);
        started = true;
      } else {
        ctx.lineTo(x, y);
      }
    }
    ctx.stroke();
    ctx.restore();
  }

  function renderPriceLineChart(container, bars, overlays, options) {
    mountedCharts.set(container, () => renderPriceLineChart(container, bars, overlays, options));
    const palette = getPalette();
    const opts = options || {};
    const heightPx = opts.height || 360;
    const { canvas, ctx, width, height, tooltip } = setupCanvas(container, heightPx, palette);

    if (!bars || bars.length === 0) {
      drawEmpty(ctx, width, height, "No OHLCV bars available for this symbol", palette);
      return;
    }

    const pad = { top: 24, right: 66, bottom: 26, left: 12 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    let minP = Infinity;
    let maxP = -Infinity;
    const closeSeries = new Array(bars.length);
    const barDates = new Array(bars.length);

    for (let i = 0; i < bars.length; i++) {
      const b = bars[i];
      const c = Number(b.close);
      closeSeries[i] = Number.isFinite(c) ? c : null;
      barDates[i] = b.date;
      if (Number.isFinite(c)) {
        if (c < minP) minP = c;
        if (c > maxP) maxP = c;
      }
    }

    let firstC = null;
    let lastC = null;
    for (let i = 0; i < closeSeries.length; i++) {
      if (closeSeries[i] !== null) {
        firstC = closeSeries[i];
        break;
      }
    }
    for (let i = closeSeries.length - 1; i >= 0; i--) {
      if (closeSeries[i] !== null) {
        lastC = closeSeries[i];
        break;
      }
    }
    const trendColor = (firstC != null && lastC != null && lastC < firstC) ? palette.down : palette.up;

    const ov = overlays || {};
    const checkOverlay = (arr) => {
      if (!arr) return;
      for (let i = 0; i < arr.length; i++) {
        const v = arr[i];
        if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
          const num = Number(v);
          if (num < minP) minP = num;
          if (num > maxP) maxP = num;
        }
      }
    };
    if (opts.showSma !== false) {
      checkOverlay(ov.sma_20);
      checkOverlay(ov.sma_50);
      checkOverlay(ov.sma_200);
    }
    if (opts.showBb) {
      checkOverlay(ov.bb_upper);
      checkOverlay(ov.bb_lower);
    }

    if (!Number.isFinite(minP) || !Number.isFinite(maxP)) {
      drawEmpty(ctx, width, height, "Insufficient price data", palette);
      return;
    }

    const pRange = Math.max(maxP - minP, 0.01);
    minP -= pRange * 0.06;
    maxP += pRange * 0.06;

    const spanDays = computeSpanDays(barDates);
    const xFor = (i) => pad.left + (bars.length <= 1 ? 0.5 : i / (bars.length - 1)) * plotW;
    const yFor = (p) => pad.top + ((maxP - p) / (maxP - minP)) * plotH;

    function drawFrame(hoverIdx) {
      ctx.fillStyle = palette.bg;
      ctx.fillRect(0, 0, width, height);

      ctx.strokeStyle = palette.grid;
      ctx.lineWidth = 1;
      ctx.fillStyle = palette.axisText;
      ctx.font = "11px ui-monospace, monospace";
      ctx.textAlign = "left";
      const ticks = 5;
      for (let t = 0; t <= ticks; t++) {
        const val = minP + ((maxP - minP) * t) / ticks;
        const y = Math.round(yFor(val)) + 0.5;
        ctx.beginPath();
        ctx.moveTo(pad.left, y);
        ctx.lineTo(pad.left + plotW, y);
        ctx.stroke();
        ctx.fillText("$" + fmtNum(val, 2), pad.left + plotW + 6, y + 4);
      }

      drawXAxisTicks(ctx, barDates, xFor, pad, plotW, height, spanDays);

      if (opts.showBb && ov.bb_upper && ov.bb_lower) {
        ctx.beginPath();
        let started = false;
        for (let i = 0; i < bars.length; i++) {
          const u = ov.bb_upper[i];
          if (u !== null && u !== undefined) {
            if (!started) {
              ctx.moveTo(xFor(i), yFor(u));
              started = true;
            } else {
              ctx.lineTo(xFor(i), yFor(u));
            }
          }
        }
        for (let i = bars.length - 1; i >= 0; i--) {
          const l = ov.bb_lower[i];
          if (l !== null && l !== undefined) {
            ctx.lineTo(xFor(i), yFor(l));
          }
        }
        ctx.closePath();
        ctx.fillStyle = palette.bbFill;
        ctx.fill();

        drawLineSeries(ctx, ov.bb_upper, xFor, yFor, palette.bb, 1);
        drawLineSeries(ctx, ov.bb_lower, xFor, yFor, palette.bb, 1);
      }

      if (opts.showSma !== false) {
        if (ov.sma_20) drawLineSeries(ctx, ov.sma_20, xFor, yFor, palette.sma20, 1.4);
        if (ov.sma_50) drawLineSeries(ctx, ov.sma_50, xFor, yFor, palette.sma50, 1.4);
        if (ov.sma_200) drawLineSeries(ctx, ov.sma_200, xFor, yFor, palette.sma200, 1.4);
      }

      drawLineSeries(ctx, closeSeries, xFor, yFor, trendColor, 2);

      if (hoverIdx >= 0 && hoverIdx < bars.length) {
        const hx = xFor(hoverIdx);
        ctx.save();
        ctx.strokeStyle = palette.crosshair;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(hx, pad.top);
        ctx.lineTo(hx, pad.top + plotH);
        ctx.stroke();
        ctx.restore();

        const hc = closeSeries[hoverIdx];
        if (hc !== null) {
          const hy = yFor(hc);
          ctx.save();
          ctx.fillStyle = trendColor;
          ctx.strokeStyle = palette.bg;
          ctx.lineWidth = 1.5;
          ctx.beginPath();
          ctx.arc(hx, hy, 3.5, 0, Math.PI * 2);
          ctx.fill();
          ctx.stroke();
          ctx.restore();
        }
      }
    }

    drawFrame(-1);

    canvas.addEventListener("mousemove", function (evt) {
      const rect = canvas.getBoundingClientRect();
      const mx = evt.clientX - rect.left;
      const ratio = Math.max(0, Math.min(1, (mx - pad.left) / plotW));
      const idx = bars.length <= 1 ? 0 : Math.round(ratio * (bars.length - 1));
      if (idx >= 0 && idx < bars.length) {
        drawFrame(idx);
        const b = bars[idx];
        tooltip.style.display = "block";
        tooltip.textContent = `${formatTooltipDate(b.date)} · $${fmtNum(b.close)}`;
      }
    });

    canvas.addEventListener("mouseleave", function () {
      drawFrame(-1);
      tooltip.style.display = "none";
    });
  }

  function renderCandlestickChart(container, bars, overlays, options) {
    mountedCharts.set(container, () => renderCandlestickChart(container, bars, overlays, options));
    const palette = getPalette();
    const opts = options || {};
    const heightPx = opts.height || 360;
    const { canvas, ctx, width, height, tooltip } = setupCanvas(container, heightPx, palette);

    if (!bars || bars.length === 0) {
      drawEmpty(ctx, width, height, "No OHLCV bars available for this symbol", palette);
      return;
    }

    const pad = { top: 24, right: 66, bottom: 26, left: 12 };
    const plotW = width - pad.left - pad.right;
    const volH = Math.floor((height - pad.top - pad.bottom) * 0.22);
    const priceH = height - pad.top - pad.bottom - volH - 10;
    const volTop = pad.top + priceH + 10;

    let minP = Infinity;
    let maxP = -Infinity;
    let maxV = 1;

    for (let i = 0; i < bars.length; i++) {
      const b = bars[i];
      if (b.low < minP) minP = b.low;
      if (b.high > maxP) maxP = b.high;
      if ((b.volume || 0) > maxV) maxV = b.volume || 0;
    }

    const ov = overlays || {};
    const checkOverlay = (arr) => {
      if (!arr) return;
      for (let i = 0; i < arr.length; i++) {
        const v = arr[i];
        if (v !== null && v !== undefined && Number.isFinite(v)) {
          if (v < minP) minP = v;
          if (v > maxP) maxP = v;
        }
      }
    };
    if (opts.showSma !== false) {
      checkOverlay(ov.sma_20);
      checkOverlay(ov.sma_50);
      checkOverlay(ov.sma_200);
    }
    if (opts.showBb) {
      checkOverlay(ov.bb_upper);
      checkOverlay(ov.bb_lower);
    }

    const pRange = Math.max(maxP - minP, 0.01);
    minP -= pRange * 0.05;
    maxP += pRange * 0.05;

    const barDates = bars.map((b) => b.date);
    const spanDays = computeSpanDays(barDates);
    const xFor = (i) => pad.left + ((i + 0.5) / bars.length) * plotW;
    const yFor = (p) => pad.top + ((maxP - p) / (maxP - minP)) * priceH;
    const yVol = (v) => volTop + volH - (v / maxV) * volH;

    function drawFrame(hoverIdx) {
      ctx.fillStyle = palette.bg;
      ctx.fillRect(0, 0, width, height);

      ctx.strokeStyle = palette.grid;
      ctx.lineWidth = 1;
      ctx.fillStyle = palette.axisText;
      ctx.font = "11px ui-monospace, monospace";
      ctx.textAlign = "left";
      const ticks = 5;
      for (let t = 0; t <= ticks; t++) {
        const val = minP + ((maxP - minP) * t) / ticks;
        const y = Math.round(yFor(val)) + 0.5;
        ctx.beginPath();
        ctx.moveTo(pad.left, y);
        ctx.lineTo(pad.left + plotW, y);
        ctx.stroke();
        ctx.fillText("$" + fmtNum(val, 2), pad.left + plotW + 6, y + 4);
      }

      drawXAxisTicks(ctx, barDates, xFor, pad, plotW, height, spanDays);

      if (opts.showBb && ov.bb_upper && ov.bb_lower) {
        ctx.beginPath();
        let started = false;
        for (let i = 0; i < bars.length; i++) {
          const u = ov.bb_upper[i];
          if (u !== null && u !== undefined) {
            if (!started) {
              ctx.moveTo(xFor(i), yFor(u));
              started = true;
            } else {
              ctx.lineTo(xFor(i), yFor(u));
            }
          }
        }
        for (let i = bars.length - 1; i >= 0; i--) {
          const l = ov.bb_lower[i];
          if (l !== null && l !== undefined) {
            ctx.lineTo(xFor(i), yFor(l));
          }
        }
        ctx.closePath();
        ctx.fillStyle = palette.bbFill;
        ctx.fill();

        drawLineSeries(ctx, ov.bb_upper, xFor, yFor, palette.bb, 1);
        drawLineSeries(ctx, ov.bb_lower, xFor, yFor, palette.bb, 1);
      }

      const candleW = Math.max(1.5, Math.min(10, (plotW / bars.length) * 0.68));
      for (let i = 0; i < bars.length; i++) {
        const b = bars[i];
        const x = xFor(i);
        const isUp = b.close >= b.open;
        const color = isUp ? palette.up : palette.down;

        ctx.strokeStyle = color;
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x, yFor(b.high));
        ctx.lineTo(x, yFor(b.low));
        ctx.stroke();

        const yOpen = yFor(b.open);
        const yClose = yFor(b.close);
        const bodyTop = Math.min(yOpen, yClose);
        const bodyH = Math.max(1.5, Math.abs(yClose - yOpen));
        ctx.fillStyle = color;
        ctx.fillRect(x - candleW / 2, bodyTop, candleW, bodyH);

        if (b.volume) {
          const vy = yVol(b.volume);
          ctx.fillStyle = isUp ? palette.volUp : palette.volDown;
          ctx.fillRect(x - candleW / 2, vy, candleW, volTop + volH - vy);
        }
      }

      if (opts.showSma !== false) {
        if (ov.sma_20) drawLineSeries(ctx, ov.sma_20, xFor, yFor, palette.sma20, 1.5);
        if (ov.sma_50) drawLineSeries(ctx, ov.sma_50, xFor, yFor, palette.sma50, 1.5);
        if (ov.sma_200) drawLineSeries(ctx, ov.sma_200, xFor, yFor, palette.sma200, 1.5);
      }

      if (hoverIdx >= 0 && hoverIdx < bars.length) {
        const hx = xFor(hoverIdx);
        ctx.save();
        ctx.strokeStyle = palette.crosshair;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(hx, pad.top);
        ctx.lineTo(hx, volTop + volH);
        ctx.stroke();
        ctx.restore();
      }
    }

    drawFrame(-1);

    canvas.addEventListener("mousemove", function (evt) {
      const rect = canvas.getBoundingClientRect();
      const mx = evt.clientX - rect.left;
      const idx = Math.floor(((mx - pad.left) / plotW) * bars.length);
      if (idx >= 0 && idx < bars.length) {
        drawFrame(idx);
        const b = bars[idx];
        tooltip.style.display = "block";
        tooltip.textContent = `${formatTooltipDate(b.date)} · $${fmtNum(b.close)}`;
      }
    });

    canvas.addEventListener("mouseleave", function () {
      drawFrame(-1);
      tooltip.style.display = "none";
    });
  }

  function renderLineChart(container, dates, seriesList, options) {
    mountedCharts.set(container, () => renderLineChart(container, dates, seriesList, options));
    const palette = getPalette();
    const opts = options || {};
    const heightPx = opts.height || 260;
    const { canvas, ctx, width, height, tooltip } = setupCanvas(container, heightPx, palette);

    const validSeries = (seriesList || []).filter((s) => Array.isArray(s.data) && s.data.length > 0);
    if (validSeries.length === 0) {
      drawEmpty(ctx, width, height, opts.emptyMessage || "No time-series data available", palette);
      return;
    }

    const n = Math.max(...validSeries.map((s) => s.data.length));
    let minY = opts.minY !== undefined ? opts.minY : Infinity;
    let maxY = opts.maxY !== undefined ? opts.maxY : -Infinity;

    for (const s of validSeries) {
      for (const v of s.data) {
        if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
          if (opts.minY === undefined && v < minY) minY = v;
          if (opts.maxY === undefined && v > maxY) maxY = v;
        }
      }
    }
    if (!Number.isFinite(minY) || !Number.isFinite(maxY)) {
      drawEmpty(ctx, width, height, "Insufficient numeric data", palette);
      return;
    }
    const span = Math.max(maxY - minY, 1e-6);
    if (opts.minY === undefined) minY -= span * 0.06;
    if (opts.maxY === undefined) maxY += span * 0.06;

    const pad = { top: 28, right: 66, bottom: 26, left: 14 };
    const plotW = width - pad.left - pad.right;
    const plotH = height - pad.top - pad.bottom;

    const spanDays = computeSpanDays(dates);
    const xFor = (i) => pad.left + (n <= 1 ? 0.5 : i / (n - 1)) * plotW;
    const yFor = (v) => pad.top + ((maxY - v) / (maxY - minY)) * plotH;

    function drawFrame(hoverIdx) {
      ctx.fillStyle = palette.bg;
      ctx.fillRect(0, 0, width, height);

      ctx.font = "11px -apple-system, sans-serif";
      let lx = pad.left;
      validSeries.forEach((s, idx) => {
        const c = resolveSeriesColor(s.color, idx, palette);
        ctx.fillStyle = c;
        ctx.fillRect(lx, 10, 12, 3);
        ctx.fillStyle = palette.legendText;
        ctx.textAlign = "left";
        ctx.fillText(s.name, lx + 16, 15);
        lx += ctx.measureText(s.name).width + 30;
      });

      ctx.strokeStyle = palette.grid;
      ctx.lineWidth = 1;
      ctx.fillStyle = palette.axisText;
      ctx.font = "11px ui-monospace, monospace";
      const ticks = 4;
      for (let t = 0; t <= ticks; t++) {
        const val = minY + ((maxY - minY) * t) / ticks;
        const y = Math.round(yFor(val)) + 0.5;
        ctx.beginPath();
        ctx.moveTo(pad.left, y);
        ctx.lineTo(pad.left + plotW, y);
        ctx.stroke();
        const label = opts.prefix ? opts.prefix + fmtNum(val, opts.decimals ?? 1) : fmtNum(val, opts.decimals ?? 2);
        ctx.fillText(label, pad.left + plotW + 6, y + 4);
      }

      if (Array.isArray(opts.refLines)) {
        ctx.save();
        ctx.setLineDash([4, 4]);
        ctx.strokeStyle = palette.refLine;
        opts.refLines.forEach((rv) => {
          const ry = Math.round(yFor(rv)) + 0.5;
          ctx.beginPath();
          ctx.moveTo(pad.left, ry);
          ctx.lineTo(pad.left + plotW, ry);
          ctx.stroke();
        });
        ctx.restore();
      }

      if (dates && dates.length > 0) {
        drawXAxisTicks(ctx, dates, xFor, pad, plotW, height, spanDays);
      }

      validSeries.forEach((s, idx) => {
        const c = resolveSeriesColor(s.color, idx, palette);
        drawLineSeries(ctx, s.data, xFor, yFor, c, 1.85, s.dash);
      });

      if (hoverIdx >= 0 && hoverIdx < n) {
        const hx = xFor(hoverIdx);
        ctx.save();
        ctx.strokeStyle = palette.crosshair;
        ctx.setLineDash([4, 4]);
        ctx.beginPath();
        ctx.moveTo(hx, pad.top);
        ctx.lineTo(hx, pad.top + plotH);
        ctx.stroke();
        ctx.restore();
      }
    }

    drawFrame(-1);

    canvas.addEventListener("mousemove", function (evt) {
      const rect = canvas.getBoundingClientRect();
      const mx = evt.clientX - rect.left;
      const ratio = Math.max(0, Math.min(1, (mx - pad.left) / plotW));
      const idx = Math.round(ratio * (n - 1));
      drawFrame(idx);
      const dt = dates && dates[idx] ? formatTooltipDate(dates[idx]) : `#${idx}`;
      const parts = validSeries.map((s) => `${s.name}: ${opts.prefix || ""}${fmtNum(s.data[idx], opts.decimals ?? 2)}`);
      tooltip.style.display = "block";
      tooltip.textContent = `${dt} | ${parts.join("  ·  ")}`;
    });

    canvas.addEventListener("mouseleave", function () {
      drawFrame(-1);
      tooltip.style.display = "none";
    });
  }

  function renderAllocationBarChart(container, items, options) {
    mountedCharts.set(container, () => renderAllocationBarChart(container, items, options));
    const palette = getPalette();
    const opts = options || {};
    const heightPx = opts.height || Math.max(180, (items ? items.length : 1) * 34 + 36);
    const { ctx, width, height } = setupCanvas(container, heightPx, palette);

    if (!items || items.length === 0) {
      drawEmpty(ctx, width, height, opts.emptyMessage || "No allocation data", palette);
      return;
    }

    ctx.fillStyle = palette.bg;
    ctx.fillRect(0, 0, width, height);

    const maxPct = Math.max(...items.map((x) => Number(x.pct || 0)), 1);
    const labelW = Math.min(185, Math.max(130, Math.floor(width * 0.34)));
    const rightPad = 64;
    const barWMax = Math.max(60, width - labelW - rightPad - 18);

    items.forEach((item, idx) => {
      const y = 20 + idx * 32;
      const pct = Number(item.pct || 0);
      const w = (pct / maxPct) * barWMax;
      const color = palette.series[idx % palette.series.length];

      ctx.fillStyle = palette.legendText;
      ctx.font = "12px ui-monospace, monospace";
      ctx.textAlign = "left";
      let lbl = String(item.label || "");
      const maxLblW = labelW - 22;
      while (lbl.length > 3 && ctx.measureText(lbl).width > maxLblW) {
        lbl = lbl.slice(0, -2) + "…";
      }
      ctx.fillText(lbl, 12, y + 14);

      ctx.fillStyle = palette.barTrack;
      ctx.fillRect(labelW, y + 2, barWMax, 16);

      ctx.fillStyle = color;
      ctx.fillRect(labelW, y + 2, Math.max(2, w), 16);

      ctx.fillStyle = palette.axisText;
      ctx.textAlign = "right";
      ctx.fillText(`${fmtNum(pct, 1)}%`, width - 12, y + 14);
    });
  }

  let redrawTimer = null;
  function scheduleRedrawAll() {
    clearTimeout(redrawTimer);
    redrawTimer = setTimeout(() => {
      for (const [el, drawFn] of mountedCharts.entries()) {
        if (!document.body.contains(el)) {
          mountedCharts.delete(el);
          continue;
        }
        if (el.offsetParent !== null) {
          drawFn();
        }
      }
    }, 30);
  }

  global.addEventListener("mystock:themechange", scheduleRedrawAll);
  global.addEventListener("mystock:layoutchange", scheduleRedrawAll);
  global.addEventListener("resize", scheduleRedrawAll);

  global.MyStockCharts = {
    renderPriceLineChart,
    renderCandlestickChart,
    renderLineChart,
    renderAllocationBarChart,
  };
})(window);
