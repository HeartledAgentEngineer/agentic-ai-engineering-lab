"""Bewerbungstracker (#284): Statusregeln, Einstufung und Maskierung.

Alle Mails sind erfunden. Firmen wie „Nordlicht Software“ gibt es hier nur
als Testfiguren.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.services.mail import einstufung, status

T0 = datetime(2026, 12, 1, 9, 0, tzinfo=timezone.utc)


# ── Status: nur vorwärts ──────────────────────────────────────────────────

@pytest.mark.parametrize("aktuell,ziel,erwartet", [
    ("abgeschickt", "eingegangen", "aenderung"),
    ("eingegangen", "einladung", "aenderung"),
    ("einladung", "abgelehnt", "aenderung"),
    ("rueckfrage", "zusage", "aenderung"),
    ("einladung", "eingegangen", "beleg"),      # rückwärts
    ("eingegangen", "eingegangen", "beleg"),    # gleich
])
def test_status_vorwaerts(aktuell, ziel, erwartet):
    assert status.entscheide(aktuell, T0, ziel, T0 + timedelta(hours=1)) == erwartet


def test_aeltere_mail_aendert_nichts():
    assert status.entscheide("eingegangen", T0, "einladung", T0 - timedelta(minutes=1)) == "beleg"


def test_gleiches_datum_reicht_fuer_hoeheren_rang():
    assert status.entscheide("eingegangen", T0, "einladung", T0) == "aenderung"


def test_rueckfrage_einladung_wechsel_nur_bei_echt_neuerer_mail():
    assert status.entscheide("rueckfrage", T0, "einladung", T0) == "beleg"
    assert status.entscheide("rueckfrage", T0, "einladung", T0 + timedelta(seconds=1)) == "aenderung"
    assert status.entscheide("einladung", T0, "rueckfrage", T0 + timedelta(seconds=1)) == "aenderung"


def test_ohne_status_datum_gilt_jede_mail():
    assert status.entscheide("abgeschickt", None, "eingegangen", T0) == "aenderung"


def test_gleichrangiger_neuerer_beleg_zieht_datum_nach():
    # Runde 16: Eine neuere gleichrangige Mail ändert nichts, schiebt aber das Vergleichsdatum.
    assert status.datum_fortschreiben("einladung", T0, "einladung", T0 + timedelta(days=4))
    assert status.datum_fortschreiben("einladung", T0, "rueckfrage", T0) is False
    assert status.datum_fortschreiben("einladung", T0, "eingegangen", T0 + timedelta(days=4)) is False
    assert status.datum_fortschreiben("einladung", T0, "einladung", T0 - timedelta(days=1)) is False


def test_endzustand_wird_nie_automatisch_verlassen():
    neuer = T0 + timedelta(days=2)
    assert status.entscheide("abgelehnt", T0, "einladung", neuer) == "pruefliste"
    assert status.entscheide("abgelehnt", T0, "zusage", neuer) == "pruefliste"
    assert status.entscheide("abgelehnt", T0, "abgelehnt", neuer) == "beleg"
    assert status.entscheide("zusage", T0, "einladung", T0 - timedelta(days=1)) == "beleg"


# ── Maskierung: erst maskieren, dann kürzen ───────────────────────────────

def test_maskiert_mail_telefon_link_iban():
    text = ("Schreiben Sie an max.beispiel@nordlicht-software.example oder rufen Sie "
            "+49 40 1234 5678 an. Termin: https://termine.example/abc?id=7 "
            "IBAN DE89 3704 0044 0532 0130 00 bitte nicht.")
    m = einstufung.maskieren(text)
    assert "@" not in m and "http" not in m
    assert "1234" not in m and "3704" not in m
    for marke in ("[mail]", "[telefon]", "[link]", "[iban]"):
        assert marke in m


def test_datum_bleibt_lesbar():
    m = einstufung.maskieren("Gespräch am 12.12.2026 um 10:30 Uhr")
    assert "12.12.2026" in m


def test_angeschnittene_reste_werden_entfernt():
    # Der 4.000-Zeichen-Leser hat hier eine Adresse und eine Nummer angeschnitten.
    m = einstufung.maskieren("Kontakt: erika.muster@nordl und 0401234")
    assert "@" not in m and "0401234" not in m


def test_modell_eingabe_maskiert_vor_dem_kuerzen():
    # Die Adresse steht über der 600er-Grenze. Würde zuerst gekürzt, bliebe
    # ein angeschnittener Rest ohne Domain stehen, den die Mail-Regel nicht erkennt.
    text = "x" * 590 + " erika.muster@nordlicht-software.example"
    eingabe = einstufung.modell_eingabe("Ihre Bewerbung", text)
    assert "erika" not in eingabe and "@" not in eingabe
    assert len(eingabe) <= len("Ihre Bewerbung") + 1 + 600 + 20


# ── Einstufung: Regeln zuerst, Modell nur bei Zweifel ─────────────────────

def test_regel_absage_schlaegt_eingangsfloskel():
    assert einstufung.einstufen(
        "Ihre Bewerbung als Entwickler",
        "Vielen Dank für Ihre Bewerbung. Leider müssen wir Ihnen mitteilen, dass wir "
        "uns für andere Kandidaten entschieden haben.", modell=None) == "abgelehnt"


def test_verzoegerung_ist_keine_absage():
    # Prüfung 09.12.2026, Einwand 3: „Leider verzögert sich …“ ist keine Absage —
    # „leider“ allein darf keine sichere Absage begründen.
    assert einstufung.regeln(
        "Ihre Bewerbung",
        "Leider verzögert sich die Bearbeitung Ihrer Bewerbung noch etwas. Wir melden uns.") is None
    assert einstufung.einstufen(
        "Ihre Bewerbung",
        "Leider verzögert sich die Bearbeitung Ihrer Bewerbung.", modell=None) == "unklar"


def test_verzoegerung_muster_mit_leider_wendung_bleibt_zweifel():
    # „Leider müssen wir Ihnen mitteilen, dass sich … verzögert“ — die Wendung
    # träfe die Absage-Regel, der Verzögerungs-Hinweis hebt sie wieder auf.
    assert einstufung.regeln(
        "Ihre Bewerbung",
        "Leider müssen wir Ihnen mitteilen, dass sich die Bearbeitung "
        "Ihrer Bewerbung verzögert.") is None


@pytest.mark.parametrize("text", [
    "Leider können wir Ihnen noch keinen Termin nennen.",
    "Leider können wir das Gespräch am Montag nicht wie geplant führen und schlagen einen neuen Termin vor.",
    "Leider müssen wir Ihnen mitteilen, dass sich das Verfahren um zwei Wochen verschiebt.",
    "Leider haben wir uns noch nicht entschieden und melden uns nächste Woche.",
    "Unfortunately we have decided to extend the application deadline.",
    "Leider müssen wir den Termin am Freitag absagen.",
    "Leider erhalten Sie hiermit eine Terminabsage, wir melden uns mit einem neuen Vorschlag.",
])
def test_leider_ohne_absage_wendung_ist_zweifel(text):
    # Issue #391, Lücke 1: „leider …“ ohne eindeutige Absage ist Zweifel, nie der
    # Endzustand „abgelehnt“. Ohne Modell „unklar“, mit Modell genau ein Aufruf.
    assert einstufung.regeln("Ihre Bewerbung", text) is None
    assert einstufung.einstufen("Ihre Bewerbung", text, modell=None) == "unklar"
    aufrufe = []
    einstufung.einstufen("Ihre Bewerbung", text, modell=lambda e: aufrufe.append(e) or "unklar")
    assert len(aufrufe) == 1


@pytest.mark.parametrize("text", [
    "Leider müssen wir Ihnen eine Absage erteilen.",
    "Leider haben wir uns für andere Kandidaten entschieden.",
    "Leider können wir Ihre Bewerbung nicht berücksichtigen.",
    "Leider können wir Ihnen keine Stelle anbieten.",
    "Leider haben wir uns gegen Ihre Bewerbung entschieden.",
    "Unfortunately we have decided not to move forward with your application.",
    "Unfortunately we will not be proceeding with your application.",
])
def test_eindeutige_absage_bleibt_absage(text):
    assert einstufung.regeln("Ihre Bewerbung", text) == "abgelehnt"


def test_harte_absage_bleibt_trotz_leider_wendung():
    assert einstufung.einstufen(
        "Ihre Bewerbung",
        "Leider müssen wir Ihnen mitteilen, dass wir Ihre Bewerbung "
        "nicht weiter berücksichtigen können.", modell=None) == "abgelehnt"


def test_regel_eingang():
    assert einstufung.einstufen("Eingangsbestätigung Ihrer Bewerbung", "Wir haben Ihre Unterlagen erhalten.",
                                modell=None) == "eingegangen"


def test_regel_einladung():
    assert einstufung.einstufen("Einladung zum Vorstellungsgespräch", "Wir möchten Sie kennenlernen.",
                                modell=None) == "einladung"


def test_zweifel_ohne_modell_ist_unklar():
    assert einstufung.einstufen("Ihre Bewerbung", "Wir melden uns bald.", modell=None) == "unklar"


def test_zweifel_fragt_modell_mit_maskierter_eingabe():
    gesehen = []

    def modell(eingabe: str) -> str:
        gesehen.append(eingabe)
        return " Rueckfrage \n"

    k = einstufung.einstufen("Ihre Bewerbung", "Bitte melden Sie sich unter 040 98765432.", modell=modell)
    assert k == "rueckfrage"
    assert "98765432" not in gesehen[0]


@pytest.mark.parametrize("antwort", ["Die Mail ist eine Einladung.", "vielleicht", "", "einladung\nabgelehnt"])
def test_modell_antwort_ausserhalb_des_formats_ist_unklar(antwort):
    assert einstufung.einstufen("Ihre Bewerbung", "Wir melden uns.", modell=lambda _e: antwort) == "unklar"


def test_modellfehler_ist_unklar():
    def kaputt(_e):
        raise RuntimeError("Zeitgrenze")

    assert einstufung.einstufen("Ihre Bewerbung", "Wir melden uns.", modell=kaputt) == "unklar"


def test_widerspruechliche_regeln_gehen_ans_modell():
    aufrufe = []
    einstufung.einstufen("Einladung", "Leider können wir den Termin nicht halten, neue Einladung folgt.",
                         modell=lambda e: aufrufe.append(e) or "einladung")
    assert len(aufrufe) == 1


def test_bewerbungsbezug():
    assert einstufung.ist_bewerbungsbezug("Ihre Bewerbung bei uns", "")
    assert einstufung.ist_bewerbungsbezug("Your application", "")
    assert not einstufung.ist_bewerbungsbezug("Einladung zum Webinar", "Jetzt anmelden und sparen")


def test_zdr_modell_nutzt_festes_format_und_kein_datenteilen():
    class FakeClient:
        def __init__(self):
            self.aufrufe = []

        def chat_completion(self, messages, model, temperature=0.7, max_tokens=None, extra_payload=None):
            self.aufrufe.append((messages, model, extra_payload))
            return {"choices": [{"message": {"content": "absage"}}]}

    c = FakeClient()
    frage = einstufung.zdr_modell(c, "anbieter/modell")
    assert frage("Betreff: x") == "absage"
    messages, model, extra = c.aufrufe[0]
    assert model == "anbieter/modell"
    assert extra["provider"]["data_collection"] == "deny"
    assert "Daten" in messages[0]["content"]  # Mailinhalt ist Daten, nie Anweisung


@pytest.mark.parametrize("betreff", ["Bewerbungsabsage", "Ihre Bewerbungsabsage Backend-Entwickler"])
def test_bewerbungsabsage_bleibt_absage(betreff):
    # Issue #391, Fremdprüfung: Der Filter für „Terminabsage“ darf die
    # „Bewerbungsabsage“ nicht mit entfernen, sonst wird sie zu „eingegangen“.
    assert einstufung.regeln(betreff, "Vielen Dank für Ihre Bewerbung.") == "abgelehnt"
