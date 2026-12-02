// Flip for your next launch: a 3D coin you can drag, fling or flip. Heads = AI project, tails = meme coin.
(() => {
  const stage = document.getElementById("flipStage"), coin = document.getElementById("flipCoin"), toss = document.getElementById("flipToss");
  if (!stage || !coin) return;
  const $ = (id) => document.getElementById(id);
  const IDEAS = {
    ai: [
      "An AI agent that sums up every new pons launch in one line",
      "An AI that grades meme art before it goes live",
      "A copilot that writes a daily market recap for Robinhood Chain",
      "An AI scout that flags wallets buying fresh launches early",
      "An AI that turns trending posts into token ideas",
      "An agent that answers holder questions in your Telegram",
      "An AI that watches dev wallets and posts plain-English alerts",
      "An AI that scores token names for how easy they are to remember",
    ],
    meme: [
      "A sleepy frog who only wakes up for green candles",
      "A cat that sits on every chart it sees",
      "A pigeon that delivers alpha one crumb at a time",
      "A grumpy moon that refuses to be pumped",
      "A tiny dragon hoarding stablecoins in its cave",
      "A penguin that slides down every dip and climbs back up",
      "A raccoon digging through old charts for buried treasure",
      "A snail racing everyone to the top of the leaderboard",
    ],
  };
  // edge: thin slices around the rim
  const edge = $("flipEdge"), N = 48;
  for (let i = 0; i < N; i++) { const s = document.createElement("i"); s.style.setProperty("--a", (i * 360 / N) + "deg"); edge.appendChild(s); }

  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let rx = -14, ry = 0, vx = 0, vy = 0, drag = null, anim = null, idle = !still, last = performance.now(), side = null, deck = { ai: [], meme: [] };
  const render = () => { coin.style.transform = `rotateX(${rx}deg) rotateY(${ry}deg)`; };
  const pick = (k) => { if (!deck[k].length) deck[k] = IDEAS[k].slice().sort(() => Math.random() - .5); return deck[k].pop(); };

  function show(face) {
    side = face === 0 ? "ai" : "meme";
    $("flipSide").textContent = side === "ai" ? "Heads: AI project" : "Tails: meme coin";
    $("flipSide").dataset.side = side;
    $("flipIdea").textContent = pick(side);
    $("flipUse").hidden = false;
    const x = $("flipX");
    if (x) {
      const label = side === "ai" ? "heads, an AI project" : "tails, a meme coin";
      x.href = "https://x.com/intent/post?text=" + encodeURIComponent(`Flipped the Orynx coin and got ${label}:\n\n"${$("flipIdea").textContent}"\n\nSomeone build this on Robinhood Chain. Flip yours: ${location.origin}/#flip`);
      x.hidden = false;
    }
    $("flipBtn").textContent = "Flip again";
    $("flipRes").classList.remove("pop"); void $("flipRes").offsetWidth; $("flipRes").classList.add("pop");
  }
  const faceOf = (a) => (((Math.round(a / 180) % 2) + 2) % 2);

  function settle(toRy, toss, dur) {
    const r0 = rx, y0 = ry, t0 = performance.now(), lift = Math.min(90, stage.clientHeight * .22);
    anim = (now) => {
      const k = Math.min(1, (now - t0) / dur), e = 1 - Math.pow(1 - k, 4);
      rx = r0 + (-14 - r0) * e; ry = y0 + (toRy - y0) * e;
      if (toss && toss) toss.style.transform = `translateY(${-Math.sin(Math.min(1, k * 1.15) * Math.PI) * lift}px)`;
      render();
      if (k >= 1) { anim = null; if (toss) toss.style.transform = ""; show(faceOf(toRy)); }
    };
  }
  function flip() {
    if (drag) return;
    const face = Math.random() < .5 ? 0 : 1, turns = 3 + Math.floor(Math.random() * 2);
    let target = Math.round(ry / 360) * 360 + turns * 360 + face * 180;
    idle = false; settle(target, still ? null : toss, still ? 1 : 1500);
  }
  let seen = true;
  if ("IntersectionObserver" in window) new IntersectionObserver(([e]) => { seen = e.isIntersecting; }).observe(stage);
  function loop(now) {
    const dt = Math.min(40, now - last); last = now;
    if (!seen && !anim && !drag) { requestAnimationFrame(loop); return; }
    if (anim) anim(now);
    else if (!drag && (Math.abs(vy) > .02 || Math.abs(vx) > .02)) {
      ry += vy * dt; rx += vx * dt; vy *= Math.pow(.993, dt); vx *= Math.pow(.99, dt);
      if (Math.abs(vy) < .12 && Math.abs(vx) < .12) { vx = vy = 0; settle(Math.round(ry / 180) * 180, null, 700); }
      render();
    } else if (idle && !drag) { ry += dt * .03; render(); }
    requestAnimationFrame(loop);
  }
  stage.addEventListener("pointerdown", (e) => {
    anim = null; idle = false; toss.style.transform = "";
    drag = { x: e.clientX, y: e.clientY, t: performance.now(), moved: 0 }; vx = vy = 0;
    stage.setPointerCapture(e.pointerId); stage.classList.add("grab");
  });
  stage.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const now = performance.now(), dx = e.clientX - drag.x, dy = e.clientY - drag.y, dt = Math.max(1, now - drag.t);
    ry += dx * .6; rx = Math.max(-60, Math.min(60, rx - dy * .4));
    vy = dx * .6 / dt; vx = -dy * .4 / dt;
    drag.moved += Math.abs(dx) + Math.abs(dy); drag.x = e.clientX; drag.y = e.clientY; drag.t = now; render();
  });
  const up = () => {
    if (!drag) return;
    const tap = drag.moved < 6; drag = null; stage.classList.remove("grab");
    if (tap) { flip(); return; }
    if (performance.now() - last > 80) { vx = vy = 0; }
    if (Math.abs(vy) < .12) settle(Math.round(ry / 180) * 180, null, 700);
  };
  stage.addEventListener("pointerup", up); stage.addEventListener("pointercancel", up);
  stage.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); flip(); } });
  $("flipBtn").addEventListener("click", flip);
  $("flipUse").addEventListener("click", () => {
    if (!side) return;
    const m = document.querySelector(`.mode[data-mode="${side}"]`); if (m && m.getAttribute("aria-pressed") !== "true") m.click();
    const input = document.getElementById("ide"); if (!input) return;
    input.value = $("flipIdea").textContent;
    input.dispatchEvent(new Event("input", { bubbles: true }));
    const build = document.getElementById("build");
    if (build) build.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "center" });
    setTimeout(() => input.focus({ preventScroll: true }), still ? 0 : 500);
  });
  render(); requestAnimationFrame(loop);
})();
