/**
 * iPadOS 26 Fluid Interface Engine (pure vanilla JS, zero dependencies).
 * Implements WWDC Designing Fluid Interfaces principles:
 * - Interruptible critically-damped & under-damped springs (damping ratio + response)
 * - Live presentation value & velocity handoff on re-target
 * - Exponential momentum projection & progressive rubber-banding at boundaries
 * - 1:1 Pointer Events with setPointerCapture for sidebar, sheets, and drawers
 * - Full prefers-reduced-motion fallback (instant / opacity cross-fade)
 */

const REDUCED_MOTION_MQ = window.matchMedia("(prefers-reduced-motion: reduce)");

export function prefersReducedMotion() {
  return REDUCED_MOTION_MQ.matches;
}

/**
 * Apple Designing Fluid Interfaces momentum projection (exponential decay).
 * decelerationRate ~0.998 for normal scroll feel; ~0.99 for snappier sheets.
 */
export function projectVelocity(velocityPxPerSec, decelerationRate = 0.998) {
  return ((velocityPxPerSec / 1000) * decelerationRate) / (1 - decelerationRate);
}

/**
 * Progressive boundary resistance (rubber-banding) instead of a hard stop.
 */
export function rubberband(overshoot, dimension, constant = 0.55) {
  const dim = Math.max(1, dimension);
  return (overshoot * dim * constant) / (dim + constant * Math.abs(overshoot));
}

/**
 * Interruptible 1D spring controller parameterized by Apple's (damping, response).
 * damping = 1.0 (critically damped, default); ~0.82 (subtle momentum overshoot).
 * response = settle responsiveness in seconds (e.g. 0.30 - 0.40).
 */
export function createSpring({
  initial = 0,
  damping = 1.0,
  response = 0.34,
  precision = 0.25,
  onUpdate,
  onRest,
}) {
  let value = initial;
  let velocity = 0;
  let target = initial;
  let rafId = null;
  let lastTime = 0;
  let activeDamping = damping;
  let activeResponse = response;

  function stop() {
    if (rafId !== null) {
      cancelAnimationFrame(rafId);
      rafId = null;
    }
    lastTime = 0;
  }

  function setImmediate(nextVal, nextVel = 0) {
    stop();
    value = nextVal;
    target = nextVal;
    velocity = nextVel;
    if (onUpdate) onUpdate(value, velocity);
  }

  function step(now) {
    if (!lastTime) {
      lastTime = now;
      rafId = requestAnimationFrame(step);
      return;
    }
    // Clamp dt to 32ms to remain stable across backgrounded tabs
    const dt = Math.min(0.032, Math.max(0.001, (now - lastTime) / 1000));
    lastTime = now;

    const omega = (2 * Math.PI) / Math.max(0.08, activeResponse);
    const stiffness = omega * omega;
    const dampingCoeff = 2 * activeDamping * omega;

    // Semi-implicit Euler integration (2 substeps for crisp high-stiffness accuracy)
    const subDt = dt / 2;
    for (let i = 0; i < 2; i++) {
      const displacement = value - target;
      const accel = -stiffness * displacement - dampingCoeff * velocity;
      velocity += accel * subDt;
      value += velocity * subDt;
    }

    if (onUpdate) onUpdate(value, velocity);

    const settled =
      Math.abs(value - target) <= precision &&
      Math.abs(velocity) <= precision * 4;

    if (settled) {
      value = target;
      velocity = 0;
      rafId = null;
      lastTime = 0;
      if (onUpdate) onUpdate(value, 0);
      if (onRest) onRest(value);
      return;
    }

    rafId = requestAnimationFrame(step);
  }

  function to(nextTarget, opts = {}) {
    target = nextTarget;
    if (typeof opts.velocity === "number") {
      velocity = opts.velocity;
    }
    activeDamping = typeof opts.damping === "number" ? opts.damping : damping;
    activeResponse = typeof opts.response === "number" ? opts.response : response;

    if (prefersReducedMotion()) {
      setImmediate(nextTarget, 0);
      if (onRest) onRest(nextTarget);
      return;
    }

    if (rafId === null) {
      lastTime = 0;
      rafId = requestAnimationFrame(step);
    }
  }

  return {
    to,
    stop,
    setImmediate,
    get value() {
      return value;
    },
    get velocity() {
      return velocity;
    },
    get target() {
      return target;
    },
  };
}

/**
 * Track recent pointer samples to compute clean release velocity (px/s).
 */
function createVelocityTracker() {
  const samples = [];
  return {
    push(pos, time = performance.now()) {
      samples.push({ pos, time });
      const cutoff = time - 110;
      while (samples.length > 2 && samples[0].time < cutoff) {
        samples.shift();
      }
    },
    velocity() {
      if (samples.length < 2) return 0;
      const first = samples[0];
      const last = samples[samples.length - 1];
      const dt = (last.time - first.time) / 1000;
      if (dt <= 0.004) return 0;
      return (last.pos - first.pos) / dt;
    },
    reset() {
      samples.length = 0;
    },
  };
}

/**
 * Interruptible 1:1 Pointer Drag + Spring for Mobile/Compact iPadOS Sidebar.
 * Supports left-edge swipe to open and dragging the sidebar left to close.
 */
function initFluidSidebar() {
  const sidebar = document.getElementById("app-sidebar");
  const backdrop = document.getElementById("sidebar-backdrop");
  if (!sidebar || !backdrop) return;

  const isCompactViewport = () => window.matchMedia("(max-width: 960px)").matches;
  const closedOffset = () => -(sidebar.getBoundingClientRect().width + 24);

  let dragging = false;
  let dragStartX = 0;
  let dragStartPos = 0;
  let pointerId = null;
  const tracker = createVelocityTracker();

  const spring = createSpring({
    initial: 0,
    damping: 1.0,
    response: 0.32,
    precision: 0.5,
    onUpdate(x) {
      if (!isCompactViewport()) return;
      sidebar.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0)`;
      const closed = closedOffset();
      const progress = Math.max(0, Math.min(1, 1 - x / closed));
      backdrop.style.opacity = String(progress);
      backdrop.style.visibility = progress > 0.01 ? "visible" : "hidden";
      backdrop.style.pointerEvents = progress > 0.15 ? "auto" : "none";
    },
    onRest(x) {
      sidebar.classList.remove("is-fluid-driven");
      backdrop.classList.remove("is-fluid-driven");
      const open = x > closedOffset() * 0.5;
      document.body.classList.toggle("sidebar-mobile-open", open);
      document.getElementById("btn-mobile-menu")?.setAttribute("aria-expanded", String(open));
      // Hand control back to CSS clean state once settled
      sidebar.style.transform = "";
      backdrop.style.opacity = "";
      backdrop.style.visibility = "";
      backdrop.style.pointerEvents = "";
    },
  });

  function beginDrag(e, startOpen) {
    if (!isCompactViewport() || prefersReducedMotion()) return;
    dragging = true;
    pointerId = e.pointerId;
    dragStartX = e.clientX;
    dragStartPos = startOpen ? 0 : closedOffset();
    spring.stop();
    spring.setImmediate(dragStartPos);
    sidebar.classList.add("is-fluid-driven");
    backdrop.classList.add("is-fluid-driven");
    tracker.reset();
    tracker.push(e.clientX);
    try {
      sidebar.setPointerCapture(pointerId);
    } catch {
      // Ignore if pointer capture unavailable
    }
  }

  // Drag open sidebar left to dismiss
  sidebar.addEventListener("pointerdown", (e) => {
    if (!isCompactViewport()) return;
    if (!document.body.classList.contains("sidebar-mobile-open")) return;
    if (e.target.closest("button, a, input, select")) return;
    beginDrag(e, true);
  });

  // Left-edge swipe to reveal sidebar in compact/portrait iPadOS mode
  window.addEventListener("pointerdown", (e) => {
    if (!isCompactViewport()) return;
    if (document.body.classList.contains("sidebar-mobile-open")) return;
    if (e.clientX > 22 || e.button !== 0) return;
    beginDrag(e, false);
  });

  window.addEventListener("pointermove", (e) => {
    if (!dragging || e.pointerId !== pointerId) return;
    const dx = e.clientX - dragStartX;
    const closed = closedOffset();
    let next = dragStartPos + dx;
    if (next > 0) {
      next = rubberband(next, 140, 0.45);
    } else if (next < closed) {
      next = closed + rubberband(next - closed, 140, 0.45);
    }
    tracker.push(e.clientX);
    spring.setImmediate(next);
  });

  function endDrag(e) {
    if (!dragging || e.pointerId !== pointerId) return;
    dragging = false;
    pointerId = null;
    const vel = tracker.velocity();
    const closed = closedOffset();
    const projected = spring.value + projectVelocity(vel, 0.992);
    const shouldOpen = projected > closed * 0.45;
    const hasMomentum = Math.abs(vel) > 360;
    spring.to(shouldOpen ? 0 : closed, {
      velocity: vel,
      damping: hasMomentum ? 0.88 : 1.0,
      response: 0.30,
    });
  }

  window.addEventListener("pointerup", endDrag);
  window.addEventListener("pointercancel", endDrag);

  window.addEventListener("resize", () => {
    if (!isCompactViewport()) {
      spring.stop();
      sidebar.classList.remove("is-fluid-driven");
      backdrop.classList.remove("is-fluid-driven");
      sidebar.style.transform = "";
      backdrop.style.opacity = "";
      backdrop.style.visibility = "";
      backdrop.style.pointerEvents = "";
    }
  });
}

/**
 * Interruptible iPadOS Form Sheet Modal (#wl-modal) with spring motion,
 * compact drag-down-to-dismiss via grabber, backdrop click, and Escape key.
 */
function initFluidModals() {
  document.querySelectorAll(".modal-backdrop").forEach((backdrop) => {
    const panel = backdrop.querySelector(".modal-panel");
    if (!panel || backdrop.dataset.fluidBound === "1") return;
    backdrop.dataset.fluidBound = "1";

    const closeModal = () => backdrop.classList.remove("open");

    // Dismiss on dimmed scrim click or Escape key (Apple HIG Modality)
    backdrop.addEventListener("click", (e) => {
      if (e.target === backdrop) closeModal();
    });
    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && backdrop.classList.contains("open")) {
        closeModal();
      }
    });

    // 1:1 Pointer drag-down on grabber (compact bottom-sheet dismissal)
    const grabber = panel.querySelector(".sheet-grabber");
    if (!grabber) return;

    let dragging = false;
    let startY = 0;
    let pointerId = null;
    const tracker = createVelocityTracker();

    const spring = createSpring({
      initial: 0,
      damping: 1.0,
      response: 0.32,
      onUpdate(y) {
        panel.style.transform = `translate3d(0, ${y.toFixed(2)}px, 0)`;
      },
      onRest(y) {
        panel.classList.remove("is-fluid-driven");
        if (y > 80) {
          closeModal();
        }
        panel.style.transform = "";
      },
    });

    grabber.addEventListener("pointerdown", (e) => {
      if (!backdrop.classList.contains("open") || prefersReducedMotion()) return;
      dragging = true;
      pointerId = e.pointerId;
      startY = e.clientY;
      spring.stop();
      spring.setImmediate(0);
      panel.classList.add("is-fluid-driven");
      tracker.reset();
      tracker.push(e.clientY);
      try {
        grabber.setPointerCapture(pointerId);
      } catch {
        // Ignore capture failure
      }
    });

    grabber.addEventListener("pointermove", (e) => {
      if (!dragging || e.pointerId !== pointerId) return;
      const dy = e.clientY - startY;
      const y = dy < 0 ? rubberband(dy, 180, 0.45) : dy;
      tracker.push(e.clientY);
      spring.setImmediate(y);
    });

    const endDrag = (e) => {
      if (!dragging || e.pointerId !== pointerId) return;
      dragging = false;
      pointerId = null;
      const vel = tracker.velocity();
      const panelH = panel.getBoundingClientRect().height || 320;
      const projected = spring.value + projectVelocity(vel, 0.99);
      const shouldDismiss = projected > panelH * 0.35;
      spring.to(shouldDismiss ? panelH + 40 : 0, {
        velocity: vel,
        damping: shouldDismiss ? 1.0 : 0.85,
        response: 0.28,
      });
    };

    grabber.addEventListener("pointerup", endDrag);
    grabber.addEventListener("pointercancel", endDrag);
  });
}

/**
 * Interruptible iPadOS Trailing Inspector Drawer (#citations-drawer) with
 * 1:1 drag-right-to-dismiss, rubber-banding, momentum projection, and Escape key.
 */
function initFluidDrawers() {
  document.querySelectorAll(".drawer-backdrop").forEach((backdrop) => {
    const panel = backdrop.querySelector(".drawer-panel");
    if (!panel || backdrop.dataset.fluidBound === "1") return;
    backdrop.dataset.fluidBound = "1";

    const closeDrawer = () => backdrop.classList.remove("open");

    window.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && backdrop.classList.contains("open")) {
        closeDrawer();
      }
    });

    let dragging = false;
    let startX = 0;
    let startY = 0;
    let lockedHorizontal = false;
    let pointerId = null;
    const tracker = createVelocityTracker();

    const spring = createSpring({
      initial: 0,
      damping: 1.0,
      response: 0.30,
      onUpdate(x) {
        panel.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0)`;
      },
      onRest(x) {
        panel.classList.remove("is-fluid-driven");
        if (x > 80) {
          closeDrawer();
        }
        panel.style.transform = "";
      },
    });

    panel.addEventListener("pointerdown", (e) => {
      if (!backdrop.classList.contains("open") || prefersReducedMotion()) return;
      if (e.target.closest("button, a, input, select")) return;
      // Allow dragging from grabber or leading 36px edge of the drawer
      const rect = panel.getBoundingClientRect();
      const nearLeadingEdge = e.clientX - rect.left <= 36 || Boolean(e.target.closest(".sheet-grabber"));
      if (!nearLeadingEdge) return;
      dragging = true;
      lockedHorizontal = false;
      pointerId = e.pointerId;
      startX = e.clientX;
      startY = e.clientY;
      tracker.reset();
      tracker.push(e.clientX);
    });

    window.addEventListener("pointermove", (e) => {
      if (!dragging || e.pointerId !== pointerId) return;
      const dx = e.clientX - startX;
      const dy = e.clientY - startY;
      if (!lockedHorizontal) {
        if (Math.abs(dx) < 10 && Math.abs(dy) < 10) return;
        if (Math.abs(dy) > Math.abs(dx)) {
          dragging = false;
          pointerId = null;
          return;
        }
        lockedHorizontal = true;
        spring.stop();
        spring.setImmediate(0);
        panel.classList.add("is-fluid-driven");
      }
      const x = dx < 0 ? rubberband(dx, 200, 0.4) : dx;
      tracker.push(e.clientX);
      spring.setImmediate(x);
    });

    const endDrag = (e) => {
      if (!dragging || e.pointerId !== pointerId) return;
      dragging = false;
      pointerId = null;
      if (!lockedHorizontal) return;
      const vel = tracker.velocity();
      const width = panel.getBoundingClientRect().width || 420;
      const projected = spring.value + projectVelocity(vel, 0.99);
      const shouldDismiss = projected > width * 0.35;
      spring.to(shouldDismiss ? width + 36 : 0, {
        velocity: vel,
        damping: shouldDismiss ? 1.0 : 0.86,
        response: 0.28,
      });
    };

    window.addEventListener("pointerup", endDrag);
    window.addEventListener("pointercancel", endDrag);
  });
}

/**
 * Spring-animated iPadOS 26 Segmented Control pill indicator on .tabs containers.
 */
function initFluidSegmentedControls() {
  document.querySelectorAll(".tabs").forEach((tabsEl) => {
    if (tabsEl.dataset.fluidSegmented === "ready") return;
    const buttons = Array.from(tabsEl.querySelectorAll(".tab-btn"));
    if (!buttons.length) return;

    const indicator = document.createElement("span");
    indicator.className = "tab-indicator";
    indicator.setAttribute("aria-hidden", "true");
    tabsEl.prepend(indicator);
    tabsEl.dataset.fluidSegmented = "ready";

    const xSpring = createSpring({
      initial: 0,
      damping: 0.92,
      response: 0.30,
      precision: 0.2,
      onUpdate(x) {
        indicator.style.transform = `translate3d(${x.toFixed(2)}px, 0, 0)`;
      },
    });
    const wSpring = createSpring({
      initial: 0,
      damping: 0.95,
      response: 0.30,
      precision: 0.2,
      onUpdate(w) {
        indicator.style.width = `${Math.max(0, w).toFixed(2)}px`;
      },
    });

    function syncIndicator(immediate = false) {
      const currentButtons = Array.from(tabsEl.querySelectorAll(".tab-btn"));
      if (!currentButtons.length) return;
      currentButtons.forEach((b) =>
        b.setAttribute("aria-selected", b.classList.contains("active") ? "true" : "false")
      );
      const active = tabsEl.querySelector(".tab-btn.active") || currentButtons[0];
      if (!active) return;
      const left = active.offsetLeft;
      const width = active.offsetWidth;
      if (immediate || prefersReducedMotion()) {
        xSpring.setImmediate(left);
        wSpring.setImmediate(width);
      } else {
        xSpring.to(left);
        wSpring.to(width);
      }
    }

    let pendingSync = false;
    function scheduleSync() {
      if (pendingSync) return;
      pendingSync = true;
      requestAnimationFrame(() => {
        pendingSync = false;
        syncIndicator(false);
      });
    }

    syncIndicator(true);
    tabsEl.addEventListener("click", (e) => {
      if (!e.target.closest(".tab-btn")) return;
      scheduleSync();
    });

    if (typeof MutationObserver !== "undefined") {
      const mo = new MutationObserver((mutations) => {
        const touchedBtn = mutations.some(
          (m) => m.target instanceof Element && m.target.classList.contains("tab-btn")
        );
        if (touchedBtn) {
          scheduleSync();
        }
      });
      mo.observe(tabsEl, { attributes: true, subtree: true, attributeFilter: ["class"] });
    }

    window.addEventListener("resize", () => syncIndicator(true));
    window.addEventListener("mystock:layoutchange", () => syncIndicator(true));
    let lastWidth = tabsEl.clientWidth;
    if (typeof ResizeObserver !== "undefined") {
      const ro = new ResizeObserver(() => {
        if (tabsEl.clientWidth !== lastWidth) {
          lastWidth = tabsEl.clientWidth;
          syncIndicator(true);
        }
      });
      ro.observe(tabsEl);
    }
  });
}

/**
 * Initialize all iPadOS 26 fluid behaviors for the current page.
 */
export function initFluidShell() {
  initFluidSidebar();
  initFluidModals();
  initFluidDrawers();
  initFluidSegmentedControls();
}
