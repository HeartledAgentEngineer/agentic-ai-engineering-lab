"""stats.fm API v1 Integration (21.11.2026): Musik-Historie seit 2013 & Live-Status.

Rein lesender Opt-in-Abruf öffentlicher stats.fm-Profildaten über
``https://api.stats.fm/api/v1/users/{benutzer}/...`` via ``httpx``.
Kein persönlicher Benutzername und keine Geheimnisse im Repository: der Name
stammt ausschließlich lokal aus ``STATSFM_USER`` (``.env``) oder
``~/.config/heyagent/statsfm.json``.

Aufbau analog zu ``mail_service.py`` und ``sonos_drop.py``:
- reine Helferfunktionen,
- injizierbarer Transport ``abruf`` für vollständige Offline-Tests,
- wirft **nie** nach außen; Fehler kommen als ``{"ok": False, "fehler": "..."}``.
"""
from __future__ import annotations

import calendar
import json
import logging
import os
import re
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

API_BASIS = "https://api.stats.fm/api/v1"
TIMEOUT_S = 10.0
MIN_JAHR = 2013

CACHE_TTL_AKTUELL_S = 15.0
CACHE_TTL_KURZ_S = 60.0
CACHE_TTL_LANG_S = 600.0

_BENUTZER_MUSTER = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")
_SPOTIFY_ID_MUSTER = re.compile(r"^[A-Za-z0-9]{10,40}$")
_TAG_MUSTER = re.compile(r"^(\d{4})-(\d{2})-(\d{2})(?:[T ].*)?$")
_MONAT_MUSTER = re.compile(r"^(\d{4})-(\d{2})$")
_JAHR_MUSTER = re.compile(r"^(\d{4})$")

AbrufFn = Callable[[str, Optional[Dict[str, Any]]], Dict[str, Any]]

_CACHE: Dict[Tuple[str, str, Tuple[Tuple[str, str], ...]], Tuple[float, Dict[str, Any]]] = {}

_BEREICH_SYNONYME: Dict[str, str] = {
    "weeks": "weeks",
    "wochen": "weeks",
    "4_wochen": "weeks",
    "4w": "weeks",
    "kurz": "weeks",
    "months": "months",
    "monate": "months",
    "6_monate": "months",
    "6m": "months",
    "halbjahr": "months",
    "mittel": "months",
    "lifetime": "lifetime",
    "allzeit": "lifetime",
    "gesamt": "lifetime",
    "immer": "lifetime",
    "alle": "lifetime",
}

_BEREICH_TEXTE: Dict[str, str] = {
    "weeks": "letzte 4 Wochen",
    "months": "letzte 6 Monate",
    "lifetime": "Gesamtzeit (seit 2013)",
}

_ART_ZIELE: Dict[str, Tuple[str, str, str]] = {
    "kuenstler": ("kuenstler", "artists", "Künstler"),
    "künstler": ("kuenstler", "artists", "Künstler"),
    "artist": ("kuenstler", "artists", "Künstler"),
    "artists": ("kuenstler", "artists", "Künstler"),
    "tracks": ("tracks", "tracks", "Tracks"),
    "track": ("tracks", "tracks", "Tracks"),
    "songs": ("tracks", "tracks", "Tracks"),
    "song": ("tracks", "tracks", "Tracks"),
    "titel": ("tracks", "tracks", "Tracks"),
    "alben": ("alben", "albums", "Alben"),
    "album": ("alben", "albums", "Alben"),
    "albums": ("alben", "albums", "Alben"),
    "genres": ("genres", "genres", "Genres"),
    "genre": ("genres", "genres", "Genres"),
}


def einstellungen_pfad() -> str:
    """Pfad zur lokalen Einstellungsdatei (Tests leiten über ``HEYAGENT_STATSFM_JSON`` um)."""
    ueber = os.environ.get("HEYAGENT_STATSFM_JSON")
    if ueber and ueber.strip():
        return ueber.strip()
    return os.path.join(os.path.expanduser("~"), ".config", "heyagent", "statsfm.json")


def cache_leeren() -> None:
    """Leert den internen Abruf-Zwischenspeicher."""
    _CACHE.clear()


def benutzer_gueltig(name: Any) -> bool:
    """Prüft, ob ein stats.fm-Benutzername sicher für den URL-Pfad ist."""
    if not isinstance(name, str):
        return False
    sauber = name.strip()
    if not sauber or ".." in sauber or sauber in (".", ".."):
        return False
    return bool(_BENUTZER_MUSTER.match(sauber))


def benutzer_laden() -> str:
    """Lädt den konfigurierten stats.fm-Benutzernamen (Env -> Settings -> lokale JSON).

    Gibt ``""`` zurück, wenn nichts konfiguriert oder der Wert ungültig ist.
    """
    env_wert = os.environ.get("STATSFM_USER")
    if env_wert is not None and env_wert.strip():
        return env_wert.strip() if benutzer_gueltig(env_wert) else ""

    cfg_wert = str(getattr(settings, "statsfm_user", "") or "").strip()
    if cfg_wert:
        return cfg_wert if benutzer_gueltig(cfg_wert) else ""

    pfad = einstellungen_pfad()
    if not os.path.isfile(pfad):
        return ""
    try:
        with open(pfad, "r", encoding="utf-8") as datei:
            daten = json.load(datei)
    except (OSError, ValueError) as e:
        logger.warning("stats.fm-Einstellungen nicht lesbar (%s): %s", pfad, type(e).__name__)
        return ""
    if not isinstance(daten, dict):
        return ""
    wert = str(daten.get("benutzer") or "").strip()
    return wert if benutzer_gueltig(wert) else ""


def benutzer_speichern(name: Any) -> Dict[str, Any]:
    """Speichert den stats.fm-Benutzernamen atomar in ``einstellungen_pfad()``."""
    if name is None:
        sauber = ""
    elif isinstance(name, str):
        sauber = name.strip()
    else:
        return {"ok": False, "fehler": "Benutzername muss Text sein."}

    if sauber and not benutzer_gueltig(sauber):
        return {
            "ok": False,
            "fehler": (
                "Ungültiger stats.fm-Benutzername (erlaubt sind 1–64 Zeichen: "
                "Buchstaben, Ziffern, '_', '-' oder einzelner '.')."
            ),
        }

    pfad = einstellungen_pfad()
    ordner = os.path.dirname(os.path.abspath(pfad))
    try:
        if ordner:
            os.makedirs(ordner, exist_ok=True)
        inhalt = json.dumps({"benutzer": sauber}, ensure_ascii=False, indent=2) + "\n"
        fd, tmp_pfad = tempfile.mkstemp(prefix="statsfm_", suffix=".tmp", dir=ordner or ".")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as datei:
                datei.write(inhalt)
                datei.flush()
                os.fsync(datei.fileno())
            os.replace(tmp_pfad, pfad)
        except Exception:
            try:
                if os.path.exists(tmp_pfad):
                    os.unlink(tmp_pfad)
            except OSError:
                pass
            raise
    except OSError as e:
        logger.warning("stats.fm-Einstellungen nicht speicherbar: %s", type(e).__name__)
        return {"ok": False, "fehler": f"Einstellungen konnten nicht gespeichert werden ({type(e).__name__})."}

    cache_leeren()
    return {"ok": True, "benutzer": sauber, "eingerichtet": bool(sauber)}


def bereich_normalisieren(zeitraum: Optional[str]) -> Optional[str]:
    """Wandelt deutsche/englische Zeitraum-Stichworte in stats.fm-``range`` um."""
    if not isinstance(zeitraum, str):
        return None
    schluessel = zeitraum.strip().lower().replace(" ", "_")
    return _BEREICH_SYNONYME.get(schluessel)


def _datum_grenze_bauen(text: str, ist_ende: bool, heute_d: date) -> Tuple[Optional[date], str, str]:
    """Parst ein Einzeldatum/Jahr/Monat in ``(Datum, lesbarer_Text, Fehler)``."""
    roh = text.strip()
    if not roh:
        return None, "", "Datum darf nicht leer sein."
    klein = roh.lower()
    if klein == "heute":
        return heute_d, heute_d.strftime("%d.%m.%Y"), ""
    if klein == "gestern":
        g = heute_d - timedelta(days=1)
        return g, g.strftime("%d.%m.%Y"), ""

    m_tag = _TAG_MUSTER.match(roh)
    if m_tag:
        try:
            d = date(int(m_tag.group(1)), int(m_tag.group(2)), int(m_tag.group(3)))
            return d, d.strftime("%d.%m.%Y"), ""
        except ValueError:
            return None, "", f"Ungültiges Datum: '{roh}'."

    m_monat = _MONAT_MUSTER.match(roh)
    if m_monat:
        try:
            jahr, monat = int(m_monat.group(1)), int(m_monat.group(2))
            letzter = calendar.monthrange(jahr, monat)[1]
            d = date(jahr, monat, letzter if ist_ende else 1)
            return d, f"{monat:02d}/{jahr}", ""
        except ValueError:
            return None, "", f"Ungültiger Monat: '{roh}'."

    m_jahr = _JAHR_MUSTER.match(roh)
    if m_jahr:
        jahr = int(m_jahr.group(1))
        if not (1900 <= jahr <= 2100):
            return None, "", f"Ungültiges Jahr: '{roh}'."
        d = date(jahr, 12, 31) if ist_ende else date(jahr, 1, 1)
        return d, str(jahr), ""

    return None, "", f"Ungültiges Datumsformat '{roh}' (erwartet heute, gestern, JJJJ-MM-TT, JJJJ-MM oder JJJJ)."


def zeitraum_zu_ms(
    von: Optional[str],
    bis: Optional[str] = None,
    heute: Optional[date] = None,
) -> Tuple[Optional[int], Optional[int], str, str]:
    """Wandelt ``von``/``bis`` in UTC-Epoch-Millisekunden ``(after_ms, before_ms, anzeige, fehler)``."""
    if not isinstance(von, str) or not von.strip():
        return None, None, "", "Startdatum fehlt."
    heute_d = heute or date.today()
    ende_eingabe = bis.strip() if isinstance(bis, str) and bis.strip() else von.strip()

    start_d, start_txt, err_s = _datum_grenze_bauen(von, False, heute_d)
    if err_s or start_d is None:
        return None, None, "", err_s

    ende_d, ende_txt, err_e = _datum_grenze_bauen(ende_eingabe, True, heute_d)
    if err_e or ende_d is None:
        return None, None, "", err_e

    start_dt = datetime(start_d.year, start_d.month, start_d.day, 0, 0, 0, 0, tzinfo=timezone.utc)
    ende_dt = datetime(ende_d.year, ende_d.month, ende_d.day, 23, 59, 59, 999000, tzinfo=timezone.utc)
    after_ms = int(start_dt.timestamp() * 1000)
    before_ms = int(ende_dt.timestamp() * 1000)

    if after_ms > before_ms:
        return None, None, "", "Startdatum liegt nach dem Enddatum."

    anzeige = start_txt if start_txt == ende_txt else f"{start_txt} bis {ende_txt}"
    return after_ms, before_ms, anzeige, ""


def _spotify_track_uri(track: Any) -> Tuple[str, str]:
    """Extrahiert eine geprüfte ``spotify:track:<id>``-URI aus Track-Metadaten."""
    if not isinstance(track, dict):
        return "", ""
    ext = track.get("externalIds")
    if not isinstance(ext, dict):
        return "", ""
    sp = ext.get("spotify")
    kandidaten: List[Any] = sp if isinstance(sp, list) else ([sp] if isinstance(sp, str) else [])
    for eintrag in kandidaten:
        if isinstance(eintrag, str):
            sid = eintrag.strip()
            if _SPOTIFY_ID_MUSTER.match(sid):
                return sid, f"spotify:track:{sid}"
    return "", ""


def _kuenstler_namen(objekt: Any) -> str:
    if not isinstance(objekt, dict):
        return ""
    artists = objekt.get("artists")
    if not isinstance(artists, list):
        return ""
    namen = [str(a.get("name") or "").strip() for a in artists if isinstance(a, dict) and a.get("name")]
    return ", ".join(namen)


def _album_name(track: Any) -> str:
    if not isinstance(track, dict):
        return ""
    albums = track.get("albums")
    if isinstance(albums, list) and albums and isinstance(albums[0], dict):
        return str(albums[0].get("name") or "").strip()
    album = track.get("album")
    if isinstance(album, dict):
        return str(album.get("name") or "").strip()
    return ""


def _klemme_limit(wert: Any, standard: int, minimum: int = 1, maximum: int = 50) -> int:
    try:
        zahl = int(wert)
    except (TypeError, ValueError):
        return standard
    return max(minimum, min(maximum, zahl))


def _http_abruf(pfad: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Führt einen einzelnen HTTP-GET-Aufruf auf die stats.fm-API aus. Wirft nie."""
    url = f"{API_BASIS}{pfad}"
    try:
        antwort = httpx.get(
            url,
            params=params or None,
            headers={"User-Agent": "PersonalAIAgent/1.0"},
            timeout=TIMEOUT_S,
        )
    except httpx.TimeoutException:
        return {"ok": False, "fehler": "stats.fm antwortet gerade nicht (Zeitüberschreitung)."}
    except httpx.HTTPError as e:
        logger.warning("stats.fm-Verbindungsfehler: %s", type(e).__name__)
        return {"ok": False, "fehler": "Verbindung zu stats.fm fehlgeschlagen."}

    if antwort.status_code == 404:
        return {"ok": False, "fehler": "stats.fm-Profil nicht gefunden."}
    if antwort.status_code == 403:
        return {"ok": False, "fehler": "stats.fm-Daten sind privat geschaltet."}
    if antwort.status_code == 429:
        return {"ok": False, "fehler": "Zu viele Anfragen an stats.fm — bitte kurz warten."}
    if antwort.status_code >= 400:
        return {"ok": False, "fehler": f"stats.fm antwortete mit HTTP {antwort.status_code}."}

    try:
        daten = antwort.json()
    except ValueError:
        return {"ok": False, "fehler": "Ungültige JSON-Antwort von stats.fm erhalten."}
    if not isinstance(daten, dict):
        return {"ok": False, "fehler": "Unerwartetes Antwortformat von stats.fm."}
    return {"ok": True, "daten": daten}


def _abrufen_gecacht(
    benutzer: str,
    unterpfad: str,
    params: Optional[Dict[str, Any]],
    ttl: float,
    abruf: Optional[AbrufFn] = None,
    erfrischen: bool = False,
) -> Dict[str, Any]:
    pfad = f"/users/{benutzer}{unterpfad}"
    param_schluessel = tuple(sorted((str(k), str(v)) for k, v in (params or {}).items()))
    schluessel = (benutzer, unterpfad, param_schluessel)

    if abruf is None and not erfrischen:
        eintrag = _CACHE.get(schluessel)
        if eintrag is not None and (time.monotonic() - eintrag[0]) < ttl:
            return eintrag[1]

    if abruf is not None:
        try:
            roh = abruf(pfad, dict(params) if params else None)
        except Exception as e:  # noqa: BLE001 – injizierte Fehler sauber abfangen
            return {"ok": False, "fehler": f"Abruf fehlgeschlagen ({type(e).__name__})."}
        if not isinstance(roh, dict):
            return {"ok": False, "fehler": "Ungültige Antwort vom Abruf."}
        if isinstance(roh.get("ok"), bool):
            return roh
        return {"ok": True, "daten": roh}

    ergebnis = _http_abruf(pfad, params)
    if ergebnis.get("ok") is True:
        _CACHE[schluessel] = (time.monotonic(), ergebnis)
    return ergebnis


def _benutzer_aufloesen(benutzer: Optional[str]) -> Tuple[str, Optional[Dict[str, Any]]]:
    u = benutzer.strip() if isinstance(benutzer, str) else benutzer_laden()
    if not u:
        return "", {
            "ok": True,
            "eingerichtet": False,
            "hinweis": "stats.fm ist noch nicht eingerichtet (STATSFM_USER oder Einstellungen).",
        }
    if not benutzer_gueltig(u):
        return "", {"ok": False, "eingerichtet": False, "fehler": "Ungültiger stats.fm-Benutzername."}
    return u, None


def _zeit_parameter_bauen(
    zeitraum: Optional[str],
    von: Optional[str],
    bis: Optional[str],
) -> Tuple[Optional[Dict[str, Any]], str, str]:
    """Ermittelt ``(params, zeitraum_text, fehler)`` aus ``von``/``bis`` oder ``zeitraum``."""
    if isinstance(von, str) and von.strip():
        after_ms, before_ms, anzeige, err = zeitraum_zu_ms(von, bis)
        if err:
            return None, "", err
        return {"after": after_ms, "before": before_ms}, anzeige, ""

    roh = (zeitraum or "lifetime").strip() if isinstance(zeitraum, str) else "lifetime"
    bereich = bereich_normalisieren(roh)
    if bereich is not None:
        return {"range": bereich}, _BEREICH_TEXTE[bereich], ""

    after_ms, before_ms, anzeige, err = zeitraum_zu_ms(roh, None)
    if err:
        return None, "", f"Unbekannter Zeitraum '{roh}' (z. B. wochen, monate, allzeit oder Jahr 2025)."
    return {"after": after_ms, "before": before_ms}, anzeige, ""


def aktuell_laeuft(
    benutzer: Optional[str] = None,
    abruf: Optional[AbrufFn] = None,
    erfrischen: bool = False,
) -> Dict[str, Any]:
    """Aktuell laufender Spotify-Track laut stats.fm (``/streams/current``)."""
    u, vorab = _benutzer_aufloesen(benutzer)
    if vorab is not None:
        return {**vorab, "laeuft": False, "track": None}

    res = _abrufen_gecacht(u, "/streams/current", None, CACHE_TTL_AKTUELL_S, abruf=abruf, erfrischen=erfrischen)
    if not res.get("ok"):
        return {"ok": False, "eingerichtet": True, "laeuft": False, "track": None, "fehler": res.get("fehler", "Fehler")}

    daten = res.get("daten") or {}
    item = daten.get("item")
    if not isinstance(item, dict) or not item:
        return {
            "ok": True,
            "eingerichtet": True,
            "laeuft": False,
            "track": None,
            "hinweis": "Gerade läuft nichts auf Spotify.",
        }

    track_roh = item.get("track") if isinstance(item.get("track"), dict) else item
    titel = str(track_roh.get("name") or "").strip()
    if not titel:
        return {
            "ok": True,
            "eingerichtet": True,
            "laeuft": False,
            "track": None,
            "hinweis": "Gerade läuft nichts auf Spotify.",
        }

    sid, uri = _spotify_track_uri(track_roh)
    geraet_obj = item.get("device") if isinstance(item.get("device"), dict) else {}
    ist_pausiert = (
        item.get("isPlaying") is False
        or item.get("is_playing") is False
        or item.get("isPaused") is True
    )
    track = {
        "titel": titel,
        "kuenstler": _kuenstler_namen(track_roh) or _kuenstler_namen(item),
        "album": _album_name(track_roh),
        "dauer_ms": int(track_roh.get("durationMs") or track_roh.get("duration_ms") or 0),
        "fortschritt_ms": int(item.get("progressMs") or item.get("progress_ms") or 0),
        "ist_pausiert": bool(ist_pausiert),
        "geraet": str(item.get("deviceName") or geraet_obj.get("name") or "").strip(),
        "spotify_id": sid,
        "spotify_uri": uri,
    }
    return {"ok": True, "eingerichtet": True, "laeuft": True, "track": track, "hinweis": ""}


def zuletzt_gehoert(
    limit: int = 5,
    benutzer: Optional[str] = None,
    abruf: Optional[AbrufFn] = None,
    erfrischen: bool = False,
) -> Dict[str, Any]:
    """Zuletzt gehörte Tracks über ``/streams/recent``."""
    u, vorab = _benutzer_aufloesen(benutzer)
    if vorab is not None:
        return {**vorab, "eintraege": []}

    n = _klemme_limit(limit, 5, 1, 50)
    res = _abrufen_gecacht(u, "/streams/recent", None, CACHE_TTL_KURZ_S, abruf=abruf, erfrischen=erfrischen)
    if not res.get("ok"):
        return {"ok": False, "eingerichtet": True, "eintraege": [], "fehler": res.get("fehler", "Fehler")}

    daten = res.get("daten") or {}
    rohliste = daten.get("items")
    if not isinstance(rohliste, list):
        rohliste = []

    eintraege: List[Dict[str, Any]] = []
    for item in rohliste[:n]:
        if not isinstance(item, dict):
            continue
        track_roh = item.get("track") if isinstance(item.get("track"), dict) else {}
        sid, uri = _spotify_track_uri(track_roh)
        eintraege.append({
            "zeit": str(item.get("endTime") or "").strip(),
            "titel": str(track_roh.get("name") or item.get("trackName") or "").strip(),
            "kuenstler": _kuenstler_namen(track_roh),
            "album": _album_name(track_roh),
            "dauer_ms": int(item.get("durationMs") or track_roh.get("durationMs") or 0),
            "spotify_id": sid,
            "spotify_uri": uri,
        })
    return {"ok": True, "eingerichtet": True, "eintraege": eintraege}


def _endzeit_lesen(wert: Any) -> Optional[datetime]:
    """stats.fm-``endTime`` (ISO mit ``Z`` oder Epoch-Millisekunden) → aware UTC-Zeitpunkt."""
    if isinstance(wert, bool):
        return None
    if isinstance(wert, (int, float)):
        try:
            return datetime.fromtimestamp(float(wert) / 1000.0, tz=timezone.utc)
        except (OverflowError, OSError, ValueError):
            return None
    text = str(wert or "").strip()
    if not text:
        return None
    try:
        zeit = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return zeit if zeit.tzinfo is not None else zeit.replace(tzinfo=timezone.utc)


def streams_im_zeitraum(
    after_ms: int,
    before_ms: int,
    benutzer: Optional[str] = None,
    abruf: Optional[AbrufFn] = None,
    seite: int = 200,
    max_seiten: int = 10,
) -> Dict[str, Any]:
    """Einzelne Streams mit Endzeit über ``/streams`` (24.11.2026, Musik ↔ Schlaf).

    Blättert mit ``limit``/``offset`` aufsteigend, höchstens ``max_seiten`` Seiten (``gekappt``).
    Die Einheit von ``after``/``before`` ist in der stats.fm-Client-Bibliothek nicht dokumentiert;
    deshalb wird jede Endzeit gegen das Fenster geprüft und Abweichler verworfen (``verworfen``).
    Ergebnis je Stream: ``ende`` (aware UTC), ``minuten`` (gespielt). Keine Titel (nicht gebraucht).
    """
    u, vorab = _benutzer_aufloesen(benutzer)
    if vorab is not None:
        return {**vorab, "streams": [], "verworfen": 0, "gekappt": False}

    n = _klemme_limit(seite, 200, 1, 1000)
    von = datetime.fromtimestamp(after_ms / 1000.0, tz=timezone.utc)
    bis = datetime.fromtimestamp(before_ms / 1000.0, tz=timezone.utc)
    streams: List[Dict[str, Any]] = []
    verworfen = 0
    gekappt = False
    for nr in range(max(1, int(max_seiten))):
        params = {"after": int(after_ms), "before": int(before_ms), "limit": n, "offset": nr * n, "order": "asc"}
        res = _abrufen_gecacht(u, "/streams", params, CACHE_TTL_LANG_S, abruf=abruf)
        if not res.get("ok"):
            return {"ok": False, "eingerichtet": True, "streams": [], "verworfen": 0, "gekappt": False,
                    "fehler": res.get("fehler", "Fehler")}
        daten = res.get("daten") or {}
        rohliste = daten.get("items") if isinstance(daten, dict) else None
        if not isinstance(rohliste, list):
            rohliste = []
        for item in rohliste:
            if not isinstance(item, dict):
                continue
            ende = _endzeit_lesen(item.get("endTime"))
            if ende is None or not (von <= ende <= bis):
                verworfen += 1
                continue
            ms = item.get("playedMs") or item.get("durationMs") or 0
            try:
                minuten = max(0.0, float(ms) / 60000.0)
            except (TypeError, ValueError):
                minuten = 0.0
            streams.append({"ende": ende, "minuten": minuten})
        if len(rohliste) < n:
            break
        if nr == max(1, int(max_seiten)) - 1:
            gekappt = True
    streams.sort(key=lambda s: s["ende"])
    return {"ok": True, "eingerichtet": True, "streams": streams, "verworfen": verworfen, "gekappt": gekappt}


def statistik_uebersicht(
    zeitraum: str = "lifetime",
    von: Optional[str] = None,
    bis: Optional[str] = None,
    benutzer: Optional[str] = None,
    abruf: Optional[AbrufFn] = None,
) -> Dict[str, Any]:
    """Gesamtzahlen (Streams, Hörzeit, verschiedene Künstler/Tracks/Alben)."""
    u, vorab = _benutzer_aufloesen(benutzer)
    if vorab is not None:
        return {**vorab, "zeitraum_text": "", "streams": 0, "minuten": 0, "stunden": 0.0}

    params, zeitraum_text, err = _zeit_parameter_bauen(zeitraum, von, bis)
    if err or params is None:
        return {"ok": False, "eingerichtet": True, "fehler": err}

    ttl = CACHE_TTL_LANG_S if "after" in params else CACHE_TTL_KURZ_S
    res = _abrufen_gecacht(u, "/streams/stats", params, ttl, abruf=abruf)
    if not res.get("ok"):
        return {"ok": False, "eingerichtet": True, "fehler": res.get("fehler", "Fehler")}

    daten = res.get("daten") or {}
    items = daten.get("items") if isinstance(daten.get("items"), dict) else {}
    dauer_ms = int(items.get("durationMs") or 0)
    card = items.get("cardinality") if isinstance(items.get("cardinality"), dict) else {}
    return {
        "ok": True,
        "eingerichtet": True,
        "zeitraum_text": zeitraum_text,
        "streams": int(items.get("count") or 0),
        "minuten": int(round(dauer_ms / 60000)),
        "stunden": round(dauer_ms / 3600000, 1),
        "einzigartige_tracks": int(card.get("tracks") or 0),
        "einzigartige_kuenstler": int(card.get("artists") or 0),
        "einzigartige_alben": int(card.get("albums") or 0),
    }


def _top_eintrag_bauen(art_norm: str, platz_fallback: int, eintrag: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    if not isinstance(eintrag, dict):
        return None
    streams = int(eintrag.get("streams") or 0)
    minuten = int(round(int(eintrag.get("playedMs") or 0) / 60000))
    platz = int(eintrag.get("position") or platz_fallback)

    if art_norm == "kuenstler":
        obj = eintrag.get("artist") if isinstance(eintrag.get("artist"), dict) else {}
        name = str(obj.get("name") or "").strip()
        return {"platz": platz, "name": name, "kuenstler": "", "streams": streams, "minuten": minuten, "spotify_id": "", "spotify_uri": ""}
    if art_norm == "tracks":
        obj = eintrag.get("track") if isinstance(eintrag.get("track"), dict) else {}
        sid, uri = _spotify_track_uri(obj)
        return {
            "platz": platz,
            "name": str(obj.get("name") or "").strip(),
            "kuenstler": _kuenstler_namen(obj),
            "streams": streams,
            "minuten": minuten,
            "spotify_id": sid,
            "spotify_uri": uri,
        }
    if art_norm == "alben":
        obj = eintrag.get("album") if isinstance(eintrag.get("album"), dict) else {}
        return {
            "platz": platz,
            "name": str(obj.get("name") or "").strip(),
            "kuenstler": _kuenstler_namen(obj),
            "streams": streams,
            "minuten": minuten,
            "spotify_id": "",
            "spotify_uri": "",
        }
    # genres
    genre_obj = eintrag.get("genre") if isinstance(eintrag.get("genre"), dict) else {}
    tag = str(genre_obj.get("tag") or genre_obj.get("name") or "").strip()
    vorschau = [
        str(p.get("artist", {}).get("name") or "").strip()
        for p in (eintrag.get("previewArtists") or [])[:3]
        if isinstance(p, dict) and isinstance(p.get("artist"), dict) and p.get("artist", {}).get("name")
    ]
    return {
        "platz": platz,
        "name": tag,
        "kuenstler": ", ".join(vorschau),
        "streams": streams,
        "minuten": minuten,
        "spotify_id": "",
        "spotify_uri": "",
    }


def top_abrufen(
    art: str = "kuenstler",
    zeitraum: str = "lifetime",
    von: Optional[str] = None,
    bis: Optional[str] = None,
    limit: int = 10,
    benutzer: Optional[str] = None,
    abruf: Optional[AbrufFn] = None,
) -> Dict[str, Any]:
    """Top-Künstler, -Tracks, -Alben oder -Genres für Bereich oder Zeitraum."""
    art_schluessel = (art or "kuenstler").strip().lower() if isinstance(art, str) else "kuenstler"
    ziel = _ART_ZIELE.get(art_schluessel)
    if ziel is None:
        return {"ok": False, "eintraege": [], "fehler": f"Unbekannte Kategorie '{art}' (erlaubt: kuenstler, tracks, alben, genres)."}
    art_norm, pfad_suffix, art_label = ziel

    u, vorab = _benutzer_aufloesen(benutzer)
    if vorab is not None:
        return {**vorab, "art": art_norm, "art_label": art_label, "zeitraum_text": "", "eintraege": []}

    params, zeitraum_text, err = _zeit_parameter_bauen(zeitraum, von, bis)
    if err or params is None:
        return {"ok": False, "eingerichtet": True, "art": art_norm, "eintraege": [], "fehler": err}

    n = _klemme_limit(limit, 10, 1, 50)
    anfrage_params = dict(params, limit=n)
    ttl = CACHE_TTL_LANG_S if "after" in params else CACHE_TTL_KURZ_S
    res = _abrufen_gecacht(u, f"/top/{pfad_suffix}", anfrage_params, ttl, abruf=abruf)
    if not res.get("ok"):
        return {"ok": False, "eingerichtet": True, "art": art_norm, "eintraege": [], "fehler": res.get("fehler", "Fehler")}

    daten = res.get("daten") or {}
    rohliste = daten.get("items")
    if not isinstance(rohliste, list):
        rohliste = []

    eintraege: List[Dict[str, Any]] = []
    for idx, item in enumerate(rohliste[:n], 1):
        gebaut = _top_eintrag_bauen(art_norm, idx, item)
        if gebaut and gebaut.get("name"):
            eintraege.append(gebaut)
    return {
        "ok": True,
        "eingerichtet": True,
        "art": art_norm,
        "art_label": art_label,
        "zeitraum_text": zeitraum_text,
        "eintraege": eintraege,
    }


def musik_im_zeitraum(
    von: str,
    bis: Optional[str] = None,
    limit: int = 8,
    puffer_bei_leer: int = 0,
    benutzer: Optional[str] = None,
    abruf: Optional[AbrufFn] = None,
) -> Dict[str, Any]:
    """Kombiniert Statistik + Top-Tracks + Top-Künstler für einen Zeitraum (ab 2013)."""
    u, vorab = _benutzer_aufloesen(benutzer)
    if vorab is not None:
        return {**vorab, "verfuegbar": False, "zeitraum_text": "", "streams": 0, "minuten": 0, "tracks": [], "kuenstler": []}

    after_ms, before_ms, anzeige, err = zeitraum_zu_ms(von, bis)
    if err or after_ms is None or before_ms is None:
        return {"ok": False, "eingerichtet": True, "verfuegbar": False, "fehler": err or "Ungültiger Zeitraum."}

    end_jahr = datetime.fromtimestamp(before_ms / 1000.0, tz=timezone.utc).year
    if end_jahr < MIN_JAHR:
        return {
            "ok": True,
            "eingerichtet": True,
            "verfuegbar": False,
            "zeitraum_text": anzeige,
            "streams": 0,
            "minuten": 0,
            "tracks": [],
            "kuenstler": [],
            "hinweis": f"Für Jahre vor {MIN_JAHR} liegen bei stats.fm keine Streaming-Daten vor.",
        }

    eff_von = von.strip()
    eff_bis = bis.strip() if isinstance(bis, str) and bis.strip() else eff_von
    hinweis = ""

    stats = statistik_uebersicht(von=eff_von, bis=eff_bis, benutzer=u, abruf=abruf)
    if not stats.get("ok"):
        return {"ok": False, "eingerichtet": True, "verfuegbar": False, "fehler": stats.get("fehler", "Fehler")}

    streams = int(stats.get("streams") or 0)
    m_tag = _TAG_MUSTER.match(eff_von)
    if streams == 0 and puffer_bei_leer > 0 and m_tag and eff_von[:10] == eff_bis[:10]:
        tag_d = date(int(m_tag.group(1)), int(m_tag.group(2)), int(m_tag.group(3)))
        p_von = (tag_d - timedelta(days=puffer_bei_leer)).isoformat()
        p_bis = (tag_d + timedelta(days=puffer_bei_leer)).isoformat()
        stats_p = statistik_uebersicht(von=p_von, bis=p_bis, benutzer=u, abruf=abruf)
        if stats_p.get("ok") and int(stats_p.get("streams") or 0) > 0:
            stats = stats_p
            streams = int(stats.get("streams") or 0)
            eff_von, eff_bis = p_von, p_bis
            anzeige = stats.get("zeitraum_text") or anzeige
            hinweis = f"Umfeld ±{puffer_bei_leer} Tage (am exakten Tag keine Streams erfasst)."

    if streams <= 0:
        return {
            "ok": True,
            "eingerichtet": True,
            "verfuegbar": False,
            "zeitraum_text": anzeige,
            "streams": 0,
            "minuten": 0,
            "tracks": [],
            "kuenstler": [],
            "hinweis": hinweis or f"Im Zeitraum {anzeige} sind bei stats.fm keine Streams erfasst.",
        }

    n = _klemme_limit(limit, 8, 1, 20)
    top_t = top_abrufen("tracks", von=eff_von, bis=eff_bis, limit=n, benutzer=u, abruf=abruf)
    top_k = top_abrufen("kuenstler", von=eff_von, bis=eff_bis, limit=min(5, n), benutzer=u, abruf=abruf)
    return {
        "ok": True,
        "eingerichtet": True,
        "verfuegbar": True,
        "zeitraum_text": stats.get("zeitraum_text") or anzeige,
        "streams": streams,
        "minuten": int(stats.get("minuten") or 0),
        "tracks": top_t.get("eintraege", []) if top_t.get("ok") else [],
        "kuenstler": top_k.get("eintraege", []) if top_k.get("ok") else [],
        "hinweis": hinweis,
    }


def musik_fuer_anlass(
    detail: Any,
    limit: int = 6,
    benutzer: Optional[str] = None,
    abruf: Optional[AbrufFn] = None,
) -> Dict[str, Any]:
    """Ermittelt passende Musik aus stats.fm anhand des Datums/Jahres eines Anlasses."""
    if not isinstance(detail, dict):
        return {"ok": True, "eingerichtet": bool(benutzer or benutzer_laden()), "verfuegbar": False, "zeitraum_text": "", "streams": 0, "minuten": 0, "tracks": [], "kuenstler": [], "hinweis": "Anlass-Details fehlen."}

    datum = str(detail.get("datum") or "").strip()
    jahr_roh = detail.get("jahr")
    von = ""
    bis: Optional[str] = None
    puffer = 0

    if datum:
        if _TAG_MUSTER.match(datum):
            von = datum[:10]
            bis = datum[:10]
            puffer = 3
        elif _MONAT_MUSTER.match(datum):
            von = datum[:7]
        elif _JAHR_MUSTER.match(datum):
            von = datum[:4]
    if not von and jahr_roh is not None:
        try:
            j = int(jahr_roh)
            if 1900 <= j <= 2100:
                von = str(j)
        except (TypeError, ValueError):
            pass

    if not von:
        u = benutzer.strip() if isinstance(benutzer, str) else benutzer_laden()
        return {
            "ok": True,
            "eingerichtet": bool(u),
            "verfuegbar": False,
            "zeitraum_text": "",
            "streams": 0,
            "minuten": 0,
            "tracks": [],
            "kuenstler": [],
            "hinweis": "Für diesen Anlass liegt kein Datum vor.",
        }

    return musik_im_zeitraum(von, bis=bis, limit=limit, puffer_bei_leer=puffer, benutzer=benutzer, abruf=abruf)


# ── Reine Textformatierer für die Chat-Werkzeuge ────────────────────────────

def aktuell_text(aktuell_daten: Dict[str, Any], zuletzt_daten: Optional[Dict[str, Any]] = None) -> str:
    """Formatiert aktuellen Spotify-Status + zuletzt gehörte Tracks als Klartext."""
    if not aktuell_daten.get("ok"):
        return str(aktuell_daten.get("fehler") or "Spotify-/stats.fm-Status nicht abrufbar.")
    if not aktuell_daten.get("eingerichtet"):
        return str(aktuell_daten.get("hinweis") or "stats.fm ist noch nicht eingerichtet.")

    zeilen: List[str] = []
    if aktuell_daten.get("laeuft") and isinstance(aktuell_daten.get("track"), dict):
        t = aktuell_daten["track"]
        zustand_txt = "Pausiert" if t.get("ist_pausiert") else "Läuft gerade"
        titel_voll = f"{t.get('kuenstler')} – {t.get('titel')}" if t.get("kuenstler") else str(t.get("titel"))
        zeile = f"{zustand_txt}: {titel_voll}"
        if t.get("album"):
            zeile += f" (Album: {t['album']})"
        if t.get("geraet"):
            zeile += f" auf {t['geraet']}"
        zeilen.append(zeile + ".")
    else:
        zeilen.append("Gerade läuft kein Track auf Spotify.")

    if isinstance(zuletzt_daten, dict) and zuletzt_daten.get("ok"):
        eintraege = zuletzt_daten.get("eintraege") or []
        if eintraege:
            zeilen.append("Zuletzt gehört:")
            for e in eintraege[:5]:
                label = f"{e.get('kuenstler')} – {e.get('titel')}" if e.get("kuenstler") else str(e.get("titel"))
                zeit_kurz = str(e.get("zeit") or "")[:16].replace("T", " ")
                zeilen.append(f"- {label}" + (f" ({zeit_kurz} UTC)" if zeit_kurz else ""))
    return "\n".join(zeilen)


def statistiken_text(uebersicht: Dict[str, Any], top_daten: Dict[str, Any]) -> str:
    """Formatiert Statistik-Übersicht und Top-Liste für den Chat."""
    if not top_daten.get("ok"):
        return str(top_daten.get("fehler") or "Musikstatistiken nicht abrufbar.")
    if not top_daten.get("eingerichtet"):
        return str(top_daten.get("hinweis") or "stats.fm ist noch nicht eingerichtet.")

    zeitraum_txt = top_daten.get("zeitraum_text") or uebersicht.get("zeitraum_text") or ""
    art_label = top_daten.get("art_label") or "Ergebnisse"
    zeilen: List[str] = []
    if uebersicht.get("ok") and uebersicht.get("streams"):
        stunden = uebersicht.get("stunden")
        zeilen.append(
            f"Musikstatistik ({zeitraum_txt}): {uebersicht['streams']} Streams, "
            f"{uebersicht['minuten']} Minuten ({stunden} Stunden)."
        )
    eintraege = top_daten.get("eintraege") or []
    if not eintraege:
        zeilen.append(f"Für {zeitraum_txt} liegen keine Top-{art_label} vor.")
        return "\n".join(zeilen)

    zeilen.append(f"Top {art_label} ({zeitraum_txt}):")
    for e in eintraege:
        name = f"{e['kuenstler']} – {e['name']}" if e.get("kuenstler") and top_daten.get("art") != "genres" else str(e.get("name"))
        zeilen.append(f"{e['platz']}. {name}: {e['streams']} Streams ({e['minuten']} Min.)")
    return "\n".join(zeilen)


def anlass_musik_text(anlass_titel: Optional[str], musik_daten: Dict[str, Any]) -> str:
    """Formatiert den Soundtrack zu einem Anlass oder Zeitraum."""
    if not musik_daten.get("ok"):
        return str(musik_daten.get("fehler") or "Musik zum Anlass nicht abrufbar.")
    if not musik_daten.get("eingerichtet"):
        return str(musik_daten.get("hinweis") or "stats.fm ist noch nicht eingerichtet.")

    kopfteil = f"Anlass „{anlass_titel}“" if anlass_titel else "Zeitraum"
    zeitraum_txt = musik_daten.get("zeitraum_text") or ""
    if not musik_daten.get("verfuegbar"):
        grund = musik_daten.get("hinweis") or "Keine Musikdaten gefunden."
        return f"{kopfteil} ({zeitraum_txt}): {grund}" if zeitraum_txt else f"{kopfteil}: {grund}"

    zeilen: List[str] = [
        f"Musik zu {kopfteil} ({zeitraum_txt}): {musik_daten['streams']} Streams ({musik_daten['minuten']} Minuten)."
    ]
    if musik_daten.get("hinweis"):
        zeilen.append(str(musik_daten["hinweis"]))
    kuenstler = musik_daten.get("kuenstler") or []
    if kuenstler:
        zeilen.append("Top-Künstler: " + ", ".join(f"{k['name']} ({k['streams']}x)" for k in kuenstler[:5]))
    tracks = musik_daten.get("tracks") or []
    if tracks:
        zeilen.append("Meistgehörte Tracks:")
        for t in tracks:
            label = f"{t['kuenstler']} – {t['name']}" if t.get("kuenstler") else str(t.get("name"))
            zeilen.append(f"- {label} ({t['streams']}x)")
    return "\n".join(zeilen)
