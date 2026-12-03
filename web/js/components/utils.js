/**
 * Shared formatting, HTML escaping, Markdown rendering with clickable citations, and toast utilities.
 */

export function escapeHtml(str) {
  return String(str ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

export function fmtUsd(value, decimals = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const num = Number(value);
  const sign = num < 0 ? "-" : "";
  return `${sign}$${Math.abs(num).toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

export function fmtPct(value, isRatio = false, decimals = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const num = Number(value) * (isRatio ? 100 : 1);
  const sign = num > 0 ? "+" : "";
  return `${sign}${num.toFixed(decimals)}%`;
}

export function fmtNum(value, decimals = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  return Number(value).toLocaleString("en-US", {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  });
}

export function fmtCompactUsd(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "—";
  const num = Number(value);
  const abs = Math.abs(num);
  if (abs >= 1e12) return `$${(num / 1e12).toFixed(2)}T`;
  if (abs >= 1e9) return `$${(num / 1e9).toFixed(2)}B`;
  if (abs >= 1e6) return `$${(num / 1e6).toFixed(2)}M`;
  return fmtUsd(num);
}

const MONTHS_EN = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

export function fmtDate(value) {
  if (!value) return "—";
  const raw = String(value).trim();
  const m = raw.match(/^(\d{4})-(\d{2})-(\d{2})/);
  if (!m) return raw.slice(0, 10);
  const year = Number(m[1]);
  const monthIdx = Number(m[2]) - 1;
  const day = Number(m[3]);
  if (monthIdx < 0 || monthIdx > 11 || day < 1 || day > 31) return raw.slice(0, 10);
  return `${day} ${MONTHS_EN[monthIdx]} ${year}`;
}

export function pnlClass(value) {
  const num = Number(value);
  if (!Number.isFinite(num) || num === 0) return "";
  return num > 0 ? "pos" : "neg";
}

export function showToast(message, kind = "ok") {
  let root = document.getElementById("toast-container");
  if (!root) {
    root = document.createElement("div");
    root.id = "toast-container";
    root.className = "toast-container";
    root.setAttribute("role", "status");
    root.setAttribute("aria-live", "polite");
    document.body.appendChild(root);
  }
  const el = document.createElement("div");
  el.className = `toast p-glass-sm ${kind === "err" ? "toast-err" : "toast-ok"}`;
  el.textContent = message;
  const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (!reduced) {
    el.style.opacity = "0";
    el.style.transform = "translate3d(0, 12px, 0) scale(0.96)";
    el.style.transition = "transform 280ms cubic-bezier(0.22, 1, 0.36, 1), opacity 180ms ease";
  }
  root.appendChild(el);
  if (!reduced) {
    requestAnimationFrame(() => {
      el.style.opacity = "1";
      el.style.transform = "translate3d(0, 0, 0) scale(1)";
    });
  }
  setTimeout(() => {
    if (!reduced) {
      el.style.opacity = "0";
      el.style.transform = "translate3d(0, 8px, 0) scale(0.97)";
      setTimeout(() => el.remove(), 200);
    } else {
      el.remove();
    }
  }, 3400);
}

/**
 * Render simple Markdown safely and transform [1], [2] citation markers into clickable chips.
 */
export function renderMarkdownWithCitations(markdownText) {
  const lines = String(markdownText || "").split(/\r?\n/);
  const html = [];
  let inList = false;

  const formatInline = (raw) => {
    let s = escapeHtml(raw);
    s = s.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
    s = s.replace(/`([^`]+)`/g, "<code>$1</code>");
    s = s.replace(/\[(\d+)\]/g, '<button type="button" class="citation-chip" data-cite="$1">[$1]</button>');
    return s;
  };

  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed) {
      if (inList) {
        html.push("</ul>");
        inList = false;
      }
      continue;
    }
    if (trimmed.startsWith("### ")) {
      if (inList) { html.push("</ul>"); inList = false; }
      html.push(`<h3>${formatInline(trimmed.slice(4))}</h3>`);
    } else if (trimmed.startsWith("## ")) {
      if (inList) { html.push("</ul>"); inList = false; }
      html.push(`<h2>${formatInline(trimmed.slice(3))}</h2>`);
    } else if (trimmed.startsWith("# ")) {
      if (inList) { html.push("</ul>"); inList = false; }
      html.push(`<h1>${formatInline(trimmed.slice(2))}</h1>`);
    } else if (trimmed.startsWith("- ") || trimmed.startsWith("* ")) {
      if (!inList) {
        html.push("<ul>");
        inList = true;
      }
      html.push(`<li>${formatInline(trimmed.slice(2))}</li>`);
    } else {
      if (inList) { html.push("</ul>"); inList = false; }
      html.push(`<p>${formatInline(trimmed)}</p>`);
    }
  }
  if (inList) html.push("</ul>");
  return html.join("\n");
}
