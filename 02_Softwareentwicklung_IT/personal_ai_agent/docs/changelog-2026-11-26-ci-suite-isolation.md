# 2026-11-26: Test-Isolation vervollstaendigt (Issue #107)

## Problem und Verhalten
Antigravitys uebernommener WIP ermoeglicht einen eigenen Sprachcache-Pfad ueber
`VOICE_TTS_CACHE_DIR`. Ohne Ueberschreibung schrieben Sprachtests in den normalen
Projektcache. Der bisherige modulweite `osmium`-Skip haette ausserdem alle
Kartentests ausgeblendet, auch unabhaengige Regel- und Schutzpruefungen.

## Code
- `backend/app/services/voice_session.py` liest `VOICE_TTS_CACHE_DIR` bei jedem
  Aufruf. Ohne Angabe bleibt der bisherige Cache unter `data/voice_tts_cache`.
- `backend/tests/conftest.py` weist auf Modulebene direkt einen frischen temporären Pfad zu (`os.environ["VOICE_TTS_CACHE_DIR"] = tempfile.mkdtemp(...)`) und lenkt über die `autouse=True`-Fixture `_voice_tts_cache_nie_im_projekt` jeden Testlauf in `tmp_path / "voice_tts_cache"`. Beide Phasen sind nötig: Fixtures greifen erst nach der Collection; geerbte Cache-Pfade werden durch die direkte Zuweisung schon vor Testimporten ersetzt.
- `backend/tests/test_orte_aus_karte.py` behält `import orte_aus_karte as oak` (Zeile 32) bei und verlangt `osmium` gezielt über die Fixture `benoetigt_osmium` (`pytest.importorskip("osmium")`) nur in den 12 Tests, die tatsächlich Karten einlesen. Die übrigen 13 Tests laufen auch ohne die optionale Bibliothek. Die Repository-Schreibsperre des Werkzeugs bleibt aktiv.
- Drei Regressionstests in `backend/tests/test_ci_isolation_107.py` prüfen Cache-Ziel, Chat-/Gedächtnis-Isolation und die echte pytest-Collection in einem isolierten Kindprozess (Pfadprüfungen via `Path.is_relative_to()`).

## Verifikation
- Gezielter Regressionstest (`test_ci_isolation_107.py`, `test_voice_session.py`, `test_orte_aus_karte.py`, `test_daten_aendern_werkzeuge.py`, `test_werkzeuge.py`, `test_chatverlauf_isoliert.py`, `test_datenschutz_waechter.py`): bestanden, Exit 0.
- Negativprobe: Mit `setdefault` statt direkter Zuweisung scheitert die Collection in `test_geerbter_voice_cache_wird_vor_testimporten_ersetzt` mit `GEERBTER_CACHE_AKTIV`.
- Voller Projekt-Prüfbefehl auf dem rebasten Stand (`backend/.venv/Scripts/python.exe -m pytest tests/ -q`, sequentiell, ohne xdist): `7014 passed, 5 skipped`, Exit 0. Ein früherer Lauf vor der LF-Normalisierung des Worktrees (`core.autocrlf=true`) hatte 2 CR-Fehler in `termux/agent-start`; das waren Checkout-Artefakte, nicht `#107`.
- Dateisystem-Beleg vor und nach dem Volllauf: `chroma_data/`, `data/voice_tts_cache/` und `data/` existierten weder vorher noch nachher im Worktree.

Dies ist ein technischer Testisolationsschritt. Keine neue Stimmenwahl, kein App-Build, keine Installation, keine Änderung von Fotos oder persönlichen Daten.
