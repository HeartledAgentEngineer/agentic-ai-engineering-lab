# Changelog 19.11.2026: Tests berühren den echten Chat-Verlauf nicht mehr

## Befund
Beim Import von `app.router.chat` passiert Folgendes:
- `chat_verlauf.init(settings.chroma_persist_dir / "conversations.json")` wird aufgerufen.
- Der Verlauf wird geladen.
- Ohne Isolierung zeigte `chroma_persist_dir` in Tests auf `personal_ai_agent/chroma_data`.

Lief die Testreihe im Projektordner, geschah deshalb dreierlei:
- Die Tests lasen die echten Gespräche in ihren Speicher.
- Jedes `_speichere_verlauf` schrieb den Teststand (echte und erfundene Gespräche) dorthin zurück, samt Rotations-Backup.
- Leerten Tests `conversations`, konnte ein fast leerer Stand geschrieben werden. Der Datenverlust-Schutz in `_lade_verlauf` (Vorfall vom 30.08.2026) fängt das beim nächsten Start ab. Ob die Tests damals die Ursache waren, ist nicht belegt. Die Daten wurden bewusst nicht angesehen.

Sichtbar wurde das an `tests/_tmp_verlauf2.json`. Diese Datei blieb nach der Testreihe liegen, weil spätere Chat-Tests den noch umgestellten Pfad weiter beschrieben.

## Änderung
- `tests/conftest.py` setzt `CHROMA_PERSIST_DIR` auf Modulebene auf einen eigenen tmp-Ordner je Worker. Das muss vor dem ersten Import von `app.config` passieren, und die Umgebungsvariable schlägt die `.env`.
- Neue autouse-Vorrichtung `_chatverlauf_nie_im_projekt`: Jeder Test schreibt den Verlauf in seinen eigenen `tmp_path`. Tests, die `chat_verlauf.init` selbst rufen, setzen das wie bisher für sich neu.
- Nebenwirkung: Die Chat-Tests laufen deutlich schneller (Beispiel: 197 s → 37 s), weil Chroma nicht mehr den Projektordner öffnet.

## Prüfung
- 3 Tests in `tests/test_chatverlauf_isoliert.py`, zuerst rot, nur erfundene Daten.
- Nachbesserung nach Codex-Einwand: Der Speichertest war allein rot, weil der erste Import von
  `app.router.chat` im Testrumpf den Pfad der Vorrichtung überschrieb. Die Testdatei importiert den
  Router jetzt schon beim Sammeln; der Test ist auch allein grün.
- Nur Tests geändert, am App-Code nichts.
