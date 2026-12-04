// Depth: two particle scenes drawn on canvas, black and white only.
//  1) Hero mark: the Orynx ring as a 3D cloud of particles. It sways, can be turned with a finger,
//     and comes apart as the hero scrolls away.
//  2) Burn hole: $ORYNX falls into a black hole in the supply card, with the burned total in the middle.
(() => {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const light = () => document.documentElement.dataset.mode === "light";
  const DPR = Math.min(2, window.devicePixelRatio || 1);
  const LITE = (navigator.hardwareConcurrency || 4) <= 4 || (navigator.connection && navigator.connection.saveData);
  const n = (k) => Math.round(LITE ? k * 0.75 : k);
  let rnd = 7; const rand = () => (rnd = (rnd * 16807) % 2147483647) / 2147483647;

  // run a draw loop only while the canvas is on screen and the tab is visible
  function loop(cv, draw) {
    let on = false, raf = 0, t0 = performance.now();
    let lastDraw = -1e9;
    const tick = (now) => {
      raf = 0;
      if (now - lastDraw > 30 || still) { lastDraw = now; draw((now - t0) / 1000); } // about 30 fps is plenty for slow particles
      if (on && !still && !document.hidden) raf = requestAnimationFrame(tick);
    };
    const kick = () => { if (!raf) raf = requestAnimationFrame(tick); };
    new IntersectionObserver(([e]) => { on = e.isIntersecting; if (on) kick(); }, { rootMargin: "80px" }).observe(cv);
    document.addEventListener("visibilitychange", () => { if (on && !document.hidden) kick(); });
    new MutationObserver(kick).observe(document.documentElement, { attributes: true, attributeFilter: ["data-mode"] });
    return kick;
  }
  function fit(cv, w, h) {
    cv.width = Math.round(w * DPR); cv.height = Math.round(h * DPR);
    cv.style.width = w + "px"; cv.style.height = h + "px";
  }

  // ---------- 1) hero mark ----------
  (() => {
    const box = document.querySelector(".hero-coin"); if (!box) return;
    const cv = document.createElement("canvas"); cv.className = "hm-cv"; cv.setAttribute("aria-hidden", "true");
    box.append(cv); box.classList.add("has-mark");
    const ctx = cv.getContext("2d"); if (!ctx) return;
    const P = []; // x,y,z, nx,ny,nz, scatter dx,dy,dz, kind (0 ring, 1 moon, 2 dust), phase
    const R = 0.586, T = 0.105, MX = 0.414, MY = -0.414;
    for (let i = 0; i < n(950); i++) { // ring: a torus with the moon's notch cut out
      const u = rand() * Math.PI * 2, v = rand() * Math.PI * 2;
      const x = (R + T * Math.cos(v)) * Math.cos(u), y = (R + T * Math.cos(v)) * Math.sin(u), z = T * 1.4 * Math.sin(v);
      if (Math.hypot(x - MX, y - MY) < 0.3) continue;
      P.push([x, y, z, Math.cos(v) * Math.cos(u), Math.cos(v) * Math.sin(u), Math.sin(v), 0, 0, 0, 0, rand() * 6]);
    }
    for (let i = 0; i < n(250); i++) { // moon: a small torus sitting a little in front
      const u = rand() * Math.PI * 2, v = rand() * Math.PI * 2, r = 0.19, t = 0.055;
      const x = MX + (r + t * Math.cos(v)) * Math.cos(u), y = MY + (r + t * Math.cos(v)) * Math.sin(u), z = 0.1 + t * 1.4 * Math.sin(v);
      P.push([x, y, z, Math.cos(v) * Math.cos(u), Math.cos(v) * Math.sin(u), Math.sin(v), 0, 0, 0, 1, rand() * 6]);
    }
    for (let i = 0; i < n(160); i++) { // dust on a tilted orbit
      const a = rand() * Math.PI * 2, r = 0.82 + rand() * 0.34;
      P.push([Math.cos(a) * r, (rand() - 0.5) * 0.12, Math.sin(a) * r, 0, 0, 1, 0, 0, 0, 2, a]);
    }
    for (const p of P) { const a = rand() * Math.PI * 2, b = Math.acos(2 * rand() - 1), s = 0.6 + rand() * 1.4; p[6] = Math.sin(b) * Math.cos(a) * s; p[7] = Math.sin(b) * Math.sin(a) * s; p[8] = Math.cos(b) * s; }

    let W = 0, H = 0, S = 0;
    const size = () => { const b = box.getBoundingClientRect().width || 120; S = b; W = H = Math.round(b * 1.7); fit(cv, W, H); };
    size(); addEventListener("resize", () => { size(); kick(); }, { passive: true });

    // turn with a finger or the mouse (horizontal), vertical swipes still scroll the page
    let spin = 0, vel = 0, drag = null;
    cv.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, s: spin }; vel = 0; });
    addEventListener("pointermove", (e) => { if (!drag) return; const ns = drag.s + (e.clientX - drag.x) / 60; vel = ns - spin; spin = ns; kick(); }, { passive: true });
    const stop = () => { drag = null; }; addEventListener("pointerup", stop); addEventListener("pointercancel", stop);

    const hero = document.querySelector(".hero");
    let scatter = 0;
    addEventListener("scroll", () => { const r = hero.getBoundingClientRect(); const s = Math.max(0, Math.min(1, -r.top / 420)); if (Math.abs(s - scatter) > 0.001) { scatter = s; kick(); } }, { passive: true });

    const L = [-0.45, -0.6, 0.66]; // light from the top left, toward the viewer
    const kick = loop(cv, (t) => {
      if (!drag) { spin += vel; vel *= 0.94; }
      const yaw = Math.sin(t * 0.45) * 0.75 + spin, pitch = -0.32 + Math.sin(t * 0.3) * 0.08;
      const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
      const dark = !light(), sc = S * 0.62 * DPR, cx = W * DPR / 2, cyy = H * DPR / 2, f = 3.2;
      const k = scatter * scatter * (3 - 2 * scatter);
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height);
      ctx.fillStyle = dark ? "#fff" : "#0b0b0b";
      for (const p of P) {
        let x = p[0], y = p[1], z = p[2];
        if (p[9] === 2) { const a = p[10] + t * 0.25, r = Math.hypot(x, z); x = Math.cos(a) * r; z = Math.sin(a) * r; }
        x += p[6] * k; y += p[7] * k; z += p[8] * k;
        // rotate: yaw around y, then pitch around x
        let X = x * cy + z * sy, Z = -x * sy + z * cy;
        let Y = y * cp - Z * sp; Z = y * sp + Z * cp;
        const s = f / (f - Z), px = cx + X * s * sc, py = cyy + Y * s * sc;
        let lum;
        if (p[9] === 2) lum = 0.35 + 0.45 * Math.abs(Math.sin(t * 2 + p[10] * 7));
        else {
          let nx = p[3] * cy + p[5] * sy, nz = -p[3] * sy + p[5] * cy, ny = p[4] * cp - nz * sp; nz = p[4] * sp + nz * cp;
          lum = 0.28 + 0.72 * Math.max(0, nx * L[0] + ny * L[1] + nz * L[2]);
          if (p[9] === 1) lum = Math.min(1, lum * 0.85 + 0.1);
        }
        const a = lum * (0.55 + 0.45 * Math.min(1, s)) * (1 - k * 0.85) * (dark ? 0.9 : 1);
        if (a < 0.02) continue;
        const d = (p[9] === 2 ? 1 : 1.2) * s * DPR;
        ctx.globalAlpha = a; ctx.fillRect(px - d / 2, py - d / 2, d, d);
      }
      ctx.globalAlpha = 1;
    });
  })();

  // ---------- 2) burn hole ----------
  (() => {
    const sup = document.getElementById("supply"); if (!sup) return;
    const wrap = document.createElement("div"); wrap.className = "sp-hole";
    wrap.innerHTML = '<canvas aria-hidden="true"></canvas><div class="sp-hc"><b id="spHoleNum">0</b><span>$ORYNX burned</span></div>';
    sup.prepend(wrap);
    const cv = wrap.querySelector("canvas"), ctx = cv.getContext("2d"); if (!ctx) return;
    const src = document.getElementById("spBurn");
    const big = (n) => n >= 1e6 ? (n / 1e6).toFixed(1).replace(/\.0$/, "") + "M" : n.toLocaleString("en-US");
    const show = () => { const n = +String(src.textContent).replace(/[^0-9]/g, ""); if (n) document.getElementById("spHoleNum").textContent = big(n); };
    new MutationObserver(show).observe(src, { childList: true, characterData: true, subtree: true }); show();

    const N = n(640), P = [];
    const spawn = (p, fresh) => { p.r = fresh ? 0.32 + rand() * 0.7 : 0.95 + rand() * 0.1; p.a = rand() * Math.PI * 2; p.h = (rand() - 0.5) * 0.05; p.w = 0.6 + rand() * 0.8; return p; };
    for (let i = 0; i < N; i++) P.push(spawn({}, true));
    let W = 0, H = 0;
    const size = () => { W = Math.round(wrap.getBoundingClientRect().width || 320); H = Math.round(Math.min(260, Math.max(190, W * 0.5))); fit(cv, W, H); };
    size(); addEventListener("resize", () => { size(); kick(); }, { passive: true });
    new ResizeObserver(() => { const w = Math.round(wrap.getBoundingClientRect().width); if (w && w !== W) { size(); kick(); } }).observe(wrap);

    let last = 0;
    const kick = loop(cv, (t) => {
      const dt = Math.min(0.05, last ? t - last : 0.016); last = t;
      const dark = !light(), c = dark ? "255,255,255" : "11,11,11";
      const cx = W * DPR / 2, cy = H * DPR / 2, rx = Math.min(W * 0.46, H * 1.25) * DPR, tilt = 0.3, hole = rx * 0.34;
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height);
      for (const p of P) { p.a += dt * 0.55 * p.w / Math.pow(p.r, 1.5); p.r -= dt * 0.045 * (1.2 - p.r); if (p.r < 0.36) spawn(p, false); }
      const draw = (back) => {
        ctx.fillStyle = dark ? "#fff" : "#0b0b0b";
        for (const p of P) {
          const s = Math.sin(p.a); if (back !== s < 0) continue;
          const x = cx + Math.cos(p.a) * p.r * rx, y = cy + s * p.r * rx * tilt + p.h * rx;
          const heat = Math.max(0, 1 - (p.r - 0.36) / 0.7);
          const a = (0.12 + heat * 0.8) * (back ? 0.6 : 1) * Math.min(1, (1.08 - p.r) * 6);
          if (a < 0.02) continue;
          const d = (0.7 + heat * 0.7) * DPR;
          ctx.globalAlpha = a; ctx.fillRect(x - d / 2, y - d / 2, d, d);
        }
        ctx.globalAlpha = 1;
      };
      draw(true);
      // the hole, with a thin bright ring around it
      ctx.globalCompositeOperation = "source-over";
      const g = ctx.createRadialGradient(cx, cy, hole * 0.9, cx, cy, hole * 1.9);
      g.addColorStop(0, `rgba(${c},${dark ? 0.22 : 0.16})`); g.addColorStop(1, `rgba(${c},0)`);
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, hole * 1.9, 0, 7); ctx.fill();
      ctx.fillStyle = "#000"; ctx.beginPath(); ctx.arc(cx, cy, hole, 0, 7); ctx.fill();
      ctx.strokeStyle = `rgba(255,255,255,${dark ? 0.85 : 0.5})`; ctx.lineWidth = 1.2 * DPR;
      ctx.beginPath(); ctx.arc(cx, cy, hole + 0.8 * DPR, 0, 7); ctx.stroke();
      ctx.save(); ctx.globalCompositeOperation = dark ? "lighter" : "source-over";
      for (let i = 0; i < 3; i++) {
        ctx.strokeStyle = `rgba(${c},${[0.5, 0.18, 0.07][i] * (dark ? 1 : 0.7)})`; ctx.lineWidth = [1.4, 5, 12][i] * DPR;
        ctx.beginPath(); ctx.ellipse(cx, cy, hole * 1.22, hole * 1.12, 0, Math.PI * 1.06, Math.PI * 1.94); ctx.stroke();
      }
      ctx.restore();
      draw(false);
    });
  })();
})();
