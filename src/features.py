"""
Orynx features (entry point).

Feature modules are stacked in layers; each one imports the previous layer
and its install() calls the previous install() before adding its own routes:
- features_core.py : burn tracker, referral, remix, launch thread, mini website
- launch_page.py   : launch page on /k/<id>
- showcase.py      : launch page showcase on the home page
- custom_logo.py   : upload your own logo for a launch page
- site_logo.py     : the custom logo is also used on the mini website /s/<slug>
- site_link.py     : links the /k/ launch page with the /s/ mini website
- features.py      : entry point, HEY Research ownership verification + GitHub footer link
- scanner.py       : AI red flag scanner for any token on Robinhood Chain
- watchlist.py     : New on pons watchlist and the holder dashboard
- domains.py       : custom domains for mini sites
- share_scan.py    : shareable scan reports with a preview card
Installed from app.py via install(app, globals()).
"""

import html
import json
import os
import re
import time

from fastapi import Request
from fastapi.responses import JSONResponse, Response

import launch_page as _lv
import site_link as _sb
from site_link import *  # noqa: F401,F403


def __getattr__(name):
    return getattr(_sb, name)


HEY_VERIFY = os.getenv("HEY_VERIFY", "GACtc2EmGsRu3f36kU3SIiN6GX1iHeFg").strip()
GITHUB_URL = os.getenv("GITHUB_URL", "https://github.com/orynxhq/orynx").strip()


# Public, polled GET endpoints: let Vercel's CDN answer repeat requests so the function
# (and its Active CPU) only runs once per window instead of once per visitor.
CDN_TTL = [
    (re.compile(r"^/api/(holders|burn|stats|ref/top|scan/recent|ideas)$"), 60),
    (re.compile(r"^/api/(bonding|gallery|market|market/history|market/candles|watch)$"), 30),
    (re.compile(r"^/api/(kotd|launch/logos)$"), 300),
    (re.compile(r"^/api/scan/(last|card/[^/]+)$"), 120),
    (re.compile(r"^/s/[a-z0-9-]{1,24}/(live|bonding|market|holders)$"), 45),
    (re.compile(r"^/s/[a-z0-9-]{1,24}/raid$"), 600),
    (re.compile(r"^/(r/0x[0-9a-fA-F]{40}|embed/scan/[a-z0-9-]{1,24})$"), 120),
]


def _install_cdn(app):
    @app.middleware("http")
    async def cdn_cache(request: Request, call_next):
        resp = await call_next(request)
        if request.method != "GET" or resp.status_code != 200 or "set-cookie" in resp.headers:
            return resp
        path = request.url.path
        for rx, ttl in CDN_TTL:
            if rx.match(path):
                cc = resp.headers.get("cache-control", "")
                if "s-maxage" not in cc and "no-store" not in cc and "private" not in cc:
                    resp.headers["Cache-Control"] = f"public, max-age={min(ttl, 30)}, s-maxage={ttl}, stale-while-revalidate={ttl * 5}"
                break
        return resp


def _install_hey(app):
    @app.middleware("http")
    async def hey_verify(request: Request, call_next):
        path = request.url.path
        if path == "/.well-known/hey-research.txt" and request.method in ("GET", "HEAD") and HEY_VERIFY:
            return Response(HEY_VERIFY, media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-store"})

        resp = await call_next(request)
        if (path not in ("/", "/index.html") or request.method != "GET" or resp.status_code != 200 or not HEY_VERIFY
                or resp.headers.get("content-encoding") or "html" not in resp.headers.get("content-type", "")):
            return resp
        body = await _lv._read_body(resp)
        try:
            if b"hey-research-verification" not in body:
                tag = f'<meta name="hey-research-verification" content="{html.escape(HEY_VERIFY, quote=True)}">\n'.encode()
                body = body.replace(b"</head>", tag + b"</head>", 1)
            if GITHUB_URL and GITHUB_URL.encode() not in body:
                # link to the source code in the footer (Community column)
                old = b'rel="noopener">Launch on pons</a></nav>'
                fresh = f'rel="noopener">Launch on pons</a><a href="{GITHUB_URL}" target="_blank" rel="noopener">GitHub</a></nav>'.encode()
                body = body.replace(old, fresh, 1)
        except Exception:
            pass
        return _lv._response_new(resp, body)


STORAGE_MAP_KEY = "orynx:storage:map"
_storage_map: list = [None, 0.0]


def _install_storage(app, g):
    """Old -> new field names for data saved in browsers by older versions (see static/upgrade.js)."""

    @app.get("/upgrade.js", include_in_schema=False)
    async def upgrade_js():
        return g["_static"]("upgrade.js", "application/javascript; charset=utf-8")

    @app.get("/api/storage-map", include_in_schema=False)
    async def storage_map():
        if _storage_map[0] is None or time.time() - _storage_map[1] > 600:
            try:
                raw = await _lv._kv("GET", STORAGE_MAP_KEY)
                _storage_map[0], _storage_map[1] = (json.loads(raw) if raw else {}), time.time()
            except Exception:
                return JSONResponse({"map": {}}, headers={"Cache-Control": "no-store"})
        return JSONResponse({"map": _storage_map[0]}, headers={"Cache-Control": "public, max-age=600"})


BURN_PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<title>$ORYNX burn tracker · Orynx</title>
<meta name="description" content="Every $ORYNX burn, read live from the dead address on Robinhood Chain.">
<meta property="og:type" content="website"><meta property="og:url" content="https://orynxai.xyz/burn">
<meta property="og:title" content="$ORYNX burn tracker"><meta property="og:description" content="Every $ORYNX burn, read live from the dead address on Robinhood Chain.">
<meta property="og:image" content="https://orynxai.xyz/og.png"><meta name="twitter:card" content="summary_large_image">
<meta name="twitter:site" content="@orynxhq"><meta name="twitter:title" content="$ORYNX burn tracker">
<meta name="twitter:description" content="Every $ORYNX burn, read live from the dead address on Robinhood Chain."><meta name="twitter:image" content="https://orynxai.xyz/og.png">
<meta http-equiv="refresh" content="0;url=/#burn"><link rel="canonical" href="https://orynxai.xyz/burn">
</head><body style="background:#000;color:#fff;font-family:system-ui"><p><a href="/#burn" style="color:#fff">Open the $ORYNX burn tracker</a></p>
<script>location.replace("/#burn")</script></body></html>"""


def install(app, g):
    result = _sb.install(app, g)

    @app.get("/burn", include_in_schema=False)
    async def burn_page():
        return Response(BURN_PAGE, media_type="text/html; charset=utf-8", headers={"Cache-Control": "public, max-age=300"})

    try:
        _install_storage(app, g)
    except Exception:
        pass
    import scanner
    scanner.install(app, g)
    import ideas
    ideas.install(app, g)
    import market
    market.install(app, g)
    import devcheck
    devcheck.install(app, g)
    import watchlist
    watchlist.install(app, g)
    import domains
    domains.install(app, g)
    import share_scan
    share_scan.install(app, g)
    import project_tools
    project_tools.install(app, g)
    import project_live
    project_live.install(app, g)
    import rewards
    rewards.install(app, g)
    try:
        _install_hey(app)
        _install_cdn(app)
    except Exception:
        pass
    return result
