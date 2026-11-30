"""
Custom domains for mini sites.

A holder links a domain to their mini site from the builder. The domain -> slug pair lives in Redis
(orynx:domain:{host}); this module serves the mini site when a request arrives on that host.

The domain also has to be added to the Vercel project. With VERCEL_TOKEN set (plus VERCEL_PROJECT and
VERCEL_TEAM_ID), that happens automatically; without it the domain waits in orynx:domains:pending and
the team adds it by hand (see /api/admin/domains).
Installed from features.py via install(app, g).
"""

import os
import time

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse

OWN = ("orynxai.xyz", "www.orynxai.xyz", "localhost", "127.0.0.1")
PENDING = "orynx:domains:pending"
API = "https://api.vercel.com"


def install(app, g):
    redis, log = g["_redis"], g["log"]
    token = os.getenv("VERCEL_TOKEN", "")
    project = os.getenv("VERCEL_PROJECT", "orynx")
    team = os.getenv("VERCEL_TEAM_ID", "")
    memo: dict = {}

    def q() -> dict:
        return {"teamId": team} if team else {}

    async def connect_domain(name: str) -> str:
        """Add the domain to the Vercel project. Returns 'added', 'pending' or 'error'."""
        if not token:
            try:
                await redis("SADD", PENDING, name)
            except Exception:
                pass
            return "pending"
        try:
            async with httpx.AsyncClient(timeout=10) as client:
                r = await client.post(f"{API}/v10/projects/{project}/domains", params=q(),
                                      headers={"Authorization": f"Bearer {token}"}, json={"name": name})
            if r.status_code in (200, 201) or "already" in r.text.lower():
                return "added"
            log.warning("Domain add failed for %s: %s %s", name, r.status_code, r.text[:200])
        except Exception as err:
            log.warning("Domain add failed for %s: %s", name, err)
        try:
            await redis("SADD", PENDING, name)
        except Exception:
            pass
        return "pending"

    g["connect_domain"] = connect_domain

    @app.get("/api/site/domain")
    async def domain_state(name: str = ""):
        """Is the domain pointing at us yet? Used by the builder to show progress."""
        name = name.strip().lower()
        try:
            slug = await redis("GET", "orynx:domain:" + name)
        except Exception:
            slug = None
        if not slug:
            raise HTTPException(404, "That domain isn't linked to a mini site.")
        state = "pending"
        try:
            if await redis("SISMEMBER", PENDING, name):
                state = "waiting"  # waiting for the team to add it on Vercel
        except Exception:
            pass
        if token:
            try:
                async with httpx.AsyncClient(timeout=8) as client:
                    r = await client.get(f"{API}/v6/domains/{name}/config", params=q(), headers={"Authorization": f"Bearer {token}"})
                if r.status_code == 200:
                    state = "dns" if r.json().get("misconfigured") else "live"
            except Exception:
                pass
        apex = name.count(".") == 1
        return {"name": name, "state": state,
                "dns": {"type": "A", "host": "@", "value": "76.76.21.21"} if apex else
                       {"type": "CNAME", "host": name.split(".")[0], "value": "cname.vercel-dns.com"}}

    @app.get("/api/admin/domains")
    async def domains_waiting(key: str = ""):
        if not g["ADMIN_KEY"] or key != g["ADMIN_KEY"]:
            raise HTTPException(403, "Not allowed.")
        return {"pending": sorted(await redis("SMEMBERS", PENDING) or [])}

    @app.middleware("http")
    async def custom_domain(request: Request, call_next):
        host = (request.headers.get("host") or "").split(":")[0].lower().rstrip(".")
        if not host or host in OWN or host.endswith(".vercel.app") or request.url.path.startswith(("/api/", "/s/")):
            return await call_next(request)
        hit = memo.get(host)
        if hit and time.time() - hit[1] < 60:
            slug = hit[0]
        else:
            try:
                slug = await redis("GET", "orynx:domain:" + host)
            except Exception:
                slug = None
            memo[host] = (slug, time.time())
        if slug and request.url.path in ("/", "/index.html"):
            request.scope["path"] = f"/s/{slug}"
            request.scope["raw_path"] = request.scope["path"].encode()
        elif slug:
            return JSONResponse({"detail": "Not found."}, status_code=404)
        return await call_next(request)
