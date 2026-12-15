# Laufzeitordner aus Git heraushalten (#349, Teil von E1 / Epic #333)

**Anlass:** Auf main meldete `git status` dauerhaft `personal_ai_agent/data/` als unversioniert. Ursache: `voice_session.py` legt gecachte Sprachansagen unter `personal_ai_agent/data/voice_tts_cache/` ab, und dafür gab es keine Ignorier-Regel. Am Handy fand Pi (10.12.) zusätzlich einen Ordner `hermes_diag` im Arbeitsbaum. Von dort war bisher nur `*.log` ignoriert, `*.json`/`*.jsonl` nicht.

**Änderung:** In `personal_ai_agent/.gitignore` stehen jetzt `/data/voice_tts_cache/` und `hermes_diag/`. Versioniert war in beiden Ordnern nichts (geprüft mit `git ls-files`).

**Test:** neu `backend/tests/test_laufzeitordner_ignoriert.py` (6 Fälle, prüft mit `git check-ignore --no-index`, auch dass Quellcode sichtbar bleibt). Vor der Regel 4 rot, danach 6 grün.

**Noch offen in #349:** `pi-fix.sh` ins Repo (`termux/`). Das Skript liegt bisher nur in Termux auf dem Handy.
