// Liquid glass for the phone tab bar: a glass bubble that springs to the active tab and can be dragged
// along the bar like iOS. On Chromium the glass also bends what is behind it at the edges.
(() => {
  const bar = document.querySelector(".tabbar");
  if (!bar) return;
  const links = [...bar.querySelectorAll("a:not(.go)")];
  bar.querySelectorAll("a").forEach((a) => { a.draggable = false; a.addEventListener("dragstart", (e) => e.preventDefault()); });
  const blob = document.createElement("span");
  blob.className = "lg-blob"; blob.setAttribute("aria-hidden", "true");
  bar.prepend(blob);
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Edge refraction only where backdrop-filter accepts an SVG filter (Chromium, not iOS WebKit).
  const isChromium = (!!window.chrome || !!navigator.userAgentData) && !/iPhone|iPad|iPod/.test(navigator.userAgent);
  if (isChromium) {
    const ns = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(ns, "svg");
    svg.setAttribute("width", "0"); svg.setAttribute("height", "0"); svg.style.position = "absolute";
    svg.innerHTML = '<filter id="lgRefract" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB">' +
      '<feImage id="lgMap" preserveAspectRatio="none" result="map"/>' +
      '<feDisplacementMap in="SourceGraphic" in2="map" scale="38" xChannelSelector="R" yChannelSelector="G"/></filter>';
    document.body.append(svg);
    const map = () => {
      const r = bar.getBoundingClientRect(); if (!r.width) return;
      const w = Math.round(r.width), h = Math.round(r.height), c = document.createElement("canvas");
      c.width = w; c.height = h; const x = c.getContext("2d"), img = x.createImageData(w, h), rad = h / 2, edge = Math.min(22, rad);
      for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) {
        // distance to the pill's edge, pushed outward near the rim only
        const cx = Math.min(Math.max(i, rad), w - rad), dx = i - cx, dy = j - rad;
        const d = Math.hypot(dx, dy), k = Math.max(0, 1 - (rad - d) / edge);
        const nx = d ? dx / d : 0, ny = d ? dy / d : 0, p = (j * w + i) * 4;
        img.data[p] = 128 - nx * k * k * 127; img.data[p + 1] = 128 - ny * k * k * 127; img.data[p + 2] = 128; img.data[p + 3] = 255;
      }
      x.putImageData(img, 0, 0);
      svg.querySelector("#lgMap").setAttribute("href", c.toDataURL());
      svg.querySelector("#lgMap").setAttribute("width", w); svg.querySelector("#lgMap").setAttribute("height", h);
    };
    map(); addEventListener("resize", map, { passive: true });
    document.documentElement.classList.add("lg-refract");
  }

  const place = (a, instant) => {
    if (!a || !a.offsetWidth) { blob.style.opacity = "0"; return; }
    const w = Math.min(a.offsetWidth - 4, 76);
    blob.style.transition = instant || still ? "none" : "";
    blob.style.width = w + "px";
    blob.style.transform = `translateX(${a.offsetLeft + (a.offsetWidth - w) / 2}px)`;
    blob.style.opacity = "1";
  };
  const active = () => links.find((a) => a.getAttribute("aria-current") === "true");
  const sync = (instant) => place(active(), instant);
  new MutationObserver(() => sync(false)).observe(bar, { subtree: true, attributes: true, attributeFilter: ["aria-current"] });
  addEventListener("resize", () => sync(true), { passive: true });
  requestAnimationFrame(() => sync(true));

  // press: the bubble swells a little, like iOS
  bar.addEventListener("pointerdown", (e) => { if (e.target.closest("a:not(.go)")) blob.classList.add("press"); });
  addEventListener("pointerup", () => blob.classList.remove("press"));
  addEventListener("pointercancel", () => blob.classList.remove("press"));

  const nearest = () => {
    const bx = blob.getBoundingClientRect(), mid = bx.left + bx.width / 2;
    let best = links[0], bd = Infinity;
    for (const a of links) { const r = a.getBoundingClientRect(), d = Math.abs(r.left + r.width / 2 - mid); if (d < bd) { bd = d; best = a; } }
    return best;
  };

  // drag the bubble along the bar, it lands on the nearest tab
  let drag = null;
  blob.style.pointerEvents = "none";
  bar.addEventListener("pointerdown", (e) => {
    const a = e.target.closest("a:not(.go)"); if (!a || a !== active()) return;
    drag = { x: e.clientX, start: a.offsetLeft + (a.offsetWidth - blob.offsetWidth) / 2, moved: false, id: e.pointerId };
  });
  bar.addEventListener("pointermove", (e) => {
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x;
    if (!drag.moved && Math.abs(dx) < 8) return;
    if (!drag.moved) { drag.moved = true; try { bar.setPointerCapture(e.pointerId); } catch (_) {} blob.classList.add("drag"); bar.classList.add("lg-dragging"); }
    const max = bar.clientWidth - blob.offsetWidth - 4;
    blob.style.transition = "none";
    blob.style.transform = `translateX(${Math.max(4, Math.min(max, drag.start + dx))}px) scale(1.12)`;
    const near = nearest(); links.forEach((a) => a.classList.toggle("lg-hover", a === near));
  });
  const end = (e) => {
    if (!drag || (e && e.pointerId !== drag.id)) return;
    const was = drag; drag = null; blob.classList.remove("drag"); bar.classList.remove("lg-dragging");
    if (!was.moved) return;
    links.forEach((a) => a.classList.remove("lg-hover"));
    const best = nearest();
    blob.style.transition = "";
    if (best === active()) sync(false); else best.click();
    // swallow the click that follows a drag on the starting tab
    bar.addEventListener("click", (ev) => { if (ev.target.closest("a") && ev.target.closest("a") !== best) ev.preventDefault(); }, { capture: true, once: true });
  };
  bar.addEventListener("pointerup", end);
  bar.addEventListener("pointercancel", end);
})();
