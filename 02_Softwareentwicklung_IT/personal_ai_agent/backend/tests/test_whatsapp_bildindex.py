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
