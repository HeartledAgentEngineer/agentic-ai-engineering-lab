"""YouTube-Verlauf aus dem Google-Export (Issue #645). Alles erfunden, kein Netz."""
import importlib
import json
import sys
import zipfile
from pathlib import Path

import pytest

from app.services import werkzeuge as wz
from app.services import youtube_verlauf as yt

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools" / "handy"))
werkzeug = importlib.import_module("youtube_verlauf_importieren")


def _e(titel, video, tag, kanal="Testkanal", **mehr):
    return {"header": "YouTube", "title": titel, "titleUrl": f"https://www.youtube.com/watch?v={video}",
            "subtitles": [{"name": kanal}], "time": f"2026-{tag}T12:00:00.123Z", **mehr}


EXPORT = [
    _e("Watched Zelte im Regen", "aaaaaaaaaa1", "11-03"),
    _e("„Über Öfen“ angesehen", "aaaaaaaaaa2", "11-02", "Ofenkanal"),
    _e("Watched Zelte flicken", "aaaaaaaaaa3", "10-01"),
    _e("Watched Reklame", "aaaaaaaaaa4", "11-01", details=[{"name": "From Google Ads"}]),
    _e("Watched https://www.youtube.com/watch?v=aaaaaaaaaa5", "aaaaaaaaaa5", "11-01"),
    {"header": "YouTube", "title": "Viewed a post", "time": "2026-11-01T12:00:00Z"},
    {**_e("Watched Kaputt", "aaaaaaaaaa6", "11-01"), "time": "gestern"},
    "kein Eintrag",
]


@pytest.fixture
def export(tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_VERLAUF_DB", str(tmp_path / "daten" / "yt.db"))
    ziel = tmp_path / "takeout-1.zip"
    with zipfile.ZipFile(ziel, "w") as z:
        z.writestr("Takeout/YouTube und YouTube Music/Verlauf/Wiedergabeverlauf.json", json.dumps(EXPORT))
        z.writestr("Takeout/archive_browser.html", "x")
    return str(ziel)


def test_probelauf_schreibt_nichts_und_zweiter_lauf_verdoppelt_nichts(export, capsys):
    assert werkzeug.main(["--export", export]) == 0
    assert "Videos: 3, davon neu: 3" in capsys.readouterr().out and not Path(yt.pfad()).exists()
    assert werkzeug.main(["--export", export, export, "--schreiben"]) == 0
    assert "Videos: 3, davon neu: 3" in capsys.readouterr().out
    assert werkzeug.main(["--export", export]) == 0
    ausgabe = "".join(capsys.readouterr())
    assert "davon neu: 0" in ausgabe and "Werbung 1, ohne Titel 2, unlesbar 2" in ausgabe
    assert "Zelte" not in ausgabe and export not in ausgabe


def test_agent_findet_videos_nach_thema_zeit_und_kanal(export):
    werkzeug.main(["--export", export, "--schreiben"])
    text = yt.antwort("ZELTE")["text"]
    assert "von 2026-10-01 bis 2026-11-03" in text and "Passende Einträge: 2" in text
    assert text.index("Zelte im Regen (Testkanal) https://youtu.be/aaaaaaaaaa1") < text.index("Zelte flicken")
    assert "- 2026-11-02: Über Öfen (Ofenkanal)" in yt.antwort("über ofenkanal")["text"]
    aufruf = wz.REGISTER["youtube_verlauf"].ausfuehren
    im_november = aufruf({"suche": "zelte", "von": "2026-11-01", "bis": "2026-11-03"}).text
    assert "Passende Einträge: 1" in im_november and "flicken" not in im_november
    assert "- Testkanal: 2\n- Ofenkanal: 1" in aufruf({"kanaele": True}).text
    assert not aufruf({"von": "irgendwann"}).ok


def test_fehlender_verlauf_wird_erklaert(export):
    ergebnis = wz.REGISTER["youtube_verlauf"].ausfuehren({})
    assert not ergebnis.ok and "takeout.google.com" in ergebnis.text


@pytest.mark.parametrize("inhalt", ["<html>", "{}", ""])
def test_unlesbarer_export_schreibt_nichts(export, tmp_path, inhalt):
    kaputt = tmp_path / "watch-history.json"
    kaputt.write_text(inhalt, encoding="utf-8")
    assert werkzeug.main(["--export", str(kaputt), "--schreiben"]) == 1 and not Path(yt.pfad()).exists()


def test_sucht_im_download_ordner(export, tmp_path, monkeypatch):
    monkeypatch.setattr(werkzeug, "DOWNLOADS", (str(tmp_path / "leer"), str(tmp_path)))
    assert werkzeug.finden() == [export]
    monkeypatch.setattr(werkzeug, "DOWNLOADS", ())
    assert werkzeug.main([]) == 3
