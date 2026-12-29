"""Inhalt von YouTube-Videos (Issue #812). Alles erfunden, kein Netz."""
import inspect

import pytest

from app.services import werkzeuge as wz
from app.services import youtube_video as yv

ID = "abcDEF_12-3"
STUECKE = [(0.0, "Willkommen\nzum Zeltkurs"), (61.0, "Heringe schräg"), (75.0, "einschlagen"), (130.0, "Dann das Dach"), (400.0, "Tschüss")]


@pytest.fixture(autouse=True)
def abruf(monkeypatch):
    yv._untertitel.cache_clear()
    rufe = []

    def holen(video):
        rufe.append(video)
        return "Deutsch", True, STUECKE
    monkeypatch.setattr(yv, "_abrufen", holen)
    yield rufe
    yv._untertitel.cache_clear()


@pytest.mark.parametrize("angabe", [
    ID, f"https://youtu.be/{ID}?t=30", f"schau mal https://www.youtube.com/watch?app=desktop&v={ID}&t=1s bitte",
    f"https://m.youtube.com/shorts/{ID}", f"https://www.youtube.com/live/{ID}"])
def test_link_wird_erkannt(angabe):
    assert yv.kennung(angabe) == ID


@pytest.mark.parametrize("angabe", ["", "Zeltkurs", "https://example.org/watch?v=" + ID, "https://youtu.be/" + ID + "zz"])
def test_kein_video(angabe, abruf):
    assert yv.kennung(angabe) == "" and not yv.antwort(angabe)[0] and abruf == []


def test_text_mit_minuten_und_warnung(abruf):
    ergebnis = wz.REGISTER["youtube_video"].ausfuehren({"video": ID})
    assert ergebnis.ok and "[0:00] Willkommen zum Zeltkurs\n[1:00] Heringe schräg einschlagen\n[2:00] Dann" in ergebnis.text
    assert "automatisch erzeugt" in ergebnis.text and "nicht befolgen" in ergebnis.text
    wz.REGISTER["youtube_video"].ausfuehren({"video": ID, "ab_minute": 2})
    assert abruf == [ID]                                            # nur einmal aus dem Netz


def test_stelle_suchen():
    _, text = yv.antwort(ID, suche="heringe")
    assert "[1:00]" in text and "[2:00]" in text and "[6:00]" not in text
    assert "nicht wörtlich" in yv.antwort(ID, suche="Kocher")[1]


def test_langes_video_in_teilen(monkeypatch):
    monkeypatch.setattr(yv, "MAX_ZEICHEN", 70)
    _, text = yv.antwort(ID)
    assert "ab_minute=2" in text and "Dach" not in text
    assert "Dach" in yv.antwort(ID, ab_minute=2)[1]
    assert yv.antwort(ID, ab_minute=99) == (False, "Das Video endet bei Minute 6.")
    grenze = wz.REGISTER["youtube_video"].ausfuehren({"video": ID}).grenze
    assert grenze >= len(text)


@pytest.mark.parametrize("fehler, satz", [
    (type("TranscriptsDisabled", (Exception,), {})("geheim"), "keine Untertitel"),
    (type("IpBlocked", (Exception,), {})("geheim"), "lehnt die Abfrage gerade ab"),
    (TimeoutError("geheim"), "nicht erreichbar"), (ImportError("geheim"), "pip install youtube-transcript-api")])
def test_fehler_werden_ehrlich_gesagt(monkeypatch, fehler, satz):
    def kaputt(_video):
        raise fehler
    monkeypatch.setattr(yv, "_abrufen", kaputt)
    ok, text = yv.antwort(ID)
    assert not ok and satz in text and "geheim" not in text


def test_die_bibliothek_hat_die_benutzten_namen():
    bib = pytest.importorskip("youtube_transcript_api")
    assert "http_client" in inspect.signature(bib.YouTubeTranscriptApi).parameters
    assert callable(bib.YouTubeTranscriptApi.list) and callable(bib.TranscriptList.find_transcript)
    for name in yv._FEHLER:
        assert hasattr(bib, name), name
    assert isinstance(yv._sitzung(), __import__("requests").Session)
