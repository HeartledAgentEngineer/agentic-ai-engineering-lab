"""Tests fuer das Best-Practice-Tor (tor.py).

Prueft die selektive Testauswahl (Impact-Analyse), die xdist-Erkennung und die
sichere Rueckfallebene auf die Gesamtsuite.
"""
from __future__ import annotations

import sys
from pathlib import Path

# tor.py importieren
TOR_DIR = Path(__file__).resolve().parents[2] / "tools" / "gate"
if str(TOR_DIR) not in sys.path:
    sys.path.insert(0, str(TOR_DIR))

import tor  # noqa: E402


def test_finde_relevante_tests_direkte_testdatei():
    geaendert = ["02_Softwareentwicklung_IT/personal_ai_agent/backend/tests/test_laeuft.py"]
    tests = tor.finde_relevante_tests(geaendert)
    assert tests == [tor.GRUNDTEST, "tests/test_laeuft.py"]


def test_finde_relevante_tests_gruppen():
    geaendert = [
        "02_Softwareentwicklung_IT/personal_ai_agent/backend/app/router/gruppen.py",
        "02_Softwareentwicklung_IT/personal_ai_agent/backend/app/services/gruppen_quiz.py",
    ]
    tests = tor.finde_relevante_tests(geaendert)
    assert len(tests) > 0
    assert "tests/test_gruppen_quiz.py" in tests
    # Keine unbeteiligten Tests
    assert "tests/test_whatsapp_db_import.py" not in tests


def test_finde_relevante_tests_erzaehlen():
    geaendert = ["02_Softwareentwicklung_IT/personal_ai_agent/backend/app/services/erzaehl_service.py"]
    tests = tor.finde_relevante_tests(geaendert)
    assert "tests/test_erzaehlen_bilder_info.py" in tests or "tests/test_erzaehlen.py" in tests


def test_finde_relevante_tests_pii():
    geaendert = ["02_Softwareentwicklung_IT/personal_ai_agent/backend/app/services/pii_shield.py"]
    tests = tor.finde_relevante_tests(geaendert)
    assert "tests/test_pii_shield.py" in tests


def test_finde_relevante_tests_voice_session():
    geaendert = ["02_Softwareentwicklung_IT/personal_ai_agent/backend/app/router/voice_stream.py"]
    tests = tor.finde_relevante_tests(geaendert)
    assert "tests/test_voice_session.py" in tests


def test_finde_relevante_tests_frontend():
    geaendert = [
        "02_Softwareentwicklung_IT/personal_ai_agent/frontend/index.html",
        "02_Softwareentwicklung_IT/personal_ai_agent/frontend/tests/test_tab_leiste.js",
        "02_Softwareentwicklung_IT/personal_ai_agent/docs/anlaesse-fotos-personen-roadmap.md",
    ]
    tests = tor.finde_relevante_tests(geaendert)
    assert "tests/test_frontend_node.py" in tests


PROJEKT = "02_Softwareentwicklung_IT/personal_ai_agent/"


def test_zentrale_dateien_loesen_den_kurztest_aus_nicht_alles():
    """#666: Die volle Suite laeuft auf GitHub, lokal genuegt der Grundtest samt gleichnamiger Tests."""
    for kern in ("app/config.py", "app/main.py", "app/sicherheit.py", "app/models.py", "pytest.ini", "tests/conftest.py"):
        tests = tor.finde_relevante_tests([f"{PROJEKT}backend/{kern}"])
        assert tor.GRUNDTEST in tests and "tests/" not in tests, kern
        assert len(tests) <= 5, f"{kern}: {len(tests)} Dateien sind kein Kurztest"
    assert "tests/test_sicherheit_herkunft.py" in tor.finde_relevante_tests([f"{PROJEKT}backend/app/sicherheit.py"])


def test_skripte_und_werkzeuge_finden_ihre_tests_ueber_die_nennung():
    tests = tor.finde_relevante_tests([f"{PROJEKT}tools/handy/whatsapp_importieren.py"])
    assert "tests/test_whatsapp_index_import.py" in tests
    tests = tor.finde_relevante_tests([f"{PROJEKT}termux/tls-umstellung.sh"])
    assert "tests/test_backend_start_stopp.py" in tests


def test_unbekannte_projektdatei_neben_bekannter_geht_nicht_verloren():
    tests = tor.finde_relevante_tests([f"{PROJEKT}backend/tests/test_laeuft.py", f"{PROJEKT}neu/unbekannt.xyz"])
    assert tests == [tor.GRUNDTEST, "tests/test_laeuft.py"]


def test_geloeschte_testdatei_wird_nicht_aufgerufen():
    assert tor.finde_relevante_tests([f"{PROJEKT}backend/tests/test_gibt_es_nicht.py"]) == [tor.GRUNDTEST]


def test_reine_dokumentation_braucht_nur_den_tor_test():
    assert tor.finde_relevante_tests([f"{PROJEKT}docs/irgendwas.md"]) == ["tests/test_tor.py"]


def test_grundtest_gibt_es():
    assert (tor.BACKEND / tor.GRUNDTEST).is_file()


def test_finde_relevante_tests_tor_tool():
    tests = tor.finde_relevante_tests([f"{PROJEKT}tools/gate/tor.py"])
    assert tests == [tor.GRUNDTEST, "tests/test_tor.py"]


def test_ohne_aenderung_im_projekt_laeuft_alles():
    assert tor.finde_relevante_tests([]) == ["tests/"]
    assert tor.finde_relevante_tests(["irgendeine/unbekannte_datei.xyz"]) == ["tests/"]


def test_xdist_verfuegbarkeit():
    # pytest-xdist wurde installiert
    assert tor.hat_xdist() is True


def test_msys_pfad_wird_zu_windows_pfad():
    """Issue #251: Der pre-commit-Hook (Git-Shell) setzt TOR_PYTHON im MSYS-Format."""
    import os

    if os.name != "nt":
        return
    assert tor.windows_pfad("/c/Beispiel/python.exe") == "C:/Beispiel/python.exe"
    assert tor.windows_pfad("/d/data/python.exe") == "D:/data/python.exe"
    assert tor.windows_pfad("C:/Beispiel/python.exe") == "C:/Beispiel/python.exe"
