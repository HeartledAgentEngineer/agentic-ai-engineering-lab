"""Das Auftragsbuch zeigt in Tests nie auf die echte Datei (11.11.2026).

Befund: Chat-Tests mit Buch-Fallback (z. B. ``test_conv_code_mit_bild_delegiert_an_hermes_statt_vision``)
schrieben über ``auftrag_service`` in ``personal_ai_agent/auftraege.json``. Im Hauptordner ist das die
echte Datei des Servers; unter ``pytest -n auto`` schrieben mehrere Worker gleichzeitig hinein, und
``os.replace`` brach unter Windows mit ``WinError 5`` ab (ein Test wurde zufällig rot).
"""
from __future__ import annotations

from pathlib import Path

from app.config import settings
from app.services.auftrag_service import auftrag_service


def test_auftragsbuch_liegt_im_tmp_ordner(tmp_path):
    assert tmp_path in auftrag_service._pfad.parents
    assert tmp_path in Path(settings.auftraege_datei).parents


def test_anlegen_beruehrt_die_echte_datei_nicht():
    echt = Path(__file__).resolve().parents[2] / "auftraege.json"
    vorher = echt.stat().st_mtime_ns if echt.exists() else None
    auftrag_service.anlegen("Testauftrag ohne Bedeutung")
    nachher = echt.stat().st_mtime_ns if echt.exists() else None
    assert vorher == nachher
    assert auftrag_service._pfad.exists()
