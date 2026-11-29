"""
Dev wallet checker: find the wallet that launched a pons token and show what it did with its tokens.
Everything is read from Robinhood Chain: the pons TokenLaunched event, the launch transaction,
and every transfer in and out of the dev wallet.
"""

import asyncio
import json
import time

from fastapi import HTTPException, Request

TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
DEAD = {"0x000000000000000000000000000000000000dead", "0x0000000000000000000000000000000000000000"}
CACHE_SECONDS = 300


def install(app, g):
    chain = g["_chain"]
    rpc, redis, log = g["_rpc"], g["_redis"], g["log"]
    pad = chain["pad"]
    memo: dict = {}

    async def call(to: str, data: str) -> str:
        try:
            return await rpc("eth_call", [{"to": to, "data": data}, "latest"]) or "0x"
        except Exception:
            return "0x"

    async def launch_tx(token: str, block: int) -> str | None:
        logs = await rpc("eth_getLogs", [{"fromBlock": hex(block), "toBlock": hex(block), "address": chain["PONS_V2"],
                                          "topics": [g["T_LAUNCH_PONS"], pad(token)]}]) or []
        return logs[0]["transactionHash"] if logs else None

    async def read_dev(token: str) -> dict:
        info = await chain["info_launch"](token)
        if not info:
            raise HTTPException(404, "This token wasn't launched through pons V2, so there's no launch wallet to check.")
        txh = await launch_tx(token, info["block"])
        if not txh:
            raise HTTPException(502, "Couldn't find the launch transaction. Try again in a minute.")
        tx = await rpc("eth_getTransactionByHash", [txh]) or {}
        dev = (tx.get("from") or "").lower()
        if not dev:
            raise HTTPException(502, "Couldn't read the launch transaction. Try again in a minute.")
        dec_raw = await call(token, "0x313ce567")
        decimals = int(dec_raw, 16) if dec_raw not in ("0x", "") else 18
        sup_raw = await call(token, "0x18160ddd")
        supply = int(sup_raw, 16) / 10 ** decimals if sup_raw not in ("0x", "") else 0
        unit = 10 ** decimals
        pools = {info.get("curve", "").lower(), info.get("pair", "").lower(), chain["PONS_V2"].lower()}
        start = info["block"]
        tip = await chain["block_latest"]()
        out_logs, in_logs = await asyncio.wait_for(asyncio.gather(
            chain["log_window"](token, [TOPIC_TRANSFER, pad(dev)], start, tip),
            chain["log_window"](token, [TOPIC_TRANSFER, None, pad(dev)], start, tip)), 20)
        launch_buy = bought = received = sold = burned = moved = 0.0
        wallets: dict = {}
        first_sell = None
        for lg in in_logs:
            src = "0x" + lg["topics"][1][-40:]
            n = int(lg.get("data", "0x0") or "0x0", 16) / unit
            if lg.get("transactionHash") == txh:
                launch_buy += n
            elif src.lower() in pools:
                bought += n
            else:
                received += n
        for lg in out_logs:
            dst = ("0x" + lg["topics"][2][-40:]).lower()
            n = int(lg.get("data", "0x0") or "0x0", 16) / unit
            if dst in DEAD:
                burned += n
            elif dst in pools:
                sold += n
                if first_sell is None:
                    first_sell = int(lg["blockNumber"], 16)
            else:
                moved += n
                wallets[dst] = wallets.get(dst, 0) + n
        bal_raw = await call(token, "0x70a08231" + pad(dev)[2:])
        balance = int(bal_raw, 16) / unit if bal_raw not in ("0x", "") else 0.0
        got = launch_buy + bought + received
        nonce = int(await rpc("eth_getTransactionCount", [dev, "latest"]) or "0x0", 16)
        first_sell_after = None
        if first_sell is not None:
            t0, t1 = await chain["time_block"](hex(start)), await chain["time_block"](hex(first_sell))
            if t0 and t1:
                first_sell_after = max(0, t1 - t0)
        pct = (lambda v: round(v / supply * 100, 3) if supply else 0.0)
        facts = {"token": token, "dev": dev, "launch_tx": txh, "launch_block": start, "checked": int(time.time()),
                 "supply": supply, "launch_buy": launch_buy, "bought": bought, "received": received,
                 "sold": sold, "burned": burned, "moved": moved, "wallets_moved_to": len(wallets),
                 "balance": balance, "balance_pct": pct(balance), "launch_buy_pct": pct(launch_buy),
                 "sold_share": round(sold / got * 100, 1) if got else 0.0, "first_sell_after": first_sell_after,
                 "dev_txs": nonce}
        meta = await chain["info_token"](token)
        facts["name"], facts["symbol"] = meta.get("name", ""), meta.get("symbol", "")
        return facts

    def flags_for(f: dict) -> tuple[list, str]:
        flags = []
        if f["sold_share"] >= 50:
            flags.append({"level": "red", "title": "The dev sold most of their tokens",
                          "detail": f"{f['sold_share']}% of what the launch wallet got has gone back into the pool."})
        elif f["sold"] > 0:
            flags.append({"level": "amber", "title": "The dev has sold some tokens",
                          "detail": f"{f['sold_share']}% of what the launch wallet got has been sold so far."})
        else:
            flags.append({"level": "green", "title": "The dev hasn't sold", "detail": "No sells from the launch wallet into the pool."})
        if f["first_sell_after"] is not None and f["first_sell_after"] < 3600:
            flags.append({"level": "red", "title": "First sell came fast",
                          "detail": f"The dev's first sell landed {max(1, f['first_sell_after'] // 60)} min after launch."})
        if f["wallets_moved_to"] >= 5:
            flags.append({"level": "red", "title": "Tokens spread across many wallets",
                          "detail": f"The dev sent tokens to {f['wallets_moved_to']} other wallets. That can hide a bigger position."})
        elif f["wallets_moved_to"] > 0:
            flags.append({"level": "amber", "title": "Tokens moved to other wallets",
                          "detail": f"The dev sent tokens to {f['wallets_moved_to']} other wallet(s)."})
        if f["balance_pct"] >= 10:
            flags.append({"level": "red", "title": "The dev holds a big bag", "detail": f"The launch wallet still holds {f['balance_pct']}% of supply."})
        elif f["balance_pct"] >= 3:
            flags.append({"level": "amber", "title": "The dev holds a sizeable bag", "detail": f"The launch wallet holds {f['balance_pct']}% of supply."})
        elif f["balance"] > 0:
            flags.append({"level": "green", "title": "The dev still holds", "detail": f"The launch wallet holds {f['balance_pct']}% of supply."})
        if f["burned"] > 0:
            flags.append({"level": "green", "title": "The dev burned tokens", "detail": f"{f['burned']:,.0f} tokens sent to the dead address."})
        reds = sum(1 for x in flags if x["level"] == "red")
        ambers = sum(1 for x in flags if x["level"] == "amber")
        verdict = "High risk" if reds >= 2 else "Watch closely" if reds or ambers >= 2 else "Looks clean"
        return flags, verdict

    @app.get("/api/devcheck")
    async def devcheck(request: Request, token: str = ""):
        token = token.strip().lower()
        if not (len(token) == 42 and token.startswith("0x")):
            raise HTTPException(400, "Paste a token contract address (0x… 42 characters).")
        hit = memo.get(token)
        if hit and time.time() - hit[1] < CACHE_SECONDS:
            return hit[0]
        try:
            raw = await redis("GET", "orynx:dev:" + token)
            if raw:
                res = json.loads(raw)
                memo[token] = (res, time.time())
                return res
        except Exception:
            pass
        who, holder = await g["who_and_holder"](request)
        g["check_limit"](who, "scan", holder)
        try:
            facts = await read_dev(token)
        except HTTPException:
            raise
        except Exception as err:
            log.warning("Dev check failed: %s", err)
            raise HTTPException(502, "Couldn't read this token's history from Robinhood Chain right now. Try again in a minute.")
        flags, verdict = flags_for(facts)
        res = {"ok": True, "facts": facts, "flags": flags, "verdict": verdict}
        memo[token] = (res, time.time())
        try:
            await redis("SET", "orynx:dev:" + token, json.dumps(res), "EX", str(CACHE_SECONDS))
        except Exception:
            pass
        return res
