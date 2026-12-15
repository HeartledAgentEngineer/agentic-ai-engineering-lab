"""Geschützter lokaler HTTP-API-Server für OrbitDesk Mobile & Touch-Wisch-UI (Meilenstein M4a).

Sicherheits- und Datenschutzgrenzen (fail-closed, Plan M4 Fassung 3):
- Bindung standardmäßig `127.0.0.1`; `0.0.0.0`, `::`, unnormalisierte Unspecified-Formen und
  öffentliche IP-Adressen werden grundsätzlich abgelehnt. Erlaubt sind ausschließlich Loopback
  (`127.0.0.1`, `::1`, `localhost`) oder eine explizite private/VPN-Einzel-IP (RFC 1918,
  Tailscale `100.64.0.0/10`, IPv6 ULA).
- Kein Dateisystem-Serving: ausschließlich fest verdrahtete Routen (`/`, `/app.js`, `/leitwarte`, `/leitwarte.js`, `/api/status`,
  `/api/board`, `/api/mcp` (POST, MCP-Allowlist), `/api/orbi/frage` (POST), `/api/orbi/verlauf`, `/api/orbi/hinweise`, `/api/entscheidungen`, `/api/entscheidungen/<id>/antworten`, `/api/entscheidungen/<id>/spaeter`).
- Alle `/api/*`-Endpunkte verlangen `Authorization: Bearer <token>` mit konstantzeitigem Vergleich
  (`hmac.compare_digest`), `Host`-Header-Allowlist (DNS-Rebinding-Schutz) und auf `POST` zusätzlich
  `Origin`/`Referer`-Prüfung, `Content-Type: application/json` sowie hartes 8-KB-Body-Limit (`413`).
- Sensible Themen werden auf `/api/entscheidungen` strikt ausgeschlossen (`inkl_sensibel=False`)
  und auf `/api/status` ausschließlich als aggregierte Zahl gemeldet.
- CSP ohne `'unsafe-inline'` für Skripte (`script-src 'self'`).
"""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import re
import secrets
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

from . import chat_inspektor, chat_nachricht, entscheidungen, kaskade, leitwarte_daten, leitwarte_orbi, leitwarte_ui, mcp_server, orbi_proaktiv, mobile_ui, orbi_sortierer, signale, uebersicht_modell as um, zustand

STANDARD_HOST = "127.0.0.1"
STANDARD_PORT = 8765
MAX_BODY_BYTES = 8192

_KARTE_ID_RE = re.compile(r"^[a-f0-9]{32}$")
_ANTWORT_PFAD_RE = re.compile(r"^/api/entscheidungen/([^/]+)/antworten$")
_SPAETER_PFAD_RE = re.compile(r"^/api/entscheidungen/([^/]+)/spaeter$")
_ERLAUBTE_IPV4_NETZE = (
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("100.64.0.0/10"),  # RFC 6598 / Tailscale VPN
)
_ERLAUBTE_IPV6_NETZE = (
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),  # IPv6 Unique Local (ULA)
)

_CSP_HEADER = (
    "default-src 'self'; "
    "style-src 'unsafe-inline'; "
    "script-src 'self'; "
    "connect-src 'self'; "
    "frame-ancestors 'none'"
)


class MobileServerFehler(Exception):
    """Konfigurations-, Host- oder Token-Fehler des lokalen OrbitDesk-Webservers."""


def token_datei() -> Path:
    return signale.daten_ordner() / "mobile-token.json"


def host_pruefen(host: str) -> str:
    """Normalisiert und prüft die Bind-Adresse; erlaubt nur Loopback oder private/VPN-Einzel-IP."""
    if not isinstance(host, str) or not host.strip():
        raise MobileServerFehler("Host darf nicht leer sein.")
    roh = host.strip()
    if roh.lower() == "localhost":
        return "127.0.0.1"
    if roh.startswith("[") and roh.endswith("]"):
        roh = roh[1:-1]
    try:
        ip = ipaddress.ip_address(roh)
    except ValueError as fehler:
        raise MobileServerFehler(
            "Nur Loopback (127.0.0.1 / ::1 / localhost) oder eine explizite private/VPN-IP ist erlaubt."
        ) from fehler
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.ipv4_mapped is not None:
            raise MobileServerFehler("IPv4-gemappte IPv6-Adressen sind gesperrt.")
        if any(ip in netz for netz in _ERLAUBTE_IPV6_NETZE):
            return str(ip)
        raise MobileServerFehler("Nur Loopback (::1) oder private ULA-Adressen (fc00::/7) sind erlaubt.")
    if any(ip in netz for netz in _ERLAUBTE_IPV4_NETZE):
        return str(ip)
    raise MobileServerFehler("Nur Loopback (127.0.0.1) oder explizite private/VPN-IPs sind erlaubt.")


def token_laden_oder_erzeugen(pfad: Path | None = None) -> str:
    """Liest das 256-Bit-Zugriffs-Token oder legt es atomar mit 0o600 an."""
    ziel = pfad if pfad is not None else token_datei()
    with zustand.sperre():
        if ziel.exists():
            try:
                daten = json.loads(ziel.read_text(encoding="utf-8"))
                tok = daten.get("token") if isinstance(daten, dict) else None
                if isinstance(tok, str) and len(tok) >= 32:
                    return tok
            except (OSError, json.JSONDecodeError):
                pass
        neu = secrets.token_urlsafe(32)
        entscheidungen.atomar_schreiben(ziel, json.dumps({"token": neu}, ensure_ascii=False, indent=2) + "\n")
        try:
            os.chmod(ziel, 0o600)
        except OSError:
            pass
        return neu


def status_zusammenfassung(*, entscheidungen_pfad: Path | None = None) -> dict[str, Any]:
    """Liefert eine kompakte, datenschutzsichere Statusübersicht ohne sensible Inhalte oder Chat-IDs."""
    try:
        snap = um.aufnehmen()
        kontingente = [
            {
                "name": k.name,
                "fenster": [
                    {
                        "name": f.fenster,
                        "prozent": f.prozent,
                        "bekannt": f.bekannt,
                        "reset": f.reset,
                    }
                    for f in k.balken
                ],
                "fehler": k.fehler or "",
            }
            for k in snap.abos
        ]
        themen = [
            {
                "thema": z.thema,
                "master": z.master,
                "besitz": z.besitz,
                "aktivitaet": z.aktivitaet,
                "status": z.aktivitaet,
                "auto": z.auto,
            }
            for z in snap.themen
            if not chat_inspektor.ist_sensibles_thema(z.thema)
        ]
        datenschutz_anzahl = len(snap.themen) - len(themen)
        lage = snap.lage or "unbekannt"
        automatik = snap.automatik
    except Exception:  # noqa: BLE001 - robuste Fallback-Struktur
        kontingente = []
        themen = []
        datenschutz_anzahl = 0
        lage = "unbekannt"
        automatik = None
    try:
        offene = entscheidungen.offene_lesen(inkl_sensibel=False, pfad=entscheidungen_pfad)
    except Exception:  # noqa: BLE001 - robuste Fallback-Struktur
        offene = []
    return {
        "lage": lage,
        "automatik": automatik,
        "kontingente": kontingente,
        "themen": themen,
        "datenschutz_hinweise_anzahl": datenschutz_anzahl,
        "offene_entscheidungen": len(offene),
    }


def _standard_html() -> str:
    return (
        "<!doctype html><html lang='de'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        "<title>OrbitDesk Mobile</title></head>"
        "<body style='background:#1f1e1d;color:#ececec;font-family:system-ui,sans-serif;padding:24px'>"
        "<h1>OrbitDesk Mobile API aktiv</h1>"
        "<p>Authentifizierte API-Endpunkte: <code>/api/status</code> und <code>/api/entscheidungen</code>.</p>"
        "<script src='/app.js'></script></body></html>"
    )


def _standard_js() -> str:
    return "// OrbitDesk Mobile Client (wird in M4b durch die Touch-Wisch-Oberflaeche erweitert)\n"


def _erlaubte_hosts_bauen(host: str, port: int) -> set[str]:
    basis = {host.lower()}
    if host in ("127.0.0.1", "::1"):
        basis.update({"127.0.0.1", "localhost", "[::1]"})
    elif ":" in host:
        basis.add(f"[{host.lower()}]")
    alle = set(basis)
    for h in list(basis):
        alle.add(f"{h}:{port}")
    return alle


_MANIFEST_JSON = json.dumps(
    {
        "name": "OrbitDesk · Hangar-Brücke",
        "short_name": "OrbitDesk",
        "description": "Leitwarte für parallele Agenten-Worktrees, Kontingente und Orbi-Steuerung.",
        "start_url": "/leitwarte",
        "display": "standalone",
        "background_color": "#060912",
        "theme_color": "#070b14",
        "lang": "de",
    },
    ensure_ascii=False,
)


def _standard_prompt_senden(thema: str, text: str) -> dict[str, Any]:
    """Sendet eine kurze 1-Klick- oder Beam-Anweisung an das aktive Thema."""
    sauber_thema = thema.strip().lower()
    sauber_text = text.strip()
    if not sauber_thema or not sauber_text:
        raise ValueError("Thema und Text dürfen nicht leer sein.")
    if chat_inspektor.ist_sensibles_thema(sauber_thema):
        raise PermissionError("Sensible Themen sind über die Web-API gesperrt.")
    ergebnis = chat_nachricht.senden(sauber_thema, sauber_text, quelle="OrbitDesk")
    return {"erfolg": bool(ergebnis.ok), "weg": ergebnis.weg, "detail": ergebnis.detail}


def _standard_board_daten(status_fn: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    repo = leitwarte_daten.repo_wurzel()
    status = status_fn()
    return leitwarte_daten.board_daten(
        repo,
        themen_fn=lambda: status.get("themen", []),
        gh_async=True,
        kontingente_fn=lambda: status.get("kontingente", []),
        lage_fn=lambda: str(status.get("lage", "")),
        repos_fn=lambda: leitwarte_daten.repo_staende_lesen(repo),
    )


class OrbitDeskWebServer(ThreadingHTTPServer):
    """Geschützter lokaler ThreadingHTTPServer für OrbitDesk Mobile."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        host: str,
        port: int,
        *,
        token: str,
        entscheidungen_pfad: Path | None = None,
        status_fn: Callable[[], dict[str, Any]] | None = None,
        html_fn: Callable[[], str] | None = None,
        js_fn: Callable[[], str] | None = None,
        zustellen_async: bool = True,
        board_fn: Callable[[], dict[str, Any]] | None = None,
        orbi_frage_fn: Callable[[str], dict[str, Any]] | None = None,
        orbi_verlauf_fn: Callable[[], dict[str, Any]] | None = None,
        hinweise_fn: Callable[[], dict[str, Any]] | None = None,
        prompt_fn: Callable[[str, str], dict[str, Any]] | None = None,
    ) -> None:
        sauber_host = host_pruefen(host)
        if isinstance(port, bool) or not isinstance(port, int) or not (0 <= port <= 65535):
            raise MobileServerFehler("Port muss zwischen 0 und 65535 liegen.")
        if not isinstance(token, str) or len(token) < 32:
            raise MobileServerFehler("Token muss mindestens 32 Zeichen lang sein.")
        self.gebundener_host = sauber_host
        self.token = token
        self.entscheidungen_pfad = entscheidungen_pfad
        self.status_fn = status_fn or (lambda: status_zusammenfassung(entscheidungen_pfad=entscheidungen_pfad))
        self.board_fn = board_fn or (lambda: _standard_board_daten(self.status_fn))
        self.orbi_frage_fn = orbi_frage_fn or leitwarte_orbi.frage
        self.orbi_verlauf_fn = orbi_verlauf_fn or leitwarte_orbi.verlauf
        self.hinweise_fn = hinweise_fn or (lambda: orbi_proaktiv.hinweise())
        self.prompt_fn = prompt_fn or _standard_prompt_senden
        self._einmal_tickets: dict[str, float] = {}
        self._ticket_sperre = threading.Lock()
        self.html_fn = html_fn or mobile_ui.render_html
        self.js_fn = js_fn or mobile_ui.render_js
        self.zustellen_async = zustellen_async
        super().__init__((sauber_host, port), _OrbitDeskHandler)
        effektiver_port = int(self.server_address[1])
        self.erlaubte_hosts = _erlaubte_hosts_bauen(sauber_host, effektiver_port)


class _OrbitDeskHandler(BaseHTTPRequestHandler):
    server: OrbitDeskWebServer
    timeout = 10

    def version_string(self) -> str:
        return "OrbitDesk"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - BaseHTTPRequestHandler-Signatur
        # Niemals Token oder Roh-Header ins Log schreiben
        return

    def _sicherheits_header(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Security-Policy", _CSP_HEADER)

    def _sende_json(self, status: int, daten: dict[str, Any]) -> None:
        roh = json.dumps(daten, ensure_ascii=False).encode("utf-8")
        try:
            self.send_response(status)
            self._sicherheits_header()
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _sende_text(self, status: int, text: str, content_type: str) -> None:
        roh = text.encode("utf-8")
        try:
            self.send_response(status)
            self._sicherheits_header()
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(roh)))
            self.end_headers()
            self.wfile.write(roh)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _host_erlaubt(self) -> bool:
        host_hdr = (self.headers.get("Host") or "").strip().lower()
        return host_hdr in self.server.erlaubte_hosts

    def _bearer_ok(self) -> bool:
        auth = self.headers.get("Authorization") or ""
        if len(auth) < 8 or auth[:7].lower() != "bearer ":
            return False
        geliefert = auth[7:]
        return hmac.compare_digest(geliefert, self.server.token)

    def _origin_ok(self) -> bool:
        host_hdr = (self.headers.get("Host") or "").strip().lower()
        for hdr_name in ("Origin", "Referer"):
            wert = (self.headers.get(hdr_name) or "").strip()
            if not wert:
                continue
            try:
                parsed = urlparse(wert)
            except ValueError:
                return False
            if parsed.scheme not in ("http", "https"):
                return False
            if (parsed.netloc or "").lower() != host_hdr:
                return False
        return True

    def _json_body_lesen(self) -> tuple[dict[str, Any] | None, int | None, str]:
        ctype = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
        if ctype != "application/json":
            return None, HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "Content-Type muss application/json sein."
        clen_raw = self.headers.get("Content-Length")
        if clen_raw is None:
            return None, HTTPStatus.LENGTH_REQUIRED, "Content-Length fehlt."
        try:
            clen = int(clen_raw)
        except ValueError:
            return None, HTTPStatus.BAD_REQUEST, "Ungültiger Content-Length-Header."
        if clen < 0 or clen > MAX_BODY_BYTES:
            return None, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"Body überschreitet {MAX_BODY_BYTES} Bytes."
        daten = self.rfile.read(clen) if clen > 0 else b"{}"
        if len(daten) > MAX_BODY_BYTES:
            return None, HTTPStatus.REQUEST_ENTITY_TOO_LARGE, f"Body überschreitet {MAX_BODY_BYTES} Bytes."
        try:
            obj = json.loads(daten.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None, HTTPStatus.BAD_REQUEST, "Ungültiges JSON."
        if not isinstance(obj, dict):
            return None, HTTPStatus.BAD_REQUEST, "JSON-Body muss ein Objekt sein."
        return obj, None, ""

    def _antwort_zustellen_bg(self, karte: entscheidungen.Entscheidungskarte) -> None:
        def _lauf() -> None:
            try:
                entscheidungen.antwort_zustellen(karte)
            except Exception:  # noqa: BLE001 - Best-Effort im Hintergrund
                pass

        if self.server.zustellen_async:
            threading.Thread(target=_lauf, daemon=True, name="orbitdesk-mobile-zustellung").start()
        else:
            _lauf()

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler
        if not self._host_erlaubt():
            self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Host nicht erlaubt."})
            return
        pfad = urlparse(self.path).path
        if pfad == "/":
            self._sende_text(HTTPStatus.OK, self.server.html_fn(), "text/html; charset=utf-8")
            return
        if pfad == "/leitwarte":
            self._sende_text(HTTPStatus.OK, leitwarte_ui.render_html(), "text/html; charset=utf-8")
            return
        if pfad == "/leitwarte.js":
            self._sende_text(HTTPStatus.OK, leitwarte_ui.render_js(), "application/javascript; charset=utf-8")
            return
        if pfad == "/manifest.webmanifest":
            self._sende_text(HTTPStatus.OK, _MANIFEST_JSON, "application/manifest+json; charset=utf-8")
            return
        if pfad == "/app.js":
            self._sende_text(HTTPStatus.OK, self.server.js_fn(), "application/javascript; charset=utf-8")
            return
        if pfad == "/api/status":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.status_fn())
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Status konnte nicht geladen werden."})
            return
        if pfad == "/api/board":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.board_fn())
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Board konnte nicht geladen werden."})
            return
        if pfad == "/api/orbi/hinweise":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.hinweise_fn())
            except Exception:  # noqa: BLE001
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Hinweise konnten nicht geladen werden."})
            return
        if pfad == "/api/orbi/verlauf":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.orbi_verlauf_fn())
            except Exception:  # noqa: BLE001
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Verlauf konnte nicht geladen werden."})
            return
        if pfad == "/api/entscheidungen":
            if not self._bearer_ok():
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
                return
            try:
                karten = entscheidungen.offene_lesen(inkl_sensibel=False, pfad=self.server.entscheidungen_pfad)
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Karten konnten nicht geladen werden."})
                return
            liste = []
            for k in karten:
                eintrag = k.als_oeffentliches_dict()
                eintrag["kontext_link_sicher"] = entscheidungen.kontext_ref_ist_sicherer_link(k.kontext_ref)
                liste.append(eintrag)
            self._sende_json(HTTPStatus.OK, {"karten": liste})
            return
        self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Route nicht gefunden."})

    def do_POST(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler
        pfad = urlparse(self.path).path
        if pfad == "/api/ticket-einloesen":
            if not self._host_erlaubt():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Host nicht erlaubt."})
                return
            if not self._origin_ok():
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Origin/Referer nicht erlaubt."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            ticket = body.get("ticket")
            if not isinstance(ticket, str) or len(ticket) < 16:
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Ungültiges Einmal-Ticket."})
                return
            jetzt = time.monotonic()
            with self.server._ticket_sperre:
                abgelaufen = [k for k, bis in self.server._einmal_tickets.items() if bis < jetzt]
                for k in abgelaufen:
                    self.server._einmal_tickets.pop(k, None)
                gueltig_bis = self.server._einmal_tickets.pop(ticket, None)
            if gueltig_bis is None or gueltig_bis < jetzt:
                self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Einmal-Ticket ungültig oder abgelaufen."})
                return
            self._sende_json(HTTPStatus.OK, {"token": self.server.token})
            return

        if not self._host_erlaubt():
            self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Host nicht erlaubt."})
            return
        if not self._bearer_ok():
            self._sende_json(HTTPStatus.UNAUTHORIZED, {"fehler": "Nicht autorisiert."})
            return
        if not self._origin_ok():
            self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": "Origin/Referer nicht erlaubt."})
            return

        if pfad == "/api/einmal-ticket":
            jetzt = time.monotonic()
            code = secrets.token_urlsafe(24)
            with self.server._ticket_sperre:
                abgelaufen = [k for k, bis in self.server._einmal_tickets.items() if bis < jetzt]
                for k in abgelaufen:
                    self.server._einmal_tickets.pop(k, None)
                self.server._einmal_tickets[code] = jetzt + 30.0
            self._sende_json(HTTPStatus.OK, {"ticket": code, "gueltig_sekunden": 30})
            return
        m_antw = _ANTWORT_PFAD_RE.match(pfad)
        if m_antw:
            karte_id = m_antw.group(1)
            if not _KARTE_ID_RE.match(karte_id):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Ungültige Karten-ID."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            entscheidung = body.get("entscheidung")
            feedback = body.get("feedback", "")
            if not isinstance(entscheidung, str) or not isinstance(feedback, str):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Felder 'entscheidung' und 'feedback' müssen Texte sein."})
                return
            try:
                karte = entscheidungen.antworten(
                    karte_id,
                    entscheidung.strip().lower(),
                    feedback=feedback,
                    inkl_sensibel=False,
                    pfad=self.server.entscheidungen_pfad,
                )
            except entscheidungen.EntscheidungFehler as fehler:
                msg = str(fehler)
                if "bereits entschieden" in msg:
                    self._sende_json(HTTPStatus.CONFLICT, {"fehler": msg})
                elif "nicht gefunden" in msg:
                    self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": msg})
                else:
                    self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": msg})
                return
            except Exception:  # noqa: BLE001 - saubere 500-Antwort
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Interner Fehler beim Speichern."})
                return
            self._antwort_zustellen_bg(karte)
            self._sende_json(HTTPStatus.OK, {"erfolg": True, "karte": karte.als_oeffentliches_dict()})
            return

        m_sp = _SPAETER_PFAD_RE.match(pfad)
        if m_sp:
            karte_id = m_sp.group(1)
            if not _KARTE_ID_RE.match(karte_id):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Ungültige Karten-ID."})
                return
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            try:
                karte = entscheidungen.spaeter(
                    karte_id,
                    inkl_sensibel=False,
                    pfad=self.server.entscheidungen_pfad,
                )
            except entscheidungen.EntscheidungFehler as fehler:
                msg = str(fehler)
                if "bereits entschieden" in msg:
                    self._sende_json(HTTPStatus.CONFLICT, {"fehler": msg})
                elif "nicht gefunden" in msg:
                    self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": msg})
                else:
                    self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": msg})
                return
            except Exception:  # noqa: BLE001 - saubere 500-Antwort
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Interner Fehler beim Speichern."})
                return
            self._sende_json(HTTPStatus.OK, {"erfolg": True, "karte": karte.als_oeffentliches_dict()})
            return

        if pfad == "/api/mcp":
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            if "id" not in body:   # JSON-RPC-Notification (z. B. notifications/initialized): angenommen, keine Antwort
                self._sende_text(HTTPStatus.ACCEPTED, "", "application/json; charset=utf-8")
                return
            self._sende_json(HTTPStatus.OK, mcp_server.handle_rpc_anfrage(body, erlaubt=mcp_server.FERN_ERLAUBT))
            return
        if pfad == "/api/orbi/frage":
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            text = body.get("text")
            if not isinstance(text, str):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Feld 'text' (string) erforderlich."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.orbi_frage_fn(text))
            except leitwarte_orbi.FrageFehler as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
            except Exception:  # noqa: BLE001 - saubere 500-Antwort statt Verbindungsabbruch
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Orbi konnte nicht antworten."})
            return
        if pfad == "/api/prompt":
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            thema = body.get("thema")
            text = body.get("text")
            if not isinstance(thema, str) or not isinstance(text, str):
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Felder 'thema' und 'text' (string) erforderlich."})
                return
            if len(text.strip()) > 2000:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": "Prompt darf höchstens 2000 Zeichen lang sein."})
                return
            try:
                self._sende_json(HTTPStatus.OK, self.server.prompt_fn(thema, text))
            except PermissionError as fehler:
                self._sende_json(HTTPStatus.FORBIDDEN, {"fehler": str(fehler)})
            except ValueError as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
            except Exception:  # noqa: BLE001 - saubere 500-Antwort
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Prompt konnte nicht gesendet werden."})
            return
        if pfad == "/api/ansage/sortieren":
            body, err_code, err_msg = self._json_body_lesen()
            if err_code is not None or body is None:
                self._sende_json(err_code or HTTPStatus.BAD_REQUEST, {"fehler": err_msg})
                return
            text = body.get("text")
            als_karten = body.get("als_karten", True)
            if not isinstance(text, str) or not isinstance(als_karten, bool):
                self._sende_json(
                    HTTPStatus.BAD_REQUEST,
                    {"fehler": "Felder 'text' (string) und optional 'als_karten' (bool) erforderlich."},
                )
                return
            try:
                vorschlaege = list(orbi_sortierer.sortieren(text, erlaube_sensibel=False))
                antwort: dict[str, Any] = {
                    "erfolg": True,
                    "vorschlaege": [v.als_dict() for v in vorschlaege],
                    "karten": [],
                    "unklar": [v.als_dict() for v in vorschlaege if v.typ == "unklar"],
                }
                if als_karten:
                    abgelegt = orbi_sortierer.als_entscheidungskarten(
                        vorschlaege,
                        erlaube_sensibel=False,
                        pfad=self.server.entscheidungen_pfad,
                    )
                    antwort["karten"] = abgelegt.get("karten", [])
                    antwort["unklar"] = abgelegt.get("unklar", [])
                self._sende_json(HTTPStatus.OK, antwort)
            except (orbi_sortierer.SortierFehler, entscheidungen.EntscheidungFehler) as fehler:
                self._sende_json(HTTPStatus.BAD_REQUEST, {"fehler": str(fehler)})
            except Exception:  # noqa: BLE001 - saubere 500-Antwort
                self._sende_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"fehler": "Sortierung fehlgeschlagen."})
            return

        self._sende_json(HTTPStatus.NOT_FOUND, {"fehler": "Route nicht gefunden."})


def server_erstellen(
    host: str = STANDARD_HOST,
    port: int = STANDARD_PORT,
    *,
    token: str | None = None,
    entscheidungen_pfad: Path | None = None,
    status_fn: Callable[[], dict[str, Any]] | None = None,
    html_fn: Callable[[], str] | None = None,
    js_fn: Callable[[], str] | None = None,
    zustellen_async: bool = True,
    board_fn: Callable[[], dict[str, Any]] | None = None,
    orbi_frage_fn: Callable[[str], dict[str, Any]] | None = None,
    orbi_verlauf_fn: Callable[[], dict[str, Any]] | None = None,
    hinweise_fn: Callable[[], dict[str, Any]] | None = None,
    prompt_fn: Callable[[str, str], dict[str, Any]] | None = None,
) -> OrbitDeskWebServer:
    """Erstellt einen konfigurierten `OrbitDeskWebServer` (startet noch nicht `serve_forever`)."""
    effektiver_token = token if token is not None else token_laden_oder_erzeugen()
    return OrbitDeskWebServer(
        host,
        port,
        token=effektiver_token,
        entscheidungen_pfad=entscheidungen_pfad,
        status_fn=status_fn,
        html_fn=html_fn,
        js_fn=js_fn,
        zustellen_async=zustellen_async,
        board_fn=board_fn,
        orbi_frage_fn=orbi_frage_fn,
        orbi_verlauf_fn=orbi_verlauf_fn,
        hinweise_fn=hinweise_fn,
        prompt_fn=prompt_fn,
    )
