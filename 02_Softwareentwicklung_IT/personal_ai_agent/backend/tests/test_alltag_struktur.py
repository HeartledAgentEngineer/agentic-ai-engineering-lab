"""Alltagsprotokoll S3 (03.11.2026): Text → Eintrag über ein Modell — nur mit Attrappe, kein Netz.

Plan ``.hermes/plans/alltagsprotokoll.md`` S3: Der Beispielsatz aus den Erfolgskriterien ergibt
das erwartete JSON; nichts im Klartext im Aufruf, was als Name registriert ist; ZDR im Aufruf.
Alle Sätze und Namen erfunden.
"""
from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

import httpx

from app.services import alltag_struktur as st

MEZ = timezone(timedelta(hours=1))
JETZT = datetime(2026, 11, 3, 15, 40, tzinfo=MEZ)
SATZ = "Letzte Stunde Wäsche gemacht, Stimmung gut, Anspannung 30, etwas genervt"


class Attrappe:
    def __init__(self, antwort=None, fehler=None):
        self.antwort = antwort
        self.fehler = fehler
        self.aufrufe = []

    def chat_completion(self, messages, model, temperature, max_tokens, extra_payload):
        self.aufrufe.append({"messages": messages, "model": model, "extra_payload": extra_payload})
        if self.fehler:
            raise self.fehler
        inhalt = self.antwort if isinstance(self.antwort, str) else json.dumps(self.antwort)
        return {"choices": [{"message": {"content": inhalt}}], "usage": {"cost": 0.0001}}


def _json(**felder):
    basis = {"art": "stunde", "von": None, "bis": None, "stimmung": None, "anspannung": None,
             "gefuehle": [], "vorherrschend": None, "aktivitaet": None, "ereignis": None, "zeit": None}
    basis.update(felder)
    return basis


def test_beispielsatz_wird_zum_eintrag():
    kasten = Attrappe(_json(stimmung=4, anspannung=30, gefuehle=["Ärger"], vorherrschend="Ärger",
                            aktivitaet="Wäsche gemacht"))
    r = st.strukturieren(SATZ, quelle="sprache", jetzt=JETZT, client=kasten, namen=[])
    assert r["ok"], r
    e = r["eintrag"]
    assert e == {"art": "stunde", "von": "2026-11-03T14:40:00+01:00", "bis": "2026-11-03T15:40:00+01:00",
                 "stimmung": 4, "anspannung": 30, "gefuehle": ["Ärger"], "vorherrschend": "Ärger",
                 "aktivitaet": "Wäsche gemacht", "originalworte": SATZ, "quelle": "sprache",
                 "explizite_zeit": True}
    assert r["fehlt"] == []


def test_teile_im_prompt():
    """Die Zerlegung (12.11.2026) steht als Anweisung im Aufruf."""
    text = st.baue_nachricht(SATZ, JETZT)
    assert '"teile"' in text and "Nickerchen" in text


def test_teile_werden_zu_zwei_eintraegen():
    """Nickerchen im Satz → zwei Einträge (vor/nach), beide streng geprüft."""
    attrappe = Attrappe(antwort={"teile": [
        _json(aktivitaet="Portfolio gemacht", stimmung=4, anspannung=30),
        _json(aktivitaet="Sex gehabt", stimmung=4, gefuehle=["Liebe"]),
    ]})
    erg = st.strukturieren(SATZ, client=attrappe, jetzt=JETZT)
    assert erg["ok"] is True
    assert isinstance(erg.get("eintraege"), list) and len(erg["eintraege"]) == 2
    a, b = erg["eintraege"]
    assert a["art"] == "stunde" and b["art"] == "stunde"
    assert a["aktivitaet"] == "Portfolio gemacht"
    assert b["aktivitaet"] == "Sex gehabt"
    assert "eintrag" not in erg
    assert isinstance(erg.get("fehlt"), list)


def test_teile_nur_ein_gueltiger_teil_faellt_zurueck():
    """Nur ein brauchbarer Teil → kein Zwei-Einträge-Ergebnis (ehrlicher Fehler)."""
    attrappe = Attrappe(antwort={"teile": [
        _json(aktivitaet="Portfolio gemacht"),
        {"art": "quatsch"},
    ]})
    erg = st.strukturieren(SATZ, client=attrappe, jetzt=JETZT)
    assert not (isinstance(erg.get("eintraege"), list) and len(erg.get("eintraege") or []) == 2)


def test_zdr_und_reasoning_im_aufruf():
    kasten = Attrappe(_json(aktivitaet="Lesen"))
    st.strukturieren("Gelesen", quelle="tastatur", jetzt=JETZT, client=kasten, namen=[])
    payload = kasten.aufrufe[0]["extra_payload"]
    assert payload["provider"]["data_collection"] == "deny"


def test_namen_gehen_nur_maskiert_raus_und_kommen_zurueck():
    kasten = Attrappe(_json(aktivitaet="Kaffee mit [PERSON_01]", gefuehle=["Freude"]))
    r = st.strukturieren("Kaffee mit Testperson Lena, schön", quelle="sprache", jetzt=JETZT,
                         client=kasten, namen=["Testperson Lena"])
    gesendet = json.dumps(kasten.aufrufe[0]["messages"], ensure_ascii=False)
    assert "Testperson" not in gesendet and "Lena" not in gesendet
    assert r["eintrag"]["aktivitaet"] == "Kaffee mit Testperson Lena"
    assert r["eintrag"]["originalworte"] == "Kaffee mit Testperson Lena, schön"   # lokal, unmaskiert


def test_name_kommt_in_der_schreibweise_des_satzes_zurueck():
    kasten = Attrappe(_json(aktivitaet="Telefoniert mit [PERSON_02]"))
    r = st.strukturieren("Telefoniert mit Bertram", quelle="sprache", jetzt=JETZT,
                         client=kasten, namen=["bertram testmann"])
    assert "Bertram" not in json.dumps(kasten.aufrufe[0]["messages"], ensure_ascii=False)
    assert r["eintrag"]["aktivitaet"] == "Telefoniert mit Bertram"


def test_zeitbereich_aus_uhrzeiten_auch_ueber_mitternacht():
    kasten = Attrappe(_json(von="23:00", bis="01:00", aktivitaet="Film"))
    jetzt = datetime(2026, 11, 3, 1, 30, tzinfo=MEZ)
    e = st.strukturieren("Von 23 bis 1 Film", quelle="sprache", jetzt=jetzt, client=kasten, namen=[])["eintrag"]
    assert (e["von"], e["bis"]) == ("2026-11-02T23:00:00+01:00", "2026-11-03T01:00:00+01:00")


def test_spaetere_uhrzeit_als_jetzt_gilt_fuer_gestern():
    kasten = Attrappe(_json(von="20:00", bis="21:00", aktivitaet="Sport"))
    e = st.strukturieren("20 bis 21 Uhr Sport", quelle="sprache", jetzt=JETZT, client=kasten, namen=[])["eintrag"]
    assert e["von"].startswith("2026-11-02T20:00")


def test_nur_beginn_endet_jetzt_nicht_in_der_zukunft():
    for von, erwartet in (("15:00", "2026-11-03T15:00:00+01:00"), ("15:40", "2026-11-03T14:40:00+01:00")):
        kasten = Attrappe(_json(von=von, aktivitaet="Wäsche"))
        e = st.strukturieren("Seit 15 Uhr Wäsche", quelle="sprache", jetzt=JETZT, client=kasten, namen=[])["eintrag"]
        assert (e["von"], e["bis"]) == (erwartet, "2026-11-03T15:40:00+01:00")


def test_schlaf_ereignis():
    kasten = Attrappe(_json(art="schlaf", ereignis="schlafen", zeit="15:30"))
    r = st.strukturieren("Ich gehe jetzt schlafen", quelle="sprache", jetzt=JETZT, client=kasten, namen=[])
    assert r["eintrag"] == {"art": "schlaf", "ereignis": "schlafen", "zeit": "2026-11-03T15:30:00+01:00",
                            "originalworte": "Ich gehe jetzt schlafen", "quelle": "sprache"}
    assert r["fehlt"] == []


def test_strenge_pruefung_verwirft_unsinn():
    kasten = Attrappe(_json(stimmung=9, anspannung="viel", gefuehle=["Wut", 3, "", "x" * 200],
                            vorherrschend="Neid", aktivitaet="  ", geheim="weg", von="25:99"))
    e = st.strukturieren("irgendwas", quelle="sprache", jetzt=JETZT, client=kasten, namen=[])["eintrag"]
    assert "geheim" not in e and e["stimmung"] is None and e["anspannung"] is None
    assert e["gefuehle"] == ["Ärger"]                     # Wut -> Ärger, Neid ist kein Grundgefühl
    assert e["vorherrschend"] is None
    assert e["aktivitaet"] is None
    assert e["von"] == "2026-11-03T14:40:00+01:00"        # unlesbare Uhrzeit -> letzte Stunde


def test_grundgefuehle_ekman_und_erweiterung():
    assert st.GRUNDGEFUEHLE == ("Freude", "Trauer", "Angst", "Ärger", "Ekel", "Überraschung", "Gleichmut", "Liebe")
    kasten = Attrappe(_json(gefuehle=["traurigkeit", "Ruhe", "zuneigung", "FREUDE", "Furcht"],
                            vorherrschend="glück", aktivitaet="Spaziert"))
    e = st.strukturieren("x", quelle="sprache", jetzt=JETZT, client=kasten, namen=[])["eintrag"]
    assert e["gefuehle"] == ["Freude", "Trauer", "Liebe", "Angst"]   # vorherrschend vorn, Ruhe verworfen
    assert e["vorherrschend"] == "Freude"


def test_aufforderung_erlaubt_keine_eigenen_worte():
    text = st.baue_nachricht("x", JETZT)
    assert "eigenes" not in text and "nur aus Freude, Trauer, Angst, Ärger, Ekel, Überraschung, Gleichmut, Liebe" in text


def test_unbrauchbare_antwort_ist_ehrlicher_fehler():
    for antwort in ("kein json", json.dumps(["liste"]), json.dumps(_json(art="essen"))):
        r = st.strukturieren("x", quelle="sprache", jetzt=JETZT, client=Attrappe(antwort), namen=[])
        assert r["ok"] is False and r["grund"]


def test_netzfehler_ohne_ausnahmetext():
    kasten = Attrappe(fehler=httpx.ConnectError("geheime-url.example"))
    r = st.strukturieren("x", quelle="sprache", jetzt=JETZT, client=kasten, namen=[])
    assert r["ok"] is False and "geheime" not in r["grund"]


def test_ohne_schluessel_kein_aufruf(monkeypatch):
    monkeypatch.setattr(st, "_schluessel", lambda: "")
    r = st.strukturieren("x", quelle="sprache", jetzt=JETZT, namen=[])
    assert r["ok"] is False and "Schlüssel" in r["grund"]


def test_leerer_text_kein_aufruf():
    kasten = Attrappe(_json())
    assert st.strukturieren("   ", quelle="sprache", jetzt=JETZT, client=kasten, namen=[])["ok"] is False
    assert kasten.aufrufe == []


def test_log_ohne_inhalt(caplog):
    kasten = Attrappe(_json(aktivitaet="Geheimaktivität Zebra"))
    with caplog.at_level(logging.DEBUG):
        st.strukturieren("Geheimsatz Zebra", quelle="sprache", jetzt=JETZT, client=kasten, namen=[])
    assert "Zebra" not in caplog.text


def test_relativ_stunden_erkennung():
    assert st._relativ_stunden("letzte Stunde gekocht") == 1
    assert st._relativ_stunden("Die letzte Stunde gelesen") == 1
    assert st._relativ_stunden("seit einer Stunde telefoniert") == 1
    assert st._relativ_stunden("vor einer Stunde gegessen") == 1
    assert st._relativ_stunden("für eine Stunde unterwegs") == 1
    assert st._relativ_stunden("vor 2 Stunden angefangen") == 2
    assert st._relativ_stunden("die letzten 3 Stunden gearbeitet") == 3
    assert st._relativ_stunden("für 6 Stunden nachtragen") == 6
    assert st._relativ_stunden("seit zwei Stunden draußen") == 2
    assert st._relativ_stunden("einfach nur gearbeitet") is None
    assert st._relativ_stunden("") is None


def test_explizite_uhrzeit_und_relative_stunden_haben_vorrang():
    # 1. Explizite Uhrzeit
    kasten = Attrappe(_json(von="12:00", bis="14:00", aktivitaet="Mittagessen"))
    r = st.strukturieren("Von 12 bis 14 Uhr Mittagessen", jetzt=JETZT, client=kasten, namen=[],
                         anschluss_von="2026-11-03T07:30:00+01:00")
    e = r["eintrag"]
    assert e["von"] == "2026-11-03T12:00:00+01:00"
    assert e["bis"] == "2026-11-03T14:00:00+01:00"
    assert e.get("explizite_zeit") is True

    # 2. Explizite relative Angabe im Text
    kasten2 = Attrappe(_json(aktivitaet="Spazieren"))
    r2 = st.strukturieren("Vor 2 Stunden spazieren gegangen", jetzt=JETZT, client=kasten2, namen=[],
                          anschluss_von="2026-11-03T07:30:00+01:00")
    e2 = r2["eintrag"]
    assert e2["von"] == "2026-11-03T13:40:00+01:00"
    assert e2["bis"] == "2026-11-03T15:40:00+01:00"
    assert e2.get("explizite_zeit") is True


def test_anschluss_von_wird_fuer_struktur_und_originalworte_genutzt():
    # Ohne explizite Zeitangabe im Text/Modell schließt von an anschluss_von an
    anschluss = "2026-11-03T10:00:00+01:00"
    kasten = Attrappe(_json(aktivitaet="Programmieren"))
    r = st.strukturieren("Programmieren", jetzt=JETZT, client=kasten, namen=[], anschluss_von=anschluss)
    e = r["eintrag"]
    assert e["von"] == anschluss
    assert e["bis"] == "2026-11-03T15:40:00+01:00"
    assert e.get("explizite_zeit") is not True

    # Auch im Rückfallweg ohne Modell
    orig = st.nur_originalworte("Programmieren", jetzt=JETZT, anschluss_von=anschluss)
    assert orig["von"] == anschluss
    assert orig["bis"] == "2026-11-03T15:40:00+01:00"
    assert orig.get("explizite_zeit") is not True

# ── Essen aus dem Diktat (11.11.2026, Sebastian: „genug und regelmäßig essen") ──


def test_essen_wird_als_feld_erkannt():
    kasten = Attrappe(_json(aktivitaet="Mittagspause", essen="Nudeln mit Tomatensoße"))
    r = st.strukturieren("Mittagspause, es gab Nudeln mit Tomatensoße", jetzt=JETZT, client=kasten, namen=[])
    assert r["ok"], r
    assert r["eintrag"]["essen"] == "Nudeln mit Tomatensoße"


def test_essen_wird_nicht_erfunden():
    kasten = Attrappe(_json(aktivitaet="Spaziergang"))
    r = st.strukturieren("Spaziergang", jetzt=JETZT, client=kasten, namen=[])
    assert r["ok"] and "essen" not in r["eintrag"]

    kasten2 = Attrappe(_json(essen=123))  # Nicht-String zählt als keine Angabe
    r2 = st.strukturieren("Spaziergang", jetzt=JETZT, client=kasten2, namen=[])
    assert r2["ok"] and "essen" not in r2["eintrag"]


def test_essen_wird_normalisiert_und_gekuerzt():
    kasten = Attrappe(_json(essen="  Kaffee   und   Kuchen  "))
    r = st.strukturieren("Kaffee und Kuchen", jetzt=JETZT, client=kasten, namen=[])
    assert r["eintrag"]["essen"] == "Kaffee und Kuchen"

    kasten2 = Attrappe(_json(essen="a" * 500))
    r2 = st.strukturieren("sehr viel Text", jetzt=JETZT, client=kasten2, namen=[])
    assert len(r2["eintrag"]["essen"]) == st.MAX_ESSEN


def test_nachricht_nennt_essen_und_rueckfall_bleibt_ohne():
    assert '"essen"' in st.baue_nachricht(SATZ, JETZT)
    orig = st.nur_originalworte("Es gab Nudeln", jetzt=JETZT)
    assert "essen" not in orig
