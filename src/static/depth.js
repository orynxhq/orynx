// Depth: particle scenes drawn on canvas, black and white only.
//  - Hero mark: the Orynx ring as a 3D cloud of particles (home).
//  - Page scenes: one particle object at the top of every page (.pgh-scene[data-shape]).
//  - Burn hole: $ORYNX falls into a black hole in the supply card.
// Every scene sways, turns with a finger, comes apart as its section scrolls away,
// and only draws while it is on screen.
(() => {
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const light = () => document.documentElement.dataset.mode === "light";
  const DPR = Math.min(2, window.devicePixelRatio || 1);
  const LITE = (navigator.hardwareConcurrency || 4) <= 4 || (navigator.connection && navigator.connection.saveData);
  const n = (k) => Math.round(LITE ? k * 0.75 : k);
  let rnd = 7; const rand = () => (rnd = (rnd * 16807) % 2147483647) / 2147483647;
  const TAU = Math.PI * 2;
  // aurora palette: one set of colours shared by every scene (bright on dark, deep on light)
  const STOPS = { dark: ["#a78bfa", "#7dd3fc", "#5eead4", "#f9a8d4", "#fcd34d"], light: ["#6d28d9", "#0369a1", "#0f766e", "#be185d", "#b45309"] };
  const hex = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16));
  const PAL = {}; // 10 steps around the loop of stops
  for (const m in STOPS) { const c = STOPS[m].map(hex); PAL[m] = Array.from({ length: 10 }, (_, i) => { const f = i / 2, a = c[Math.floor(f) % 5], b = c[(Math.floor(f) + 1) % 5], k = f % 1; return `rgb(${a.map((v, j) => Math.round(v + (b[j] - v) * k)).join(",")})`; }); }
  const frac = (v) => v - Math.floor(v);
  const tint = (P, how) => { for (const p of P) p.c = p.k === 2 ? -1 : Math.floor(frac(how(p)) * 10) % 10; P.sort((a, b) => a.c - b.c); };

  function loop(cv, draw) {
    let on = false, raf = 0, lastDraw = -1e9; const t0 = performance.now();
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
  function fit(cv, w, h) { cv.width = Math.round(w * DPR); cv.height = Math.round(h * DPR); cv.style.width = w + "px"; cv.style.height = h + "px"; }

  // ---------- point builders ----------
  const pt = (x, y, z, nx, ny, nz, k) => ({ x, y, z, nx, ny, nz, k: k || 0, ph: rand() * TAU, dx: 0, dy: 0, dz: 0 });
  function torus(out, cx, cy, cz, R, T, count, k, skip) {
    for (let i = 0; i < count; i++) {
      const u = rand() * TAU, v = rand() * TAU;
      const x = cx + (R + T * Math.cos(v)) * Math.cos(u), y = cy + (R + T * Math.cos(v)) * Math.sin(u), z = cz + T * 1.4 * Math.sin(v);
      if (skip && skip(x, y)) continue;
      out.push(pt(x, y, z, Math.cos(v) * Math.cos(u), Math.cos(v) * Math.sin(u), Math.sin(v), k));
    }
  }
  function orynxMark(out, s, cz, k) { // the logo: ring with a notch and a small moon in front
    const R = 0.586 * s, T = 0.105 * s, MX = 0.414 * s, MY = -0.414 * s;
    torus(out, 0, 0, cz, R, T, n(950 * Math.max(s, 0.35)), k, (x, y) => Math.hypot(x - MX, y - MY) < 0.3 * s);
    torus(out, MX, MY, cz + 0.1 * s, 0.19 * s, 0.055 * s, n(250 * Math.max(s, 0.35)), k === 0 ? 1 : k);
  }
  // a flat icon drawn on a small canvas, extruded into a slab of particles
  function extrude(out, paint, count, depth, k) {
    const G = 96, c = document.createElement("canvas"); c.width = c.height = G;
    const g = c.getContext("2d"); if (!g) return;
    g.fillStyle = g.strokeStyle = "#fff"; g.lineCap = g.lineJoin = "round"; g.scale(G / 24, G / 24); paint(g);
    const a = g.getImageData(0, 0, G, G).data, on = (x, y) => x >= 0 && y >= 0 && x < G && y < G && a[(y * G + x) * 4 + 3] > 128;
    const fill = [], edge = [];
    for (let y = 0; y < G; y++) for (let x = 0; x < G; x++) if (on(x, y)) (on(x - 1, y) && on(x + 1, y) && on(x, y - 1) && on(x, y + 1) ? fill : edge).push([x, y]);
    if (!fill.length || !edge.length) return;
    const X = (v) => v / (G / 2) - 1;
    for (let i = 0; i < count; i++) {
      if (rand() < 0.5) {
        const [x, y] = fill[(rand() * fill.length) | 0], f = rand() < 0.5 ? 1 : -1;
        out.push(pt(X(x + rand()), X(y + rand()), f * depth, 0, 0, f, k));
      } else {
        const [x, y] = edge[(rand() * edge.length) | 0];
        const gx = (on(x + 1, y) ? 1 : 0) - (on(x - 1, y) ? 1 : 0), gy = (on(x, y + 1) ? 1 : 0) - (on(x, y - 1) ? 1 : 0);
        const l = Math.hypot(gx, gy) || 1;
        out.push(pt(X(x + rand()), X(y + rand()), (rand() * 2 - 1) * depth, -gx / l, -gy / l, 0, k));
      }
    }
  }
  function dust(out, count, r0, r1) {
    for (let i = 0; i < count; i++) { const a = rand() * TAU, r = r0 + rand() * (r1 - r0); const p = pt(0, (rand() - 0.5) * 0.12, 0, 0, 0, 1, 2); p.a = a; p.r = r; out.push(p); }
  }
  const scatterDirs = (P) => { for (const p of P) { const a = rand() * TAU, b = Math.acos(2 * rand() - 1), s = 0.6 + rand() * 1.4; p.dx = Math.sin(b) * Math.cos(a) * s; p.dy = Math.sin(b) * Math.sin(a) * s; p.dz = Math.cos(b) * s; } };
  const icon = (paint, depth) => () => { const P = []; extrude(P, paint, n(1300), depth); dust(P, n(120), 1.0, 1.25); return { P, tint: (p) => (p.x - p.y) * 0.32 + 0.5 }; };

  // kinds: 0 surface, 1 bright surface, 2 twinkling dust on an orbit, 3 dim surface, 4 radar, 5 galaxy
  const SHAPES = {
    mark() { const P = []; orynxMark(P, 1, 0, 0); dust(P, n(160), 0.82, 1.16); return { P }; },
    galaxy() {
      const P = [];
      for (let i = 0; i < n(1100); i++) { // two spiral arms
        const arm = i % 2, t = Math.pow(rand(), 0.7), r = 0.2 + t * 0.95, a = arm * Math.PI + t * 4.2 + (rand() - 0.5) * (0.55 - t * 0.25);
        const p = pt(0, 0, (rand() - 0.5) * 0.08 * (1.2 - t), 0, 0, 1, 5); p.a = a; p.r = r; P.push(p);
      }
      orynxMark(P, 0.32, 0.02, 1);
      return { P, pitch: -1.0, sway: 0.35, tint: (p) => (p.r || 0.1) * 0.9 + 0.05 };
    },
    coin() {
      const P = [], R = 0.86, D = 0.12;
      for (let i = 0; i < n(650); i++) { const a = rand() * TAU, r = R * Math.sqrt(rand()), f = rand() < 0.5 ? 1 : -1; P.push(pt(Math.cos(a) * r, Math.sin(a) * r, f * D, 0, 0, f, 3)); }
      for (let i = 0; i < n(420); i++) { const a = rand() * TAU; P.push(pt(Math.cos(a) * R, Math.sin(a) * R, (rand() * 2 - 1) * D, Math.cos(a), Math.sin(a), 0, 0)); }
      orynxMark(P, 0.62, D + 0.03, 1);
      const back = []; orynxMark(back, 0.62, 0, 1); for (const p of back) { p.z = -p.z - D - 0.03; p.nz = -p.nz; P.push(p); }
      dust(P, n(110), 1.05, 1.3);
      return { P, spinRate: 0.7 };
    },
    chat: icon((g) => {
      g.beginPath(); g.moveTo(6.5, 3.5); g.lineTo(17.5, 3.5); g.quadraticCurveTo(20.5, 3.5, 20.5, 6.5); g.lineTo(20.5, 13); g.quadraticCurveTo(20.5, 16, 17.5, 16);
      g.lineTo(10.5, 16); g.lineTo(6, 20.3); g.lineTo(6, 16); g.quadraticCurveTo(3.5, 15.8, 3.5, 13); g.lineTo(3.5, 6.5); g.quadraticCurveTo(3.5, 3.5, 6.5, 3.5); g.fill();
      g.globalCompositeOperation = "destination-out"; for (const x of [8.5, 12, 15.5]) { g.beginPath(); g.arc(x, 9.8, 1.25, 0, TAU); g.fill(); }
    }, 0.16),
    shield: icon((g) => {
      g.fill(new Path2D("M12 2.3l8.2 3.3v6.2c0 5-3.5 8.8-8.2 10.1C7.3 20.6 3.8 16.8 3.8 11.8V5.6z"));
      g.globalCompositeOperation = "destination-out"; g.lineWidth = 2.4; g.beginPath(); g.moveTo(12, 7.6); g.lineTo(12, 12.6); g.stroke();
      g.beginPath(); g.arc(12, 16.2, 1.35, 0, TAU); g.fill();
    }, 0.17),
    bars: icon((g) => { for (const [x, y, h] of [[3.5, 13, 7.5], [9.9, 8.5, 12], [16.3, 3.5, 17]]) g.fillRect(x, y, 4.2, h); }, 0.2),
    question: icon((g) => {
      g.lineWidth = 3.2; g.beginPath(); g.moveTo(8, 8.2); g.bezierCurveTo(8, 3.4, 16.4, 3.2, 16.2, 8.2); g.bezierCurveTo(16.1, 11, 12.2, 11.3, 12.2, 14.6); g.stroke();
      g.beginPath(); g.arc(12.2, 19.4, 1.9, 0, TAU); g.fill();
    }, 0.17),
    gift: icon((g) => {
      g.fillRect(4, 10, 16, 10.5); g.fillRect(3, 7, 18, 3.6);
      g.globalCompositeOperation = "destination-out"; g.fillRect(11, 6.5, 2, 15); g.fillRect(2, 10.2, 20, 0.9);
      g.globalCompositeOperation = "source-over"; g.lineWidth = 1.8; g.beginPath(); g.moveTo(12, 6.6); g.bezierCurveTo(9, 1.5, 5.2, 4.6, 8.5, 6.6); g.moveTo(12, 6.6); g.bezierCurveTo(15, 1.5, 18.8, 4.6, 15.5, 6.6); g.stroke();
    }, 0.18),
    radar() {
      const P = [];
      for (const r of [0.32, 0.6, 0.9]) for (let i = 0; i < n(r * 420); i++) { const a = rand() * TAU, p = pt(Math.cos(a) * r, Math.sin(a) * r, (rand() - 0.5) * 0.03, 0, 0, 1, 4); p.a = a; P.push(p); }
      for (let i = 0; i < n(500); i++) { const a = rand() * TAU, r = Math.sqrt(rand()) * 0.9, p = pt(Math.cos(a) * r, Math.sin(a) * r, 0, 0, 0, 1, 4); p.a = a; p.faint = 1; P.push(p); }
      for (let b = 0; b < 6; b++) { const a = rand() * TAU, r = 0.25 + rand() * 0.6; for (let i = 0; i < 26; i++) { const q = rand() * TAU, s = rand() * 0.045, p = pt(Math.cos(a) * r + Math.cos(q) * s, Math.sin(a) * r + Math.sin(q) * s, 0.02, 0, 0, 1, 4); p.a = a; p.blip = 1; P.push(p); } }
      return { P, pitch: -0.95, sway: 0.3, tint: (p) => Math.hypot(p.x, p.y) * 0.8 + 0.1 };
    },
  };

  // ---------- one scene ----------
  const LGT = [-0.45, -0.6, 0.66];
  function scene(box, shape, o) {
    const def = SHAPES[shape] && SHAPES[shape](); if (!def || !def.P.length) return;
    const P = def.P; scatterDirs(P);
    tint(P, def.tint || ((p) => Math.atan2(p.y, p.x) / TAU + 0.5 + p.z * 0.4));
    const cv = document.createElement("canvas"); cv.className = o.cls; cv.setAttribute("aria-hidden", "true");
    box.append(cv); const ctx = cv.getContext("2d"); if (!ctx) return;
    let W = 0, S = 0;
    const size = () => { const w = box.getBoundingClientRect().width; if (!w) return; S = w; W = Math.round(S * o.mul); fit(cv, W, W); };
    size();
    let spin = 0, vel = 0, drag = null, scatter = 0;
    cv.addEventListener("pointerdown", (e) => { drag = { x: e.clientX, s: spin }; vel = 0; });
    addEventListener("pointermove", (e) => { if (!drag) return; const ns = drag.s + (e.clientX - drag.x) / 60; vel = ns - spin; spin = ns; kick(); }, { passive: true });
    const stop = () => { drag = null; }; addEventListener("pointerup", stop); addEventListener("pointercancel", stop);
    const sec = o.section || box;
    addEventListener("scroll", () => { const r = sec.getBoundingClientRect(); const s = Math.max(0, Math.min(1, -r.top / 420)); if (Math.abs(s - scatter) > 0.001) { scatter = s; kick(); } }, { passive: true });
    addEventListener("resize", () => { size(); kick(); }, { passive: true });
    const pitch0 = def.pitch != null ? def.pitch : -0.32, sway = def.sway != null ? def.sway : 0.75;

    const kick = loop(cv, (t) => {
      if (!S) { size(); if (!S) return; } // pages start hidden, size once they show
      if (!drag) { spin += vel; vel *= 0.94; }
      const yaw = (def.spinRate ? t * def.spinRate : Math.sin(t * 0.45) * sway) + spin, pitch = pitch0 + Math.sin(t * 0.3) * 0.08;
      const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
      const dark = !light(), sc = S * 0.62 * DPR, cx = W * DPR / 2, f = 3.2, kk = scatter * scatter * (3 - 2 * scatter);
      const sweep = (t * 1.6) % TAU, gal = t * 0.12;
      ctx.setTransform(1, 0, 0, 1, 0, 0); ctx.clearRect(0, 0, cv.width, cv.height);
      const pal = PAL[dark ? "dark" : "light"]; let cur = -2;
      for (const p of P) {
        if (p.c !== cur) { cur = p.c; ctx.fillStyle = cur < 0 ? (dark ? "#fff" : "#0b0b0b") : pal[cur]; }
        let x = p.x, y = p.y, z = p.z, lum;
        if (p.k === 2) { const a = p.a + t * 0.25; x = Math.cos(a) * p.r; z = Math.sin(a) * p.r; lum = 0.35 + 0.45 * Math.abs(Math.sin(t * 2 + p.ph)); }
        else if (p.k === 5) { const a = p.a + gal / Math.max(0.35, p.r); x = Math.cos(a) * p.r; y = Math.sin(a) * p.r; lum = (0.3 + 0.6 * (1 - p.r * 0.55)) * (0.75 + 0.25 * Math.sin(t * 1.5 + p.ph)); }
        else if (p.k === 4) { const d = (sweep - p.a + TAU * 4) % TAU, glow = Math.exp(-d * 2.2); lum = p.blip ? 0.15 + 0.85 * Math.exp(-d * 1.1) : p.faint ? glow * 0.55 : 0.22 + 0.7 * glow; }
        x += p.dx * kk; y += p.dy * kk; z += p.dz * kk;
        const X = x * cy + z * sy; let Z = -x * sy + z * cy; const Y = y * cp - Z * sp; Z = y * sp + Z * cp;
        const s = f / (f - Z);
        if (lum === undefined) {
          const nx = p.nx * cy + p.nz * sy; let nz = -p.nx * sy + p.nz * cy; const ny = p.ny * cp - nz * sp; nz = p.ny * sp + nz * cp;
          lum = 0.26 + 0.74 * Math.max(0, nx * LGT[0] + ny * LGT[1] + nz * LGT[2]);
          if (p.k === 1) lum = Math.min(1, lum * 0.8 + 0.25); else if (p.k === 3) lum *= 0.42;
        }
        // on a light page dark specks read thinner than light ones on black: bigger and denser there
        const a = Math.min(1, lum * (0.6 + 0.45 * Math.min(1, s)) * (1 - kk * 0.85) * (dark ? 1.05 : 1.7));
        if (a < 0.025) continue;
        const d = (p.k === 2 ? 1 : 1.2) * s * DPR * (dark ? 1 : 1.6);
        ctx.globalAlpha = a; ctx.fillRect(cx + X * s * sc - d / 2, cx + Y * s * sc - d / 2, d, d);
      }
      ctx.globalAlpha = 1;
    });
    // a page that was hidden at load gets sized when it opens
    new IntersectionObserver(([e]) => { if (e.isIntersecting && !S) { size(); kick(); } }).observe(box);
  }

  const hb = document.querySelector(".hero-coin");
  if (hb) { hb.classList.add("has-mark"); scene(hb, "mark", { cls: "hm-cv", mul: 1.7, section: document.querySelector(".hero") }); }
  document.querySelectorAll(".pgh-scene[data-shape]").forEach((el) => scene(el, el.dataset.shape, { cls: "pgh-cv", mul: 1.5, section: el.closest("section") || el }));

  // ---------- burn hole ----------
  (() => {
    const sup = document.getElementById("supply"); if (!sup) return;
    const wrap = document.createElement("div"); wrap.className = "sp-hole";
    wrap.innerHTML = '<canvas aria-hidden="true"></canvas><div class="sp-hc"><b id="spHoleNum">0</b><span>$ORYNX burned</span></div>';
    sup.prepend(wrap);
    const cv = wrap.querySelector("canvas"), ctx = cv.getContext("2d"); if (!ctx) return;
    const src = document.getElementById("spBurn");
    const big = (v) => v >= 1e6 ? (v / 1e6).toFixed(1).replace(/\.0$/, "") + "M" : v.toLocaleString("en-US");
    const show = () => { const v = +String(src.textContent).replace(/[^0-9]/g, ""); if (v) document.getElementById("spHoleNum").textContent = big(v); };
    new MutationObserver(show).observe(src, { childList: true, characterData: true, subtree: true }); show();

    const N = n(640), P = [];
    const spawn = (p, fresh) => { p.r = fresh ? 0.32 + rand() * 0.7 : 0.95 + rand() * 0.1; p.a = rand() * TAU; p.h = (rand() - 0.5) * 0.05; p.w = 0.6 + rand() * 0.8; return p; };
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
        const pal = PAL[dark ? "dark" : "light"]; let cur = -1;
        for (const p of P) {
          const s = Math.sin(p.a); if (back !== s < 0) continue;
          const x = cx + Math.cos(p.a) * p.r * rx, y = cy + s * p.r * rx * tilt + p.h * rx;
          const heat = Math.max(0, 1 - (p.r - 0.36) / 0.7);
          const a = Math.min(1, (0.12 + heat * 0.8) * (back ? 0.6 : 1) * Math.min(1, (1.08 - p.r) * 6) * (dark ? 1 : 1.5));
          if (a < 0.02) continue;
          const d = (0.7 + heat * 0.7) * DPR * (dark ? 1 : 1.5);
          const ci = heat > 0.82 ? -1 : [9, 8, 6, 0, 1, 2][Math.min(5, Math.floor((1 - heat) * 6))];
          if (ci !== cur) { cur = ci; ctx.fillStyle = ci < 0 ? (dark ? "#fff" : "#0b0b0b") : pal[ci]; }
          ctx.globalAlpha = a; ctx.fillRect(x - d / 2, y - d / 2, d, d);
        }
        ctx.globalAlpha = 1;
      };
      draw(true);
      ctx.globalCompositeOperation = "source-over";
      const g = ctx.createRadialGradient(cx, cy, hole * 0.9, cx, cy, hole * 1.9);
      g.addColorStop(0, dark ? "rgba(249,168,212,.22)" : "rgba(190,24,93,.14)"); g.addColorStop(1, `rgba(${c},0)`);
      ctx.fillStyle = g; ctx.beginPath(); ctx.arc(cx, cy, hole * 1.9, 0, 7); ctx.fill();
      ctx.fillStyle = "#000"; ctx.beginPath(); ctx.arc(cx, cy, hole, 0, 7); ctx.fill();
      ctx.strokeStyle = `rgba(255,255,255,${dark ? 0.85 : 0.5})`; ctx.lineWidth = 1.2 * DPR;
      ctx.beginPath(); ctx.arc(cx, cy, hole + 0.8 * DPR, 0, 7); ctx.stroke();
      ctx.save(); ctx.globalCompositeOperation = dark ? "lighter" : "source-over";
      for (let i = 0; i < 3; i++) {
        ctx.strokeStyle = (dark ? ["rgba(255,255,255,.55)", "rgba(252,211,77,.22)", "rgba(249,168,212,.1)"] : ["rgba(11,11,11,.45)", "rgba(180,83,9,.2)", "rgba(190,24,93,.08)"])[i]; ctx.lineWidth = [1.4, 5, 12][i] * DPR;
        ctx.beginPath(); ctx.ellipse(cx, cy, hole * 1.22, hole * 1.12, 0, Math.PI * 1.06, Math.PI * 1.94); ctx.stroke();
      }
      ctx.restore();
      draw(false);
    });
  })();
})();
