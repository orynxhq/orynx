"""
Red flag scanner: paste a token contract on Robinhood Chain and get a plain-English risk read.

Every check is read straight from the chain (contract code, owner, proxy slot, pons launch,
holder spread). The AI only explains the facts it is given; it never invents findings.
Installed from features.py via install(app, g).
"""
import asyncio
import json

import httpx
import re
import time

from fastapi import HTTPException, Request
from pydantic import BaseModel, Field

ZERO = "0x0000000000000000000000000000000000000000"
DEAD = "0x000000000000000000000000000000000000dead"
TOPIC_TRANSFER = "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
V4_POOL_MANAGER = "0x8366a39cc670b4001a1121b8f6a443a643e40951"  # holds every Uniswap v4 pool's tokens after graduation
SEL_TOKEN_INFO = "0xabb1dc44"  # getTokenInfo() on pons tokens: deployer, logo, description, socials
SNIPE_BLOCKS = 40  # buys this close to the launch block count as sniped (blocks are ~0.25 s)
BUBBLES = 30       # wallets drawn on the bubble map
REPORT_V = 3       # bump when the report changes shape; older saved reports get re-read
SLOT_IMPL = "0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc"  # EIP-1967 implementation slot
CACHE_SECONDS = 300
KEY_SYMBOL = "orynx:scan:symbols"  # ticker -> list of scanned contract addresses

# function selectors that give someone special power over the token
POWERS = {
    "mint": (["40c10f19"], "red", "Someone can mint new tokens",
             "The contract has a mint function. New supply can be created, which dilutes every holder."),
    "pause": (["8456cb59"], "red", "Transfers can be paused",
              "A pause switch can freeze trading, so you may not be able to sell."),
    "blacklist": (["fe575a87", "f9f92be4", "44337ea1", "153b0d1e", "455a4396", "9c0db5f3"], "red", "Wallets can be blocked",
                  "The contract can blacklist addresses, which can stop specific wallets from selling."),
    "fees": (["69fe0e2d", "061c82d0", "0b78f9c0", "0cc835a3", "8b4cee08", "6db79437", "c647b20e", "437823ec"], "amber",
             "Taxes can be changed", "Buy or sell fees can be changed after launch, so the cost to sell may rise."),
    "limits": (["ec28438a", "ea1644d5", "5d0044ca"], "amber", "Wallet or trade limits can be changed",
               "Max transaction or max wallet rules can be tightened later."),
    "trading": (["8a8c523c", "c9567bf9", "c2e5ec04"], "amber", "Trading has an on/off switch",
                "Someone controls when trading is enabled."),
    "upgrade": (["3659cfe6", "4f1ef286"], "red", "Contract code can be upgraded",
                "The logic behind the token can be swapped for new code."),
}

RULES_SCAN = """You are {NAME}, the resident AI dev at Orynx, reviewing a token for red flags before someone buys.
You get FACTS read from Robinhood Chain and FLAGS already computed from them.
Write a short, plain-English take (2 or 3 sentences, max 60 words): what matters most here and why.
Rules: only use the facts given, never invent numbers or findings, no price predictions, no "buy" or "sell" advice,
no hype. If data is missing, say what could not be checked. Dry, honest tone. Answer with the take only."""


class ScanRequest(BaseModel):
    token: str = Field(pattern=r"^0x[0-9a-fA-F]{40}$")


def _for_ai(facts: dict) -> dict:
    """The facts without the bubble map, which is only for drawing."""
    f = dict(facts)
    if f.get("holders"):
        f["holders"] = {k: v for k, v in f["holders"].items() if k != "bubbles"}
    return f


def _has(code: str, selector: str) -> bool:
    return ("63" + selector) in code


def install(app, g):
    chain = g["_chain"]
    rpc, redis, log = g["_rpc"], g["_redis"], g["log"]
    pad, word, text_abi = chain["pad"], chain["word"], chain["text_abi"]
    memo: dict = {}

    async def call(token: str, data: str) -> str:
        try:
            return await rpc("eth_call", [{"to": token, "data": data}, "latest"]) or "0x"
        except Exception:
            return "0x"

    def _find(parent: dict, a: str) -> str:
        while parent.get(a, a) != a:
            parent[a] = parent.get(parent[a], parent[a])
            a = parent[a]
        return a

    async def is_pool(addr: str, token: str) -> bool:
        """A v2/v3-style pool answers token0()/token1(), and one of them is this token."""
        code = await rpc("eth_getCode", [addr, "latest"]) or "0x"
        if len(code) <= 2:
            return False
        t0, t1 = await asyncio.gather(call(addr, "0x0dfe1681"), call(addr, "0xd21220a7"))
        return token.lower() in (("0x" + t0[-40:]).lower() if len(t0) >= 42 else "", ("0x" + t1[-40:]).lower() if len(t1) >= 42 else "")

    async def holders_spread(token: str, start: int, skip: set, market: set, decimals: int, supply: float, dev: str, curve: str = "") -> dict | None:
        """Holder spread plus what the transfers say: dev behaviour, launch snipers, linked wallets and a bubble map."""
        tip = await chain["block_latest"]()
        logs = await asyncio.wait_for(chain["log_window"](token, [TOPIC_TRANSFER], start, tip), 14)
        if len(logs) > 60000 or not supply:
            return None
        unit = 10 ** decimals
        moves = [("0x" + lg["topics"][1][-40:], "0x" + lg["topics"][2][-40:], int(lg.get("data", "0x0") or "0x0", 16),
                  int(lg.get("blockNumber", "0x0"), 16)) for lg in logs]
        # routers and other hubs touch many wallets; treat them like the market, not like a person
        seen: dict = {}
        for a, b, _n, _k in moves:
            seen.setdefault(a, set()).add(b)
            seen.setdefault(b, set()).add(a)
        hubs = {a for a, peers in seen.items() if len(peers) > 25 and a not in skip}
        market = market | hubs
        bal: dict = {}
        links: dict = {}           # wallet pair -> tokens moved directly between them
        sniped: set = set()
        dev_got = dev_sold = 0
        dev_out: set = set()
        for a, b, n, blk in moves:
            bal[a] = bal.get(a, 0) - n
            bal[b] = bal.get(b, 0) + n
            if a in market and b not in skip and b not in market and blk - start <= SNIPE_BLOCKS and b != dev:
                sniped.add(b)
            if a not in skip and b not in skip and a not in market and b not in market and a != b:
                k = (a, b) if a < b else (b, a)
                links[k] = links.get(k, 0) + n
            if dev:
                if b == dev:
                    dev_got += n
                if a == dev:
                    if b in market:
                        dev_sold += n
                    elif b not in skip:
                        dev_out.add(b)
        pct = lambda v: v / unit / supply * 100
        dead = pct(max(0, bal.get(DEAD, 0)))
        held = {a: v for a, v in bal.items() if v > 0 and a not in skip and a not in hubs}
        # liquidity is not a holder: the pons curve, the Uniswap v4 PoolManager and any v2/v3 pool contract
        lp: dict = {}
        for a, label in ((curve, "pons bonding curve"), (V4_POOL_MANAGER, "Uniswap v4 pool")):
            if a and bal.get(a, 0) > 0:
                lp[a] = (label, bal[a])
        hub_bal = sorted(((a, bal[a]) for a in hubs if bal.get(a, 0) > 0 and a not in lp), key=lambda x: x[1], reverse=True)[:6]
        cands = [a for a, _v in sorted(held.items(), key=lambda x: x[1], reverse=True)[:12]] + [a for a, _v in hub_bal]
        found = await asyncio.gather(*(is_pool(a, token) for a in cands), return_exceptions=True)
        for a, hit in zip(cands, found):
            if hit is True:
                lp[a] = ("Uniswap pool", held.pop(a, None) or bal[a])
        rows = sorted(held.items(), key=lambda x: x[1], reverse=True)
        liq = sorted(({"a": a, "label": lb, "pct": round(pct(v), 2)} for a, (lb, v) in lp.items()), key=lambda x: -x["pct"])
        out = {"liquidity": liq, "liquidity_pct": round(sum(x["pct"] for x in liq), 2),
               "count": len(rows), "top1": pct(rows[0][1]) if rows else 0.0,
               "top10": sum(pct(v) for _a, v in rows[:10]), "burned": dead}
        # linked wallets: holders joined by direct wallet-to-wallet transfers
        parent: dict = {}
        for (a, b) in links:
            if a in held and b in held:
                ra, rb = _find(parent, a), _find(parent, b)
                if ra != rb:
                    parent[ra] = rb
        groups: dict = {}
        for a in held:
            groups.setdefault(_find(parent, a), []).append(a)
        clusters = sorted(([m for m in v] for v in groups.values() if len(v) >= 2),
                          key=lambda m: sum(held[x] for x in m), reverse=True)
        out["linked"] = [{"wallets": len(m), "pct": round(sum(pct(held[x]) for x in m), 2)} for m in clusters[:3]]
        snipers_now = [a for a in sniped if a in held]
        out["snipers"] = {"count": len(sniped), "holding": len(snipers_now), "pct": round(sum(pct(held[a]) for a in snipers_now), 2)}
        if dev:
            out["dev"] = {"wallet": dev, "pct": round(pct(max(0, bal.get(dev, 0))), 2),
                          "sold_share": round(dev_sold / dev_got * 100, 1) if dev_got else 0.0,
                          "sent_to": len(dev_out), "linked_pct": round(sum(pct(held[a]) for a in dev_out if a in held), 2)}
        # bubble map: the biggest holders, their links and tags
        top = [a for a, _v in rows[:BUBBLES]]
        if dev and dev in held and dev not in top:
            top.append(dev)
        cid = {a: i for i, m in enumerate(clusters) for a in m}
        nodes = [{"a": x["a"], "p": x["pct"], "c": -1, "t": "lp", "l": x["label"]} for x in liq if x["pct"] > 0] + [{"a": a, "p": round(pct(held[a]), 3), "c": cid.get(a, -1),
                  "t": ("dev" if a == dev else "snipe" if a in sniped else "")} for a in top]
        idx = {n["a"]: i for i, n in enumerate(nodes)}
        edges = [[idx[a], idx[b]] for (a, b) in links if a in idx and b in idx]
        out["bubbles"] = {"nodes": nodes, "links": edges[:120]}
        return out

    async def token_info(token: str) -> dict:
        """pons tokens expose getTokenInfo(): deployer, logo, description and socials."""
        try:
            from eth_abi import decode
            raw = await call(token, SEL_TOKEN_INFO)
            if len(raw) <= 2:
                return {}
            d = decode(["address", "string", "string", "(string,string,string,string,string)"], bytes.fromhex(raw[2:]))
            soc = dict(zip(["x", "telegram", "discord", "website", "farcaster"], [v.strip()[:120] for v in d[3]]))
            return {"deployer": d[0].lower(), "description": d[2].strip()[:300], "socials": {k: v for k, v in soc.items() if v}}
        except Exception:
            return {}

    async def launches_by(dev: str) -> int | None:
        """How many pons launches this wallet made in the recent block window."""
        try:
            tip = await chain["block_latest"]()
            logs = await rpc("eth_getLogs", [{"fromBlock": hex(max(0, tip - 9_000_000)), "toBlock": hex(tip),
                                              "address": chain["PONS_V2"], "topics": [g["T_LAUNCH_PONS"], None, None, pad(dev)]}]) or []
            return len(logs)
        except Exception:
            return None

    async def read_facts(token: str) -> dict:
        facts: dict = {"token": token, "checked": int(time.time()), "missing": []}
        code = (await rpc("eth_getCode", [token, "latest"]) or "0x").lower()
        facts["is_contract"] = len(code) > 2
        if not facts["is_contract"]:
            return facts
        facts["code_size"] = (len(code) - 2) // 2
        name = text_abi(await call(token, "0x06fdde03"))
        symbol = text_abi(await call(token, "0x95d89b41"))
        dec_raw = await call(token, "0x313ce567")
        sup_raw = await call(token, "0x18160ddd")
        facts["name"], facts["symbol"] = name[:40], symbol[:16]
        facts["is_token"] = len(sup_raw) > 2 and len(dec_raw) > 2
        decimals = int(dec_raw, 16) if len(dec_raw) > 2 else 18
        supply = int(sup_raw, 16) / 10 ** decimals if len(sup_raw) > 2 else 0.0
        facts["decimals"], facts["supply"] = decimals, supply
        facts["powers"] = [k for k, (sels, *_r) in POWERS.items() if any(_has(code, s) for s in sels)]
        # ownership
        if _has(code, "8da5cb5b"):
            raw = await call(token, "0x8da5cb5b")
            owner = ("0x" + raw[-40:]).lower() if len(raw) >= 42 else None
            facts["owner"] = owner
            facts["renounced"] = owner in (ZERO, DEAD)
        # proxy
        try:
            slot = await rpc("eth_getStorageAt", [token, SLOT_IMPL, "latest"])
            facts["proxy"] = bool(slot and int(slot, 16) != 0)
        except Exception:
            facts["missing"].append("proxy check")
        # pons launch
        info = None
        try:
            info = await asyncio.wait_for(chain["info_launch"](token), 12)
        except Exception:
            facts["missing"].append("pons launch lookup")
        facts["pons"] = bool(info)
        skip = {ZERO, DEAD, chain["PONS_V2"].lower(), V4_POOL_MANAGER}
        if info:
            market = {info["curve"].lower(), V4_POOL_MANAGER}
            skip |= {info["curve"].lower(), info["pair"].lower()}
            meta = await token_info(token)
            dev = meta.get("deployer", "")
            if meta:
                facts["socials"] = meta.get("socials", {})
                facts["has_description"] = bool(meta.get("description"))
            if dev and dev != ZERO:
                n = await launches_by(dev)
                if n is not None:
                    facts["dev_launches"] = n
            try:
                bond = await chain["bonding_token"](token)
                if bond:
                    facts["bonding"] = {"percent": round(bond["percent"], 1), "graduated": bool(bond["graduated"])}
            except Exception:
                facts["missing"].append("bonding progress")
            try:
                ts = await chain["time_block"](hex(info["block"]))
                if ts:
                    facts["age_hours"] = round((time.time() - ts) / 3600, 1)
            except Exception:
                pass
            try:
                spread = await holders_spread(token, info["block"], skip, market, decimals, supply, dev if dev != ZERO else "", info["curve"].lower())
                if spread:
                    facts["holders"] = spread
                else:
                    facts["missing"].append("holder spread (too much history)")
            except Exception:
                facts["missing"].append("holder spread")
        else:
            facts["missing"].append("holder spread (only read for pons launches)")
        return facts

    def score_for(f: dict, flags: list) -> int:
        """Risk score 0-100. Flags set the base; measured facts fine-tune it, so two clean
        tokens rarely land on the same number. Never below 3: no token is risk-free."""
        reds = sum(1 for x in flags if x["level"] == "red")
        ambers = sum(1 for x in flags if x["level"] == "amber")
        greens = sum(1 for x in flags if x["level"] == "green")
        s = 6 + 25 * reds + 10 * ambers - min(8, 2 * greens)
        h = f.get("holders") or {}
        if h:
            s += min(14, h.get("top10", 0) * 0.2)          # concentration
            s += min(6, h.get("top1", 0) * 0.35)
            d = h.get("dev") or {}
            s += min(6, d.get("pct", 0) * 0.5) + min(5, d.get("sold_share", 0) * 0.05)
            s += min(6, (h.get("snipers") or {}).get("pct", 0) * 0.3)
            s += min(4, ((h.get("linked") or [{}])[0] or {}).get("pct", 0) * 0.3)
            if h.get("count", 0) < 100:
                s += 3
        age = f.get("age_hours")
        if age is not None and age < 72:
            s += 4 if age < 24 else 2
        miss = f.get("missing") or []
        s += sum(8 if m.startswith("holder spread") else 3 for m in miss[:3])   # what we couldn't read counts as risk
        return int(round(max(3, min(100, s))))

    def flags_for(f: dict) -> tuple[list, int]:
        out: list = []
        if not f.get("is_contract"):
            return [{"level": "red", "title": "Not a contract", "detail": "There is no code at this address on Robinhood Chain. It is not a token."}], 100
        if not f.get("is_token"):
            out.append({"level": "red", "title": "Not a standard token", "detail": "It does not answer basic ERC-20 calls like total supply and decimals."})
        for k in f.get("powers", []):
            _s, level, title, detail = POWERS[k]
            if f.get("renounced") and k != "upgrade":
                level = "amber" if level == "red" else level
                detail += " Ownership is renounced, so this likely can't be used anymore."
            out.append({"level": level, "title": title, "detail": detail})
        if f.get("proxy"):
            out.append({"level": "red", "title": "Upgradeable proxy", "detail": "The token points to separate logic that can be replaced."})
        if "owner" in f:
            if f.get("renounced"):
                out.append({"level": "green", "title": "Ownership renounced", "detail": "The owner is the zero or dead address."})
            elif f.get("powers"):
                out.append({"level": "amber", "title": "An owner still holds control", "detail": f"Owner wallet: {f['owner']}."})
        if f.get("pons"):
            b = f.get("bonding") or {}
            note = (" It has graduated and its pool liquidity is locked." if b.get("graduated")
                    else f" Bonding curve {b['percent']}% filled." if "percent" in b else "")
            out.append({"level": "green", "title": "Launched on pons", "detail": "Created by the pons launchpad contract on Robinhood Chain." + note})
        if not f.get("powers") and not f.get("proxy") and f.get("is_token"):
            out.append({"level": "green", "title": "No special powers found", "detail": "No mint, pause, blacklist, tax or upgrade functions were found in the code."})
        h = f.get("holders")
        if h:
            if h["top1"] >= 20:
                out.append({"level": "red", "title": "One wallet holds a lot", "detail": f"The biggest holder has {h['top1']:.1f}% of supply (pool and burn excluded)."})
            elif h["top1"] >= 8:
                out.append({"level": "amber", "title": "Big top holder", "detail": f"The biggest holder has {h['top1']:.1f}% of supply."})
            if h["top10"] >= 50:
                out.append({"level": "amber", "title": "Supply is concentrated", "detail": f"The top 10 wallets hold {h['top10']:.1f}% of supply."})
            if h["count"] < 25:
                out.append({"level": "amber", "title": "Very few holders", "detail": f"Only {h['count']} wallets hold it right now."})
            elif h["top1"] < 8 and h["top10"] < 50:
                out.append({"level": "green", "title": "Healthy holder spread", "detail": f"{h['count']} holders, top 10 hold {h['top10']:.1f}%."})
            if h.get("liquidity_pct"):
                where = ", ".join(f"{x['label']} {x['pct']}%" for x in h["liquidity"][:2])
                out.append({"level": "green", "title": "Liquidity counted apart", "detail": f"{h['liquidity_pct']}% of supply sits in liquidity ({where}). It is not counted as a holder."})
            if h["burned"] >= 0.5:
                out.append({"level": "green", "title": "Supply has been burned", "detail": f"{h['burned']:.2f}% sits in the dead address."})
        if h:
            d = h.get("dev")
            if d:
                if d["sold_share"] >= 50:
                    out.append({"level": "red", "title": "The dev sold most of their bag", "detail": f"The launch wallet has sold {d['sold_share']}% of the tokens it got."})
                elif d["sold_share"] > 0:
                    out.append({"level": "amber", "title": "The dev has sold some", "detail": f"The launch wallet has sold {d['sold_share']}% of the tokens it got."})
                if d["pct"] >= 10:
                    out.append({"level": "red", "title": "The dev holds a big bag", "detail": f"The launch wallet holds {d['pct']}% of supply."})
                elif d["pct"] >= 3:
                    out.append({"level": "amber", "title": "The dev holds a sizeable bag", "detail": f"The launch wallet holds {d['pct']}% of supply."})
                if d["linked_pct"] >= 5:
                    out.append({"level": "red", "title": "Dev-funded wallets hold a lot", "detail": f"Wallets the dev sent tokens to hold {d['linked_pct']}% of supply."})
                elif d["sent_to"] >= 3:
                    out.append({"level": "amber", "title": "The dev spread tokens around", "detail": f"The launch wallet sent tokens to {d['sent_to']} other wallets."})
                if d["sold_share"] == 0 and d["pct"] < 3 and d["sent_to"] == 0:
                    out.append({"level": "green", "title": "The dev hasn't dumped", "detail": "No sells and no hand-offs from the launch wallet."})
            sn = h.get("snipers") or {}
            if sn.get("pct", 0) >= 15:
                out.append({"level": "red", "title": "Sniped at launch", "detail": f"{sn['count']} wallets bought in the first seconds; {sn['holding']} still hold {sn['pct']}% of supply."})
            elif sn.get("pct", 0) >= 5:
                out.append({"level": "amber", "title": "Some launch snipers", "detail": f"{sn['count']} wallets bought in the first seconds and still hold {sn['pct']}% of supply."})
            lk = (h.get("linked") or [None])[0]
            if lk and lk["pct"] >= 10:
                out.append({"level": "red", "title": "Linked wallets hold a lot", "detail": f"{lk['wallets']} wallets that moved tokens between each other hold {lk['pct']}% together. See the bubble map."})
            elif lk and lk["pct"] >= 4:
                out.append({"level": "amber", "title": "Some wallets are linked", "detail": f"{lk['wallets']} connected wallets hold {lk['pct']}% together. See the bubble map."})
        if f.get("dev_launches") is not None and f["dev_launches"] >= 10:
            out.append({"level": "red", "title": "Serial launcher", "detail": f"The dev wallet launched {f['dev_launches']} pons tokens recently."})
        elif f.get("dev_launches") is not None and f["dev_launches"] >= 3:
            out.append({"level": "amber", "title": "The dev launches often", "detail": f"The dev wallet launched {f['dev_launches']} pons tokens recently."})
        if "socials" in f:
            if f["socials"]:
                out.append({"level": "green", "title": "Socials linked", "detail": "Set on pons: " + ", ".join(k.capitalize() if k != "x" else "X" for k in f["socials"]) + "."})
            else:
                out.append({"level": "amber", "title": "No socials linked", "detail": "The creator set no X, Telegram, Discord or website on pons."})
        if f.get("age_hours") is not None and f["age_hours"] < 24:
            out.append({"level": "amber", "title": "Brand new", "detail": f"Launched {f['age_hours']} hours ago. Very little track record."})
        score = score_for(f, out)
        order = {"red": 0, "amber": 1, "green": 2}
        out.sort(key=lambda x: order[x["level"]])
        return out, score

    @app.get("/api/scan")
    async def scan_get(request: Request, token: str = ""):
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", token or ""):
            raise HTTPException(400, "Add ?token= with a 0x contract address.")
        return await run_scan(token.lower(), request)

    async def scan_quiet(token: str) -> dict | None:
        """Scan without a visitor quota or an AI take, for mini sites. Shares the scan cache."""
        token = token.lower()
        hit = memo.get(token)
        if hit and time.time() - hit[1] < CACHE_SECONDS:
            return hit[0]
        try:
            raw = await redis("GET", "orynx:scan:" + token)
            if raw:
                res = json.loads(raw)
                if res.get("v") == REPORT_V:
                    memo[token] = (res, time.time())
                    return res
        except Exception:
            pass
        try:
            facts = await read_facts(token)
        except Exception as err:
            log.warning("Quiet scan failed: %s", err)
            return None
        flags, score = flags_for(facts)
        verdict = "high" if score >= 60 else "medium" if score >= 30 else "low"
        res = {"token": token, "name": facts.get("name", ""), "symbol": facts.get("symbol", ""), "verdict": verdict,
               "score": score, "flags": flags, "take": "", "facts": facts, "v": REPORT_V}
        memo[token] = (res, time.time())
        try:
            await redis("SET", "orynx:scan:" + token, json.dumps(res), "EX", str(CACHE_SECONDS))
        except Exception:
            pass
        return res

    g["scan_quiet"] = scan_quiet
    g["REPORT_V"] = REPORT_V

    @app.get("/api/scan/find")
    async def scan_find(q: str = ""):
        """Turn a ticker like $ORYNX into contract addresses on Robinhood Chain."""
        sym = re.sub(r"[^A-Za-z0-9]", "", q or "").upper()[:16]
        if not sym:
            raise HTTPException(400, "Add ?q= with a ticker.")
        found: dict = {}
        own = g.get("ORYNX_TOKEN") or ""
        if own and sym == "ORYNX":
            found[own] = {"token": own, "name": "Orynx", "symbol": "ORYNX", "liquidity": None, "source": "orynx"}
        try:
            known = await redis("HGET", KEY_SYMBOL, sym)
            for a in json.loads(known or "[]"):
                found.setdefault(a, {"token": a, "name": "", "symbol": sym, "liquidity": None, "source": "scanned"})
        except Exception:
            pass
        try:
            async with httpx.AsyncClient(timeout=6) as client:
                r = await client.get("https://api.dexscreener.com/latest/dex/search", params={"q": sym})
                pairs = r.json().get("pairs") or []
            for p in pairs:
                b = p.get("baseToken") or {}
                if p.get("chainId") != "robinhood" or (b.get("symbol") or "").upper() != sym:
                    continue
                a = (b.get("address") or "").lower()
                if not re.fullmatch(r"0x[0-9a-f]{40}", a):
                    continue
                liq = float((p.get("liquidity") or {}).get("usd") or 0)
                cur = found.get(a)
                if cur is None:
                    found[a] = {"token": a, "name": (b.get("name") or "")[:40], "symbol": sym, "liquidity": liq, "source": "dexscreener"}
                else:
                    cur["name"] = cur["name"] or (b.get("name") or "")[:40]
                    cur["liquidity"] = max(cur["liquidity"] or 0, liq)
        except Exception as err:
            log.warning("Ticker search failed: %s", err)
        out = sorted(found.values(), key=lambda x: (x["source"] != "orynx", -(x["liquidity"] or 0)))
        return {"symbol": sym, "matches": out[:5]}

    async def remember_recent(res: dict):
        """Keep the community's latest scans: a short list for the page, the full result for 7 days."""
        if not (res.get("facts") or {}).get("is_token"):
            return
        row = json.dumps({"token": res["token"], "name": res.get("name", ""), "symbol": res.get("symbol", ""),
                          "verdict": res["verdict"], "score": res["score"], "t": int(time.time()), "v": REPORT_V})
        try:
            await redis("SET", "orynx:scan:last:" + res["token"], json.dumps(res), "EX", "604800")
            old = await redis("LRANGE", "orynx:scan:recent", "0", "59") or []
            for r in old:
                try:
                    if json.loads(r).get("token") == res["token"]:
                        await redis("LREM", "orynx:scan:recent", "0", r)
                except Exception:
                    continue
            await redis("LPUSH", "orynx:scan:recent", row)
            await redis("LTRIM", "orynx:scan:recent", "0", "29")
            memo.pop("__recent", None)
        except Exception as err:
            log.warning("Recent scan not saved: %s", err)

    @app.get("/api/scan/recent")
    async def scan_recent():
        hit = memo.get("__recent")
        if hit and time.time() - hit[1] < 20:
            return hit[0]
        items = []
        try:
            for r in await redis("LRANGE", "orynx:scan:recent", "0", "11") or []:
                try:
                    items.append(json.loads(r))
                except Exception:
                    continue
        except Exception as err:
            log.warning("Recent scans read failed: %s", err)
        for it in items:
            if it.get("v") == REPORT_V:
                continue
            try:
                saved = json.loads(await redis("GET", "orynx:scan:last:" + it["token"]) or "null")
                if saved and saved.get("facts"):
                    _fl, sc = flags_for(saved["facts"])
                    it["score"] = sc
                    it["verdict"] = "high" if sc >= 60 else "medium" if sc >= 30 else "low"
            except Exception:
                continue
        res = {"items": items}
        memo["__recent"] = (res, time.time())
        return res

    @app.get("/api/scan/last")
    async def scan_last(token: str = ""):
        if not re.fullmatch(r"0x[0-9a-fA-F]{40}", token or ""):
            raise HTTPException(400, "Add ?token= with a 0x contract address.")
        try:
            raw = await redis("GET", "orynx:scan:last:" + token.lower())
        except Exception:
            raw = None
        if not raw:
            raise HTTPException(404, "No saved scan for that token. Run a fresh scan.")
        res = json.loads(raw)
        if res.get("v") != REPORT_V:
            # saved before the scanner learned new checks: read the chain again (no AI take, no quota)
            fresh = await scan_quiet(token.lower())
            if fresh and fresh.get("v") == REPORT_V:
                try:
                    await redis("SET", "orynx:scan:last:" + token.lower(), json.dumps(fresh))
                except Exception:
                    pass
                return fresh
        return res

    async def remember_symbol(symbol: str, token: str):
        sym = re.sub(r"[^A-Za-z0-9]", "", symbol or "").upper()[:16]
        if not sym:
            return
        try:
            have = json.loads(await redis("HGET", KEY_SYMBOL, sym) or "[]")
            if token not in have:
                await redis("HSET", KEY_SYMBOL, sym, json.dumps((have + [token])[-5:]))
        except Exception:
            pass

    @app.post("/api/scan")
    async def scan(data: ScanRequest, request: Request):
        return await run_scan(data.token.lower(), request)

    async def run_scan(token: str, request: Request):
        hit = memo.get(token)
        if hit and time.time() - hit[1] < CACHE_SECONDS:
            return hit[0]
        try:
            raw = await redis("GET", "orynx:scan:" + token)
            if raw:
                res = json.loads(raw)
                if res.get("v") == REPORT_V:
                    memo[token] = (res, time.time())
                    return res
        except Exception:
            pass
        who, holder = await g["who_and_holder"](request)
        g["check_limit"](who, "scan", holder)
        try:
            facts = await read_facts(token)
        except Exception as err:
            log.warning("Scan failed: %s", err)
            raise HTTPException(502, "Couldn't read that contract from Robinhood Chain right now. Try again in a minute.")
        flags, score = flags_for(facts)
        verdict = "high" if score >= 60 else "medium" if score >= 30 else "low"
        take = ""
        if g["client_ai"] and facts.get("is_contract"):
            try:
                take = (await g["ask_ai"](g["MODEL_TEXT"], RULES_SCAN.replace("{NAME}", g["NAME_BOT"]),
                                          "FACTS:\n" + json.dumps(_for_ai(facts)) + "\n\nFLAGS:\n" + json.dumps(flags) +
                                          f"\n\nRisk score {score}/100 ({verdict}).", 220, timeout=40)).strip()
            except Exception as err:
                log.warning("Scan take failed: %s", err)
        res = {"token": token, "name": facts.get("name", ""), "symbol": facts.get("symbol", ""), "verdict": verdict,
               "score": score, "flags": flags, "take": take[:600], "facts": facts, "v": REPORT_V}
        g["add_usage"](who, "scan")
        try:
            await redis("INCR", "orynx:count:scans")
        except Exception:
            pass
        await remember_symbol(res["symbol"], token)
        await remember_recent(res)
        memo[token] = (res, time.time())
        try:
            await redis("SET", "orynx:scan:" + token, json.dumps(res), "EX", str(CACHE_SECONDS))
        except Exception:
            pass
        return res
