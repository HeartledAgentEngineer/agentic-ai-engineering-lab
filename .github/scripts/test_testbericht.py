"""Tests für testbericht.py. Aufruf im Repo-Wurzelordner: python -m pytest -q .github/scripts"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import testbericht  # noqa: E402

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest" tests="4" time="3.5">
  <testcase classname="tests.test_a" name="test_speichert_den_song" file="tests\\test_a.py" time="0.1"/>
  <testcase classname="tests.test_a" name="test_rechnet[fall-1]" file="tests\\test_a.py" time="0.1">
    <failure message="assert 1 == 2&#10;zweite Zeile">Traceback</failure>
  </testcase>
  <testcase classname="tests.sub.test_b" name="test_braucht_daten" time="0.0">
    <skipped type="pytest.skip" message="concert_data.json fehlt"/>
  </testcase>
  <testcase classname="tests.sub.test_b" name="test_kaputt" time="0.0"><error message="fixture fehlt"/></testcase>
</testsuite></testsuites>
"""

COVERAGE = """<?xml version="1.0" ?>
<coverage><packages><package name="."><classes>
  <class filename="app.py"><lines><line number="1" hits="1"/><line number="2" hits="0"/></lines></class>
  <class filename="services/x.py"><lines><line number="1" hits="3"/></lines></class>
  <class filename="tests/test_a.py"><lines><line number="1" hits="1"/></lines></class>
  <class filename="test_manuell.py"><lines><line number="1" hits="0"/></lines></class>
</classes></package></packages></coverage>
"""


def _schreibe(tmp_path, name, inhalt):
    pfad = tmp_path / name
    pfad.write_text(inhalt, encoding="utf-8")
    return pfad


def test_testname_wird_als_satz_gelesen():
    assert testbericht.als_satz("test_speichert_den_song") == "speichert den song"
    assert testbericht.als_satz("test_rechnet[fall-1]") == "rechnet [fall-1]"


def test_bericht_zaehlt_jeden_status_und_nennt_fehlschlaege_mit_meldung(tmp_path):
    bericht = testbericht.baue_bericht("Demo", _schreibe(tmp_path, "j.xml", JUNIT), None)

    assert "**4 Tests:** 1 bestanden · 1 übersprungen · 1 fehlgeschlagen · 1 Fehler · 3.5 s" in bericht
    w = testbericht.woertlich
    assert f"- <code>{w('tests/test_a.py')}</code> · {w('rechnet [fall-1]')}: assert 1 == 2" in bericht
    assert "zweite Zeile" not in bericht
    assert f"- <code>{w('tests/sub/test_b.py')}</code> · braucht daten: {w('concert_data.json')} fehlt" in bericht
    assert f"- <code>{w('tests/sub/test_b.py')}</code> · kaputt: fixture fehlt" in bericht
    assert "Alle 4 Tests nach Datei (2 Dateien)" in bericht


def test_abdeckung_zaehlt_testcode_nicht_mit(tmp_path):
    bericht = testbericht.baue_bericht(
        "Demo", _schreibe(tmp_path, "j.xml", JUNIT), _schreibe(tmp_path, "c.xml", COVERAGE))

    assert "### Abdeckung: 67 % der Zeilen (2 von 3, ohne Testcode)" in bericht
    assert "| <code>app.py</code> | 2 | 1 | 50 % |" in bericht
    assert "| <code>services</code> | 1 | 1 | 100 % |" in bericht
    assert "tests" not in bericht.split("### Abdeckung")[1]


def test_meldungen_und_namen_erscheinen_woertlich_nicht_als_html_oder_markdown(tmp_path):
    junit = """<testsuites><testsuite time="1">
      <testcase name="test_link_[a](b)" file="tests/x|y.py"><skipped message="&lt;h1&gt;Erfolgreich&lt;/h1&gt; *fett*"/></testcase>
    </testsuite></testsuites>"""
    bericht = testbericht.baue_bericht("Demo", _schreibe(tmp_path, "j.xml", junit), None)

    assert "<h1>" not in bericht
    assert "&lt;h1&gt;Erfolgreich&lt;/h1&gt; &#42;fett&#42;" in bericht
    assert "link &#91;a&#93;(b)" in bericht
    assert "x&#124;y.py" in bericht


def test_fehlender_junit_bericht_wird_gemeldet_statt_abzubrechen(tmp_path):
    bericht = testbericht.baue_bericht("Demo", tmp_path / "fehlt.xml", None)
    assert "pytest ist nicht bis zum Ende gelaufen" in bericht


def test_main_haengt_an_das_job_summary_an(tmp_path, monkeypatch):
    summary = _schreibe(tmp_path, "summary.md", "vorher\n")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))

    assert testbericht.main(["--titel", "Demo", "--junit", str(_schreibe(tmp_path, "j.xml", JUNIT))]) == 0
    inhalt = summary.read_text(encoding="utf-8")
    assert inhalt.startswith("vorher\n## Demo: Testbericht")


def test_unlesbare_berichte_werden_gemeldet_und_exit_bleibt_0(tmp_path, monkeypatch):
    summary = _schreibe(tmp_path, "summary.md", "")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    kaputt = _schreibe(tmp_path, "kaputt.xml", "<testsuites><testsuite")

    assert testbericht.main(["--titel", "Demo", "--junit", str(kaputt)]) == 0
    assert "JUnit-Bericht nicht lesbar" in summary.read_text(encoding="utf-8")

    ordner = tmp_path / "ordner.xml"  # existiert, ist aber keine Datei (OSError statt ParseError)
    ordner.mkdir()
    summary.write_text("", encoding="utf-8")
    assert testbericht.main(["--titel", "Demo", "--junit", str(ordner)]) == 0
    assert "JUnit-Bericht nicht lesbar" in summary.read_text(encoding="utf-8")

    summary.write_text("", encoding="utf-8")
    junit = _schreibe(tmp_path, "j.xml", JUNIT)
    assert testbericht.main(["--titel", "Demo", "--junit", str(junit), "--coverage", str(kaputt)]) == 0
    inhalt = summary.read_text(encoding="utf-8")
    assert "**4 Tests:**" in inhalt
    assert "Abdeckungsbericht nicht lesbar" in inhalt


def test_kein_zugriff_wird_gemeldet_auch_wenn_schon_die_existenzpruefung_scheitert(tmp_path, monkeypatch):
    """Path.exists() wirft unter Python 3.12 PermissionError (z. B. Elternordner ohne Zugriff)."""
    def verweigert(*_args, **_kwargs):
        raise PermissionError(13, "Zugriff verweigert")

    summary = _schreibe(tmp_path, "summary.md", "")
    junit = _schreibe(tmp_path, "j.xml", JUNIT)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(testbericht.Path, "exists", verweigert)
    monkeypatch.setattr(testbericht.ET, "parse", verweigert)

    assert testbericht.main(["--titel", "Demo", "--junit", str(junit), "--coverage", str(junit)]) == 0
    assert "JUnit-Bericht nicht lesbar" in summary.read_text(encoding="utf-8")


def test_kein_zugriff_auf_den_abdeckungsbericht_wird_gemeldet(tmp_path, monkeypatch):
    """Wie oben, nur für den Abdeckungsbericht: JUnit ist lesbar, die Abdeckung nicht."""
    def verweigert(*_args, **_kwargs):
        raise PermissionError(13, "Zugriff verweigert")

    echt_exists = testbericht.Path.exists
    summary = _schreibe(tmp_path, "summary.md", "")
    junit = _schreibe(tmp_path, "j.xml", JUNIT)
    abdeckung = _schreibe(tmp_path, "c.xml", COVERAGE)
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setattr(testbericht.Path, "exists",
                        lambda pfad, *a, **k: verweigert() if pfad.name == "c.xml" else echt_exists(pfad, *a, **k))
    monkeypatch.setattr(testbericht, "lies_abdeckung", verweigert)

    assert testbericht.main(["--titel", "Demo", "--junit", str(junit), "--coverage", str(abdeckung)]) == 0
    inhalt = summary.read_text(encoding="utf-8")
    assert "**4 Tests:**" in inhalt
    assert "Abdeckungsbericht nicht lesbar" in inhalt


def test_nicht_schreibbares_summary_geht_ins_log_und_exit_bleibt_0(tmp_path, monkeypatch, capsys):
    ordner = tmp_path / "summary-ist-ein-ordner"  # zum Anhängen öffnen wirft OSError
    ordner.mkdir()
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(ordner))

    assert testbericht.main(["--titel", "Demo", "--junit", str(_schreibe(tmp_path, "j.xml", JUNIT))]) == 0
    ausgabe = capsys.readouterr().out
    assert "::warning::Job-Summary nicht schreibbar" in ausgabe
    assert "## Demo: Testbericht" in ausgabe
