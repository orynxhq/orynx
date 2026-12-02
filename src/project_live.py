"""Live project data for mini sites and their Telegram bots.

A ledger per token, built from every Transfer since the pons launch and updated
incrementally, powers:
  - the Holders page: top holders, diamond hands, whale moves, burns, rank check
  - Telegram buy / burn / whale alerts (/buyalerts in a group), /whales, /burns, /rank
  - a raid kit: ready X posts written once by Si Dev (/shill in Telegram)
  - launch notifications for sites that set a launch date (t.me/bot?start=notify)

/api/tools/tick runs the alerts. A GitHub Action pings it every 5 minutes, and any
message to a bot also nudges its project (at most once a minute).

Installed from features.py after project_tools.
"""

import asyncio
import hashlib
import json
import random
import re
import time

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
ZERO = "0x0000000000000000000000000000000000000000"
DEAD = "0x000000000000000000000000000000000000dead"
V4 = "0x8366a39cc670b4001a1121b8f6a443a643e40951"
WHALE_USD = 1000
WHALE_PCT = 0.5
KEEP_EV = 150


def install(app, g):
    redis, log, chain = g["_redis"], g["log"], g["_chain"]
    rpc = g["_rpc"]
    SITE = g["SITE"]
    memo: dict = {}

    def addr(topic: str) -> str:
        return "0x" + topic[-40:].lower()

    async def token_meta(token: str) -> tuple[int, float]:
        k = "meta:" + token
        if k not in memo:
            dec = int(await rpc("eth_call", [{"to": token, "data": "0x313ce567"}, "latest"]) or "0x12", 16)
            sup = int(await rpc("eth_call", [{"to": token, "data": "0x18160ddd"}, "latest"]) or "0x0", 16) / 10 ** dec
            memo[k] = (dec, sup)
        return memo[k]

    # ------------------------------------------------------------------ the ledger
    async def ledger(token: str, fresh_s: int = 45) -> dict | None:
        token = token.lower()
        hit = memo.get("led:" + token)
        if hit and time.time() - hit["_t"] < fresh_s:
            return hit
        st = None
        try:
            raw = await redis("GET", "orynx:led:" + token)
            st = json.loads(raw) if raw else None
        except Exception:
            st = None
        if st and time.time() - st.get("_t", 0) < fresh_s:
            memo["led:" + token] = st
            return st
        if await redis("SET", "orynx:ledlock:" + token, "1", "NX", "EX", "40") is None:
            return st  # someone else is updating it right now
        try:
            info = await chain["info_launch"](token)
            if not info:
                return None
            dec, sup = await token_meta(token)
            tip = await chain["block_latest"]()
            start = st["block"] + 1 if st else info["block"]
            logs = await asyncio.wait_for(chain["log_window"](token, [TOPIC_TRANSFER], start, tip), 30) if tip >= start else []
            if not st and len(logs) > 60000:
                return None
            if not st:
                st = {"block": info["block"] - 1, "bal": {}, "first": {}, "sold": [], "burns": [], "ev": [], "dec": dec, "sup": sup, "curve": info["curve"].lower()}
            pools = await chain["dex_pools"](token)
            market = {st["curve"], V4} | set(pools)
            bal = {a: int(v) for a, v in st["bal"].items()}
            first, sold = st["first"], set(st["sold"])
            txs: dict = {}
            for lg in logs:
                a, b = addr(lg["topics"][1]), addr(lg["topics"][2])
                n = int(lg.get("data", "0x0") or "0x0", 16)
                blk = int(lg["blockNumber"], 16)
                if bal.get(b, 0) <= 0 and b not in market:
                    first[b] = blk
                bal[a] = bal.get(a, 0) - n
                bal[b] = bal.get(b, 0) + n
                if bal.get(a, 0) <= 0:
                    first.pop(a, None)
                if b in market and a not in market:
                    sold.add(a)
                txs.setdefault(lg["transactionHash"], []).append((a, b, n, blk))
            unit = 10 ** dec
            for tx, L in txs.items():
                if all(a == ZERO for a, *_ in L):
                    continue  # the mint at launch
                burn = [x for x in L if x[1] in (DEAD, ZERO)]
                buy = [x for x in L if x[0] in market]
                sell = [x for x in L if x[1] in market]
                blk = L[-1][3]
                if burn:
                    e = {"k": "burn", "w": L[0][0], "n": sum(x[2] for x in burn) / unit}
                    st["burns"].append({"w": e["w"], "n": e["n"], "tx": tx, "b": blk})
                elif buy and not sell:
                    e = {"k": "buy", "w": L[-1][1], "n": sum(x[2] for x in buy) / unit}
                elif sell and not buy:
                    e = {"k": "sell", "w": L[0][0], "n": sum(x[2] for x in sell) / unit}
                else:
                    continue
                e.update({"tx": tx, "b": blk})
                st["ev"].append(e)
            st["ev"] = st["ev"][-KEEP_EV:]
            st["burns"] = st["burns"][-60:]
            st["bal"] = {a: str(v) for a, v in bal.items() if v > 0}
            st["first"] = {a: k for a, k in first.items() if a in st["bal"]}
            st["sold"] = [a for a in sold if a in st["bal"]][:5000]
            st["block"] = tip
            st["market"] = sorted(market)
            st["_t"] = time.time()
            try:
                await redis("SET", "orynx:led:" + token, json.dumps(st))
            except Exception as err:
                log.warning("Ledger not saved for %s: %s", token, err)
            memo["led:" + token] = st
            return st
        finally:
            try:
                await redis("DEL", "orynx:ledlock:" + token)
            except Exception:
                pass

    async def is_pool(a: str, token: str) -> bool:
        """Only pools are left out: a contract that answers token0()/token1() with this token.
        Smart-account wallets are contracts too, and they are real holders."""
        k = f"pool:{token}:{a}"
        if k in memo:
            return memo[k]
        v = None
        try:
            v = await redis("GET", f"orynx:ispool:{token}:{a}")
            if v is None:
                code = (await rpc("eth_getCode", [a, "latest"]) or "0x").lower()
                v = "0"
                if len(code) > 2 and not code.startswith("0xef0100"):
                    t0, t1 = await asyncio.gather(rpc("eth_call", [{"to": a, "data": "0x0dfe1681"}, "latest"]),
                                                  rpc("eth_call", [{"to": a, "data": "0xd21220a7"}, "latest"]), return_exceptions=True)
                    hit = [("0x" + x[-40:]).lower() for x in (t0, t1) if isinstance(x, str) and len(x) >= 42]
                    v = "1" if token in hit else "0"
                await redis("SET", f"orynx:ispool:{token}:{a}", v, "EX", "2592000")
        except Exception:
            v = "0"
        memo[k] = v == "1"
        return memo[k]

    async def btime(b: int) -> int:
        try:
            return await chain["time_block"](hex(b))
        except Exception:
            return 0

    async def price_of(token: str) -> dict:
        k = "px:" + token
        hit = memo.get(k)
        if hit and time.time() - hit[1] < 60:
            return hit[0]
        out = {"price": 0.0, "mcap": 0.0, "url": ""}
        try:
            import httpx
            async with httpx.AsyncClient(timeout=6) as c:
                r = await c.get(f"https://api.dexscreener.com/token-pairs/v1/robinhood/{token}")
                pairs = r.json() if r.status_code == 200 else []
            if pairs:
                b = max(pairs, key=lambda p: float((p.get("liquidity") or {}).get("usd") or 0))
                out = {"price": float(b.get("priceUsd") or 0), "mcap": float(b.get("marketCap") or b.get("fdv") or 0), "url": b.get("url") or ""}
        except Exception:
            pass
        memo[k] = (out, time.time())
        return out

    async def summary(token: str) -> dict | None:
        token = token.lower()
        hit = memo.get("sum:" + token)
        if hit and time.time() - hit[1] < 90:
            return hit[0]
        st = await ledger(token)
        if not st:
            return None
        sup = st["sup"] or 1
        unit = 10 ** st["dec"]
        skip = set(st.get("market", [])) | {ZERO, DEAD, chain["PONS_V2"].lower()}
        rows = sorted(((a, int(v)) for a, v in st["bal"].items() if a not in skip), key=lambda x: -x[1])
        cands = rows[:40]
        flags = await asyncio.gather(*(is_pool(a, token) for a, _ in cands))
        contracts = {a for (a, _), c in zip(cands, flags) if c}
        people = [(a, v) for a, v in rows if a not in contracts]
        sold = set(st["sold"])
        pct = lambda v: v / unit / sup * 100
        px = await price_of(token)
        top = [{"a": a, "pct": round(pct(v), 3), "n": v / unit, "b": st["first"].get(a, 0), "sold": a in sold} for a, v in people[:15]]
        diamond = sorted(({"a": a, "pct": round(pct(v), 3), "b": st["first"].get(a, 0)} for a, v in people if pct(v) >= 0.1 and a not in sold and st["first"].get(a)),
                         key=lambda x: x["b"])[:10]
        burned = int(st["bal"].get(DEAD, "0")) / unit
        recent = []
        for e in reversed(st["ev"][-40:]):
            usd = e["n"] * px["price"]
            recent.append({**e, "usd": round(usd, 2), "pct": round(e["n"] / sup * 100, 3),
                           "whale": usd >= WHALE_USD or e["n"] / sup * 100 >= WHALE_PCT})
        blocks = {x["b"] for x in top + diamond + recent if x.get("b")} | {x["b"] for x in st["burns"][-20:]}
        times = dict(zip(blocks, await asyncio.gather(*(btime(b) for b in blocks))))
        for x in top + diamond + recent:
            x["t"] = times.get(x.get("b"), 0)
        burns = [{"n": x["n"], "tx": x["tx"], "w": x["w"], "t": times.get(x["b"], 0)} for x in reversed(st["burns"][-20:])]
        out = {"token": token, "count": len(people), "supply": sup, "price": px["price"], "mcap": px["mcap"],
               "top10": round(sum(pct(v) for _a, v in people[:10]), 2), "burned": burned, "burned_pct": round(burned / sup * 100, 3),
               "top": top, "diamond": diamond, "recent": recent[:30], "burns": burns, "updated": int(st["_t"])}
        memo["sum:" + token] = (out, time.time())
        return out

    async def site_ca(slug: str) -> tuple[dict, str]:
        s = await g["get_site"](slug.lower()) if re.fullmatch(r"[a-z0-9-]{1,24}", slug.lower()) else None
        if not s:
            raise HTTPException(404, "This mini site doesn't exist.")
        return s, (s.get("ca") or "").lower()

    @app.get("/s/{slug}/holders", include_in_schema=False)
    async def site_holders(slug: str):
        s, ca = await site_ca(slug)
        if not ca:
            return JSONResponse({"present": False}, headers={"Cache-Control": "public, s-maxage=60"})
        try:
            d = await asyncio.wait_for(summary(ca), 50)
        except Exception as err:
            log.warning("Live data failed for %s: %s", slug, err)
            d = None
        if not d:
            return JSONResponse({"present": False, "note": "Holder data isn't readable for this token yet."}, headers={"Cache-Control": "no-store"})
        return JSONResponse({"present": True, **d}, headers={"Cache-Control": "public, max-age=30, s-maxage=60"})

    @app.get("/s/{slug}/rank", include_in_schema=False)
    async def site_rank(slug: str, wallet: str = ""):
        s, ca = await site_ca(slug)
        w = wallet.strip().lower()
        if not re.fullmatch(r"0x[0-9a-f]{40}", w):
            raise HTTPException(400, "Paste a wallet address. It starts with 0x and has 42 characters.")
        if not ca:
            raise HTTPException(400, "This token hasn't launched yet.")
        st = await ledger(ca)
        if not st:
            raise HTTPException(502, "Holder data isn't readable right now. Try again in a minute.")
        unit, sup = 10 ** st["dec"], st["sup"] or 1
        skip = set(st.get("market", [])) | {ZERO, DEAD}
        mine = int(st["bal"].get(w, "0"))
        if mine <= 0:
            return {"holder": False}
        rank = 1 + sum(1 for a, v in st["bal"].items() if a not in skip and int(v) > mine)
        b = st["first"].get(w, 0)
        return {"holder": True, "rank": rank, "of": sum(1 for a in st["bal"] if a not in skip), "pct": round(mine / unit / sup * 100, 4),
                "n": mine / unit, "since": await btime(b) if b else 0, "sold": w in set(st["sold"])}

    # ------------------------------------------------------------------ raid kit
    def template_posts(s: dict) -> list[str]:
        tk = f"${s['ticker']}" if s.get("ticker") else s["name"]
        url = f"{SITE}/s/{s['slug']}"
        tag = s.get("tagline") or ""
        return [f"{tk} on Robinhood Chain.\n{tag}\n\n{url}",
                f"Been watching {tk}. {tag}\n\nCheck it yourself: {url}",
                f"If you're on Robinhood Chain and not looking at {tk} yet, start here:\n{url}",
                f"{tk}: {tag}\n\nScanner, chart and roadmap in one place 👇\n{url}",
                f"Quiet builders, loud chart. {tk}\n\n{url}",
                f"Not financial advice, just a link: {tk}\n{url}"]

    async def posts_for(slug: str) -> list[str]:
        s = await g["get_site"](slug)
        if not s:
            return []
        s = {**s, "slug": slug}
        sig = hashlib.sha256(f"{s['name']}|{s.get('ticker')}|{s.get('tagline')}|{s.get('ca')}".encode()).hexdigest()[:12]
        k = f"orynx:shill:{slug}"
        try:
            raw = await redis("GET", k)
            if raw:
                d = json.loads(raw)
                if d.get("sig") == sig and d.get("posts"):
                    return d["posts"]
        except Exception:
            pass
        posts = template_posts(s)
        if g.get("client_ai"):
            try:
                tk = f"${s['ticker']}" if s.get("ticker") else s["name"]
                ans = await g["ask_ai"](g["MODEL_TEXT"],
                    "You are Si Dev from Orynx. Write 8 short X posts that holders of a crypto token can post to spread the word. "
                    "Each under 200 characters, casual, varied in tone (hype, curious, funny, matter-of-fact), at most one emoji each, "
                    "no hashtags, no price predictions, no promises of profit, no 'financial advice'. Mention the ticker. Do not include a link; "
                    "it is added after. Reply with JSON only: {\"posts\": [\"...\"]}.",
                    json.dumps({"name": s["name"], "ticker": tk, "tagline": s.get("tagline", ""), "description": (s.get("description") or "")[:400],
                                "live": bool(s.get("ca"))}), 900, timeout=40)
                m = re.search(r"\{.*\}", ans, re.S)
                got = [p.strip() for p in (json.loads(m.group(0)).get("posts") if m else []) if isinstance(p, str) and 20 <= len(p.strip()) <= 240]
                if len(got) >= 4:
                    posts = [f"{p}\n\n{SITE}/s/{slug}" for p in got[:8]]
            except Exception as err:
                log.warning("Raid posts failed for %s: %s", slug, err)
        try:
            await redis("SET", k, json.dumps({"sig": sig, "posts": posts}), "EX", "1209600")
        except Exception:
            pass
        return posts

    @app.get("/s/{slug}/raid", include_in_schema=False)
    async def site_raid(slug: str):
        slug = slug.lower()
        if not re.fullmatch(r"[a-z0-9-]{1,24}", slug):
            raise HTTPException(404, "Not found")
        posts = await posts_for(slug)
        if not posts:
            raise HTTPException(404, "This mini site doesn't exist.")
        return JSONResponse({"posts": posts}, headers={"Cache-Control": "public, max-age=300, s-maxage=600"})

    # ------------------------------------------------------------------ Telegram extras
    def short(a: str) -> str:
        return a[:6] + "…" + a[-4:]

    def num(n: float) -> str:
        if n >= 1e9: return f"{n / 1e9:.2f}B"
        if n >= 1e6: return f"{n / 1e6:.2f}M"
        if n >= 1e3: return f"{n / 1e3:.1f}K"
        return f"{n:,.0f}" if n >= 10 else f"{n:.2f}"

    def usd(v: float) -> str:
        return "$" + num(v) if v >= 1000 else f"${v:,.2f}" if v < 100 else f"${v:,.0f}"

    async def is_admin(tg, tok: str, chat: int, user: int) -> bool:
        try:
            m = await tg(tok, "getChatMember", chat_id=chat, user_id=user)
            return m.get("status") in ("creator", "administrator")
        except Exception:
            return False

    async def bot_extra(b: dict, s: dict, cmd: str, arg: str, msg: dict, send, tg) -> bool:
        """Commands beyond scanning. Returns True when the message was handled."""
        chat = msg["chat"]["id"]
        private = msg["chat"].get("type") == "private"
        ca = (s.get("ca") or "").lower()
        tk = f"${s['ticker']}" if s.get("ticker") else s["name"]
        if cmd == "start" and arg.strip() == "notify":
            await redis("SADD", f"orynx:tgsub:{b['id']}", str(chat))
            when = s.get("launch_at") or 0
            await send(text=f"🔔 You're on the list. I'll message you here the moment {g['esc'](tk)} goes live on pons." +
                            (f"\n\nLaunch: <b>{time.strftime('%b %d, %H:%M UTC', time.gmtime(when))}</b>" if when else ""))
            return True
        if cmd == "buyalerts":
            if private:
                await send(text="Add me to your group, then send /buyalerts on there. Only group admins can turn it on.")
                return True
            if not await is_admin(tg, b["_tok"], chat, (msg.get("from") or {}).get("id", 0)):
                await send(text="Only group admins can change buy alerts.")
                return True
            parts = arg.split()
            alerts = b.setdefault("alerts", {})
            if parts and parts[0].lower() == "off":
                alerts.pop(str(chat), None)
                await send(text="Buy alerts are off for this group.")
            else:
                mn = 0.0
                for p in parts[1:] if parts and parts[0].lower() == "on" else parts:
                    try:
                        mn = max(0.0, float(p.strip("$")))
                    except ValueError:
                        pass
                alerts[str(chat)] = {"min": mn}
                await send(text=(f"✅ Buy alerts are on. I'll post every {g['esc'](tk)} buy" + (f" over ${mn:,.0f}" if mn else "") +
                                 ", plus burns and whale moves.\n\nChange the minimum with /buyalerts on 50, or stop with /buyalerts off." +
                                 ("" if ca else f"\n\n{g['esc'](tk)} hasn't launched yet, so alerts start when it does.")))
            b["_dirty"] = True
            return True
        if cmd in ("whales", "top", "burns", "rank"):
            if not ca:
                await send(text=f"{g['esc'](tk)} hasn't launched yet.")
                return True
            d = await asyncio.wait_for(summary(ca), 40)
            if not d:
                await send(text="Holder data isn't readable right now. Try again in a minute.")
                return True
            if cmd in ("whales", "top"):
                lines = [f"🐋 <b>Top {g['esc'](tk)} holders</b>", ""]
                for i, h in enumerate(d["top"][:10], 1):
                    lines.append(f"{i}. <code>{short(h['a'])}</code> {h['pct']:.2f}%" + (" · sold some" if h["sold"] else " · never sold"))
                lines += ["", f"{d['count']} holders · top 10 hold {d['top10']:.1f}%"]
                await send(text="\n".join(lines), reply_markup={"inline_keyboard": [[{"text": "All holders", "url": f"{SITE}/s/{b['slug']}#holders"}]]})
            elif cmd == "burns":
                lines = [f"🔥 <b>{g['esc'](tk)} burned</b>: {num(d['burned'])} ({d['burned_pct']:.2f}% of supply)", ""]
                for x in d["burns"][:5]:
                    lines.append(f"• {num(x['n'])} on {time.strftime('%b %d', time.gmtime(x['t'])) if x['t'] else 'chain'}")
                if not d["burns"]:
                    lines.append("No burns yet.")
                await send(text="\n".join(lines))
            else:
                w = re.search(r"0x[0-9a-fA-F]{40}", arg)
                if not w:
                    await send(text="Send it like this: /rank 0x… with your wallet address.")
                    return True
                r = await site_rank(b["slug"], w.group(0))
                if not r.get("holder"):
                    await send(text=f"That wallet doesn't hold {g['esc'](tk)} right now.")
                else:
                    since = time.strftime('%b %d', time.gmtime(r['since'])) if r.get("since") else "launch"
                    await send(text=f"🏅 Rank <b>#{r['rank']}</b> of {r['of']} holders\n{r['pct']:.3f}% of supply · holding since {since}" +
                                    ("" if r["sold"] else "\n💎 Never sold"))
            return True
        if cmd in ("shill", "raid"):
            posts = await posts_for(b["slug"])
            p = random.choice(posts) if posts else f"{tk} {SITE}/s/{b['slug']}"
            from urllib.parse import quote
            await send(text=f"📣 Ready to post:\n\n{g['esc'](p)}",
                       reply_markup={"inline_keyboard": [[{"text": "Post on X", "url": "https://x.com/intent/post?text=" + quote(p)}],
                                                         [{"text": "More posts", "url": f"{SITE}/s/{b['slug']}#raid"}]]})
            return True
        return False

    g["bot_extra"] = bot_extra
    g["bot_commands_extra"] = [{"command": "whales", "description": "Top holders"}, {"command": "burns", "description": "Tokens burned"},
                               {"command": "rank", "description": "Your holder rank"}, {"command": "shill", "description": "A post to share on X"},
                               {"command": "buyalerts", "description": "Buy alerts in this group (admins)"}]

    # ------------------------------------------------------------------ alerts
    def alert_text(e: dict, tk: str, px: dict, d_count: int | None) -> str:
        v = e["n"] * px["price"]
        if e["k"] == "burn":
            return (f"🔥 <b>{g['esc'](tk)} burn</b>\n\n{num(e['n'])} {g['esc'](tk)} sent to the dead address" +
                    (f" (~{usd(v)})" if v else "") + f"\n<a href=\"https://robin.etherscan.io/tx/{e['tx']}\">View transaction</a>")
        whale = v >= WHALE_USD or e.get("pct", 0) >= WHALE_PCT
        if e["k"] == "buy":
            dots = "🟢" * max(1, min(20, int(v // 25) + 1)) if v else "🟢"
            head = ("🐋 <b>Whale buy!</b>" if whale else f"<b>New {g['esc'](tk)} buy!</b>")
        else:
            dots = "🔴"
            head = ("🐋 <b>Whale sell</b>" if whale else f"<b>{g['esc'](tk)} sell</b>")
        lines = [head, dots, ""]
        if v:
            lines.append(f"💵 {usd(v)}")
        lines.append(f"🪙 {num(e['n'])} {g['esc'](tk)}")
        lines.append(f"👤 <a href=\"https://robin.etherscan.io/address/{e['w']}\">{short(e['w'])}</a>")
        if px.get("mcap"):
            lines.append(f"📊 Market cap {usd(px['mcap'])}")
        lines.append(f"<a href=\"https://robin.etherscan.io/tx/{e['tx']}\">Tx</a>")
        return "\n".join(lines)

    async def tick_bot(bid: str) -> int:
        raw = await redis("GET", f"orynx:tgbot:{bid}")
        b = json.loads(raw) if raw else None
        if not b or not b.get("alerts"):
            return 0
        s = await g["get_site"](b["slug"])
        ca = (s or {}).get("ca", "").lower()
        if not ca:
            return 0
        st = await ledger(ca, fresh_s=20)
        if not st:
            return 0
        last = b.get("alert_b") or st["block"]  # first run: start from now, don't replay history
        new = [e for e in st["ev"] if e["b"] > last]
        if "alert_b" not in b or new:
            b["alert_b"] = st["block"]
        if not new:
            if "alert_b" not in json.loads(raw):
                await redis("SET", f"orynx:tgbot:{bid}", json.dumps(b))
            return 0
        tok = g["unseal_bot"](b["tok"])
        tg = g["tg_call"]
        px = await price_of(ca)
        tk = f"${s['ticker']}" if s.get("ticker") else s["name"]
        sup = st["sup"] or 1
        sent = 0
        kb = {"inline_keyboard": [[{"text": "Buy on pons", "url": f"https://ponsfamily.com/launchpad/{ca}"},
                                   {"text": "Chart", "url": px.get("url") or f"{SITE}/s/{b['slug']}#chart"}]]}
        for chat, cfg in list(b["alerts"].items()):
            picks = [dict(e, pct=e["n"] / sup * 100) for e in new
                     if e["k"] in ("buy", "burn") or (e["k"] == "sell" and (e["n"] * px["price"] >= WHALE_USD or e["n"] / sup * 100 >= WHALE_PCT))]
            picks = [e for e in picks if e["k"] != "buy" or e["n"] * px["price"] >= cfg.get("min", 0) or not px["price"]]
            for e in picks[-6:]:
                try:
                    await tg(tok, "sendMessage", chat_id=int(chat), text=alert_text(e, tk, px, None), parse_mode="HTML",
                             disable_web_page_preview=True, reply_markup=kb)
                    sent += 1
                except Exception as err:
                    if "chat not found" in str(err).lower() or "kicked" in str(err).lower() or "forbidden" in str(err).lower():
                        b["alerts"].pop(chat, None)
            if len(picks) > 6:
                try:
                    await tg(tok, "sendMessage", chat_id=int(chat), text=f"…and {len(picks) - 6} more since the last update.")
                except Exception:
                    pass
        await redis("SET", f"orynx:tgbot:{bid}", json.dumps(b))
        return sent

    async def tick_all() -> dict:
        try:
            ids = await redis("SMEMBERS", "orynx:tgbots") or []
        except Exception:
            ids = []
        res = await asyncio.gather(*(asyncio.wait_for(tick_bot(i), 50) for i in ids), return_exceptions=True)
        errs = [str(r) for r in res if isinstance(r, Exception)]
        for e in errs[:3]:
            log.warning("Alert tick failed: %s", e)
        return {"bots": len(ids), "sent": sum(r for r in res if isinstance(r, int)), "errors": len(errs)}

    @app.get("/api/tools/tick", include_in_schema=False)
    async def tools_tick():
        if await redis("SET", "orynx:ticklock", "1", "NX", "EX", "50") is None:
            return {"skipped": True}
        try:
            return await tick_all()
        finally:
            await redis("DEL", "orynx:ticklock")

    async def nudge(bid: str):
        """A message to the bot is a good moment to check for new buys (at most once a minute per bot)."""
        try:
            if await redis("SET", f"orynx:nudge:{bid}", "1", "NX", "EX", "60") is not None:
                await asyncio.wait_for(tick_bot(bid), 25)
        except Exception as err:
            log.warning("Nudge failed for %s: %s", bid, err)

    g["bot_nudge"] = nudge

    # ------------------------------------------------------------------ launch notify
    async def on_launch(slug: str, site: dict):
        bot = await g["bot_of_site"](slug)
        if not bot:
            return
        subs = await redis("SMEMBERS", f"orynx:tgsub:{bot['id']}") or []
        if not subs:
            return
        tok = g["unseal_bot"](bot["tok"])
        tk = f"${site['ticker']}" if site.get("ticker") else site["name"]
        ca = site["ca"]
        text = (f"🚀 <b>{g['esc'](tk)} is live on pons!</b>\n\nOfficial contract:\n<code>{ca}</code>\n\n"
                "Match the first and last characters before you buy.")
        kb = {"inline_keyboard": [[{"text": "Buy on pons", "url": f"https://ponsfamily.com/launchpad/{ca}"},
                                   {"text": "Website", "url": f"{SITE}/s/{slug}"}]]}
        sem = asyncio.Semaphore(20)

        async def one(c):
            async with sem:
                try:
                    await g["tg_call"](tok, "sendMessage", chat_id=int(c), text=text, parse_mode="HTML", reply_markup=kb)
                except Exception:
                    pass
        await asyncio.gather(*(one(c) for c in subs[:2000]))
        await redis("DEL", f"orynx:tgsub:{bot['id']}")

    g["on_launch"] = on_launch
