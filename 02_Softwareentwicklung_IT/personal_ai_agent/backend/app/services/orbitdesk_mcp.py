"""Schlanker MCP-Client fuer OrbitDesk (`POST /api/mcp`, JSON-RPC 2.0) — Issue #69.

Nutzt dieselbe Netzsperre (`pc_bridge_service._ist_lokale_pc_url`), denselben
Bearer-Token (`ORBITDESK_PC_TOKEN`) und denselben Schutz sensibler Themen
(`pc_bridge_service._thema_ist_sensibel`) wie `pc_bridge_service`.

Strikte Allowlist (`FERN_ERLAUBT`): lokale OrbitDesk-Werkzeuge wie
`orbitdesk_chat_wecken` oder `orbitdesk_goal_aktualisieren` bleiben gesperrt.
"""
from __future__ import annotations

import json
import os
import uuid
from typing import Any, Callable, Dict, List, Optional

import httpx

from app.services import pc_bridge_service as pc

# Allowlist entsprechend OrbitDesk mcp_server.FERN_ERLAUBT (nur Lesen & Wege mit Bestaetigung)
FERN_ERLAUBT = frozenset({
    "orbitdesk_status",
    "orbitdesk_goal_lesen",
    "orbitdesk_kosten_status",
    "orbitdesk_entscheidung_einreichen",
    "orbitdesk_entscheidung_status",
    "orbitdesk_ansage_sortieren",
    "orbitdesk_board",
    "orbitdesk_orbi",
    "orbitdesk_hinweise",
    "orbitdesk_auftrag_starten",
    "orbitdesk_orbi_verlauf",
})


# Diese Antworten haben einen eigenen nächsten Schritt, deshalb nicht nur „HTTP 403“ (Issue #867).
HTTP_GRUND = {
    401: ("schluessel", "OrbitDesk kennt den hinterlegten Schlüssel nicht."),
    403: ("kein_zugang", "OrbitDesk lässt dieses Gerät noch nicht zu."),
}


class OrbitDeskMCPFehler(Exception):
    """Fehler beim Aufruf des OrbitDesk-MCP-Endpunkts (Konfiguration, Netz, Protokoll, Sperre)."""

    def __init__(self, meldung: str, code: str = "fehler") -> None:
        super().__init__(meldung)
        self.code = code


def _konfig_pruefen() -> str:
    """Prueft URL + Token + SSRF-Netzsperre und liefert die Basis-URL ohne Slash."""
    basis = os.environ.get("ORBITDESK_PC_URL", "").strip().rstrip("/")
    token = os.environ.get("ORBITDESK_PC_TOKEN", "").strip()
    if not basis or not token:
        raise OrbitDeskMCPFehler(
            "OrbitDesk-PC ist nicht eingerichtet (ORBITDESK_PC_URL / ORBITDESK_PC_TOKEN fehlen).",
            code="einrichten",
        )
    if not pc._ist_lokale_pc_url(basis):
        raise OrbitDeskMCPFehler(
            "OrbitDesk-PC-URL blockiert (nur localhost, LAN oder Tailscale erlaubt).",
            code="gesperrt",
        )
    return basis


def _sensibles_pruefen(werkzeug: str, argumente: Dict[str, Any]) -> None:
    """Schuetzt sensible Themen fail-closed vor technischer Ausleitung ueber MCP."""
    for feld in ("thema", "projekt"):
        wert = argumente.get(feld)
        if isinstance(wert, str) and wert.strip() and pc._thema_ist_sensibel(wert):
            raise OrbitDeskMCPFehler(
                f"Persoenliches Thema '{wert.strip()}' ist ueber OrbitDesk-MCP ({werkzeug}) geschuetzt.",
                code="sensibel",
            )


def _antwort_bereinigen(daten: Any) -> Any:
    """Filtert oder maskiert sensible Themen in Listen-/Board-Antworten von OrbitDesk."""
    if isinstance(daten, dict):
        if "themen" in daten and isinstance(daten["themen"], list):
            daten = dict(daten)
            daten["themen"] = [
                pc._eintrag_bereinigen(t) if isinstance(t, dict) else t
                for t in daten["themen"]
            ]
        if "issues" in daten and isinstance(daten["issues"], list):
            daten = dict(daten)
            daten["issues"] = [
                i for i in daten["issues"]
                if not (
                    isinstance(i, dict)
                    and any(
                        pc._thema_ist_sensibel(lbl[8:] if isinstance(lbl, str) and lbl.startswith("projekt:") else lbl)
                        for lbl in (i.get("labels") or [])
                    )
                )
            ]
        if "worktrees" in daten and isinstance(daten["worktrees"], list):
            daten = dict(daten)
            daten["worktrees"] = [
                w for w in daten["worktrees"]
                if not (isinstance(w, dict) and pc._thema_ist_sensibel(w.get("projekt")))
            ]
    return daten


def mcp_aufrufen(
    werkzeug: str,
    argumente: Optional[Dict[str, Any]] = None,
    *,
    abruf: Optional[Callable[[str, str, Optional[Dict[str, Any]]], Dict[str, Any]]] = None,
    req_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Ruft ein freigegebenes OrbitDesk-MCP-Werkzeug per JSON-RPC 2.0 auf."""
    name = str(werkzeug or "").strip()
    if name not in FERN_ERLAUBT:
        raise OrbitDeskMCPFehler(
            f"OrbitDesk-Werkzeug '{name}' ist fuer den Fernzugriff nicht freigegeben.",
            code="nicht_erlaubt",
        )
    args = dict(argumente or {})
    _sensibles_pruefen(name, args)
    basis = _konfig_pruefen()

    anfrage_id = str(req_id or f"mcp-{uuid.uuid4().hex[:12]}")
    payload = {
        "jsonrpc": "2.0",
        "id": anfrage_id,
        "method": "tools/call",
        "params": {"name": name, "arguments": args},
    }
    transport = abruf or pc._http_aufruf
    try:
        antwort = transport("POST", f"{basis}/api/mcp", payload)
    except httpx.RequestError as err:
        raise OrbitDeskMCPFehler(
            f"OrbitDesk-PC ist gerade nicht erreichbar ({type(err).__name__}).",
            code="offline",
        ) from err
    except httpx.HTTPStatusError as err:
        status = err.response.status_code if err.response is not None else "?"
        code, meldung = HTTP_GRUND.get(status, ("http_fehler", f"OrbitDesk-PC antwortet mit HTTP {status}."))
        raise OrbitDeskMCPFehler(meldung, code=code) from err
    except OrbitDeskMCPFehler:
        raise
    except Exception as err:
        raise OrbitDeskMCPFehler(
            f"OrbitDesk-MCP-Aufruf fehlgeschlagen ({type(err).__name__}).",
            code="fehler",
        ) from err

    if not isinstance(antwort, dict):
        raise OrbitDeskMCPFehler("Ungueltige JSON-RPC-Antwort von OrbitDesk.", code="protokoll")
    if antwort.get("id") != anfrage_id:
        raise OrbitDeskMCPFehler("JSON-RPC-Antwort passt nicht zur Anfrage-ID.", code="protokoll")
    if "error" in antwort and antwort["error"]:
        err_obj = antwort["error"]
        msg = err_obj.get("message") if isinstance(err_obj, dict) else str(err_obj)
        raise OrbitDeskMCPFehler(f"OrbitDesk meldet Fehler: {msg}", code="rpc_fehler")

    result = antwort.get("result")
    if not isinstance(result, dict) or result.get("isError"):
        raise OrbitDeskMCPFehler("OrbitDesk-Werkzeug meldet einen Ausfuehrungsfehler.", code="rpc_fehler")

    content = result.get("content")
    if not isinstance(content, list) or not content or not isinstance(content[0], dict):
        raise OrbitDeskMCPFehler("Leere MCP-Antwort von OrbitDesk.", code="protokoll")

    roh_text = content[0].get("text")
    if not isinstance(roh_text, str):
        raise OrbitDeskMCPFehler("MCP-Inhalt enthaelt keinen Text.", code="protokoll")

    try:
        geparst = json.loads(roh_text)
    except ValueError as err:
        raise OrbitDeskMCPFehler("MCP-Antwort ist kein gueltiges JSON.", code="protokoll") from err

    if isinstance(geparst, dict):
        return _antwort_bereinigen(geparst)
    return {"daten": geparst}


# ---------------------------------------------------------------- Fachfunktionen


def leitwarte_abfragen(abruf: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    return mcp_aufrufen("orbitdesk_board", {}, abruf=abruf)


def hinweise_abfragen(abruf: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    return mcp_aufrufen("orbitdesk_hinweise", {}, abruf=abruf)


def status_abfragen(abruf: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    return mcp_aufrufen("orbitdesk_status", {}, abruf=abruf)


def kosten_abfragen(thema: str, abruf: Optional[Callable[..., Dict[str, Any]]] = None) -> Dict[str, Any]:
    sauber = str(thema or "").strip()
    if not sauber:
        raise OrbitDeskMCPFehler("Feld 'thema' fehlt fuer die Kostenabfrage.", code="eingabe")
    return mcp_aufrufen("orbitdesk_kosten_status", {"thema": sauber}, abruf=abruf)


def entscheidung_status_abfragen(
    karte_id: str,
    abruf_token: str,
    abruf: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    kid = str(karte_id or "").strip()
    tok = str(abruf_token or "").strip()
    if not kid or not tok:
        raise OrbitDeskMCPFehler("karte_id und abruf_token sind fuer den Entscheidungsstatus erforderlich.", code="eingabe")
    return mcp_aufrufen("orbitdesk_entscheidung_status", {"karte_id": kid, "abruf_token": tok}, abruf=abruf)


def orbi_fragen(
    text: str,
    anfrage_id: Optional[str] = None,
    abruf: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    sauber = str(text or "").strip()
    if not sauber:
        raise OrbitDeskMCPFehler("Nachricht an Orbi darf nicht leer sein.", code="eingabe")
    args: Dict[str, Any] = {"text": sauber}
    if anfrage_id and str(anfrage_id).strip():
        args["anfrage_id"] = str(anfrage_id).strip()
    return mcp_aufrufen("orbitdesk_orbi", args, abruf=abruf)


def orbi_verlauf_laden(
    nach: str = "",
    limit: int = 20,
    abruf: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    args: Dict[str, Any] = {"limit": max(1, min(20, int(limit)))}
    if nach and str(nach).strip():
        args["nach"] = str(nach).strip()
    return mcp_aufrufen("orbitdesk_orbi_verlauf", args, abruf=abruf)


# ---------------------------------------------------------------- Klartext-Formatierung


def leitwarte_text(daten: Dict[str, Any]) -> str:
    themen = daten.get("themen") or []
    worktrees = daten.get("worktrees") or []
    issues = daten.get("issues") or []
    prs = daten.get("prs") or []
    zeilen: List[str] = []
    if themen:
        zeilen.append(f"Themen ({len(themen)}):")
        for t in themen[:8]:
            if not isinstance(t, dict):
                continue
            name = t.get("thema") or "Projekt"
            master = pc._harness_anzeige(t.get("master"))
            status = t.get("status") or "aktiv"
            zeilen.append(f"- {name}: Master={master}, Status={status}")
    if worktrees:
        zeilen.append(f"Aktive Arbeitsbaeume: {len(worktrees)}")
    if prs:
        zeilen.append(f"Offene Pull Requests: {len(prs)}")
    if issues:
        zeilen.append(f"Offene Issues: {len(issues)}")
    if not zeilen:
        return "OrbitDesk-Leitwarte meldet aktuell keine aktiven Eintraege."
    return "\n".join(zeilen)


def hinweise_text(daten: Dict[str, Any]) -> str:
    liste = daten.get("hinweise") or daten.get("meldungen") or []
    if isinstance(liste, list) and liste:
        zeilen = []
        for h in liste[:8]:
            if isinstance(h, dict):
                titel = h.get("titel") or h.get("text") or h.get("meldung") or str(h)
                zeilen.append(f"- {titel}")
            else:
                zeilen.append(f"- {h}")
        return "OrbitDesk-Hinweise:\n" + "\n".join(zeilen)
    return "OrbitDesk hat aktuell keine offenen Hinweise."


def status_text(daten: Dict[str, Any]) -> str:
    themen = daten.get("themen") or []
    if not themen:
        return "OrbitDesk meldet aktuell keine konfigurierten Themen."
    zeilen = []
    for t in themen[:10]:
        if not isinstance(t, dict):
            continue
        name = t.get("thema") or "Projekt"
        master = pc._harness_anzeige(t.get("master"))
        status = t.get("status") or "unbekannt"
        kosten = t.get("kosten_usd")
        zusatz = f", Kosten={kosten:.4f} USD" if isinstance(kosten, (int, float)) else ""
        zeilen.append(f"- {name}: Master={master}, Status={status}{zusatz}")
    return "OrbitDesk-Status:\n" + "\n".join(zeilen)


def kosten_text(daten: Dict[str, Any]) -> str:
    thema = daten.get("thema") or "unbekannt"
    st = daten.get("status") if isinstance(daten.get("status"), dict) else daten
    verbraucht = st.get("verbraucht_usd")
    limit = st.get("budget_limit_usd")
    warnung = st.get("warnung_aktiv")
    v_txt = f"{verbraucht:.4f} USD" if isinstance(verbraucht, (int, float)) else "unbekannt"
    l_txt = f"{limit:.2f} USD" if isinstance(limit, (int, float)) else "kein Limit"
    w_txt = " (Warnung aktiv)" if warnung else ""
    return f"Kostenstatus {thema}: verbraucht {v_txt}, Budgetlimit {l_txt}{w_txt}."


def entscheidung_text(daten: Dict[str, Any]) -> str:
    if daten.get("gefunden") is False:
        return "Entscheidungskarte nicht gefunden oder Token ungueltig."
    status = daten.get("status") or "offen"
    antwort = daten.get("antwort") or daten.get("entscheidung") or ""
    if antwort:
        return f"Entscheidungsstatus: {status} — Antwort: {antwort}"
    return f"Entscheidungsstatus: {status} (noch keine Antwort von Sebastian)."


def orbi_antwort_text(daten: Dict[str, Any]) -> str:
    antwort = str(daten.get("antwort") or daten.get("text") or daten.get("meldung") or "").strip()
    if daten.get("plan") or daten.get("wartet_auf_bestaetigung"):
        hinweis = " (Plan wartet auf deine Bestaetigung mit 'ja' oder 'nein'.)"
        if antwort:
            return antwort + ("" if "ja" in antwort.lower() else hinweis)
        return "Orbi hat einen Plan vorbereitet." + hinweis
    return antwort or "Orbi hat geantwortet (kein Textinhalt)."
