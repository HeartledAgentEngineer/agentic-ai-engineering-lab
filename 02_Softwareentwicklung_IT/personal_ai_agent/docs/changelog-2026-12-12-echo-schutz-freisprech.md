# 2026-12-12: Echo-Schutz im Freisprechbetrieb (Auto/Lautsprecher) — Orbi hört sich nicht mehr selbst

## Problem (Befund Sebastian, 12.12.2026)
Im Auto-/Lautsprecher-Betrieb hört das Mikrofon Orbis eigene Stimme (kein Kopfhörer,
kein sauberer Echo-Weg). Zwei Folgen:

1. **Selbst-Unterbrechung:** Der Barge-In erkennt Orbis Stimme als „Nutzer will
   unterbrechen" — Orbi bricht sich selbst ab.
2. **Selbst-Antwort:** Das VAD sammelte auch **während Orbi spricht** ein
   Sprechsegment; das Mikrofon füllte es mit Orbis Echo, die STT transkribierte
   Orbis eigene Stimme, und Orbi antwortete auf sich selbst.

Mit Kopfhörern tritt beides nicht auf (kein Echo) — deckt sich mit Sebastians
Beobachtung. Die Browser-Echo-Unterdrückung (`echoCancellation: true`) ist seit
jeher angefordert, reicht über Lautsprecher/WebAudio aber nicht.

## Änderung
- `backend/app/services/voice_session.py`:
  - **Segment-Sperre:** Während `SPEAKING`/`THINKING` kann kein Sprechsegment
    entstehen (`ingest_pcm_chunk`: laufendes Segment wird verworfen statt
    gesammelt; echte Unterbrechungen laufen weiter über den Barge-In inkl.
    Pre-Roll).
  - **Echo-Nachlauf:** Nach dem Wiedergabe-Ende (Client-Meldung) startet ~0,6 s
    lang kein neues Segment (`echo_nachlauf_merken()`, `_echo_nachlauf_aktiv()`)
    — der Lautsprecher-Nachklang wird kein Nutzer-Segment.
  - **Auto-Modus härter zu unterbrechen:** `car_barge_schwelle_faktor = 1.6`
    und `car_barge_zusatz_chunks = 5` (200 ms → 300 ms) — Orbi bricht sich mit
    der eigenen Stimme nicht mehr ab.
- `backend/app/router/voice_stream.py`: neue Client-Nachricht `wiedergabe_ende`.
- `frontend/app.js` (Cache `app.js?v=20261212B`): `_wiedergabeEndeMelden()` —
  genau einmal je Wiedergabe; nach Barge-In (`stopPlaybackImmediately`) wird
  nicht gemeldet (der Nutzer spricht dann selbst).

## Verifikation
- `backend/tests/test_voice_session.py`: 4 neue Tests (Segment-Sperre während
  SPEAKING, Gegenprobe im IDLE, Nachlauf blockt Segmentstart, Auto-Barge erst
  nach 15 Blöcken) — Datei 20 passed.
- `frontend/tests/test_sprachsteuerung_frontend.js`: Abschnitt 6 (3 Prüfungen:
  Meldung genau einmal, kein Doppel, keine Meldung nach Barge).
- Volle Voice-Suite + Frontend-Suite: siehe PR-Beleg.

## Grenze
Rest-Echo bei sehr lauter Anlage fängt dieser Schutz nicht vollständig ab — er
verhindert Selbst-Unterbrechung und Selbst-Antwort systematisch, ersetzt aber
keine Hardware-AEC. Abnahme: Fahrtest (Sebastian).
