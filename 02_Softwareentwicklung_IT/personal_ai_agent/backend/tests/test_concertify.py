"""Concertify im Agenten (Issue #774): Übertragung vom PC und Ansicht, nur erfundene Konzerte."""
import importlib.util
import json
from datetime import date
from pathlib import Path

from app.services import concertify_service

PROJEKT = Path(__file__).resolve().parents[2]
_spez = importlib.util.spec_from_file_location("concertify_aufs_handy", PROJEKT / "tools" / "handy" / "concertify_aufs_handy.py")
werkzeug = importlib.util.module_from_spec(_spez)
_spez.loader.exec_module(werkzeug)

QUELLE = {
    "last_updated": "2026-12-01", "spotify_display_name": "Beispielkonto", "concert_history": [
        {"playlist_id": "Abc1234567890", "playlist_name": "Alter Abend", "created_at": "2026-01-05T10:00:00", "artists": {
            "Testband": {"songs": ["Lied 1", "Lied 2"], "uris": {"Lied 1": "spotify:track:abc"}}}},
        {"playlist_id": "x/../y", "playlist_name": "Neuer Abend", "created_at": "2026-05-01", "artists": {}}],
    "hamburg_artists": {
        "Testband": {"dates": ["2027-02-01", "2026-11-01", "kaputt"], "venue": "Halle A",
                     "venues": {"2027-02-01": "Halle B"}, "cities": {"2027-02-01": "Musterstadt"}}},
    "rip_artists": {"Festband": {"dates": ["2027-06-05"], "venue": "Park", "festival": "Beispielfest", "day": "Samstag",
                                 "stage": "Haupt", "start": "20:00", "end": "21:00"}},
    "support_acts": {"Testband": {"2027-02-01": ["VORBAND"]}},
    "setlist_data": {
        "Testband": {"setlist_titles": ["Lied 1", "Lied 2"], "is_encore": {"Lied 2": True}, "play_counts": {"Lied 1": 4},
                     "badges": {"Lied 1": "setlist", "Lied 2": "spotify"}, "total_concerts_analyzed": 5,
                     "spotify_uris": {"Lied 1": "spotify:track:abc"}},
        "Vorband": {"setlist_titles": ["Lied 3"]}, "Fremd": {"setlist_titles": ["Lied 4"]}, "Festband": {}},
}


def test_vom_pc_bis_in_die_ansicht(tmp_path, monkeypatch, capsys):
    quelle, ziel = tmp_path / "concert_data.json", tmp_path / "concertify.json"
    quelle.write_text(json.dumps(QUELLE), encoding="utf-8")
    befehle = []

    def adb(befehl):
        befehle.append(befehl)
        return 0, str(ziel.stat().st_size) if "stat" in befehl else ""

    argumente = ["--quelle", str(quelle), "--ausgabe", str(ziel)]
    assert werkzeug.main(argumente, adb) == 0 and not ziel.exists() and not befehle      # Trockenlauf
    assert werkzeug.main([*argumente, "--senden", "--adb", "adb -P 5038"], adb) == 0
    assert befehle[0][:4] == ["adb", "-P", "5038", "push"]
    text = ziel.read_text(encoding="utf-8")
    assert "spotify:" not in text and "Beispielkonto" not in text and "Fremd" not in text
    ausgabe = capsys.readouterr().out
    assert "Playlists: 2" in ausgabe and "Testband" not in ausgabe                      # nur Zahlen

    monkeypatch.setenv("CONCERTIFY_JSON", str(ziel))
    erg = concertify_service.konzerte(heute=date(2026, 12, 28))
    assert erg["ok"] and erg["stand"] == "2026-12-01"
    assert [k["datum"] for k in erg["kommende"]] == ["2027-02-01", "2027-06-05"]
    assert [k["datum"] for k in erg["vergangene"]] == ["2026-11-01"]
    assert erg["playlists"] == [
        {"id": "", "name": "Neuer Abend", "erstellt": "2026-05-01", "bands": []},       # unbrauchbare Kennung: kein Link
        {"id": "Abc1234567890", "name": "Alter Abend", "erstellt": "2026-01-05",
         "bands": [{"name": "Testband", "lieder": ["Lied 1", "Lied 2"]}]}]
    erstes = erg["kommende"][0]
    assert (erstes["ort"], erstes["stadt"]) == ("Halle B", "Musterstadt")
    assert [a["name"] for a in erstes["acts"]] == ["Testband", "VORBAND"]
    lieder = erstes["acts"][0]["setlist"]["lieder"]
    assert lieder[0] == {"titel": "Lied 1", "zugabe": False, "gespielt": 4, "aus_setlist": True}
    assert lieder[1]["zugabe"] and not lieder[1]["aus_setlist"]
    assert erstes["acts"][1]["setlist"]["lieder"][0]["titel"] == "Lied 3"               # andere Schreibweise
    assert erg["kommende"][1]["festival"] == "Beispielfest" and erg["kommende"][1]["acts"][0]["setlist"] is None


def test_fehlende_und_kaputte_daten(tmp_path, monkeypatch):
    monkeypatch.setenv("CONCERTIFY_JSON", str(tmp_path / "fehlt.json"))
    assert "concertify_aufs_handy.py" in concertify_service.konzerte()["hinweis"]
    for inhalt in ("{", "[]", '{"setlists": {}, "konzerte": [1]}'):
        (tmp_path / "kaputt.json").write_text(inhalt, encoding="utf-8")
        monkeypatch.setenv("CONCERTIFY_JSON", str(tmp_path / "kaputt.json"))
        erg = concertify_service.konzerte()
        assert not erg["ok"] and "nicht lesbar" in erg["hinweis"]
    assert werkzeug.main(["--quelle", str(tmp_path / "fehlt.json")]) == 3
    assert werkzeug.main(["--ausgabe", str(PROJEKT / "x.json"), "--schreiben"]) == 2


def test_uebertragung_fehlgeschlagen(tmp_path):
    quelle = tmp_path / "q.json"
    quelle.write_text(json.dumps(QUELLE), encoding="utf-8")
    assert werkzeug.main(["--quelle", str(quelle), "--ausgabe", str(tmp_path / "z.json"), "--senden"], lambda b: (1, "")) == 1


def test_startskripte_uebernehmen_die_datei():
    for name, anzahl in (("start-termux.sh", 3), ("termux/start-vorbereiten.sh", 2)):
        assert (PROJEKT / name).read_text(encoding="utf-8").count("concertify.json") == anzahl


def test_orbi_beantwortet_fragen_zu_konzerten(tmp_path, monkeypatch):
    """Issue #785: Text fuer das Sprachmodell."""
    from app.services import werkzeuge as wz

    quelle = json.loads(json.dumps(QUELLE))
    quelle["rip_artists"]["Zweitband"] = {"dates": ["2027-06-05"], "venue": "Park", "festival": "Beispielfest"}
    ziel = tmp_path / "c.json"
    ziel.write_text(json.dumps(werkzeug.bauen(quelle)), encoding="utf-8")
    monkeypatch.setenv("CONCERTIFY_JSON", str(ziel))

    def frage(*args, **kw):
        return concertify_service.antwort(*args, heute=date(2026, 12, 28), **kw)["text"]

    alle = frage()
    assert "Stand Di 01.12.2026" in alle and "Kommende Termine: 2" in alle
    assert "- Mo 01.02.2027: Testband (mit VORBAND), Halle B, Musterstadt" in alle
    assert "Beispielfest mit" in alle and "Lied 1" not in alle
    assert "Beispielfest mit Zweitband (von 2 Bands an dem Tag), Park" in frage("zweitband")
    assert "nicht gezeigt: 1" in frage(anzahl=1)

    lieder = frage("testband", mit_setlist=True)
    assert "Setlist von Testband, ausgewertete Konzerte: 5" in lieder and "Lied 3" not in lieder
    assert "2. Lied 2 (Zugabe) (beliebt, nicht aus einer Setlist)" in lieder
    assert "Lied 3" in frage(mit_setlist=True)          # ohne Suchwort: alle Bands des naechsten Termins
    assert "Zu Festband ist keine Setlist" in frage("Festband", mit_setlist=True)

    vergangen = frage("Festband", "vergangene")
    assert "Keine vergangenen Termine zu „Festband“" in vergangen and "Es gibt aber kommende" in vergangen
    assert "Keine kommenden Termine" in frage("Unbekannt")

    assert wz.REGISTER["meine_konzerte"].ausfuehren({"zeitraum": None, "anzahl": "viele"}).ok
    monkeypatch.setenv("CONCERTIFY_JSON", str(tmp_path / "fehlt.json"))
    fehlt = wz.REGISTER["meine_konzerte"].ausfuehren({})
    assert not fehlt.ok and "concertify_aufs_handy.py" in fehlt.text
