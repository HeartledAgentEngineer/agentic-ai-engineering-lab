"""Die ganze App per Sprache bedienen (Issue #62): Ziele, Schliessen, Eintragen mit Bestaetigung."""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

import pytest

from app.services import sprachbefehl_service as sb
from app.services.voice_session import VoiceSession, VoiceSessionManager  # noqa: F401
from app.services import voice_session

APP_JS = Path(__file__).resolve().parents[2] / "frontend" / "app.js"


def _aktion(text):
    e = sb.analysiere_sprachbefehl(text)
    return (e["aktion"], e["parameter"]) if e["ist_befehl"] else None


@pytest.mark.parametrize("text, ziel", [
    ("Öffne Sonos.", "sonos"), ("Zeig mir meine Konzerte", "concertify"), ("Wechsle zu Orbit", "orbit"), ("Zeig mir die Orbit-Übersicht", "orbit-aufgaben"),
    ("Öffne die Mahlzeiten", "mahlzeiten"), ("Zeig mir den Schlaf!", "schlaf"),
    ("Bitte öffne den Tagesablauf", "tagesablauf"), ("Wochenansicht anzeigen", "alltag-woche"),
    ("Zeige die Tagesansicht", "alltag-tag"), ("Öffne das Gedächtnis", "gedaechtnis"),
    ("Zeig mir meine Erinnerungen", "gedaechtnis"), ("Öffne den Selbsttest", "selbsttest"),
    ("Öffne die Modellauswahl", "modelle"), ("Menü öffnen", "menue"),
])
def test_jedes_ziel_ist_erreichbar(text, ziel):
    assert _aktion(text) == ("ziel_oeffnen", {"ziel": ziel})


@pytest.mark.parametrize("text", [
    "Wie war mein Schlaf letzte Woche?", "Zeig mir den Schlaf der letzten Woche und was mir auffällt",
    "Was steht in meinen Erinnerungen über den Urlaub?", "Welche Modelle gibt es?",
    "Trag ein Kilo Mehl nach oben", "Kannst du mir beim Eintragen helfen?", "Ich will die Nachricht nicht absenden",
])
def test_fragen_bleiben_fragen(text):
    assert _aktion(text) is None


def test_ziele_stimmen_mit_der_oberflaeche_ueberein():
    block = re.search(r"const SPRACH_ZIELE = \{(.*?)\n\};", APP_JS.read_text(encoding="utf-8"), re.S).group(1)
    assert re.findall(r"^    '([a-z-]+)':", block, re.M) == [z[0] for z in sb.ZIELE]


@pytest.mark.parametrize("text, inhalt", [
    ("Trag ein: 14 Uhr Spaziergang", "14 Uhr Spaziergang"),
    ("Trage bitte ein, dass ich gut geschlafen habe und dann Kaffee getrunken habe",
     "ich gut geschlafen habe und dann Kaffee getrunken habe"),
    ("Trag ein 14 Uhr Spaziergang", "14 Uhr Spaziergang"),
    ("Trag Spaziergang am Nachmittag in den Alltag ein.", "Spaziergang am Nachmittag"),
    ("Neuer Alltagseintrag: Gitarre geübt", "Gitarre geübt"),
])
def test_eintrag_wird_nur_vorbereitet(text, inhalt):
    assert _aktion(text) == ("alltag_vorbereiten", {"text": inhalt})


def test_bestaetigen_absenden_schliessen():
    assert _aktion("Eintragen")[0] == "alltag_eintragen"
    assert _aktion("Ja, bitte eintragen.")[0] == "alltag_eintragen"
    assert _aktion("Absenden")[0] == "absenden"
    assert _aktion("Schließ das Fenster")[0] == "schliessen"
    assert _aktion("Mach das Menü zu")[0] == "schliessen"


def test_bestaetigung_nie_als_teil_einer_kette():
    e = sb.analysiere_sprachbefehl("Öffne den Tagesablauf und eintragen")
    assert [a["aktion"] for a in e["aktionen"]] == ["ziel_oeffnen"]
    assert sb.analysiere_sprachbefehl("eintragen und absenden")["ist_befehl"] is False


def test_erinnerung_und_notiz_werden_unterschieden():
    assert _aktion("Erinnerung: Rad reparieren") == ("notiz_hinzufuegen", {"text": "Rad reparieren", "art": "erinnerung"})
    assert _aktion("Notiz: Rad reparieren")[1]["art"] == "notiz"


def _turns(monkeypatch, *texte):
    """Laesst Saetze durch ein Gespraech laufen; liefert je Satz die Aktion oder ``None`` (= ans Modell)."""
    verlauf = []

    async def lauf():
        sitzung = VoiceSession(session_id="test")
        p = next(k for k in vars(voice_session).values()
                 if isinstance(k, type) and hasattr(k, "process_text_turn"))(sitzung)

        async def nichts(*a, **k):
            return None

        async def modell(text, gen):
            verlauf.append(None)

        monkeypatch.setattr(p, "_chat_event_async", nichts)
        monkeypatch.setattr(p, "_run_tts_queue_consumer", nichts)
        monkeypatch.setattr(p, "_stream_openrouter_sentences", modell)
        for text in texte:
            await p.process_text_turn(text)
            while not p.speaker_output_queue.empty():
                e = p.speaker_output_queue.get_nowait()
                if e["type"] == "befehl_ergebnis":
                    verlauf.append(e["data"]["aktion"])
    asyncio.run(lauf())
    return verlauf


def test_kette_mit_vorbereitetem_eintrag_laesst_sich_bestaetigen(monkeypatch):
    assert _turns(monkeypatch, "Öffne den Tagesablauf und trag ein: 14 Uhr Spaziergang", "eintragen")[-1] == "alltag_eintragen"


def test_im_gespraech_gilt_die_bestaetigung_nur_direkt_danach(monkeypatch):
    assert _turns(monkeypatch, "Ja, bitte eintragen") == [None]
    assert _turns(monkeypatch, "Trag ein: 14 Uhr Spaziergang", "eintragen", "eintragen") == [
        "alltag_vorbereiten", "alltag_eintragen", None]
    assert _turns(monkeypatch, "Trag ein: 14 Uhr Spaziergang", "Wie wird das Wetter?", "ja, eintragen") == [
        "alltag_vorbereiten", None, None]
