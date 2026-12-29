"""Gemini-Chats vom Google-Export bis in den Suchindex (Issue #697). Alles erfunden, kein Netz."""
import json
import sqlite3
import sys
import zipfile
from pathlib import Path

import pytest

from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche
from scripts import gemini_import as gi

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "handy"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import gemini_importieren as werkzeug  # noqa: E402

ORDNER = "Takeout/Meine Aktivitäten"


def _e(zeit, titel, antwort=None):
    e = {"header": "Gemini-Apps", "title": titel, "time": zeit, "products": ["Gemini-Apps"]}
    if antwort:
        e["safeHtmlItem"] = [{"html": antwort}]
    return e


EXPORT = [
    _e("2026-12-20T09:00:00.123Z", "Eingegebener Prompt: Welches Zelt passt?",
       "<p>Ein <b>Kuppelzelt</b>.</p><ul><li>leicht</li></ul>"),
    _e("2026-12-20T09:05:00Z", "Prompted Und welcher Kocher?"),
    _e("2024-05-01T08:00:00Z", "Prompt: Alte Frage", "<p>Alt</p>"),
    _e("2026-12-20T09:06:00Z", "Gemini-Apps verwendet"),
    {"title": "ohne Zeit"}, "kaputt",
]


@pytest.fixture
def index(tmp_path):
    ziel = str(tmp_path / "archiv_index.db")
    con = sqlite3.connect(ziel)
    con.executescript(SCHEMA_SQL)
    con.executemany("INSERT INTO nachrichten VALUES (?,?,?,?,?,?,?,NULL)", [
        (0, "alt", "gemini", "2025-06-01T10:00:00", "user", "Letzte Frage", "Alt"),
        (1, "fremd", "whatsapp", "2026-12-28T10:00:00+00:00", "user", "x", "y")])
    con.commit()
    con.close()
    return ziel


def _alle(pfad, sql):
    con = sqlite3.connect(pfad)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


def _zip(pfad, dateien):
    with zipfile.ZipFile(pfad, "w") as z:
        for name, inhalt in dateien.items():
            z.writestr(f"{ORDNER}/{name}", inhalt)
    return str(pfad)


def test_vom_zip_bis_zur_suche(index, tmp_path, capsys):
    datei = _zip(tmp_path / "takeout-x.zip", {
        "Gemini-Apps/MeineAktivitäten.json": json.dumps(EXPORT),
        "Suche/MeineAktivitäten.json": json.dumps([_e("2026-12-21T09:00:00Z", "Prompt: Fremd")])})
    aufruf = ["--index", index, "--export", datei]
    vorher = Path(index).read_bytes()
    assert werkzeug.main(aufruf) == 0 and Path(index).read_bytes() == vorher
    ausgabe = capsys.readouterr().out
    assert "Fragen: 3, davon ohne Antworttext: 1, weggelassen: 3" in ausgabe
    assert "Archiv bisher bis: 2025-06-01, schon da oder älter: 1" in ausgabe
    assert "neu: 2 Fragen vom 2026-12-20 bis 2026-12-20" in ausgabe
    assert "safeHtmlItem 2" in ausgabe and "Zelt" not in ausgabe

    assert werkzeug.main([*aufruf, "--schreiben"]) == 0
    treffer = ArchivSuche(index, frage_einbetter=lambda _f: None).volltext_suche("Kuppelzelt", 5)
    assert " ".join(treffer[0]["text"].split()) == "Ich: Welches Zelt passt? Gemini: Ein Kuppelzelt. - leicht"
    assert _alle(index, "SELECT conversation_id, title, anzahl_nachrichten FROM gespraeche") == [
        ("gemini:2026-12-20", "Gemini am 20.12.2026", 3)]
    assert _alle(index, "SELECT count(*) FROM nachrichten WHERE conversation_id = 'alt'") == [(1,)]
    capsys.readouterr()
    assert werkzeug.main([*aufruf, "--schreiben"]) == 0 and "neu: 0 Fragen" in capsys.readouterr().out


def test_spaeterer_export_haengt_an_denselben_tag_an(index):
    erst, _ = gi.eintraege_bauen(EXPORT)
    gi.importieren(erst, index, schreiben=True)
    dann, _ = gi.eintraege_bauen(EXPORT + [_e("2026-12-20T10:00:00Z", "Prompted Und der Schlafsack?", "Daune")])
    assert gi.importieren(dann, index, schreiben=True)["neu"] == 1
    assert _alle(index, "SELECT teil FROM chunks ORDER BY id") == [(0,), (1,), (2,)]
    assert len(json.loads(_alle(index, "SELECT wert FROM meta WHERE schluessel = 'gemini_importe'")[0][0])) == 2


def test_letzte_alte_frage_kommt_trotz_zeitversatz_nicht_doppelt(index):
    eintraege, _ = gi.eintraege_bauen([_e("2025-06-01T12:00:00Z", "Prompt: letzte  Frage", "x"),
                                       _e("2025-06-03T12:00:00Z", "Prompt: Letzte Frage", "y")])
    assert gi.importieren(eintraege, index)["neu"] == 1


def test_html_export_und_fehlender_export(index, tmp_path, monkeypatch, capsys):
    datei = _zip(tmp_path / "takeout-html.zip", {"Gemini-Apps/MeineAktivitäten.html": "<html></html>"})
    assert werkzeug.main(["--index", index, "--export", datei]) == 1
    assert "JSON" in "".join(capsys.readouterr())
    monkeypatch.setattr(werkzeug.export, "DOWNLOADS", (str(tmp_path / "leer"),))
    assert werkzeug.main(["--index", index]) == 3
    assert werkzeug.main(["--index", str(tmp_path / "fehlt.db")]) == 3


def test_html_wird_lesbarer_text():
    assert gi.html_zu_text("<style>a{}</style><h2>Titel</h2><p>A &amp; B<br>C</p>") == "Titel\nA & B\nC"
