"""Spotify-Anbindung für den Musik-Chat (11.12.2026, Issue #341).

**Rein lesend.** Nutzt den bereits vorhandenen User-Login aus Concertifys
``.cache`` (Sebastian: „nimm die von Concertify") — kein neue Anmeldung, kein
Passwort. Tokens werden bei Ablauf über den Refresh-Token erneuert; der Cache
bleibt dabei im spotipy-Format, damit Concertify weiter funktioniert.

Aufbau wie die übrigen Dienste: reine Helfer, einspielbare Transports
(``abruf`` für die API, ``refresher`` für den Token), wirft nie; Fehler als
``{"ok": False, "fehler": "…"}``. Tokens/Secrets erscheinen nie in Ausgaben.

Quellen (lokal, nie im Repository):
- Cache: ``SPOTIFY_CACHE`` → sonst ``<workspace>/concertify/.cache``
- Zugangsdaten: ``SPOTIFY_CLIENT_ID``/``SPOTIFY_CLIENT_SECRET`` (Umgebung)
  → sonst Concertify-``.env`` (Pfad per ``CONCERTIFY_ENV`` überschreibbar)

Hinweis fürs Handy (Termux): Der Cache liegt am PC — dort muss die Datei einen
eigenen Weg nehmen (gleiches Muster wie statsfm.json); am PC läuft der Dienst
sofort.
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

API_BASIS = "https://api.spotify.com/v1"
TOKEN_URL = "https://accounts.spotify.com/api/token"
TIMEOUT_S = 10.0
TOKEN_PUFFER_S = 60
MAX_PLAYLISTS = 60
STANDARD_LIEDER = 25
MAX_LIEDER = 50

# abruf(url, token, params) -> {"status": int, "daten": dict|None, "fehler": str}
AbrufFn = Callable[[str, str, Optional[Dict[str, Any]]], Dict[str, Any]]
# senden(methode, url, token, payload) -> {"status": int, "daten": dict|None, "fehler": str}
SendenFn = Callable[[str, str, str, Optional[Dict[str, Any]]], Dict[str, Any]]
# refresher(client_id, client_secret, refresh_token) -> {"status": int, "daten": dict|None, "fehler": str}
RefreshFn = Callable[[str, str, str], Dict[str, Any]]

_PLAYLIST_ID = re.compile(r"^[A-Za-z0-9]{22}$")
_TRACK_URI = re.compile(r"^spotify:track:[A-Za-z0-9]{22}$")
MAX_SCHREIB_TRACKS = 50


# ── Pfade & Geheimnisse (lokal, nie im Repository) ──────────────────────────

def _concertify_pfad() -> Optional[Path]:
    aus_env = os.environ.get("CONCERTIFY_ENV", "").strip()
    if aus_env:
        pfad = Path(aus_env)
        return pfad if pfad.is_file() else None
    # backend/app/services/spotify_service.py -> 02_Softwareentwicklung_IT/concertify/.env
    pfad = Path(__file__).resolve().parents[4] / "concertify" / ".env"
    return pfad if pfad.is_file() else None


def _standard_cache_pfad() -> Path:
    """Concertifys Cache im Standard-Layout (02_Softwareentwicklung_IT/concertify/.cache)."""
    # backend/app/services/spotify_service.py -> 02_Softwareentwicklung_IT/concertify/.cache
    return Path(__file__).resolve().parents[4] / "concertify" / ".cache"


def cache_pfad() -> Optional[Path]:
    """Der spotipy-Token-Cache — SPOTIFY_CACHE oder Concertifys .cache."""
    aus_env = os.environ.get("SPOTIFY_CACHE", "").strip()
    if aus_env:
        pfad = Path(aus_env)
        return pfad if pfad.is_file() else None
    pfad = _standard_cache_pfad()
    return pfad if pfad.is_file() else None


def _feld_aus_env_datei(pfad: Optional[Path], feld: str) -> str:
    if pfad is None or not pfad.is_file():
        return ""
    try:
        for zeile in pfad.read_text(encoding="utf-8", errors="replace").splitlines():
            if zeile.strip().startswith(feld + "="):
                return zeile.strip().split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        return ""
    return ""


def _zugangsdaten() -> Tuple[str, str]:
    cid = os.environ.get("SPOTIFY_CLIENT_ID", "").strip()
    secret = os.environ.get("SPOTIFY_CLIENT_SECRET", "").strip()
    if cid and secret:
        return cid, secret
    env = _concertify_pfad()
    return (_feld_aus_env_datei(env, "SPOTIFY_CLIENT_ID"),
            _feld_aus_env_datei(env, "SPOTIFY_CLIENT_SECRET"))


# ── Transporte (einspielbar für die Tests) ──────────────────────────────────

def _echter_abruf(url: str, token: str, params: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    try:
        antwort = httpx.get(url, headers={"Authorization": "Bearer " + token},
                            params=params or None, timeout=TIMEOUT_S)
    except httpx.TimeoutException:
        return {"status": 0, "daten": None, "fehler": "Spotify antwortet nicht (Zeitüberschreitung)."}
    except httpx.HTTPError as e:  # noqa: BLE001
        return {"status": 0, "daten": None, "fehler": f"Spotify nicht erreichbar ({type(e).__name__})."}
    daten = None
    try:
        daten = antwort.json()
    except ValueError:
        daten = None
    return {"status": antwort.status_code, "daten": daten, "fehler": ""}


def _echter_senden(
    methode: str,
    url: str,
    token: str,
    payload: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    try:
        antwort = httpx.request(
            methode.upper(),
            url,
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
            json=payload,
            timeout=TIMEOUT_S,
        )
    except httpx.TimeoutException:
        return {"status": 0, "daten": None, "fehler": "Spotify antwortet nicht (Zeitüberschreitung)."}
    except httpx.HTTPError as e:  # noqa: BLE001
        return {"status": 0, "daten": None, "fehler": f"Spotify nicht erreichbar ({type(e).__name__})."}
    daten = None
    try:
        daten = antwort.json()
    except ValueError:
        daten = None
    return {"status": antwort.status_code, "daten": daten, "fehler": ""}


def _echter_refresher(client_id: str, client_secret: str, refresh_token: str) -> Dict[str, Any]:
    try:
        antwort = httpx.post(TOKEN_URL, auth=(client_id, client_secret),
                             data={"grant_type": "refresh_token", "refresh_token": refresh_token},
                             timeout=TIMEOUT_S)
    except httpx.HTTPError as e:  # noqa: BLE001
        return {"status": 0, "daten": None, "fehler": f"Token-Erneuerung nicht erreichbar ({type(e).__name__})."}
    daten = None
    try:
        daten = antwort.json()
    except ValueError:
        daten = None
    return {"status": antwort.status_code, "daten": daten, "fehler": ""}


def _cache_schreiben(pfad: Path, daten: Dict[str, Any]) -> None:
    """Cache im spotipy-Format aktualisieren (atomar), Rechte beibehalten."""
    try:
        roh = json.dumps(daten)
        temp = pfad.with_suffix(".tmp")
        temp.write_text(roh, encoding="utf-8")
        try:
            os.chmod(temp, 0o600)
        except OSError:
            pass
        os.replace(temp, pfad)
    except OSError as e:
        logger.warning("Spotify: Cache nicht schreibbar (%s)", type(e).__name__)


# ── Token ───────────────────────────────────────────────────────────────────

def token_bereitstellen(*, refresher: Optional[RefreshFn] = None,
                        erneuern_erzwingen: bool = False) -> Dict[str, Any]:
    """Gültigen Access-Token besorgen (Cache → ggf. Refresh). Wirft nie."""
    pfad = cache_pfad()
    if pfad is None:
        return {"ok": False, "fehler": ("Kein Spotify-Login gefunden — bitte in Concertify "
                                        "einmal anmelden (Cache-Datei fehlt).")}
    try:
        cache = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": False, "fehler": "Der Spotify-Login-Cache ist nicht lesbar."}
    token = str(cache.get("access_token") or "")
    ablauf = cache.get("expires_at")
    gueltig = (isinstance(ablauf, (int, float)) and time.time() < float(ablauf) - TOKEN_PUFFER_S)
    if token and gueltig and not erneuern_erzwingen:
        return {"ok": True, "fehler": "", "token": token}

    client_id, client_secret = _zugangsdaten()
    if not (client_id and client_secret):
        return {"ok": False, "fehler": ("Spotify-Zugangsdaten fehlen (SPOTIFY_CLIENT_ID/SECRET "
                                        "oder Concertify-.env).")}
    erneuern = refresher or _echter_refresher
    ergebnis = erneuern(client_id, client_secret, str(cache.get("refresh_token") or ""))
    if ergebnis.get("status") != 200 or not isinstance(ergebnis.get("daten"), dict):
        return {"ok": False, "fehler": ("Der Spotify-Login ließ sich nicht erneuern — "
                                        "bitte Concertify einmal neu starten.")}
    daten = ergebnis["daten"]
    neu = dict(cache)
    neu["access_token"] = daten.get("access_token")
    neu["expires_in"] = daten.get("expires_in", 3600)
    neu["expires_at"] = int(time.time() + int(daten.get("expires_in", 3600)))
    if daten.get("refresh_token"):
        neu["refresh_token"] = daten["refresh_token"]
    neu.setdefault("token_type", "Bearer")
    _cache_schreiben(pfad, neu)
    return {"ok": True, "fehler": "", "token": str(neu["access_token"])}


def _api_mit_token(token: str, url: str, *, abruf: Optional[AbrufFn],
                   refresher: Optional[RefreshFn], params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """EIN API-Abruf; bei 401 genau einmal mit frischem Token wiederholen."""
    holen = abruf or _echter_abruf
    ergebnis = holen(url, token, params)
    if ergebnis.get("status") == 401:
        frisch = token_bereitstellen(refresher=refresher, erneuern_erzwingen=True)
        if frisch.get("ok"):
            ergebnis = holen(url, str(frisch["token"]), params)
    return ergebnis


# ── Playlists ───────────────────────────────────────────────────────────────

def _playlist_kuerzen(p: Dict[str, Any]) -> Dict[str, Any]:
    besitzer = p.get("owner") or {}
    # Feldname tolerant: neuere API liefert die Anzahl unter items.total, ältere unter tracks.total.
    anzahl_behaelter = p.get("tracks") or {}
    if not anzahl_behaelter:
        anzahl_behaelter = p.get("items") or {}
    if not isinstance(anzahl_behaelter, dict):
        anzahl_behaelter = {}
    return {
        "id": str(p.get("id") or ""),
        "name": str(p.get("name") or "(ohne Namen)"),
        "oeffentlich": bool(p.get("public")),
        "besitzer": str(besitzer.get("display_name") or ""),
        "lieder_anzahl": int(anzahl_behaelter.get("total") or 0),
    }


def playlists_holen(*, abruf: Optional[AbrufFn] = None, refresher: Optional[RefreshFn] = None,
                    max_playlists: int = MAX_PLAYLISTS) -> Dict[str, Any]:
    """Alle eigenen Playlists (max. ``max_playlists``). Wirft nie."""
    token_daten = token_bereitstellen(refresher=refresher)
    if not token_daten.get("ok"):
        return {"ok": False, "fehler": token_daten.get("fehler"), "playlists": []}
    grenze = max(1, min(int(max_playlists or MAX_PLAYLISTS), 200))
    url = f"{API_BASIS}/me/playlists?limit=50"
    alle: List[Dict[str, Any]] = []
    gesamt_gesamt = 0
    while url and len(alle) < grenze:
        ergebnis = _api_mit_token(str(token_daten["token"]), url, abruf=abruf, refresher=refresher)
        if ergebnis.get("status") != 200 or not isinstance(ergebnis.get("daten"), dict):
            if not alle:
                return {"ok": False, "fehler": _fehlertext(ergebnis), "playlists": []}
            break
        daten = ergebnis["daten"]
        if not gesamt_gesamt:
            try:
                gesamt_gesamt = int(daten.get("total") or 0)
            except (TypeError, ValueError):
                gesamt_gesamt = 0
        for p in (daten.get("items") or []):
            if isinstance(p, dict) and p.get("id"):
                alle.append(_playlist_kuerzen(p))
        url = str(daten.get("next") or "")
    return {"ok": True, "fehler": "", "playlists": alle[:grenze],
            "gesamt": gesamt_gesamt or len(alle)}


def _fehlertext(ergebnis: Dict[str, Any]) -> str:
    status = int(ergebnis.get("status") or 0)
    if ergebnis.get("fehler"):
        return str(ergebnis["fehler"])
    if status == 401 or status == 403:
        return "Spotify hat den Zugang abgelehnt (bitte Concertify einmal neu anmelden)."
    if status == 429:
        return "Spotify drosselt gerade (zu viele Anfragen) – gleich nochmal."
    if status == 404:
        return "Spotify kennt das nicht (Playlist gelöscht?)."
    return f"Spotify antwortet mit Fehlercode {status}."


def playlist_lieder(name_oder_id: str, *, abruf: Optional[AbrufFn] = None,
                    refresher: Optional[RefreshFn] = None,
                    max_lieder: int = STANDARD_LIEDER) -> Dict[str, Any]:
    """Lieder EINER Playlist (Name oder ID). Wirft nie."""
    gesucht = str(name_oder_id or "").strip()
    if not gesucht:
        return {"ok": False, "fehler": "Bitte den Playlist-Namen nennen.", "lieder": []}
    token_daten = token_bereitstellen(refresher=refresher)
    if not token_daten.get("ok"):
        return {"ok": False, "fehler": token_daten.get("fehler"), "lieder": []}
    token = str(token_daten["token"])

    playlist_id, playlist_name, aehnliche = "", "", []
    if _PLAYLIST_ID.match(gesucht):
        playlist_id, playlist_name = gesucht, gesucht
    else:
        liste = playlists_holen(abruf=abruf, refresher=refresher)
        if not liste.get("ok"):
            return {"ok": False, "fehler": liste.get("fehler"), "lieder": []}
        begriff = gesucht.casefold()
        exakt = [p for p in liste["playlists"] if p["name"].casefold() == begriff]
        teil = [p for p in liste["playlists"] if begriff in p["name"].casefold()]
        treffer = exakt or teil
        if not treffer:
            return {"ok": False, "fehler": f"Keine Playlist mit ‚{gesucht}' gefunden.", "lieder": []}
        playlist_id, playlist_name = treffer[0]["id"], treffer[0]["name"]
        aehnliche = [p["name"] for p in treffer[1:5]]

    grenze = max(1, min(int(max_lieder or STANDARD_LIEDER), MAX_LIEDER))
    # Spotify hat 2025 den Playlist-Song-Endpoint migriert: /items ist der neue
    # Weg (Live-Befund 11.12.2026: /tracks antwortet 403 Forbidden, /items 200);
    # /tracks bleibt als Rückfall für ältere Umgebungen.
    varianten = [f"{API_BASIS}/playlists/{playlist_id}/items?limit=50",
                 f"{API_BASIS}/playlists/{playlist_id}/tracks?limit=50"]
    url = varianten.pop(0)
    lieder: List[Dict[str, str]] = []
    while url and len(lieder) < grenze:
        ergebnis = _api_mit_token(token, url, abruf=abruf, refresher=refresher)
        if ergebnis.get("status") in (403, 404) and varianten:
            url = varianten.pop(0)
            continue
        if ergebnis.get("status") != 200 or not isinstance(ergebnis.get("daten"), dict):
            if not lieder:
                return {"ok": False, "fehler": _fehlertext(ergebnis), "lieder": []}
            break
        daten = ergebnis["daten"]
        for eintrag in (daten.get("items") or []):
            if not isinstance(eintrag, dict):
                continue
            track = eintrag.get("track") or eintrag.get("item") or {}
            if not isinstance(track, dict) or not track.get("name"):
                continue  # lokale Datei/Episode/Podcast
            kuenstler = ", ".join(a.get("name", "") for a in (track.get("artists") or [])
                                  if isinstance(a, dict))
            lieder.append({"titel": str(track["name"]), "kuenstler": kuenstler})
        url = str(daten.get("next") or "")
    return {"ok": True, "fehler": "", "playlist": {"id": playlist_id, "name": playlist_name,
            "aehnliche": aehnliche}, "lieder": lieder[:grenze], "gesamt": len(lieder)}


# ── Deutsche Ausgaben ───────────────────────────────────────────────────────

def playlists_text(daten: Dict[str, Any], max_anzeige: int = 30) -> str:
    if not daten.get("ok"):
        return f"Spotify-Playlists: {daten.get('fehler') or 'unbekannter Fehler'}"
    liste = daten.get("playlists", [])
    if not liste:
        return "Spotify: Keine Playlists gefunden."
    zeilen = [f"Spotify-Playlists ({daten.get('gesamt', len(liste))}):"] 
    for p in liste[:max_anzeige]:
        sicht = "" if p["oeffentlich"] else " (privat)"
        zeilen.append(f"- {p['name']} ({p['lieder_anzahl']} Songs){sicht}")
    if len(liste) > max_anzeige:
        zeilen.append(f"… und {len(liste) - max_anzeige} weitere.")
    return "\n".join(zeilen)


def playlist_text(daten: Dict[str, Any], max_anzeige: int = STANDARD_LIEDER) -> str:
    if not daten.get("ok"):
        return f"Spotify-Playlist: {daten.get('fehler') or 'unbekannter Fehler'}"
    p = daten.get("playlist") or {}
    zeilen = [f"Playlist ‚{p.get('name')}‘ ({daten.get('gesamt', 0)} Songs"
              + (", gekürzt" if daten.get("gesamt", 0) > len(daten.get("lieder", [])) else "") + "):"]
    for i, l in enumerate(daten.get("lieder", [])[:max_anzeige], start=1):
        kuenstler = f" – {l['kuenstler']}" if l["kuenstler"] else ""
        zeilen.append(f"{i}. {l['titel']}{kuenstler}")
    if not daten.get("lieder"):
        zeilen.append("(Die Playlist ist leer oder hat nur Nicht-Musik-Einträge.)")
    if p.get("aehnliche"):
        zeilen.append("(Ähnliche Playlists: " + ", ".join(p["aehnliche"]) + ")")
    return "\n".join(zeilen)


# ── Schreiben mit Bestätigungspflicht (02.01.2027, Issue #68 Teil 3) ────────


def _api_senden_mit_token(
    methode: str,
    token: str,
    url: str,
    payload: Optional[Dict[str, Any]],
    *,
    senden: Optional[SendenFn],
    refresher: Optional[RefreshFn],
) -> Dict[str, Any]:
    """EIN schreibender API-Aufruf; bei 401 genau einmal mit frischem Token wiederholen."""
    schicken = senden or _echter_senden
    ergebnis = schicken(methode, url, token, payload)
    if ergebnis.get("status") == 401:
        frisch = token_bereitstellen(refresher=refresher, erneuern_erzwingen=True)
        if frisch.get("ok"):
            ergebnis = schicken(methode, url, str(frisch["token"]), payload)
    return ergebnis


def _schreib_fehlertext(ergebnis: Dict[str, Any]) -> str:
    status = int(ergebnis.get("status") or 0)
    if ergebnis.get("fehler"):
        return str(ergebnis["fehler"])
    if status == 403:
        return ("Spotify lehnt Schreibzugriff ab — bitte in Concertify einmal mit "
                "Playlist-Schreibrechten (playlist-modify-private/public) neu anmelden.")
    return _fehlertext(ergebnis)


def schreib_scope_vorhanden() -> Dict[str, Any]:
    """Prüft rein lesend, ob im lokalen Cache ein Playlist-Schreibscope steht."""
    pfad = cache_pfad()
    if pfad is None:
        return {"ok": False, "schreibrecht": False, "scopes": [], "hinweis": "Spotify-Cache fehlt."}
    try:
        cache = json.loads(pfad.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"ok": False, "schreibrecht": False, "scopes": [], "hinweis": "Spotify-Cache nicht lesbar."}
    scopes = [s for s in str(cache.get("scope") or "").split() if s]
    hat_recht = ("playlist-modify-private" in scopes) or ("playlist-modify-public" in scopes)
    return {"ok": True, "schreibrecht": hat_recht, "scopes": scopes, "hinweis": ""}


def track_suchen(
    anfrage: str,
    *,
    abruf: Optional[AbrufFn] = None,
    refresher: Optional[RefreshFn] = None,
    limit: int = 5,
) -> Dict[str, Any]:
    """Sucht Tracks bei Spotify (rein lesend), um URIs vor einer Bestätigung zu ermitteln."""
    q = " ".join(str(anfrage or "").strip().split())
    if len(q) < 2:
        return {"ok": False, "fehler": "Bitte mindestens 2 Zeichen für die Songsuche angeben.", "tracks": []}
    token_daten = token_bereitstellen(refresher=refresher)
    if not token_daten.get("ok"):
        return {"ok": False, "fehler": token_daten.get("fehler"), "tracks": []}
    n = max(1, min(int(limit or 5), 10))
    ergebnis = _api_mit_token(
        str(token_daten["token"]),
        f"{API_BASIS}/search",
        abruf=abruf,
        refresher=refresher,
        params={"q": q, "type": "track", "limit": n},
    )
    if ergebnis.get("status") != 200 or not isinstance(ergebnis.get("daten"), dict):
        return {"ok": False, "fehler": _fehlertext(ergebnis), "tracks": []}
    items = ((ergebnis["daten"].get("tracks") or {}).get("items")) or []
    tracks: List[Dict[str, str]] = []
    for t in items:
        if not isinstance(t, dict) or not t.get("uri") or not t.get("name"):
            continue
        kuenstler = ", ".join(a.get("name", "") for a in (t.get("artists") or []) if isinstance(a, dict))
        tracks.append({"uri": str(t["uri"]), "titel": str(t["name"]), "kuenstler": kuenstler})
    return {"ok": True, "fehler": "", "tracks": tracks}


def playlist_erstellen(
    name: str,
    *,
    beschreibung: str = "",
    oeffentlich: bool = False,
    bestaetigt: bool = False,
    abruf: Optional[AbrufFn] = None,
    senden: Optional[SendenFn] = None,
    refresher: Optional[RefreshFn] = None,
) -> Dict[str, Any]:
    """Erstellt eine Spotify-Playlist — ohne ``bestaetigt=True`` nur Vorschau, kein API-Schreibaufruf."""
    sauber_name = " ".join(str(name or "").strip().split())
    if not sauber_name or len(sauber_name) > 100:
        return {"ok": False, "status": "ungueltig", "fehler": "Playlist-Name muss 1 bis 100 Zeichen lang sein."}
    sauber_beschr = " ".join(str(beschreibung or "").strip().split())[:300]
    vorschau = {
        "aktion": "erstellen",
        "name": sauber_name,
        "beschreibung": sauber_beschr,
        "oeffentlich": bool(oeffentlich),
    }
    if not bestaetigt:
        return {
            "ok": True,
            "status": "bestaetigung_noetig",
            "vorschau": vorschau,
            "hinweis": (
                f"Bestätigung nötig: Neue {'öffentliche' if oeffentlich else 'private'} "
                f"Spotify-Playlist „{sauber_name}“ anlegen? Erst nach deinem Ja ausführen."
            ),
        }

    token_daten = token_bereitstellen(refresher=refresher)
    if not token_daten.get("ok"):
        return {"ok": False, "status": "fehler", "fehler": token_daten.get("fehler")}
    token = str(token_daten["token"])

    ich = _api_mit_token(token, f"{API_BASIS}/me", abruf=abruf, refresher=refresher)
    if ich.get("status") != 200 or not isinstance(ich.get("daten"), dict) or not ich["daten"].get("id"):
        return {"ok": False, "status": "fehler", "fehler": _schreib_fehlertext(ich)}
    user_id = str(ich["daten"]["id"])

    payload = {"name": sauber_name, "description": sauber_beschr, "public": bool(oeffentlich)}
    erg = _api_senden_mit_token(
        "POST",
        token,
        f"{API_BASIS}/users/{user_id}/playlists",
        payload,
        senden=senden,
        refresher=refresher,
    )
    if erg.get("status") not in (200, 201) or not isinstance(erg.get("daten"), dict):
        return {"ok": False, "status": "fehler", "fehler": _schreib_fehlertext(erg)}
    d = erg["daten"]
    ext = d.get("external_urls") if isinstance(d.get("external_urls"), dict) else {}
    return {
        "ok": True,
        "status": "erstellt",
        "playlist": {
            "id": str(d.get("id") or ""),
            "name": str(d.get("name") or sauber_name),
            "oeffentlich": bool(d.get("public")),
            "url": str(ext.get("spotify") or ""),
        },
    }


def playlist_tracks_aendern(
    playlist_name_oder_id: str,
    aktion: str,
    track_uris: List[str],
    *,
    bestaetigt: bool = False,
    abruf: Optional[AbrufFn] = None,
    senden: Optional[SendenFn] = None,
    refresher: Optional[RefreshFn] = None,
) -> Dict[str, Any]:
    """Fügt Tracks hinzu oder entfernt sie — ohne ``bestaetigt=True`` nur Vorschau, kein Schreibaufruf."""
    art = str(aktion or "").strip().lower()
    if art not in ("hinzufuegen", "entfernen"):
        return {"ok": False, "status": "ungueltig", "fehler": "Erlaubte Aktionen: hinzufuegen oder entfernen."}
    ziel = str(playlist_name_oder_id or "").strip()
    if not ziel:
        return {"ok": False, "status": "ungueltig", "fehler": "Bitte Playlist-Name oder -ID angeben."}
    if not isinstance(track_uris, list) or not track_uris:
        return {"ok": False, "status": "ungueltig", "fehler": "Mindestens eine gültige Spotify-Track-URI nötig."}
    if len(track_uris) > MAX_SCHREIB_TRACKS:
        return {"ok": False, "status": "ungueltig", "fehler": f"Höchstens {MAX_SCHREIB_TRACKS} Tracks je Änderung."}

    saubere_uris: List[str] = []
    for u in track_uris:
        s = str(u or "").strip()
        if not _TRACK_URI.match(s):
            return {"ok": False, "status": "ungueltig", "fehler": f"Ungültige Spotify-Track-URI: {s}"}
        saubere_uris.append(s)

    if not bestaetigt:
        wort = "hinzufügen" if art == "hinzufuegen" else "entfernen"
        return {
            "ok": True,
            "status": "bestaetigung_noetig",
            "vorschau": {
                "aktion": art,
                "playlist": ziel,
                "anzahl_tracks": len(saubere_uris),
                "track_uris": saubere_uris,
            },
            "hinweis": (
                f"Bestätigung nötig: {len(saubere_uris)} Track(s) in Playlist „{ziel}“ {wort}? "
                "Erst nach deinem Ja ausführen."
            ),
        }

    token_daten = token_bereitstellen(refresher=refresher)
    if not token_daten.get("ok"):
        return {"ok": False, "status": "fehler", "fehler": token_daten.get("fehler")}
    token = str(token_daten["token"])

    if _PLAYLIST_ID.match(ziel):
        playlist_id, playlist_name = ziel, ziel
    else:
        liste = playlists_holen(abruf=abruf, refresher=refresher)
        if not liste.get("ok"):
            return {"ok": False, "status": "fehler", "fehler": liste.get("fehler")}
        begriff = ziel.casefold()
        exakt = [p for p in liste["playlists"] if p["name"].casefold() == begriff]
        teil = [p for p in liste["playlists"] if begriff in p["name"].casefold()]
        treffer = exakt or teil
        if not treffer:
            return {"ok": False, "status": "fehler", "fehler": f"Keine Playlist mit ‚{ziel}‘ gefunden."}
        playlist_id, playlist_name = treffer[0]["id"], treffer[0]["name"]

    if art == "hinzufuegen":
        varianten = [
            ("POST", f"{API_BASIS}/playlists/{playlist_id}/items", {"uris": saubere_uris}),
            ("POST", f"{API_BASIS}/playlists/{playlist_id}/tracks", {"uris": saubere_uris}),
        ]
    else:
        varianten = [
            ("DELETE", f"{API_BASIS}/playlists/{playlist_id}/items", {"items": [{"uri": u} for u in saubere_uris]}),
            ("DELETE", f"{API_BASIS}/playlists/{playlist_id}/tracks", {"tracks": [{"uri": u} for u in saubere_uris]}),
        ]

    erg: Dict[str, Any] = {"status": 0, "daten": None, "fehler": "Unbekannter Fehler."}
    for idx, (methode, url, payload) in enumerate(varianten):
        erg = _api_senden_mit_token(methode, token, url, payload, senden=senden, refresher=refresher)
        if erg.get("status") in (200, 201):
            return {
                "ok": True,
                "status": "geaendert",
                "aktion": art,
                "playlist": {"id": playlist_id, "name": playlist_name},
                "anzahl_tracks": len(saubere_uris),
            }
        if erg.get("status") not in (403, 404) or idx == len(varianten) - 1:
            break
    return {"ok": False, "status": "fehler", "fehler": _schreib_fehlertext(erg)}
