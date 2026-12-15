"""Tests für die Auftragserkennung (Fehlklassifikation von Meta-Gesprächen)."""
import os
import sys

BACKEND = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BACKEND)

from app.services.auftrags_erkennung import ist_auftrag  # noqa: E402


def test_meta_kommunikation_ist_kein_auftrag():
    """Meta-Gespräch (Lob über Hermes/Agent) darf NICHT als Coding erkannt werden."""
    msg = "Super, du hast was geschafft. Das sieht doch gut aus. Da ist quasi immer noch ein kleines Problem mit der Kommunikation zwischen Hermes und diesem Agenten hier."
    ok, _, _, _ = ist_auftrag(msg)
    assert ok is False, "Meta-Gespräch wurde fälschlich als Coding-Auftrag erkannt"


def test_frage_nach_zustand_kein_auftrag():
    ok, _, _, _ = ist_auftrag("Wie ist der aktuelle Stand des Projekts?")
    assert ok is False


def test_echter_coding_auftrag_erkannt():
    ok, _, kat, _ = ist_auftrag("Baue einen neuen /health-Endpoint in der FastAPI-App")
    assert ok is True
    assert kat in ("feature", "bug", "refactor", "frage")


def test_lese_frage_ohne_arbeitsverb_kein_auftrag():
    """'Lies den Inhalt meiner Lebenslauf-Datei' ist EINE FRAGE (Datei lesen),
    kein Coding-Auftrag. Regression: Der Tautologie-Bug (hat_verb immer True)
    delegierte sie früher fälschlich an Hermes − der Agent fand die Datei in
    seiner Umgebung nicht und sagte 'musst du hochladen'."""
    ok, _, _, _ = ist_auftrag(
        "Lies den Inhalt meiner Lebenslauf-Datei und fasse die wichtigsten Stationen zusammen."
    )
    assert ok is False
    ok, _, _, _ = ist_auftrag("Was steht in meinem Lebenslauf?")
    assert ok is False


def test_auftrags_verb_erkennen_echt():
    """Ein Auftrags-Verb im Satz (nicht Satzanfang) wird erkannt.
    'bitte baue' beginnt nicht mit dem Verb, das `startswith`-Signal greift
    also nicht — der Wort-Check muss das Verb 'baue' trotzdem finden."""
    ok, _, _, _ = ist_auftrag("Bitte baue einen Test im Backend.")
    assert ok is True


def test_wochenrueckblick_frage_ist_kein_auftrag():
    """Regression (12.12.2026, Issue #373): 'Erzähle mir über meine letzte
    Woche ... verhaltenstherapeutisch' wurde früher als PC-Auftrag ins
    Auftragsbuch geschrieben und von Orbi im Sprachmodus als 'aktiver
    Wochenrückblick-Auftrag' vorgelesen (sechsfach, nahezu identisch)."""
    ok, _, _, _ = ist_auftrag(
        "Erzähle mir über meine letzte Woche, also von letzten Montag bis heute. "
        "Also, ähm, eigentlich verhaltenstherapeutisch, bitte."
    )
    assert ok is False
    ok, _, _, _ = ist_auftrag("Erzähle mir mal, wie meine Woche so war. Was habe ich gemacht?")
    assert ok is False


def test_weitere_sprachfetzen_kein_auftrag():
    """Die übrigen Vorfallmuster aus dem Handy-Auftragsbuch (Issue #373) —
    alle dürfen NICHT als Coding-Auftrag erkannt werden."""
    faelle = (
        "Was kannst du mir zu meinem, ähm, zu meinem Musikhören auf Spotify erzählen?",
        "Welcher stand hat unsere Software?",
        "Hast du Errinerungen mein Rezept der Quiche mal mit Claude oder Gemini besprochen?",
        "Nee, hat mich einfach auch nur, dass man das quasi jetzt alles schon machen kann.",
        "Was ist auf diesem Foto?",
    )
    for satz in faelle:
        ok, _, _, _ = ist_auftrag(satz)
        assert ok is False, f"Sprachfetzen wurde als Auftrag erkannt: {satz}"


def test_wochenbericht_mit_arbeitsverb_bleibt_auftrag():
    """Gegenprobe zu Issue #373: Ein echter Arbeitsauftrag zum Thema Wochenbericht
    muss weiterhin erkannt werden — die Sperre wirkt nur auf Gesprächsfragen."""
    ok, _, _, _ = ist_auftrag("Erstelle einen Wochenbericht-Endpoint im Backend.")
    assert ok is True
