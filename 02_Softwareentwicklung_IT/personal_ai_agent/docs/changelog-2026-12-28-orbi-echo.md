# Orbi antwortet nicht mehr auf die eigene Stimme (28.12.2026, Issue #689)

**Problem:** Im Gespräch über den Lautsprecher schrieb Orbi die eigene Stimme mit, antwortete darauf und verstand den Nutzer nicht mehr. Der Echo-Schutz vom 12.12. griff nur, solange der Server auf `speaking` stand.

**Ursache**
- Der Server ging auf `idle`, sobald alle Sätze verschickt waren. Das Handy spielte sie da noch ab.
- Die App schickte auch während der Wiedergabe Ton an den Server.
- Nach einer Satzpause stellte die App mitten in der Wiedergabe auf `thinking`. Dort gilt die niedrige Schwelle zum Unterbrechen.

**Änderung**
- `frontend/app.js`: Solange Orbi zu hören ist, geht kein Ton an die Mitschrift und der Zustand bleibt `speaking`. Ausnahme ist eine erkannte Unterbrechung. Die Schwelle dafür richtet sich nach dem gemessenen Pegel des eigenen Echos (doppelt so laut, höchstens 0,25).
- `backend/app/services/voice_session.py`: Sprechsegmente bleiben gesperrt, bis das Handy `wiedergabe_ende` meldet. Bleibt die Meldung aus, endet die Sperre nach einer aus der Textlänge geschätzten Zeit.
- Zweites Netz: Stimmt ein erkannter Text ab vier Wörtern fast ganz mit Orbis Sätzen der letzten 45 Sekunden überein, folgt keine Antwort. Das Protokoll nennt nur die Zeichenzahl.
- Nebenbefund: Ein zweiter Satz konnte starten, während der erste noch entpackt wurde. Er wartet jetzt.

**Grenzen**
- Wer leiser spricht als etwa das Doppelte des Echos, unterbricht Orbi nicht per Stimme. Der Unterbrechen-Knopf geht immer.
- Wiederholt der Nutzer einen Satz von Orbi wörtlich, bleibt die Antwort aus.
- Sätze der Ersatzstimme (`tts_fallback`) und die gesprochene PC-Auskunft erfasst der Schutz nicht.
- Mit Lautsprecher am Gerät noch nicht geprüft. Ob Androids Anrufmodus auch außerhalb des Auto-Modus hilft, ist offen.

**Bibliothek:** keine. Die Echo-Unterdrückung des Browsers bleibt an.

Tests: `frontend/tests/test_sprachsteuerung_frontend.js` (Abschnitt 7, #689), `backend/tests/test_voice_session.py`; beide vor der Änderung rot.
