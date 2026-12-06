"""
Rewards: referral dashboard + tasks with a hard cap of 50 paid reward slots.

Money side: 50 slots x $2 in $ORYNX, paid by hand by the team. This module
never holds a key and never sends tokens; it only tracks who qualifies.

Storage: Upstash Redis through the shared `_redis` helper, keys under
"orynx:rewards:*". Values are JSON strings.

Slot cap: a slot is taken with LPOP on the free list (slots given back by a
void claim) or INCR on the assigned counter. Any INCR result above the cap is
undone right away, so the number of occupied slots can never pass SLOTS.
"""

import hashlib
import json
import re
import secrets
import time

from fastapi import HTTPException, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

SLOTS = 50
REWARD_USD = 2
HOLD_USD = 3.0
HOLD_HOURS = 24
CHECK_EVERY = 3000          # seconds between balance checks of one hold claim
CLAIM_PER_IP_HOUR = 5
ADMIN_TRIES = 10  # wrong admin keys allowed per IP per hour
POINTS = {"kit": 10, "share": 5, "referral": 20}

P = "orynx:rewards:"
K_ASSIGNED = P + "assigned"         # counter of slot numbers handed out (never above SLOTS)
K_FREE = P + "free"                 # list of slot numbers given back by void claims
K_POINTS = P + "points"             # zset wallet -> points
K_CLAIMS = P + "claims"             # set of wallets with a claim
K_WAIT = P + "waitlist"             # list of json
K_WAIT_SEEN = P + "waitlist:seen"   # set of wallets on the waitlist

COOKIE_REF = "orynx_rref"
COOKIE_DEV = "orynx_dev"
RE_WALLET = re.compile(r"^0x[0-9a-f]{40}$")
RE_HANDLE = re.compile(r"^[a-z0-9_]{1,15}$")
RE_CODE = re.compile(r"^rw_[a-z0-9]{6}$")
RE_POST = re.compile(r"^https?://(?:www\.|mobile\.)?(?:x|twitter)\.com/([A-Za-z0-9_]{1,15})/status/(\d{5,25})(?:[/?#].*)?$")


def k_user(w): return P + "user:" + w
def k_code(c): return P + "code:" + c
def k_handle(h): return P + "xh:" + h
def k_claim(w): return P + "claim:" + w
def k_lock_w(w): return P + "lock:w:" + w
def k_lock_x(h): return P + "lock:x:" + h
def k_refcount(c): return P + "refcount:" + c
def k_post(w): return P + "post:" + w


def tidy_handle(v: str) -> str:
    return re.sub(r"^@", "", (v or "").strip()).lower()


class ConnectIn(BaseModel):
    wallet: str = Field(min_length=42, max_length=42)
    x_handle: str = Field(min_length=1, max_length=16)


class ClaimIn(BaseModel):
    type: str = Field(pattern=r"^(hold|refer)$")


class PostIn(BaseModel):
    url: str = Field(min_length=10, max_length=300)


class RefIn(BaseModel):
    code: str = Field(min_length=9, max_length=9)


class KitDoneIn(BaseModel):
    name: str = Field(default="", max_length=80)
    ticker: str = Field(default="", max_length=20)
    tagline: str = Field(default="", max_length=600)
    roast: str = Field(default="", max_length=2000)
    mode: str = Field(default="ai", max_length=8)
    sig: str = Field(min_length=16, max_length=64)
    logo_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    logo_sig: str = Field(min_length=16, max_length=64)


class WaitIn(BaseModel):
    wallet: str = Field(min_length=42, max_length=42)


class AdminAct(BaseModel):
    key: str = Field(min_length=8, max_length=200)
    wallet: str = Field(min_length=42, max_length=42)
    action: str = Field(default="approve", pattern=r"^(approve|void)$")


class AdminPaid(BaseModel):
    key: str = Field(min_length=8, max_length=200)
    wallet: str = Field(min_length=42, max_length=42)
    tx_hash: str = Field(pattern=r"^0x[0-9a-fA-F]{64}$")


# ---------------------------------------------------------------------------
# Core (no FastAPI here, so tests can drive it with a fake Redis)
# ---------------------------------------------------------------------------

async def jget(redis, key):
    raw = await redis("GET", key)
    if not raw:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return None


async def jset(redis, key, value):
    await redis("SET", key, json.dumps(value, separators=(",", ":")))


async def take_slot(redis) -> int | None:
    """Return a slot number 1..SLOTS, or None when all slots are taken."""
    back = await redis("LPOP", K_FREE)
    if back:
        return int(back)
    n = int(await redis("INCR", K_ASSIGNED))
    if n > SLOTS:
        await redis("DECR", K_ASSIGNED)
        return None
    return n


async def give_back_slot(redis, slot: int) -> None:
    if 1 <= int(slot) <= SLOTS:
        await redis("RPUSH", K_FREE, str(int(slot)))


async def slots_taken(redis) -> int:
    assigned = int(await redis("GET", K_ASSIGNED) or 0)
    free = int(await redis("LLEN", K_FREE) or 0)
    return max(0, min(SLOTS, assigned) - free)


async def start_claim(redis, wallet: str, handle: str, kind: str, extra: dict | None = None) -> dict:
    """Lock wallet and X handle, then take a slot. Raises ValueError on a duplicate."""
    if not await redis("SET", k_lock_w(wallet), kind, "NX"):
        raise ValueError("This wallet already has a reward claim.")
    if not await redis("SET", k_lock_x(handle), wallet, "NX"):
        await redis("DEL", k_lock_w(wallet))
        raise ValueError("This X account already has a reward claim.")
    slot = await take_slot(redis)
    if slot is None:
        await redis("DEL", k_lock_w(wallet))
        await redis("DEL", k_lock_x(handle))
        return {"waitlist": True}
    now = int(time.time())
    claim = {"wallet": wallet, "x_handle": handle, "type": kind, "status": "verifying" if kind == "hold" else "pending",
             "slot_number": slot, "tx_hash": "", "created_at": now, **(extra or {})}
    await jset(redis, k_claim(wallet), claim)
    await redis("SADD", K_CLAIMS, wallet)
    return {"waitlist": False, "slot": slot, "claim": claim}


async def void_claim(redis, wallet: str, reason: str) -> dict | None:
    claim = await jget(redis, k_claim(wallet))
    if not claim or claim["status"] in ("void", "paid"):
        return claim
    claim["status"] = "void"
    claim["void_reason"] = reason
    claim["voided_at"] = int(time.time())
    await jset(redis, k_claim(wallet), claim)
    await give_back_slot(redis, claim["slot_number"])
    return claim


async def add_points(redis, wallet: str, task: str) -> None:
    await redis("ZINCRBY", K_POINTS, str(POINTS[task]), wallet)
    user = await jget(redis, k_user(wallet))
    if user:
        user["points"] = int(user.get("points", 0)) + POINTS[task]
        await jset(redis, k_user(wallet), user)


async def check_hold(redis, claim: dict, balance: float, now: float | None = None) -> dict:
    """Apply one balance reading to a hold claim: void it, keep it, or move it to review after 24 hours."""
    now = now or time.time()
    if claim.get("type") != "hold" or claim.get("status") != "verifying":
        return claim
    if balance + 1e-9 < float(claim.get("hold_tokens", 0)):
        return await void_claim(redis, claim["wallet"], "Balance dropped under the $3 hold amount.")
    claim["last_check"] = int(now)
    claim["last_balance"] = balance
    if now - claim["created_at"] >= HOLD_HOURS * 3600:
        claim["status"] = "pending"
        claim["held_until"] = int(now)
    await jset(redis, k_claim(claim["wallet"]), claim)
    return claim


# ---------------------------------------------------------------------------
# HTTP
# ---------------------------------------------------------------------------


def snapshot_rows(balances: dict, skip: set, pool: float, decimals: int) -> dict:
    """Airdrop split from raw token balances: drop contracts, burn and team wallets, then share `pool` by weight.
    Amounts are rounded down to 6 decimals so the total never goes over the pool."""
    skip = {a.lower() for a in skip}
    held = {a.lower(): v for a, v in balances.items() if v > 0 and a.lower() not in skip}
    total = sum(held.values())
    rows = []
    for a, v in sorted(held.items(), key=lambda kv: -kv[1]):
        share = v / total if total else 0.0
        amount = int(pool * share * 1_000_000) / 1_000_000
        rows.append({"address": a, "balance": v / 10 ** decimals, "share": share, "amount": amount})
    return {"holders": len(rows), "eligible": total / 10 ** decimals if total else 0.0,
            "pool": pool, "sent": round(sum(r["amount"] for r in rows), 6), "rows": rows}

def install(app, g):
    redis, log = g["_redis"], g["log"]
    read_cookie, id_visitor = g["read_cookie"], g["id_visitor"]
    sign_content = g["sign_content"]

    def ready():
        if not (g["REDIS_URL"] and g["REDIS_TOKEN"]):
            raise HTTPException(503, "Rewards are warming up. Try again later.")

    def ip_hash(request: Request) -> str:
        return hashlib.sha256(("rw:" + id_visitor(request)).encode()).hexdigest()[:20]

    def device(request: Request, response: Response | None = None) -> str:
        dev = request.cookies.get(COOKIE_DEV, "")
        if not re.fullmatch(r"[0-9a-f]{24}", dev):
            dev = secrets.token_hex(12)
            if response is not None:
                response.set_cookie(COOKIE_DEV, dev, max_age=365 * 86400, httponly=True, secure=True, samesite="lax")
        return dev

    def session(request: Request, wallet: str = "") -> str:
        address = (read_cookie(request) or "").lower()
        if not address:
            raise HTTPException(401, "Connect your wallet on Orynx first.")
        if wallet and wallet.lower() != address:
            raise HTTPException(403, "That wallet isn't the one you signed in with.")
        return address

    def admin_ok(key: str):
        if not g["ADMIN_KEY"] or not key or not secrets.compare_digest(key, g["ADMIN_KEY"]):
            raise HTTPException(403, "Wrong key.")

    async def admin_guard(request: Request, key: str):
        """Check the admin key, and lock an IP out for the hour after 10 wrong tries."""
        hour = int(time.time() // 3600)
        fk = f"{P}adminfail:{ip_hash(request)}:{hour}"
        if int(await redis("GET", fk) or 0) >= ADMIN_TRIES:
            raise HTTPException(429, "Too many wrong keys from this connection. Try again in an hour.")
        try:
            admin_ok(key)
        except HTTPException:
            n = await redis("INCR", fk)
            if n == 1:
                await redis("EXPIRE", fk, "3600")
            raise

    async def price_usd() -> float:
        tm = g.get("token_market")
        if not tm or not g.get("ORYNX_TOKEN"):
            return 0.0
        try:
            m = await tm(g["ORYNX_TOKEN"], (g.get("TOKEN_NET") or {}).get("dex", "robinhood"))
            return float(m.get("price") or 0) if m.get("present") else 0.0
        except Exception as err:
            log.warning("Rewards price read failed: %s", err)
            return 0.0

    async def full() -> bool:
        return await slots_taken(redis) >= SLOTS

    async def task_states(wallet: str, user: dict) -> dict:
        claim = await jget(redis, k_claim(wallet))
        post = await jget(redis, k_post(wallet))
        refs = int(await redis("GET", k_refcount(user["ref_code"])) or 0)
        share = "done" if post and post.get("status") == "approved" else ("review" if post else "todo")
        hold = "todo"
        if claim and claim["type"] == "hold":
            hold = {"verifying": "review", "pending": "review", "approved": "done", "paid": "done", "void": "todo"}[claim["status"]]
        return {"kit": "done" if user.get("kit_done") else "todo", "share": share,
                "invite": "done" if refs >= 1 else "todo", "hold": hold, "_refs": refs, "_claim": claim, "_post": post}

    # ---- referral cookie and kit completion ----

    @app.post("/api/rewards/ref")
    async def rewards_ref(data: RefIn, request: Request, response: Response):
        code = data.code.lower()
        if not RE_CODE.fullmatch(code):
            raise HTTPException(400, "Unknown referral code.")
        device(request, response)
        if not request.cookies.get(COOKIE_REF):
            response.set_cookie(COOKIE_REF, code, max_age=30 * 86400, httponly=True, secure=True, samesite="lax")
        return {"ok": True}

    @app.post("/api/rewards/kit-done")
    async def rewards_kit_done(data: KitDoneIn, request: Request, response: Response):
        ready()
        if not data.name.strip():
            raise HTTPException(400, "Pick a name first.")
        if not secrets.compare_digest(sign_content("kit", data.name, data.ticker, data.tagline, data.roast, data.mode), data.sig):
            raise HTTPException(400, "Only kits built on Orynx count.")
        if not secrets.compare_digest(sign_content("logo", data.logo_hash), data.logo_sig):
            raise HTTPException(400, "Only logos made on Orynx count.")
        if not await redis("SET", P + "kitused:" + data.sig, "1", "NX", "EX", str(60 * 86400)):
            return {"ok": True, "counted": False}
        out = {"ok": True, "counted": True, "referral": False}
        wallet = (read_cookie(request) or "").lower()
        dev = device(request, response)
        # the builder's own task
        if wallet:
            user = await jget(redis, k_user(wallet))
            if user and not user.get("kit_done"):
                user["kit_done"] = True
                await jset(redis, k_user(wallet), user)
                await add_points(redis, wallet, "kit")
        # the person who invited them
        code = request.cookies.get(COOKIE_REF, "")
        if RE_CODE.fullmatch(code or ""):
            owner = await redis("GET", k_code(code))
            ref_user = await jget(redis, k_user(owner)) if owner else None
            iph = ip_hash(request)
            self_ref = ref_user and (owner == wallet or ref_user.get("ip_hash") == iph or ref_user.get("device") == dev)
            if ref_user and not self_ref:
                first_dev = await redis("SET", P + "invited:dev:" + dev, code, "NX")
                first_wal = (await redis("SET", P + "invited:w:" + wallet, code, "NX")) if wallet else True
                if first_dev and first_wal:
                    ref = {"ref_code": code, "invited_wallet": wallet, "invited_device": dev, "kit_completed": True,
                           "created_at": int(time.time())}
                    await redis("RPUSH", P + "refs:" + code, json.dumps(ref))
                    await redis("INCR", k_refcount(code))
                    await add_points(redis, owner, "referral")
                    out["referral"] = True
        return out

    # ---- profile ----

    @app.post("/api/rewards/connect")
    async def rewards_connect(data: ConnectIn, request: Request, response: Response):
        ready()
        wallet = session(request, data.wallet)
        handle = tidy_handle(data.x_handle)
        if not RE_HANDLE.fullmatch(handle):
            raise HTTPException(400, "Use your X handle, like @orynxhq.")
        user = await jget(redis, k_user(wallet))
        if user and user.get("x_handle") == handle:
            return {"ref_code": user["ref_code"], "x_handle": handle}
        if user and await jget(redis, k_claim(wallet)):
            raise HTTPException(409, "Your X account can't change after you claim.")
        if not await redis("SET", k_handle(handle), wallet, "NX"):
            if (await redis("GET", k_handle(handle))) != wallet:
                raise HTTPException(409, "That X account is already linked to another wallet.")
        if user:
            await redis("DEL", k_handle(user["x_handle"]))
            user["x_handle"] = handle
        else:
            code = ""
            for _ in range(8):
                code = "rw_" + "".join(secrets.choice("abcdefghjkmnpqrstuvwxyz23456789") for _ in range(6))
                if await redis("SET", k_code(code), wallet, "NX"):
                    break
            user = {"wallet": wallet, "x_handle": handle, "ref_code": code, "points": 0, "created_at": int(time.time()),
                    "ip_hash": ip_hash(request), "device": device(request, response), "kit_done": False}
            await redis("ZADD", K_POINTS, "NX", "0", wallet)
        await jset(redis, k_user(wallet), user)
        return {"ref_code": user["ref_code"], "x_handle": handle}

    @app.get("/api/rewards/me")
    async def rewards_me(request: Request, wallet: str = ""):
        ready()
        me = session(request, wallet)
        user = await jget(redis, k_user(me))
        taken = await slots_taken(redis)
        base = {"wallet": me, "slots_taken": taken, "slots_left": SLOTS - taken, "full": taken >= SLOTS}
        if not user:
            return {**base, "connected": False}
        st = await task_states(me, user)
        claim = st.pop("_claim")
        post = st.pop("_post")
        refs = st.pop("_refs")
        return {**base, "connected": True, "x_handle": user["x_handle"], "ref_code": user["ref_code"],
                "ref_link": f"https://orynxai.xyz/?ref={user['ref_code']}", "points": int(user.get("points", 0)),
                "referrals": refs, "tasks": st,
                "post": {"url": post["url"], "status": post["status"]} if post else None,
                "claim": {k: claim.get(k) for k in ("type", "status", "slot_number", "tx_hash", "created_at", "void_reason")} if claim else None,
                "can_claim": {"hold": not claim, "refer": not claim and refs >= 1 and bool(post)}}

    @app.get("/api/rewards/stats")
    async def rewards_stats():
        ready()
        taken = await slots_taken(redis)
        raw = await redis("ZREVRANGE", K_POINTS, "0", "19", "WITHSCORES") or []
        top = []
        for i in range(0, len(raw), 2):
            user = await jget(redis, k_user(raw[i]))
            if user and int(float(raw[i + 1])) > 0:
                top.append({"handle": user["x_handle"], "points": int(float(raw[i + 1]))})
        return {"slots_total": SLOTS, "slots_taken": taken, "slots_left": SLOTS - taken, "reward_usd": REWARD_USD, "top": top}

    # ---- tasks and claims ----

    @app.post("/api/rewards/submit-post")
    async def rewards_post(data: PostIn, request: Request):
        ready()
        me = session(request)
        user = await jget(redis, k_user(me))
        if not user:
            raise HTTPException(400, "Link your X account first.")
        m = RE_POST.match(data.url.strip())
        if not m:
            raise HTTPException(400, "Paste the link to your post, like x.com/you/status/123.")
        if m.group(1).lower() != user["x_handle"]:
            raise HTTPException(400, f"That post isn't from @{user['x_handle']}.")
        old = await jget(redis, k_post(me))
        if old and old.get("status") == "approved":
            return {"ok": True, "status": "approved"}
        await jset(redis, k_post(me), {"url": m.group(0), "status": "review", "created_at": int(time.time())})
        if not old:
            await add_points(redis, me, "share")
        return {"ok": True, "status": "review"}

    @app.post("/api/rewards/claim")
    async def rewards_claim(data: ClaimIn, request: Request):
        ready()
        me = session(request)
        bucket = P + "rl:" + ip_hash(request) + ":" + str(int(time.time() // 3600))
        n = int(await redis("INCR", bucket))
        if n == 1:
            await redis("EXPIRE", bucket, "3700")
        if n > CLAIM_PER_IP_HOUR:
            raise HTTPException(429, "Too many claims from this network. Try again in an hour.")
        user = await jget(redis, k_user(me))
        if not user:
            raise HTTPException(400, "Link your X account first.")
        if await jget(redis, k_claim(me)):
            raise HTTPException(409, "This wallet already has a reward claim.")
        if await full():
            return {"waitlist": True, "message": "Slots full, join the waitlist."}
        extra = {}
        if data.type == "refer":
            refs = int(await redis("GET", k_refcount(user["ref_code"])) or 0)
            if refs < 1:
                raise HTTPException(400, "You need 1 friend who finishes a kit with your link.")
            if not await jget(redis, k_post(me)):
                raise HTTPException(400, "Share your link on X and submit the post first.")
        else:
            price = await price_usd()
            if price <= 0:
                raise HTTPException(503, "Price is unavailable right now. Try again in a minute.")
            try:
                balance = await g["balance_orynx"](me)
            except Exception:
                raise HTTPException(503, "Couldn't read your balance. Try again in a minute.")
            need = HOLD_USD / price
            if balance < need:
                raise HTTPException(400, f"Hold at least ${HOLD_USD:.0f} of $ORYNX (about {need:,.0f} tokens). You have {balance:,.0f}.")
            extra = {"hold_tokens": need, "price_at_claim": price, "balance_start": balance, "last_check": int(time.time()),
                     "last_balance": balance, "hold_until": int(time.time()) + HOLD_HOURS * 3600}
        try:
            out = await start_claim(redis, me, user["x_handle"], data.type, extra)
        except ValueError as err:
            raise HTTPException(409, str(err))
        if out["waitlist"]:
            return {"waitlist": True, "message": "Slots full, join the waitlist."}
        return {"waitlist": False, "slot": out["slot"], "status": out["claim"]["status"]}

    @app.post("/api/rewards/waitlist")
    async def rewards_waitlist(data: WaitIn, request: Request):
        ready()
        w = data.wallet.lower()
        if not RE_WALLET.fullmatch(w):
            raise HTTPException(400, "That doesn't look like a wallet address.")
        if not await redis("SADD", K_WAIT_SEEN, w):
            return {"ok": True, "already": True}
        await redis("RPUSH", K_WAIT, json.dumps({"wallet": w, "created_at": int(time.time())}))
        return {"ok": True}

    @app.get("/api/rewards/sweep", include_in_schema=False)
    async def rewards_sweep():
        """Called by the scheduled job: re-checks hold claims and moves finished ones to review."""
        ready()
        if await redis("SET", P + "sweeplock", "1", "NX", "EX", "240") is None:
            return {"ok": True, "skipped": True}
        wallets = await redis("SMEMBERS", K_CLAIMS) or []
        checked = voided = ready_n = 0
        now = time.time()
        for w in wallets:
            if checked >= 25:
                break
            claim = await jget(redis, k_claim(w))
            if not claim or claim["type"] != "hold" or claim["status"] != "verifying":
                continue
            due = now - claim.get("created_at", now) >= HOLD_HOURS * 3600
            if not due and now - claim.get("last_check", 0) < CHECK_EVERY:
                continue
            try:
                balance = await g["balance_orynx"](w)
            except Exception as err:
                log.warning("Rewards balance check failed: %s", err)
                continue
            checked += 1
            after = await check_hold(redis, claim, balance, now)
            voided += after["status"] == "void"
            ready_n += after["status"] == "pending"
        return {"ok": True, "checked": checked, "voided": voided, "ready": ready_n}

    # ---- admin ----

    class SnapshotRequest(BaseModel):
        key: str = Field(default="", max_length=200)
        at: int = Field(default=1796515200, ge=1_700_000_000, le=4_000_000_000)   # 2026-12-06 00:00 UTC
        pool: float = Field(default=100_000_000, gt=0, le=1e12)
        exclude: list[str] = Field(default_factory=list, max_length=50)

    async def _block_at(ts: int) -> int:
        """Last block at or before a unix time, by binary search."""
        rpc = g["_rpc"]
        hi = int(await rpc("eth_blockNumber", []), 16)
        lo = 0
        while lo < hi:
            mid = (lo + hi + 1) // 2
            b = await rpc("eth_getBlockByNumber", [hex(mid), False])
            if int(b["timestamp"], 16) <= ts:
                lo = mid
            else:
                hi = mid - 1
        return lo

    @app.post("/api/admin/snapshot", include_in_schema=False)
    async def admin_snapshot(data: SnapshotRequest, request: Request):
        """Holders of $ORYNX at a past moment, with each wallet's share of an airdrop pool. Read only."""
        await admin_guard(request, data.key)
        bad = [a for a in data.exclude if not re.fullmatch(r"0x[0-9a-fA-F]{40}", a.strip())]
        if bad:
            raise HTTPException(400, "Each excluded wallet must be a 0x address.")
        now = time.time()
        if now < data.at <= now + 14 * 3600:
            data.at = int(now) - 5   # a local time typed into the UTC box lands a few hours ahead: take the snapshot now
        if data.at > now:
            raise HTTPException(400, "Pick a moment in the past.")
        token = (g.get("ORYNX_OLD_TOKEN") or g.get("ORYNX_TOKEN") or "").lower()   # the Robinhood Chain token
        if not token or "fc_launch_info" not in g:
            raise HTTPException(503, "The token is not set up on this server.")
        info = await g["fc_launch_info"](token)
        if not info:
            raise HTTPException(502, "Couldn't find the token launch on-chain. Try again.")
        block = await _block_at(data.at)
        if block < info["block"]:
            raise HTTPException(400, "That moment is before the token launched.")
        logs = await g["fc_log_window"](token, ["0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"], info["block"] - 1, block)
        bal: dict = {}
        for lg in logs:
            sender, receiver = "0x" + lg["topics"][1][-40:], "0x" + lg["topics"][2][-40:]
            n = int(lg.get("data", "0x0") or "0x0", 16)
            bal[sender] = bal.get(sender, 0) - n
            bal[receiver] = bal.get(receiver, 0) + n
        pools = await g["fc_dex_pools"](token)
        skip = set(g.get("fc_skip", set())) | {info["curve"].lower()} | {p.lower() for p in pools} | {a.strip().lower() for a in data.exclude}
        decimals = 18
        out = snapshot_rows(bal, skip, data.pool, decimals)
        out.update({"block": block, "at": data.at, "token": token, "skipped": sorted(skip)})
        return JSONResponse(out, headers={"Cache-Control": "no-store"})

    @app.get("/api/admin/rewards", include_in_schema=False)
    async def admin_rewards(request: Request, key: str = ""):
        ready()
        await admin_guard(request, request.headers.get("x-admin-key", "") or key)
        wallets = await redis("SMEMBERS", K_CLAIMS) or []
        claims = []
        for w in wallets:
            c = await jget(redis, k_claim(w))
            if c:
                c["post"] = await jget(redis, k_post(w))
                claims.append(c)
        claims.sort(key=lambda c: c.get("slot_number", 99))
        wait = [json.loads(x) for x in (await redis("LRANGE", K_WAIT, "0", "199") or [])]
        return {"slots_taken": await slots_taken(redis), "claims": claims, "waitlist": wait}

    @app.post("/api/admin/rewards/approve", include_in_schema=False)
    async def admin_approve(data: AdminAct, request: Request):
        ready()
        await admin_guard(request, data.key)
        w = data.wallet.lower()
        claim = await jget(redis, k_claim(w))
        if not claim:
            raise HTTPException(404, "No claim for that wallet.")
        if data.action == "void":
            return {"ok": True, "claim": await void_claim(redis, w, "Voided by the team.")}
        if claim["status"] in ("void", "paid"):
            raise HTTPException(400, f"Claim is already {claim['status']}.")
        claim["status"] = "approved"
        claim["approved_at"] = int(time.time())
        await jset(redis, k_claim(w), claim)
        post = await jget(redis, k_post(w))
        if post and post.get("status") != "approved":
            post["status"] = "approved"
            await jset(redis, k_post(w), post)
        return {"ok": True, "claim": claim}

    @app.post("/api/admin/rewards/paid", include_in_schema=False)
    async def admin_paid(data: AdminPaid, request: Request):
        ready()
        await admin_guard(request, data.key)
        w = data.wallet.lower()
        claim = await jget(redis, k_claim(w))
        if not claim:
            raise HTTPException(404, "No claim for that wallet.")
        if claim["status"] != "approved":
            raise HTTPException(400, "Approve the claim before marking it paid.")
        claim["status"] = "paid"
        claim["tx_hash"] = data.tx_hash.lower()
        claim["paid_at"] = int(time.time())
        await jset(redis, k_claim(w), claim)
        return {"ok": True, "claim": claim}

    # ---- airdrop list: the team publishes the final address,amount list, holders look themselves up ----
    K_AIRDROP = P + "airdrop:list"
    air_memo: dict = {}

    class AirdropPublish(BaseModel):
        key: str = Field(default="", max_length=200)
        rows: str = Field(default="", max_length=200_000)
        sent: bool = False
        note: str = Field(default="", max_length=300)

    def parse_airdrop(text: str) -> dict:
        """address,amount lines (a header line is fine) -> {address: amount}. Rejects anything else."""
        out: dict = {}
        for n, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if not line or line.lower().startswith("address"):
                continue
            parts = [x.strip() for x in line.split(",")]
            if len(parts) < 2 or not re.fullmatch(r"0x[0-9a-fA-F]{40}", parts[0]):
                raise HTTPException(400, f"Line {n} is not address,amount.")
            try:
                amount = float(parts[1])
            except ValueError:
                raise HTTPException(400, f"Line {n} has no valid amount.")
            if amount < 0 or amount > 1e12:
                raise HTTPException(400, f"Line {n} has an amount out of range.")
            a = parts[0].lower()
            out[a] = out.get(a, 0) + amount
        return out

    @app.post("/api/admin/airdrop", include_in_schema=False)
    async def admin_airdrop(data: AirdropPublish, request: Request):
        ready()
        await admin_guard(request, data.key)
        rows = parse_airdrop(data.rows)
        if not rows and data.rows.strip():
            raise HTTPException(400, "No address,amount lines found.")
        doc = {"rows": rows, "sent": bool(data.sent), "note": data.note.strip(), "t": int(time.time())}
        await jset(redis, K_AIRDROP, doc)
        air_memo.clear()
        return {"ok": True, "wallets": len(rows), "total": round(sum(rows.values()), 6), "sent": doc["sent"]}

    @app.get("/api/airdrop")
    async def airdrop_lookup(address: str = ""):
        """Public: is this wallet in the published airdrop list, and for how much."""
        hit = air_memo.get("doc")
        if not hit or time.time() - hit[1] > 60:
            try:
                doc = await jget(redis, K_AIRDROP) if g.get("REDIS_URL") else None
            except Exception as err:
                log.warning("Airdrop list read failed: %s", err)
                doc = hit[0] if hit else None
            hit = (doc, time.time())
            air_memo["doc"] = hit
        doc = hit[0]
        if not doc or not doc.get("rows"):
            return JSONResponse({"ready": False}, headers={"Cache-Control": "public, max-age=30"})
        out = {"ready": True, "sent": bool(doc.get("sent")), "note": doc.get("note", ""), "wallets": len(doc["rows"]),
               "total": round(sum(doc["rows"].values()), 2), "updated": doc.get("t", 0)}
        a = address.strip().lower()
        if a:
            if not re.fullmatch(r"0x[0-9a-f]{40}", a):
                raise HTTPException(400, "Paste a 0x wallet address.")
            amount = doc["rows"].get(a, 0)
            out.update({"address": a, "eligible": amount > 0, "amount": round(amount, 6)})
        return JSONResponse(out, headers={"Cache-Control": "public, max-age=30"})

    @app.get("/admin/rewards", include_in_schema=False)
    async def admin_rewards_page():
        r = g["_static"]("admin-rewards.html", "text/html; charset=utf-8")
        r.headers["Cache-Control"] = "no-store"
        r.headers["X-Robots-Tag"] = "noindex, nofollow"
        r.headers["Referrer-Policy"] = "no-referrer"
        return r

    @app.get("/rewards", include_in_schema=False)
    async def rewards_page():
        return g["_static"]("rewards.html", "text/html; charset=utf-8")
