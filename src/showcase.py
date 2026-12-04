"""
Showcase layer: the launch page / mini website section on the home page.
"""

from fastapi import Request
from fastapi.responses import Response

import launch_page as _lv
from launch_page import *  # noqa: F401,F403


def __getattr__(name):
    return getattr(_lv, name)


# ---------------------------------------------------------------------------
# HOME PAGE: launch page showcase section (mini website)
# ---------------------------------------------------------------------------
LOGO_FROG = ('<svg viewBox="0 0 512 512" aria-hidden="true"><rect width="512" height="512" fill="#1b1f4b"/><circle cx="392" cy="118" r="44" fill="#ffe27a"/><circle cx="410" cy="104" r="40" fill="#1b1f4b"/>'
             '<ellipse cx="256" cy="330" rx="170" ry="120" fill="#5fcf6b" stroke="#111" stroke-width="12"/><circle cx="186" cy="214" r="58" fill="#5fcf6b" stroke="#111" stroke-width="12"/>'
             '<circle cx="326" cy="214" r="58" fill="#5fcf6b" stroke="#111" stroke-width="12"/><circle cx="186" cy="214" r="26" fill="#fff"/><circle cx="326" cy="214" r="26" fill="#fff"/>'
             '<rect x="168" y="208" width="36" height="12" rx="6" fill="#111"/><rect x="308" y="208" width="36" height="12" rx="6" fill="#111"/>'
             '<path d="M190 350 Q256 390 322 350" fill="none" stroke="#111" stroke-width="12" stroke-linecap="round"/></svg>')

SHOWCASE = """
<style>
.lps{border-top:1px solid var(--rule-d)}
.lps-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.05fr);gap:56px;align-items:center}
.lps-new{display:inline-flex;align-items:center;gap:8px;font-size:13px;font-weight:600;color:#d8ffd8;border:1px solid #1f3b22;background:#0b1a0d;border-radius:999px;padding:5px 12px;margin-bottom:14px}
.lps-new i{width:8px;height:8px;border-radius:50%;background:#4ade80;box-shadow:0 0 10px #4ade80;animation:pulse 2s ease-in-out infinite}
.lps h2{margin:0 0 12px}
.lps-lede{margin:0 0 22px;color:var(--graphite);max-width:48ch}
.lps-pts{list-style:none;margin:0 0 26px;padding:0;border-top:1px solid var(--rule-d)}
.lps-pts li{display:grid;grid-template-columns:28px 1fr;gap:10px;padding:14px 0;border-bottom:1px solid var(--rule-d)}
.lps-pts b{display:block;font-weight:600}.lps-pts span{color:var(--graphite);font-size:15px}
.lps-pts .n{font-family:var(--display);font-size:13px;color:var(--graphite);padding-top:3px}
.lps-acts{display:flex;gap:10px;flex-wrap:wrap}
.lps-phone{position:relative;border:1px solid #2c2c2c;border-radius:26px;overflow:hidden;background:#000;box-shadow:0 40px 140px -50px rgba(255,255,255,.4)}
.lps-bar{display:flex;align-items:center;gap:8px;padding:12px 16px;border-bottom:1px solid #1c1c1c;background:#0a0a0a}
.lps-bar i{width:10px;height:10px;border-radius:50%;background:#2a2a2a}
.lps-url{flex:1;text-align:center;font-size:12px;color:var(--graphite);background:#111;border-radius:999px;padding:5px 12px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.lps-ex{flex:none;font:600 11px var(--body);background:#fff;color:#000;border-radius:999px;padding:3px 9px}
.lps-body{padding:22px;display:grid;gap:14px;background:radial-gradient(ellipse 70% 50% at 50% 0%,rgba(255,255,255,.08),transparent 70%)}
.lps-top{display:flex;gap:16px;align-items:center}
.lps-top svg{width:84px;height:84px;border-radius:24%;flex:none;border:1px solid #2c2c2c}
.lps-chips{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:6px}
.lps-chips span{font-size:11px;border:1px solid #333;border-radius:999px;padding:2px 9px;color:#bdbdbd}
.lps-chips .on{border-color:#1f3b22;color:#d8ffd8;background:#0b1a0d}
.lps-top b{display:block;font-family:var(--display);font-weight:400;font-size:22px;line-height:1.2}
.lps-top code{font:600 13px var(--body);color:var(--graphite);letter-spacing:.06em}
.lps-tag{margin:0;font-size:16px}
.lps-ca{display:flex;gap:8px;align-items:center;border:1px solid #2a2a2a;border-radius:12px;padding:7px 7px 7px 12px;background:#050505}
.lps-ca code{flex:1;font:13px ui-monospace,Menlo,monospace;color:#ddd;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.lps-ca span{font:600 12px var(--body);border:1px solid #333;border-radius:999px;padding:4px 10px}
.lps-btns{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.lps-btns span{display:flex;align-items:center;justify-content:center;min-height:38px;border-radius:999px;font:600 13px var(--body);border:1px solid #333}
.lps-btns .s{background:#fff;color:#000;border-color:#fff}
.lps-soc{display:flex;gap:6px;flex-wrap:wrap}
.lps-soc span{font-size:12px;border:1px solid #333;border-radius:999px;padding:4px 10px;color:#ddd}
.lps-about{border:1px solid #1c1c1c;border-radius:12px;padding:12px 14px;font-size:13px;color:#bdbdbd}
.lps-about b{display:block;color:#fff;font-size:13px;margin-bottom:4px}
.lps-live{margin-top:56px}
.lps-live[hidden]{display:none}
.lps-cards{display:grid;grid-template-columns:repeat(auto-fill,minmax(240px,1fr));gap:12px}
.lps-card{display:flex;gap:12px;align-items:center;border:1px solid var(--rule-d);border-radius:16px;padding:12px;background:#070707;text-decoration:none;transition:border-color .2s}
.lps-card:hover{border-color:#4a4a4a}
.lps-card img{width:52px;height:52px;border-radius:13px;object-fit:cover;flex:none;background:#151515}
.lps-card b{display:block;font-size:15px}.lps-card small{color:var(--graphite);font-size:12px}
@media (max-width:900px){.lps-grid{grid-template-columns:1fr;gap:36px}}
@media (max-width:560px){.lps-body{padding:16px}.lps-top svg{width:68px;height:68px}}
.lps-demo>input{position:absolute;opacity:0;pointer-events:none}
.lps-tabs{display:inline-flex;padding:4px;margin:0 0 14px;border:1px solid var(--rule-d);border-radius:999px;background:var(--raise)}
.lps-tabs label{font:600 13px var(--body);color:var(--graphite);padding:8px 14px;border-radius:999px;cursor:pointer}
#lpsT1:checked~.lps-tabs label[for=lpsT1],#lpsT2:checked~.lps-tabs label[for=lpsT2]{background:var(--paper);color:var(--ink)}
#lpsT1:checked~.lps-p2,#lpsT2:checked~.lps-p1{display:none}
.lps-top img{width:84px;height:84px;border-radius:24%;flex:none;border:1px solid #2c2c2c;object-fit:cover;background:#151515}
.lps-soon{border:1px dashed #333;border-radius:12px;padding:12px 14px;font-size:13px;color:#bdbdbd}
@media (max-width:560px){.lps-top img{width:68px;height:68px}.lps-tabs{display:flex}.lps-tabs label{flex:1;text-align:center;padding:8px 6px;font-size:12px}}
.tk-wrap{perspective:1000px;padding:6px 0}
.tk{--rx:0deg;--ry:0deg;--gx:30%;--gy:0%;position:relative;display:grid;gap:14px;padding:22px;border-radius:28px;color:#fff;transform-style:preserve-3d;transform:rotateX(var(--rx)) rotateY(var(--ry));transition:transform .6s cubic-bezier(.2,.8,.2,1);background:radial-gradient(110% 80% at 0% 0%,rgba(74,222,128,.16),transparent 55%),linear-gradient(165deg,#161616,#050505 70%);border:1px solid rgba(255,255,255,.12);box-shadow:inset 0 1px 0 rgba(255,255,255,.14),0 50px 90px -50px #000,0 30px 100px -50px rgba(74,222,128,.5);will-change:transform}
.tk.tilting{transition:transform .12s linear}
.tk-glare{position:absolute;inset:0;border-radius:inherit;pointer-events:none;background:radial-gradient(circle at var(--gx) var(--gy),rgba(255,255,255,.2),transparent 50%);mix-blend-mode:screen;transform:translateZ(2px)}
.tk-top{display:flex;gap:14px;align-items:center;transform:translateZ(46px)}
.tk-top svg,.tk-top img{width:72px;height:72px;border-radius:22px;flex:none;border:1px solid rgba(255,255,255,.14);object-fit:cover;background:#151515;box-shadow:0 18px 30px -12px rgba(0,0,0,.9)}
.tk-id{flex:1;min-width:0}
.tk-id b{display:block;font-family:var(--display);font-weight:400;font-size:24px;line-height:1.15}
.tk-id code{font:600 13px var(--body);color:#9a9a9a;letter-spacing:.06em}
.tk-st{align-self:flex-start;display:inline-flex;align-items:center;gap:6px;font:600 12px var(--body);padding:5px 10px;border-radius:999px;border:1px solid #333;color:#ccc}
.tk-st i{width:7px;height:7px;border-radius:50%;background:#777}
.tk-st.on{border-color:rgba(74,222,128,.4);color:#d8ffd8;background:rgba(74,222,128,.08)}
.tk-st.on i{background:#4ade80;box-shadow:0 0 8px #4ade80}
.tk-tag{margin:0;font-size:16px;color:#eee;transform:translateZ(24px)}
.tk-ca{display:flex;align-items:center;gap:8px;padding:7px 7px 7px 14px;border-radius:14px;background:rgba(255,255,255,.05);border:1px solid rgba(255,255,255,.1);transform:translateZ(18px)}
.tk-ca code{flex:1;font:13px ui-monospace,Menlo,monospace;color:#ddd}
.tk-ca span{font:600 12px var(--body);padding:5px 12px;border-radius:999px;background:rgba(255,255,255,.1)}
.tk-ca.soon{border-style:dashed}.tk-ca.soon code{color:#999;font-family:var(--body);padding:5px 0}
.tk-buy{display:flex;align-items:center;justify-content:center;min-height:48px;border-radius:999px;background:#fff;color:#000;font:600 15px var(--body);transform:translateZ(34px);box-shadow:0 16px 30px -14px rgba(255,255,255,.5)}
.tk-buy.off{background:rgba(255,255,255,.08);color:#bbb;box-shadow:none;border:1px solid rgba(255,255,255,.12)}
.tk-foot{display:flex;align-items:center;justify-content:space-between;gap:10px;font-size:12px;color:#8a8a8a;transform:translateZ(10px)}
.tk-foot>span:first-child{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.tk-soc{display:flex;gap:6px}
.tk-soc svg{width:30px;height:30px;padding:7px;border-radius:50%;border:1px solid rgba(255,255,255,.14);color:#ddd}
.tk-note{margin:12px 0 0;text-align:center;font-size:12.5px;color:var(--graphite)}
#lpsT1:checked~.lps-p2,#lpsT2:checked~.lps-p1{display:none}
@media (max-width:560px){.tk{padding:18px;gap:12px;border-radius:24px}.tk-top svg,.tk-top img{width:60px;height:60px;border-radius:18px}.tk-id b{font-size:21px}}
@media (prefers-reduced-motion:reduce){.tk{transform:none!important}}
</style>
<section class="band lps" id="launchpage" data-page="home">
  <div class="shell">
    <div class="lps-grid">
      <div>
        <span class="lps-new"><i></i>New on Orynx</span>
        <h2>Every kit gets its own launch page</h2>
        <p class="lps-lede">Launched on pons? Paste your contract address and your kit turns into a mini website for your token. One link to pin on X, drop in Telegram and share everywhere.</p>
        <ul class="lps-pts">
          <li><span class="n">01</span><div><b>Buy on pons in one tap</b><span>Your CA with a copy button, plus buy and explorer links.</span></div></li>
          <li><span class="n">02</span><div><b>Checked on-chain</b><span>We read the token on Robinhood Chain and flag a ticker that doesn't match.</span></div></li>
          <li><span class="n">03</span><div><b>Your story and socials</b><span>Logo, tagline, description, features or lore, X, Telegram and website.</span></div></li>
          <li><span class="n">04</span><div><b>Free, and live in the gallery</b><span>Launched kits get a Live on pons badge in the community gallery.</span></div></li>
        </ul>
        <div class="lps-acts"><a class="pill solid" href="#build">Build a kit</a><a class="pill line" href="#community">See community kits</a></div>
      </div>
      <div class="lps-demo">
        <input type="radio" name="lpsTab" id="lpsT1" checked><input type="radio" name="lpsTab" id="lpsT2">
        <div class="lps-tabs" role="tablist"><label for="lpsT1">Meme coin, live</label><label for="lpsT2">AI project, soon</label></div>
        <div class="tk-wrap lps-p1">
          <div class="tk" data-tilt aria-label="Example launch page for a meme coin">
            <i class="tk-glare" aria-hidden="true"></i>
            <div class="tk-top">""" + LOGO_FROG + """<div class="tk-id"><b>Night Frog</b><code>$NFROG</code></div><span class="tk-st on"><i></i>Live</span></div>
            <p class="tk-tag">Only trades at 3am. Never misses.</p>
            <div class="tk-ca"><code>0x3a7f…e91c</code><span>Copy</span></div>
            <div class="tk-buy">Buy on pons</div>
            <div class="tk-foot"><span>orynxai.xyz/k/night-frog</span><span class="tk-soc"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4l16 16M20 4L4 20" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 4L3 11l6 2 2 6 3-4 5 4z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg><svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.8"/><path d="M3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18" fill="none" stroke="currentColor" stroke-width="1.6"/></svg></span></div>
          </div>
          <p class="tk-note">Example launch page. Tilt it.</p>
        </div>
        <div class="tk-wrap lps-p2">
          <div class="tk" data-tilt aria-label="Example launch page for an AI project">
            <i class="tk-glare" aria-hidden="true"></i>
            <div class="tk-top"><img src="/api/gallery/logo/27aa7e70067c" alt="Clause logo" loading="lazy"><div class="tk-id"><b>Clause</b><code>$CLAUSE</code></div><span class="tk-st"><i></i>Soon</span></div>
            <p class="tk-tag">Read the contract before it reads your wallet.</p>
            <div class="tk-ca soon"><code>CA appears at launch</code></div>
            <div class="tk-buy off">Opens on pons at launch</div>
            <div class="tk-foot"><span>orynxai.xyz/k/27aa7e70067c</span><span class="tk-soc"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 4l16 16M20 4L4 20" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"/></svg><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 4L3 11l6 2 2 6 3-4 5 4z" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg></span></div>
          </div>
          <p class="tk-note">Example launch page. Tilt it.</p>
        </div>
      </div>
    </div>
    <div class="lps-live" id="lpsLive" hidden>
      <div class="ex-head"><div><span class="ca-live"><i></i>Live now</span><h2>Launch pages from the community</h2><p>Tokens that launched on pons with an Orynx kit.</p></div></div>
      <div class="lps-cards" id="lpsCards"></div>
    </div>
  </div>
</section>
"""

KITLIST_NEW = '<li><b>Launch page</b><span>Once you are live on pons, your kit becomes a mini website for your token: CA, buy button, socials and story in one link.</span></li>'


# Extra script: show launch pages that are already live on the home page
SHOWCASE_JS = r"""
// 3b) Home page: list of launch pages that are live
async function showcaseLive() {
  const box = document.getElementById("lpsCards"); if (!box || !live.size) return;
  try {
    const g = await (await fetch("/api/gallery")).json();
    const entries = [...(g.items || []), ...(g.top || [])];
    const already = new Set();
    const card = entries.filter((it) => live.has(it.id) && !already.has(it.id) && already.add(it.id)).slice(0, 8).map((it) => {
      const a = document.createElement("a"); a.className = "lps-card"; a.href = `/k/${it.id}`;
      const img = document.createElement("img"); img.loading = "lazy"; img.alt = ""; img.src = `/api/gallery/logo/${it.id}`;
      const d = document.createElement("div"); const b = document.createElement("b"); b.textContent = it.name;
      const sm = document.createElement("small"); sm.textContent = (it.ticker ? "$" + it.ticker + " · " : "") + "Live on pons";
      d.append(b, sm); a.append(img, d); return a;
    });
    if (card.length) { box.replaceChildren(...card); document.getElementById("lpsLive").hidden = false; }
  } catch (_) {}
}
"""

_lv.VERSION_JS = "2"
_lv.JS = _lv.JS.replace("badge();\n  new MutationObserver", "badge(); showcaseLive();\n  new MutationObserver", 1).replace(
    "// 4) /k/<id> page: launch page editor", SHOWCASE_JS.strip() + "\n\n// 4) /k/<id> page: launch page editor", 1)


def _install_showcase(app):
    @app.middleware("http")
    async def showcase_launch(request: Request, call_next):
        resp = await call_next(request)
        if (request.url.path not in ("/", "/index.html") or request.method != "GET" or resp.status_code != 200
                or resp.headers.get("content-encoding") or "html" not in resp.headers.get("content-type", "")):
            return resp
        body = await _lv._read_body(resp)
        try:
            body = body.replace(b"/launch.js?v=1", b"/launch.js?v=2")
            if b'id="launchpage"' not in body:
                marker = b"  <!-- launch page showcase is inserted above this line by showcase.py -->"
                if marker in body:
                    body = body.replace(marker, SHOWCASE.encode() + b"\n" + marker, 1)
                else:
                    body = body.replace(b'<section class="band hq" id="hq"', SHOWCASE.encode() + b'\n  <section class="band hq" id="hq"', 1)
                if KITLIST_NEW.encode() not in body:
                  body = body.replace(b"</ul>\n    </div>\n  </section>\n\n  <section class=\"light band\" id=\"token\"",
                                    KITLIST_NEW.encode() + b"\n      </ul>\n    </div>\n  </section>\n\n  <section class=\"light band\" id=\"token\"", 1)
        except Exception:
            pass
        return _lv._response_new(resp, body)


def install(app, g):
    result = _lv.install(app, g)
    try:
        _install_showcase(app)
    except Exception:
        pass
    return result
