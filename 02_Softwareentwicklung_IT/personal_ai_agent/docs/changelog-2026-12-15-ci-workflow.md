# CI-Workflow für das Backend (15.12.2026, Issue #73)

Neu: `.github/workflows/personal-ai-agent.yml`. Jeder Pull Request, der `02_Softwareentwicklung_IT/personal_ai_agent/`,
den Workflow oder `.github/scripts/` berührt, lässt die volle Backend-Suite (`pytest tests` in `backend/`) auf Linux
laufen. Andere Pull Requests melden nach wenigen Sekunden `Personal AI Agent ok`, ohne zu testen.

- Installiert werden nur `requirements.txt` und `requirements-dev.txt` (dazu `pytest-xdist` und `pytest-cov`).
  Fehlt dort ein Paket, zeigt es die CI.
- Zeitzone `Europe/Berlin` wie am Handy.
- Testbericht mit Abdeckung von `app/` im Job-Summary, Berichte 14 Tage als Artefakt.
- Hinterlässt ein Test Dateien im Projektordner (z. B. in `chroma_data/` oder `data/`), wird der Job rot.

Der Check ist noch kein Pflicht-Check für `main`; das entscheidet Sebastian nach den ersten grünen Läufen.
Der lokale Prüfbefehl bleibt `python -m pytest -q tests` im Ordner `backend`.
