"""Bestandsaufnahme fuer die WhatsApp-Automatik (Issue #604). Alle Daten sind erfunden."""
import importlib.util
import os
import pathlib
import re
import sqlite3
import time

import pytest

PROJEKT = pathlib.Path(__file__).resolve().parents[2]
WERKZEUG = PROJEKT / "tools" / "handy" / "whatsapp_bestand.py"
GEHEIM = ["Erika Beispiel", "Geheimer Satz", "wa-probe-kennung", "0123456789"]


@pytest.fixture
def wb():
    spec = importlib.util.spec_from_file_location("whatsapp_bestand", WERKZEUG)
    modul = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    return modul


def index_bauen(pfad, ende="2026-11-05T10:00:00+00:00"):
    db = sqlite3.connect(pfad)
    db.execute("CREATE TABLE chunks (id INTEGER PRIMARY KEY, conversation_id TEXT, source TEXT, text TEXT,"
               " ende TEXT, title TEXT, hat_vektor INTEGER)")
    db.executemany("INSERT INTO chunks (conversation_id, source, text, ende, title, hat_vektor) VALUES (?,?,?,?,?,?)", [
        (GEHEIM[2], "whatsapp", GEHEIM[1], "2026-10-01T10:00:00+00:00", GEHEIM[0], 1),
        (GEHEIM[2], "whatsapp", GEHEIM[1], ende, GEHEIM[0], 0),
        ("x", "chatgpt", GEHEIM[1], "2026-12-01T10:00:00+00:00", GEHEIM[0], 1)])
    db.commit()
    db.close()


@pytest.fixture
def umg(tmp_path, wb, monkeypatch, capsys):
    index = tmp_path / "privat" / "archiv_index.db"
    index.parent.mkdir()
    index_bauen(index)
    download = tmp_path / "Download" / "archiv_index.db"
    download.parent.mkdir()
    sicherung = tmp_path / "Databases"
    sicherung.mkdir()
    for name in ("msgstore.db.crypt15", "msgstore-2026-11-01.1.db.crypt15", "msgstore-increment-1.db.crypt15",
                 f"{GEHEIM[0]}.txt"):
        (sicherung / name).write_bytes(b"erfunden" * 10)
    daten = tmp_path / "daten"
    daten.mkdir()
    diag = tmp_path / "diag"
    diag.mkdir()
    monkeypatch.setattr(wb, "_jobs_ausgabe", lambda: "Pending Job 1901: (periodic: 86400000ms) /" + GEHEIM[0])

    class Umgebung:
        pass
    u = Umgebung()
    u.index, u.download, u.sicherung, u.daten, u.diag, u.tmp = index, download, sicherung, daten, diag, tmp_path

    def lauf(*mehr):
        code = wb.main(["--index", str(index), "--download-index", str(download), "--datenbank-ordner",
                        str(sicherung), "--daten-ordner", str(daten), "--diag-ordner", str(diag), *mehr])
        aus = capsys.readouterr()
        return code, aus.out, aus.err
    u.lauf = lauf
    return u


def test_zeigt_zahlen_und_alter(umg):
    alt = time.time() - 48 * 3600
    os.utime(umg.sicherung / "msgstore.db.crypt15", (alt, alt))
    (umg.diag / "nachpflege_letzte.txt").write_text(GEHEIM[1], encoding="utf-8")
    code, aus, err = umg.lauf()
    assert code == 0 and err == ""
    assert "WhatsApp-Abschnitte: 2" in aus
    assert "ohne Vektor: 1" in aus
    assert "neueste WhatsApp-Nachricht im Index: 2026-11-05" in aus
    assert "Alter 48.0 Stunden" in aus
    assert "Zusatzdateien: 1" in aus
    assert "Nachpflege-Job geplant: ja" in aus
    assert "Nachpflege zuletzt: vor 0.0 Stunden" in aus
    assert "Tageslauf zuletzt: noch nie" in aus
    assert "Freier Speicher:" in aus


def test_ausgabe_ohne_namen_inhalte_und_pfade(umg):
    index_bauen(umg.download)
    _code, aus, err = umg.lauf()
    for wort in [*GEHEIM, str(umg.tmp), umg.tmp.name]:
        assert wort not in aus + err
    assert not re.search(r"[/\\](sdcard|data|home|Users)", aus + err)


def test_boesartiges_datum_wird_nicht_ausgegeben(umg):
    umg.index.unlink()
    index_bauen(umg.index, ende="zzz " + GEHEIM[1])
    _code, aus, _err = umg.lauf()
    assert GEHEIM[1] not in aus
    assert "neueste WhatsApp-Nachricht im Index: unbekannt" in aus


@pytest.mark.parametrize("versatz, wort", [(3600, "neuer"), (-3600, "aelter")])
def test_index_im_download_wird_verglichen(umg, versatz, wort):
    index_bauen(umg.download)
    z = umg.index.stat().st_mtime + versatz
    os.utime(umg.download, (z, z))
    assert f"Index im Download-Ordner: vorhanden, {wort} als der genutzte" in umg.lauf()[1]


def test_download_ist_selbst_der_genutzte_index(umg):
    _code, aus, _err = umg.lauf("--download-index", str(umg.index))
    assert "Index im Download-Ordner: ist der genutzte" in aus


def test_fehlende_quellen_brechen_nicht_ab(umg, wb, monkeypatch):
    monkeypatch.setattr(wb, "_jobs_ausgabe", lambda: None)
    fehlt = str(umg.tmp / "gibtsnicht")
    code, aus, err = umg.lauf("--index", fehlt, "--datenbank-ordner", fehlt, "--daten-ordner", fehlt)
    assert code == 0 and err == ""
    assert "Suchindex: nicht gefunden" in aus
    assert "Sicherungsordner: nicht lesbar" in aus
    assert "Nachpflege-Job geplant: nicht pruefbar" in aus
    assert "Freier Speicher:" in aus
    assert not os.path.exists(fehlt)


def test_kaputter_index_nennt_keinen_inhalt(umg):
    umg.index.write_bytes(b"kein sqlite " + GEHEIM[1].encode())
    code, aus, err = umg.lauf()
    assert code == 0 and "Inhalt nicht lesbar" in aus and GEHEIM[1] not in aus + err


def test_nichts_wird_veraendert(umg):
    def stand():
        return {str(p): (p.stat().st_size, p.stat().st_mtime_ns) for p in umg.tmp.rglob("*") if p.is_file()}
    vorher = stand()
    umg.lauf()
    assert stand() == vorher


def test_aufruffehler_ohne_echo(wb, capsys):
    assert wb.main(["--" + GEHEIM[2]]) == 2
    aus = capsys.readouterr()
    assert GEHEIM[2] not in aus.out + aus.err


def test_liest_weder_schluessel_noch_sicherungsinhalt():
    quelle = WERKZEUG.read_text(encoding="utf-8")
    for wort in ("wa_sicherung.key", "_schluessel_pruefen", "wa_crypt", "requests", "httpx", "urllib"):
        assert wort not in quelle


def test_laeuft_bei_der_hintergrund_aktualisierung_mit_und_blockiert_nie():
    skript = (PROJEKT / "termux" / "hintergrund-aktualisieren.sh").read_text(encoding="utf-8")
    vorbereiten = skript.index('bash "$HIER/start-vorbereiten.sh" --laufend')
    aufruf = skript.index("tools/handy/whatsapp_bestand.py")
    assert aufruf > vorbereiten                 # erst der neue Stand, dann das Werkzeug daraus
    assert "timeout 60 python -B" in skript
    from importlib import util
    spec = util.spec_from_file_location("diag_holen", PROJEKT / "tools" / "handy" / "diag_holen.py")
    modul = util.module_from_spec(spec)
    spec.loader.exec_module(modul)
    assert "whatsapp_bestand.txt" in modul.TECHNISCHE_BERICHTE
