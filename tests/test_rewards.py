"""Tests for the Rewards slot cap, duplicate checks, referral rule and hold voiding.

Run from the repo root:  python -m pytest tests -q
"""

import asyncio
import fnmatch
import hashlib
import hmac
import logging
import os
import pathlib
import sys
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rewards  # noqa: E402


class FakeRedis:
    """Tiny in-memory stand-in for the Upstash REST helper. Yields between commands so
    concurrent coroutines interleave like real network calls."""

    def __init__(self):
        self.kv, self.lists, self.sets, self.zsets = {}, {}, {}, {}

    async def __call__(self, cmd, *a):
        await asyncio.sleep(0)
        c = cmd.upper()
        if c == "GET":
            return self.kv.get(a[0])
        if c == "SET":
            key, val, opts = a[0], a[1], [str(x).upper() for x in a[2:]]
            if "NX" in opts and key in self.kv:
                return None
            self.kv[key] = val
            return "OK"
        if c == "DEL":
            n = 0
            for k in a:
                for store in (self.kv, self.lists, self.sets, self.zsets):
                    if k in store:
                        del store[k]
                        n += 1
            return n
        if c in ("INCR", "DECR"):
            v = int(self.kv.get(a[0], 0)) + (1 if c == "INCR" else -1)
            self.kv[a[0]] = str(v)
            return v
        if c == "EXPIRE":
            return 1
        if c == "RPUSH":
            self.lists.setdefault(a[0], []).extend(a[1:])
            return len(self.lists[a[0]])
        if c == "LPOP":
            lst = self.lists.get(a[0]) or []
            return lst.pop(0) if lst else None
        if c == "LLEN":
            return len(self.lists.get(a[0]) or [])
        if c == "LRANGE":
            lst = self.lists.get(a[0]) or []
            end = int(a[2])
            return lst[int(a[1]): None if end == -1 else end + 1]
        if c == "SADD":
            s = self.sets.setdefault(a[0], set())
            n = len([x for x in a[1:] if x not in s])
            s.update(a[1:])
            return n
        if c == "SMEMBERS":
            return list(self.sets.get(a[0]) or [])
        if c == "ZADD":
            z = self.zsets.setdefault(a[0], {})
            rest = list(a[1:])
            nx = False
            if rest and str(rest[0]).upper() == "NX":
                nx, rest = True, rest[1:]
            for i in range(0, len(rest), 2):
                if nx and rest[i + 1] in z:
                    continue
                z[rest[i + 1]] = float(rest[i])
            return 1
        if c == "ZINCRBY":
            z = self.zsets.setdefault(a[0], {})
            z[a[2]] = z.get(a[2], 0.0) + float(a[1])
            return str(z[a[2]])
        if c == "ZREVRANGE":
            z = self.zsets.get(a[0]) or {}
            items = sorted(z.items(), key=lambda kv: -kv[1])[int(a[1]): int(a[2]) + 1]
            out = []
            for k, v in items:
                out += [k, str(v)]
            return out
        raise NotImplementedError(c)

    def keys(self, pattern):
        return [k for k in self.kv if fnmatch.fnmatch(k, pattern)]


def wallet(i):
    return "0x" + hashlib.sha256(str(i).encode()).hexdigest()[:40]


def run(coro):
    return asyncio.new_event_loop().run_until_complete(coro)


# ---------------------------------------------------------------- slot cap

def test_60_concurrent_claims_never_pass_50():
    r = FakeRedis()

    async def go():
        return await asyncio.gather(*[rewards.start_claim(r, wallet(i), f"user{i}", "refer") for i in range(60)])

    out = run(go())
    slots = [o["slot"] for o in out if not o["waitlist"]]
    assert len(slots) == 50
    assert sorted(slots) == list(range(1, 51))
    assert sum(1 for o in out if o["waitlist"]) == 10
    assert run(rewards.slots_taken(r)) == 50
    assert int(r.kv[rewards.K_ASSIGNED]) == 50


def test_waitlisted_claims_release_their_locks():
    r = FakeRedis()

    async def go():
        for i in range(50):
            await rewards.start_claim(r, wallet(i), f"user{i}", "refer")
        return await rewards.start_claim(r, wallet(99), "late", "refer")

    assert run(go())["waitlist"] is True
    assert rewards.k_lock_w(wallet(99)) not in r.kv
    assert rewards.k_lock_x("late") not in r.kv


def test_void_gives_the_slot_back_and_cap_still_holds():
    r = FakeRedis()

    async def go():
        for i in range(50):
            await rewards.start_claim(r, wallet(i), f"user{i}", "refer")
        await rewards.void_claim(r, wallet(7), "test")
        assert await rewards.slots_taken(r) == 49
        again = await asyncio.gather(*[rewards.start_claim(r, wallet(100 + i), f"new{i}", "refer") for i in range(5)])
        return again

    again = run(go())
    won = [a for a in again if not a["waitlist"]]
    assert len(won) == 1 and won[0]["slot"] == 8
    assert run(rewards.slots_taken(r)) == 50


# ---------------------------------------------------------------- duplicates

def test_same_wallet_cannot_claim_twice():
    r = FakeRedis()
    run(rewards.start_claim(r, wallet(1), "alice", "hold"))
    with pytest.raises(ValueError):
        run(rewards.start_claim(r, wallet(1), "alice", "refer"))
    with pytest.raises(ValueError):
        run(rewards.start_claim(r, wallet(1), "other", "refer"))


def test_same_x_handle_cannot_claim_twice():
    r = FakeRedis()
    run(rewards.start_claim(r, wallet(1), "alice", "hold"))
    with pytest.raises(ValueError):
        run(rewards.start_claim(r, wallet(2), "alice", "refer"))
    # the failed attempt must not leave the second wallet locked
    assert rewards.k_lock_w(wallet(2)) not in r.kv


def test_concurrent_duplicates_get_one_slot():
    r = FakeRedis()

    async def go():
        return await asyncio.gather(*[rewards.start_claim(r, wallet(1), "alice", "refer") for _ in range(10)],
                                    return_exceptions=True)

    out = run(go())
    assert sum(1 for o in out if isinstance(o, dict) and not o["waitlist"]) == 1
    assert run(rewards.slots_taken(r)) == 1


def test_voided_wallet_still_cannot_claim_again():
    r = FakeRedis()
    run(rewards.start_claim(r, wallet(1), "alice", "hold"))
    run(rewards.void_claim(r, wallet(1), "sold"))
    with pytest.raises(ValueError):
        run(rewards.start_claim(r, wallet(1), "alice", "hold"))


# ---------------------------------------------------------------- hold claims

def _hold(r, w, tokens=1000.0, created=None):
    out = run(rewards.start_claim(r, w, "holder", "hold", {"hold_tokens": tokens, "last_check": 0}))
    if created is not None:
        c = out["claim"]
        c["created_at"] = created
        run(rewards.jset(r, rewards.k_claim(w), c))
        return c
    return out["claim"]


def test_balance_under_3_dollars_voids_hold_and_frees_slot():
    r = FakeRedis()
    c = _hold(r, wallet(1), tokens=1000.0)
    after = run(rewards.check_hold(r, c, balance=999.0))
    assert after["status"] == "void"
    assert run(rewards.slots_taken(r)) == 0


def test_hold_kept_for_24_hours_moves_to_review():
    r = FakeRedis()
    now = time.time()
    c = _hold(r, wallet(1), tokens=1000.0, created=int(now - 6 * 3600))
    assert run(rewards.check_hold(r, c, balance=1500.0, now=now))["status"] == "verifying"
    c = run(rewards.jget(r, rewards.k_claim(wallet(1))))
    c["created_at"] = int(now - rewards.HOLD_HOURS * 3600 - 10)
    assert run(rewards.check_hold(r, c, balance=1000.0, now=now))["status"] == "pending"


# ---------------------------------------------------------------- HTTP flow (referrals)

KEY = b"test-session-key"


def _sign(*part):
    return hmac.new(KEY, "\x1f".join(part).encode(), hashlib.sha256).hexdigest()[:32]


@pytest.fixture()
def client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    r = FakeRedis()
    state = {"wallet": None, "ip": "1.1.1.1", "balance": 0.0}
    g = {
        "_redis": r, "log": logging.getLogger("t"), "REDIS_URL": "x", "REDIS_TOKEN": "y", "ADMIN_KEY": "admin-key-123",
        "read_cookie": lambda req: state["wallet"], "id_visitor": lambda req: state["ip"],
        "sign_content": _sign, "ORYNX_TOKEN": "0x" + "1" * 40,
        "balance_orynx": lambda w: _async(state["balance"]),
        "token_market": lambda ca, dex="robinhood": _async({"present": True, "price": 0.001}),
        "_static": lambda name, kind: None,
    }
    app = FastAPI()
    rewards.install(app, g)
    c = TestClient(app, base_url="https://test")
    c.state, c.r = state, r
    return c


async def _async(v):
    return v


def _kit(name="Ember"):
    sig = _sign("kit", name, "EMBR", "tag", "roast", "ai")
    h = hashlib.sha256(name.encode()).hexdigest()
    return {"name": name, "ticker": "EMBR", "tagline": "tag", "roast": "roast", "mode": "ai", "sig": sig,
            "logo_hash": h, "logo_sig": _sign("logo", h)}


def _connect(c, w, handle, ip):
    c.state.update(wallet=w, ip=ip)
    res = c.post("/api/rewards/connect", json={"wallet": w, "x_handle": handle})
    assert res.status_code == 200, res.text
    return res.json()["ref_code"]


def test_referral_counts_only_after_finished_kit(client):
    code = _connect(client, wallet(1), "alice", "1.1.1.1")
    friend = client.__class__(client.app, base_url="https://test")
    friend.state = client.state
    client.state.update(wallet=None, ip="2.2.2.2")
    assert friend.post("/api/rewards/ref", json={"code": code}).status_code == 200
    client.state.update(wallet=wallet(1), ip="1.1.1.1")
    assert client.get("/api/rewards/me").json()["referrals"] == 0      # click alone does not count
    client.state.update(wallet=None, ip="2.2.2.2")
    bad = dict(_kit("Fake"), sig="0" * 32)
    assert friend.post("/api/rewards/kit-done", json=bad).status_code == 400   # unsigned kit does not count
    client.state.update(wallet=wallet(1), ip="1.1.1.1")
    assert client.get("/api/rewards/me").json()["referrals"] == 0
    client.state.update(wallet=None, ip="2.2.2.2")
    assert friend.post("/api/rewards/kit-done", json=_kit("Ember")).json()["referral"] is True
    client.state.update(wallet=wallet(1), ip="1.1.1.1")
    me = client.get("/api/rewards/me").json()
    assert me["referrals"] == 1 and me["points"] == 20


def test_self_referral_from_same_ip_is_blocked(client):
    code = _connect(client, wallet(1), "alice", "1.1.1.1")
    other = client.__class__(client.app, base_url="https://test")
    client.state.update(wallet=None, ip="1.1.1.1")
    other.post("/api/rewards/ref", json={"code": code})
    assert other.post("/api/rewards/kit-done", json=_kit("Ember")).json()["referral"] is False


def test_same_x_handle_cannot_link_two_wallets(client):
    _connect(client, wallet(1), "alice", "1.1.1.1")
    client.state.update(wallet=wallet(2), ip="3.3.3.3")
    res = client.post("/api/rewards/connect", json={"wallet": wallet(2), "x_handle": "@Alice"})
    assert res.status_code == 409


def test_claim_endpoint_rejects_second_claim(client):
    _connect(client, wallet(1), "alice", "1.1.1.1")
    client.state["balance"] = 5000.0          # 5000 * $0.001 = $5
    first = client.post("/api/rewards/claim", json={"type": "hold"})
    assert first.status_code == 200 and first.json()["slot"] == 1
    again = client.post("/api/rewards/claim", json={"type": "refer"})
    assert again.status_code == 409


def test_hold_claim_needs_3_dollars(client):
    _connect(client, wallet(1), "alice", "1.1.1.1")
    client.state["balance"] = 2000.0          # $2
    res = client.post("/api/rewards/claim", json={"type": "hold"})
    assert res.status_code == 400


def test_wallet_must_match_signed_session(client):
    client.state.update(wallet=wallet(1), ip="1.1.1.1")
    res = client.post("/api/rewards/connect", json={"wallet": wallet(2), "x_handle": "bob"})
    assert res.status_code == 403


# ---------------------------------------------------------------- safety

def test_no_private_keys_or_token_sending():
    src = (ROOT / "src" / "rewards.py").read_text().lower()
    for bad in ("private_key", "privatekey", "eth_sendrawtransaction", "eth_sendtransaction", "sign_transaction",
                "signtransaction", "mnemonic", "0xa9059cbb"):
        assert bad not in src, bad


def test_admin_key_lockout_after_ten_wrong_tries(client):
    client.state.update(ip="9.9.9.9")
    assert client.get("/api/admin/rewards", headers={"X-Admin-Key": "admin-key-123"}).status_code == 200
    for _ in range(10):
        assert client.get("/api/admin/rewards", headers={"X-Admin-Key": "guess-guess"}).status_code == 403
    # even the right key is refused from this IP for the rest of the hour
    assert client.get("/api/admin/rewards", headers={"X-Admin-Key": "admin-key-123"}).status_code == 429
    bad = client.post("/api/admin/rewards/approve", json={"key": "admin-key-123", "wallet": wallet(1), "action": "approve"})
    assert bad.status_code == 429
    # another IP is not affected
    client.state.update(ip="8.8.8.8")
    assert client.get("/api/admin/rewards", headers={"X-Admin-Key": "admin-key-123"}).status_code == 200


def test_snapshot_rows_split_by_weight_and_skip_contracts():
    import importlib, sys
    sys.path.insert(0, "src")
    src = open("src/rewards.py").read()
    import ast
    tree = ast.parse(src)
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "snapshot_rows")
    ns = {}
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "rewards", "exec"), ns)
    rows = ns["snapshot_rows"]
    d = 10 ** 18
    out = rows({"0xA": 3 * d, "0xb": 1 * d, "0xpool": 50 * d, "0xdead": 9 * d, "0xgone": 0, "0xneg": -5}, {"0xPOOL", "0xdead"}, 100.0, 18)
    assert out["holders"] == 2
    assert [r["address"] for r in out["rows"]] == ["0xa", "0xb"]
    assert out["rows"][0]["amount"] == 75.0 and out["rows"][1]["amount"] == 25.0
    assert out["sent"] <= 100.0 and out["eligible"] == 4.0
    odd = rows({"0x1": 1, "0x2": 1, "0x3": 1}, set(), 100.0, 0)
    assert odd["sent"] <= 100.0


def test_airdrop_list_publish_and_lookup(client):
    client.state.update(ip="7.7.7.7")
    a, b = "0x" + "a" * 40, "0x" + "B" * 40
    assert client.get("/api/airdrop").json() == {"ready": False}
    bad = client.post("/api/admin/airdrop", json={"key": "wrong", "rows": f"{a},1"})
    assert bad.status_code == 403
    assert client.post("/api/admin/airdrop", json={"key": "admin-key-123", "rows": "nope,1"}).status_code == 400
    ok = client.post("/api/admin/airdrop", json={"key": "admin-key-123", "rows": f"address,amount\n{a},1500.5\n{b},250", "note": "soon"})
    assert ok.status_code == 200 and ok.json()["wallets"] == 2
    me = client.get("/api/airdrop", params={"address": b.lower()}).json()
    assert me["ready"] and me["eligible"] and me["amount"] == 250 and not me["sent"] and me["note"] == "soon"
    other = client.get("/api/airdrop", params={"address": "0x" + "c" * 40}).json()
    assert other["ready"] and not other["eligible"]
    assert client.get("/api/airdrop", params={"address": "hello"}).status_code == 400
