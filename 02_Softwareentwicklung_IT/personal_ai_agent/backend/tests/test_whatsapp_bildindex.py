from app.services.whatsapp_bildindex import bildindex


def test_identische_zeit_verschiedene_chats_und_richtungen():
    a = dict(chat=1, nachricht=2, zeit_ms=3000, gesendet=True)
    b = dict(a, chat=4)
    c = dict(a, gesendet=False)
    assert bildindex({"7": dict(belegt=True, nachrichten=[a, a, b]),
                      "8": dict(belegt=True, nachrichten=[c])}) == {
        (1, 2, 3000, True): 7, (4, 2, 3000, True): 7, (1, 2, 3000, False): 8}


def test_unsichere_und_widerspruechliche_faelle_bleiben_offen():
    a = dict(chat=1, nachricht=2, zeit_ms=3000, gesendet=True)
    x = dict(belegt=True, nachrichten=[a])
    assert bildindex({"7": x, "8": x}) == {}
    assert bildindex({"7": dict(x, belegt=False), "9": None, "pfad": x}) == {}
    assert bildindex({"7": dict(x, nachrichten=[None, {}, dict(a, chat=True), dict(a, gesendet="0")])}) == {}


def test_abgleich_wiederholung_und_kollision():
    import sqlite3
    from app.services.whatsapp_bildindex import Abgleich, referenzen
    db = sqlite3.connect(":memory:")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE nachrichten(id, conversation_id, timestamp, role, source)")
    db.execute("INSERT INTO nachrichten VALUES(88, 'c', 't', 'kontakt', 'whatsapp')")
    z = db.execute("SELECT * FROM nachrichten").fetchall()
    assert referenzen(db, z) == {}
    a = Abgleich({(1, 2, 3000, False): 7})
    n = dict(chat=1, mid=2, ts=3000, von_mir=0)
    a.merke(n, 'c', 't', 'kontakt')
    for _ in range(2):
        a.speichern(db)
        assert referenzen(db, z) == {88: {"bild_fileid": "7"}}
    a.merke(dict(n, mid=3), 'c', 't', 'kontakt')
    a.speichern(db)
    assert referenzen(db, z) == {}
    db.close()


def test_bild_anreichern_beschreibung_personen_und_weiterlesen_text(tmp_path, monkeypatch):
    from app.db.life_archive import LifeArchiveDB
    from app.services.whatsapp_bildindex import bild_anreichern, bild_hinweis_text, bild_meta_aus_archiv

    db_pfad = tmp_path / "life_archive.db"
    db = LifeArchiveDB(db_pfad)
    with db.conn:
        db.conn.execute(
            "INSERT INTO photos (fileid, datei, jahr, monat, tag, beschreibung_reich, import_zeit) "
            "VALUES (90001, 'wa_test.jpg', 2025, 7, 12, 'Buehne im Sonnenuntergang', '2025-07-12T20:00:00Z')"
        )
        db.conn.execute(
            "INSERT INTO persons (kennung, name, erstellt_am) VALUES ('p_mira', 'Mira', '2025-07-12T20:00:00Z')"
        )
        db.conn.execute(
            "INSERT INTO persons (kennung, name, erstellt_am) VALUES ('p_timo', 'Timo', '2025-07-12T20:00:00Z')"
        )
        db.conn.execute(
            "INSERT INTO photo_faces (photo_fileid, person_kennung, face_index) VALUES (90001, 'p_timo', 0)"
        )
        db.conn.execute(
            "INSERT INTO photo_faces (photo_fileid, person_kennung, face_index) VALUES (90001, 'p_mira', 1)"
        )
    db.close()

    monkeypatch.setenv("LIFE_ARCHIVE_DB_PFAD", str(db_pfad))
    meta = bild_meta_aus_archiv(["90001", "ungueltig"])
    assert meta == {
        "90001": {
            "beschreibung": "Buehne im Sonnenuntergang",
            "datum": "2025-07-12",
            "personen": ["Mira", "Timo"],
        }
    }

    angereichert = bild_anreichern([
        {"tag": "2025-07-12", "role": "kontakt", "text": "Schau mal", "bild_fileid": "90001"},
        {"tag": "2025-07-12", "role": "user", "text": "Ohne Bild"},
    ])
    mit_bild = angereichert[0]
    assert mit_bild["bild_vorschau_url"] == "/api/cloud/thumb?fileid=90001&groesse=480x480"
    assert mit_bild["bild_beschreibung"] == "Buehne im Sonnenuntergang"
    assert mit_bild["bild_personen"] == ["Mira", "Timo"]
    assert "bild_vorschau_url" not in angereichert[1]

    hinweis = bild_hinweis_text(mit_bild)
    assert hinweis == "Bild vom 2025-07-12 — Buehne im Sonnenuntergang (Personen: Mira, Timo)"
    assert bild_hinweis_text(angereichert[1]) == ""


def test_werkzeug_archiv_weiterlesen_zeigt_bildbeschreibung_und_personen(monkeypatch):
    from app.services import werkzeuge as wz
    from app.services import archiv_standard

    class FakeArchiv:
        def weiterlesen(self, stelle, richtung, anzahl):
            return {
                "status": "ok",
                "naechste": None,
                "source": "whatsapp",
                "titel": "Sommergruppe",
                "nachrichten": [
                    {
                        "tag": "2025-07-12",
                        "role": "kontakt",
                        "text": "Hier das Foto",
                        "bild_fileid": "90001",
                        "bild_beschreibung": "Buehne im Sonnenuntergang",
                        "bild_personen": ["Mira", "Timo"],
                    }
                ],
            }

    monkeypatch.setattr(archiv_standard, "StandardArchiv", lambda: FakeArchiv())
    res = wz.ausfuehren("archiv_weiterlesen", {"stelle": "1-abcdef123456"})
    assert res.ok is True
    assert "Bild vom 2025-07-12 — Buehne im Sonnenuntergang (Personen: Mira, Timo)" in res.text
    assert len(res.quellen) == 1
    q = res.quellen[0]
    assert q["bild_fileid"] == "90001"
    assert q["bild_vorschau_url"] == "/api/cloud/thumb?fileid=90001&groesse=480x480"
    assert q["url"] == "/api/cloud/thumb?fileid=90001&groesse=480x480"
    assert q["bild_beschreibung"] == "Buehne im Sonnenuntergang"
    assert q["bild_personen"] == ["Mira", "Timo"]

    # End-to-End Pydantic-Validierung gegen das ChatResponse-Quellenmodell (models.Source)
    from app.models import Source

    modell = Source(**q)
    assert modell.bild_fileid == "90001"
    assert modell.bild_vorschau_url == "/api/cloud/thumb?fileid=90001&groesse=480x480"
    assert modell.bild_personen == ["Mira", "Timo"]
