"""
New on pons watchlist + holder dashboard.

- /api/watch : the latest pons launches on Robinhood Chain, read from the pons V2 factory's
  TokenLaunched events, each one run through the red flag scanner (scan_quiet, no AI, no quota).
- /api/me    : what a visitor has left today, their limits and whether they hold enough $ORYNX.
- /watch.js  : the page code for both.
Installed from features.py via install(app, g), after scanner.install (needs g["scan_quiet"]).
"""

import asyncio
import json
import re
import time
from datetime import datetime, timedelta

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

KEEP = 30                 # launches kept in the list
STEP_BACK = 250_000       # blocks per look-back window on the first fill
MAX_BACK = 24             # look-back windows on the first fill (stops once the list is full)
SCAN_TTL = 1800           # a watchlist scan is refreshed after 30 minutes
SCANS_PER_CALL = 3        # fresh scans per request, so one request stays fast
KEY_LIST = "orynx:watch:list"
KEY_CURSOR = "orynx:watch:cursor"
KEY_LOCK = "orynx:watch:lock"
KEY_SCAN = "orynx:watch:s:"
KEY_LOGO = "orynx:watch:logo:"
SEL_TOKEN_INFO = "0xabb1dc44"  # getTokenInfo() on pons launcher tokens: deployer, logo, description, socials


def install(app, g):
    chain = g["_chain"]
    rpc, redis, log = g["_rpc"], g["_redis"], g["log"]
    pad, word = chain["pad"], chain["word"]
    factory = chain["PONS_V2"]
    topic = g["T_LAUNCH_PONS"]
    memo: dict = {}

    def parse(lg: dict) -> dict:
        return {"token": "0x" + lg["topics"][1][-40:], "curve": "0x" + lg["topics"][2][-40:],
                "deployer": "0x" + lg["topics"][3][-40:] if len(lg["topics"]) > 3 else "",
                "pair": "0x" + lg["data"][2:66][-40:], "threshold": word(lg["data"], 2),
                "block": int(lg["blockNumber"], 16)}

    async def fetch(a: int, b: int) -> list:
        return [parse(lg) for lg in (await rpc("eth_getLogs", [{"fromBlock": hex(a), "toBlock": hex(b),
                                                                "address": factory, "topics": [topic]}]) or [])]

    async def remember_launch(x: dict):
        """Save the launch info the scanner would otherwise walk the chain to find."""
        try:
            await redis("SET", "orynx:launched:" + x["token"], json.dumps(
                {"block": x["block"], "curve": x["curve"], "pair": x["pair"], "threshold": x["threshold"]}), "NX")
        except Exception:
            pass

    async def refresh() -> list:
        """Pull new launches since the stored cursor; on the first run, look back until the list is full."""
        try:
            old = json.loads(await redis("GET", KEY_LIST) or "[]")
            cursor = int(await redis("GET", KEY_CURSOR) or 0)
        except Exception:
            old, cursor = [], 0
        try:
            if await redis("SET", KEY_LOCK, "1", "NX", "EX", "25") is None:
                return old
        except Exception:
            pass
        tip = await chain["block_latest"]()
        found: list = []
        if cursor and tip - cursor < 8_000_000:
            if tip > cursor:
                found = await fetch(cursor + 1, tip)
        else:
            end = tip
            for _ in range(MAX_BACK):
                start = max(0, end - STEP_BACK + 1)
                found = await fetch(start, end) + found
                if len(found) >= KEEP or start == 0:
                    break
                end = start - 1
        have = {x["token"] for x in old}
        # only the newest launches matter; a busy window can hold hundreds
        fresh = sorted((x for x in found if x["token"] not in have), key=lambda x: x["block"], reverse=True)[:KEEP]

        async def stamp(x: dict):
            try:
                x["t"] = await chain["time_block"](hex(x["block"]))
            except Exception:
                x["t"] = 0
            await remember_launch(x)
        await asyncio.gather(*(stamp(x) for x in fresh))
        items = sorted(old + fresh, key=lambda x: x["block"], reverse=True)[:KEEP]
        try:
            await redis("SET", KEY_LIST, json.dumps(items))
            await redis("SET", KEY_CURSOR, str(tip))
            await redis("DEL", KEY_LOCK)
        except Exception as err:
            log.warning("Watchlist not saved: %s", err)
        return items

    def summary(res: dict) -> dict:
        f = res.get("facts") or {}
        flags = [{"level": x["level"], "title": x["title"]} for x in (res.get("flags") or []) if x.get("level") != "green"][:2]
        out = {"name": res.get("name", ""), "symbol": res.get("symbol", ""), "verdict": res.get("verdict", ""),
               "score": res.get("score", 0), "flags": flags, "checked": int(time.time())}
        if f.get("bonding"):
            out["bonding"] = f["bonding"]
        if f.get("holders"):
            out["holders"] = f["holders"].get("count", 0)
            out["top10"] = round(f["holders"].get("top10", 0.0), 1)
        return out

    async def scan_one(token: str):
        try:
            res = await asyncio.wait_for(g["scan_quiet"](token), 20)
        except Exception as err:
            log.warning("Watchlist scan failed for %s: %s", token, err)
            return None
        if not res:
            return None
        s = summary(res)
        try:
            await redis("SET", KEY_SCAN + token, json.dumps(s), "EX", str(SCAN_TTL))
        except Exception:
            pass
        return s

    def logo_url(raw: str) -> str:
        u = (raw or "").strip()
        if u.startswith("ipfs://"):
            u = "https://ipfs.io/ipfs/" + u[7:].removeprefix("ipfs/")
        elif u.startswith("ar://"):
            u = "https://arweave.net/" + u[5:]
        return u if u.startswith("https://") and len(u) <= 500 and '"' not in u and "<" not in u else ""

    async def read_logo(token: str) -> str:
        """The logo the creator set on pons, read from the token contract. Cached; "" means none."""
        try:
            hit = await redis("GET", KEY_LOGO + token)
            if hit is not None:
                return hit
        except Exception:
            pass
        url = ""
        try:
            from eth_abi import decode
            raw = await rpc("eth_call", [{"to": token, "data": SEL_TOKEN_INFO}, "latest"]) or "0x"
            if len(raw) > 2:
                info = decode(["address", "string", "string", "(string,string,string,string,string)"], bytes.fromhex(raw[2:]))
                url = logo_url(info[1])
        except Exception:
            url = ""
        try:
            await redis("SET", KEY_LOGO + token, url, "EX", "86400" if url else "3600")
        except Exception:
            pass
        return url

    @app.get("/api/logo/{token}")
    async def token_logo(token: str):
        t = token.strip().lower()
        if not re.fullmatch(r"0x[0-9a-f]{40}", t):
            return JSONResponse({"logo": ""}, status_code=400)
        return JSONResponse({"logo": await read_logo(t)}, headers={"Cache-Control": "public, max-age=600"})

    @app.get("/api/watch")
    async def watch():
        hit = memo.get("w")
        if hit and time.time() - hit[1] < 30 and not hit[0].get("pending"):
            return hit[0]
        try:
            items = await asyncio.wait_for(refresh(), 25)
        except Exception as err:
            log.warning("Watchlist refresh failed: %s", err)
            try:
                items = json.loads(await redis("GET", KEY_LIST) or "[]")
            except Exception:
                items = []
        rows, todo = [], []
        for x in items:
            try:
                s = json.loads(await redis("GET", KEY_SCAN + x["token"]) or "null")
            except Exception:
                s = None
            row = {"token": x["token"], "deployer": x.get("deployer", ""), "t": x.get("t", 0), "scan": s}
            rows.append(row)
            if s is None:
                todo.append(row)
        # scan a few unscanned launches now; the newest first
        batch = todo[:SCANS_PER_CALL]
        if batch:
            done = await asyncio.gather(*(scan_one(r["token"]) for r in batch))
            for r, s in zip(batch, done):
                r["scan"] = s
        logos = await asyncio.gather(*(read_logo(r["token"]) for r in rows), return_exceptions=True)
        for r, u in zip(rows, logos):
            r["logo"] = u if isinstance(u, str) else ""
        pending = sum(1 for r in rows if r["scan"] is None)
        out = {"items": rows, "pending": pending, "updated": int(time.time())}
        memo["w"] = (out, time.time())
        return out

    # ------------------------------------------------------------ holder dashboard
    def seconds_to_reset() -> int:
        zone = g["ZONE_TIME"]
        now = datetime.now(zone)
        nxt = (now + timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0)
        return int((nxt - now).total_seconds())

    @app.get("/api/me")
    async def me(request: Request):
        gating = bool(g["GATING_ACTIVE"])
        address = g["read_cookie"](request) if gating else None
        holder, balance = await g["status_holder"](address)
        who = address if holder else g["id_visitor"](request)
        usage = g["usage"]

        def limits(h: bool) -> dict:
            kit, logo = (g["HOLDER_KIT"], g["HOLDER_LOGO"]) if h else (g["FREE_KIT"], g["FREE_LOGO"])
            return {"kit": kit, "logo": logo,
                    "chat": g["HOLDER_CHAT"] if h else g["FREE_CHAT"],
                    "redo": g["HOLDER_REDO"] if h else g["FREE_REDO"],
                    "scan": g["HOLDER_SCAN"] if h else g["FREE_SCAN"]}
        mine = limits(holder and gating)
        left = {k: {"used": min(v, usage(who, k)), "max": v} for k, v in mine.items()}
        return JSONResponse({
            "gating": gating, "wallet": address, "holder": bool(holder), "balance": balance,
            "min_hold": g["MIN_HOLD"], "token": g["ORYNX_TOKEN"] if gating else "",
            "left": left, "free": limits(False), "holder_limits": limits(True),
            "reset_in": seconds_to_reset(),
        }, headers={"Cache-Control": "no-store"})

    # ------------------------------------------------------------ kits saved to the connected wallet
    KITS_MAX, KIT_BYTES = 30, 450_000

    def wallet_of(request: Request) -> str:
        w = g["read_cookie"](request) if g["GATING_ACTIVE"] else None
        if not w:
            raise HTTPException(401, "Connect your wallet to save kits to it.")
        return w

    @app.get("/api/mykits")
    async def my_kits(request: Request):
        w = wallet_of(request)
        try:
            raw = await redis("HGETALL", "orynx:wk:" + w) or []
        except Exception:
            raw = []
        kits = []
        for i in range(1, len(raw), 2):
            try:
                kits.append(json.loads(raw[i]))
            except Exception:
                pass
        kits.sort(key=lambda d: d.get("t", 0), reverse=True)
        return JSONResponse({"kits": kits[:KITS_MAX]}, headers={"Cache-Control": "no-store"})

    @app.post("/api/mykits")
    async def save_my_kit(request: Request):
        w = wallet_of(request)
        body = await request.body()
        if len(body) > KIT_BYTES:
            raise HTTPException(413, "This kit is too big to save to your wallet.")
        try:
            d = json.loads(body)
        except Exception:
            raise HTTPException(400, "That kit couldn't be read.")
        kid = str(d.get("kid", ""))[:64]
        if not re.fullmatch(r"[A-Za-z0-9_-]{4,64}", kid) or not isinstance(d.get("kit"), dict):
            raise HTTPException(400, "That kit couldn't be read.")
        keep = {k: d[k] for k in ("kid", "t", "kit", "mode", "sig", "pick", "logos", "check", "brief", "ticker", "link") if k in d}
        key = "orynx:wk:" + w
        await redis("HSET", key, kid, json.dumps(keep))
        n = await redis("HLEN", key) or 0
        if n > KITS_MAX:  # drop the oldest
            raw = await redis("HGETALL", key) or []
            ts = sorted(((json.loads(raw[i]).get("t", 0), raw[i - 1]) for i in range(1, len(raw), 2)))
            for _t, k in ts[: n - KITS_MAX]:
                await redis("HDEL", key, k)
        return {"ok": True}

    @app.delete("/api/mykits/{kid}")
    async def delete_my_kit(kid: str, request: Request):
        w = wallet_of(request)
        await redis("HDEL", "orynx:wk:" + w, kid[:64])
        return {"ok": True}

    @app.get("/privacy", include_in_schema=False)
    async def privacy_page():
        return g["_static"]("privacy.html", "text/html; charset=utf-8")

    @app.get("/terms", include_in_schema=False)
    async def terms_page():
        return g["_static"]("terms.html", "text/html; charset=utf-8")

    @app.get("/menu.js", include_in_schema=False)
    async def menu_js():
        return g["_static"]("menu.js", "application/javascript; charset=utf-8")

    @app.get("/watch.js", include_in_schema=False)
    async def watch_js():
        return g["_static"]("watch.js", "application/javascript; charset=utf-8")
