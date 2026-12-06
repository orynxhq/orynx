"""Live $ORYNX market numbers from DEX Screener for the home page token card."""

import json
import time

import httpx


KEY_PTS = "orynx:mkt:pts"
KEEP = 7 * 86400
STEP = 290


def install(app, g):
    log = g["log"]
    redis = g["_redis"]
    memo: dict = {}

    def has_store():
        return bool(g.get("REDIS_URL") and g.get("REDIS_TOKEN"))

    def net() -> dict:
        return g.get("TOKEN_NET") or {"dex": "robinhood", "label": "Robinhood Chain", "pad": "pons", "chain": "robinhood"}

    def own_key() -> str:
        """Price history of $ORYNX. The Robinhood Chain token keeps the original key, a token on another chain gets its own."""
        if net()["dex"] == "robinhood":
            return KEY_PTS
        return f"orynx:mkt:pts:{net()['dex']}:{(g.get('ORYNX_TOKEN') or '').lower()}"

    async def record(price: float, mcap: float):
        """Keep one price point about every 5 minutes, shared by every server instance."""
        if not (has_store() and price > 0):
            return
        try:
            if await redis("SET", "orynx:mkt:lock", "1", "NX", "EX", str(STEP)) is None:
                return
            now = int(time.time())
            await redis("ZADD", own_key(), str(now), f"{now}:{price:.12g}:{mcap:.0f}")
            await redis("ZREMRANGEBYSCORE", own_key(), "-inf", str(now - KEEP))
        except Exception as err:
            log.warning("Market point not saved: %s", err)

    @app.get("/api/market")
    async def market():
        ca = (g.get("ORYNX_TOKEN") or "").lower()
        if not ca or g.get("MIGRATING"):
            return {"present": False}
        hit = memo.get("m")
        if hit and time.time() - hit[1] < 60:
            return hit[0]
        out = {"present": False}
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                r = await client.get(f"https://api.dexscreener.com/token-pairs/v1/{net()['dex']}/{ca}")
                pairs = r.json() if r.status_code == 200 else []
            if isinstance(pairs, list) and pairs:
                best = max(pairs, key=lambda p: float((p.get("liquidity") or {}).get("usd") or 0))
                tx = (best.get("txns") or {}).get("h24") or {}
                out = {
                    "present": True,
                    "price": float(best.get("priceUsd") or 0),
                    "change24": float((best.get("priceChange") or {}).get("h24") or 0),
                    "mcap": float(best.get("marketCap") or best.get("fdv") or 0),
                    "volume24": float((best.get("volume") or {}).get("h24") or 0),
                    "liquidity": float((best.get("liquidity") or {}).get("usd") or 0),
                    "buys24": int(tx.get("buys") or 0),
                    "sells24": int(tx.get("sells") or 0),
                    "pair": str(best.get("pairAddress") or "").lower(),
                    "url": f"https://dexscreener.com/{net()['dex']}/{ca}",
                    "chain": net()["chain"], "chain_label": net()["label"], "pad": net()["pad"],
                    "changes": {k: float((best.get("priceChange") or {}).get(k) or 0) for k in ("m5", "h1", "h6", "h24")},
                }
                await record(out["price"], out["mcap"])
        except Exception as err:
            log.warning("Market read failed: %s", err)
            if hit:
                return hit[0]
        memo["m"] = (out, time.time())
        return out

    @app.get("/api/market/history")
    async def market_history(range: str = "24h"):
        span = {"24h": 86400, "7d": 7 * 86400}.get(range, 86400)
        hit = memo.get("h:" + range)
        if hit and time.time() - hit[1] < 60:
            return hit[0]
        now = int(time.time())
        m = await market()
        pts = []
        if has_store():
            try:
                raw = await redis("ZRANGEBYSCORE", own_key(), str(now - span), "+inf") or []
                for r in raw:
                    t, p, _ = str(r).split(":")
                    pts.append([int(t), float(p)])
            except Exception as err:
                log.warning("Market history read failed: %s", err)
        estimated = False
        if m.get("present") and m.get("price"):
            p_now = m["price"]
            first = pts[0][0] if pts else now
            # fill the start of the window from DEX Screener's % changes until our own record covers it
            for k, ago in (("h24", 86400), ("h6", 21600), ("h1", 3600), ("m5", 300)):
                t = now - ago
                if t < first - 240 and t >= now - span:
                    ch = (m.get("changes") or {}).get(k, 0)
                    pts.append([t, p_now / (1 + ch / 100) if ch > -99 else p_now])
                    estimated = True
            pts.append([now, p_now])
        pts.sort()
        out = {"present": bool(pts), "range": range, "points": pts, "estimated": estimated}
        memo["h:" + range] = (out, time.time())
        return out

    @app.get("/api/market/candles")
    async def market_candles(range: str = "24h"):
        span, size = {"24h": (86400, 1800), "7d": (7 * 86400, 14400)}.get(range, (86400, 1800))
        hit = memo.get("c:" + range)
        if hit and time.time() - hit[1] < 60:
            return hit[0]
        now = int(time.time())
        m = await market()
        pts = []
        if has_store():
            try:
                raw = await redis("ZRANGEBYSCORE", own_key(), str(now - span), "+inf") or []
                for r in raw:
                    t, p, _ = str(r).split(":")
                    pts.append((int(t), float(p)))
            except Exception as err:
                log.warning("Candle read failed: %s", err)
        if m.get("present") and m.get("price"):
            pts.append((now, float(m["price"])))
        pts.sort()
        buckets: dict = {}
        for t, p in pts:
            b = t - t % size
            c = buckets.get(b)
            if c is None:
                buckets[b] = [b, p, p, p, p]
            else:
                c[2] = max(c[2], p)
                c[3] = min(c[3], p)
                c[4] = p
        candles = [buckets[k] for k in sorted(buckets)]
        # a candle opens where the previous one closed, so gaps don't show fake jumps
        for prev, cur in zip(candles, candles[1:]):
            cur[1] = prev[4]
            cur[2] = max(cur[2], prev[4])
            cur[3] = min(cur[3], prev[4])
        out = {"present": bool(candles), "range": range, "size": size, "candles": candles}
        memo["c:" + range] = (out, time.time())
        return out

    # ---------- any token with a mini site ----------
    def pts_key(ca: str) -> str:
        return KEY_PTS if ca == (g.get("ORYNX_TOKEN") or "").lower() else f"orynx:mkt:pts:{ca}"

    def shape(best: dict, ca: str) -> dict:
        tx = (best.get("txns") or {}).get("h24") or {}
        return {
            "present": True,
            "price": float(best.get("priceUsd") or 0),
            "change24": float((best.get("priceChange") or {}).get("h24") or 0),
            "mcap": float(best.get("marketCap") or best.get("fdv") or 0),
            "volume24": float((best.get("volume") or {}).get("h24") or 0),
            "liquidity": float((best.get("liquidity") or {}).get("usd") or 0),
            "buys24": int(tx.get("buys") or 0),
            "sells24": int(tx.get("sells") or 0),
            "url": f"https://dexscreener.com/robinhood/{ca}",
            "changes": {k: float((best.get("priceChange") or {}).get(k) or 0) for k in ("m5", "h1", "h6", "h24")},
        }

    async def record_token(ca: str, price: float, mcap: float):
        if not (has_store() and price > 0):
            return
        try:
            if await redis("SET", f"orynx:mkt:lock:{ca}", "1", "NX", "EX", str(STEP)) is None:
                return
            now = int(time.time())
            key = pts_key(ca)
            await redis("ZADD", key, str(now), f"{now}:{price:.12g}:{mcap:.0f}")
            await redis("ZREMRANGEBYSCORE", key, "-inf", str(now - KEEP))
        except Exception as err:
            log.warning("Token point not saved: %s", err)

    async def token_market(ca: str, dex: str = "robinhood") -> dict:
        hit = memo.get("tm:" + dex + ":" + ca)
        if hit and time.time() - hit[1] < 60:
            return hit[0]
        out = {"present": False}
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                r = await client.get(f"https://api.dexscreener.com/token-pairs/v1/{dex}/{ca}")
                pairs = r.json() if r.status_code == 200 else []
            if isinstance(pairs, list) and pairs:
                best = max(pairs, key=lambda p: float((p.get("liquidity") or {}).get("usd") or 0))
                out = shape(best, ca)
                await record_token(ca, out["price"], out["mcap"])
        except Exception as err:
            log.warning("Token market read failed: %s", err)
            if hit:
                return hit[0]
        memo["tm:" + dex + ":" + ca] = (out, time.time())
        return out

    g["token_market"] = token_market

    async def token_candles(ca: str, rng: str, m: dict) -> dict:
        span, size = {"24h": (86400, 1800), "7d": (7 * 86400, 14400)}.get(rng, (86400, 1800))
        now = int(time.time())
        pts = []
        if has_store():
            try:
                raw = await redis("ZRANGEBYSCORE", pts_key(ca), str(now - span), "+inf") or []
                for r in raw:
                    t, p, _ = str(r).split(":")
                    pts.append((int(t), float(p)))
            except Exception as err:
                log.warning("Token candle read failed: %s", err)
        estimated = False
        if m.get("present") and m.get("price"):
            p_now = float(m["price"])
            first = pts[0][0] if pts else now
            for k, ago in (("h24", 86400), ("h6", 21600), ("h1", 3600)):
                t = now - ago
                if t < first - 240 and t >= now - span:
                    ch = (m.get("changes") or {}).get(k, 0)
                    pts.append((t, p_now / (1 + ch / 100) if ch > -99 else p_now))
                    estimated = True
            pts.append((now, p_now))
        pts.sort()
        buckets: dict = {}
        for t, p in pts:
            b = t - t % size
            c = buckets.get(b)
            if c is None:
                buckets[b] = [b, p, p, p, p]
            else:
                c[2] = max(c[2], p)
                c[3] = min(c[3], p)
                c[4] = p
        candles = [buckets[k] for k in sorted(buckets)]
        for prev, cur in zip(candles, candles[1:]):
            cur[1] = prev[4]
            cur[2] = max(cur[2], prev[4])
            cur[3] = min(cur[3], prev[4])
        return {"present": bool(candles), "range": rng, "size": size, "candles": candles, "estimated": estimated}

    @app.get("/s/{slug}/market", include_in_schema=False)
    async def site_market(slug: str, range: str = "24h"):
        get_site = g.get("get_site")
        s = await get_site(slug.lower()) if get_site else None
        if not s or not s.get("ca"):
            return {"present": False}
        ca = s["ca"]
        rng = range if range in ("24h", "7d") else "24h"
        hit = memo.get(f"sm:{ca}:{rng}")
        if hit and time.time() - hit[1] < 60:
            return hit[0]
        m = await token_market(ca)
        out = {"market": m, "candles": await token_candles(ca, rng, m)}
        memo[f"sm:{ca}:{rng}"] = (out, time.time())
        return out

    @app.get("/api/market/record-all", include_in_schema=False)
    async def record_all():
        """Called every few minutes by a scheduled job so every mini site keeps its own price history."""
        if not has_store():
            return {"ok": False}
        if await redis("SET", "orynx:mkt:lockall", "1", "NX", "EX", "240") is None:
            return {"ok": True, "skipped": True}
        cas = await redis("SMEMBERS", "orynx:site:cas") or []
        if not cas:
            # one time: collect the addresses of mini sites made before this list existed
            cursor = "0"
            for _ in range(40):
                res = await redis("SCAN", cursor, "MATCH", "orynx:site:*", "COUNT", "500") or ["0", []]
                cursor, keys = str(res[0]), res[1] or []
                for k in keys:
                    if k.count(":") != 2 or k == "orynx:site:cas":
                        continue
                    try:
                        raw = await redis("GET", k)
                        c = (json.loads(raw) if raw else {}).get("ca", "")
                    except Exception:
                        c = ""
                    if c:
                        cas.append(c)
                        await redis("SADD", "orynx:site:cas", c)
                if cursor == "0":
                    break
        saved = 0
        cas = sorted(set(c for c in cas if isinstance(c, str) and len(c) == 42))
        async with httpx.AsyncClient(timeout=10) as client:
            for i in range(0, len(cas), 30):
                part = cas[i:i + 30]
                try:
                    r = await client.get("https://api.dexscreener.com/tokens/v1/robinhood/" + ",".join(part))
                    pairs = r.json() if r.status_code == 200 else []
                except Exception as err:
                    log.warning("Bulk market read failed: %s", err)
                    continue
                best: dict = {}
                for p in pairs if isinstance(pairs, list) else []:
                    a = str((p.get("baseToken") or {}).get("address") or "").lower()
                    if a in part and float((p.get("liquidity") or {}).get("usd") or 0) >= float(((best.get(a) or {}).get("liquidity") or {}).get("usd") or 0):
                        best[a] = p
                for a, p in best.items():
                    m = shape(p, a)
                    await record_token(a, m["price"], m["mcap"])
                    saved += 1
        return {"ok": True, "tokens": len(cas), "saved": saved}
