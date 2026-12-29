# Diese Tests hat ein fremder Prüfer geschrieben: Codex am 29.12.2026. Der Entwickler ändert sie nicht.
# Muss ein Test später mit dem Code mitwachsen, steht darunter eine Zeile „angepasst“ mit dem Grund.
# fremdtest: nr=857 pruefer=codex modell=gpt-6-sol runde=2 module=issue_anlegen,leitwarte_ui,orbi_auftrag,orbi_bezug,orbi_sitzung pruefsumme=9d88bc122283a903
from __future__ import annotations

import time

from orbitdesk import orbi_bezug, orbi_planer, orbi_sitzung


def _wartender_vorschlag(monkeypatch, schritte):
    sitzung = orbi_sitzung.Sitzung()
    plan = orbi_planer.Plan(
        tuple(orbi_planer.Schritt("aufgabe_anlegen", args) for args in schritte)
    )
    sitzung.ausstehend = (plan, time.monotonic(), "Erfundene Wünsche")
    monkeypatch.setattr(sitzung, "_themen", lambda: [])
    monkeypatch.setattr(
        sitzung, "_abschliessen", lambda _ausgabe, antwort, *_a, **_k: antwort
    )
    lauf = orbi_sitzung.neuer_lauf()
    ausgabe = orbi_sitzung._Ausgabe(lambda _satz: None, None, {}, lauf)
    return sitzung, plan, lauf, ausgabe


def test_die_nutzerangabe_hat_vorrang_vor_der_antwort_aus_derselben_runde(monkeypatch):
    monkeypatch.setattr(
        orbi_bezug.chat_inspektor, "ist_sensibles_thema", lambda _projekt: False
    )
    verlauf = [{
        "aeusserung": "Zeig mir die Aufgaben in OrbitDesk.",
        "antwort": "In OrbitDesk gibt es Aufgaben. In Concertify ebenfalls.",
        "nur_lokal": True,
    }]

    bezug = orbi_bezug.lesen(
        "Dazu noch die Knopfgröße ändern.",
        verlauf,
        ["orbitdesk", "concertify"],
        {"issues": []},
    )

    assert "neueste zuerst: orbitdesk, concertify." in bezug
    assert "gibt es Aufgaben" not in bezug


def test_eine_fremde_aufgabennummer_ersetzt_den_vorschlag_nicht(monkeypatch):
    sitzung, alter_plan, lauf, ausgabe = _wartender_vorschlag(monkeypatch, [{
        "thema": "orbitdesk",
        "titel": "Schrift auf der Karte vergrößern",
        "text": "Die Beschriftung ist schwer lesbar.",
    }])
    lauf.board_fn = lambda: {"issues": [{
        "nummer": 91,
        "titel": "Concertify: Konzertkarte ergänzen",
        "labels": ["projekt:concertify"],
    }]}

    sitzung._lieber_ergaenzen(91, "Ergänz es bei Aufgabe 91", ausgabe)

    assert sitzung.ausstehend[0] is alter_plan


def test_zwei_wuensche_werden_nicht_in_eine_fremde_aufgabe_gepresst(monkeypatch):
    sitzung, alter_plan, _lauf, ausgabe = _wartender_vorschlag(monkeypatch, [
        {
            "thema": "orbitdesk",
            "titel": "Schrift auf der Karte vergrößern",
            "text": "Die Beschriftung ist schwer lesbar.",
        },
        {
            "thema": "concertify",
            "titel": "Konzertsuche verbessern",
            "text": "Die Suche soll Städte finden.",
        },
    ])

    sitzung._lieber_ergaenzen(41, "Ergänz es bei Aufgabe 41", ausgabe)
    neuer_plan = sitzung.ausstehend[0]

    assert neuer_plan is alter_plan or (
        len(neuer_plan.schritte) == 2
        and any(
            schritt.werkzeug == "aufgabe_anlegen"
            and schritt.args.get("thema") == "concertify"
            for schritt in neuer_plan.schritte
        )
    )


def test_ein_unbestimmter_titel_bekommt_durch_schriftfarbe_im_text_keine_schnelle_spur():
    assert orbi_bezug.spur(
        "Kontrast verbessern",
        "Nur die Schriftfarbe des Knopfes ändern.",
    ) == "Normal"


def test_aufgabennummer_null_ist_keine_gueltige_ergaenzung():
    assert orbi_bezug.ergaenzen_bei("Ergänz es bei Aufgabe 0") is None
