"""ChatGPT- und Claude-Chats vom Export bis in den Suchindex (Issue #732). Alles erfunden, kein Netz."""
import json
import sqlite3
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

from app.services.archiv_suche import SCHEMA_SQL, ArchivSuche
from scripts import web_chats_import as wc

TOOLS = Path(__file__).resolve().parents[2] / "tools" / "handy"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import web_chats_importieren as werkzeug  # noqa: E402


def _t(tag, stunde=9, minute=0):
    return datetime(2026, 12, tag, stunde, minute, tzinfo=timezone.utc).timestamp() + 0.25


def _k(eltern, rolle, text, zeit, **mehr):
    m = {"author": {"role": rolle}, "create_time": zeit, "content": {"content_type": "text", "parts": [text]}, **mehr}
    return {"parent": eltern, "message": m}


def _gpt(kennung="g1", tag=20):
    return {"id": kennung, "title": "Zeltkauf", "create_time": _t(tag), "current_node": "d", "mapping": {
        "wurzel": {"parent": None, "message": None},
        "s": _k("wurzel", "system", "geheime Vorgabe", None),
        "a": _k("s", "user", "Welches Zelt passt?", _t(tag)),
        "alt": _k("a", "assistant", "Verworfener Versuch", _t(tag, 9, 1)),
        "w": _k("a", "assistant", "suche()", _t(tag, 9, 1), recipient="web"),
        "b": _k("w", "assistant", "Ein Kuppelzelt.", _t(tag, 9, 2)),
        "c": _k("b", "user", "", _t(tag, 9, 3)) | {"message": {
            "author": {"role": "user"}, "create_time": None,
            "content": {"content_type": "multimodal_text", "parts": [{"asset": "bild"}, "Passt das Foto?"]}}},
        "d": _k("c", "assistant", "Ja, das passt.", _t(tag, 9, 4))}}


def _claude(kennung="c1", tag="21"):
    return {"uuid": kennung, "name": "Brotrezept", "created_at": f"2026-12-{tag}T08:00:00.123456Z", "chat_messages": [
        {"sender": "human", "created_at": f"2026-12-{tag}T08:00:01Z", "text": "", "content": [{"type": "text", "text": "Wie lange geht der Teig?"}]},
        {"sender": "assistant", "created_at": f"2026-12-{tag}T08:00:09Z", "text": "Zwölf Stunden.",
         "content": [{"type": "thinking", "thinking": "Grübelei"}, {"type": "text", "text": "Zwölf Stunden."}]}]}


@pytest.fixture
def index(tmp_path):
    ziel = str(tmp_path / "archiv_index.db")
    con = sqlite3.connect(ziel)
    con.executescript(SCHEMA_SQL)
    con.executemany("INSERT INTO nachrichten VALUES (?,?,?,?,?,?,?,NULL)", [
        (0, "alt", "chatgpt", "2026-06-01T10:00:00", "user", "Letzte Frage", "Alt"),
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
            z.writestr(name, json.dumps(inhalt))
    return str(pfad)


def test_beide_exporte_vom_download_ordner_bis_zur_suche(index, tmp_path, monkeypatch, capsys):
    ordner = tmp_path / "Download"
    ordner.mkdir()
    _zip(ordner / "abc123.zip", {"conversations-000.json": [_gpt()], "conversations-001.json": [_gpt("g2", 22), "kaputt"],
                                 "user.json": {"email": "x"}})
    _zip(ordner / "data-2026.zip", {"conversations.json": [_claude()]})
    _zip(ordner / "urlaub.zip", {"liste.json": [1]})
    (ordner / "rechnung.zip").write_text("kein Archiv", encoding="utf-8")
    monkeypatch.setattr(werkzeug.export, "DOWNLOADS", (str(ordner),))
    vorher = Path(index).read_bytes()
    assert werkzeug.main(["--index", index]) == 0 and Path(index).read_bytes() == vorher
    ausgabe = capsys.readouterr().out
    assert "Chats im Export: 4, unlesbar: 1" in ausgabe
    assert "ChatGPT: 8 Nachrichten, Archiv bisher bis: 2026-06-01, neu: 8 in 2 Chats bis 2026-12-22" in ausgabe
    assert "Claude: 2 Nachrichten, Archiv bisher bis: leer, neu: 2 in 1 Chats bis 2026-12-21" in ausgabe
    assert "Zelt" not in ausgabe and "Brot" not in ausgabe

    assert werkzeug.main(["--index", index, "--schreiben"]) == 0
    suche = ArchivSuche(index, frage_einbetter=lambda _f: None)
    treffer = suche.volltext_suche("Kuppelzelt", 5)
    assert " ".join(treffer[0]["text"].split()) == "Ich: Welches Zelt passt? ChatGPT: Ein Kuppelzelt."
    texte = " ".join(t for (t,) in _alle(index, "SELECT text FROM nachrichten"))
    assert not any(w in texte for w in ("Verworfener", "suche()", "geheime", "Grübelei", "asset")) and "Passt das Foto?" in texte
    assert "claude-ai" in suche.quellen_zu("Claude")[0]
    assert [(q["source"], q["nachrichten"], q["bis"]) for q in suche.quellen_stand()] == [
        ("chatgpt", 9, "2026-12-22"), ("claude-ai", 2, "2026-12-21"), ("whatsapp", 1, "2026-12-28")]
    capsys.readouterr()
    assert werkzeug.main(["--index", index, "--schreiben"]) == 0
    assert capsys.readouterr().out.count("neu: 0 in 0 Chats") == 2


def test_weitergefuehrter_chat_bekommt_nur_das_neue(index):
    chat = _claude()
    wc.importieren(wc.nachrichten_bauen([chat])[0], index, schreiben=True)
    chat["chat_messages"].append({"sender": "human", "created_at": "2026-12-23T08:00:00Z", "text": "Und bei Roggen?"})
    alle, _ = wc.nachrichten_bauen([chat, _claude()])
    assert wc.importieren(alle, index, schreiben=True)["claude-ai"]["neu"] == 1
    assert _alle(index, "SELECT count(*) FROM nachrichten WHERE conversation_id = 'c1'") == [(3,)]


def test_vorhandener_name_claude_wird_weiterbenutzt_und_zeitversatz_nicht_doppelt(index):
    con = sqlite3.connect(index)
    con.execute("INSERT INTO nachrichten VALUES (2,'c1','claude','2026-12-21T07:00:09','assistant','Zwölf  Stunden.','B',NULL)")
    con.commit()
    con.close()
    zahlen = wc.importieren(wc.nachrichten_bauen([_claude()])[0], index, schreiben=True)
    assert zahlen["claude-ai"]["neu"] == 1
    assert _alle(index, "SELECT DISTINCT source FROM nachrichten WHERE conversation_id = 'c1'") == [("claude",)]


def _kurz(kennung, *nachrichten):
    return {"uuid": kennung, "name": "K", "created_at": "2026-12-21T08:00:00Z",
            "chat_messages": [{"sender": "human", "created_at": z, "text": t} for z, t in nachrichten]}


@pytest.mark.parametrize("zeit", ["08:20:00", "09:00:00"])
def test_gleiches_ja_in_einem_anderen_chat_geht_nicht_verloren(index, zeit):
    wc.importieren(wc.nachrichten_bauen([_kurz("a", ("2026-12-21T08:00:00Z", "Ja"))])[0], index, schreiben=True)
    alle, _ = wc.nachrichten_bauen([_kurz("b", (f"2026-12-21T{zeit}Z", "Ja"))])
    assert wc.importieren(alle, index)["claude-ai"]["neu"] == 1


def test_bei_zwei_exporten_gilt_der_juengere_stand():
    alt = _kurz("a", ("2026-12-21T08:00:00Z", "Eins"), ("2026-12-21T08:01:00Z", "Zwei"), ("2026-12-21T08:02:00Z", "Drei"))
    neu = _kurz("a", ("2026-12-21T08:00:00Z", "Eins"), ("2026-12-22T08:00:00Z", "Neu gefragt"))
    for reihe in ([alt, neu], [neu, alt]):
        assert [n["text"] for n in wc.nachrichten_bauen(reihe)[0]] == ["Eins", "Neu gefragt"]


def test_fehlender_und_fremder_export(index, tmp_path, monkeypatch, capsys):
    fremd = _zip(tmp_path / "x.zip", {"conversations.json": [{"etwas": 1}]})
    assert werkzeug.main(["--index", index, "--export", fremd]) == 1
    monkeypatch.setattr(werkzeug.export, "DOWNLOADS", (str(tmp_path / "leer"),))
    capsys.readouterr()
    assert werkzeug.main(["--index", index]) == 3 and "kein Chat-Export gefunden" in capsys.readouterr().out
    assert werkzeug.main(["--index", str(tmp_path / "fehlt.db")]) == 3
    gelesen = "".join(capsys.readouterr())
    assert str(tmp_path) not in gelesen and "kein Chat-Export" not in gelesen      # fehlender Index ist etwas anderes


def test_schleife_im_verlauf_haengt_nicht():
    chat = _gpt()
    chat["mapping"]["wurzel"]["parent"] = "d"
    assert len(wc.nachrichten_bauen([chat])[0]) == 4
