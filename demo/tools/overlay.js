/**
 * The presentation layer painted on top of the running app while recording:
 * a caption bar, a chapter chip, a progress line, a spotlight, a visible mouse
 * pointer, and the title cards.
 *
 * This is injected with addInitScript, so it re-bootstraps on every full page
 * load and survives client-side route changes (it lives outside #root).
 * Everything it adds is marked data-demo-overlay and is inert to the app:
 * pointer-events are off throughout.
 */

(() => {
  if (window.__demo) return;

  const CSS = `
  [data-demo-overlay] { pointer-events: none !important; }
  #demo-layer {
    position: fixed; inset: 0; z-index: 2147483600;
    font-family: "Segoe UI", system-ui, -apple-system, sans-serif;
  }
  #demo-progress {
    position: fixed; top: 0; left: 0; height: 3px; width: 0%;
    background: linear-gradient(90deg, #60a5fa, #2563eb);
    box-shadow: 0 0 12px rgba(37,99,235,.7); transition: width .4s linear;
  }
  #demo-chip {
    position: fixed; top: 18px; left: 50%; transform: translateX(-50%);
    background: rgba(15,23,42,.92); color: #e2e8f0;
    padding: 7px 16px; border-radius: 999px; font-size: 13px; font-weight: 600;
    letter-spacing: .3px; border: 1px solid rgba(148,163,184,.25);
    box-shadow: 0 8px 24px rgba(0,0,0,.28); opacity: 0; transition: opacity .35s ease;
    white-space: nowrap;
  }
  #demo-caption {
    position: fixed; left: 50%; bottom: 34px; transform: translateX(-50%);
    max-width: 1080px; width: calc(100% - 160px);
    background: rgba(15,23,42,.93); color: #f8fafc;
    padding: 16px 26px; border-radius: 14px;
    font-size: 19px; line-height: 1.5; text-align: center;
    border: 1px solid rgba(148,163,184,.22);
    box-shadow: 0 18px 48px rgba(0,0,0,.38);
    opacity: 0; transition: opacity .35s ease;
  }
  #demo-spot {
    position: fixed; border-radius: 12px; opacity: 0;
    border: 2.5px solid #38bdf8;
    box-shadow: 0 0 0 4000px rgba(15,23,42,.45), 0 0 22px rgba(56,189,248,.85);
    transition: opacity .3s ease, top .35s ease, left .35s ease, width .35s ease, height .35s ease;
  }
  #demo-spot-label {
    position: fixed; opacity: 0; transition: opacity .3s ease;
    background: #0ea5e9; color: #06263a; font-weight: 700; font-size: 13px;
    padding: 5px 11px; border-radius: 7px; white-space: nowrap;
    box-shadow: 0 6px 18px rgba(0,0,0,.35);
  }
  #demo-cursor {
    position: fixed; width: 22px; height: 22px; margin: -11px 0 0 -11px;
    border-radius: 50%; background: rgba(37,99,235,.35);
    border: 2px solid #2563eb; opacity: 0; transition: opacity .25s ease;
  }
  #demo-cursor::after {
    content: ""; position: absolute; inset: 7px; border-radius: 50%; background: #2563eb;
  }
  .demo-ripple {
    position: fixed; width: 18px; height: 18px; margin: -9px 0 0 -9px;
    border-radius: 50%; border: 2px solid #2563eb;
    animation: demo-ripple .55s ease-out forwards;
  }
  @keyframes demo-ripple {
    from { transform: scale(1); opacity: .9; }
    to   { transform: scale(3.4); opacity: 0; }
  }
  #demo-card {
    position: fixed; inset: 0; display: flex; flex-direction: column;
    align-items: center; justify-content: center; gap: 14px;
    background: linear-gradient(140deg, #0b1a3a 0%, #14306b 55%, #1e3a8a 100%);
    color: #fff; opacity: 0; transition: opacity .6s ease;
  }
  #demo-card .t { font-size: 58px; font-weight: 800; letter-spacing: -1.4px; }
  #demo-card .s { font-size: 21px; opacity: .82; font-weight: 500; }
  #demo-card .r { width: 92px; height: 4px; border-radius: 4px; background: #60a5fa; margin-top: 6px; }
  `;

  const el = (tag, id) => {
    const node = document.createElement(tag);
    if (id) node.id = id;
    node.setAttribute("data-demo-overlay", "");
    return node;
  };

  const state = { chapter: "", caption: "", progress: 0 };
  let layer, chip, caption, spot, spotLabel, cursor, card, progress;

  function build() {
    if (document.getElementById("demo-layer")) return;
    const style = el("style");
    style.textContent = CSS;
    document.head.appendChild(style);

    layer = el("div", "demo-layer");
    progress = el("div", "demo-progress");
    chip = el("div", "demo-chip");
    caption = el("div", "demo-caption");
    spot = el("div", "demo-spot");
    spotLabel = el("div", "demo-spot-label");
    cursor = el("div", "demo-cursor");
    card = el("div", "demo-card");
    card.innerHTML =
      '<div class="t"></div><div class="r"></div><div class="s"></div>';

    layer.append(progress, chip, caption, spot, spotLabel, cursor, card);
    document.body.appendChild(layer);

    // Re-apply whatever was showing before this navigation.
    if (state.chapter) show(state.chapter, state.caption, state.progress);
  }

  function show(chapter, text, pct) {
    state.chapter = chapter;
    state.caption = text;
    state.progress = pct;
    if (!chip) return;
    chip.textContent = chapter || "";
    chip.style.opacity = chapter ? "1" : "0";
    caption.textContent = text || "";
    caption.style.opacity = text ? "1" : "0";
    progress.style.width = `${Math.round((pct || 0) * 100)}%`;
  }

  function spotlight(rect, label) {
    if (!spot) return;
    const pad = 8;
    spot.style.top = `${rect.top - pad}px`;
    spot.style.left = `${rect.left - pad}px`;
    spot.style.width = `${rect.width + pad * 2}px`;
    spot.style.height = `${rect.height + pad * 2}px`;
    spot.style.opacity = "1";
    if (label) {
      spotLabel.textContent = label;
      spotLabel.style.opacity = "1";
      const above = rect.top > 54;
      spotLabel.style.top = `${above ? rect.top - 42 : rect.top + rect.height + 14}px`;
      spotLabel.style.left = `${Math.max(16, rect.left - pad)}px`;
    } else {
      spotLabel.style.opacity = "0";
    }
  }

  function clearSpotlight() {
    if (!spot) return;
    spot.style.opacity = "0";
    spotLabel.style.opacity = "0";
    captionAt("bottom");
  }

  /**
   * Move the caption out of the way. Some things worth highlighting sit at the
   * very bottom of a page and cannot be scrolled any higher, so the subtitle
   * moves rather than covering what is being talked about.
   */
  function captionAt(position) {
    if (!caption) return;
    if (position === "top") {
      caption.style.bottom = "auto";
      caption.style.top = "62px";
    } else {
      caption.style.top = "auto";
      caption.style.bottom = "34px";
    }
  }

  function showCard(title, subtitle) {
    if (!card) return;
    card.querySelector(".t").textContent = title || "";
    card.querySelector(".s").textContent = subtitle || "";
    card.style.opacity = "1";
  }

  function hideCard() {
    if (card) card.style.opacity = "0";
  }

  function ripple(x, y) {
    const r = el("div");
    r.className = "demo-ripple";
    r.style.left = `${x}px`;
    r.style.top = `${y}px`;
    layer.appendChild(r);
    setTimeout(() => r.remove(), 600);
  }

  /**
   * Whatever actually scrolls on this page.
   *
   * The staff layout is `h-screen overflow-hidden` with the content in a
   * `<main class="overflow-auto">`, so the window never scrolls and
   * window.scrollTo is a silent no-op. The student portal is the opposite - a
   * normal document scroll. Asking the page which one it is beats assuming.
   */
  function scroller() {
    const main = document.querySelector("main");
    if (main && main.scrollHeight > main.clientHeight + 4) return main;
    return document.scrollingElement || document.documentElement;
  }

  function scrollTop() {
    const s = scroller();
    return s === document.scrollingElement || s === document.documentElement
      ? window.scrollY
      : s.scrollTop;
  }

  function smoothScrollTo(y, ms) {
    return new Promise((resolve) => {
      const s = scroller();
      const isWindow =
        s === document.scrollingElement || s === document.documentElement;
      const max = s.scrollHeight - s.clientHeight;
      const to = Math.max(0, Math.min(y, max));
      const from = isWindow ? window.scrollY : s.scrollTop;
      const delta = to - from;
      if (Math.abs(delta) < 2) return resolve();
      const started = performance.now();
      const step = (now) => {
        const t = Math.min(1, (now - started) / ms);
        const eased = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
        const next = from + delta * eased;
        if (isWindow) window.scrollTo(0, next);
        else s.scrollTop = next;
        if (t < 1) requestAnimationFrame(step);
        else resolve();
      };
      requestAnimationFrame(step);
    });
  }

  // The real pointer leaves no trace in a recording, so mirror it.
  document.addEventListener(
    "mousemove",
    (e) => {
      if (!cursor) return;
      cursor.style.left = `${e.clientX}px`;
      cursor.style.top = `${e.clientY}px`;
      cursor.style.opacity = "1";
    },
    true,
  );
  document.addEventListener("mousedown", (e) => ripple(e.clientX, e.clientY), true);

  window.__demo = {
    show,
    spotlight,
    clearSpotlight,
    captionAt,
    showCard,
    hideCard,
    smoothScrollTo,
    scrollTop,
    ready: () => !!document.getElementById("demo-layer"),
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", build);
  } else {
    build();
  }
})();
