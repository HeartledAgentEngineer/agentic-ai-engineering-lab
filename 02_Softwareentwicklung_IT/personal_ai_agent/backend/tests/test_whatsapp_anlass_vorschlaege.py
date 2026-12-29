"""Synthetische Tests fuer WhatsApp-Anlass-Vorschlaege (#635 Schritt 3).

Prueft:
- Buendelung von Bildern & Nachrichten desselben Chats im Zeitfenster (abstand_tage)
- Trennung bei groesserem Zeitabstand sowie zwischen verschiedenen Chats
- Anreicherung aus life_archive.db (photos + photo_faces + persons)
- Strikte Nur-Lese-Garantie (bestehende Zeilen in archiv_index.db und life_archive.db bleiben unveraendert)
- API-Route GET /api/archiv/wissen/anlass-vorschlaege
- Chat-Werkzeug whatsapp_anlass_vorschlaege inkl. Source-kompatibler Bild-Quellen
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient


def _baue_test_archiv_db(pfad: Path) -> None:
    con = sqlite3.connect(str(pfad))
    con.executescript(
        """
        CREATE TABLE gespraeche (
            conversation_id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            title TEXT,
            von TEXT,
            bis TEXT,
            anzahl_nachrichten INTEGER NOT NULL DEFAULT 0,
            anzahl_chunks INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE nachrichten (
            id INTEGER PRIMARY KEY,
            conversation_id TEXT NOT NULL,
            source TEXT NOT NULL,
            timestamp TEXT,
            role TEXT NOT NULL,
            text TEXT NOT NULL,
            title TEXT,
            project TEXT,
            bild_fileid TEXT
        );
        INSERT INTO gespraeche (conversation_id, source, title, von, bis, anzahl_nachrichten, anzahl_chunks)
        VALUES
            ('wa-sommer', 'whatsapp', 'Sommergruppe', '2025-07-12T10:00:00Z', '2025-07-20T18:00:00Z', 5, 1),
            ('wa-wandern', 'whatsapp', 'Wandergruppe', '2025-07-12T12:00:00Z', '2025-07-12T15:00:00Z', 2, 1);

        -- Buendel 1 in wa-sommer: 2025-07-12 bis 2025-07-13 (2 Bilder + 3 Nachrichten)
        INSERT INTO nachrichten (id, conversation_id, source, timestamp, role, text, title, bild_fileid) VALUES
            (1, 'wa-sommer', 'whatsapp', '2025-07-12T19:00:00Z', 'kontakt', 'Gleich geht es los', 'Sommergruppe', NULL),
            (2, 'wa-sommer', 'whatsapp', '2025-07-12T20:15:00Z', 'kontakt', 'Buehne steht', 'Sommergruppe', '90001'),
            (3, 'wa-sommer', 'whatsapp', '2025-07-13T11:00:00Z', 'user', 'Sonne am naechsten Morgen', 'Sommergruppe', '90002'),
            -- Buendel 2 in wa-sommer: 7 Tage spaeter -> eigenes Buendel
            (4, 'wa-sommer', 'whatsapp', '2025-07-20T18:00:00Z', 'kontakt', 'Nachtreffen im Park', 'Sommergruppe', '90003'),
            -- Anderer Chat am selben Tag -> getrenntes Buendel
            (5, 'wa-wandern', 'whatsapp', '2025-07-12T12:00:00Z', 'user', 'Auf dem Gipfel', 'Wandergruppe', '90004'),
            (6, 'wa-wandern', 'whatsapp', '2025-07-12T15:00:00Z', 'kontakt', 'Wieder im Tal', 'Wandergruppe', NULL);
        """
    )
    con.commit()
    con.close()


def _baue_test_life_archive_db(pfad: Path) -> None:
    from app.db.life_archive import LifeArchiveDB

    db = LifeArchiveDB(pfad)
    with db.conn:
        db.conn.execute(
            "INSERT INTO photos (fileid, datei, jahr, monat, tag, beschreibung_reich, import_zeit) VALUES "
            "(90001, 'wa1.jpg', 2025, 7, 12, 'Buehne im Sonnenuntergang', '2025-07-12T20:15:00Z'),"
            "(90002, 'wa2.jpg', 2025, 7, 13, 'Fruehstueck auf der Wiese', '2025-07-13T11:00:00Z'),"
            "(90003, 'wa3.jpg', 2025, 7, 20, 'Picknickdecke im Park', '2025-07-20T18:00:00Z'),"
            "(90004, 'wa4.jpg', 2025, 7, 12, 'Aussicht vom Bergkamm', '2025-07-12T12:00:00Z')"
        )
        db.conn.execute(
            "INSERT INTO persons (kennung, name, erstellt_am) VALUES "
            "('p_mira', 'Mira', '2025-07-12T20:00:00Z'),"
            "('p_timo', 'Timo', '2025-07-12T20:00:00Z'),"
            "('p_lena', 'Lena', '2025-07-12T20:00:00Z')"
        )
        db.conn.execute(
            "INSERT INTO photo_faces (photo_fileid, person_kennung, face_index) VALUES "
            "(90001, 'p_timo', 0),"
            "(90001, 'p_mira', 1),"
            "(90002, 'p_mira', 0),"
            "(90004, 'p_lena', 0)"
        )
        # Bestehende Story als Schutzprobe: darf durch Vorschlaege nie veraendert werden
        db.conn.execute(
            "INSERT INTO stories (id, ereignis_kennung, datei_kennung, text, quelle, erstellt_am) "
            "VALUES ('s_bestehend', 'E-ALT', 90001, 'Bestehender Anlass', 'test', '2025-07-12T21:00:00Z')"
        )
    db.close()


def test_anlass_vorschlaege_buendeln_zeitraum_chat_und_personen(tmp_path):
    from app.services.whatsapp_anlass_vorschlaege import anlass_vorschlaege_aus_chat

    archiv_db = tmp_path / "archiv_index.db"
    life_db = tmp_path / "life_archive.db"
    _baue_test_archiv_db(archiv_db)
    _baue_test_life_archive_db(life_db)

    res = anlass_vorschlaege_aus_chat(archiv_db, life_archive_pfad=life_db, abstand_tage=1)
    assert res["status"] == "ok"
    assert res["nur_vorschlag"] is True
    assert res["anzahl"] == 3

    nach_id = {v["vorschlag_id"]: v for v in res["vorschlaege"]}
    sommer_1 = nach_id["wa-wa-sommer-2025-07-12-2025-07-13"]
    assert sommer_1["status"] == "vorschlag"
    assert sommer_1["bestaetigung_erforderlich"] is True
    assert sommer_1["von"] == "2025-07-12"
    assert sommer_1["bis"] == "2025-07-13"
    assert sommer_1["bilder_anzahl"] == 2
    assert sommer_1["nachrichten_anzahl"] == 3
    assert sommer_1["personen"] == ["Mira", "Timo"]
    assert sommer_1["bilder"][0]["bild_vorschau_url"] == "/api/cloud/thumb?fileid=90001&groesse=480x480"
    assert sommer_1["bilder"][0]["bild_beschreibung"] == "Buehne im Sonnenuntergang"

    # 7 Tage spaeter -> getrenntes Buendel
    sommer_2 = nach_id["wa-wa-sommer-2025-07-20-2025-07-20"]
    assert sommer_2["bilder_anzahl"] == 1
    assert sommer_2["nachrichten_anzahl"] == 1

    # Anderer Chat am selben Tag -> eigenes Buendel mit Lena
    wandern = nach_id["wa-wa-wandern-2025-07-12-2025-07-12"]
    assert wandern["personen"] == ["Lena"]
    assert wandern["nachrichten_anzahl"] == 2

    # Schutzgrenze: bestehende Anlaesse/Stories in life_archive.db bleiben unveraendert
    con = sqlite3.connect(str(life_db))
    stories = con.execute("SELECT id, ereignis_kennung, text FROM stories").fetchall()
    con.close()
    assert stories == [("s_bestehend", "E-ALT", "Bestehender Anlass")]


def test_anlass_vorschlaege_filter_und_min_bilder(tmp_path):
    from app.services.whatsapp_anlass_vorschlaege import anlass_vorschlaege_aus_chat

    archiv_db = tmp_path / "archiv_index.db"
    life_db = tmp_path / "life_archive.db"
    _baue_test_archiv_db(archiv_db)
    _baue_test_life_archive_db(life_db)

    res = anlass_vorschlaege_aus_chat(
        archiv_db,
        life_archive_pfad=life_db,
        min_bilder=2,
        chat_filter="Sommer",
    )
    assert res["status"] == "ok"
    assert res["anzahl"] == 1
    assert res["vorschlaege"][0]["chat_titel"] == "Sommergruppe"
    assert res["vorschlaege"][0]["bilder_anzahl"] == 2


def test_route_und_chat_werkzeug_anlass_vorschlaege(tmp_path, monkeypatch):
    from app.main import app
    from app.models import Source
    from app.router import archiv_wissen
    from app.services import archiv_suche as archiv_mod
    from app.services import werkzeuge as wz

    archiv_db = tmp_path / "archiv_index.db"
    life_db = tmp_path / "life_archive.db"
    _baue_test_archiv_db(archiv_db)
    _baue_test_life_archive_db(life_db)
    monkeypatch.setenv("LIFE_ARCHIVE_DB_PFAD", str(life_db))

    fake_dienst = archiv_mod.ArchivSuche(pfad=str(archiv_db))
    monkeypatch.setattr(archiv_wissen, "archiv_suche", fake_dienst)
    monkeypatch.setattr(archiv_mod, "archiv_suche", fake_dienst)

    client = TestClient(app)
    r = client.get("/api/archiv/wissen/anlass-vorschlaege?abstand_tage=1&min_bilder=2")
    assert r.status_code == 200
    daten = r.json()
    assert daten["nur_vorschlag"] is True
    assert daten["anzahl"] == 1
    assert daten["vorschlaege"][0]["personen"] == ["Mira", "Timo"]

    # Chat-Werkzeug liefert formatierte Vorschlaege + Source-kompatible Bild-Quellen
    erg = wz.ausfuehren("whatsapp_anlass_vorschlaege", {"chat": "Sommer", "min_bilder": 2})
    assert erg.ok is True
    assert "NUR VORSCHLAG" in erg.text
    assert "Mira, Timo" in erg.text
    assert "2025-07-12 bis 2025-07-13" in erg.text
    assert len(erg.quellen) == 2
    s0 = Source(**erg.quellen[0])
    assert s0.bild_fileid == "90001"
    assert s0.bild_vorschau_url == "/api/cloud/thumb?fileid=90001&groesse=480x480"
