"""Gemeinsame Vorrichtungen für alle Backend-Tests."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

# Chat-Verlauf und Chroma nie im Projekt (19.11.2026). ``app.router.chat`` ruft beim Import
# ``chat_verlauf.init(settings.chroma_persist_dir / "conversations.json")`` und lädt den Verlauf
# in den Speicher. Ohne diese Zeile lasen Tests im Projektordner die echten Gespräche und
# schrieben beim nächsten Speichern den Teststand zurück. Die Umgebungsvariable schlägt die
# ``.env`` und muss gesetzt sein, bevor irgendein Test ``app.config`` importiert; deshalb hier
# auf Modulebene und nicht in einer Vorrichtung. Jeder xdist-Worker bekommt einen eigenen Ordner.
os.environ["CHROMA_PERSIST_DIR"] = tempfile.mkdtemp(prefix="paa_test_chroma_")
# Collection-Schutz vor Fixtures; pro Test ersetzt tmp_path diesen Rueckfall.
os.environ["VOICE_TTS_CACHE_DIR"] = tempfile.mkdtemp(prefix="paa_test_voice_tts_")

# Namen der Angehoerigen (#220): Tests laufen IMMER mit den synthetischen
# Beispielnamen - egal ob auf dem Rechner eine echte ``personen.local.json``
# liegt. Die Umgebungsvariable schlaegt die lokale Datei und muss vor dem
# Import von ``app.services.personen`` gesetzt sein; deshalb hier auf
# Modulebene. Wer die lokale Variante pruefen will, setzt sie im Test selbst
# (``monkeypatch.setenv``), siehe ``test_personen_lokal.py``.
os.environ["PERSONEN_DATEI"] = str(Path(__file__).resolve().parents[1] / "personen.example.json")


@pytest.fixture(autouse=True)
def _chatverlauf_nie_im_projekt(tmp_path, monkeypatch):
    """Jeder Test schreibt den Chat-Verlauf in seinen eigenen tmp-Ordner (19.11.2026).

    Zusätzlich zur Umleitung von ``CHROMA_PERSIST_DIR`` oben: So teilen sich Tests im selben
    Worker keine Verlaufsdatei, und Tests, die ``chat_verlauf.init`` selbst rufen, setzen das
    wie bisher für sich neu.
    """
    from app.services import chat_verlauf

    monkeypatch.setattr(chat_verlauf, "_verlauf_datei", str(tmp_path / "conversations.json"))
    monkeypatch.setattr(chat_verlauf, "_persist_dir", str(tmp_path))


@pytest.fixture(autouse=True)
def _keine_echten_erzaehl_modellaufrufe(monkeypatch):
    """Kein Test ruft je das echte Erzähl-Modell (ZDR/Netz) auf.

    Seit dem 02.11.2026 formuliert ``erzaehl_service`` die Geschichte per KI, sobald
    ein OpenRouter-Schlüssel da ist (``geschichte_erzaehlen_ki.verfuegbar()``). Auf
    einem Rechner MIT Schlüssel würden Tests sonst echte Aufrufe starten — langsam,
    kostenpflichtig und nicht reproduzierbar. Darum gilt in Tests der sichere
    Rückfall (die Vorlage) als Standard. Wer den KI-Pfad prüfen will, spielt
    ``verfuegbar``/``erzaehle_geschichte`` im eigenen Test selbst ein (das überschreibt
    diese Vorrichtung für den jeweiligen Test).
    """
    try:
        from app.services import geschichte_erzaehlen_ki as _kem
        monkeypatch.setattr(_kem, "verfuegbar", lambda: False)
    except Exception:
        pass


@pytest.fixture(autouse=True)
def _testserver_als_host_erlauben(monkeypatch):
    """Der TestClient schickt ``Host: testserver``.

    Die Host-Prüfung aus P0 (``app/sicherheit.py``) ließe diesen Namen nicht
    durch. Er wird deshalb **nur in Tests** erlaubt und nach jedem Test über
    ``monkeypatch`` zurückgenommen. Die Middleware liest die Liste bei jeder
    Anfrage neu, darum wirkt das auch für eine schon gebaute App.
    """
    from app.config import settings

    bisher = getattr(settings, "erlaubte_hosts", "") or ""
    monkeypatch.setattr(
        settings, "erlaubte_hosts", ",".join(n for n in (bisher, "testserver") if n)
    )


@pytest.fixture(autouse=True)
def _sitzungen_nie_neben_das_projekt(tmp_path, monkeypatch):
    """Die Sitzungs-Ablage (To-do Punkt 13) zeigt in Tests in einen tmp-Ordner.

    Ohne diese Vorrichtung schriebe jeder Anmelde-Test in die echte Datei neben
    dem Projekt (`.sitzungen.json`) - und die Testdateien schoeben sich
    gegenseitig Sitzungen unter, weil sie den Speicher leeren, die Ablage aber
    bestehen bliebe. Der Lade-Merker wird mit zurueckgesetzt, damit jeder Test
    wieder wie ein frischer Prozess startet.
    """
    from app.config import settings as _settings
    from app.router import auth

    monkeypatch.setattr(_settings, "sitzungen_datei", str(tmp_path / ".sitzungen.json"))
    monkeypatch.setattr(auth, "_SITZUNGEN_GELADEN", None)


@pytest.fixture(autouse=True)
def _auftragsbuch_nie_im_projekt(tmp_path, monkeypatch):
    """Das Auftragsbuch zeigt in Tests in einen tmp-Ordner (11.11.2026).

    Ohne diese Vorrichtung schrieben Chat-Tests mit Buch-Fallback in die echte
    ``auftraege.json`` neben dem Projekt - und unter ``pytest -n auto`` mehrere
    Worker gleichzeitig, sodass ``os.replace`` unter Windows mit WinError 5
    abbrach. Tests, die selbst ``_pfad`` setzen, ueberschreiben das wie bisher.
    """
    from pathlib import Path

    from app.config import settings as _settings
    from app.services.auftrag_service import auftrag_service

    pfad = tmp_path / "auftraege.json"
    monkeypatch.setattr(_settings, "auftraege_datei", str(pfad))
    monkeypatch.setattr(auftrag_service, "_pfad", Path(pfad))


@pytest.fixture(autouse=True)
def _gruppierung_manifest_nie_ins_heimverzeichnis(tmp_path_factory, monkeypatch):
    """Das Manifest des v2-Schreibwegs (Gruppierung v2, Auflage 4) zeigt in Tests in einen tmp-Ordner.

    ``personen_gruppieren.py --verfahren v2 --schreiben`` haengt je Ereignis eine Zeile an
    ``~/foto_sortierung/sicherungen_manifest.jsonl``. Ein Test, der den Schreibweg ueber
    ``main()`` faehrt und keinen ``--manifest`` uebergibt, darf nie das echte Protokoll
    beruehren. Der eigene Ordner (nicht ``tmp_path``) haelt die Ordnerlisten der Tests frei.
    """
    monkeypatch.setenv(
        "GRUPPIERUNG_MANIFEST",
        str(tmp_path_factory.mktemp("manifest_standard") / "sicherungen_manifest.jsonl"))


@pytest.fixture(autouse=True)
def _tageslauf_daten_nie_ins_heimverzeichnis(tmp_path_factory, monkeypatch):
    """Der Datenordner des Tagesimports (C3) zeigt in Tests in einen leeren tmp-Ordner.

    ``/api/tageslauf`` und der Selbsttest-Block lesen sonst ``~/foto_sortierung`` (echte
    Schalterdatei, Bericht, Stand). Tests, die den Dienst pruefen, setzen ``TAGESLAUF_DATEN``
    selbst neu.
    """
    monkeypatch.setenv("TAGESLAUF_DATEN", str(tmp_path_factory.mktemp("tageslauf_standard")))


@pytest.fixture(autouse=True)
def _sonos_nie_echt(tmp_path_factory, monkeypatch):
    """Sonos-Einstellungen und Recovery zeigen in Tests in tmp-Ordner, Orbi→Sonos ist aus.

    Ohne das lasen Tests ``~/sonos_drop.json`` (echte Box-Adressen). Seit S3 (24.11.2026)
    meldet jede Orbi-Verbindung ``orbi_sonos.halten`` – das darf in Tests nie echte Boxen
    ducken. Tests, die die Kopplung prüfen, nehmen ``ORBI_SONOS_KOPPLUNG_AUS`` selbst weg.
    """
    ordner = tmp_path_factory.mktemp("sonos_standard")
    monkeypatch.setenv("SONOS_DROP_PFAD", str(ordner / "sonos_drop.json"))
    monkeypatch.setenv("SONOS_RECOVERY_PFAD", str(ordner / "sonos_recovery.json"))
    monkeypatch.setenv("ORBI_SONOS_KOPPLUNG_AUS", "1")


@pytest.fixture(autouse=True)
def _voice_tts_cache_nie_im_projekt(tmp_path, monkeypatch):
    """Der TTS-Cache von ``voice_session`` zeigt in Tests in einen tmp-Ordner (Issue #107)."""
    monkeypatch.setenv("VOICE_TTS_CACHE_DIR", str(tmp_path / "voice_tts_cache"))
