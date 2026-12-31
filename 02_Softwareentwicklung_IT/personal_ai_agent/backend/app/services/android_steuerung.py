"""Sichere Android-Steuerung ueber lokales ADB mit Allowlist, Bestaetigungspflicht & Protokoll (#65).

Schutzgrenzen (Issue #65):
- **Nur im eigenen Netz:** erlaubt sind ausschliesslich Loopback (`127.0.0.1`,
  `localhost`), private LAN-Adressen (RFC 1918) und Tailscale-CGNAT
  (`100.64.0.0/10`) mit gueltigem Port `1..65535`. Keine oeffentlichen IPs,
  keine fremden Hostnamen, keine Shell-Sonderzeichen.
- **Feste Allowlist:** nur explizit benannte Lese- und Steueraktionen fuer
  Lautstaerke, Medienwiedergabe, Helligkeit und Bildschirm-Timeout. Kein
  Abschalten von Schutzfunktionen (`adb_enabled`, Sperrbildschirm, Paketpruefung
  usw.), keine beliebigen Shell-Befehle.
- **Aenderndes nur mit Bestaetigung:** ohne `bestaetigt=True` wird jede
  veraendernde Aktion als `status="bestaetigung_noetig"` zurueckgegeben und
  nicht ausgefuehrt.
- **Protokoll jeder Aktion:** jeder Versuch (auch abgelehnt oder unbestaetigt)
  wird als strukturierte JSONL-Zeile ohne Zugangsdaten protokolliert.
"""

from __future__ import annotations

import ipaddress
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence

_TAILSCALE_NETZ = ipaddress.ip_network("100.64.0.0/10")
_RFC1918_NETZE = (
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
)


def _standard_protokoll_pfad() -> Path:
    """Standardpfad fuer das Pflicht-Aktionsprotokoll (in Tests via ANDROID_STEUERUNG_PROTOKOLL umlenkbar)."""
    env_pfad = os.environ.get("ANDROID_STEUERUNG_PROTOKOLL", "").strip()
    if env_pfad:
        return Path(env_pfad)
    return Path.home() / ".personal_ai_agent" / "android_steuerung.jsonl"

_LAUTSTAERKE_STREAMS: Dict[str, int] = {
    "medien": 3,
    "klingelton": 2,
    "wecker": 4,
}

_MUSIK_KEYEVENTS: Dict[str, int] = {
    "play_pause": 85,
    "stopp": 86,
    "weiter": 87,
    "zurueck": 88,
}

_ERLAUBTE_LESE_EINSTELLUNGEN: Dict[str, str] = {
    "screen_brightness": "system",
    "screen_off_timeout": "system",
    "accelerometer_rotation": "system",
    "bluetooth_on": "global",
    "wifi_on": "global",
}

_ERLAUBTE_TIMEOUT_SEKUNDEN = {15, 30, 60, 120, 300, 600}

ERLAUBTE_AKTIONEN: Dict[str, Dict[str, Any]] = {
    "lautstaerke_lesen": {"aendert": False, "beschreibung": "Liest die aktuelle Lautstaerke"},
    "musik_status": {"aendert": False, "beschreibung": "Liest den aktuellen Medien-Status"},
    "einstellung_lesen": {"aendert": False, "beschreibung": "Liest eine freigegebene System-Einstellung"},
    "lautstaerke_setzen": {"aendert": True, "beschreibung": "Stellt die Lautstaerke ein"},
    "musik_steuern": {"aendert": True, "beschreibung": "Steuert die Medienwiedergabe am Handy"},
    "helligkeit_setzen": {"aendert": True, "beschreibung": "Stellt die Bildschirmhelligkeit ein"},
    "bildschirm_timeout_setzen": {"aendert": True, "beschreibung": "Stellt das Bildschirm-Timeout ein"},
}


def ist_lokales_ziel(ziel: str) -> bool:
    """Prueft strikt, ob ``ziel`` ein lokales ``host:port``-Ziel im eigenen Netz ist."""
    text = str(ziel or "").strip()
    if not text or re.search(r"[\s;&|`$<>'\"\\]", text):
        return False
    if text.count(":") != 1:
        return False
    host, port_str = text.split(":", 1)
    if not port_str.isdigit():
        return False
    port = int(port_str)
    if not (1 <= port <= 65535):
        return False
    if host.lower() == "localhost":
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    if ip.version != 4:
        return False
    return ip.is_loopback or any(ip in netz for netz in _RFC1918_NETZE) or (ip in _TAILSCALE_NETZ)


def _befehl_bauen(aktion: str, parameter: Dict[str, Any]) -> tuple[Optional[List[str]], Optional[str]]:
    """Baut aus Allowlist-Aktion und Parametern sichere ADB-Shell-Argumente (kein shell=True)."""
    if aktion == "lautstaerke_lesen":
        stream_name = str(parameter.get("stream") or "medien").strip().lower()
        if stream_name not in _LAUTSTAERKE_STREAMS:
            return None, f"Unbekannter Lautstaerke-Stream: {stream_name}"
        stream_id = _LAUTSTAERKE_STREAMS[stream_name]
        return ["cmd", "media_session", "volume", "--stream", str(stream_id), "--get"], None

    if aktion == "musik_status":
        return ["dumpsys", "media_session"], None

    if aktion == "einstellung_lesen":
        schluessel = str(parameter.get("schluessel") or "").strip().lower()
        if schluessel not in _ERLAUBTE_LESE_EINSTELLUNGEN:
            return None, f"Einstellung nicht auf der Allowlist: {schluessel or '(leer)'}"
        bereich = _ERLAUBTE_LESE_EINSTELLUNGEN[schluessel]
        return ["settings", "get", bereich, schluessel], None

    if aktion == "lautstaerke_setzen":
        stream_name = str(parameter.get("stream") or "medien").strip().lower()
        if stream_name not in _LAUTSTAERKE_STREAMS:
            return None, f"Unbekannter Lautstaerke-Stream: {stream_name}"
        stufe = parameter.get("stufe")
        if type(stufe) is not int or not (0 <= stufe <= 15):
            return None, "Lautstaerke-Stufe muss eine Ganzzahl zwischen 0 und 15 sein."
        stream_id = _LAUTSTAERKE_STREAMS[stream_name]
        return ["cmd", "media_session", "volume", "--stream", str(stream_id), "--set", str(stufe)], None

    if aktion == "musik_steuern":
        befehl = str(parameter.get("befehl") or "").strip().lower()
        if befehl not in _MUSIK_KEYEVENTS:
            return None, f"Unbekannter Musikbefehl: {befehl or '(leer)'}"
        return ["input", "keyevent", str(_MUSIK_KEYEVENTS[befehl])], None

    if aktion == "helligkeit_setzen":
        wert = parameter.get("wert")
        if type(wert) is not int or not (10 <= wert <= 255):
            return None, "Helligkeit muss eine Ganzzahl zwischen 10 und 255 sein."
        return ["settings", "put", "system", "screen_brightness", str(wert)], None

    if aktion == "bildschirm_timeout_setzen":
        sekunden = parameter.get("sekunden")
        if type(sekunden) is not int or sekunden not in _ERLAUBTE_TIMEOUT_SEKUNDEN:
            return None, "Timeout muss einer der erlaubten Werte (15, 30, 60, 120, 300, 600 s) sein."
        return ["settings", "put", "system", "screen_off_timeout", str(sekunden * 1000)], None

    return None, f"Aktion nicht auf der Allowlist: {aktion}"


def _protokollieren(
    protokoll_pfad: Optional[str | Path],
    *,
    aktion: str,
    ziel: str,
    status: str,
    bestaetigt: bool,
    parameter: Dict[str, Any],
    hinweis: str = "",
) -> None:
    pfad = Path(protokoll_pfad) if protokoll_pfad else _standard_protokoll_pfad()
    pfad.parent.mkdir(parents=True, exist_ok=True)
    eintrag = {
        "zeit": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "aktion": str(aktion),
        "ziel": str(ziel),
        "status": str(status),
        "bestaetigt": bool(bestaetigt),
        "parameter": {str(k): v for k, v in (parameter or {}).items() if isinstance(v, (str, int, float, bool))},
    }
    if hinweis:
        eintrag["hinweis"] = hinweis[:200]
    with open(pfad, "a", encoding="utf-8") as f:
        f.write(json.dumps(eintrag, ensure_ascii=False) + "\n")


def _standard_ausfuehrer(argv: Sequence[str], timeout: float) -> tuple[int, str, str]:
    proc = subprocess.run(
        list(argv),
        capture_output=True,
        text=True,
        timeout=timeout,
        shell=False,
        check=False,
    )
    return proc.returncode, (proc.stdout or "").strip(), (proc.stderr or "").strip()


def android_aktion_ausfuehren(
    aktion: str,
    parameter: Optional[Dict[str, Any]] = None,
    *,
    ziel: str = "127.0.0.1:5555",
    bestaetigt: bool = False,
    protokoll_pfad: Optional[str | Path] = None,
    ausfuehrer: Optional[Callable[[Sequence[str], float], tuple[int, str, str]]] = None,
    timeout: float = 10.0,
) -> Dict[str, Any]:
    """Prueft Allowlist, lokales Netz & Bestaetigungspflicht und protokolliert jede Aktion."""
    params = dict(parameter or {})
    aktion_sauber = str(aktion or "").strip().lower()

    # Fail-closed: wenn das Pflicht-Protokoll nicht schreibbar ist, wird nichts ausgefuehrt
    # und auch bei abgelehnten/unbestaetigten Aufrufen keine unbehandelte OSError geworfen.
    effektiver_pfad = Path(protokoll_pfad) if protokoll_pfad else _standard_protokoll_pfad()
    try:
        effektiver_pfad.parent.mkdir(parents=True, exist_ok=True)
        with open(effektiver_pfad, "a", encoding="utf-8"):
            pass
    except OSError as exc:
        return {
            "ok": False,
            "status": "fehler",
            "hinweis": f"Aktionsprotokoll nicht schreibbar ({type(exc).__name__}) — Aktion abgebrochen.",
        }

    if aktion_sauber not in ERLAUBTE_AKTIONEN:
        hinweis = f"Aktion '{aktion_sauber}' ist nicht auf der Allowlist."
        _protokollieren(
            effektiver_pfad,
            aktion=aktion_sauber,
            ziel=ziel,
            status="verboten",
            bestaetigt=bestaetigt,
            parameter=params,
            hinweis=hinweis,
        )
        return {"ok": False, "status": "verboten", "hinweis": hinweis}

    if not ist_lokales_ziel(ziel):
        hinweis = "Nur lokale Ziele (Loopback, privates LAN oder Tailscale mit Port) sind erlaubt."
        _protokollieren(
            effektiver_pfad,
            aktion=aktion_sauber,
            ziel=ziel,
            status="ungueltiges_ziel",
            bestaetigt=bestaetigt,
            parameter=params,
            hinweis=hinweis,
        )
        return {"ok": False, "status": "ungueltiges_ziel", "hinweis": hinweis}

    shell_args, fehler = _befehl_bauen(aktion_sauber, params)
    if fehler or not shell_args:
        _protokollieren(
            effektiver_pfad,
            aktion=aktion_sauber,
            ziel=ziel,
            status="verboten",
            bestaetigt=bestaetigt,
            parameter=params,
            hinweis=fehler or "Ungueltige Parameter.",
        )
        return {"ok": False, "status": "verboten", "hinweis": fehler or "Ungueltige Parameter."}

    argv = ["adb", "-s", str(ziel).strip(), "shell", *shell_args]
    aendert = bool(ERLAUBTE_AKTIONEN[aktion_sauber]["aendert"])
    if aendert and not bestaetigt:
        hinweis = f"Bestaetigung erforderlich fuer '{aktion_sauber}'."
        _protokollieren(
            effektiver_pfad,
            aktion=aktion_sauber,
            ziel=ziel,
            status="bestaetigung_noetig",
            bestaetigt=False,
            parameter=params,
            hinweis=hinweis,
        )
        return {
            "ok": False,
            "status": "bestaetigung_noetig",
            "bestaetigung_erforderlich": True,
            "aktion": aktion_sauber,
            "parameter": params,
            "vorschlag_befehl": shell_args,
            "hinweis": hinweis,
        }

    runner = ausfuehrer or _standard_ausfuehrer
    try:
        rc, stdout, stderr = runner(argv, timeout)
    except (OSError, subprocess.SubprocessError) as exc:
        hinweis = f"ADB-Ausfuehrung fehlgeschlagen: {type(exc).__name__}"
        _protokollieren(
            protokoll_pfad,
            aktion=aktion_sauber,
            ziel=ziel,
            status="fehler",
            bestaetigt=bestaetigt,
            parameter=params,
            hinweis=hinweis,
        )
        return {"ok": False, "status": "fehler", "hinweis": hinweis}

    status = "ausgefuehrt" if rc == 0 else "fehler"
    _protokollieren(
        protokoll_pfad,
        aktion=aktion_sauber,
        ziel=ziel,
        status=status,
        bestaetigt=bestaetigt,
        parameter=params,
        hinweis=stderr if rc != 0 else "",
    )
    return {
        "ok": rc == 0,
        "status": status,
        "aktion": aktion_sauber,
        "returncode": rc,
        "ausgabe": stdout[:1000],
        "fehler": stderr[:400] if rc != 0 else "",
    }


def adb_status_pruefen(
    *,
    ziel: str = "127.0.0.1:5555",
    ausfuehrer: Optional[Callable[[Sequence[str], float], tuple[int, str, str]]] = None,
    timeout: float = 5.0,
) -> Dict[str, Any]:
    """Prueft rein lesend, ob ein lokales ADB-Ziel ueber ``adb devices`` verbunden ist (#65)."""
    ziel_sauber = str(ziel or "").strip()
    if not ist_lokales_ziel(ziel_sauber):
        return {
            "ok": False,
            "status": "ungueltiges_ziel",
            "ziel": ziel_sauber,
            "geraete": [],
            "hinweis": "Nur lokale Ziele (Loopback, RFC-1918-LAN oder Tailscale mit Port) sind erlaubt.",
        }

    runner = ausfuehrer or _standard_ausfuehrer
    try:
        rc, stdout, stderr = runner(["adb", "devices"], timeout)
    except FileNotFoundError:
        return {
            "ok": False,
            "status": "fehler",
            "ziel": ziel_sauber,
            "geraete": [],
            "hinweis": "adb ist auf diesem Geraet nicht installiert.",
        }
    except (OSError, subprocess.SubprocessError) as exc:
        return {
            "ok": False,
            "status": "fehler",
            "ziel": ziel_sauber,
            "geraete": [],
            "hinweis": f"ADB-Statuspruefung fehlgeschlagen: {type(exc).__name__}",
        }

    if rc != 0:
        return {
            "ok": False,
            "status": "fehler",
            "ziel": ziel_sauber,
            "geraete": [],
            "hinweis": stderr[:300] or f"adb devices beendet mit Code {rc}",
        }

    geraete: List[Dict[str, str]] = []
    ziel_verbunden = False
    for zeile in stdout.splitlines():
        sauber = zeile.strip()
        if not sauber or sauber.startswith("List of devices") or sauber.startswith("*"):
            continue
        teile = sauber.split()
        if len(teile) >= 2:
            kennung, zustand = teile[0], teile[1]
            geraete.append({"kennung": kennung, "zustand": zustand})
            if kennung == ziel_sauber and zustand == "device":
                ziel_verbunden = True

    return {
        "ok": True,
        "status": "verbunden" if ziel_verbunden else "getrennt",
        "ziel": ziel_sauber,
        "geraete": geraete,
        "hinweis": (
            f"Lokales ADB-Ziel {ziel_sauber} ist verbunden."
            if ziel_verbunden
            else f"Lokales ADB-Ziel {ziel_sauber} ist derzeit nicht verbunden."
        ),
    }


def protokoll_lesen(
    *,
    limit: int = 50,
    protokoll_pfad: Optional[str | Path] = None,
) -> Dict[str, Any]:
    """Liest die neuesten Eintraege aus dem Android-Aktionsprotokoll (neueste zuerst, #65)."""
    grenze = max(1, min(int(limit), 100))
    pfad = Path(protokoll_pfad) if protokoll_pfad else _standard_protokoll_pfad()
    if not pfad.exists():
        return {"ok": True, "anzahl": 0, "eintraege": []}
    try:
        zeilen = pfad.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        return {
            "ok": False,
            "anzahl": 0,
            "eintraege": [],
            "hinweis": f"Aktionsprotokoll nicht lesbar ({type(exc).__name__}).",
        }
    eintraege: List[Dict[str, Any]] = []
    for zeile in reversed(zeilen):
        sauber = zeile.strip()
        if not sauber:
            continue
        try:
            obj = json.loads(sauber)
        except ValueError:
            continue
        if isinstance(obj, dict):
            eintraege.append(obj)
            if len(eintraege) >= grenze:
                break
    return {"ok": True, "anzahl": len(eintraege), "eintraege": eintraege}
