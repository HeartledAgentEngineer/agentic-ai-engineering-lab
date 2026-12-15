"""Erzähler-Modus der KI-Geschichte: durchgehend dritte Person (22.11.2026).

Befund Sebastian: Im Modus „Erzähler“ schrieb das Modell teils Ich-Sätze und erwähnte ihn,
obwohl er beim Anlass gar nicht dabei war. Ursache: ``baue_nachricht`` stellte nur die
Perspektivzeile um. Alle übrigen Vorgaben blieben in Ich-Form („Meine Erinnerung ist der Kern“,
„Das 'Ich' ist immer der Erzähler“, „mein Bruder“, „Meine Erinnerung dazu: …“), und die
Notizen (vom Verfasser in Ich-Form eingesprochen) sollten „sinngetreu übernommen“ werden.

Nur erfundene Daten.
"""
from __future__ import annotations

from app.services import geschichte_erzaehlen_ki as kem

ERZAEHLER = dict(
    titel="Inselurlaub",
    datum_text="vom 3. bis 7. Juli 2025",
    ort="Beispielinsel",
    personen=["Lena", "Tom", "Oma Erna"],
    beschreibungen=["Zwei Kinder bauen eine Sandburg am Strand."],
    notiz="Ich habe gehört, dass wir jeden Abend am Hafen gegessen haben.",
    anzahl_dateien=5,
    perspektive="erzaehler",
)


def _text(**aenderung):
    werte = dict(ERZAEHLER, **aenderung)
    return kem.SYSTEM_PROMPT + "\n" + kem.baue_nachricht(**werte)


def test_erzaehler_nachricht_enthaelt_keine_ich_vorgaben():
    text = _text()
    for verboten in ("Meine Erinnerung", "meiner Sicht", "Das 'Ich' ist immer", "mein Bruder"):
        assert verboten not in text, f"Ich-Vorgabe im Erzähler-Modus: {verboten}"


def test_erzaehler_notiz_wird_in_dritte_person_umgeschrieben():
    text = _text()
    assert "Ich habe gehört, dass wir jeden Abend am Hafen gegessen haben." in text
    assert "dritte Person" in text
    assert "kein „ich“" in text


def test_verfasser_nicht_dabei_wird_nicht_erwaehnt():
    text = _text()
    assert "Verfasser" in text
    assert "nicht dabei" in text


def test_verfasser_auf_den_bildern_darf_vorkommen():
    text = _text(personen=["Lena", "Sebastian"])
    assert "nicht dabei" not in text


def test_entstehungskontext_im_erzaehler_modus_ohne_ich_erzaehler():
    text = _text(datum_text="im Jahr 2005", personen=["Lena"])
    assert "Der Erzähler hatte damals" not in text
    assert "Die Fotos stammen von den Eltern" in text


def test_ich_modus_bleibt_unveraendert():
    text = _text(perspektive="ich")
    assert "Meine Erinnerung dazu:" in text
    assert "Das 'Ich' ist immer der Erzähler" in text
    assert "nicht dabei" not in text
