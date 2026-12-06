// Live ticker under the header + Kit of the week on Home. Read-only: it only shows public numbers.
(() => {
  const $ = (id) => document.getElementById(id);
  const num = (n) => Number(n).toLocaleString("en-US", { maximumFractionDigits: 0 });
  const usd = (v) => !v ? null : v >= 1e6 ? "$" + (v / 1e6).toFixed(2) + "M" : v >= 1e3 ? "$" + (v / 1e3).toFixed(1) + "K" : "$" + v.toFixed(0);
  const price = (v) => {
    if (!v) return null;
    if (v >= 1) return "$" + v.toFixed(2);
    const z = Math.max(0, Math.floor(-Math.log10(v)) - 1);
    return "$" + v.toFixed(z + 4).replace(/0+$/, "");
  };
  const get = (u) => fetch(u, { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
  const NOT_HOME = ["examples", "community", "ideas", "token", "burn", "faq", "consult", "scan", "watch", "dash"];
  const onHome = () => !NOT_HOME.includes(decodeURIComponent(location.hash.slice(1)));

  /* ---------------- 1. Live ticker ---------------- */
  async function ticker() {
    const header = document.querySelector("header.nav"); if (!header || $("tick")) return;
    const [m, h, b] = await Promise.all([get("/api/market"), get("/api/holders"), get("/api/burn")]);
    const items = [];
    if (m && m.present && m.price) {
      const ch = typeof m.change24 === "number" ? m.change24 : null;
      items.push({ k: "$ORYNX", v: price(m.price), ch });
      if (usd(m.mcap)) items.push({ k: "Market cap", v: usd(m.mcap) });
      if (usd(m.volume24)) items.push({ k: "24h volume", v: usd(m.volume24) });
    }
    if (h && h.holders) items.push({ k: "Holders", v: num(h.holders) });
    if (b && b.active && b.burned) items.push({ k: "Burned", v: b.percent >= 0.01 ? b.percent.toFixed(2) + "% of supply" : num(b.burned) });
    if (items.length < 2) return;
    items.push(m && m.chain && m.chain !== "robinhood" ? { k: m.chain_label || "BNB Chain", v: "Live on " + (m.pad || "Flap") } : { k: "Robinhood Chain", v: "Graduated on pons" });

    const bar = document.createElement("div");
    bar.className = "tick"; bar.id = "tick"; bar.setAttribute("role", "region"); bar.setAttribute("aria-label", "$ORYNX live numbers");
    const row = () => {
      const r = document.createElement("div"); r.className = "tick-row";
      items.forEach((it) => {
        const s = document.createElement("span"); s.className = "tick-it";
        const k = document.createElement("small"); k.textContent = it.k;
        const v = document.createElement("b"); v.textContent = it.v;
        s.append(k, v);
        if (it.ch !== null && it.ch !== undefined) {
          const c = document.createElement("em"); c.className = it.ch >= 0 ? "up" : "down";
          c.textContent = (it.ch >= 0 ? "+" : "") + it.ch.toFixed(2) + "%"; s.append(c);
        }
        r.append(s);
      });
      return r;
    };
    const track = document.createElement("div"); track.className = "tick-track";
    const a = row(); track.append(a);
    if (!still) { const copy = row(); copy.setAttribute("aria-hidden", "true"); track.append(copy); track.classList.add("run"); }
    const buy = document.createElement("a"); buy.className = "tick-buy"; buy.href = "#ca"; buy.textContent = "Buy";
    buy.addEventListener("click", (e) => {
      const ca = $("ca"); if (!ca || !onHome()) return;
      e.preventDefault(); ca.scrollIntoView({ behavior: still ? "auto" : "smooth", block: "start" });
    });
    bar.append(track, buy);
    header.insertAdjacentElement("afterend", bar);
    // speed: about 40px per second whatever the length
    requestAnimationFrame(() => { track.style.setProperty("--dur", Math.max(18, a.scrollWidth / 40) + "s"); });
  }

  /* ---------------- 2. Kit of the week ---------------- */
  async function kitOfWeek() {
    if ($("kotw")) return;
    const g = await get("/api/gallery"); if (!g || !g.active) return;
    const isOrynx = (it) => (it.ticker || "").toUpperCase().replace("$", "") === "ORYNX";
    let ranked = (g.top || []).filter((it) => !isOrynx(it) && it.likes >= 1);
    if (!ranked.length) {
      const week = Date.now() / 1000 - 7 * 86400;
      ranked = (g.items || []).filter((it) => !isOrynx(it) && (it.t || 0) > week && it.likes >= 1).sort((x, y) => y.likes - x.likes || (y.t || 0) - (x.t || 0));
    }
    if (!ranked.length) return;
    const win = ranked[0], rest = ranked.slice(1, 4);
    const sec = document.createElement("section");
    sec.className = "band kotw"; sec.id = "kotw"; sec.dataset.page = "home"; sec.hidden = !onHome();
    sec.setAttribute("aria-labelledby", "kotw-h");
    sec.innerHTML = `<div class="shell"><div class="kotw-card">
      <div class="kotw-art"><span class="kotw-ring"></span><img id="kotwImg" alt="" width="200" height="200"></div>
      <div class="kotw-body">
        <span class="kotw-badge"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M7 4h10v3a5 5 0 0 1-10 0z"/><path d="M7 5H4v1a3 3 0 0 0 3 3M17 5h3v1a3 3 0 0 1-3 3M12 12v4M8.5 20h7M10 16h4v4h-4z"/></svg>Kit of the week</span>
        <h2 id="kotw-h"><span id="kotwName"></span> <code id="kotwTk"></code></h2>
        <p class="kotw-tag" id="kotwTag"></p>
        <p class="kotw-why">Picked by the community: the kit with the most likes this week.</p>
        <div class="kotw-acts">
          <button type="button" class="pill solid kotw-like" id="kotwLike" aria-pressed="false"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z"/></svg><span id="kotwLikes"></span></button>
          <a class="pill line" id="kotwOpen">Open kit page</a>
          <a class="pill line" id="kotwX" target="_blank" rel="noopener">Share on X</a>
        </div>
        <p class="kotw-msg" id="kotwMsg" hidden></p>
      </div></div>
      <div class="kotw-next" id="kotwNext" hidden><small>Also climbing this week</small><div class="kotw-list" id="kotwList"></div><a class="kotw-all" href="#community">Vote in the gallery</a></div>
    </div>`;
    const ref = $("flip") || $("launchpage");
    if (!ref) return;
    ref.insertAdjacentElement("beforebegin", sec);
    $("kotwImg").src = `/api/gallery/logo/${win.id}`; $("kotwImg").alt = `${win.name} logo`;
    $("kotwName").textContent = win.name; $("kotwTk").textContent = win.ticker ? "$" + win.ticker : "";
    $("kotwTag").textContent = win.tagline || "";
    const setLikes = (n, done) => { $("kotwLikes").textContent = `${done ? "Liked" : "Like"} · ${num(n)}`; };
    setLikes(win.likes);
    $("kotwOpen").href = `/k/${win.id}`;
    const url = `${location.origin}/k/${win.id}`;
    $("kotwX").href = "https://x.com/intent/post?text=" + encodeURIComponent(`${win.name}${win.ticker ? " $" + win.ticker : ""} is the Orynx Kit of the week on Robinhood Chain.\n\n${win.tagline || ""}\n\n${url}`);
    $("kotwLike").addEventListener("click", async () => {
      const btn = $("kotwLike"), msg = $("kotwMsg"); btn.disabled = true; msg.hidden = true;
      try {
        const r = await fetch("/api/gallery/like", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ id: win.id }) });
        const d = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(typeof d.detail === "string" ? d.detail : "Couldn't save that like. Try again.");
        setLikes(typeof d.likes === "number" ? d.likes : win.likes + 1, true); btn.setAttribute("aria-pressed", "true");
        msg.textContent = d.already ? "You already liked this one." : "Liked. Thanks for voting."; msg.className = "kotw-msg ok"; msg.hidden = false;
      } catch (err) { msg.textContent = err.message; msg.className = "kotw-msg"; msg.hidden = false; btn.disabled = false; }
    });
    if (rest.length) {
      $("kotwList").replaceChildren(...rest.map((it, i) => {
        const a = document.createElement("a"); a.className = "kotw-mini"; a.href = `/k/${it.id}`;
        const n = document.createElement("i"); n.textContent = String(i + 2);
        const img = document.createElement("img"); img.loading = "lazy"; img.alt = ""; img.src = `/api/gallery/logo/${it.id}`;
        const d = document.createElement("span"); const b = document.createElement("b"); b.textContent = it.name;
        const s = document.createElement("small"); s.textContent = `${num(it.likes)} ${it.likes === 1 ? "like" : "likes"}`;
        d.append(b, s); a.append(n, img, d); return a;
      }));
      $("kotwNext").hidden = false;
    }
  }

  const go = () => { ticker(); kitOfWeek(); };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", go); else go();
})();
