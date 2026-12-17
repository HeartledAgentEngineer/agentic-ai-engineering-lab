"""Hermes-Bruecke: Claude Code <-> Hermes Agent (lokaler API-Server).

Spricht den Hermes-API-Server an (Standard http://127.0.0.1:8642) und kann
- die juengsten Hermes-Sitzungen auflisten        (sitzungen)
- eine Nachricht in eine bestehende Sitzung senden (senden <id> "text" | stdin)
- die letzten Nachrichten einer Sitzung lesen      (lesen <id> [anzahl])

Der API-Schluessel wird zur Laufzeit aus der Hermes-.env gelesen und nie
ausgegeben. Nur Code-Themen austauschen - keine privaten Inhalte, denn alles,
was hier ausgegeben wird, landet im Claude-Kontext.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

BASIS = os.environ.get("HERMES_API_URL", "http://127.0.0.1:8642").rstrip("/")
ENV_DATEIEN = [
    Path(os.environ.get("LOCALAPPDATA", "")) / "hermes" / ".env",
    Path.home() / ".hermes" / ".env",
]


def schluessel() -> str:
    if os.environ.get("API_SERVER_KEY"):
        return os.environ["API_SERVER_KEY"]
    for datei in ENV_DATEIEN:
        if datei.is_file():
            for zeile in datei.read_text(encoding="utf-8", errors="ignore").splitlines():
                if zeile.startswith("API_SERVER_KEY="):
                    return zeile.split("=", 1)[1].strip().strip('"').strip("'")
    sys.exit("FEHLER: API_SERVER_KEY nicht gefunden.")


def anfrage(methode: str, pfad: str, daten: dict | None = None, timeout: int = 900) -> dict:
    koerper = json.dumps(daten).encode() if daten is not None else None
    req = urllib.request.Request(
        BASIS + pfad, data=koerper, method=methode,
        headers={"Authorization": f"Bearer {schluessel()}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as antwort:
            return json.loads(antwort.read().decode("utf-8"))
    except urllib.error.HTTPError as fehler:
        sys.exit(f"FEHLER: HTTP {fehler.code} {fehler.read().decode('utf-8', 'ignore')[:300]}")


def sitzungen(anzahl: int = 8) -> None:
    daten = anfrage("GET", f"/api/sessions?limit={anzahl}", timeout=30)
    liste = daten.get("data") or daten.get("sessions") or daten
    for s in liste:
        print(f"{s.get('id', '?')}  | {s.get('source', '?'):<10} | "
              f"{str(s.get('last_active') or s.get('updated_at') or '')[:19]} | {s.get('title') or '(ohne Titel)'}")


def senden(sitzung: str, text: str) -> None:
    daten = anfrage("POST", f"/api/sessions/{sitzung}/chat", {"message": text})
    print((daten.get("message") or {}).get("content", json.dumps(daten)[:2000]))


def lesen(sitzung: str, anzahl: int = 6) -> None:
    daten = anfrage("GET", f"/api/sessions/{sitzung}/messages", timeout=30)
    liste = daten.get("data") or daten.get("messages") or daten
    for m in liste[-anzahl:]:
        inhalt = m.get("content") if isinstance(m.get("content"), str) else json.dumps(m.get("content"))
        print(f"--- [{m.get('role')}]\n{(inhalt or '')[:1500]}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    befehl = sys.argv[1] if len(sys.argv) > 1 else "sitzungen"
    if befehl == "sitzungen":
        sitzungen(int(sys.argv[2]) if len(sys.argv) > 2 else 8)
    elif befehl == "senden":
        senden(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else sys.stdin.read())
    elif befehl == "lesen":
        lesen(sys.argv[2], int(sys.argv[3]) if len(sys.argv) > 3 else 6)
    else:
        sys.exit(f"Unbekannter Befehl: {befehl}")
