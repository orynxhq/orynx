/* Orynx: New on pons watchlist (#watch) and the holder dashboard (#dash) */
(() => {
  const $ = (id) => document.getElementById(id);
  const fmt = (n) => Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 });
  const cut = (a) => a.slice(0, 6) + "…" + a.slice(-4);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
  async function get(url) {
    const r = await fetch(url, { headers: { Accept: "application/json" } });
    let d = {}; try { d = await r.json(); } catch (_) {}
    if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Couldn't load this right now. Try again in a moment.");
    return d;
  }
  function ago(ts) {
    if (!ts) return "";
    const s = Math.max(0, Date.now() / 1000 - ts);
    if (s < 60) return "just now";
    if (s < 3600) return Math.floor(s / 60) + "m ago";
    if (s < 86400) return Math.floor(s / 3600) + "h ago";
    return Math.floor(s / 86400) + "d ago";
  }
  const page = () => decodeURIComponent(location.hash.slice(1));

  const css = document.createElement("style");
  css.textContent = `
  .scan-teaser .shell{display:grid;gap:12px}
  .st-watch .st-ic{background:#0b1410;color:#4ade80;border-color:#173323}
  .st-watch{border-color:#16261c;background:linear-gradient(120deg,#08110c,#070707 60%)}.st-watch:hover{border-color:#4ade80}
  .st-watch .st-txt small{color:#4ade80}
  .sc-watch{margin-left:10px;color:var(--graphite);font-size:14px}.sc-watch:hover{color:var(--paper)}
  .dash-cta{margin-top:18px}
  .wl-head{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;margin-bottom:22px}
  .wl-head h2{margin:0 0 6px}.wl-head p{margin:0;color:var(--graphite);max-width:62ch}
  .wl-upd{flex:none;font-size:13px;color:var(--smoke)!important}
  .wl-filter{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:16px}
  .wl-filter button{background:none;border:1px solid var(--rule-d);color:var(--graphite);border-radius:999px;padding:8px 16px;font:600 14px var(--body);cursor:pointer;min-height:40px}
  .wl-filter button[aria-pressed="true"]{background:var(--paper);color:var(--ink);border-color:var(--paper)}
  .wl-list{list-style:none;margin:0 0 8px;padding:0;display:grid;gap:8px}
  .wl-row{display:grid;grid-template-columns:48px minmax(0,1.4fr) minmax(0,1fr) 132px 140px auto;gap:18px;align-items:center;padding:14px 18px;border:1px solid #1c1c1c;border-radius:18px;background:#080808}
  .wl-row.new{animation:wlIn .5s ease-out}
  @keyframes wlIn{from{background:#12201a}to{background:#080808}}
  .wl-badge{width:48px;height:48px;border-radius:50%;display:grid;place-items:center;font:400 14px var(--display);border:3px solid #333;background:#0f0f0f;letter-spacing:.02em}
  .wl-badge{position:relative;overflow:hidden}.wl-badge img{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;border-radius:50%}.wl-badge.has-img{color:transparent}
  .wl-row.low .wl-badge{border-color:#4ade80}.wl-row.medium .wl-badge{border-color:#fbbf24}.wl-row.high .wl-badge{border-color:#f43f5e}
  .wl-name b{display:block;font-size:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .wl-name small{display:block;color:var(--graphite);font-size:13px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .wl-flag{display:block;font-size:13px;margin-top:3px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  .wl-flag.red{color:#ff8a9b}.wl-flag.amber{color:#fbbf24}.wl-flag.ok{color:#4ade80}
  .wl-bond small{display:flex;justify-content:space-between;color:var(--graphite);font-size:12px;margin-bottom:6px}
  .wl-bar{height:6px;border-radius:999px;background:#1d1d1d;overflow:hidden}.wl-bar i{display:block;height:100%;background:var(--paper);border-radius:999px}
  .wl-bond.grad small b{color:#4ade80}
  .wl-hold b{display:block;font-size:15px;white-space:nowrap}.wl-hold small{display:block;color:var(--graphite);font-size:12px;white-space:nowrap}
  .wl-risk{display:inline-flex;align-items:center;gap:8px;font-size:13px;font-weight:600;border-radius:999px;padding:6px 12px;border:1px solid #2a2a2a;white-space:nowrap}
  .wl-risk i{width:8px;height:8px;border-radius:50%;background:#666}
  .wl-row.low .wl-risk i{background:#4ade80}.wl-row.medium .wl-risk i{background:#fbbf24}.wl-row.high .wl-risk i{background:#f43f5e}
  .wl-act{display:flex;gap:8px;justify-content:flex-end}
  .wl-act button,.wl-act a{min-height:38px;padding:0 14px;font-size:13px}
  .wl-row.wait .wl-badge{animation:wlPulse 1.2s ease-in-out infinite}
  @keyframes wlPulse{50%{opacity:.4}}
  .wl-empty{list-style:none;color:var(--graphite);padding:22px 4px;font-size:15px}
  @media (max-width:900px){
    .wl-head{flex-direction:column;align-items:flex-start;gap:8px}
    .wl-row{grid-template-columns:44px minmax(0,1fr) auto;gap:10px 14px;padding:14px}
    .wl-badge{width:44px;height:44px}
    .wl-bond{grid-column:1/-1}.wl-hold{grid-column:1/-1;grid-row:3}.wl-hold b,.wl-hold small{display:inline;margin-right:8px}
    .wl-risk{grid-column:3;grid-row:1}
    .wl-act{grid-column:1/-1;grid-row:4;justify-content:flex-start}.wl-act > *{flex:1}
  }
  @media (prefers-reduced-motion:reduce){.wl-row.new,.wl-row.wait .wl-badge{animation:none}}
  .db-head{margin-bottom:24px}.db-head h2{margin:0 0 6px}.db-head p{margin:0;color:var(--graphite);max-width:62ch}
  .db-card{border:1px solid #1f1f1f;border-radius:24px;background:#080808;padding:26px;margin-bottom:14px}
  .db-card h3{margin:0 0 4px;font-size:18px}.db-card > p{margin:0 0 16px;color:var(--graphite);font-size:14px}
  .db-id{display:flex;flex-wrap:wrap;align-items:center;gap:16px 28px}
  .db-id .bal{font:400 clamp(28px,4vw,40px)/1.1 var(--display)}
  .db-id small{display:block;color:var(--graphite);font-size:13px}
  .db-tag{display:inline-flex;align-items:center;gap:8px;border-radius:999px;padding:7px 14px;font-size:13px;font-weight:700;border:1px solid #2a2a2a}
  .db-tag.on{background:var(--paper);color:var(--ink);border-color:var(--paper)}
  .db-id .grow{flex:1}
  .db-need{margin-top:18px}.db-need .wl-bar{height:8px}.db-need p{margin:8px 0 0;font-size:14px;color:var(--graphite)}
  .db-grid{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:10px}
  .db-m{border:1px solid #1c1c1c;border-radius:16px;padding:14px}
  .db-m small{display:block;color:var(--graphite);font-size:13px}
  .db-m b{display:block;font:400 26px/1.2 var(--display);margin:6px 0 10px}
  .db-m b span{font:500 14px var(--body);color:var(--graphite)}
  .db-m.empty b{color:var(--graphite)}
  .db-reset{margin:12px 0 0!important;font-size:13px!important}
  .db-perks{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px 24px}
  .db-perks li{display:flex;gap:10px;align-items:flex-start;font-size:15px;padding:6px 0}
  .db-perks i{flex:none;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;font-style:normal;font-size:12px;font-weight:700;border:1px solid #333;color:var(--graphite);margin-top:1px}
  .db-perks li.on i{background:#4ade80;border-color:#4ade80;color:#04130a}
  .db-perks li:not(.on){color:var(--graphite)}
  .db-kits{display:grid;grid-template-columns:repeat(auto-fill,minmax(130px,1fr));gap:10px}
  .db-kit{all:unset;box-sizing:border-box;cursor:pointer;border:1px solid #1c1c1c;border-radius:16px;padding:12px;display:flex;flex-direction:column;gap:8px}
  .db-kit:hover,.db-kit:focus-visible{border-color:var(--paper)}
  .db-kit img,.db-kit .ph{width:100%;aspect-ratio:1;border-radius:12px;object-fit:cover;background:#151515}
  .db-kit b{font-size:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.db-kit small{color:var(--graphite);font-size:12px}
  .db-sites{display:flex;flex-wrap:wrap;gap:8px;margin-top:14px}
  .db-note{color:var(--smoke);font-size:13px;margin:14px 0 0}
  .db-connect{display:flex;flex-wrap:wrap;gap:12px;align-items:center}
  .db-err{color:#ffb4b4;font-size:14px;margin:10px 0 0}
  @media (max-width:900px){.db-kits{grid-template-columns:repeat(2,minmax(0,1fr))}.db-grid{grid-template-columns:repeat(2,minmax(0,1fr))}.db-perks{grid-template-columns:1fr}.db-card{padding:20px}}
  html[data-mode="light"] .st-watch{background:#fff;border-color:#d7eadf}
  html[data-mode="light"] .st-watch .st-ic{background:#ecfdf3;color:#15803d;border-color:#bbe5cb}
  html[data-mode="light"] .st-watch .st-txt small{color:#15803d}
  html[data-mode="light"] .wl-row,html[data-mode="light"] .db-card{background:#fff;border-color:#e6e6e2}
  html[data-mode="light"] .wl-badge{background:#f5f5f2}
  html[data-mode="light"] .wl-bar{background:#e8e8e4}
  html[data-mode="light"] .wl-risk,html[data-mode="light"] .db-tag,html[data-mode="light"] .db-perks i{border-color:#dcdcd8}
  html[data-mode="light"] .db-m,html[data-mode="light"] .db-kit{border-color:#e6e6e2}
  html[data-mode="light"] .db-kit img,html[data-mode="light"] .db-kit .ph{background:#efefec}
  html[data-mode="light"] .wl-flag.red{color:#be123c}html[data-mode="light"] .wl-flag.amber{color:#b45309}html[data-mode="light"] .wl-flag.ok,html[data-mode="light"] .wl-bond.grad small b{color:#15803d}
  html[data-mode="light"] .wl-row.low .wl-badge{border-color:#15803d}html[data-mode="light"] .wl-row.medium .wl-badge{border-color:#b45309}html[data-mode="light"] .wl-row.high .wl-badge{border-color:#e11d48}
  @keyframes wlInL{from{background:#ecfdf3}to{background:#fff}}
  html[data-mode="light"] .wl-row.new{animation-name:wlInL}
  html[data-mode="light"] .db-err{color:#b91c1c}
  `;
  document.head.appendChild(css);

  /* ---------------- New on pons watchlist ---------------- */
  const LEVEL = { low: "Low risk", medium: "Medium risk", high: "High risk" };
  let data = null, filter = "all", seen = null, timer = null, loading = false;

  function openReport(ca) {
    location.hash = "scan";
    setTimeout(() => {
      const tab = document.querySelector('.sc-mode button[data-m="token"]'); if (tab) tab.click();
      const inp = $("scanCa"), form = $("scanForm"); if (!inp || !form) return;
      inp.value = ca; form.requestSubmit ? form.requestSubmit() : form.dispatchEvent(new Event("submit", { cancelable: true }));
    }, 80);
  }
  function row(it) {
    const s = it.scan;
    const li = el("li", "wl-row " + (s ? s.verdict : "wait"));
    if (seen && !seen.has(it.token)) li.classList.add("new");
    const sym = s && s.symbol ? s.symbol : "";
    const badge = el("span", "wl-badge", (sym || "?").slice(0, 2).toUpperCase());
    if (it.logo) {
      const im = el("img"); im.alt = ""; im.loading = "lazy"; im.referrerPolicy = "no-referrer"; im.src = it.logo;
      im.onerror = () => { im.remove(); badge.classList.remove("has-img"); };
      badge.classList.add("has-img"); badge.append(im);
    }
    li.append(badge);
    const nm = el("div", "wl-name");
    nm.append(el("b", "", s ? (s.name || "Unnamed token") + (sym ? " $" + sym : "") : "Scanning " + cut(it.token)));
    nm.append(el("small", "", [ago(it.t) && "Launched " + ago(it.t), it.deployer && "by " + cut(it.deployer)].filter(Boolean).join(" · ")));
    if (s) {
      const f = (s.flags || [])[0];
      nm.append(f ? el("span", "wl-flag " + f.level, (f.level === "red" ? "! " : "~ ") + f.title) : el("span", "wl-flag ok", "✓ No red flags in the automated checks"));
    }
    li.append(nm);
    const bd = el("div", "wl-bond");
    const b = s && s.bonding;
    if (b && b.graduated) { bd.classList.add("grad"); const sm = el("small"); sm.append(el("span", "", "pons curve"), el("b", "", "Graduated")); bd.append(sm); const bar = el("div", "wl-bar"); const i = el("i"); i.style.width = "100%"; bar.append(i); bd.append(bar); }
    else if (b) { const sm = el("small"); sm.append(el("span", "", "Bonding"), el("b", "", b.percent + "%")); bd.append(sm); const bar = el("div", "wl-bar"); const i = el("i"); i.style.width = Math.min(100, b.percent) + "%"; bar.append(i); bd.append(bar); }
    else bd.append(el("small", "", s ? "Bonding not read" : ""));
    li.append(bd);
    const hd = el("div", "wl-hold");
    if (s && s.holders != null) { hd.append(el("b", "", fmt(s.holders) + (s.holders === 1 ? " holder" : " holders")), el("small", "", s.top10 != null ? "Top 10 hold " + s.top10 + "%" : "")); }
    li.append(hd);
    const rk = el("span", "wl-risk"); rk.append(el("i")); rk.append(document.createTextNode(s ? (LEVEL[s.verdict] || "Checked") + " · " + s.score : "Scanning…"));
    li.append(rk);
    const act = el("div", "wl-act");
    const rep = el("button", "pill line", "Full report"); rep.type = "button"; rep.onclick = () => openReport(it.token);
    const pons = el("a", "pill line", "pons ↗"); pons.href = "https://ponsfamily.com/launchpad/" + it.token; pons.target = "_blank"; pons.rel = "noopener";
    pons.setAttribute("aria-label", "Open " + (sym ? "$" + sym : "this token") + " on pons");
    act.append(rep, pons); li.append(act);
    return li;
  }
  function keep(it) {
    const s = it.scan;
    if (filter === "all") return true;
    if (!s) return false;
    if (filter === "low") return s.verdict === "low";
    if (filter === "bonding") return s.bonding && !s.bonding.graduated;
    if (filter === "grad") return s.bonding && s.bonding.graduated;
    return true;
  }
  function draw() {
    const list = $("wlList"); if (!list || !data) return;
    const rows = data.items.filter(keep);
    if (!data.items.length) list.replaceChildren(el("li", "wl-empty", "No pons launches found yet. Check back soon."));
    else if (!rows.length) list.replaceChildren(el("li", "wl-empty", "Nothing matches this filter right now."));
    else list.replaceChildren(...rows.map(row));
    seen = new Set(data.items.map((x) => x.token));
    $("wlUpd").textContent = data.pending ? `Scanning ${data.pending} more launch${data.pending > 1 ? "es" : ""}…` : "Updated " + new Date(data.updated * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  }
  async function loadWatch() {
    if (loading) return; loading = true;
    clearTimeout(timer);
    try { data = await get("/api/watch"); draw(); }
    catch (err) { if (!data) $("wlList").replaceChildren(el("li", "wl-empty", err.message)); }
    finally {
      loading = false;
      if (page() === "watch" && !document.hidden) timer = setTimeout(loadWatch, data && data.pending ? 4000 : 60000);
    }
  }
  document.querySelectorAll(".wl-filter button").forEach((b) => b.onclick = () => {
    filter = b.dataset.f; document.querySelectorAll(".wl-filter button").forEach((x) => x.setAttribute("aria-pressed", String(x === b))); draw();
  });

  /* ---------------- Holder dashboard ---------------- */
  const KINDS = [["kit", "Launch kits"], ["logo", "Logos"], ["chat", "Si Dev chats"], ["redo", "Rebuilds"], ["scan", "Token scans"]];
  function until(sec) { const h = Math.floor(sec / 3600), m = Math.floor(sec % 3600 / 60); return h ? `${h}h ${m}m` : `${m}m`; }
  function meter(label, v) {
    const left = Math.max(0, v.max - v.used);
    const d = el("div", "db-m" + (left ? "" : " empty"));
    d.append(el("small", "", label));
    const b = el("b", "", String(left)); b.append(el("span", "", " / " + v.max)); d.append(b);
    const bar = el("div", "wl-bar"); const i = el("i"); i.style.width = (v.max ? left / v.max * 100 : 0) + "%"; bar.append(i); d.append(bar);
    return d;
  }
  async function kitsHere() {
    try { if (window.orynxApp) return await window.orynxApp.allHistory(); } catch (_) {}
    return [];
  }
  function sitesHere() {
    try { return Object.values(JSON.parse(localStorage.getItem("orynx_sites") || "{}")).filter((x) => x && x.url); } catch (_) { return []; }
  }
  function openKit(d) {
    try { if (window.orynxApp) window.orynxApp.openData(d); localStorage.setItem("orynx_kit_v1", JSON.stringify({ ...d, t: Date.now() })); } catch (_) {}
    location.hash = "home";
    setTimeout(() => { const r = $("result"); if (r) r.scrollIntoView({ behavior: "auto", block: "start" }); }, 120);
  }
  async function connect(btn, msg) {
    if (!window.orynxApp) return;
    btn.disabled = true; msg.textContent = "";
    try { await window.orynxApp.connectWallet(); } catch (err) { msg.textContent = err.message || "Couldn't connect your wallet."; }
    btn.disabled = false;
    loadDash();
    const e = $("error"); if (e && e.classList.contains("show")) { msg.textContent = e.textContent; }
  }
  async function loadDash() {
    const body = $("dbBody"); if (!body) return;
    let me;
    try { me = await get("/api/me"); }
    catch (err) { body.replaceChildren(el("p", "db-err", err.message)); return; }
    const cards = [];
    // 1. who you are
    const id = el("div", "db-card");
    if (!me.gating) {
      id.append(el("h3", "", "Holder access opens when $ORYNX launches"), el("p", "", "Everyone gets the free limits until then."));
    } else if (!me.wallet) {
      id.append(el("h3", "", "Connect your wallet"), el("p", "", "Sign a free message to see your balance and unlock your perks. It never moves your funds."));
      const row = el("div", "db-connect"); const btn = el("button", "pill solid", "Connect wallet"); btn.type = "button";
      const msg = el("p", "db-err"); btn.onclick = () => connect(btn, msg); row.append(btn); id.append(row, msg);
    } else {
      const top = el("div", "db-id");
      const a = el("div"); a.append(el("small", "", "Wallet " + cut(me.wallet)), el("div", "bal", fmt(me.balance) + " $ORYNX"));
      const tag = el("span", "db-tag" + (me.holder ? " on" : ""), me.holder ? "✓ Holder" : "Not a holder yet");
      const grow = el("span", "grow");
      const out = el("button", "pill line", "Disconnect"); out.type = "button";
      out.onclick = async () => { try { await fetch("/api/wallet/logout", { method: "POST" }); } catch (_) {} if (window.orynxApp) window.orynxApp.loadQuota(); loadDash(); };
      top.append(a, tag, grow, out); id.append(top);
      if (!me.holder) {
        const need = el("div", "db-need"); const bar = el("div", "wl-bar"); const i = el("i"); i.style.width = Math.min(100, me.balance / me.min_hold * 100) + "%"; bar.append(i);
        need.append(bar, el("p", "", `Hold ${fmt(me.min_hold)} $ORYNX to unlock holder perks. You need ${fmt(Math.max(0, me.min_hold - me.balance))} more.`));
        if (me.token) { const buy = el("a", "pill solid", "Get $ORYNX on pons"); buy.href = "https://ponsfamily.com/launchpad/" + me.token; buy.target = "_blank"; buy.rel = "noopener"; buy.style.marginTop = "14px"; need.append(buy); }
        id.append(need);
      }
    }
    cards.push(id);
    // 2. what is left today
    const lt = el("div", "db-card");
    lt.append(el("h3", "", "Left today"), el("p", "", me.holder ? "Your holder limits." : "Free limits. Holders get more of each."));
    const grid = el("div", "db-grid"); KINDS.forEach(([k, label]) => me.left[k] && grid.append(meter(label, me.left[k]))); lt.append(grid);
    lt.append(el("p", "db-reset", `Resets in ${until(me.reset_in)}, at midnight Jakarta time.`));
    cards.push(lt);
    // 3. perks
    const pk = el("div", "db-card"); pk.append(el("h3", "", "Your perks"), el("p", "", me.holder ? "Everything below is unlocked for your wallet." : `Unlocked with ${fmt(me.min_hold)} $ORYNX in a connected wallet.`));
    const H = me.holder_limits, on = !!me.holder;
    const perks = [`${H.kit} launch kits a day (free: ${me.free.kit})`, "HQ logos in 2048 px", "Every logo style: mascot, pixel and minimal",
      "4 logo options every round instead of 2", "Clean 1080p videos without the Orynx watermark", `${H.chat} Si Dev chats a day (free: ${me.free.chat})`,
      `${H.scan} token scans a day (free: ${me.free.scan})`, "Early access to new tools as they ship"];
    const ul = el("ul", "db-perks"); perks.forEach((p) => { const li = el("li", on ? "on" : ""); li.append(el("i", "", on ? "✓" : "–"), el("span", "", p)); ul.append(li); }); pk.append(ul);
    cards.push(pk);
    // 4. kits on this device
    const kits = await kitsHere(), sites = sitesHere();
    const kc = el("div", "db-card"); kc.append(el("h3", "", "Your kits"), el("p", "", "Saved in this browser. Tap one to open it again."));
    if (kits.length) {
      const g = el("div", "db-kits");
      kits.slice(0, 12).forEach((d) => {
        const u = (d.kit && d.kit.options || [])[0] || {}; const l = (d.logos || [])[d.pick || 0] || (d.logos || [])[0];
        const b = el("button", "db-kit"); b.type = "button";
        b.append(l ? Object.assign(el("img"), { src: l.src, alt: "" }) : el("span", "ph"), el("b", "", u.name || "Untitled"), el("small", "", u.ticker ? "$" + u.ticker : ""));
        b.onclick = () => openKit(d); g.append(b);
      });
      kc.append(g);
    } else {
      const go = el("a", "pill solid", "Build your first kit"); go.href = "#build"; kc.append(el("p", "db-note", "No kits on this device yet."), go);
    }
    if (sites.length) {
      kc.append(el("h3", "", "Your mini websites")); kc.lastChild.style.marginTop = "22px";
      const row = el("div", "db-sites");
      sites.forEach((x) => { const a = el("a", "pill line", x.url.replace(/^https?:\/\//, "")); a.href = x.url; a.target = "_blank"; a.rel = "noopener"; row.append(a); });
      kc.append(row);
    }
    cards.push(kc);
    body.replaceChildren(...cards);
  }

  function route() {
    const p = page();
    if (p === "watch") loadWatch(); else clearTimeout(timer);
    if (p === "dash") loadDash();
  }
  addEventListener("hashchange", route);
  document.addEventListener("visibilitychange", () => { if (!document.hidden && page() === "watch") loadWatch(); });
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", route); else route();
})();
