"""Synthetische Tests fuer archiv_erkenntnisse.py (#698 Schritt 3 & 4).

Ausschliesslich erfundene Gespraeche in ``tmp_path``; kein Netz, keine echten Daten.
"""
from __future__ import annotations

import sqlite3

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.services.archiv_erkenntnisse import (
    erkenntnis_entscheiden,
    erkenntnisse_auflisten,
    erkenntnisse_vorschlagen,
    passende_erkenntnisse_suchen,
)


def _beispiel_archiv(tmp_path):
    db = tmp_path / "archiv_index.db"
    con = sqlite3.connect(str(db))
    con.executescript(
        """
        CREATE TABLE gespraeche (
            conversation_id TEXT PRIMARY KEY,
            title TEXT,
            von TEXT,
            bis TEXT
        );
        CREATE TABLE nachrichten (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            conversation_id TEXT NOT NULL,
            role TEXT NOT NULL,
            text TEXT NOT NULL,
            timestamp TEXT
        );
        """
    )
    con.executemany(
        "INSERT INTO gespraeche (conversation_id, title, von, bis) VALUES (?, ?, ?, ?)",
        [
            ("conv-1", "Solaranlage Planung", "2025-05-10", "2025-05-10"),
            ("conv-2", "Solaranlage Wartung", "2025-08-14", "2025-08-14"),
            ("conv-3", "Datenschutz Prinzipien", "2025-09-02", "2025-09-02"),
        ],
    )
    con.executemany(
        "INSERT INTO nachrichten (conversation_id, role, text, timestamp) VALUES (?, ?, ?, ?)",
        [
            ("conv-1", "user", "Ich habe mich entschieden, die Solaranlage zuerst auf dem Gartenhaus zu testen.", "2025-05-10T10:00:00"),
            # KI-Antwort mit Entscheidungs-Signalwort -> DARF NIEMALS als Nutzer-Erkenntnis landen!
            ("conv-1", "assistant", "Ich habe mich entschieden, dir ein fiktives KI-Beispiel zu zeigen.", "2025-05-10T10:01:00"),
            ("conv-2", "user", "Inzwischen läuft die Solaranlage auf dem Gartenhaus stabil seit drei Monaten.", "2025-08-14T11:00:00"),
            ("conv-3", "user", "Mir ist wichtig, dass persönliche Backups immer lokal verschlüsselt bleiben.", "2025-09-02T09:30:00"),
        ],
    )
    con.commit()
    con.close()
    return db


def test_vorschlagen_trennt_ki_und_nutzer_und_laesst_originale_unveraendert(tmp_path):
    db = _beispiel_archiv(tmp_path)

    res = erkenntnisse_vorschlagen(db)
    assert res["status"] == "ok"
    assert res["geprueft_gespraeche"] == 3
    assert res["geprueft_nutzer_nachrichten"] == 3  # KI-Antwort wird nicht mitgezaehlt
    assert res["vorschlaege_neu"] >= 3
    assert res["kosten_usd"] == 0.0

    # Idempotenz: Zweiter Lauf fuegt nichts doppelt hinzu
    res2 = erkenntnisse_vorschlagen(db)
    assert res2["vorschlaege_neu"] == 0

    # Originale unveraendert
    con = sqlite3.connect(str(db))
    assert con.execute("SELECT COUNT(*) FROM nachrichten").fetchone()[0] == 4
    con.close()

    # Alle Eintraege starten als 'vorschlag', enthalten NIE die KI-Antwort und tragen echte nachrichten.id-Zeiger
    vorschlaege = erkenntnisse_auflisten(db, status="vorschlag")
    assert vorschlaege["anzahl"] >= 3
    assert all(e["urheber"] == "nutzer" for e in vorschlaege["eintraege"])
    assert all("fiktives KI-Beispiel" not in e["aussage"] for e in vorschlaege["eintraege"])
    assert all(e["datum"] != "unbekannt" and e["zeiger"]["conversation_id"] for e in vorschlaege["eintraege"])

    # Aufloesbarkeit des Original-Zeigers (nachrichten.id, nicht 0-basierter Zaehlindex):
    # conv-2 liegt hinter der KI-Antwort (id=2) und hat nachrichten.id == 3!
    con = sqlite3.connect(str(db))
    for e in vorschlaege["eintraege"]:
        z = e["zeiger"]
        zeile = con.execute(
            "SELECT role, text FROM nachrichten WHERE conversation_id = ? AND id = ?",
            (z["conversation_id"], z["ordinal"]),
        ).fetchone()
        assert zeile is not None and zeile[0] == "user", f"Zeiger {z} nicht aufloesbar"
    conv2_eintrag = next(e for e in vorschlaege["eintraege"] if e["zeiger"]["conversation_id"] == "conv-2")
    assert conv2_eintrag["zeiger"]["ordinal"] == 3
    con.close()

    # Vor Bestaetigung liefert die gezielte Suche fuer den Agenten 0 Treffer
    vor_ok = passende_erkenntnisse_suchen(db, "Solaranlage Gartenhaus", nur_bestaetigt=True)
    assert vor_ok["anzahl"] == 0


def test_entscheiden_und_gezielte_suche_nur_passende_bestaetigte(tmp_path):
    db = _beispiel_archiv(tmp_path)
    erkenntnisse_vorschlagen(db)
    vorschlaege = erkenntnisse_auflisten(db, status="vorschlag")["eintraege"]

    # Bestaetige die Solaranlage-Entscheidung (conv-1, 2025-05-10) und verwerfe Backups
    solar = [e for e in vorschlaege if e["kategorie"] == "entscheidung" and "Solaranlage" in e["aussage"]]
    backup = [e for e in vorschlaege if "Backups" in e["aussage"]]
    assert solar and backup

    assert erkenntnis_entscheiden(db, solar[0]["id"], "bestaetigt")["ok"] is True
    assert erkenntnis_entscheiden(db, backup[0]["id"], "verworfen")["ok"] is True
    assert erkenntnis_entscheiden(db, solar[0]["id"], "ungueltig")["ok"] is False

    # Gezielte Suche nach Solaranlage findet NUR die bestaetigte Solaranlage-Erkenntnis
    treffer = passende_erkenntnisse_suchen(db, "Was war meine Entscheidung zur Solaranlage?", limit=3)
    assert treffer["anzahl"] == 1
    assert "Solaranlage" in treffer["treffer"][0]["aussage"]
    assert treffer["treffer"][0]["datum"] == "2025-05-10"
    assert treffer["treffer"][0]["zeiger"]["conversation_id"] == "conv-1"

    # Verworfene Backup-Erkenntnis erscheint NICHT in der Suche
    verworfen = passende_erkenntnisse_suchen(db, "Backups lokal verschlüsselt", limit=3)
    assert verworfen["anzahl"] == 0


def test_rein_lesende_helfer_legen_fehlende_db_nicht_an(tmp_path):
    fehlend = tmp_path / "fehlt.db"
    assert erkenntnisse_auflisten(None)["vorhanden"] is False
    assert erkenntnisse_auflisten(fehlend)["vorhanden"] is False
    assert passende_erkenntnisse_suchen(fehlend, "Solaranlage")["vorhanden"] is False
    assert not fehlend.exists()


def test_werkzeug_und_router_archiv_erkenntnisse_end_to_end(tmp_path, monkeypatch):
    from app.router import archiv_wissen
    from app.services import archiv_suche as archiv_mod
    from app.services import werkzeuge as wz

    db = _beispiel_archiv(tmp_path)
    dummy_dienst = archiv_mod.ArchivSuche(pfad=str(db))
    monkeypatch.setattr(archiv_mod, "archiv_suche", dummy_dienst)
    monkeypatch.setattr(archiv_wissen, "_dienst", lambda service=None: dummy_dienst)

    app = FastAPI()
    app.include_router(archiv_wissen.router)
    client = TestClient(app)

    # Vorschlaege ueber den Router ausloesen (nur Zaehlwerte, 0,00 USD)
    r_vor = client.post("/api/archiv/wissen/erkenntnisse/vorschlagen", json={"limit": 20})
    assert r_vor.status_code == 200
    assert r_vor.json()["status"] == "ok" and r_vor.json()["vorschlaege_neu"] >= 3

    vorschlaege = erkenntnisse_auflisten(db, status="vorschlag")["eintraege"]
    solar = next(e for e in vorschlaege if e["kategorie"] == "entscheidung" and "Solaranlage" in e["aussage"])

    # Bestaetigung ueber Router
    r_ok = client.post(
        "/api/archiv/wissen/erkenntnisse/entscheiden",
        json={"id": solar["id"], "entscheidung": "bestaetigt"},
    )
    assert r_ok.status_code == 200 and r_ok.json()["status"] == "bestaetigt"

    # Abruf ueber Router
    r_list = client.get("/api/archiv/wissen/erkenntnisse", params={"frage": "Solaranlage"})
    assert r_list.status_code == 200
    assert r_list.json()["anzahl"] == 1

    # Chat-Werkzeug archiv_erkenntnisse_suchen
    erg = wz.ausfuehren("archiv_erkenntnisse_suchen", {"frage": "Solaranlage"})
    assert erg.ok
    assert "Solaranlage" in erg.text
    assert "2025-05-10" in erg.text
    assert "conv-1" in erg.text
