"""Geschuetzter Reverse-Proxy fuer die OrbitDesk-Mobilvariante im Handy-Tab (#867).

Bindet die bereits fertige OrbitDesk-Mobilvariante (`OrbitDesk/mobile_server.py`)
direkt ueber das eigene `personal_ai_agent`-Backend ein, ohne OrbitDesk neu zu
bauen und ohne den Bearer-Token (`ORBITDESK_PC_TOKEN`) an den Browser zu geben.

Schutzgrenzen:
- Haengt in `app/main.py` hinter `Depends(auth.require_api_key)`.
- Nutzt dieselbe SSRF-Netzsperre (`pc_bridge_service._ist_lokale_pc_url`) wie
  `orbitdesk_mcp.py` (nur localhost, privates LAN oder Tailscale).
- Strikte Pfad-Allowlist (keine beliebigen Pfade, kein Path-Traversal `..`).
- Setzt `X-Frame-Options: SAMEORIGIN` und `frame-ancestors 'self'` nur fuer
  diesen Proxy-Pfad, damit das `<iframe>` in der eigenen App laedt.
"""

from __future__ import annotations

import os
import re
from typing import Any, Callable, Dict, Optional, Tuple

import httpx
from fastapi import APIRouter, HTTPException, Request, Response

from app.services import orbitdesk_mcp as mcp

router = APIRouter(prefix="/api/orbitdesk-ui", tags=["orbitdesk-ui"])

_GET_PFADE = frozenset({
    "",
    "app.js",
    "leitwarte",
    "leitwarte.js",
    "api/status",
    "api/board",
    "api/version",
    "api/aktivitaet",
    "api/orbi/verlauf",
    "api/orbi/nebenher",
    "api/orbi/hinweise",
    "api/entscheidungen",
})

_POST_PFADE = frozenset({
    "api/mcp",
    "api/orbi/frage",
})

_ENTSCHEIDUNG_POST_RE = re.compile(r"^api/entscheidungen/[A-Za-z0-9_.-]{1,80}/(antworten|spaeter)$")

_PROXY_CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; "
    "base-uri 'self'; frame-ancestors 'self'"
)

_MAX_POST_BYTES = 16 * 1024


def pfad_erlaubt(methode: str, pfad: str) -> bool:
    """Prueft strikt gegen die OrbitDesk-Mobil-Allowlist (kein Path-Traversal)."""
    sauber = str(pfad or "").strip().lstrip("/")
    if ".." in sauber or "\\" in sauber or "\x00" in sauber:
        return False
    m = methode.upper()
    if m == "GET":
        return sauber in _GET_PFADE
    if m == "POST":
        return sauber in _POST_PFADE or bool(_ENTSCHEIDUNG_POST_RE.fullmatch(sauber))
    return False


_PROXY_BOOT_JS = (
    "(function(){'use strict';"
    "try{"
    "sessionStorage.setItem('orbitdesk_mobile_token','proxy-aktiv');"
    "sessionStorage.setItem('orbitdesk_token','proxy-aktiv');"
    "}catch(_e){}"
    "}());\n"
)


def _inhalt_umschreiben(pfad: str, content_type: str, daten: bytes) -> bytes:
    """Schreibt Root-Pfade in OrbitDesk-HTML/JS auf `/api/orbitdesk-ui/...` um."""
    ct = (content_type or "").lower()
    if "text/html" in ct:
        text = daten.decode("utf-8", errors="replace")
        boot_tag = '<script src="/api/orbitdesk-ui/proxy-boot.js"></script>'
        text = text.replace('src="/app.js', 'src="/api/orbitdesk-ui/app.js')
        text = text.replace("src='/app.js", "src='/api/orbitdesk-ui/app.js")
        text = text.replace('src="/leitwarte.js', 'src="/api/orbitdesk-ui/leitwarte.js')
        text = text.replace("src='/leitwarte.js", "src='/api/orbitdesk-ui/leitwarte.js")
        text = text.replace('href="/leitwarte', 'href="/api/orbitdesk-ui/leitwarte')
        text = text.replace('href="/"', 'href="/api/orbitdesk-ui/"')
        # Boot-Skript VOR app.js/leitwarte.js einhaengen, damit sessionStorage den
        # nicht-geheimen Platzhalter traegt (echtes Bearer-Token setzt nur der Proxy).
        if '<script src="/api/orbitdesk-ui/app.js' in text:
            text = text.replace(
                '<script src="/api/orbitdesk-ui/app.js',
                boot_tag + '<script src="/api/orbitdesk-ui/app.js',
                1,
            )
        elif '<script src="/api/orbitdesk-ui/leitwarte.js' in text:
            text = text.replace(
                '<script src="/api/orbitdesk-ui/leitwarte.js',
                boot_tag + '<script src="/api/orbitdesk-ui/leitwarte.js',
                1,
            )
        return text.encode("utf-8")
    if "javascript" in ct or pfad.endswith(".js"):
        text = daten.decode("utf-8", errors="replace")
        text = text.replace("'/api/", "'/api/orbitdesk-ui/api/")
        text = text.replace('"/api/', '"/api/orbitdesk-ui/api/')
        text = text.replace("`/api/", "`/api/orbitdesk-ui/api/")
        return text.encode("utf-8")
    return daten


def _standard_abruf(
    methode: str,
    url: str,
    headers: Dict[str, str],
    body: bytes,
    timeout: float,
) -> Tuple[int, str, bytes]:
    with httpx.Client(timeout=timeout, follow_redirects=False) as client:
        r = client.request(methode, url, headers=headers, content=body if body else None)
    return r.status_code, r.headers.get("content-type", "application/octet-stream"), r.content


def _konfig_lesen() -> Tuple[str, str]:
    basis = mcp._konfig_pruefen()
    token = os.environ.get("ORBITDESK_PC_TOKEN", "").strip()
    return basis, token


@router.get("/pruefen")
def orbitdesk_ui_pruefen() -> Dict[str, Any]:
    """Prueft Erreichbarkeit und Zugang der OrbitDesk-Mobilvariante fuer den Tab."""
    try:
        basis, token = _konfig_lesen()
    except mcp.OrbitDeskMCPFehler as exc:
        return {"ok": False, "code": exc.code, "hinweis": str(exc)}

    try:
        status, _ct, _body = _standard_abruf(
            "GET",
            f"{basis}/api/status",
            {"Authorization": f"Bearer {token}", "Accept": "application/json"},
            b"",
            timeout=5.0,
        )
    except httpx.HTTPError:
        return {
            "ok": False,
            "code": "offline",
            "hinweis": "OrbitDesk auf dem PC ist gerade nicht erreichbar (PC aus oder Tailscale getrennt).",
        }

    if status in mcp.HTTP_GRUND:
        code, meldung = mcp.HTTP_GRUND[status]
        return {"ok": False, "code": code, "hinweis": meldung}
    if status >= 400:
        return {
            "ok": False,
            "code": "fehler",
            "hinweis": f"OrbitDesk antwortete mit HTTP {status}.",
        }
    return {"ok": True, "code": "ok", "url": "/api/orbitdesk-ui/", "hinweis": "OrbitDesk verbunden."}


async def _proxy_ausfuehren(request: Request, pfad: str) -> Response:
    methode = request.method.upper()
    sauber = str(pfad or "").strip().lstrip("/")
    if not pfad_erlaubt(methode, sauber):
        raise HTTPException(status_code=404, detail="OrbitDesk-Pfad nicht auf der Allowlist.")

    try:
        basis, token = _konfig_lesen()
    except mcp.OrbitDeskMCPFehler as exc:
        raise HTTPException(status_code=503, detail=str(exc))

    body = await request.body() if methode == "POST" else b""
    if len(body) > _MAX_POST_BYTES:
        raise HTTPException(status_code=413, detail="Anfrage zu gross.")

    ziel_url = f"{basis}/{sauber}" if sauber else f"{basis}/"
    if request.url.query:
        ziel_url += f"?{request.url.query}"

    headers = {"Authorization": f"Bearer {token}"}
    if methode == "POST":
        headers["Content-Type"] = request.headers.get("content-type") or "application/json"

    try:
        status, ct, daten = _standard_abruf(methode, ziel_url, headers, body, timeout=15.0)
    except httpx.HTTPError:
        raise HTTPException(
            status_code=502,
            detail="OrbitDesk auf dem PC ist gerade nicht erreichbar.",
        )

    neu_daten = _inhalt_umschreiben(sauber, ct, daten) if status < 400 else daten
    return Response(
        content=neu_daten,
        status_code=status,
        media_type=ct.split(";")[0].strip() if ct else "application/octet-stream",
        headers={
            "Cache-Control": "no-store",
            "X-Frame-Options": "SAMEORIGIN",
            "Content-Security-Policy": _PROXY_CSP,
        },
    )


@router.get("/proxy-boot.js")
def proxy_boot_js() -> Response:
    """Setzt im iframe einen nicht-geheimen Platzhalter fuer sessionStorage (CSP script-src 'self')."""
    return Response(
        content=_PROXY_BOOT_JS.encode("utf-8"),
        status_code=200,
        media_type="application/javascript",
        headers={
            "Cache-Control": "no-store",
            "X-Frame-Options": "SAMEORIGIN",
            "Content-Security-Policy": _PROXY_CSP,
        },
    )


@router.get("/")
@router.get("")
async def proxy_root(request: Request) -> Response:
    return await _proxy_ausfuehren(request, "")


@router.api_route("/{pfad:path}", methods=["GET", "POST"])
async def proxy_pfad(request: Request, pfad: str) -> Response:
    return await _proxy_ausfuehren(request, pfad)
