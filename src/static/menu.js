/* Orynx: the tools menu. One button in the header opens every tool, grouped, with a line on what each one does. */
(() => {
  const CA = "0x5f19286a65d33e7c76b2c8c07ccbd4310aefbf20";
  const I = {
    spark: '<path d="M12 3.5 13.9 9l5.6 1.9-5.6 1.9L12 18.5l-1.9-5.7L4.5 10.9 10.1 9z"/><path d="M19 16v4M17 18h4"/>',
    grid: '<rect x="3.5" y="3.5" width="7" height="7" rx="2"/><rect x="13.5" y="3.5" width="7" height="7" rx="2"/><rect x="3.5" y="13.5" width="7" height="7" rx="2"/><rect x="13.5" y="13.5" width="7" height="7" rx="2"/>',
    site: '<rect x="3" y="4.5" width="18" height="15" rx="3"/><path d="M3 9h18M6.5 6.8h.01M9 6.8h.01"/>',
    bulb: '<path d="M9 18h6M10 21h4M12 3a6 6 0 0 0-3.6 10.8c.8.6 1.1 1.4 1.1 2.2h5c0-.8.3-1.6 1.1-2.2A6 6 0 0 0 12 3z"/>',
    shield: '<path d="M12 3 5 6v5.5c0 4.3 3 7.7 7 9.5 4-1.8 7-5.2 7-9.5V6z"/><path d="M12 8v4.5M12 15.5h.01"/>',
    wallet: '<rect x="3" y="6" width="18" height="13" rx="3"/><path d="M3 9.5h18M16 14h.01"/><path d="M6 6V5a2 2 0 0 1 2-2h8"/>',
    radar: '<circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.5"/><path d="M12 12 17.5 6.5"/>',
    coin: '<circle cx="12" cy="12" r="7.5"/><circle cx="17.3" cy="6.7" r="2.2"/>',
    gauge: '<path d="M4 15a8 8 0 1 1 16 0"/><path d="M12 15 15.5 9.5"/><path d="M4 19h16"/>',
    flame: '<path d="M12 21c3.9 0 6.5-2.6 6.5-6.2 0-3.6-2.6-5.6-4-8.8-.6 2-1.8 3.2-3 3.7.2-2.5-.8-4.7-2.5-6.2C9 7 5.5 9.6 5.5 14.8 5.5 18.4 8.1 21 12 21z"/>',
    chat: '<path d="M20 12a8 8 0 0 1-11.6 7.1L4 20l1-4.1A8 8 0 1 1 20 12z"/><path d="M8.5 11h.01M12 11h.01M15.5 11h.01"/>',
    steps: '<path d="M5 6h14M5 12h10M5 18h6"/>',
    map: '<path d="M4 6.5 9 4l6 2.5L20 4v13.5L15 20l-6-2.5L4 20z"/><path d="M9 4v13.5M15 6.5V20"/>',
    gift: '<path d="M20 12v8.5H4V12M2.5 7.5h19V12h-19zM12 20.5v-13M12 7.5H8a2.3 2.3 0 1 1 0-4.6c2.9 0 4 4.6 4 4.6zM12 7.5h4a2.3 2.3 0 1 0 0-4.6c-2.9 0-4 4.6-4 4.6z"/>',
    rocket: '<path d="M14.5 4.5c2.8-1.4 5.2-1.6 6-1 .6.8.4 3.2-1 6l-6.3 6.3-4-4zM9.2 11.8l-3.7-.6-2 2 4.2 1.4M12.2 14.8l.6 3.7-2 2-1.4-4.2M6.5 17.5c-1 1-1.3 3-1.3 3s2-.3 3-1.3"/><circle cx="15.5" cy="8.5" r="1.4"/>',
    help: '<circle cx="12" cy="12" r="8.5"/><path d="M9.6 9.4a2.5 2.5 0 1 1 3.4 2.3c-.6.3-1 .8-1 1.5v.6M12 16.6h.01"/>',
  };
  const GROUPS = [
    ["Make", [
      ["#community", "grid", "Community kits", "Browse kits others made and remix one."],
      ["#build", "rocket", "Launch a token", "Put your kit live on Flap, pons, pump.fun and more.", "New", "launch"],
      ["#build", "site", "Mini website", "Turn your kit into a one-page site, free.", "", "site"],
      ["#ideas", "bulb", "Ideas board", "Suggest a tool and vote on what we build."],
    ]],
    ["Check a token", [
      ["#scan", "shield", "Red flag scanner", "Paste a CA: risks, dev moves and a bubble map.", "Smarter"],
      ["#scan", "wallet", "Dev wallet checker", "See what the launch wallet did with its bag.", "", "dev"],
      ["#watch", "radar", "New on pons", "Fresh launches, each one already scanned.", "New"],
    ]],
    ["$ORYNX", [
      ["#token", "coin", "Token page", "Price, chart and what holding unlocks."],
      ["#dash", "gauge", "Holder dashboard", "Your balance, limits left today and kits.", "New"],
      ["#burn", "flame", "Burn tracker", "Every $ORYNX burn, read from the chain."],
      ["/rewards", "gift", "Rewards", "Invite friends or hold $ORYNX for one of 50 reward slots.", "New"],
    ]],
    ["Learn", [
      ["#consult", "chat", "Ask Si Dev", "Chat with our AI dev about your launch."],
      ["#how", "steps", "How it works", "From one idea to a launch kit in three steps."],
      ["#roadmap", "map", "Roadmap", "What shipped and what comes next."],
      ["#faq", "help", "FAQ", "Quick answers about kits, perks and pons."],
    ]],
  ];
  const svg = (k) => `<svg viewBox="0 0 24 24" aria-hidden="true">${I[k]}</svg>`;
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);

  const css = document.createElement("style");
  css.textContent = `
  .mn-btn{flex:none;height:40px;display:inline-flex;align-items:center;gap:8px;padding:0 14px 0 12px;border-radius:999px;border:1px solid var(--rule-d);background:none;color:var(--paper);font:600 14px var(--body);cursor:pointer}
  .mn-btn:hover{border-color:var(--paper)}
  .mn-btn svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round}
  .mn-btn .mn-x{display:none}.mn-btn[aria-expanded="true"] .mn-x{display:block}.mn-btn[aria-expanded="true"] .mn-bars{display:none}
  @media (max-width:900px){.mn-btn{width:40px;padding:0;justify-content:center}.mn-btn span{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}}
  @media (min-width:901px){.nav nav a.mn-hide{display:none}}
  .mn{position:fixed;inset:0;z-index:60;display:none}
  .mn.open{display:block}
  .mn-bg{position:absolute;inset:0;background:rgba(0,0,0,.55);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);animation:mnFade .25s ease both}
  .mn-sheet{position:absolute;left:50%;top:76px;width:min(1180px,calc(100% - 40px));transform:translateX(-50%);max-height:calc(100dvh - 96px);overflow:auto;overscroll-behavior:contain;
    background:radial-gradient(120% 80% at 100% 0%,rgba(255,255,255,.07),rgba(255,255,255,0) 55%),#070707;border:1px solid #232323;border-radius:28px;
    box-shadow:0 40px 120px -20px rgba(0,0,0,.9),0 0 0 1px rgba(255,255,255,.03) inset;padding:26px;animation:mnIn .32s cubic-bezier(.2,.8,.2,1) both}
  .mn-top{display:flex;align-items:center;gap:14px;margin-bottom:20px}
  .mn-top h2{margin:0;font:400 18px var(--display);letter-spacing:.04em}
  .mn-top p{margin:2px 0 0;color:var(--graphite);font-size:13px}
  .mn-close{margin-left:auto;width:40px;height:40px;border-radius:50%;border:1px solid var(--rule-d);background:none;color:var(--paper);display:grid;place-items:center;cursor:pointer}
  .mn-close svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round}
  .mn-lead{display:grid;grid-template-columns:56px 1fr auto;align-items:center;gap:18px;padding:18px 22px;border-radius:22px;background:var(--paper);color:var(--ink);text-decoration:none;margin-bottom:22px}
  .mn-lead .mn-ic{background:var(--ink);color:var(--paper);border:0;width:56px;height:56px;border-radius:18px}
  .mn-lead b{display:block;font:400 19px var(--display)}.mn-lead small{display:block;font-size:14px;color:#444;margin-top:4px}
  .mn-lead .mn-go{font:700 14px var(--body);white-space:nowrap}
  .mn-cols{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:24px}
  .mn-grp h3{margin:0 0 8px;padding:0 10px;font:600 13px var(--body);color:var(--graphite);letter-spacing:.01em}
  .mn-grp ul{list-style:none;margin:0;padding:0;display:grid;gap:2px}
  .mn-it{display:grid;grid-template-columns:40px 1fr;gap:12px;align-items:start;padding:10px;border-radius:16px;text-decoration:none;color:var(--paper);transition:background .15s}
  .mn-it:hover,.mn-it:focus-visible{background:#141414}
  .mn-it[aria-current="true"]{background:#161616;box-shadow:inset 0 0 0 1px #2c2c2c}
  .mn-ic{width:40px;height:40px;border-radius:13px;display:grid;place-items:center;border:1px solid #262626;background:#0e0e0e}
  .mn-ic svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}
  .mn-it b{display:block;font-size:15px;font-weight:600;line-height:1.35}
  .mn-it small{display:block;color:var(--graphite);font-size:13px;line-height:1.4;margin-top:2px}
  .mn-new{display:inline-block;margin-left:7px;vertical-align:2px;font:700 10.5px/1.5 var(--body);color:#04130a;background:#4ade80;border-radius:999px;padding:2px 7px;letter-spacing:.02em}
  .mn-foot{display:flex;flex-wrap:wrap;align-items:center;gap:10px 16px;margin-top:22px;padding-top:18px;border-top:1px solid #1c1c1c;font-size:13px;color:var(--graphite)}
  .mn-ca{display:inline-flex;align-items:center;gap:10px;border:1px solid #262626;border-radius:999px;padding:6px 6px 6px 14px;color:var(--paper)}
  .mn-ca code{font:600 13px var(--body);letter-spacing:.02em}
  .mn-ca button{border:0;border-radius:999px;background:var(--paper);color:var(--ink);font:700 12px var(--body);padding:6px 12px;cursor:pointer}
  .mn-foot a{color:var(--paper)}
  .mn-foot .mn-sp{flex:1}
  @keyframes mnFade{from{opacity:0}}
  @keyframes mnIn{from{opacity:0;transform:translate(-50%,-12px) scale(.985)}}
  @keyframes mnItem{from{opacity:0;transform:translateY(6px)}}
  .mn.open .mn-it,.mn.open .mn-lead{animation:mnItem .35s cubic-bezier(.2,.8,.2,1) both;animation-delay:calc(var(--i,0) * 22ms + 60ms)}
  @media (max-width:900px){
    .mn-sheet{inset:0;left:0;top:0;width:auto;transform:none;max-height:none;height:100dvh;border-radius:0;border:0;padding:18px max(18px,4vw) calc(110px + env(safe-area-inset-bottom));animation-name:mnInM}
    .mn-cols{grid-template-columns:1fr 1fr;gap:18px 12px}
    .mn-it{grid-template-columns:1fr;gap:8px;padding:12px;border:1px solid #1a1a1a;background:#0b0b0b}
    .mn-grp ul{gap:8px}
    .mn-grp h3{padding:0 2px}
    .mn-lead{grid-template-columns:48px 1fr;padding:16px}.mn-lead .mn-ic{width:48px;height:48px}.mn-lead .mn-go{display:none}
    .mn-foot{flex-direction:column;align-items:flex-start}.mn-foot .mn-sp{display:none}
  }
  @media (max-width:420px){.mn-cols{grid-template-columns:1fr}.mn-it{grid-template-columns:40px 1fr;gap:12px}}
  @keyframes mnInM{from{opacity:0;transform:translateY(-10px)}}
  @media (prefers-reduced-motion:reduce){.mn-bg,.mn-sheet,.mn.open .mn-it,.mn.open .mn-lead{animation:none}}
  html.mn-lock,html.mn-lock body{overflow:hidden}
  html[data-mode="light"] .mn-btn,html[data-mode="light"] .mn-close{color:#0b0b0b;border-color:#dcdcd8}
  html[data-mode="light"] .mn-bg{background:rgba(250,250,247,.55)}
  html[data-mode="light"] .mn-sheet{background:radial-gradient(120% 80% at 100% 0%,rgba(0,0,0,.04),rgba(0,0,0,0) 55%),#fff;border-color:#e6e6e2;box-shadow:0 40px 120px -30px rgba(0,0,0,.25)}
  html[data-mode="light"] .mn-it{color:#0b0b0b}
  html[data-mode="light"] .mn-it:hover,html[data-mode="light"] .mn-it:focus-visible,html[data-mode="light"] .mn-it[aria-current="true"]{background:#f3f3f0}
  html[data-mode="light"] .mn-ic{background:#f6f6f3;border-color:#e4e4e0}
  html[data-mode="light"] .mn-lead{background:#0b0b0b;color:#fff}html[data-mode="light"] .mn-lead small{color:#bdbdbd}
  html[data-mode="light"] .mn-lead .mn-ic{background:#fff;color:#0b0b0b}
  html[data-mode="light"] .mn-foot{border-color:#ececea}html[data-mode="light"] .mn-ca{border-color:#e4e4e0;color:#0b0b0b}
  html[data-mode="light"] .mn-ca button{background:#0b0b0b;color:#fff}html[data-mode="light"] .mn-foot a{color:#0b0b0b}
  @media (max-width:900px){html[data-mode="light"] .mn-it{border-color:#ececea;background:#fafaf8}}
  /* header: one tidy capsule for theme + menu */
  .hd-acts{flex:none;display:inline-flex;align-items:center;height:42px;padding:3px;border:1px solid var(--rule-d);border-radius:999px;background:rgba(255,255,255,.03)}
  .hd-acts .mode-btn,.hd-acts .mn-btn{height:34px;border:0;border-radius:999px;margin:0!important;background:none}
  .hd-acts .mode-btn{width:34px}
  .hd-acts .mode-btn:hover,.hd-acts .mn-btn:hover,.hd-acts .mn-btn[aria-expanded="true"]{background:rgba(255,255,255,.08)}
  .hd-acts .mn-btn{padding:0 12px 0 10px}
  .hd-acts i{width:1px;height:18px;background:var(--rule-d);margin:0 2px}
  .nav .hd-acts + .pill{margin-left:10px}
  @media (max-width:900px){.nav .hd-acts{margin-left:auto}.hd-acts .mn-btn{width:auto;padding:0 12px 0 9px}.hd-acts .mn-btn span{position:static;width:auto;height:auto;overflow:visible;clip:auto;font-size:13px}}
  html[data-mode="light"] .hd-acts{background:rgba(0,0,0,.02);border-color:#dcdcd8}
  html[data-mode="light"] .hd-acts .mode-btn:hover,html[data-mode="light"] .hd-acts .mn-btn:hover,html[data-mode="light"] .hd-acts .mn-btn[aria-expanded="true"]{background:rgba(0,0,0,.06)}
  /* tags sit on the right of a row, titles never wrap under them */
  .mn-new{font-size:9.5px;padding:1px 6px;margin-left:6px;vertical-align:2px}
  @media (max-width:900px){
    .mn-cols{grid-template-columns:1fr;gap:16px}
    .mn-grp ul{gap:0;border:1px solid #1c1c1c;border-radius:18px;background:#0b0b0b;overflow:hidden}
    .mn-it{grid-template-columns:38px 1fr;gap:12px;padding:12px 14px;border:0;border-radius:0;background:none}
    .mn-grp li + li .mn-it{border-top:1px solid #1a1a1a}
    .mn-ic{width:38px;height:38px;border-radius:12px}
    .mn-it b{font-size:15px}.mn-it small{font-size:12.5px}
    .mn-top{margin-bottom:14px}.mn-lead{margin-bottom:16px}
  }
  @media (max-width:900px){
    html[data-mode="light"] .mn-grp ul{border-color:#ececea;background:#fafaf8}
    html[data-mode="light"] .mn-it{background:none}
    html[data-mode="light"] .mn-grp li + li .mn-it{border-top-color:#ececea}
  }
  `;
  document.head.appendChild(css);

  let n = 0;
  const item = ([href, ic, title, sub, tag, act]) =>
    `<li><a class="mn-it" href="${href}" ${act ? `data-act="${act}"` : ""} style="--i:${n++}"><span class="mn-ic">${svg(ic)}</span>` +
    `<span><b>${esc(title)}${tag ? `<span class="mn-new">${esc(tag)}</span>` : ""}</b><small>${esc(sub)}</small></span></a></li>`;
  const panel = document.createElement("div");
  panel.className = "mn"; panel.id = "toolsMenu";
  panel.innerHTML = `<div class="mn-bg" data-close></div>
    <div class="mn-sheet" role="dialog" aria-modal="true" aria-labelledby="mnTitle">
      <div class="mn-top"><div><h2 id="mnTitle">Orynx tools</h2><p>Everything we have built, in one place.</p></div>
        <button class="mn-close" type="button" data-close aria-label="Close menu"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6 6 18"/></svg></button></div>
      <a class="mn-lead" href="#build" data-act="build" style="--i:${n++}"><span class="mn-ic">${svg("spark")}</span><span><b>Build a kit</b><small>Describe one idea, get a name, ticker, logo and first posts in seconds.</small></span><span class="mn-go">Start →</span></a>
      <div class="mn-cols">${GROUPS.map(([h, items]) => `<div class="mn-grp"><h3>${esc(h)}</h3><ul>${items.map(item).join("")}</ul></div>`).join("")}</div>
      <div class="mn-foot"><span class="mn-ca">$ORYNX <code>${CA.slice(0, 6)}…${CA.slice(-4)}</code><button type="button" id="mnCopy">Copy CA</button></span>
        <span class="mn-sp"></span><a href="https://x.com/orynxhq" target="_blank" rel="noopener">@orynxhq on X</a><a href="/privacy">Privacy</a><a href="/terms">Terms</a><span>Built for pons on Robinhood Chain</span></div>
    </div>`;
  document.body.appendChild(panel);

  const btn = document.createElement("button");
  btn.type = "button"; btn.className = "mn-btn"; btn.setAttribute("aria-expanded", "false"); btn.setAttribute("aria-controls", "toolsMenu");
  btn.innerHTML = '<svg class="mn-bars" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h10"/></svg><svg class="mn-x" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18"/></svg><span>Tools</span>';
  const mode = document.getElementById("modeBtn");
  const acts = document.createElement("div"); acts.className = "hd-acts";
  if (mode) { mode.insertAdjacentElement("beforebegin", acts); acts.append(mode, document.createElement("i"), btn); } else document.querySelector(".nav .shell")?.append(btn);
  // keep the desktop header short: the menu carries the rest
  document.querySelectorAll('.nav nav a[href="#how"], .nav nav a[href="#kit"], .nav nav a[href="#faq"]').forEach((a) => a.classList.add("mn-hide"));

  let last = null;
  function mark() {
    const h = location.hash || "#home";
    panel.querySelectorAll(".mn-it").forEach((a) => a.setAttribute("aria-current", String(a.getAttribute("href") === h && !a.dataset.act)));
  }
  function open() {
    last = document.activeElement; mark();
    panel.classList.add("open"); document.documentElement.classList.add("mn-lock"); btn.setAttribute("aria-expanded", "true");
    setTimeout(() => panel.querySelector(".mn-close").focus(), 30);
  }
  function close(back = true) {
    if (!panel.classList.contains("open")) return;
    panel.classList.remove("open"); document.documentElement.classList.remove("mn-lock"); btn.setAttribute("aria-expanded", "false");
    if (back && last && last.focus) last.focus({ preventScroll: true });
  }
  btn.addEventListener("click", () => panel.classList.contains("open") ? close() : open());
  panel.addEventListener("click", (e) => {
    if (e.target.closest("[data-close]")) { close(); return; }
    const a = e.target.closest("a[href^='#']"); if (!a) return;
    close(false);
    const act = a.dataset.act;
    if (act === "dev") {
      e.preventDefault();
      const go = () => { const b = document.querySelector('.sc-mode button[data-m="dev"]'); if (b) b.click(); };
      if (location.hash === "#scan") go(); else { location.hash = "scan"; setTimeout(go, 120); }
    } else if (act === "launch") {
      e.preventDefault();
      if (window.orynxLaunchGo) window.orynxLaunchGo(); else location.hash = "build";
    } else if (act === "build" || act === "site") {
      if (location.hash === "#build") { e.preventDefault(); dispatchEvent(new HashChangeEvent("hashchange")); }
    } else if (a.getAttribute("href") === location.hash) {
      e.preventDefault(); dispatchEvent(new HashChangeEvent("hashchange"));
    }
  });
  document.addEventListener("keydown", (e) => {
    if (!panel.classList.contains("open")) return;
    if (e.key === "Escape") { e.preventDefault(); close(); return; }
    if (e.key === "Tab") {
      const f = [...panel.querySelectorAll("a,button")]; const first = f[0], end = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); end.focus(); }
      else if (!e.shiftKey && document.activeElement === end) { e.preventDefault(); first.focus(); }
    }
  });
  addEventListener("hashchange", () => close(false));
  document.getElementById("mnCopy").addEventListener("click", (e) => {
    const b = e.currentTarget;
    navigator.clipboard.writeText(CA).then(() => { b.textContent = "Copied"; setTimeout(() => b.textContent = "Copy CA", 1400); }).catch(() => {});
  });
})();
