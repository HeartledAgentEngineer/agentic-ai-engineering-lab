"""PC-Jobs-, Harness- und OrbitDesk-Remote-Bridge für Sprachassistent & Werkzeuge (21.11.2026).

Ermöglicht vom Handy oder Web-Frontend aus (auch per Voice-Call im Auto):
- Live-Abfrage laufender PC-Jobs, aktiver Master-/Worker-Harnesses (Antigravity,
  Codex, Claude Code, Hermes) und wartender Aufträge.
- Ferndelegation neuer Aufgaben oder Weckrufe an den PC (OrbitDesk-PC-Endpoint
  mit SSRF-Schutz, direktes PC-Hermes-Gateway oder sicheres Auftragsbuch).
"""
from __future__ import annotations

import ipaddress
import json
import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional
from urllib.parse import urlsplit

import httpx

from app.services import auftrag_service as auftrag_mod
from app.services import laufende_arbeiten
from app.services.hermes_gateway import hermes_gateway

logger = logging.getLogger(__name__)

GUELTIGE_HARNESSES = ("auto", "hermes", "codex", "claude", "agy", "orbitdesk")
GUELTIGE_AKTIONEN = ("auftrag", "wecken", "status")
AUFTRAG_FRISCH_TAGE = 2        # aeltere unerledigte Auftraege gelten als liegengeblieben

_TAILSCALE_NETZ = ipaddress.ip_network("100.64.0.0/10")
_LOKALE_NETZE = tuple(ipaddress.ip_network(n) for n in (
    "127.0.0.0/8",
    "10.0.0.0/8",
    "172.16.0.0/12",
    "192.168.0.0/16",
    "169.254.0.0/16",
    "::1/128",
    "fc00::/7",
    "fe80::/10",
))

_SENSIBLE_THEMA_MARKER = (
    "privat", "tagebuch", "gesundheit", "alltag", "therapie",
    "personen", "chats", "familie", "beziehungen", "schlaf", "fotos", "erzaehlen",
)

_HARNESS_NAMEN = {
    "agy": "Antigravity",
    "codex": "Codex",
    "claude": "Claude Code",
    "hermes": "Hermes",
    "orbitdesk": "OrbitDesk",
    "workflow": "Workflow",
    "kontingent": "Kontingent",
}


def _ist_lokale_pc_url(url: str) -> bool:
    """SSRF-Schutz: erlaubt nur http(s) zu Loopback, LAN oder Tailscale (`100.64/10`, `*.ts.net`)."""
    if not isinstance(url, str):
        return False
    sauber = url.strip()
    if not sauber:
        return False
    try:
        teile = urlsplit(sauber)
    except ValueError:
        return False
    if teile.scheme.lower() not in ("http", "https"):
        return False
    if teile.username is not None or teile.password is not None:
        return False
    host = (teile.hostname or "").strip().lower().rstrip(".")
    if not host:
        return False
    if host == "localhost":
        return True
    if host.endswith(".ts.net"):
        labels = host.split(".")
        return (
            len(labels) >= 3
            and all(
                bool(lbl) and len(lbl) <= 63 and lbl.replace("-", "").isalnum()
                and lbl[0].isalnum() and lbl[-1].isalnum()
                for lbl in labels
            )
        )
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    if addr.is_multicast or addr.is_unspecified:
        return False
    if addr.is_loopback:
        return True
    addr = getattr(addr, "ipv4_mapped", None) or addr
    if addr.version == 4 and addr in _TAILSCALE_NETZ:
        return True
    return any(addr.version == netz.version and addr in netz for netz in _LOKALE_NETZE)


def _thema_ist_sensibel(name: Any) -> bool:
    """Erkennt private/sensible Themennamen für technische Ausleitungen."""
    text = str(name or "").strip().lower()
    if not text:
        return False
    return any(m in text for m in _SENSIBLE_THEMA_MARKER)


def _harness_anzeige(roh: Optional[str]) -> str:
    key = str(roh or "").strip().lower()
    return _HARNESS_NAMEN.get(key, roh or "unbekannt")


def _orbitdesk_daten_ordner() -> Optional[Path]:
    env_dir = os.environ.get("ORBITDESK_DATA_DIR", "").strip()
    if env_dir:
        kandidat = Path(env_dir)
        return kandidat if kandidat.is_dir() else None
    standard = Path.home() / ".master-schalter"
    return standard if standard.is_dir() else None


def _json_lesen(pfad: Path, standard: Any) -> Any:
    try:
        return json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return standard


def _lokale_orbitdesk_themen(ordner: Path, thema_filter: Optional[str] = None) -> List[Dict[str, Any]]:
    """Liest Themen, aktive Master/Worker und Goals schreibgeschützt aus dem OrbitDesk-Datenordner."""
    paare_roh = _json_lesen(ordner / "paare.json", [])
    modi_roh = _json_lesen(ordner / "themenmodi.json", {})
    modi_themen = modi_roh.get("themen") if isinstance(modi_roh, dict) else {}
    if not isinstance(modi_themen, dict):
        modi_themen = {}

    ziele_dir = ordner / "ziele"
    ziele_map: Dict[str, Dict[str, Any]] = {}
    if ziele_dir.is_dir():
        for datei in sorted(ziele_dir.glob("*.json")):
            daten = _json_lesen(datei, None)
            if isinstance(daten, dict):
                key = str(daten.get("thema") or datei.stem).strip()
                if key:
                    ziele_map[key] = daten

    bekannt: Dict[str, Dict[str, Any]] = {}
    if isinstance(paare_roh, list):
        for eintrag in paare_roh:
            if not isinstance(eintrag, dict):
                continue
            name = str(eintrag.get("thema") or "").strip()
            if name:
                bekannt.setdefault(name, {"thema": name, "aktiv": bool(eintrag.get("aktiv"))})
    for name in sorted(set(modi_themen) | set(ziele_map)):
        if name:
            bekannt.setdefault(name, {"thema": name, "aktiv": True})

    suche = str(thema_filter or "").strip().lower()
    out: List[Dict[str, Any]] = []
    for name in sorted(bekannt):
        if suche and suche not in name.lower():
            continue
        profil = modi_themen.get(name) if isinstance(modi_themen.get(name), dict) else {}
        ziel = ziele_map.get(name) or {}
        sensibel = _thema_ist_sensibel(name)
        eintrag: Dict[str, Any] = {
            "thema": name,
            "aktiv": bekannt[name].get("aktiv", True),
            "master": str(profil.get("master") or "kontingent"),
            "worker": str(profil.get("worker") or "workflow"),
            "modell": profil.get("modell"),
            "status": str(ziel.get("status") or "unbekannt"),
            "sensibel": sensibel,
        }
        if sensibel:
            eintrag["titel"] = "[Persönliches Thema]"
            eintrag["laufende_arbeit"] = ""
            eintrag["naechster_schritt"] = ""
            eintrag["wartegrung"] = "geschützt" if ziel.get("wartegrung") else None
        else:
            eintrag["titel"] = str(ziel.get("titel") or "")
            eintrag["laufende_arbeit"] = str(ziel.get("laufende_arbeit") or "")
            eintrag["naechster_schritt"] = str(ziel.get("naechster_schritt") or "")
            eintrag["wartegrung"] = ziel.get("wartegrung")
        out.append(eintrag)
    return out


def _remote_headers() -> Dict[str, str]:
    token = os.environ.get("ORBITDESK_PC_TOKEN", "").strip()
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
        headers["X-API-Key"] = token
    return headers


def _timeout_s() -> float:
    roh = os.environ.get("ORBITDESK_PC_TIMEOUT", "4.0").strip()
    try:
        return max(0.5, min(15.0, float(roh)))
    except ValueError:
        return 4.0


def _http_aufruf(methode: str, url: str, payload: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    timeout = _timeout_s()
    headers = _remote_headers()
    with httpx.Client(timeout=timeout) as client:
        if methode.upper() == "GET":
            resp = client.get(url, headers=headers)
        else:
            resp = client.post(url, headers=headers, json=payload or {})
        resp.raise_for_status()
        daten = resp.json()
        return daten if isinstance(daten, dict) else {"daten": daten}


def _eintrag_bereinigen(roh: Dict[str, Any]) -> Dict[str, Any]:
    kopie = dict(roh)
    name = kopie.get("thema") or kopie.get("projekt") or ""
    if _thema_ist_sensibel(name):
        kopie["sensibel"] = True
        kopie["titel"] = "[Persönliches Thema]"
        kopie["laufende_arbeit"] = ""
        kopie["naechster_schritt"] = ""
        kopie["wartegrung"] = "geschützt" if kopie.get("wartegrung") else None
    return kopie


def pc_jobs_status(
    erfrischen: bool = True,
    thema: Optional[str] = None,
    abruf: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Aggregiert laufende PC-Jobs, OrbitDesk-Harnesses, Hintergrundarbeiten und Aufträge."""
    del erfrischen  # reserviert für konsistente Werkzeug-Signatur
    themen_remote: List[Dict[str, Any]] = []
    remote_fehler: Optional[str] = None
    remote_url = os.environ.get("ORBITDESK_PC_URL", "").strip().rstrip("/")
    transport = abruf or _http_aufruf

    if remote_url:
        if not _ist_lokale_pc_url(remote_url):
            remote_fehler = "OrbitDesk-PC-URL blockiert (nur localhost, LAN oder Tailscale erlaubt)."
        else:
            try:
                res = transport("GET", f"{remote_url}/api/status", None)
                roh_liste = res.get("themen") or res.get("jobs") or []
                if isinstance(roh_liste, list):
                    suche = str(thema or "").strip().lower()
                    for item in roh_liste:
                        if not isinstance(item, dict):
                            continue
                        t_name = str(item.get("thema") or item.get("projekt") or "")
                        if suche and suche not in t_name.lower():
                            continue
                        themen_remote.append(_eintrag_bereinigen(item))
            except Exception as err:
                remote_fehler = f"OrbitDesk-PC nicht erreichbar ({type(err).__name__})."

    ordner = _orbitdesk_daten_ordner()
    themen_lokal = _lokale_orbitdesk_themen(ordner, thema_filter=thema) if ordner else []

    arbeiten_daten = laufende_arbeiten.alles()
    auftraege_roh = auftrag_mod.auftrag_service.alle(limit=25)
    frisch_ab = (datetime.now() - timedelta(days=AUFTRAG_FRISCH_TAGE)).strftime("%Y-%m-%dT%H:%M:%S")
    unerledigt = [a for a in auftraege_roh if a.get("status") in (auftrag_mod.OFFEN, auftrag_mod.LAEUFT)]
    # Liegengebliebenes ist kein aktueller PC-Stand (Issue #760); es wird nur noch gezaehlt.
    aktuell = [a for a in unerledigt if str(a.get("erstellt") or "")[:19] >= frisch_ab]
    auftraege_aktiv = [
        {
            "id": str(a.get("id") or "")[:8],
            "status": a.get("status"),
            "kategorie": a.get("kategorie"),
            "auftrag": "[Geschützt]" if _thema_ist_sensibel(a.get("auftrag")) else str(a.get("auftrag") or "")[:140],
        }
        for a in aktuell
    ]

    kombiniert = themen_remote if themen_remote else themen_lokal
    return {
        "ok": True,
        "quelle": "orbitdesk_remote" if themen_remote else ("orbitdesk_lokal" if themen_lokal else "agent_auftragsbuch"),
        "remote_konfiguriert": bool(remote_url),
        "remote_fehler": remote_fehler,
        "themen": kombiniert,
        "laufende_arbeiten": arbeiten_daten.get("arbeiten") or [],
        "offene_auftraege": auftraege_aktiv,
        "alte_auftraege": len(unerledigt) - len(aktuell),
        "hermes_pc_konfiguriert": bool(hermes_gateway.ist_konfiguriert),
    }


def pc_jobs_text(daten: Dict[str, Any], kurz_fuer_sprache: bool = False) -> str:
    """Formatiert den PC-Job-/Harness-Stand in klarem Deutsch."""
    themen = daten.get("themen") or []
    arbeiten = daten.get("laufende_arbeiten") or []
    auftraege = daten.get("offene_auftraege") or []
    saetze: List[str] = []
    # Ohne Verbindung ist „es laeuft nichts“ geraten. Das gehoert an den Anfang (Issue #760).
    if not themen and (daten.get("remote_fehler") or not daten.get("remote_konfiguriert", True)):
        grund = daten.get("remote_fehler") or "OrbitDesk-PC ist am Handy nicht eingerichtet."
        saetze.append("Keine Verbindung zu OrbitDesk. Was am PC läuft, ist gerade unbekannt."
                      + ("" if kurz_fuer_sprache else f" ({grund})"))

    if themen:
        ausschnitt = themen[:4] if kurz_fuer_sprache else themen[:10]
        for t in ausschnitt:
            name = t.get("thema") or "Projekt"
            master = _harness_anzeige(t.get("master"))
            worker = _harness_anzeige(t.get("worker"))
            status = t.get("status") or "aktiv"
            detail = t.get("laufende_arbeit") or t.get("naechster_schritt") or ""
            if kurz_fuer_sprache:
                teil = f"Projekt {name} läuft bei Master {master}, Worker {worker}, Status {status}"
                if detail and not t.get("sensibel"):
                    teil += f", aktuell {detail}"
                saetze.append(teil.rstrip(".") + ".")
            else:
                zeile = f"- {name}: Master={master}, Worker={worker}, Status={status}"
                if t.get("modell"):
                    zeile += f", Modell={t['modell']}"
                if detail and not t.get("sensibel"):
                    zeile += f" | {detail}"
                if t.get("wartegrung"):
                    zeile += f" (Wartegrund: {t['wartegrung']})"
                saetze.append(zeile)

    if arbeiten:
        laeuft_n = sum(1 for a in arbeiten if a.get("zustand") == "laeuft")
        saetze.append(
            f"Im Backend laufen aktuell {laeuft_n} Hintergrundarbeiten."
            if kurz_fuer_sprache
            else f"Backend-Hintergrundarbeiten: {len(arbeiten)} Einträge ({laeuft_n} aktiv)."
        )

    if auftraege:
        if kurz_fuer_sprache:
            saetze.append(f"Im Auftragsbuch stehen {len(auftraege)} offene oder laufende PC-Aufträge.")
        else:
            for a in auftraege[:5]:
                saetze.append(f"- Auftrag {a['id']} ({a['status']}): {a['auftrag']}")

    if daten.get("alte_auftraege") and not kurz_fuer_sprache:
        saetze.append(f"Dazu {daten['alte_auftraege']} liegengebliebene Einträge im eigenen Auftragsbuch, älter als "
                      f"{AUFTRAG_FRISCH_TAGE} Tage. Das ist kein aktueller Stand.")
    if not saetze:
        return "Aktuell sind keine aktiven PC-Jobs oder offenen Aufträge eingetragen."

    return " ".join(saetze) if kurz_fuer_sprache else "\n".join(saetze)


def pc_job_delegieren(
    auftrag: str,
    ziel_harness: str = "auto",
    thema: str = "",
    aktion: str = "auftrag",
    abruf: Optional[Callable[..., Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Delegiert einen Coding-/Steuer-Auftrag an OrbitDesk-PC, PC-Hermes oder das Auftragsbuch."""
    sauber_auftrag = str(auftrag or "").strip()
    if not sauber_auftrag:
        raise ValueError("Feld 'auftrag' darf nicht leer sein.")
    harness = str(ziel_harness or "auto").strip().lower()
    if harness not in GUELTIGE_HARNESSES:
        raise ValueError(f"Ungültiges Harness '{ziel_harness}' (erlaubt: {', '.join(GUELTIGE_HARNESSES)}).")
    akt = str(aktion or "auftrag").strip().lower()
    if akt not in GUELTIGE_AKTIONEN:
        raise ValueError(f"Ungültige Aktion '{aktion}' (erlaubt: {', '.join(GUELTIGE_AKTIONEN)}).")
    sauber_thema = str(thema or "").strip()
    if sauber_thema and _thema_ist_sensibel(sauber_thema):
        raise ValueError(f"Persönliches Thema '{sauber_thema}' darf nicht an externe PC-Harnesses delegiert werden.")

    remote_url = os.environ.get("ORBITDESK_PC_URL", "").strip().rstrip("/")
    transport = abruf or _http_aufruf
    remote_hinweis: Optional[str] = None

    if remote_url:
        if not _ist_lokale_pc_url(remote_url):
            remote_hinweis = "OrbitDesk-PC-URL aus Sicherheitsgründen abgewiesen."
        else:
            try:
                res = transport("POST", f"{remote_url}/api/delegieren", {
                    "auftrag": sauber_auftrag,
                    "ziel_harness": harness,
                    "thema": sauber_thema,
                    "aktion": akt,
                })
                if res.get("ok") is not False:
                    job_id = str(res.get("job_id") or res.get("id") or "pc-remote")
                    return {
                        "ok": True,
                        "quelle": "orbitdesk_pc",
                        "harness": harness,
                        "thema": sauber_thema,
                        "aktion": akt,
                        "job_id": job_id,
                        "meldung": str(res.get("meldung") or f"Auftrag an OrbitDesk ({_harness_anzeige(harness)}) übergeben."),
                    }
                remote_hinweis = str(res.get("fehler") or res.get("meldung") or "OrbitDesk lehnte ab.")
            except Exception as err:
                remote_hinweis = f"OrbitDesk-PC nicht erreichbar ({type(err).__name__})."

    if harness in ("auto", "hermes") and hermes_gateway.ist_konfiguriert and hermes_gateway.is_online():
        text_antwort = hermes_gateway.sende_auftrag(sauber_auftrag)
        if text_antwort:
            return {
                "ok": True,
                "quelle": "hermes_pc",
                "harness": "hermes",
                "thema": sauber_thema,
                "aktion": akt,
                "job_id": "hermes-pc",
                "meldung": "Auftrag direkt an den PC-Hermes übergeben.",
            }

    hinweis = f"Remote-Delegation [Harness: {harness}, Thema: {sauber_thema or 'auto'}, Aktion: {akt}]"
    if remote_hinweis:
        hinweis += f" ({remote_hinweis})"
    eintrag = auftrag_mod.auftrag_service.anlegen(
        auftrag=sauber_auftrag,
        hinweis=hinweis,
        kategorie="pc_remote",
        komplexitaet="mittel",
    )
    return {
        "ok": True,
        "quelle": "auftragsbuch_warteschlange",
        "harness": harness,
        "thema": sauber_thema,
        "aktion": akt,
        "job_id": eintrag.get("id"),
        "meldung": (
            f"Auftrag für {_harness_anzeige(harness)} ins Auftragsbuch eingereiht "
            f"(Kennung {str(eintrag.get('id') or '')[:8]})."
        ),
    }


def delegation_text(daten: Dict[str, Any]) -> str:
    if not daten.get("ok"):
        return str(daten.get("meldung") or daten.get("fehler") or "Delegation fehlgeschlagen.")
    return str(daten.get("meldung") or "Auftrag erfolgreich übergeben.")
