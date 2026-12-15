"""KI-Geschichte: Ort, Sehenswürdigkeiten und Personen je Bild einbinden (22.11.2026).

Wunsch Sebastian: Der Ort soll richtig in die Geschichte, mit allgemein bekanntem Ortswissen
(Entscheidung „Ortswissen erlaubt“). Die Orte je Bild aus dem Kartenabgleich (Sehenswürdigkeiten,
bekannte Orte, Restaurants) sollen genutzt werden, und die Geschichte soll auf die benannten
Personen der einzelnen Bilder eingehen.

Befund vorher: Der Ort ging nur maskiert (``[LOC_01]``) an das Modell. Es bekam nur die drei
häufigsten Ortsnamen und eine Namensliste für alle Bilder zusammen, ohne Zuordnung zu den Bildern.

Nur erfundene Daten.
"""
from __future__ import annotations

from app.services import erzaehl_service as es
from app.services import geschichte_erzaehlen_ki as kem

BILDER = [
    {"beschreibung": "Zwei Kinder bauen eine Sandburg.", "personen": ["Lena", "Tom"],
     "ort": "Hafenrestaurant (restaurant), Beispielstadt"},
    {"beschreibung": "Eine Frau blickt über die Bucht.", "personen": ["Oma Erna"], "ort": ""},
]


class FakeClient:
    def __init__(self):
        self.aufrufe = []

    def chat_completion(self, messages, **kwargs):
        self.aufrufe.append(messages)
        return {"choices": [{"message": {"content": "Eine Geschichte."}}],
                "usage": {"cost": 0.0001}}


def test_bilder_stehen_mit_ort_und_personen_in_der_nachricht():
    text = kem.baue_nachricht(titel="Inselurlaub", ort="Beispielinsel", bilder=BILDER,
                              personen=["Lena", "Tom", "Oma Erna"], anzahl_dateien=2,
                              perspektive="erzaehler")
    assert "Zwei Kinder bauen eine Sandburg. (Ort: Hafenrestaurant (restaurant), Beispielstadt; zu sehen: Lena, Tom)" in text
    assert "Eine Frau blickt über die Bucht. (zu sehen: Oma Erna)" in text


def test_ortswissen_erlaubt_wenn_ort_da():
    text = kem.SYSTEM_PROMPT + "\n" + kem.baue_nachricht(ort="Beispielinsel", perspektive="erzaehler")
    assert "allgemein bekanntes" in text
    assert "Sehenswürdigkeiten" in text


def test_ohne_ort_kein_ortswissen():
    text = kem.baue_nachricht(titel="Geburtstag", perspektive="erzaehler")
    assert "allgemein bekanntes" not in text


def test_personen_je_bild_regel():
    text = kem.baue_nachricht(bilder=BILDER, perspektive="erzaehler")
    assert "auf den einzelnen Bildern" in text


def test_ort_geht_unmaskiert_personen_maskiert_an_das_modell():
    client = FakeClient()
    erg = kem.erzaehle_geschichte(titel="Inselurlaub", ort="Beispielinsel", bilder=BILDER,
                                  personen=["Lena", "Tom", "Oma Erna"], anzahl_dateien=2,
                                  perspektive="erzaehler", client=client)
    assert erg["ok"]
    gesendet = client.aufrufe[0][1]["content"]
    assert "Beispielinsel" in gesendet
    assert "Hafenrestaurant" in gesendet
    assert "[LOC_" not in gesendet
    assert "Lena" not in gesendet


def test_anlass_geschichte_reicht_bilder_mit_ort_und_personen_weiter(monkeypatch):
    from app.services import gruppen_quiz

    monkeypatch.setattr(es, "ereignis_detail", lambda k: {
        "titel": "Inselurlaub", "datum": "2025-07-03", "datei_kennungen": ["11", "12"],
        "anzahl_dateien": 2})
    monkeypatch.setattr(es, "bilder_info", lambda k: {
        "orte": ["Beispielstadt"],
        "bilder": {"11": {"beschreibung": "Zwei Kinder bauen eine Sandburg.",
                          "ort": {"landmarke": "Hafenrestaurant", "art": "restaurant", "ort": "Beispielstadt"},
                          "datum": None},
                   "12": {"beschreibung": "Eine Frau blickt über die Bucht.", "ort": None, "datum": None}}})
    monkeypatch.setattr(es, "_beschreibungen_gesamt_lesen",
                        lambda: {11: "Zwei Kinder bauen eine Sandburg.", 12: "Eine Frau blickt über die Bucht."})
    monkeypatch.setattr(es, "eigene_notizen", lambda k, f: [])
    monkeypatch.setattr(gruppen_quiz, "personen_auf_bildern", lambda f: {
        "bilder": {"11": {"namen": ["Lena", "Tom"]}, "12": {"namen": ["Oma Erna"]}}})
    erfasst = {}

    def _fang(**kwargs):
        erfasst.update(kwargs)
        return "Text", "vorlage", None

    monkeypatch.setattr(es, "_erzaehle_text", _fang)
    es.anlass_geschichte_generieren(ereignis_kennung="anlass-x", perspektive="erzaehler")
    assert erfasst["bilder"] == BILDER


def test_ort_text_aus_kartenabgleich():
    assert es._ort_text({"landmarke": "Leuchtturm", "art": "lighthouse", "ort": "Beispielstadt"}) == \
        "Leuchtturm (lighthouse), Beispielstadt"
    assert es._ort_text({"landmarke": "", "art": "", "ort": "Beispielstadt"}) == "Beispielstadt"
    assert es._ort_text({"landmarke": "Beispielstadt", "art": "", "ort": "Beispielstadt"}) == "Beispielstadt"
    assert es._ort_text(None) == ""


def test_bilder_ohne_angaben_fallen_weg_und_obergrenze(monkeypatch):
    monkeypatch.setattr(es, "_beschreibungen_gesamt_lesen", lambda: {1: "Ein Boot im Hafen."})
    erg = es._bilder_fuer_geschichte(["1", "2", "3"], {}, {"3": {"namen": ["Tom"]}})
    assert erg == [{"beschreibung": "Ein Boot im Hafen.", "personen": [], "ort": ""},
                   {"beschreibung": "", "personen": ["Tom"], "ort": ""}]
    viele = es._bilder_fuer_geschichte([str(i) for i in range(50)], {},
                                       {str(i): {"namen": ["Tom"]} for i in range(50)}, max_bilder=5)
    assert len(viele) == 5


def test_bild_geschichte_ort_aus_kartenabgleich_lesbar(monkeypatch):
    """Prüfbefund 22.11.2026: Der Einzelbild-Weg schickte den Ort als ``str(dict)``."""
    monkeypatch.setattr(es, "ereignis_detail", lambda k: {"titel": "Inselurlaub", "datum": "2025-07-03"})
    monkeypatch.setattr(es, "bilder_info", lambda k: {"bilder": {"11": {
        "beschreibung": "Zwei Kinder bauen eine Sandburg.",
        "ort": {"landmarke": "Hafenrestaurant", "art": "restaurant", "ort": "Beispielstadt"},
        "datum": "2025-07-03"}}})
    monkeypatch.setattr(es, "beschreibung_holen", lambda f: "Zwei Kinder bauen eine Sandburg.")
    monkeypatch.setattr(es, "eigene_notizen", lambda k, f: [])
    erfasst = {}

    def _fang(**kwargs):
        erfasst.update(kwargs)
        return "Text", "vorlage", None

    monkeypatch.setattr(es, "_erzaehle_text", _fang)
    es.ki_geschichte_generieren(11, perspektive="erzaehler", ereignis_kennung="anlass-x")
    assert erfasst["ort"] == "Hafenrestaurant (restaurant), Beispielstadt"
