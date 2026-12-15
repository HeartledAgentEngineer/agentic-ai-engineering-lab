"""Namen der Angehoerigen kommen aus der lokalen Namensdatei (Issue #220).

Der Code enthaelt keinen echten Namen. ``app.services.personen`` liest
``backend/personen.local.json`` (nicht versioniert) oder - wenn die fehlt -
``backend/personen.example.json`` mit synthetischen Beispielnamen. Diese Tests
belegen beide Wege ueber den gerenderten Prompt.

Erwartete Beispielnamen (aus personen.example.json): zwillingsbruder=Jonas,
vater=Michael, oma=Erika, bruder=Daniel, bekannter=Lumi, person=Lena.
"""
from __future__ import annotations

import json
import os
import threading

import pytest

from app.config import settings
from app.services import faehigkeiten, personen
from app.services.llm_service import llm_service as llm

BEISPIEL = {
    "zwillingsbruder": "Jonas",
    "vater": "Michael",
    "oma": "Erika",
    "bruder": "Daniel",
    "bekannter": "Lumi",
    "person": "Lena",
}

# Synthetische "lokale" Namen - bewusst NICHT die echten und NICHT die
# Beispielnamen, damit beide Wege sicher unterscheidbar sind.
LOKAL = {
    "zwillingsbruder": "Quirin",
    "vater": "Norbert",
    "oma": "Waltraud",
    "bruder": "Bertram",
    "bekannter": "Konrad",
    "person": "Regina",
}


@pytest.fixture(autouse=True)
def _frischer_puffer():
    """Leert Lesepuffer und Warnungsgedaechtnis vor und nach jedem Test."""
    personen.zuruecksetzen()
    yield
    personen.zuruecksetzen()


@pytest.fixture()
def lokale_datei(tmp_path, monkeypatch):
    """Legt eine lokale Namensdatei an und richtet personen darauf aus."""
    pfad = tmp_path / "personen.local.json"
    pfad.write_text(json.dumps(LOKAL), encoding="utf-8")
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))
    return pfad


@pytest.fixture()
def ohne_persoenlichen_prompt(monkeypatch, tmp_path):
    """Biegt den persoenlichen Prompt auf einen nicht vorhandenen Pfad um (Befund 7).

    ``load_system_prompt()`` soll in Tests nie die echte lokale Prompt-Datei des
    Rechners mitlesen - sonst haengt das Ergebnis vom Rechner ab.
    """
    monkeypatch.setattr(
        settings, "system_prompt_local_file", str(tmp_path / "kein-prompt.md")
    )


def test_ohne_lokale_datei_gelten_beispielnamen(monkeypatch):
    """Fehlt die lokale Datei, liefert personen die Beispielnamen."""
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(personen.BEISPIEL_PFAD))
    assert personen.name("zwillingsbruder") == "Jonas"
    assert personen.name("vater") == "Michael"
    assert personen.name("oma") == "Erika"


def test_lokale_datei_hat_vorrang(lokale_datei):
    """Bei vorhandener lokaler Datei kommen deren Namen."""
    assert personen.name("zwillingsbruder") == "Quirin"
    assert personen.name("vater") == "Norbert"
    assert personen.name("oma") == "Waltraud"


def test_fehlende_datei_faellt_auf_beispiele_zurueck(monkeypatch, tmp_path, caplog):
    """Fehlt die konfigurierte Datei, greifen die Beispielnamen - mit Loghinweis."""
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(tmp_path / "gibtsnicht.json"))
    with caplog.at_level("WARNING"):
        namen = personen.namen()
    assert namen["oma"] == "Erika"
    assert any("Namensdatei" in r.message for r in caplog.records)


def test_ohne_variable_und_ohne_standarddatei_einmal_hinweis(monkeypatch, tmp_path, caplog):
    """(Befund 6) Ohne ``PERSONEN_DATEI`` und ohne Standarddatei: Beispielnamen, genau ein Hinweis."""
    monkeypatch.delenv(personen.UMGEBUNG_VARIABLE, raising=False)
    monkeypatch.setattr(personen, "STANDARD_PFAD", tmp_path / "nicht-vorhanden.json")
    with caplog.at_level("WARNING"):
        erster = personen.namen()
        zweiter = personen.namen()
    assert erster["oma"] == "Erika"
    assert erster["person"] == "Lena"
    assert erster == zweiter
    hinweise = [r for r in caplog.records if "Namensdatei" in r.message]
    assert len(hinweise) == 1, f"erwartet genau ein Hinweis, war {len(hinweise)}"


def test_hinweis_feld_taucht_nicht_auf(monkeypatch):
    """(Befund 2) ``_hinweis`` und andere Zusatzfelder landen nicht in ``namen()``."""
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(personen.BEISPIEL_PFAD))
    daten = personen.namen()
    assert "_hinweis" not in daten
    assert set(daten) <= set(personen.SCHLUESSEL)


def test_unvollstaendige_lokale_datei_ergaenzt_beispiele(monkeypatch, tmp_path, caplog):
    """(Befund 3) Fehlende Schluessel kommen aus den Beispielnamen; das Log nennt sie ohne Namen."""
    pfad = tmp_path / "personen.local.json"
    pfad.write_text(json.dumps({"oma": "Waltraud"}), encoding="utf-8")
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))
    with caplog.at_level("WARNING"):
        daten = personen.namen()
    # Lokaler Name hat Vorrang, die uebrigen kommen aus der Beispieldatei.
    assert daten["oma"] == "Waltraud"
    assert daten["vater"] == "Michael"
    assert daten["zwillingsbruder"] == "Jonas"
    # Der Hinweis nennt die fehlenden Schluessel, aber keine Namen.
    treffer = [r.getMessage() for r in caplog.records if "Schluessel" in r.getMessage()]
    assert treffer, "kein Hinweis auf fehlende Schluessel"
    assert "vater" in treffer[0]
    assert "Michael" not in treffer[0]


def test_aenderung_der_datei_wird_neu_gelesen(monkeypatch, tmp_path):
    """(Befund 4) Der Puffer erkennt die Aenderungszeit: geaenderte Datei wird neu gelesen."""
    pfad = tmp_path / "personen.local.json"
    pfad.write_text(json.dumps({"oma": "Erste"}), encoding="utf-8")
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))
    assert personen.name("oma") == "Erste"
    # Zwei Schreibvorgaenge koennen dieselbe mtime_ns haben - deshalb die Zeit
    # ausdruecklich um eine Sekunde vorstellen.
    alt = pfad.stat().st_mtime_ns
    pfad.write_text(json.dumps({"oma": "Zweite"}), encoding="utf-8")
    os.utime(pfad, ns=(alt + 1_000_000_000, alt + 1_000_000_000))
    assert personen.name("oma") == "Zweite"


def test_gerenderter_prompt_zeigt_lokale_namen(lokale_datei, ohne_persoenlichen_prompt):
    """(Nachweis a) Mit lokaler Datei stehen deren Namen im Prompt, nicht die Beispielnamen."""
    prompt = llm.load_system_prompt()
    # Der System-Prompt enthaelt die Platzhalter {{oma}}/{{zwillingsbruder}}.
    assert "Waltraud" in prompt
    assert "Quirin" in prompt
    assert "Erika" not in prompt
    assert "Jonas" not in prompt
    # Keine Platzhalter-Reste im gerenderten Prompt.
    assert "{{" not in prompt


def test_faehigkeits_block_zeigt_lokale_namen(lokale_datei):
    """Auch der Faehigkeiten-Block (Teil des System-Prompts) nennt die lokalen Namen."""
    block = faehigkeiten.faehigkeits_block()
    assert "Waltraud" in block
    assert "Quirin" in block
    assert "{{" not in block


def test_example_namen_ohne_lokale_datei(monkeypatch, ohne_persoenlichen_prompt):
    """Ohne lokale Datei nennt der Prompt die Beispielnamen und keine Platzhalter."""
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(personen.BEISPIEL_PFAD))
    prompt = llm.load_system_prompt()
    assert "Erika" in prompt
    assert "Jonas" in prompt
    assert "{{" not in prompt


def test_beispiele_und_ersetze(monkeypatch):
    """Die Helfer liefern die Zwischen-Gruppe und ersetzen Platzhalter."""
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(personen.BEISPIEL_PFAD))
    assert personen.beispiele() == "Jonas, Erika, Michael"
    assert personen.ersetze("Oma {{oma}}") == "Oma Erika"
    assert personen.ersetze("ohne Platzhalter") == "ohne Platzhalter"


def test_versionierte_dateien_tragen_keine_platzhalter_mehr(monkeypatch):
    """Gegenprobe: Die Beispielnamen-Datei ist vollstaendig und synthetisch."""
    daten = json.loads(personen.BEISPIEL_PFAD.read_text(encoding="utf-8"))
    for schluessel in personen.SCHLUESSEL:
        assert daten.get(schluessel)
    assert BEISPIEL == {k: daten[k] for k in personen.SCHLUESSEL}


# --- Runde 3 (Pruefbefunde R2-1 .. R2-5) ------------------------------------


def test_gleiche_zeit_andere_groesse_wird_neu_gelesen(monkeypatch, tmp_path):
    """(R2-1) Gleiche Aenderungszeit, aber andere Groesse: der Puffer liest neu."""
    pfad = tmp_path / "personen.local.json"
    pfad.write_text(json.dumps({"oma": "Erste"}), encoding="utf-8")
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))
    assert personen.name("oma") == "Erste"
    # Anderer Inhalt mit anderer Groesse, aber derselben Aenderungszeit.
    alt = pfad.stat().st_mtime_ns
    pfad.write_text(json.dumps({"oma": "Zweiteeee"}), encoding="utf-8")
    os.utime(pfad, ns=(alt, alt))
    assert pfad.stat().st_mtime_ns == alt
    assert personen.name("oma") == "Zweiteeee"


def test_geloeschte_datei_belebt_keinen_alten_inhalt(monkeypatch, tmp_path):
    """(R2-1) Datei loeschen und neu anlegen: kein alter Pufferinhalt."""
    pfad = tmp_path / "personen.local.json"
    pfad.write_text(json.dumps({"oma": "AlteOma"}), encoding="utf-8")
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))
    assert personen.name("oma") == "AlteOma"
    pfad.unlink()
    # Fehlende Datei: Beispielname - der alte Pufferinhalt darf nicht aufleben.
    assert personen.name("oma") == "Erika"
    pfad.write_text(json.dumps({"oma": "NeueOma"}), encoding="utf-8")
    assert personen.name("oma") == "NeueOma"


def test_fehlende_datei_dann_unvollstaendig_meldet_beides(monkeypatch, tmp_path, caplog):
    """(R2-3) Rueckfall-Warnung unterdrueckt einen spaeteren Fehlschluessel-Hinweis nicht."""
    pfad = tmp_path / "personen.local.json"
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))
    with caplog.at_level("WARNING"):
        personen.namen()  # Datei fehlt -> Rueckfall-Warnung
        pfad.write_text(json.dumps({"oma": "Waltraud"}), encoding="utf-8")
        personen.namen()  # jetzt unvollstaendig -> Hinweis auf fehlende Schluessel
    rueckfall = [r for r in caplog.records if "Keine lokale Namensdatei" in r.getMessage()]
    fehlend = [r for r in caplog.records if "Schluessel nicht" in r.getMessage()]
    assert len(rueckfall) == 1, f"erwartet 1 Rueckfall-Warnung, war {len(rueckfall)}"
    assert len(fehlend) == 1, f"erwartet 1 Fehlschluessel-Hinweis, war {len(fehlend)}"


def test_platzhalter_im_persoenlichen_prompt(lokale_datei, monkeypatch, tmp_path):
    """(R2-4, B5) Platzhalter im persoenlichen Prompt werden gefuellt."""
    prompt_datei = tmp_path / "system_prompt.local.md"
    prompt_datei.write_text("Meine Oma heisst {{oma}}.", encoding="utf-8")
    monkeypatch.setattr(settings, "system_prompt_local_file", str(prompt_datei))
    prompt = llm.load_system_prompt()
    assert "Waltraud" in prompt
    assert "{{" not in prompt


def test_testsitzung_zeigt_auf_beispieldatei():
    """(R2-5) In einer Testsitzung zeigt PERSONEN_DATEI auf die Beispielnamensdatei."""
    assert os.environ.get(personen.UMGEBUNG_VARIABLE) == str(personen.BEISPIEL_PFAD)
    # Und das Modul liest dann genau diese Beispielnamen.
    assert personen.name("person") == "Lena"


def test_geschichts_prompt_ohne_lokale_testnamen():
    """(R2-5) Beim Import gebildete Konstanten tragen nur Beispielnamen, keine LOKAL-Namen."""
    from app.services import erzaehl_service

    for name in LOKAL.values():
        assert name not in erzaehl_service.GESCHICHTE_SYSTEM_PROMPT


# --- Runde 4 (Pruefbefunde R3-1, R3-2) -------------------------------------


def test_loeschen_neuanlegen_gleiche_zeit_und_groesse_wird_neu_gelesen(monkeypatch, tmp_path):
    """(R3-1) Neuanlegen mit gleicher ``mtime_ns`` **und** Groesse: Dateikennung entscheidet.

    Ohne Zwischenabfrage: Datei anlegen, lesen, loeschen, mit anderem Inhalt
    gleicher Laenge neu anlegen, ``os.utime`` auf dieselbe ``mtime_ns`` setzen,
    lesen. Erwartet werden die neuen Namen. Aendern sich weder Zeit noch
    Groesse, kann nur die Dateikennung (``st_ino``) die neue Datei von der alten
    unterscheiden - genau das prueft dieser Test.
    """
    pfad = tmp_path / "personen.local.json"
    erster = json.dumps({"oma": "Alte"})
    zweiter = json.dumps({"oma": "Neue"})
    # Gleiche Laenge ist Voraussetzung fuer den Test (sonst greift schon die Groesse).
    assert len(erster) == len(zweiter)
    pfad.write_text(erster, encoding="utf-8")
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))
    alt = pfad.stat()
    assert personen.name("oma") == "Alte"
    # Datei loeschen und mit anderem Inhalt gleicher Laenge neu anlegen.
    pfad.unlink()
    pfad.write_text(zweiter, encoding="utf-8")
    # Dieselbe Aenderungszeit wie zuvor erzwingen - die Groesse stimmt ohnehin.
    os.utime(pfad, ns=(alt.st_mtime_ns, alt.st_mtime_ns))
    neu = pfad.stat()
    assert neu.st_mtime_ns == alt.st_mtime_ns
    assert neu.st_size == alt.st_size
    # Auf diesem System ist st_ino nie 0 (Windows: Dateiindex seit Python 3.5)
    # und unterscheidet sich nach dem Neuanlegen - darauf beruht der Befund.
    assert neu.st_ino != 0
    if neu.st_ino == alt.st_ino:
        # Linux (ext4, tmpfs) vergibt die frei gewordene Kennung sofort wieder; dann gibt es kein
        # Merkmal, an dem die neue Datei erkennbar waere. Die Voraussetzung des Tests fehlt hier.
        pytest.skip("Dateisystem vergibt die Dateikennung sofort neu (st_ino gleich)")
    assert personen.name("oma") == "Neue"


def test_zuruecksetzen_leert_unter_sperre(monkeypatch, tmp_path):
    """(R3-2) ``zuruecksetzen()`` leert Puffer und Warnungsgedaechtnis unter ``_sperre``.

    Der Test belegt beides: die Wirkung (Puffer und ``_gemeldet`` sind danach
    leer) **und** dass der Aufruf die Modul-Sperre betritt. Dazu wird die Sperre
    durch einen Spion ersetzt, der das Betreten zaehlt.
    """
    pfad = tmp_path / "personen.local.json"
    pfad.write_text(json.dumps({"oma": "Waltraud"}), encoding="utf-8")
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))
    personen.namen()  # fuellt den Puffer
    with personen._sperre:
        personen._gemeldet.add(("merkmal", "art"))
    assert personen._puffer, "Puffer wurde nicht gefuellt"
    assert personen._gemeldet, "Warnungsgedaechtnis wurde nicht gefuellt"

    class _SpionSperre:
        """Zaehlt das Betreten und reicht an eine echte Sperre weiter."""

        def __init__(self):
            self.betreten = 0
            self._echt = threading.Lock()

        def __enter__(self):
            self.betreten += 1
            self._echt.acquire()
            return self

        def __exit__(self, *ausnahme):
            self._echt.release()
            return False

    spion = _SpionSperre()
    monkeypatch.setattr(personen, "_sperre", spion)
    personen.zuruecksetzen()
    assert spion.betreten == 1, "zuruecksetzen() lief nicht unter der Sperre"
    assert personen._puffer == {}
    assert personen._gemeldet == set()


# --- Runde 5 (Pruefbefund R3-2 Rest) ---------------------------------------


def test_zuruecksetzen_waehrend_lesen_fuellt_puffer_nicht(monkeypatch, tmp_path):
    """(R3-2 Rest) Ein Zuruecksetzen waehrend eines Leselaufs darf den Puffer nicht fuellen.

    ``personen._lesen`` wird durch eine Huelle ersetzt: sie meldet per
    ``threading.Event``, dass das Lesen begonnen hat, wartet auf ein zweites
    Event und ruft erst danach das echte ``_lesen`` auf. Der Hauptthread wartet
    auf das erste Event, ruft ``zuruecksetzen()`` auf (erhoeht die Generation)
    und gibt das zweite Event frei. Danach darf der Pfad keinen Puffereintrag
    haben - sonst haette der Lauf den gerade geleerten Puffer wieder gefuellt.
    Alle Wartezeiten haben Zeitgrenzen, damit der Test bei einem Fehler nicht
    haengt.
    """
    pfad = tmp_path / "personen.local.json"
    pfad.write_text(json.dumps({"oma": "Waltraud"}), encoding="utf-8")
    monkeypatch.setenv(personen.UMGEBUNG_VARIABLE, str(pfad))

    echtes_lesen = personen._lesen
    begonnen = threading.Event()
    freigeben = threading.Event()

    def huelle(p):
        begonnen.set()
        assert freigeben.wait(timeout=5), "Freigabe-Event kam nicht rechtzeitig"
        return echtes_lesen(p)

    monkeypatch.setattr(personen, "_lesen", huelle)

    ergebnis = {}

    def leser():
        ergebnis["daten"] = personen._lesen_gepuffert(pfad)

    faden = threading.Thread(target=leser)
    faden.start()
    assert begonnen.wait(timeout=5), "Lesen begann nicht rechtzeitig"
    personen.zuruecksetzen()
    freigeben.set()
    faden.join(timeout=5)
    assert not faden.is_alive(), "Lesefaden endete nicht"

    assert ergebnis["daten"]["oma"] == "Waltraud"
    assert str(pfad) not in personen._puffer, "Puffer wurde nach dem Leeren wieder gefuellt"
