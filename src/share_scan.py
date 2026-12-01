"""
Shareable scan reports.

- /r/{token}                 : a small page with Open Graph tags (so X shows a preview card) that sends people
                               on to the full report on Orynx.
- /api/scan/card/{token}.png : that preview card, drawn from the latest saved scan: name, risk, top flags and a
                               small bubble map.
Installed from features.py via install(app, g), after scanner.install (needs g["scan_quiet"]).
"""

import asyncio
import json
import math
import re
import time

from fastapi import HTTPException
from fastapi.responses import HTMLResponse, Response

LEVEL = {"low": ("Low risk", "#4ade80"), "medium": ("Medium risk", "#fbbf24"), "high": ("High risk", "#f43f5e")}
FLAG = {"red": "#f43f5e", "amber": "#fbbf24", "green": "#4ade80"}
GROUP = ["#a78bfa", "#f472b6", "#34d399", "#facc15", "#e879f9", "#a3e635"]


def _pack(nodes: list, w: float, h: float) -> list:
    """Small deterministic bubble layout, the same idea as the one on the site."""
    people = [n for n in nodes if n.get("t") != "lp"] or nodes
    total = sum(n["p"] for n in people) or 1
    area = w * h * 0.30
    size = lambda p: max(7.0, min(70.0, math.sqrt(p / total * area / math.pi)))
    big = max([size(n["p"]) for n in people] + [20])
    out = []
    for i, n in enumerate(nodes):
        r = min(max(size(n["p"]), 20), big * 1.3, 74) if n.get("t") == "lp" else size(n["p"])
        a, d = i * 2.399963, 22 * math.sqrt(i)
        out.append({**n, "r": r, "x": w / 2 + d * math.cos(a), "y": h / 2 + d * math.sin(a), "vx": 0.0, "vy": 0.0})
    for k in range(220):
        heat = 1 - k / 220
        for i in range(len(out)):
            for j in range(i + 1, len(out)):
                A, B = out[i], out[j]
                dx, dy = B["x"] - A["x"], B["y"] - A["y"]
                dist = math.hypot(dx, dy) or 0.01
                mn = A["r"] + B["r"] + 3
                if dist < mn:
                    f = (mn - dist) / dist * 0.25
                    A["vx"] -= dx * f; A["vy"] -= dy * f; B["vx"] += dx * f; B["vy"] += dy * f
        for n in out:
            n["vx"] += (w / 2 - n["x"]) * 0.004; n["vy"] += (h / 2 - n["y"]) * 0.006
            n["x"] += n["vx"] * heat; n["y"] += n["vy"] * heat; n["vx"] *= 0.6; n["vy"] *= 0.6
            n["x"] = max(n["r"], min(w - n["r"], n["x"])); n["y"] = max(n["r"], min(h - n["r"], n["y"]))
    return out


def install(app, g):
    redis, log = g["_redis"], g["log"]
    xml = g["_xml"]
    cards: dict = {}

    async def report(token: str) -> dict | None:
        try:
            raw = await redis("GET", "orynx:scan:last:" + token)
            if raw:
                r = json.loads(raw)
                if r.get("v") == g.get("REPORT_V", 3):
                    return r
        except Exception:
            pass
        try:
            return await asyncio.wait_for(g["scan_quiet"](token), 25)
        except Exception as err:
            log.warning("Share scan failed for %s: %s", token, err)
            return None

    def check(token: str) -> str:
        t = token.strip().lower()
        if not re.fullmatch(r"0x[0-9a-f]{40}", t):
            raise HTTPException(400, "That isn't a contract address.")
        return t

    def card_svg(r: dict) -> str:
        name = (r.get("name") or "Unknown token").strip()
        if len(name) > 20:
            name = name[:19].rstrip() + "…"
        sym = ("$" + r["symbol"])[:14] if r.get("symbol") else ""
        lab, col = LEVEL.get(r.get("verdict"), ("Checked", "#9a9a9a"))
        size = int(max(34, min(64, 580 / (max(len(name), 1) * 0.8))))  # Michroma is wide; keep it left of the map
        flags = [f for f in r.get("flags", []) if f.get("level") != "green"][:3] or [f for f in r.get("flags", [])][:3]
        rows = "".join(
            f'<circle cx="92" cy="{392 + i * 52}" r="8" fill="{FLAG.get(f["level"], "#9a9a9a")}"/>'
            f'<text x="114" y="{401 + i * 52}" font-family="Instrument Sans" font-size="27" fill="#e6e6e6">{xml(f["title"][:38])}</text>'
            for i, f in enumerate(flags))
        bub = ((r.get("facts") or {}).get("holders") or {}).get("bubbles") or {}
        nodes = [n for n in bub.get("nodes", []) if n.get("p", 0) > 0][:22]
        circles = ""
        if len(nodes) >= 2:
            for n in sorted(_pack(nodes, 440, 440), key=lambda n: -n["r"]):
                if n.get("t") == "lp":
                    fill, stroke, sw = "#083344", "#22d3ee", 4
                elif n.get("t") == "dev":
                    fill, stroke, sw = "#ff7a3a", "#ffb08a", 2
                elif n.get("c", -1) >= 0:
                    fill, stroke, sw = GROUP[n["c"] % len(GROUP)], "#ffffff55", 2
                else:
                    fill, stroke, sw = "#26262c", "#4a4a52", 2
                dash = ' stroke-dasharray="7 6"' if n.get("t") == "snipe" else ""
                if n.get("t") == "snipe":
                    stroke, sw = "#fbbf24", 3
                circles += f'<circle cx="{n["x"] + 700:.1f}" cy="{n["y"] + 95:.1f}" r="{n["r"]:.1f}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"{dash}/>'
                if n.get("t") == "lp" and n["r"] >= 30:
                    circles += f'<text x="{n["x"] + 700:.1f}" y="{n["y"] + 105:.1f}" text-anchor="middle" font-family="Michroma" font-size="26" fill="#22d3ee">LP</text>'
        else:
            circles = ('<circle cx="920" cy="315" r="150" fill="none" stroke="#fff" stroke-opacity=".08" stroke-width="2"/>'
                       '<text x="920" y="325" text-anchor="middle" font-family="Instrument Sans" font-size="26" fill="#6b6b6b">No holder map yet</text>')
        pill_w = 40 + len(f"{lab} · {r.get('score', 0)}/100") * 15
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 630" width="1200" height="630">
<defs><radialGradient id="g" cx="0" cy="0" r="1" gradientUnits="userSpaceOnUse" gradientTransform="translate(920 315) scale(460)"><stop offset="0" stop-color="{col}" stop-opacity=".14"/><stop offset="1" stop-color="{col}" stop-opacity="0"/></radialGradient></defs>
<rect width="1200" height="630" fill="#050507"/><rect width="1200" height="630" fill="url(#g)"/>
<g transform="translate(80 70) scale(0.09375)"><circle cx="256" cy="256" r="150" fill="none" stroke="#fff" stroke-width="54"/><circle cx="362.1" cy="149.9" r="62" fill="#050507"/><circle cx="362.1" cy="149.9" r="34" fill="#fff"/></g>
<text x="140" y="106" font-family="Instrument Sans" font-weight="600" font-size="24" fill="#ff9a62">Red flag scan</text>
<text x="80" y="{215 if size > 50 else 205}" font-family="Michroma" font-size="{size}" fill="#fff">{xml(name)}</text>
<text x="80" y="262" font-family="Instrument Sans" font-weight="600" font-size="30" fill="#8c8c8c">{xml(sym)}</text>
<rect x="80" y="292" width="{pill_w}" height="54" rx="27" fill="{col}" fill-opacity=".14" stroke="{col}" stroke-width="2"/>
<circle cx="108" cy="319" r="8" fill="{col}"/>
<text x="126" y="328" font-family="Instrument Sans" font-weight="700" font-size="26" fill="{col}">{lab} · {r.get('score', 0)}/100</text>
{rows}
<text x="80" y="580" font-family="Instrument Sans" font-weight="600" font-size="24" fill="#fff">Scan any token free on orynxai.xyz</text>
<text x="80" y="610" font-family="Instrument Sans" font-size="18" fill="#6b6b6b">Automated checks, not financial advice.</text>
{circles}
</svg>"""

    @app.get("/api/scan/card/{token}.png", include_in_schema=False)
    async def scan_card(token: str):
        t = check(token)
        hit = cards.get(t)
        if hit and time.time() - hit[1] < 900:
            return Response(hit[0], media_type="image/png", headers={"Cache-Control": "public, max-age=900, s-maxage=900"})
        r = await report(t)
        if not r:
            raise HTTPException(404, "No scan for that token yet.")
        try:
            await g["prepare_font"]()
        except Exception as err:
            log.warning("Card font download failed: %s", err)
        import resvg_py
        svg = card_svg(r)
        png = await asyncio.to_thread(lambda: bytes(resvg_py.svg_to_bytes(svg_string=svg, width=1200, height=630, font_dirs=[str(g["FOLDER_FONT"])])))
        if len(cards) > 300:
            cards.clear()
        cards[t] = (png, time.time())
        return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=900, s-maxage=900"})

    @app.get("/r/{token}", include_in_schema=False)
    async def share_page(token: str):
        t = check(token)
        r = await report(t) or {}
        lab = LEVEL.get(r.get("verdict"), ("Scanned", ""))[0]
        name = (r.get("name") or "A token") + (" $" + r["symbol"] if r.get("symbol") else "")
        title = f"{name}: {lab} · {r.get('score', 0)}/100" if r else "Red flag scan on Orynx"
        flags = [f["title"] for f in r.get("flags", []) if f.get("level") != "green"][:3]
        desc = ("Flags: " + "; ".join(flags) + ". " if flags else "") + "Free red flag scanner with a bubble map, built for Robinhood Chain."
        site, e = g["SITE"], xml
        img = f"{site}/api/scan/card/{t}.png?v={int((r.get('facts') or {}).get('checked', 0)) // 900}"
        go = f"/?scan={t}#scan"
        html = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · Orynx</title><meta name="description" content="{e(desc)}">
<meta property="og:type" content="website"><meta property="og:site_name" content="Orynx"><meta property="og:url" content="{site}/r/{t}">
<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{img}"><meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">
<meta name="twitter:card" content="summary_large_image"><meta name="twitter:site" content="@orynxhq">
<meta name="twitter:title" content="{e(title)}"><meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{img}">
<meta http-equiv="refresh" content="0;url={go}"><link rel="canonical" href="{site}/r/{t}">
<style>body{{background:#050507;color:#fff;font:17px system-ui,sans-serif;display:grid;place-items:center;min-height:100vh;margin:0}}a{{color:#fff}}</style>
</head><body><p>Opening the report… <a href="{go}">Continue to Orynx</a></p><script>location.replace({json.dumps(go)});</script></body></html>"""
        return HTMLResponse(html, headers={"Cache-Control": "public, max-age=300, s-maxage=300"})
