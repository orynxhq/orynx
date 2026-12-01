"""Tools a project gets with its Orynx mini site.

1. A scanner widget in the project's own colors: a Scanner page on the mini site,
   /embed/scan/{slug} for any other website, and /embed.js that sizes the frame.
2. A Telegram scanner bot. The dev makes a bot with @BotFather, pastes its API token
   into the Orynx builder, and Orynx runs it: /scan, pasted addresses, /ca, /price.
   Si Dev writes the bot's profile text. Tokens are encrypted at rest.

Installed from features.py via install(app, g), after scanner, share_scan and features_core.
"""

import asyncio
import base64
import hashlib
import hmac
import html as _h
import json
import os
import re
import secrets
import time

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

ADDR = re.compile(r"0x[0-9a-fA-F]{40}")
TG_TOKEN = re.compile(r"\d{5,14}:[A-Za-z0-9_-]{30,60}")
SCANS_PER_MIN = 6

EMBED_JS = """(function(){if(window.__orxEmbed)return;window.__orxEmbed=1;
window.addEventListener('message',function(e){var d=e.data;if(!d||typeof d.orynxScanH!=='number')return;
document.querySelectorAll('iframe[src*="/embed/scan/"]').forEach(function(f){if(f.contentWindow===e.source)f.style.height=Math.max(380,Math.min(4000,d.orynxScanH))+'px'})});})();"""


def install(app, g):
    redis, log = g["_redis"], g["log"]
    SITE = g["SITE"]
    TG_API = (os.getenv("TG_API") or "https://api.telegram.org").rstrip("/")
    esc = _h.escape

    # ------------------------------------------------------------------ helpers
    def _fernet():
        from cryptography.fernet import Fernet
        key = base64.urlsafe_b64encode(hashlib.sha256(g["KEY_SESSION"] + b":tgbot").digest())
        return Fernet(key)

    def seal(tok: str) -> str:
        return _fernet().encrypt(tok.encode()).decode()

    def unseal(blob: str) -> str:
        return _fernet().decrypt(blob.encode()).decode()

    async def site_auth(slug: str, key: str) -> dict:
        slug = (slug or "").lower()
        s = await g["get_site"](slug) if re.fullmatch(r"[a-z0-9-]{1,24}", slug) else None
        if not s:
            raise HTTPException(404, "That mini site doesn't exist.")
        raw = await redis("GET", f"orynx:site:{slug}")
        info = json.loads(raw) if raw else {}
        if not key or not info.get("kh") or not hmac.compare_digest(hashlib.sha256(key.encode()).hexdigest(), info["kh"]):
            raise HTTPException(403, "Only the creator of this site can change its bot. Open the builder on the device you published from.")
        return s

    def colors(s: dict) -> dict:
        return g["site_colors"](s.get("theme", "night"), s.get("basic", "#111111"), s.get("accent", "#ffffff"))

    async def tg(token: str, method: str, **params):
        async with httpx.AsyncClient(timeout=20) as c:
            r = await c.post(f"{TG_API}/bot{token}/{method}", json=params)
        try:
            d = r.json()
        except Exception:
            d = {"ok": False, "description": f"HTTP {r.status_code}"}
        if not d.get("ok"):
            raise RuntimeError(d.get("description") or "Telegram error")
        return d.get("result")

    async def bot_of_site(slug: str) -> dict | None:
        try:
            bid = await redis("GET", f"orynx:site:tgbot:{slug}")
            if not bid:
                return None
            raw = await redis("GET", f"orynx:tgbot:{bid}")
            return json.loads(raw) if raw else None
        except Exception:
            return None

    g["bot_of_site"] = bot_of_site
    g["esc"] = esc
    g["unseal_bot"] = unseal
    g["tg_call"] = tg

    # ------------------------------------------------------------------ 1. scanner widget
    @app.get("/embed.js", include_in_schema=False)
    async def embed_js():
        return Response(EMBED_JS, media_type="application/javascript; charset=utf-8",
                        headers={"Cache-Control": "public, max-age=3600", "Access-Control-Allow-Origin": "*"})

    @app.get("/embed/scan/{slug}", include_in_schema=False)
    async def embed_scan(slug: str):
        slug = slug.lower()
        s = await g["get_site"](slug) if re.fullmatch(r"[a-z0-9-]{1,24}", slug) else None
        if not s:
            raise HTTPException(404, "This mini site doesn't exist.")
        c = colors(s)
        t = g["site_theme"].get(s.get("theme"), g["site_theme"]["night"])
        tk = f"${s['ticker']}" if s.get("ticker") else s["name"]
        bot = await bot_of_site(slug)
        page = (WIDGET.replace("{{NAME}}", esc(s["name"])).replace("{{TK}}", esc(tk)).replace("{{PATH}}", f"/s/{slug}")
                .replace("{{CA}}", s.get("ca") or "").replace("{{FONT}}", t["font"]).replace("{{DISP}}", t["disp"]).replace("{{BODY}}", t["body"])
                .replace("{{RADIUS}}", t["radius"]).replace("{{BOT}}", esc(bot["username"]) if bot else "").replace("{{SITE_URL}}", f"{SITE}/s/{slug}"))
        for k in ("BG", "INK", "MUTED", "CARD", "LINE", "ACC", "ACC_INK"):
            page = page.replace("{{" + k + "}}", c[k])
        # this page is meant to be framed by the project's own website
        return Response(page, media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "public, max-age=60, s-maxage=60", "Content-Security-Policy": "frame-ancestors *"})

    # ------------------------------------------------------------------ 2. Telegram bot
    class BotConnect(BaseModel):
        slug: str = Field(min_length=1, max_length=24)
        key: str = Field(min_length=8, max_length=200)
        token: str = Field(default="", max_length=80)
        auto: bool = True

    class BotOwner(BaseModel):
        slug: str = Field(min_length=1, max_length=24)
        key: str = Field(min_length=8, max_length=200)

    async def profile_text(s: dict) -> tuple[str, str]:
        """Si Dev writes the bot's profile: a short line and a longer intro."""
        tk = f"${s['ticker']}" if s.get("ticker") else s["name"]
        short = f"Scan any Robinhood Chain token before you buy. By {s['name']}."
        long = (f"{s['name']} scanner bot. Send any Robinhood Chain token address and get a risk score, red flags "
                f"and a holder bubble map in seconds. /ca shows the official {tk} contract.")
        if g.get("client_ai"):
            try:
                ans = await g["ask_ai"](g["MODEL_TEXT"],
                    "You are Si Dev from Orynx. Write a Telegram bot profile for a crypto project's token scanner bot. "
                    "Reply with JSON only: {\"short\": max 110 chars, \"long\": max 480 chars}. Plain English, no hashtags, "
                    "no price promises, no emojis except at most one. Say what the bot does: scans token addresses on Robinhood Chain "
                    "for risk, flags and holder spread, and shares the project's official contract with /ca.",
                    json.dumps({"name": s["name"], "ticker": s.get("ticker", ""), "tagline": s.get("tagline", "")}), 300, timeout=25)
                m = re.search(r"\{.*\}", ans, re.S)
                d = json.loads(m.group(0)) if m else {}
                if 20 <= len(d.get("short", "")) <= 120:
                    short = d["short"][:120]
                if 60 <= len(d.get("long", "")) <= 512:
                    long = d["long"][:512]
            except Exception as err:
                log.warning("Bot profile text failed: %s", err)
        return short, long

    @app.post("/api/tgbot/connect")
    async def tgbot_connect(data: BotConnect):
        s = await site_auth(data.slug, data.key)
        slug = data.slug.lower()
        cur = await bot_of_site(slug)
        token = data.token.strip()
        if not token and cur:  # just changing settings
            cur["auto"] = bool(data.auto)
            await redis("SET", f"orynx:tgbot:{cur['id']}", json.dumps(cur))
            return {"ok": True, "username": cur["username"], "auto": cur["auto"]}
        if not TG_TOKEN.fullmatch(token):
            raise HTTPException(400, "That doesn't look like a BotFather token. It looks like 123456789:AAH… with a colon in the middle.")
        try:
            me = await tg(token, "getMe")
        except Exception:
            raise HTTPException(400, "Telegram didn't accept that token. Copy it again from @BotFather (or send /token there to get it).")
        if not me.get("is_bot"):
            raise HTTPException(400, "That token isn't for a bot.")
        bid = str(me["id"])
        other = await redis("GET", f"orynx:tgbot:{bid}")
        if other and json.loads(other).get("slug") != slug:
            raise HTTPException(409, "This bot is already connected to another Orynx site. Make a new bot with @BotFather.")
        secret = secrets.token_urlsafe(24)
        try:
            await tg(token, "setWebhook", url=f"{SITE}/tg/{bid}", secret_token=secret,
                     allowed_updates=["message"], drop_pending_updates=True)
            await tg(token, "setMyCommands", commands=[
                {"command": "scan", "description": "Scan a token address"},
                {"command": "ca", "description": f"Official {('$' + s['ticker']) if s.get('ticker') else s['name']} contract"},
                {"command": "price", "description": "Live price"}] + list(g.get("bot_commands_extra", [])) + [
                {"command": "help", "description": "How to use this bot"}])
        except Exception as err:
            raise HTTPException(502, f"Telegram refused the setup: {err}. Try again in a minute.")
        short, long = await profile_text(s)
        for method, kw in (("setMyShortDescription", {"short_description": short}), ("setMyDescription", {"description": long})):
            try:
                await tg(token, method, **kw)
            except Exception:
                pass
        if cur and cur["id"] != bid:  # replacing an older bot: switch it off
            try:
                await tg(unseal(cur["tok"]), "deleteWebhook")
            except Exception:
                pass
            await redis("DEL", f"orynx:tgbot:{cur['id']}")
            await redis("SREM", "orynx:tgbots", cur["id"])
        rec = {"id": bid, "slug": slug, "username": me.get("username", ""), "tok": seal(token), "secret": secret,
               "auto": bool(data.auto), "t": int(time.time()), "alerts": (cur or {}).get("alerts", {}) if cur and cur["id"] == bid else {}}
        await redis("SET", f"orynx:tgbot:{bid}", json.dumps(rec))
        await redis("SET", f"orynx:site:tgbot:{slug}", bid)
        await redis("SADD", "orynx:tgbots", bid)
        return {"ok": True, "username": rec["username"], "auto": rec["auto"], "short": short}

    @app.post("/api/tgbot/status")
    async def tgbot_status(data: BotOwner):
        await site_auth(data.slug, data.key)
        b = await bot_of_site(data.slug.lower())
        if not b:
            return {"connected": False}
        return {"connected": True, "username": b["username"], "auto": b.get("auto", True), "scans": int(b.get("scans", 0))}

    @app.post("/api/tgbot/disconnect")
    async def tgbot_disconnect(data: BotOwner):
        await site_auth(data.slug, data.key)
        slug = data.slug.lower()
        b = await bot_of_site(slug)
        if b:
            try:
                await tg(unseal(b["tok"]), "deleteWebhook", drop_pending_updates=True)
            except Exception:
                pass
            await redis("DEL", f"orynx:tgbot:{b['id']}")
            await redis("SREM", "orynx:tgbots", b["id"])
        await redis("DEL", f"orynx:site:tgbot:{slug}")
        return {"ok": True}

    # ---- the bot itself
    VERD = {"low": ("🟢", "Low risk"), "medium": ("🟡", "Caution"), "high": ("🔴", "High risk")}

    def report_text(r: dict) -> str:
        dot, word = VERD.get(r["verdict"], ("⚪", r["verdict"]))
        name = esc(r.get("name") or "Token") + (f" ${esc(r['symbol'])}" if r.get("symbol") else "")
        lines = [f"<b>{name}</b>", f"{dot} <b>{word}</b> · risk score <b>{r['score']}/100</b>", ""]
        icon = {"red": "🔴", "amber": "🟡", "green": "🟢"}
        for f in r.get("flags", [])[:6]:
            lines.append(f"{icon.get(f['level'], '•')} {esc(f['title'])}")
        h = (r.get("facts") or {}).get("holders") or {}
        if h:
            lines += ["", f"Holders {h.get('count', 0)} · top 10 hold {h.get('top10', 0):.1f}%" +
                      (f" · liquidity {h['liquidity_pct']}%" if h.get("liquidity_pct") else "")]
        lines += ["", f"<code>{r['token']}</code>", "<i>Automated on-chain checks. Not financial advice.</i>"]
        return "\n".join(lines)[:1000]

    async def market(ca: str) -> dict | None:
        try:
            async with httpx.AsyncClient(timeout=6) as c:
                r = await c.get(f"https://api.dexscreener.com/token-pairs/v1/robinhood/{ca}")
                pairs = r.json() if r.status_code == 200 else []
            if not pairs:
                return None
            b = max(pairs, key=lambda p: float((p.get("liquidity") or {}).get("usd") or 0))
            return {"price": float(b.get("priceUsd") or 0), "ch": float((b.get("priceChange") or {}).get("h24") or 0),
                    "mcap": float(b.get("marketCap") or b.get("fdv") or 0), "liq": float((b.get("liquidity") or {}).get("usd") or 0),
                    "vol": float((b.get("volume") or {}).get("h24") or 0), "url": b.get("url") or ""}
        except Exception:
            return None

    def usd(v: float) -> str:
        if v >= 1e9: return f"${v / 1e9:.2f}B"
        if v >= 1e6: return f"${v / 1e6:.2f}M"
        if v >= 1e3: return f"${v / 1e3:.1f}K"
        return f"${v:,.0f}"

    def price_str(p: float) -> str:
        if p <= 0: return "—"
        if p >= 1: return f"${p:,.4f}"
        z = len(re.match(r"0\.(0*)", f"{p:.18f}").group(1))
        return f"${p:.{z + 4}f}"

    async def do_scan(token: str, b: dict, chat: int, reply_to: int | None, ca: str):
        try:
            n = await redis("INCR", f"orynx:tgrl:{b['id']}:{chat}")
            if n == 1:
                await redis("EXPIRE", f"orynx:tgrl:{b['id']}:{chat}", "60")
            if n and int(n) > SCANS_PER_MIN:
                await tg(b["_tok"], "sendMessage", chat_id=chat, text="Easy there. Six scans a minute per chat. Try again shortly.",
                         reply_to_message_id=reply_to, allow_sending_without_reply=True)
                return
        except Exception:
            pass
        try:
            await tg(b["_tok"], "sendChatAction", chat_id=chat, action="upload_photo")
        except Exception:
            pass
        try:
            r = await asyncio.wait_for(g["scan_quiet"](token.lower()), 25)
        except Exception:
            r = None
        if not r or not (r.get("facts") or {}).get("is_contract"):
            await tg(b["_tok"], "sendMessage", chat_id=chat, reply_to_message_id=reply_to, allow_sending_without_reply=True,
                     text="I couldn't read a token at that address on Robinhood Chain. Check it and try again.")
            return
        try:
            await redis("SET", "orynx:scan:last:" + r["token"], json.dumps(r), "EX", "604800")
            await redis("INCR", "orynx:count:scans")
        except Exception:
            pass
        kb = [[{"text": "Full report", "url": f"{SITE}/r/{r['token']}"}]]
        if ca and r["token"] == ca.lower():
            kb[0].append({"text": "Buy on pons", "url": f"https://ponsfamily.com/launchpad/{ca}"})
        markup = {"inline_keyboard": kb}
        try:
            await tg(b["_tok"], "sendPhoto", chat_id=chat, photo=f"{SITE}/api/scan/card/{r['token']}.png?v={int(time.time() // 900)}",
                     caption=report_text(r), parse_mode="HTML", reply_markup=markup,
                     reply_to_message_id=reply_to, allow_sending_without_reply=True)
        except Exception:
            await tg(b["_tok"], "sendMessage", chat_id=chat, text=report_text(r), parse_mode="HTML", reply_markup=markup,
                     reply_to_message_id=reply_to, allow_sending_without_reply=True, disable_web_page_preview=True)
        b["scans"] = int(b.get("scans", 0)) + 1

    async def handle(b: dict, msg: dict):
        s = await g["get_site"](b["slug"])
        if not s:
            return
        chat = msg["chat"]["id"]
        private = msg["chat"].get("type") == "private"
        mid = msg.get("message_id")
        text = (msg.get("text") or msg.get("caption") or "").strip()
        if not text:
            return
        tk = f"${s['ticker']}" if s.get("ticker") else s["name"]
        ca = s.get("ca") or ""
        cmd, arg = "", text
        m = re.match(r"^/([a-zA-Z_]+)(?:@(\w+))?\s*(.*)$", text, re.S)
        if m:
            if m.group(2) and m.group(2).lower() != (b.get("username") or "").lower():
                return  # a command for another bot in the group
            cmd, arg = m.group(1).lower(), m.group(3)
        send = lambda **kw: tg(b["_tok"], "sendMessage", chat_id=chat, parse_mode="HTML", disable_web_page_preview=True,
                               reply_to_message_id=mid, allow_sending_without_reply=True, **kw)
        if cmd and g.get("bot_extra") and await g["bot_extra"](b, s, cmd, arg, msg, send, tg):
            return
        if cmd in ("start", "help"):
            await send(text=(f"<b>{esc(s['name'])} scanner</b>\n\nSend me any Robinhood Chain token address and I'll check it: "
                             "risk score, red flags, holder spread and a bubble map.\n\n"
                             "/scan 0x… scan a token\n/ca the official " + esc(tk) + " contract\n/price live price\n"
                             "/whales top holders\n/burns tokens burned\n/rank 0x… your holder rank\n/shill a post to share on X\n\n"
                             "Add me to a group and I'll scan addresses people paste. Group admins can send /buyalerts on for buy, burn and whale alerts."
                             + ("" if b.get("auto", True) else " (In groups, use /scan.)")),
                       reply_markup={"inline_keyboard": [[{"text": "Add to a group", "url": f"https://t.me/{b['username']}?startgroup=true"},
                                                          {"text": "Website", "url": f"{SITE}/s/{b['slug']}"}]]})
            return
        if cmd == "ca":
            if not ca:
                await send(text=f"{esc(tk)} hasn't launched yet. The contract will be posted on {SITE}/s/{b['slug']} first.")
                return
            await send(text=f"<b>Official {esc(tk)} contract</b>\n<code>{ca}</code>\n\nTap to copy. Always match the first and last characters before you buy.",
                       reply_markup={"inline_keyboard": [[{"text": "Buy on pons", "url": f"https://ponsfamily.com/launchpad/{ca}"},
                                                          {"text": "Explorer", "url": f"https://robin.etherscan.io/token/{ca}"}]]})
            return
        if cmd == "price":
            mk = await market(ca) if ca else None
            if not mk:
                await send(text=f"No live price for {esc(tk)} yet." if ca else f"{esc(tk)} hasn't launched yet.")
                return
            arrow = "🟢 +" if mk["ch"] >= 0 else "🔴 "
            await send(text=(f"<b>{esc(tk)}</b> {price_str(mk['price'])}\n{arrow}{mk['ch']:.2f}% in 24h\n\n"
                             f"Market cap {usd(mk['mcap'])}\nLiquidity {usd(mk['liq'])}\n24h volume {usd(mk['vol'])}"),
                       reply_markup={"inline_keyboard": [[{"text": "Chart", "url": mk["url"] or f"{SITE}/s/{b['slug']}#chart"},
                                                          {"text": "Buy on pons", "url": f"https://ponsfamily.com/launchpad/{ca}"}]]})
            return
        found = ADDR.search(arg if cmd == "scan" else text)
        if cmd == "scan":
            if not found:
                await send(text="Send it like this: /scan 0x… with a token address on Robinhood Chain.")
                return
        elif cmd or not found or not (private or b.get("auto", True)):
            return
        await do_scan(found.group(0), b, chat, mid, ca)

    @app.post("/tg/{bid}", include_in_schema=False)
    async def tg_hook(bid: str, request: Request):
        if not re.fullmatch(r"\d{5,14}", bid):
            raise HTTPException(404, "Not found")
        raw = await redis("GET", f"orynx:tgbot:{bid}")
        b = json.loads(raw) if raw else None
        got = request.headers.get("x-telegram-bot-api-secret-token", "")
        if not b or not hmac.compare_digest(got, b.get("secret", "")):
            raise HTTPException(403, "Forbidden")
        try:
            upd = await request.json()
        except Exception:
            return {"ok": True}
        uid = upd.get("update_id")
        try:
            if uid is not None and await redis("SET", f"orynx:tgu:{bid}:{uid}", "1", "NX", "EX", "900") is None:
                return {"ok": True}  # Telegram retried an update we already handled
        except Exception:
            pass
        msg = upd.get("message")
        if not msg or (msg.get("from") or {}).get("is_bot"):
            return {"ok": True}
        try:
            b["_tok"] = unseal(b["tok"])
            before = int(b.get("scans", 0))
            await handle(b, msg)
            dirty = b.pop("_dirty", False)
            if int(b.get("scans", 0)) != before or dirty:
                b.pop("_tok", None)
                fresh = json.loads(await redis("GET", f"orynx:tgbot:{bid}") or "{}")
                if fresh.get("alert_b"):
                    b["alert_b"] = max(int(fresh["alert_b"]), int(b.get("alert_b", 0)))
                await redis("SET", f"orynx:tgbot:{bid}", json.dumps(b))
        except Exception as err:
            log.warning("Bot %s update failed: %s", bid, err)
        if g.get("bot_nudge") and b.get("alerts"):
            await g["bot_nudge"](bid)
        return {"ok": True}


WIDGET = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{NAME}} token scanner</title><meta name="robots" content="noindex">
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin><link href="{{FONT}}" rel="stylesheet">
<style>
:root{--bg:{{BG}};--ink:{{INK}};--muted:{{MUTED}};--card:{{CARD}};--line:{{LINE}};--acc:{{ACC}};--acc-ink:{{ACC_INK}};--disp:{{DISP}};--body:{{BODY}};--r:{{RADIUS}}}
*{box-sizing:border-box}html,body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--body);-webkit-font-smoothing:antialiased}
body.in{background:transparent}
.w{max-width:760px;margin:0 auto;padding:22px}
.hd{display:flex;align-items:center;gap:14px;margin-bottom:18px}
.hd img{width:46px;height:46px;border-radius:50%;border:1px solid var(--line)}
.hd b{display:block;font-family:var(--disp);font-size:20px;line-height:1.15}.hd small{display:block;color:var(--muted);font-size:13.5px;margin-top:2px}
form{display:flex;gap:10px;padding:8px;border-radius:calc(var(--r) + 6px);border:1px solid var(--line);background:var(--card)}
input{flex:1;min-width:0;border:0;background:none;color:var(--ink);font:600 15px var(--body);padding:0 10px;outline:none}
input::placeholder{color:var(--muted);font-weight:500}
button,.b{border:0;border-radius:999px;background:var(--acc);color:var(--acc-ink);font:700 15px var(--body);padding:0 22px;min-height:46px;cursor:pointer;text-decoration:none;display:inline-flex;align-items:center;justify-content:center;gap:8px}
button:disabled{opacity:.6;cursor:progress}
form:focus-within{border-color:var(--acc)}
.qk{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 0}
.qk button,.b.l{background:none;color:var(--ink);border:1px solid var(--line);min-height:38px;font-size:13.5px;padding:0 14px}
.err{margin:14px 0 0;color:#ff6b6b;font-size:14px}
.res{margin-top:18px;border-radius:calc(var(--r) + 6px);border:1px solid var(--line);background:var(--card);overflow:hidden}
.top{display:grid;grid-template-columns:auto 1fr;gap:20px;align-items:center;padding:22px}
.ring{width:96px;height:96px;position:relative}.ring svg{width:100%;height:100%;transform:rotate(-90deg)}
.ring b{position:absolute;inset:0;display:grid;place-items:center;font-family:var(--disp);font-size:28px}
.nm{font-family:var(--disp);font-size:22px;line-height:1.2;word-break:break-word}
.vd{display:inline-block;margin-top:8px;padding:5px 12px;border-radius:999px;font-weight:700;font-size:13.5px}
.low{background:rgba(62,207,142,.14);color:#3ecf8e}.medium{background:rgba(251,191,36,.14);color:#f5b83d}.high{background:rgba(255,107,107,.14);color:#ff6b6b}
.ad{display:block;margin-top:8px;font:500 12.5px ui-monospace,Menlo,monospace;color:var(--muted);word-break:break-all}
.grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);border-top:1px solid var(--line)}
.fl{list-style:none;margin:0;padding:12px 22px 18px}
.fl li{display:grid;grid-template-columns:14px 1fr;gap:10px;padding:9px 0;border-bottom:1px solid color-mix(in srgb,var(--line) 60%,transparent);font-size:14px;line-height:1.4}
.fl li:last-child{border-bottom:0}.fl i{width:10px;height:10px;border-radius:50%;margin-top:5px}
.fl b{display:block;font-size:14.5px}.fl span{color:var(--muted)}
.i-red{background:#ff6b6b}.i-amber{background:#f5b83d}.i-green{background:#3ecf8e}
.map{border-left:1px solid var(--line);padding:14px;display:flex;flex-direction:column}
.map svg{width:100%;aspect-ratio:1}.map small{color:var(--muted);font-size:12.5px;text-align:center}
.ft{display:flex;flex-wrap:wrap;gap:10px;align-items:center;justify-content:space-between;padding:14px 22px;border-top:1px solid var(--line);font-size:12.5px;color:var(--muted)}
.ft .acts{display:flex;gap:8px;flex-wrap:wrap}
.pw{display:block;text-align:center;margin:14px 0 0;font-size:12px;color:var(--muted);text-decoration:none}
.sk{height:200px;margin-top:18px;border-radius:calc(var(--r) + 6px);background:linear-gradient(90deg,var(--card),color-mix(in srgb,var(--line) 50%,var(--card)),var(--card));background-size:200% 100%;animation:sk 1.2s linear infinite}
@keyframes sk{to{background-position:-200% 0}}
@media (max-width:620px){.grid{grid-template-columns:1fr}.map{border-left:0;border-top:1px solid var(--line)}.top{grid-template-columns:76px 1fr}.ring{width:76px;height:76px}form{flex-wrap:wrap}form input{min-height:44px;flex-basis:100%}form button{flex:1}}
@media (prefers-reduced-motion:reduce){.sk{animation:none}}
</style></head><body>
<div class="w" id="w">
 <div class="hd"><img src="{{PATH}}/logo.png" alt=""><div><b>{{NAME}} token scanner</b><small>Check any token on Robinhood Chain before you buy.</small></div></div>
 <form id="f"><input id="q" placeholder="Paste a token address (0x…)" aria-label="Token address" autocomplete="off" spellcheck="false" inputmode="text"><button id="go" type="submit">Scan</button></form>
 <div class="qk" id="qk"></div>
 <p class="err" id="err" hidden></p>
 <div id="out" aria-live="polite"></div>
 <a class="pw" href="https://orynxai.xyz/?ref=scan-widget" target="_blank" rel="noopener">Scanner by Orynx · not financial advice</a>
</div>
<script>
(function(){
var CA='{{CA}}',TK='{{TK}}',BOT='{{BOT}}',$=function(i){return document.getElementById(i)};
if(window.top!==window.self)document.body.classList.add('in');
if(new URLSearchParams(location.search).get('in')==='site'){document.querySelector('.hd').remove();var w=document.getElementById('w');w.style.padding='4px 0 8px';w.style.maxWidth='none'}
function h(){try{parent.postMessage({orynxScanH:document.documentElement.scrollHeight},'*')}catch(e){}}
new ResizeObserver(h).observe(document.body);
function el(t,c,x){var e=document.createElement(t);if(c)e.className=c;if(x!=null)e.textContent=x;return e}
var qk=$('qk');
if(CA){var b=el('button','','Check '+TK);b.type='button';b.onclick=function(){$('q').value=CA;run(CA)};qk.append(b)}
if(BOT){var a=el('a','b l','Scan in Telegram @'+BOT);a.href='https://t.me/'+BOT;a.target='_blank';a.rel='noopener';qk.append(a)}
var LV={low:'Low risk',medium:'Caution',high:'High risk'},COL={low:'#3ecf8e',medium:'#f5b83d',high:'#ff6b6b'};
function ring(r){var s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox','0 0 100 100');
 var c=2*Math.PI*42;s.innerHTML='<circle cx="50" cy="50" r="42" fill="none" stroke="var(--line)" stroke-width="9"/><circle cx="50" cy="50" r="42" fill="none" stroke="'+COL[r.verdict]+'" stroke-width="9" stroke-linecap="round" stroke-dasharray="'+(c*Math.max(.03,r.score/100))+' '+c+'"/>';
 var w=el('div','ring');w.append(s,el('b','',String(r.score)));return w}
function bubbles(r){var nodes=(((r.facts||{}).holders||{}).bubbles||{}).nodes||[];if(!nodes.length)return null;
 nodes=nodes.slice(0,26);var W=300,pts=[],max=Math.max.apply(null,nodes.map(function(n){return n.p}));
 nodes.forEach(function(n,i){var rad=6+Math.sqrt(n.p/max)*44,a=i*2.39996,d=i?14+Math.sqrt(i)*26:0,x=W/2+Math.cos(a)*d,y=W/2+Math.sin(a)*d;
  for(var k=0;k<60;k++){var hit=pts.some(function(p){return Math.hypot(p.x-x,p.y-y)<p.r+rad+3});if(!hit)break;d+=4;x=W/2+Math.cos(a)*d;y=W/2+Math.sin(a)*d}
  pts.push({x:x,y:y,r:rad,n:n})});
 var mnx=Math.min.apply(null,pts.map(function(p){return p.x-p.r})),mxx=Math.max.apply(null,pts.map(function(p){return p.x+p.r})),mny=Math.min.apply(null,pts.map(function(p){return p.y-p.r})),mxy=Math.max.apply(null,pts.map(function(p){return p.y+p.r}));
 var sz=Math.max(mxx-mnx,mxy-mny)+8,ox=(mnx+mxx)/2-sz/2,oy=(mny+mxy)/2-sz/2;
 var s=document.createElementNS('http://www.w3.org/2000/svg','svg');s.setAttribute('viewBox',ox+' '+oy+' '+sz+' '+sz);s.setAttribute('role','img');s.setAttribute('aria-label','Holder bubble map');
 var g='',grp=['#a78bfa','#f472b6','#facc15','#fb923c','#34d399'];
 (((r.facts||{}).holders||{}).bubbles.links||[]).forEach(function(l){var a=pts[l[0]],b=pts[l[1]];if(a&&b)g+='<line x1="'+a.x+'" y1="'+a.y+'" x2="'+b.x+'" y2="'+b.y+'" stroke="var(--muted)" stroke-width="1.5" opacity=".6"/>'});
 pts.forEach(function(p){var n=p.n,f=n.t==='lp'?'#22d3ee':n.t==='dev'?'#ff6b6b':n.c>=0?grp[n.c%grp.length]:'var(--muted)';
  g+='<circle cx="'+p.x+'" cy="'+p.y+'" r="'+p.r+'" fill="'+f+'" fill-opacity="'+(n.t==='lp'?.22:n.c>=0||n.t==='dev'?.75:.28)+'" stroke="'+f+'" stroke-width="1.5"><title>'+(n.l||n.a.slice(0,6)+'…'+n.a.slice(-4))+' · '+n.p+'%</title></circle>';
  if(n.t==='lp'&&p.r>16)g+='<text x="'+p.x+'" y="'+(p.y+4)+'" text-anchor="middle" font-size="11" font-weight="700" fill="#22d3ee">LP</text>'});
 s.innerHTML=g;var w=el('div','map');w.append(s,el('small','','Top holders. Blue is liquidity, red is the dev, colors are linked wallets.'));return w}
function show(r){var o=$('out');o.innerHTML='';var box=el('div','res');
 var top=el('div','top');var t=el('div');t.append(el('div','nm',(r.name||'Token')+(r.symbol?' $'+r.symbol:'')),el('span','vd '+r.verdict,LV[r.verdict]+' · '+r.score+'/100'),el('span','ad',r.token));
 top.append(ring(r),t);box.append(top);
 var gr=el('div','grid'),ul=el('ul','fl');(r.flags||[]).slice(0,8).forEach(function(f){var li=el('li');var d=el('div');d.append(el('b','',f.title),el('span','',f.detail));li.append(el('i','i-'+f.level),d);ul.append(li)});
 gr.append(ul);var m=bubbles(r);if(m)gr.append(m);else gr.style.gridTemplateColumns='1fr';box.append(gr);
 var ft=el('div','ft');ft.append(el('span','','Automated on-chain checks. They can miss things. Not financial advice.'));
 var acts=el('div','acts');var a=el('a','b l','Full report');a.href='https://orynxai.xyz/r/'+r.token;a.target='_blank';a.rel='noopener';acts.append(a);
 var x=el('a','b l','Share on X');x.href='https://x.com/intent/post?text='+encodeURIComponent('Scanned '+(r.symbol?'$'+r.symbol:r.token)+': '+LV[r.verdict]+', '+r.score+'/100\nhttps://orynxai.xyz/r/'+r.token);x.target='_blank';x.rel='noopener';acts.append(x);
 ft.append(acts);box.append(ft);o.append(box);h()}
function run(v){var m=(v||'').match(/0x[0-9a-fA-F]{40}/);$('err').hidden=true;
 if(!m){$('err').textContent='Paste a contract address. It starts with 0x and has 42 characters.';$('err').hidden=false;h();return}
 $('go').disabled=true;$('go').textContent='Scanning…';$('out').innerHTML='<div class="sk"></div>';h();
 fetch('/api/scan',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({token:m[0]})}).then(function(r){return r.json().then(function(d){if(!r.ok)throw new Error(typeof d.detail==='string'?d.detail:'The scan failed. Try again.');return d})})
 .then(show).catch(function(e){$('out').innerHTML='';$('err').textContent=typeof e.message==='string'?e.message:'The scan failed. Try again.';$('err').hidden=false;h()})
 .finally(function(){$('go').disabled=false;$('go').textContent='Scan'})}
$('f').onsubmit=function(e){e.preventDefault();run($('q').value)};
var u=new URLSearchParams(location.search).get('token');if(u){$('q').value=u;run(u)}
h();
})();
</script></body></html>"""
