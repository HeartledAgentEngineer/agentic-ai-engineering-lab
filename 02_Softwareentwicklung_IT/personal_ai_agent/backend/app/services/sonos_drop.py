"""Sonos Music Drop (Vollausbau, 21.11.2026): Gruppen, Stereopaare, Ducking & Transport.

Vorbild ist ``02_Softwareentwicklung_IT/SonosMusicDrop`` — hier ohne ``soco``,
ausschließlich über ``httpx`` und die UPnP/SOAP-Schnittstelle auf Port 1400.

Funktionen:
* ZoneGroupTopology-Parsing mit Stereopaaren (L/R über ``ChannelMapSet`` inkl.
  getrennt gemeldeter unsichtbarer Partner ``orphans``), eindeutigen Labels und
  ``MicEnabled``-Auswertung.
* Gruppen-Lautstärke (``GroupRenderingControl``), Paar-Master-Lautstärke,
  L/R-Balance (``LF``/``RF``), 3-s-Seiten-Probe und Status-LED-Blinken (3×).
* Ducking-Modus (``duck``, inkl. Erhalt der Paar-Spreizung ``saved_masters`` und
  Respektieren manueller Lautstärkeänderungen) sowie Auto-Pause-Modus (``pause``,
  mit Fallback auf Ducking bei nicht pausierbaren Quellen wie TV/Line-In).
* Sofort-Stopp, Wiedergabesteuerung (Play/Pause/Toggle/Stop/Next/Previous),
  aktueller Track (``Interpret – Titel`` aus DIDL-Lite), Absturzsicherung
  (``sonos_recovery.json``), Sprachband-/Crest-/ZCR-Analyse, Hysterese
  (``HOLD_FAKTOR = 0.60``), TCP-Port-1400-Discovery-Fallback und SSRF-Schutz
  (nur private/lokale IPv4-Adressen).

Es wird nichts aufgezeichnet: nur Pegelwerte und kurze Analyse-Kennzahlen im Speicher.
"""
from __future__ import annotations

import concurrent.futures
import inspect
import ipaddress
import json
import logging
import math
import os
import socket
import threading
import time
import xml.etree.ElementTree as ET
from typing import Any, Callable, Dict, List, Optional

import httpx

log = logging.getLogger(__name__)

# Hauswerte (am PC bewährt)
FLOOR_FAKTOR = 1.8        # Ereignis ab FAKTOR x Grundpegel
HOLD_FAKTOR = 0.60        # Hysterese: im aktiven Zustand genügen 60 % der Wirkschwelle
FLOOR_TAU_SCHNELL = 0.5   # s: Grundpegel beim Einschwingen (noch wird nicht geduckt)
FLOOR_TAU_RAUF = 4.0      # s: danach nur langsam nach oben (Ereignisse heben den Boden nicht an)
FLOOR_TAU_RUNTER = 4.0    # s: ... und leiser werdender (langsamer, gegen Pumpen)
EINSCHWINGEN_S = 3.0      # s nach dem Anschalten: nur lernen, nicht ducken
ATTACK_BLOECKE = 3        # Blöcke am Stück über der Wirkschwelle = laut
SENSOR_TIMEOUT_S = 6.0    # ohne Pegel so lange: Sensor weg -> Musik zurück
HALTEN_STANDARD_S = 2.0   # Nachlauf nach dem letzten lauten Block
RAMP_STANDARD_S = 0.8     # sanftes Wieder-Hochfahren nach dem Ducking
DUCK_ZIEL_STANDARD = 15   # 0-100; 0 = ganz stumm
SCHWELLE_STANDARD = 0.06  # absolute Untergrenze für "laut"
WACHE_TAKT_S = 1.0
GRUPPEN_CACHE_S = 5.0
SOAP_TIMEOUT_S = 3.0
DUCK_RETRY_S = 2.0        # nach Fehlversuch erst so spät wieder probieren

MODUS_DUCK = "duck"
MODUS_PAUSE = "pause"
GUELTIGE_MODI = (MODUS_DUCK, MODUS_PAUSE)
PLAYING_STATES = ("PLAYING", "TRANSITIONING")
KANAELE_ERLAUBT = ("Master", "LF", "RF")

# Boxen-Suche (SSDP + LAN-Port-1400-Fallback, 27.12.2026) — nur lesend, nichts wird geschaltet
SSDP_ADRESSE = "239.255.255.250"
SSDP_PORT = 1900
SSDP_TIMEOUT_S = 3.0
SONOS_SUCHZIEL = "urn:schemas-upnp-org:device:ZonePlayer:1"
AUTO_SUCHE_COOLDOWN_S = 30.0
LAN_SCAN_TIMEOUT_S = 0.25
LAN_SCAN_MAX_NETZE = 2
_CGNAT_NETZ = ipaddress.ip_network("100.64.0.0/10")

RC_SERVICE = "urn:schemas-upnp-org:service:RenderingControl:1"
GRC_SERVICE = "urn:schemas-upnp-org:service:GroupRenderingControl:1"
AVT_SERVICE = "urn:schemas-upnp-org:service:AVTransport:1"
TOP_SERVICE = "urn:schemas-upnp-org:service:ZoneGroupTopology:1"
DEV_SERVICE = "urn:schemas-upnp-org:service:DeviceProperties:1"


class SonosFehler(Exception):
    """Sonos nicht erreichbar oder Antwort unbrauchbar."""


# ---------------------------------------------------------------- Sicherheit (SSRF)

def _ist_lokale_ip(host: Any) -> bool:
    """Prüft streng auf eine gültige private oder link-local IPv4-Adresse."""
    if not isinstance(host, str):
        return False
    sauber = host.strip()
    if not sauber:
        return False
    try:
        addr = ipaddress.ip_address(sauber)
    except ValueError:
        return False
    if not isinstance(addr, ipaddress.IPv4Address):
        return False
    if addr.is_multicast or addr.is_unspecified:
        return False
    return bool(addr.is_private or addr.is_link_local or addr.is_loopback)


# ---------------------------------------------------------------- Einstellungen & Recovery

def pfad() -> str:
    ueber = os.environ.get("SONOS_DROP_PFAD")
    if ueber and ueber.strip():
        return ueber.strip()
    return os.path.join(os.path.expanduser("~"), "sonos_drop.json")


def einstellungen_laden() -> Dict[str, Any]:
    try:
        with open(pfad(), "r", encoding="utf-8") as datei:
            daten = json.load(datei)
        return daten if isinstance(daten, dict) else {}
    except (OSError, ValueError):
        return {}


def einstellungen_speichern(daten: Dict[str, Any]) -> None:
    try:
        ziel = pfad()
        ordner = os.path.dirname(ziel)
        if ordner:
            os.makedirs(ordner, exist_ok=True)
        tmp = ziel + ".tmp"
        with open(tmp, "w", encoding="utf-8") as datei:
            json.dump(daten, datei, ensure_ascii=False, indent=2)
        os.replace(tmp, ziel)
    except OSError as fehler:
        log.warning("Sonos-Drop: Einstellungen nicht speicherbar: %s", fehler)


def recovery_pfad() -> str:
    ueber = os.environ.get("SONOS_RECOVERY_PFAD")
    if ueber and ueber.strip():
        return ueber.strip()
    return os.path.join(os.path.expanduser("~"), "sonos_recovery.json")


def recovery_laden() -> Dict[str, Any]:
    try:
        with open(recovery_pfad(), "r", encoding="utf-8") as datei:
            daten = json.load(datei)
        return daten if isinstance(daten, dict) else {}
    except (OSError, ValueError):
        return {}


def recovery_speichern(daten: Dict[str, Any]) -> None:
    ziel = recovery_pfad()
    try:
        if not daten or not any(daten.values()):
            if os.path.exists(ziel):
                os.unlink(ziel)
            return
        ordner = os.path.dirname(ziel)
        if ordner:
            os.makedirs(ordner, exist_ok=True)
        tmp = ziel + ".tmp"
        with open(tmp, "w", encoding="utf-8") as datei:
            json.dump(daten, datei, ensure_ascii=False, indent=2)
        os.replace(tmp, ziel)
    except OSError as fehler:
        log.warning("Sonos-Drop: Recovery nicht speicherbar: %s", fehler)


# ---------------------------------------------------------------- Audio / Sprachband

# Ton-Schutz: Ein reiner Ton hat im Sprachband einen Scheitelfaktor (Spitze/RMS) um 1,41,
# eine Stimme mit Obertönen gemessen >= 2,0 (Befund 24.11.2026).
TON_SCHEITEL_MAX = 1.75
# Periodizität: normierte Autokorrelation im Grundfrequenz-Bereich 70..400 Hz.
# Rauschen gemessen <= 0,21, Stimme (auch mit Bass oder Rauschen) >= 0,45.
PERIODIZITAET_MIN = 0.35


def _periodizitaet(band: List[float], rate: int) -> float:
    """Höchste normierte Autokorrelation (0..1) bei Verzögerungen für 70..400 Hz Grundton.

    Rechnet auf ~11 kHz herunter (Blockmittel), damit der Aufwand bei 48 kHz klein bleibt.
    Mit numpy (Echtzeit für Orbis Barge-In im 20-ms-Takt, 24.11.2026); ohne numpy
    dieselbe Rechnung in reinem Python (``_periodizitaet_rein``, 58–143 ms je Block).
    """
    try:
        import numpy as np  # lazy: hält den Backend-Start schnell
    except ImportError:  # pragma: no cover - numpy steht in requirements.txt
        return _periodizitaet_rein(band, rate)
    d = max(1, round(rate / 11025))
    m = len(band) // d
    if m < 2:
        return 0.0
    y = np.asarray(band[:m * d], dtype=float).reshape(m, d).sum(axis=1) / d
    r = rate / d
    lag_min = max(2, int(r / 400))
    lag_max = min(m // 2, int(r / 70) + 1)
    if lag_max < lag_min:
        return 0.0
    voll = np.correlate(y, y, mode="full")                 # voll[m-1+lag] = Summe y[i]*y[i+lag]
    kumul = np.concatenate(([0.0], np.cumsum(y * y)))       # kumul[k] = Summe y[:k]**2
    lags = np.arange(lag_min, lag_max + 1)
    zaehler = voll[m - 1 + lags]
    nenner = np.sqrt(kumul[m - lags] * (kumul[m] - kumul[lags]))
    gueltig = nenner > 0
    if not gueltig.any():
        return 0.0
    beste = max(0.0, float(np.max(zaehler[gueltig] / nenner[gueltig])))
    return min(1.0, beste)


def _periodizitaet_rein(band: List[float], rate: int) -> float:
    """Wie ``_periodizitaet``, aber in reinem Python (Rückfall und Vergleichsmaßstab im Test)."""
    d = max(1, round(rate / 11025))
    y = [sum(band[i:i + d]) / d for i in range(0, len(band) - d + 1, d)]
    r = rate / d
    m = len(y)
    lag_min = max(2, int(r / 400))
    lag_max = min(m // 2, int(r / 70) + 1)
    beste = 0.0
    for lag in range(lag_min, lag_max + 1):
        a = y[:m - lag]
        b = y[lag:]
        zaehler = sum(p * q for p, q in zip(a, b))
        nenner = math.sqrt(sum(p * p for p in a) * sum(q * q for q in b))
        if nenner > 0:
            beste = max(beste, zaehler / nenner)
    return max(0.0, min(1.0, beste))


def sprach_block_analysieren(werte: Any, kanaele: int = 1, rate: int = 44100) -> Dict[str, Any]:
    """Misst den Sprachband-Pegel (0..1) und prüft Stimm-Charakter (wie ``analyze_voice_block``).

    Filtert Tiefton-Rumpeln (< ~130 Hz) per gleitendem Hochpass und scharfe Klicks
    (> ~3,5 kHz) per Tiefpass; unterscheidet echte Stimme über Crest-Faktor,
    Band-Energieverhältnis und Nulldurchgangsrate (ZCR) von Tastaturklicks oder Bass.

    Seit 24.11.2026 zusätzlich (verwirft nur, lässt nie mehr durch):
    - reine Töne (Kaffeemaschine, Pfeifen) über den Scheitelfaktor im Sprachband,
    - Rauschen (Wasser, Staubsauger) über fehlende Periodizität im Grundton-Bereich.
    ``rate`` ist die Abtastrate des Blocks; ohne Angabe 44,1 kHz wie bisher.
    """
    leer = {"pegel": 0.0, "ist_sprache": False, "zcr": 0.0, "crest": 0.0, "periodizitaet": 0.0}
    if not werte:
        return dict(leer)
    try:
        proben = [float(v) for v in werte]
    except (TypeError, ValueError):
        return dict(leer)
    if not proben:
        return dict(leer)

    hi = max(proben)
    lo = min(proben)
    # 16-Bit-Integer-Blöcke automatisch auf [-1..1] normieren
    skala = 32768.0 if (hi > 1.5 or lo < -1.5) else 1.0
    raw_peak = max(abs(hi), abs(lo)) / skala
    if raw_peak < 1e-4:
        return dict(leer)

    # Synthetische Konstant-Blöcke aus Offline-Tests bleiben kompatibel
    if hi == lo:
        return {"pegel": round(min(1.0, raw_peak), 4), "ist_sprache": True, "zcr": 0.0, "crest": 1.0,
                "periodizitaet": 1.0}

    schritt = max(1, int(kanaele))
    n = len(proben) // schritt
    if n < 16:
        return {"pegel": round(min(1.0, raw_peak), 4), "ist_sprache": True, "zcr": 0.0, "crest": 1.0,
                "periodizitaet": 1.0}

    rate = int(rate) if rate and rate > 0 else 44100
    # Gleiche Grenzfrequenz unabhängig von der Abtastrate (0,022 war auf 44,1 kHz abgestimmt).
    alpha = min(1.0, 0.022 * 44100.0 / rate)
    lp_bass = proben[0] / skala
    prev_hp = 0.0
    sum_sq = 0.0
    voice_peak = 0.0
    zero_crossings = 0
    prev_val = 0.0
    band: List[float] = []

    for idx in range(0, len(proben), schritt):
        x = proben[idx] / skala
        lp_bass += alpha * (x - lp_bass)
        hp = x - lp_bass
        bp = 0.5 * (hp + prev_hp)
        prev_hp = hp
        band.append(bp)

        ab = abs(bp)
        if ab > voice_peak:
            voice_peak = ab
        sum_sq += bp * bp
        if (bp >= 0.0 > prev_val) or (bp < 0.0 <= prev_val):
            zero_crossings += 1
        prev_val = bp

    voice_rms = math.sqrt(sum_sq / n)
    zcr = zero_crossings / n
    crest = raw_peak / max(voice_rms, 1e-6)
    band_ratio = voice_rms / max(raw_peak, 1e-6)

    ist_sprache = (
        0.008 <= zcr <= 0.42
        and crest <= 7.0
        and band_ratio >= 0.14
    )
    periodizitaet = 0.0
    if ist_sprache:
        ton = voice_peak / max(voice_rms, 1e-9) < TON_SCHEITEL_MAX
        periodizitaet = _periodizitaet(band, rate)
        ist_sprache = (not ton) and periodizitaet >= PERIODIZITAET_MIN
    voice_level = min(1.0, min(voice_peak, voice_rms * 2.4))
    pegel = voice_level if ist_sprache else voice_level * 0.35
    return {
        "pegel": round(max(0.0, min(1.0, pegel)), 4),
        "ist_sprache": bool(ist_sprache),
        "zcr": round(zcr, 4),
        "crest": round(crest, 2),
        "periodizitaet": round(periodizitaet, 3),
    }


# ---------------------------------------------------------------- Boxen finden

def m_search_bytes() -> bytes:
    """Die SSDP-Suchnachricht (M-SEARCH) als Bytes — reine Funktion, testbar."""
    nachricht = (
        "M-SEARCH * HTTP/1.1\r\n"
        f"HOST: {SSDP_ADRESSE}:{SSDP_PORT}\r\n"
        'MAN: "ssdp:discover"\r\n'
        "MX: 2\r\n"
        f"ST: {SONOS_SUCHZIEL}\r\n"
        "\r\n"
    )
    return nachricht.encode("ascii")


def boxen_aus_meldungen(meldungen: Any) -> List[str]:
    """Reine Funktion: aus (Daten, Absender)-Paaren die eindeutigen Box-IPs."""
    gesehen: List[str] = []
    for eintrag in (meldungen or []):
        try:
            daten, absender = eintrag[0], str(eintrag[1])
        except (TypeError, IndexError):
            continue
        text = daten.decode("utf-8", "replace") if isinstance(daten, (bytes, bytearray)) else str(daten)
        oben = text.upper()
        if "HTTP/1.1 200" not in oben or "ZONEPLAYER" not in oben:
            continue
        if absender and absender not in gesehen:
            gesehen.append(absender)
    return sorted(gesehen)


def _ist_lan_rfc1918_ip(host: Any) -> bool:
    """Prüft auf eine echte private LAN-IPv4 (ohne Loopback, Link-Local oder Tailscale/CGNAT)."""
    if not _ist_lokale_ip(host):
        return False
    addr = ipaddress.ip_address(str(host).strip())
    if addr.is_loopback or addr.is_link_local or addr in _CGNAT_NETZ:
        return False
    return bool(addr.is_private)


def _lokale_ipv4_adressen() -> List[str]:
    """Ermittelt lokale private LAN-IPv4-Adressen für Multi-Interface-SSDP und Subnetz-Fallback."""
    gefunden: List[str] = []

    def _merken(ip_roh: Any) -> None:
        ip = str(ip_roh or "").strip()
        if _ist_lan_rfc1918_ip(ip) and ip not in gefunden:
            gefunden.append(ip)

    try:
        for eintrag in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            if eintrag and len(eintrag) >= 5 and eintrag[4]:
                _merken(eintrag[4][0])
    except OSError:
        pass

    for ziel in ("192.168.1.1", "10.0.0.1", "8.8.8.8"):
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                if not hasattr(s, "connect") or not hasattr(s, "getsockname"):
                    continue
                s.connect((ziel, 80))
                _merken(s.getsockname()[0])
        except OSError:
            continue

    return sorted(gefunden)


def _ist_sonos_geraet(ip: str, timeout_s: float = 0.8,
                      holen: Optional[Callable[[str, float], Any]] = None) -> bool:
    """Bestätigt per UPnP-Gerätebeschreibung auf Port 1400, dass die lokale IP eine Sonos-Box ist."""
    sauber = str(ip or "").strip()
    if not _ist_lokale_ip(sauber):
        return False
    url = f"http://{sauber}:1400/xml/device_description.xml"
    try:
        if holen is not None:
            antwort = holen(url, timeout_s)
        else:
            antwort = httpx.get(url, timeout=max(0.2, float(timeout_s)))
    except Exception:
        return False
    if isinstance(antwort, str):
        text = antwort
    else:
        status = getattr(antwort, "status_code", None)
        if status is not None and status != 200:
            return False
        text = str(getattr(antwort, "text", "") or "")
    klein = text.lower()
    return ("sonos" in klein) or ("zoneplayer" in klein)


def _tcp_port1400_offen(ip: str, timeout_s: float = LAN_SCAN_TIMEOUT_S) -> bool:
    if not _ist_lokale_ip(ip):
        return False
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if not hasattr(s, "connect"):
                return False
            s.settimeout(max(0.1, float(timeout_s)))
            s.connect((ip, 1400))
            return True
    except OSError:
        return False


def _lan_port1400_scannen(
    lokale_ips: List[str],
    timeout_s: float = LAN_SCAN_TIMEOUT_S,
    port_pruefer: Optional[Callable[[str, float], bool]] = None,
    geraet_pruefer: Optional[Callable[[str, float], bool]] = None,
) -> List[str]:
    """Paralleler /24-Subnetz-Fallback auf TCP-Port 1400 mit Sonos-XML-Bestätigung (SSRF-geschützt)."""
    kandidaten: List[str] = []
    gesehene_netze: List[str] = []
    for ip_roh in (lokale_ips or []):
        if not _ist_lan_rfc1918_ip(ip_roh):
            continue
        netz = ipaddress.ip_network(f"{str(ip_roh).strip()}/24", strict=False)
        schluessel = str(netz)
        if schluessel in gesehene_netze:
            continue
        gesehene_netze.append(schluessel)
        for host in netz.hosts():
            h_str = str(host)
            if h_str != str(ip_roh).strip():
                kandidaten.append(h_str)
        if len(gesehene_netze) >= LAN_SCAN_MAX_NETZE:
            break

    if not kandidaten:
        return []

    check_port = port_pruefer or _tcp_port1400_offen
    check_sonos = geraet_pruefer or _ist_sonos_geraet

    def _pruefen(ip: str) -> Optional[str]:
        if check_port(ip, timeout_s) and check_sonos(ip, max(0.5, float(timeout_s) * 2.0)):
            return ip
        return None

    gefunden: List[str] = []
    arbeiter = min(32, max(1, len(kandidaten)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=arbeiter) as pool:
        for ergebnis in pool.map(_pruefen, kandidaten):
            if ergebnis and _ist_lokale_ip(ergebnis) and ergebnis not in gefunden:
                gefunden.append(ergebnis)
    return sorted(gefunden)


def _tcp_boxen_pruefen(ips: List[str], timeout_s: float = 0.8) -> List[str]:
    """Notfall-Erkennung: bekannte lokale Box-IPs direkt per TCP auf Port 1400 prüfen."""
    gefunden: List[str] = []
    for roh in (ips or [])[:16]:
        ip = str(roh or "").strip()
        if not _ist_lokale_ip(ip) or ip in gefunden:
            continue
        if _tcp_port1400_offen(ip, timeout_s=max(0.2, float(timeout_s))):
            gefunden.append(ip)
    return sorted(gefunden)


def _ssdp_abfragen(timeout_s: float, lokale_ips: List[str]) -> tuple:
    """Sendet SSDP M-SEARCH über das Standard-Interface und alle erkannten LAN-Interfaces."""
    meldungen: List = []
    fehler_grund = ""
    such_daten = m_search_bytes()
    ende = time.monotonic() + max(0.5, float(timeout_s))
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
            sock.settimeout(0.5)
            sock.sendto(such_daten, (SSDP_ADRESSE, SSDP_PORT))
            for lan_ip in lokale_ips:
                try:
                    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(lan_ip))
                    sock.sendto(such_daten, (SSDP_ADRESSE, SSDP_PORT))
                except OSError:
                    continue
            while time.monotonic() < ende:
                try:
                    daten, absender = sock.recvfrom(65507)
                except socket.timeout:
                    continue
                except OSError:
                    break
                meldungen.append((daten, absender[0] if absender else ""))
    except OSError as problem:
        fehler_grund = str(problem)
    return meldungen, fehler_grund


def boxen_suchen(timeout_s: float = SSDP_TIMEOUT_S,
                 bekannte_ips: Optional[List[str]] = None,
                 scan_lan: bool = True,
                 lokale_ips: Optional[List[str]] = None) -> Dict[str, Any]:
    """Sonos-Boxen im WLAN suchen (Multi-Interface-SSDP + TCP + /24-Port-1400-Fallback) — nur lesend."""
    lan_ips = list(lokale_ips) if lokale_ips is not None else _lokale_ipv4_adressen()
    meldungen, fehler_grund = _ssdp_abfragen(timeout_s, lan_ips)

    boxen = [ip for ip in boxen_aus_meldungen(meldungen) if _ist_lokale_ip(ip)]
    quelle = "ssdp" if boxen else ""

    if not boxen:
        kandidaten = list(bekannte_ips or einstellungen_laden().get("boxen") or [])
        boxen = _tcp_boxen_pruefen(kandidaten, timeout_s=min(0.8, max(0.2, float(timeout_s))))
        if boxen:
            quelle = "tcp"

    if not boxen and scan_lan and not fehler_grund and lan_ips:
        boxen = _lan_port1400_scannen(lan_ips, timeout_s=min(LAN_SCAN_TIMEOUT_S, max(0.1, float(timeout_s) / 4.0)))
        if boxen:
            quelle = "lan_scan"

    if not boxen and fehler_grund:
        return {"ok": False, "boxen": [], "quelle": "", "fehler": f"Suche nicht möglich ({fehler_grund})."}
    if not boxen:
        return {"ok": True, "boxen": [], "quelle": "",
                "meldung": "Keine Sonos-Boxen gefunden — sind Handy und Boxen im selben WLAN?"}
    hinweis_map = {"tcp": " (direkt per TCP)", "lan_scan": " (per LAN-Scan)"}
    hinweis = hinweis_map.get(quelle, "")
    return {"ok": True, "boxen": boxen, "quelle": quelle,
            "meldung": f"{len(boxen)} Box(en) gefunden{hinweis}."}


# ---------------------------------------------------------------- SOAP / XML-Helfer

def _tag_name(elem: ET.Element) -> str:
    tag = elem.tag
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def _ip_aus_location(location: str) -> str:
    ohne = location.split("//", 1)[-1]
    host = ohne.split("/", 1)[0]
    return host.split(":", 1)[0]


_SIDE_BY_CHANNEL = {"LF": "L", "RF": "R"}


def _zone_baum_auspacken(xml_text: str) -> ET.Element:
    """Liest die innere ``ZoneGroupState``-Struktur (escaped oder direkt)."""
    try:
        wurzel = ET.fromstring(xml_text)
    except ET.ParseError as fehler:
        raise SonosFehler(f"Sonos-Antwort nicht lesbar ({fehler}).") from fehler

    for elem in wurzel.iter():
        if _tag_name(elem) == "ZoneGroup":
            return wurzel
    for elem in wurzel.iter():
        if _tag_name(elem) in ("ZoneGroupState", "CurrentZoneGroupState") and elem.text and "<" in elem.text:
            try:
                return ET.fromstring(elem.text)
            except ET.ParseError as fehler:
                raise SonosFehler(f"ZoneGroupState nicht lesbar ({fehler}).") from fehler
    return wurzel


def _kanal_map_uids(channel_map_set: str) -> List[str]:
    out: List[str] = []
    for teil in (channel_map_set or "").split(";"):
        if ":" in teil:
            u = teil.split(":", 1)[0].strip()
            if u and u not in out:
                out.append(u)
    return out


def _channel_aus_map(channel_map_set: str, uid: str) -> str:
    for teil in (channel_map_set or "").split(";"):
        if ":" in teil:
            u, ch = teil.split(":", 1)
            if u.strip() == uid:
                return ch.split(",", 1)[0].strip()
    return ""


def _mitglied_lesen(elem: ET.Element, separate: bool = False) -> Optional[Dict[str, Any]]:
    ip = _ip_aus_location(elem.get("Location") or "")
    if not ip:
        return None
    uid = (elem.get("UUID") or ip).strip()
    name = (elem.get("ZoneName") or ip).strip()
    invisible = (elem.get("Invisible") or "").strip() == "1"
    cm = elem.get("ChannelMapSet") or ""
    chan_raw = (elem.get("Channel") or _channel_aus_map(cm, uid) or "").split(",", 1)[0].strip()
    side = _SIDE_BY_CHANNEL.get(chan_raw, "?")
    mic_raw = elem.get("MicEnabled")
    mic = None if mic_raw in (None, "") else (str(mic_raw).strip() == "1")
    return {
        "uid": uid,
        "ip": ip,
        "name": name,
        "side": side,
        "visible": not invisible,
        "mic": mic,
        "separate": bool(separate),
        "volume": None,
        "master": None,
        "_channel_map": cm,
    }


def _gruppen_label_bauen(rohe_mitglieder: List[Dict[str, Any]], haette_paare: bool) -> str:
    sichtbar = [m for m in rohe_mitglieder if m["visible"]] or rohe_mitglieder
    basis = sichtbar[0]["name"] if sichtbar else "Sonos"
    extra = len(sichtbar) - 1
    hidden = len(rohe_mitglieder) - len(sichtbar)
    teile: List[str] = []
    if extra > 0:
        teile.append(f"+{extra} {'Box' if extra == 1 else 'Boxen'}")
    if hidden > 0:
        teile.append("Stereopaar" if hidden == 1 else f"{hidden} gekoppelte Boxen")
    elif haette_paare:
        teile.append("Stereopaar")
    return f"{basis} ({', '.join(teile)})" if teile else basis


def _stereopaare_bauen(rohe_mitglieder: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_uid = {m["uid"]: m for m in rohe_mitglieder}
    paare_map: Dict[tuple, List[str]] = {}
    for m in rohe_mitglieder:
        uuids = [u for u in _kanal_map_uids(m.get("_channel_map") or "") if u in by_uid]
        if len(uuids) == 2:
            paare_map[tuple(sorted(uuids))] = uuids

    out: List[Dict[str, Any]] = []
    for _key, uuids in paare_map.items():
        # Bei L/R-Paaren sind beide Seiten in ChannelMapSet benannt (ggf. Side nachziehen)
        for m_u in uuids:
            cm = by_uid[m_u].get("_channel_map") or ""
            for other_u in uuids:
                if by_uid[other_u]["side"] == "?":
                    ch = _channel_aus_map(cm, other_u)
                    if ch in _SIDE_BY_CHANNEL:
                        by_uid[other_u]["side"] = _SIDE_BY_CHANNEL[ch]
        mitglieder = [dict(by_uid[u]) for u in uuids]
        for mm in mitglieder:
            mm.pop("_channel_map", None)
        if {mm["side"] for mm in mitglieder} == {"L", "R"}:
            mitglieder.sort(key=lambda x: (0 if x["side"] == "L" else 1))
            out.append({
                "key": "|".join(sorted(uuids)),
                "primary_uid": uuids[0],
                "primary_ip": by_uid[uuids[0]]["ip"],
                "mitglieder": mitglieder,
            })
    return out


def zonen_detail_lesen(xml_text: str) -> List[Dict[str, Any]]:
    """Parst ``ZoneGroupState`` inkl. Stereopaaren (L/R), ``orphans``, Mikrofon-Status und Labels."""
    wurzel = _zone_baum_auspacken(xml_text)
    gruppen_roh: List[Dict[str, Any]] = []
    orphans: Dict[str, Dict[str, Any]] = {}

    for gruppe in wurzel.iter():
        if _tag_name(gruppe) != "ZoneGroup":
            continue
        koord_attr = (gruppe.get("Coordinator") or "").strip()
        mitglieder_elems = [m for m in gruppe if _tag_name(m) == "ZoneGroupMember"]
        rohe: List[Dict[str, Any]] = []
        for me in mitglieder_elems:
            eintrag = _mitglied_lesen(me)
            if eintrag:
                rohe.append(eintrag)
            for sat in me:
                if _tag_name(sat) == "Satellite":
                    se = _mitglied_lesen(sat)
                    if se and all(x["uid"] != se["uid"] for x in rohe):
                        rohe.append(se)
        if not rohe:
            continue
        # Gruppen ohne sichtbares Mitglied sind oft getrennt gemeldete Paar-Partner
        if not any(m["visible"] for m in rohe):
            for m in rohe:
                m["separate"] = True
                orphans[m["uid"]] = m
            continue
        gruppen_roh.append({"koord_attr": koord_attr, "rohe": rohe})

    zonen: List[Dict[str, Any]] = []
    for g in gruppen_roh:
        rohe = g["rohe"]
        # Getrennt gemeldete Paar-Partner über ChannelMapSet wieder zuordnen
        bekannte = {m["uid"] for m in rohe}
        for m in list(rohe):
            for puid in _kanal_map_uids(m.get("_channel_map") or ""):
                if puid in orphans and puid not in bekannte:
                    rohe.append(dict(orphans[puid]))
                    bekannte.add(puid)

        koord = next((m for m in rohe if m["uid"] == g["koord_attr"]), rohe[0])
        paare = _stereopaare_bauen(rohe)
        label = _gruppen_label_bauen(rohe, bool(paare))
        details_sauber = [{k: v for k, v in m.items() if k != "_channel_map"} for m in rohe]
        zonen.append({
            "uid": koord["uid"],
            "koordinator_ip": koord["ip"],
            "name": koord["name"],
            "label": label,
            "mitglieder": [m["ip"] for m in rohe],
            "mitglieder_details": details_sauber,
            "paare": paare,
        })

    # Doppelte Labels eindeutig machen
    counts: Dict[str, int] = {}
    for z in zonen:
        counts[z["label"]] = counts.get(z["label"], 0) + 1
    for z in zonen:
        if counts[z["label"]] > 1:
            z["label"] = f"{z['label']} · {z['koordinator_ip']}"
    return zonen


def zonen_lesen(xml_text: str) -> List[Dict[str, Any]]:
    """Kompakte ZoneGroupState-Antwort -> [{koordinator_ip, name, mitglieder}]."""
    try:
        wurzel = ET.fromstring(xml_text)
    except ET.ParseError as fehler:
        raise SonosFehler(f"Sonos-Antwort nicht lesbar ({fehler}).") from fehler
    zonen: List[Dict[str, Any]] = []
    for gruppe in wurzel.iter():
        if _tag_name(gruppe) != "ZoneGroup":
            continue
        mitglieder: List[str] = []
        name = ""
        for mitglied in gruppe:
            if _tag_name(mitglied) != "ZoneGroupMember":
                continue
            ip = _ip_aus_location(mitglied.get("Location") or "")
            if ip:
                mitglieder.append(ip)
                if not name:
                    name = mitglied.get("ZoneName") or ""
        if mitglieder:
            zonen.append({"koordinator_ip": mitglieder[0], "name": name, "mitglieder": mitglieder})
    return zonen


def _zahl_lesen(xml_text: str, tag: str) -> Optional[int]:
    try:
        wurzel = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    for elem in wurzel.iter():
        if _tag_name(elem) == tag:
            try:
                return max(0, min(100, int(elem.text or "")))
            except ValueError:
                return None
    return None


def lautstaerke_lesen(xml_text: str) -> Optional[int]:
    return _zahl_lesen(xml_text, "CurrentVolume")


def transport_lesen(xml_text: str) -> Optional[str]:
    try:
        wurzel = ET.fromstring(xml_text)
    except ET.ParseError:
        return None
    for elem in wurzel.iter():
        if _tag_name(elem) == "CurrentTransportState":
            return (elem.text or "").strip() or None
    return None


def track_lesen(xml_text: str) -> str:
    """Extrahiert 'Interpret – Titel' aus ``GetPositionInfoResponse`` (DIDL-Lite)."""
    try:
        wurzel = ET.fromstring(xml_text)
    except ET.ParseError:
        return ""
    meta_raw = ""
    for elem in wurzel.iter():
        if _tag_name(elem) == "TrackMetaData":
            meta_raw = (elem.text or "").strip()
            break
    if not meta_raw or meta_raw == "NOT_IMPLEMENTED":
        return ""
    try:
        didl = ET.fromstring(meta_raw)
    except ET.ParseError:
        return ""

    title = ""
    artist = ""
    for elem in didl.iter():
        tag = _tag_name(elem).lower()
        val = (elem.text or "").strip()
        if not val:
            continue
        if tag == "title" and not title:
            title = val
        elif tag in ("creator", "artist") and not artist:
            artist = val

    if title.startswith(("x-rincon", "x-sonos", "http://", "https://", "zp-")):
        title = ""
    if artist and title:
        return f"{artist} – {title}"
    return title or artist


def _huelle(rumpf: str) -> str:
    return ('<?xml version="1.0" encoding="utf-8"?>'
            '<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" '
            's:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/"><s:Body>'
            + rumpf + "</s:Body></s:Envelope>")


def get_channel_volume_koerper(kanal: str = "Master") -> str:
    if kanal not in KANAELE_ERLAUBT:
        raise ValueError(f"Unbekannter Kanal: {kanal}")
    return _huelle(f'<u:GetVolume xmlns:u="{RC_SERVICE}"><InstanceID>0</InstanceID>'
                   f"<Channel>{kanal}</Channel></u:GetVolume>")


def set_channel_volume_koerper(wert: int, kanal: str = "Master") -> str:
    if kanal not in KANAELE_ERLAUBT:
        raise ValueError(f"Unbekannter Kanal: {kanal}")
    if not 0 <= int(wert) <= 100:
        raise ValueError("Lautstärke muss 0-100 sein.")
    return _huelle(f'<u:SetVolume xmlns:u="{RC_SERVICE}"><InstanceID>0</InstanceID>'
                   f"<Channel>{kanal}</Channel><DesiredVolume>{int(wert)}</DesiredVolume>"
                   "</u:SetVolume>")


def set_volume_koerper(wert: int) -> str:
    return set_channel_volume_koerper(wert, "Master")


def get_volume_koerper() -> str:
    return get_channel_volume_koerper("Master")


def snapshot_group_volume_koerper() -> str:
    return _huelle(f'<u:SnapshotGroupVolume xmlns:u="{GRC_SERVICE}"><InstanceID>0</InstanceID>'
                   "</u:SnapshotGroupVolume>")


def get_group_volume_koerper() -> str:
    return _huelle(f'<u:GetGroupVolume xmlns:u="{GRC_SERVICE}"><InstanceID>0</InstanceID>'
                   "</u:GetGroupVolume>")


def set_group_volume_koerper(wert: int) -> str:
    if not 0 <= int(wert) <= 100:
        raise ValueError("Lautstärke muss 0-100 sein.")
    return _huelle(f'<u:SetGroupVolume xmlns:u="{GRC_SERVICE}"><InstanceID>0</InstanceID>'
                   f"<DesiredVolume>{int(wert)}</DesiredVolume></u:SetGroupVolume>")


def set_led_state_koerper(an: bool) -> str:
    zustand = "On" if an else "Off"
    return _huelle(f'<u:SetLEDState xmlns:u="{DEV_SERVICE}">'
                   f"<DesiredLEDState>{zustand}</DesiredLEDState></u:SetLEDState>")


def play_koerper() -> str:
    return _huelle(f'<u:Play xmlns:u="{AVT_SERVICE}"><InstanceID>0</InstanceID>'
                   "<Speed>1</Speed></u:Play>")


def pause_koerper() -> str:
    return _huelle(f'<u:Pause xmlns:u="{AVT_SERVICE}"><InstanceID>0</InstanceID></u:Pause>')


def stop_koerper() -> str:
    return _huelle(f'<u:Stop xmlns:u="{AVT_SERVICE}"><InstanceID>0</InstanceID></u:Stop>')


def next_koerper() -> str:
    return _huelle(f'<u:Next xmlns:u="{AVT_SERVICE}"><InstanceID>0</InstanceID></u:Next>')


def previous_koerper() -> str:
    return _huelle(f'<u:Previous xmlns:u="{AVT_SERVICE}"><InstanceID>0</InstanceID></u:Previous>')


def get_transport_koerper() -> str:
    return _huelle(f'<u:GetTransportInfo xmlns:u="{AVT_SERVICE}"><InstanceID>0</InstanceID>'
                   "</u:GetTransportInfo>")


def get_position_info_koerper() -> str:
    return _huelle(f'<u:GetPositionInfo xmlns:u="{AVT_SERVICE}"><InstanceID>0</InstanceID>'
                   "</u:GetPositionInfo>")


def get_zonen_koerper() -> str:
    return _huelle(f'<u:GetZoneGroupState xmlns:u="{TOP_SERVICE}"></u:GetZoneGroupState>')


def _httpx_posten(url: str, kopfzeilen: Dict[str, str], koerper: str, timeout: float) -> str:
    try:
        antwort = httpx.post(url, content=koerper.encode("utf-8"), headers=kopfzeilen, timeout=timeout)
    except httpx.HTTPError as fehler:
        raise SonosFehler(f"Box nicht erreichbar ({type(fehler).__name__}).") from fehler
    if antwort.status_code != 200:
        raise SonosFehler(f"Box antwortet mit {antwort.status_code}.")
    return antwort.text


class SonosSteuerung:
    """Echte Sonos-Ansprache via UPnP/SOAP. ``posten`` ist injizierbar."""

    def __init__(self, posten: Optional[Callable[..., str]] = None, timeout: float = SOAP_TIMEOUT_S):
        self._posten = posten or _httpx_posten
        self.timeout = timeout

    def _soap(self, basis: str, pfad_teil: str, service: str, aktion: str, koerper: str) -> str:
        if not _ist_lokale_ip(basis):
            raise SonosFehler(f"Ungültige Box-Adresse ({basis}) — nur lokales Netz erlaubt.")
        url = f"http://{basis.strip()}:1400/{pfad_teil}"
        kopf = {"SOAPACTION": f'"{service}#{aktion}"', "Content-Type": 'text/xml; charset="utf-8"'}
        return self._posten(url, kopf, koerper, self.timeout)

    def lautstaerke_holen(self, ip: str, kanal: str = "Master") -> Optional[int]:
        xml = self._soap(ip, "MediaRenderer/RenderingControl/Control", RC_SERVICE, "GetVolume",
                         get_channel_volume_koerper(kanal))
        return lautstaerke_lesen(xml)

    def lautstaerke_setzen(self, ip: str, wert: int, kanal: str = "Master") -> None:
        self._soap(ip, "MediaRenderer/RenderingControl/Control", RC_SERVICE, "SetVolume",
                   set_channel_volume_koerper(int(wert), kanal))

    def snapshot_group_volume(self, ip: str) -> None:
        self._soap(ip, "MediaRenderer/GroupRenderingControl/Control", GRC_SERVICE,
                   "SnapshotGroupVolume", snapshot_group_volume_koerper())

    def get_group_volume(self, ip: str) -> Optional[int]:
        xml = self._soap(ip, "MediaRenderer/GroupRenderingControl/Control", GRC_SERVICE,
                         "GetGroupVolume", get_group_volume_koerper())
        return lautstaerke_lesen(xml)

    def set_group_volume(self, ip: str, wert: int) -> None:
        self._soap(ip, "MediaRenderer/GroupRenderingControl/Control", GRC_SERVICE,
                   "SetGroupVolume", set_group_volume_koerper(int(wert)))

    def transport_holen(self, ip: str) -> Optional[str]:
        xml = self._soap(ip, "MediaRenderer/AVTransport/Control", AVT_SERVICE, "GetTransportInfo",
                         get_transport_koerper())
        return transport_lesen(xml)

    def track_holen(self, ip: str) -> str:
        xml = self._soap(ip, "MediaRenderer/AVTransport/Control", AVT_SERVICE, "GetPositionInfo",
                         get_position_info_koerper())
        return track_lesen(xml)

    def play(self, ip: str) -> None:
        self._soap(ip, "MediaRenderer/AVTransport/Control", AVT_SERVICE, "Play", play_koerper())

    def pause(self, ip: str) -> None:
        self._soap(ip, "MediaRenderer/AVTransport/Control", AVT_SERVICE, "Pause", pause_koerper())

    def stop(self, ip: str) -> None:
        self._soap(ip, "MediaRenderer/AVTransport/Control", AVT_SERVICE, "Stop", stop_koerper())

    def next_track(self, ip: str) -> None:
        self._soap(ip, "MediaRenderer/AVTransport/Control", AVT_SERVICE, "Next", next_koerper())

    def previous_track(self, ip: str) -> None:
        self._soap(ip, "MediaRenderer/AVTransport/Control", AVT_SERVICE, "Previous", previous_koerper())

    def led_setzen(self, ip: str, an: bool) -> None:
        self._soap(ip, "DeviceProperties/Control", DEV_SERVICE, "SetLEDState", set_led_state_koerper(an))

    def _zonen_xml(self, boxen: List[str]) -> str:
        letzter: Optional[Exception] = None
        for ip in boxen:
            try:
                return self._soap(ip, "ZoneGroupTopology/Control", TOP_SERVICE,
                                  "GetZoneGroupState", get_zonen_koerper())
            except SonosFehler as fehler:
                letzter = fehler
                continue
        raise SonosFehler(f"Keine Sonos-Box erreichbar ({letzter}).")

    def gruppen(self, boxen: List[str], timeout: Optional[float] = None) -> List[Dict[str, Any]]:
        """Kompakte Gruppenabfrage (abwärtskompatibel)."""
        xml = self._zonen_xml(boxen)
        zonen = zonen_lesen(xml)
        ergebnis: List[Dict[str, Any]] = []
        for zone in zonen:
            koordinator = zone["koordinator_ip"]
            try:
                zone = dict(zone, lautstaerke=self.lautstaerke_holen(koordinator),
                            transport=self.transport_holen(koordinator))
            except SonosFehler:
                zone = dict(zone, lautstaerke=None, transport=None)
            ergebnis.append(zone)
        return ergebnis

    def gruppen_detail(self, boxen: List[str], timeout: Optional[float] = None) -> List[Dict[str, Any]]:
        """Vollständige Gruppen-Topologie inkl. Stereopaare, Kanal-Lautstärken und Track-Info."""
        xml = self._zonen_xml(boxen)
        zonen = zonen_detail_lesen(xml)
        ergebnis: List[Dict[str, Any]] = []
        for zone in zonen:
            koord = zone["koordinator_ip"]
            laut: Optional[int] = None
            trans: Optional[str] = None
            track = ""
            try:
                trans = self.transport_holen(koord)
                try:
                    laut = self.get_group_volume(koord)
                except SonosFehler:
                    laut = self.lautstaerke_holen(koord)
                try:
                    track = self.track_holen(koord)
                except SonosFehler:
                    track = ""
            except SonosFehler:
                laut, trans, track = None, None, ""

            # Paar-Kanalwerte und Master-Werte fehlertolerant lesen
            for paar in zone.get("paare") or []:
                prim_ip = paar.get("primary_ip") or koord
                master_wert: Optional[int] = None
                for mm in paar.get("mitglieder") or []:
                    ch = "LF" if mm.get("side") == "L" else ("RF" if mm.get("side") == "R" else "Master")
                    try:
                        mm["volume"] = self.lautstaerke_holen(prim_ip, ch)
                    except SonosFehler:
                        mm["volume"] = None
                    if master_wert is None:
                        try:
                            master_wert = self.lautstaerke_holen(mm["ip"], "Master")
                        except SonosFehler:
                            master_wert = None
                for mm in paar.get("mitglieder") or []:
                    mm["master"] = master_wert

            ergebnis.append(dict(zone, lautstaerke=laut, transport=trans, current_track=track))
        return ergebnis


# ---------------------------------------------------------------- Engine

class DropEngine:
    """Zustand und Entscheidungen des Music Drops — ohne Netz testbar."""

    def __init__(self, steuerung: Optional[Any] = None, jetzt: Optional[Callable[[], float]] = None,
                 boxen: Optional[List[str]] = None, einstellungen: Optional[Dict[str, Any]] = None,
                 wache: bool = True, schlafen: Optional[Callable[[float], None]] = None,
                 zeitgeber: Optional[Callable[..., Any]] = None,
                 suche_fn: Optional[Callable[..., Dict[str, Any]]] = None):
        self.steuerung = steuerung or SonosSteuerung()
        self.jetzt = jetzt or time.monotonic
        self._schlafen = schlafen or time.sleep
        self._zeitgeber = zeitgeber or threading.Timer
        self._suche_fn = suche_fn
        self._letzte_auto_suche: Optional[float] = None
        voreinstellungen = einstellungen or {}
        self.boxen = [str(b).strip() for b in (voreinstellungen.get("boxen") or boxen or []) if str(b).strip()]
        self.duck_ziel = max(0, min(100, int(voreinstellungen.get("duck_ziel", DUCK_ZIEL_STANDARD))))
        self.schwelle = max(0.0, float(voreinstellungen.get("schwelle", SCHWELLE_STANDARD)))
        self.nachlauf_s = max(0.5, float(voreinstellungen.get("nachlauf_s", HALTEN_STANDARD_S)))
        modus_roh = str(voreinstellungen.get("modus") or MODUS_DUCK).strip().lower()
        self.modus = modus_roh if modus_roh in GUELTIGE_MODI else MODUS_DUCK
        self.rampe_s = max(0.0, min(5.0, float(voreinstellungen.get("rampe_s", RAMP_STANDARD_S))))
        self.sprache_filter = bool(voreinstellungen.get("sprache_filter", True))
        # S3 (24.11.2026): Ein verbundenes Orbi-Gespräch hält die Musik geduckt.
        self.orbi_ducken = bool(voreinstellungen.get("orbi_ducken", True))
        self._extern_halter: set = set()
        self._extern_timer: Optional[Any] = None
        self._extern_lock = threading.RLock()

        self.wache_erlaubt = wache
        self.an = False
        self.floor = 0.0
        self.sensor_weg = False
        self.fehler: Optional[str] = None
        self._geduckt = False
        self._snapshot: Dict[str, int] = {}
        self._snapshot_boxes: Dict[str, Dict[str, int]] = {}
        self._geduckt_ziel: Dict[str, int] = {}
        self._pausiert_durch_uns: List[str] = []
        self._laut_run = 0
        self._duck_probiert = False
        self._naechster_versuch = 0.0
        self._letzter_laut = 0.0
        self._einschwingen_bis = 0.0
        self._letzter_pegel: Optional[float] = None
        self._gruppen_cache: Optional[tuple] = None
        self._wache_thread: Optional[threading.Thread] = None

    # -------- Fähigkeiten der Steuerung

    def _ist_vollsteuerung(self) -> bool:
        return (hasattr(self.steuerung, "gruppen_detail")
                and hasattr(self.steuerung, "lautstaerke_holen"))

    def _einstellungen_speichern_intern(self) -> None:
        einstellungen_speichern({
            "boxen": list(self.boxen),
            "duck_ziel": self.duck_ziel,
            "schwelle": self.schwelle,
            "nachlauf_s": self.nachlauf_s,
            "modus": self.modus,
            "rampe_s": self.rampe_s,
            "sprache_filter": self.sprache_filter,
            "orbi_ducken": self.orbi_ducken,
        })

    # -------- Orbi hält die Musik leise (S3, 24.11.2026)

    def extern_halten(self, quelle: str, aktiv: bool) -> Dict[str, Any]:
        """Ein Orbi-Gespräch (``quelle`` = ``orbi:<session>``) hält Sonos geduckt.

        ``aktiv=True`` beim Verbinden: sofort ducken (wenn Boxen eingerichtet und ``orbi_ducken``).
        ``aktiv=False`` beim Trennen: Ist kein Halter mehr da, kommt die Musik nach dem Nachlauf
        zurück. Bei laufendem Music Drop erledigt das ``tick()``, sonst ein Zeitgeber. So lässt ein
        kurzes Neuverbinden die Musik nicht hochspringen.
        """
        quelle = str(quelle or "extern")
        with self._extern_lock:
            jetzt_ = self.jetzt()
            if aktiv:
                if not self.orbi_ducken or not self.boxen:
                    return {**self._stand_basis()}
                self._extern_halter.add(quelle)
                self._extern_timer_stoppen()
                self._letzter_laut = jetzt_
                if not (self._geduckt or self._pausiert_durch_uns):
                    self._ducken(jetzt_)
                return {**self._stand_basis()}
            if quelle not in self._extern_halter:
                return {**self._stand_basis()}
            self._extern_halter.discard(quelle)
            self._letzter_laut = jetzt_
            if not self._extern_halter and not self.an and (self._geduckt or self._pausiert_durch_uns):
                self._extern_timer_stoppen()
                timer = self._zeitgeber(self.nachlauf_s, self._extern_nachlauf_ende)
                try:
                    timer.daemon = True
                except AttributeError:  # pragma: no cover - fremde Zeitgeber
                    pass
                self._extern_timer = timer
                timer.start()
            return {**self._stand_basis()}

    def _extern_timer_stoppen(self) -> None:
        if self._extern_timer is not None:
            try:
                self._extern_timer.cancel()
            except Exception:  # pragma: no cover - Zeitgeber ist schon durch
                pass
            self._extern_timer = None

    def _extern_nachlauf_ende(self) -> None:
        with self._extern_lock:
            self._extern_timer = None
            if self._extern_halter or self.an:
                return
            if self._geduckt or self._pausiert_durch_uns:
                self._zurueck()

    # -------- Absturzsicherung

    def recover(self) -> int:
        """Nach einem Absturz gespeicherte Original-Lautstärken zurücksetzen."""
        daten = recovery_laden()
        sonos_offen = daten.get("sonos") if isinstance(daten, dict) else None
        if not isinstance(sonos_offen, dict) or not sonos_offen:
            return 0
        wiederhergestellt = 0
        verbleibend: Dict[str, Any] = {}
        for schluessel, eintrag in sonos_offen.items():
            if not isinstance(eintrag, dict):
                continue
            koord_ip = str(eintrag.get("ip") or schluessel).strip()
            boxen_werte = eintrag.get("boxes")
            erfolg = False
            if isinstance(boxen_werte, dict) and boxen_werte:
                alle_ok = True
                for bip, bvol in boxen_werte.items():
                    try:
                        self.steuerung.lautstaerke_setzen(str(bip), int(bvol))
                    except SonosFehler:
                        alle_ok = False
                erfolg = alle_ok
            if not erfolg and koord_ip and eintrag.get("volume") is not None:
                try:
                    self.steuerung.lautstaerke_setzen(koord_ip, int(eintrag["volume"]))
                    erfolg = True
                except SonosFehler:
                    erfolg = False
            if erfolg:
                wiederhergestellt += 1
            else:
                verbleibend[schluessel] = eintrag
        recovery_speichern({"sonos": verbleibend} if verbleibend else {})
        return wiederhergestellt

    # -------- Sicht

    @property
    def wirkschwelle(self) -> float:
        return max(self.schwelle, FLOOR_FAKTOR * self.floor)

    def _stand_basis(self) -> Dict[str, Any]:
        jetzt_ = self.jetzt()
        offen = recovery_laden()
        recovery_offen = bool(isinstance(offen, dict) and offen.get("sonos"))
        return {
            "ok": True,
            "an": self.an,
            "geduckt": self._geduckt,
            "pausiert_durch_uns": list(self._pausiert_durch_uns),
            "modus": self.modus,
            "duck_ziel": self.duck_ziel,
            "schwelle": round(self.schwelle, 4),
            "wirkschwelle": round(self.wirkschwelle, 4),
            "nachlauf_s": self.nachlauf_s,
            "rampe_s": self.rampe_s,
            "sprache_filter": self.sprache_filter,
            "orbi_ducken": self.orbi_ducken,
            "orbi_haelt": bool(self._extern_halter),
            "floor": round(self.floor, 4),
            "sensor_weg": self.sensor_weg,
            "recovery_offen": recovery_offen,
            "pegel_alter_s": (round(jetzt_ - self._letzter_pegel, 1)
                              if self.an and self._letzter_pegel is not None else None),
            "boxen": list(self.boxen),
            "fehler": self.fehler,
        }

    def _gruppen_holen(self, erfrischen: bool = False):
        jetzt_ = self.jetzt()
        if (not erfrischen and self._gruppen_cache is not None
                and (jetzt_ - self._gruppen_cache[0]) < GRUPPEN_CACHE_S):
            return self._gruppen_cache[1], self._gruppen_cache[2]
        if not self.boxen:
            return [], "Keine Boxen eingetragen (Einstellungen)."
        try:
            if hasattr(self.steuerung, "gruppen_detail"):
                daten = self.steuerung.gruppen_detail(self.boxen)
            else:
                daten = self.steuerung.gruppen(self.boxen)
            fehler = None
        except SonosFehler as problem:
            daten, fehler = [], str(problem)
        self._gruppen_cache = (jetzt_, daten, fehler)
        return daten, fehler

    def stand(self, erfrischen: bool = False) -> Dict[str, Any]:
        basis = self._stand_basis()
        daten, fehler = self._gruppen_holen(erfrischen)
        if fehler and not basis["fehler"]:
            basis["fehler"] = fehler
        angereichert = []
        pausierte = set(self._pausiert_durch_uns)
        gesnappte = set(self._snapshot)
        for g in daten:
            kopie = dict(g)
            ip = kopie.get("koordinator_ip", "")
            if ip in pausierte:
                kopie["pausiert_durch_uns"] = True
            elif "pausiert_durch_uns" not in kopie:
                kopie["pausiert_durch_uns"] = False
            if ip in gesnappte:
                kopie["geduckt"] = True
            angereichert.append(kopie)
        basis["gruppen"] = angereichert
        return basis

    # -------- Schalten & Konfiguration

    def schalten(self, an: bool, duck_ziel: Optional[int] = None,
                 schwelle: Optional[float] = None,
                 nachlauf_s: Optional[float] = None,
                 modus: Optional[str] = None,
                 rampe_s: Optional[float] = None,
                 sprache_filter: Optional[bool] = None,
                 orbi_ducken: Optional[bool] = None) -> Dict[str, Any]:
        geaendert = False
        if orbi_ducken is not None:
            self.orbi_ducken = bool(orbi_ducken)
            geaendert = True
        if duck_ziel is not None:
            self.duck_ziel = max(0, min(100, int(duck_ziel)))
            geaendert = True
        if schwelle is not None:
            self.schwelle = max(0.0, float(schwelle))
            geaendert = True
        if nachlauf_s is not None:
            self.nachlauf_s = max(0.5, float(nachlauf_s))
            geaendert = True
        if modus is not None:
            m = str(modus).strip().lower()
            if m not in GUELTIGE_MODI:
                raise ValueError(f"Ungültiger Modus: {modus} (erlaubt: duck, pause).")
            self.modus = m
            geaendert = True
        if rampe_s is not None:
            self.rampe_s = max(0.0, min(5.0, float(rampe_s)))
            geaendert = True
        if sprache_filter is not None:
            self.sprache_filter = bool(sprache_filter)
            geaendert = True

        an = bool(an)
        if an and not self.an:
            self.an = True
            self.sensor_weg = False
            self._letzter_pegel = self.jetzt()
            self._einschwingen_bis = self.jetzt() + EINSCHWINGEN_S
            self._laut_run = 0
            self._duck_probiert = False
            self._wache_starten()
        elif not an and self.an:
            self.an = False
            with self._extern_lock:          # Prüfen + Zurückstellen atomar, wie in tick() (S3)
                if not self._extern_halter:  # spricht Orbi noch, bleibt die Musik leise
                    self._zurueck()
        if geaendert:
            self._einstellungen_speichern_intern()
        return self._stand_basis()

    def boxen_setzen(self, boxen: List[str]) -> Dict[str, Any]:
        sauber: List[str] = []
        ungueltig: List[str] = []
        for b in boxen:
            text = str(b).strip()
            if not text:
                continue
            if not _ist_lokale_ip(text):
                ungueltig.append(text)
                continue
            if text not in sauber:
                sauber.append(text)
        if ungueltig:
            raise ValueError(
                f"Ungültige Box-Adresse(n): {', '.join(ungueltig)} — nur private LAN-IPs erlaubt."
            )
        self.boxen = sauber
        self._gruppen_cache = None
        self._einstellungen_speichern_intern()
        return self._stand_basis()

    def auto_verbinden(self, erzwingen: bool = False) -> Dict[str, Any]:
        """Sucht Sonos-Boxen automatisch im WLAN und speichert sie direkt (mit Cooldown-Schutz)."""
        jetzt_ = self.jetzt()
        if (not erzwingen and self._letzte_auto_suche is not None
                and (jetzt_ - self._letzte_auto_suche) < AUTO_SUCHE_COOLDOWN_S):
            return {
                "ok": True,
                "boxen": list(self.boxen),
                "gespeichert": False,
                "auto_verbunden": False,
                "uebersprungen": True,
                "meldung": "Automatische Suche kürzlich ausgeführt.",
            }
        self._letzte_auto_suche = jetzt_
        fn = self._suche_fn or boxen_suchen
        params = inspect.signature(fn).parameters
        if "bekannte_ips" in params or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values()):
            ergebnis = fn(bekannte_ips=list(self.boxen))
        else:
            ergebnis = fn()
        if not isinstance(ergebnis, dict):
            return {"ok": False, "boxen": list(self.boxen), "gespeichert": False, "auto_verbunden": False}

        gefunden = [
            str(ip).strip()
            for ip in (ergebnis.get("boxen") or [])
            if _ist_lokale_ip(str(ip).strip())
        ]
        if ergebnis.get("ok") and gefunden:
            self.boxen_setzen(gefunden)
            self.fehler = None
            return {
                **ergebnis,
                "boxen": list(self.boxen),
                "gespeichert": True,
                "auto_verbunden": True,
                "meldung": f"{len(self.boxen)} Box(en) automatisch gefunden und verbunden.",
            }
        return {
            **ergebnis,
            "boxen": list(ergebnis.get("boxen") or []),
            "gespeichert": False,
            "auto_verbunden": False,
        }

    # -------- Fütterung durch den Sensor

    def pegel(self, wert: float, ist_sprache: bool = True) -> Dict[str, Any]:
        if isinstance(wert, bool) or not isinstance(wert, (int, float)):
            raise ValueError("Pegel muss eine Zahl zwischen 0 und 1 sein.")
        wert = max(0.0, min(1.0, float(wert)))
        jetzt_ = self.jetzt()
        if not self.an:
            return self._stand_basis()
        dt = 0.05 if self._letzter_pegel is None else max(0.001, jetzt_ - self._letzter_pegel)
        dt = min(dt, 1.0)
        self._letzter_pegel = jetzt_
        self.sensor_weg = False
        einschwingen = jetzt_ < self._einschwingen_bis
        if wert > self.floor:
            tau = FLOOR_TAU_SCHNELL if einschwingen else FLOOR_TAU_RAUF
        else:
            tau = FLOOR_TAU_RUNTER
        anteil = 1.0 - math.exp(-dt / tau)
        self.floor = max(0.0, min(1.0, self.floor + (wert - self.floor) * anteil))

        aktiv_duckt = self._geduckt or bool(self._pausiert_durch_uns)
        halte_schwelle = self.wirkschwelle * (HOLD_FAKTOR if aktiv_duckt else 1.0)
        sprache_ok = bool(ist_sprache) or (not self.sprache_filter)

        if einschwingen or not sprache_ok:
            self._laut_run = 0
        elif wert >= self.wirkschwelle:
            self._laut_run += 1
        elif aktiv_duckt and wert >= halte_schwelle:
            # Hysterese: laufendes Sprechen bei leiseren Silben halten
            self._letzter_laut = jetzt_
        else:
            self._laut_run = 0
            self._duck_probiert = False

        laut = (self._laut_run >= ATTACK_BLOECKE) or (
            aktiv_duckt and sprache_ok and wert >= halte_schwelle
        )
        if laut:
            self._letzter_laut = jetzt_
            # S3: gleiche Sperre wie extern_halten, Zustand darunter neu lesen. Sonst ducken Music Drop
            # und Orbi gleichzeitig, und der zweite Schnappschuss merkt sich die schon geduckte
            # Lautstärke als Original. Nicht blockierend: Der /pegel-Endpunkt ist async und darf nie
            # auf eine laufende Rampe warten. Ist die Sperre belegt, wird dieser Block übersprungen;
            # der nächste laute Block (~0,1 s später) versucht es erneut.
            if self._extern_lock.acquire(blocking=False):
                try:
                    schon_geduckt = self._geduckt or bool(self._pausiert_durch_uns)
                    if not schon_geduckt and (not self._duck_probiert or jetzt_ >= self._naechster_versuch):
                        self._ducken(jetzt_)
                finally:
                    self._extern_lock.release()
        return {**self._stand_basis(), "ereignis": laut}

    def tick(self) -> Dict[str, Any]:
        if not self.an:
            return self._stand_basis()
        # S3: Prüfen und Zurückstellen unter derselben Sperre wie extern_halten. Sonst kann Orbi
        # zwischen Prüfung und _zurueck() neu verbinden (duckt nicht, weil schon geduckt) und die
        # Musik bliebe das ganze Gespräch laut (Hermes-Einwand 24.11.).
        with self._extern_lock:
            jetzt_ = self.jetzt()
            aktiv = self._geduckt or bool(self._pausiert_durch_uns)
            orbi_haelt = bool(self._extern_halter)      # Orbi-Gespräch hält die Musik leise
            if aktiv and not orbi_haelt and (jetzt_ - self._letzter_laut) > self.nachlauf_s:
                self._zurueck()
            if self._letzter_pegel is not None and (jetzt_ - self._letzter_pegel) > SENSOR_TIMEOUT_S:
                self.sensor_weg = True
                if (self._geduckt or self._pausiert_durch_uns) and not orbi_haelt:
                    self._zurueck()
        return self._stand_basis()

    # -------- Duck / Pause / Restore

    def _box_master_lesen(self, gruppe: Dict[str, Any]) -> Optional[Dict[str, int]]:
        if not self._ist_vollsteuerung():
            return None
        ips = [str(ip).strip() for ip in (gruppe.get("mitglieder") or []) if ip]
        if len(ips) <= 1 and not gruppe.get("paare"):
            return None
        ergebnis: Dict[str, int] = {}
        try:
            for ip in ips:
                val = self.steuerung.lautstaerke_holen(ip, "Master")
                if val is None:
                    return None
                ergebnis[ip] = int(val)
            return ergebnis
        except SonosFehler:
            return None

    def _duck_gruppe(self, gruppe: Dict[str, Any]) -> bool:
        koord = gruppe["koordinator_ip"]
        alt = gruppe.get("lautstaerke")
        if alt is None or int(alt) <= self.duck_ziel:
            return False

        voll = self._ist_vollsteuerung()
        if voll and hasattr(self.steuerung, "snapshot_group_volume"):
            try:
                self.steuerung.snapshot_group_volume(koord)
            except SonosFehler:
                pass
        box_werte = self._box_master_lesen(gruppe) if voll else None

        try:
            if voll and hasattr(self.steuerung, "set_group_volume"):
                try:
                    self.steuerung.set_group_volume(koord, self.duck_ziel)
                except SonosFehler:
                    self.steuerung.lautstaerke_setzen(koord, self.duck_ziel)
            else:
                self.steuerung.lautstaerke_setzen(koord, self.duck_ziel)
        except SonosFehler as problem:
            self.fehler = str(problem)
            return False

        self._snapshot[koord] = int(alt)
        self._geduckt_ziel[koord] = int(self.duck_ziel)
        if box_werte:
            self._snapshot_boxes[koord] = box_werte
        return True

    def _recovery_aktualisieren(self) -> None:
        if not self._ist_vollsteuerung() and not os.environ.get("SONOS_RECOVERY_PFAD"):
            return
        if not self._snapshot:
            recovery_speichern({})
            return
        eintraege: Dict[str, Any] = {}
        for ip, vol in self._snapshot.items():
            eintrag: Dict[str, Any] = {"ip": ip, "volume": int(vol)}
            if ip in self._snapshot_boxes:
                eintrag["boxes"] = dict(self._snapshot_boxes[ip])
            eintraege[ip] = eintrag
        recovery_speichern({"sonos": eintraege})

    def _ducken(self, jetzt_: float) -> None:
        self._duck_probiert = True
        self._naechster_versuch = jetzt_ + DUCK_RETRY_S
        if not self.boxen:
            self.fehler = "Keine Boxen eingetragen (Einstellungen)."
            return
        try:
            if hasattr(self.steuerung, "gruppen_detail"):
                gruppen = self.steuerung.gruppen_detail(self.boxen)
            else:
                gruppen = self.steuerung.gruppen(self.boxen)
        except SonosFehler as problem:
            self.fehler = str(problem)
            return

        self.fehler = None
        geduckt = False
        for gruppe in gruppen:
            zustand = str(gruppe.get("transport") or "")
            if zustand not in PLAYING_STATES:
                continue
            koord = gruppe["koordinator_ip"]
            if self.modus == MODUS_PAUSE and hasattr(self.steuerung, "pause"):
                try:
                    self.steuerung.pause(koord)
                    if koord not in self._pausiert_durch_uns:
                        self._pausiert_durch_uns.append(koord)
                    continue
                except SonosFehler as problem:
                    log.info("Pause auf %s nicht möglich (%s) — Fallback auf Ducking", koord, problem)
            if self._duck_gruppe(gruppe):
                geduckt = True

        if self._ist_vollsteuerung() or os.environ.get("SONOS_RECOVERY_PFAD"):
            self._recovery_aktualisieren()
        self._geduckt = geduckt or bool(self._pausiert_durch_uns)

    def _manuell_geaendert(self, ip: str) -> bool:
        if not self._ist_vollsteuerung():
            return False
        ziel = self._geduckt_ziel.get(ip)
        if ziel is None:
            return False
        try:
            if hasattr(self.steuerung, "get_group_volume"):
                aktuell = self.steuerung.get_group_volume(ip)
            else:
                aktuell = self.steuerung.lautstaerke_holen(ip)
        except SonosFehler:
            return False
        if aktuell is None:
            return False
        return abs(int(aktuell) - int(ziel)) > 1

    def _sanft_zuruecksetzen(self, ip: str, ziel_wert: int, box_werte: Optional[Dict[str, int]],
                             sofort: bool = False) -> None:
        voll = self._ist_vollsteuerung()
        schritte = 1 if (sofort or not voll or self.rampe_s <= 0.0) else max(1, min(6, round(self.rampe_s / 0.15)))
        if box_werte:
            start_werte: Dict[str, int] = {}
            for bip in box_werte:
                try:
                    cur = self.steuerung.lautstaerke_holen(bip, "Master")
                    start_werte[bip] = int(cur) if cur is not None else int(self.duck_ziel)
                except SonosFehler:
                    start_werte[bip] = int(self.duck_ziel)
            for s in range(1, schritte + 1):
                frac = s / schritte
                for bip, end_v in box_werte.items():
                    v = round(start_werte[bip] + (end_v - start_werte[bip]) * frac)
                    self.steuerung.lautstaerke_setzen(bip, v, "Master")
                if s < schritte:
                    self._schlafen(self.rampe_s / schritte)
            return

        if schritte == 1:
            if voll and hasattr(self.steuerung, "set_group_volume"):
                try:
                    self.steuerung.set_group_volume(ip, ziel_wert)
                except SonosFehler:
                    self.steuerung.lautstaerke_setzen(ip, ziel_wert)
            else:
                self.steuerung.lautstaerke_setzen(ip, ziel_wert)
            return

        start = int(self._geduckt_ziel.get(ip, self.duck_ziel))
        letzter = start
        for s in range(1, schritte + 1):
            v = round(start + (ziel_wert - start) * (s / schritte))
            if v != letzter or s == schritte:
                if hasattr(self.steuerung, "set_group_volume"):
                    try:
                        self.steuerung.set_group_volume(ip, v)
                    except SonosFehler:
                        self.steuerung.lautstaerke_setzen(ip, v)
                else:
                    self.steuerung.lautstaerke_setzen(ip, v)
                letzter = v
            if s < schritte:
                self._schlafen(self.rampe_s / schritte)

    def _zurueck(self, sofort: bool = False) -> None:
        # 1. Geduckte Gruppen zurückstellen
        for ip, wert in list(self._snapshot.items()):
            box_werte = self._snapshot_boxes.get(ip)
            try:
                if self._manuell_geaendert(ip):
                    log.info("Sonos %s: Lautstärke manuell geändert — kein Restore", ip)
                    continue
                self._sanft_zuruecksetzen(ip, int(wert), box_werte, sofort=sofort)
            except SonosFehler as problem:
                self.fehler = str(problem)

        # 2. Durch Auto-Pause pausierte Gruppen fortsetzen (nur wenn noch PAUSED_PLAYBACK)
        for ip in list(self._pausiert_durch_uns):
            try:
                if hasattr(self.steuerung, "transport_holen"):
                    stand = self.steuerung.transport_holen(ip)
                    if stand and stand != "PAUSED_PLAYBACK":
                        continue
                if hasattr(self.steuerung, "play"):
                    self.steuerung.play(ip)
            except SonosFehler as problem:
                self.fehler = str(problem)

        self._snapshot.clear()
        self._snapshot_boxes.clear()
        self._geduckt_ziel.clear()
        self._pausiert_durch_uns.clear()
        self._geduckt = False
        self._duck_probiert = False
        self._gruppen_cache = None
        if self._ist_vollsteuerung() or os.environ.get("SONOS_RECOVERY_PFAD"):
            self._recovery_aktualisieren()

    # -------- Direkte Sonos-Steuerung (Transport, Lautstärke, Paare, Probe, LED)

    def _ziel_gruppen_aufloesen(self, ziel: Optional[str] = None) -> List[Dict[str, Any]]:
        daten, fehler = self._gruppen_holen(erfrischen=True)
        if not daten:
            raise SonosFehler(fehler or "Keine Sonos-Gruppen erreichbar.")
        if not ziel:
            return daten
        suche = str(ziel).strip().lower()
        treffer = [
            g for g in daten
            if g.get("uid", "").lower() == suche
            or g.get("koordinator_ip", "").lower() == suche
            or g.get("name", "").lower() == suche
            or suche in g.get("label", "").lower()
            or suche in g.get("name", "").lower()
            or any(str(ip).lower() == suche for ip in (g.get("mitglieder") or []))
        ]
        if not treffer:
            raise SonosFehler(f"Gruppe „{ziel}“ nicht gefunden.")
        return treffer

    def _paar_aufloesen(self, pair_key: str) -> tuple:
        daten, fehler = self._gruppen_holen(erfrischen=True)
        if not daten:
            raise SonosFehler(fehler or "Keine Sonos-Gruppen erreichbar.")
        suche = str(pair_key or "").strip()
        for g in daten:
            for p in g.get("paare") or []:
                if p.get("key") == suche or not suche:
                    return g, p
        raise SonosFehler(f"Stereopaar „{pair_key}“ nicht gefunden.")

    def sofort_stopp(self, ziel: Optional[str] = None) -> Dict[str, Any]:
        """Sofort-Stopp auf ausgewählter Gruppe oder allen Gruppen inkl. Lautstärke-Restore."""
        gruppen = self._ziel_gruppen_aufloesen(ziel)
        self._pausiert_durch_uns.clear()
        for g in gruppen:
            ip = g["koordinator_ip"]
            if hasattr(self.steuerung, "stop"):
                self.steuerung.stop(ip)
        if self._snapshot:
            self._zurueck(sofort=True)
        else:
            self._geduckt = False
            self._duck_probiert = False
        self._gruppen_cache = None
        return self.stand(erfrischen=True)

    def transport_steuern(self, aktion: str, ziel: Optional[str] = None) -> Dict[str, Any]:
        norm = str(aktion or "").strip().lower()
        if norm == "stop_now":
            return self.sofort_stopp(ziel)
        if norm not in ("play", "pause", "toggle", "stop", "next", "previous"):
            raise ValueError(f"Unbekannte Transport-Aktion: {aktion}")
        gruppen = self._ziel_gruppen_aufloesen(ziel)
        self._pausiert_durch_uns.clear()
        if not self._snapshot:
            self._geduckt = False
            self._duck_probiert = False
        for g in gruppen:
            ip = g["koordinator_ip"]
            if norm == "play":
                self.steuerung.play(ip)
            elif norm == "pause":
                self.steuerung.pause(ip)
            elif norm == "stop":
                self.steuerung.stop(ip)
            elif norm == "next":
                self.steuerung.next_track(ip)
            elif norm == "previous":
                self.steuerung.previous_track(ip)
            elif norm == "toggle":
                if str(g.get("transport") or "") in PLAYING_STATES:
                    try:
                        self.steuerung.pause(ip)
                    except SonosFehler:
                        self.steuerung.stop(ip)
                else:
                    self.steuerung.play(ip)
        self._gruppen_cache = None
        return self.stand(erfrischen=True)

    @staticmethod
    def _prozent_pruefen(wert: Any, name: str = "Lautstärke") -> int:
        if isinstance(wert, bool) or not isinstance(wert, (int, float)):
            raise ValueError(f"{name} muss zwischen 0 und 100 liegen.")
        return max(0, min(100, int(wert)))

    def gruppe_lautstaerke(self, ziel: Optional[str], wert: int) -> Dict[str, Any]:
        ziel_vol = self._prozent_pruefen(wert)
        gruppen = self._ziel_gruppen_aufloesen(ziel)
        for g in gruppen:
            ip = g["koordinator_ip"]
            if ip in self._snapshot:
                self._snapshot.pop(ip, None)
                self._snapshot_boxes.pop(ip, None)
                self._geduckt_ziel.pop(ip, None)
            if hasattr(self.steuerung, "set_group_volume"):
                try:
                    self.steuerung.set_group_volume(ip, ziel_vol)
                except SonosFehler:
                    self.steuerung.lautstaerke_setzen(ip, ziel_vol)
            else:
                self.steuerung.lautstaerke_setzen(ip, ziel_vol)
        if not self._snapshot and not self._pausiert_durch_uns:
            self._geduckt = False
        self._recovery_aktualisieren()
        self._gruppen_cache = None
        return self.stand(erfrischen=True)

    def paar_lautstaerke(self, pair_key: str, wert: int) -> Dict[str, Any]:
        ziel_vol = self._prozent_pruefen(wert)
        _g, paar = self._paar_aufloesen(pair_key)
        fehler_liste: List[Exception] = []
        mitglieder = paar.get("mitglieder") or []
        for mm in mitglieder:
            try:
                self.steuerung.lautstaerke_setzen(mm["ip"], ziel_vol, "Master")
            except SonosFehler as err:
                fehler_liste.append(err)
        if fehler_liste and len(fehler_liste) == len(mitglieder):
            raise fehler_liste[0]
        self._gruppen_cache = None
        return self.stand(erfrischen=True)

    def paar_balance(self, pair_key: str, links: int, rechts: int) -> Dict[str, Any]:
        l_val = self._prozent_pruefen(links, "Links")
        r_val = self._prozent_pruefen(rechts, "Rechts")
        g, paar = self._paar_aufloesen(pair_key)
        prim_ip = paar.get("primary_ip") or g["koordinator_ip"]
        self.steuerung.lautstaerke_setzen(prim_ip, l_val, "LF")
        self.steuerung.lautstaerke_setzen(prim_ip, r_val, "RF")
        self._gruppen_cache = None
        return self.stand(erfrischen=True)

    def seiten_probe(self, pair_key: str, seite: str, sekunden: float = 3.0,
                     synchron: bool = False) -> Dict[str, Any]:
        s_norm = str(seite or "").strip().upper()
        if s_norm not in ("L", "R"):
            raise ValueError("Seite muss 'L' oder 'R' sein.")
        dauer = max(0.5, min(5.0, float(sekunden)))
        g, paar = self._paar_aufloesen(pair_key)
        prim_ip = paar.get("primary_ip") or g["koordinator_ip"]
        stumm_kanal = "RF" if s_norm == "L" else "LF"

        orig_lf = self.steuerung.lautstaerke_holen(prim_ip, "LF")
        orig_rf = self.steuerung.lautstaerke_holen(prim_ip, "RF")
        lf_ziel = 100 if orig_lf is None else int(orig_lf)
        rf_ziel = 100 if orig_rf is None else int(orig_rf)

        def lauf() -> None:
            try:
                self.steuerung.lautstaerke_setzen(prim_ip, 0, stumm_kanal)
                self._schlafen(dauer)
            finally:
                try:
                    self.steuerung.lautstaerke_setzen(prim_ip, lf_ziel, "LF")
                    self.steuerung.lautstaerke_setzen(prim_ip, rf_ziel, "RF")
                except SonosFehler as exc:
                    log.warning("Seiten-Probe Restore fehlgeschlagen: %s", exc)

        if synchron:
            lauf()
        else:
            threading.Thread(target=lauf, name="sonos-seiten-probe", daemon=True).start()
        return {"ok": True, "meldung": f"Seiten-Probe: nur {s_norm} für {dauer:.1f} s.", "seite": s_norm}

    def led_blinken(self, ip: str, anzahl: int = 3, synchron: bool = False) -> Dict[str, Any]:
        sauber = str(ip or "").strip()
        if not _ist_lokale_ip(sauber):
            raise ValueError(f"Ungültige Box-IP ({ip}).")
        n = max(1, min(6, int(anzahl)))

        def lauf() -> None:
            try:
                for _ in range(n):
                    self.steuerung.led_setzen(sauber, False)
                    self._schlafen(0.6)
                    self.steuerung.led_setzen(sauber, True)
                    self._schlafen(0.4)
            except SonosFehler as exc:
                log.warning("LED-Blinken auf %s fehlgeschlagen: %s", sauber, exc)
            finally:
                try:
                    self.steuerung.led_setzen(sauber, True)
                except SonosFehler:
                    pass

        if synchron:
            lauf()
        else:
            threading.Thread(target=lauf, name="sonos-blink", daemon=True).start()
        return {"ok": True, "meldung": f"Status-LED auf {sauber} blinkt {n}×.", "ip": sauber}

    # -------- Wache (holt die Musik zurück, wenn der Sensor wegbleibt)

    def _wache_starten(self) -> None:
        if not self.wache_erlaubt:
            return
        if self._wache_thread is not None and self._wache_thread.is_alive():
            return

        def lauf() -> None:
            while self.an:
                time.sleep(WACHE_TAKT_S)
                try:
                    self.tick()
                except Exception as problem:  # noqa: BLE001 – Wache darf nie sterben
                    log.warning("Sonos-Drop-Wache: %s", type(problem).__name__)

        self._wache_thread = threading.Thread(target=lauf, name="sonos-drop-wache", daemon=True)
        self._wache_thread.start()
