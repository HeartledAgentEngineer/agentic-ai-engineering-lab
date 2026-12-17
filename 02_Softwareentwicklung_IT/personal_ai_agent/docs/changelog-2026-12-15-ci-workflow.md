# CI-Workflow für das Backend (15.12.2026, Issue #73)

Neu: `.github/workflows/personal-ai-agent.yml`. Jeder Pull Request, der `02_Softwareentwicklung_IT/personal_ai_agent/`,
den Workflow oder `.github/scripts/` berührt, lässt die volle Backend-Suite (`pytest tests` in `backend/`) auf Linux
laufen. Andere Pull Requests melden nach wenigen Sekunden `Personal AI Agent ok`, ohne zu testen.

- Installiert werden nur `requirements.txt` und `requirements-dev.txt` (dazu `pytest-xdist` und `pytest-cov`).
  Fehlt dort ein Paket, zeigt es die CI.
- Zeitzone `Europe/Berlin` wie am Handy.
- Testbericht mit Abdeckung von `app/` im Job-Summary, Berichte 14 Tage als Artefakt.
- Hinterlässt ein Test Dateien im Projektordner (z. B. in `chroma_data/` oder `data/`), wird der Job rot.

Seit 16.12.2026 ist `Personal AI Agent ok` Pflicht-Check für `main` (der elfte), freigegeben von Sebastian
nach den ersten grünen Läufen.
Der lokale Prüfbefehl bleibt `python -m pytest -q tests` im Ordner `backend`.

**Nachtlauf (16.12.2026, Issue #14):** Der Workflow läuft zusätzlich jede Nacht um 02:23 UTC auf `main`
(`schedule`), mit derselben vollen Suite. So fallen zeit- und datumsabhängige Fehler und neue Paketstände
auch dann auf, wenn tagelang kein Pull Request das Projekt berührt. Ein roter Nachtlauf sperrt keinen
Merge; er zeigt sich im Reiter „Actions“ des Lab.

## Tests laufen jetzt auch unter Linux

Der erste Linux-Lauf hatte 51 rote Tests (7254 grün). Ursachen und Behebung:

| Tests | Ursache | Behebung |
|---|---|---|
| `test_backend_start_stopp.py`, `test_termux_sicherung.py`, `test_ein_startweg.py`, `test_tageslauf.py` (46) | Die Ersatzprogramme im `PATH` (`python`, `ss`, `pgrep`, `age`, …) hatten kein Ausführungsrecht. Git Bash unter Windows stört das nicht; Linux überspringt sie und startete das echte Programm (`ModuleNotFoundError`, `Permission denied`). | Die Tests setzen `chmod 755` auf ihre Ersatzprogramme. Unter Windows ohne Wirkung. |
| `test_foto_kategorien.py`, `test_foto_themen_vision.py`, `test_event_abgleich.py` (4) | Prüfen, dass Groß-/Kleinschreibung und `\` als Trenner denselben Repo-Pfad treffen. Das gilt nur unter Windows (`os.path.normcase`), wo die Fotowerkzeuge laufen. | Nur unter Windows ausgeführt (`skipif` bzw. Windows-Zweig im Test, mit Grund); der Schutz für den echten Repo-Pfad wird überall geprüft. |
| `test_personen_lokal.py` (1) | Linux vergibt die Dateikennung (`st_ino`) nach dem Löschen sofort neu; die Voraussetzung des Tests fehlt dort. | Übersprungen, wenn die Kennung gleich bleibt (mit Grund). |

Diese Korrekturen ändern nur Tests.

## Fehler in der Agentenbus-Wache behoben

Der zweite grüne Linux-Lauf wurde nach dem Aktualisieren auf `main` an einem Test rot, der vorher grün war: `test_wache_auftrag.py::test_mit_erledigt_meldung_kein_ersatz`. Ursache im Produktcode:

- Entstehen Auftrag, Startmarke und Antwort in derselben Millisekunde, bekommt die Antwort vom Bus die Kennung `m<ms>-1`; der Bus hängt dann einen Kollisionszähler an (`agentbus._neue_kennung`).
- `wache._hat_abschluss` rechnete die Kennung mit `int()` um. Am `-1` scheiterte das, die Wache übersprang die Antwort und meldete den Auftrag fälschlich als blockiert.

Behebung: Verglichen wird nur noch die Millisekunde vor dem `-` (`tools/agentbus/wache.py`). Der neue Test `test_erledigt_in_derselben_millisekunde_zaehlt` friert die Uhr ein und erzwingt so die Kollision. Vor der Behebung war er rot, danach grün.
