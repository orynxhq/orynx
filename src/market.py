"""Live $ORYNX market numbers from DEX Screener for the home page token card."""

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

    async def record(price: float, mcap: float):
        """Keep one price point about every 5 minutes, shared by every server instance."""
        if not (has_store() and price > 0):
            return
        try:
            if await redis("SET", "orynx:mkt:lock", "1", "NX", "EX", str(STEP)) is None:
                return
            now = int(time.time())
            await redis("ZADD", KEY_PTS, str(now), f"{now}:{price:.12g}:{mcap:.0f}")
            await redis("ZREMRANGEBYSCORE", KEY_PTS, "-inf", str(now - KEEP))
        except Exception as err:
            log.warning("Market point not saved: %s", err)

    @app.get("/api/market")
    async def market():
        ca = (g.get("ORYNX_TOKEN") or "").lower()
        if not ca:
            return {"present": False}
        hit = memo.get("m")
        if hit and time.time() - hit[1] < 60:
            return hit[0]
        out = {"present": False}
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                r = await client.get(f"https://api.dexscreener.com/token-pairs/v1/robinhood/{ca}")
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
                    "url": f"https://dexscreener.com/robinhood/{ca}",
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
                raw = await redis("ZRANGEBYSCORE", KEY_PTS, str(now - span), "+inf") or []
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
                raw = await redis("ZRANGEBYSCORE", KEY_PTS, str(now - span), "+inf") or []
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
        for i in range(1, len(candles)):
            prev_close = candles[i - 1][4]
            candles[i][1] = prev_close
            candles[i][2] = max(candles[i][2], prev_close)
            candles[i][3] = min(candles[i][3], prev_close)
        out = {"present": bool(candles), "range": range, "size": size, "candles": candles}
        memo["c:" + range] = (out, time.time())
        return out
