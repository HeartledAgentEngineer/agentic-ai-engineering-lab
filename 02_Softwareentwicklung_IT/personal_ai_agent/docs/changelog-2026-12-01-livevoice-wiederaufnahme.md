# Changelog 2026-12-01 — Live-Voice-Wiederaufnahme nach Abbruch (Issue #219)

Branch: fix/livevoice-wiederaufnahme-219 (Patch von Codex aus codex/livevoice-wiederaufnahme-219 übernommen, Basis main c509e5d4)
Betroffene Produktdatei: backend/app/services/voice_session.py

## Änderung

_transcribe_and_enqueue prüft vor und nach STT Generation und HANGUP. Aktuelle Eingaben werden nicht durch interrupt_event blockiert; alte Generationen und aufgelegte Sitzungen werden verworfen. cancel_active_tasks leert alle vier Queues, Sprach-/Pre-Roll-Puffer sowie Zähler und setzt _speech_active zurück. conversation_history bleibt erhalten. trigger_barge_in bleibt unverändert.

## Prüfstatus

Red: sechs neue synthetische Fälle fehlgeschlagen (erwartet); pytest zeigte 6 failed. Danach scheiterte der Launcher beim Schreiben seines JSON-Berichts mit PermissionError; der vollständige Launcherbericht fehlt. Green: beide Voice-Testdateien im vorhandenen isolierten Launcher, 22 passed, 3 Warnungen, Exit 0. JUnit nachgelesen: 22 Tests, 0 Fehler, 0 uebersprungen; Produktdatei-SHA256 unveraendert. Vollgate und externe Gegenpruefung sind offen. Ausführungskontext: Codex gpt-6-luna über ChatGPT-Anmeldung; kein Modellfallback.

Nachtrag 04.12.2026 (Claude, Master): Der Patch wurde auf main c509e5d4 übernommen. `_transcribe_and_enqueue` übergibt jetzt mit `put_nowait`, ohne `await` zwischen Prüfung und `process_text_turn` (Hermes-Einwand E2). Gegenprobe ohne Patch: 6 failed. Mit Patch: `test_voice_wiederaufnahme.py` + `test_voice_session.py` 22 passed. Volltest 7022 passed, 5 skipped. Hermes R1 EINWAND (E1 Branchname, E2 Fenster nach STT), R2 FREI.

Nicht-Ziele: keine Handyfreigabe, keine Latenz-, Frontend- oder MCP-Arbeit.