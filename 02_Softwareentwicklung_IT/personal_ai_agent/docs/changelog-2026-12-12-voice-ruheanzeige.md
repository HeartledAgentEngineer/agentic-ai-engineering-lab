# 2026-12-12: Ruheanzeige für den Telefon-/Sprachagenten (Issue #343)

## Problem
Sebastian (10.12.): „die Sprache ist ziemlich gut — aber unten hängt/dödelt
noch ein Zustand" (Statuszeile/Pegel unten in der App). Befund bei der
Eingrenzung: `processPcmFrame20ms()` rief bei **jedem** 20-ms-Frame (50×/s)
`updateDiagnoseUi(state, rms)` auf — der Pegelbalken, die Prozentzahl, die
„Du:"/„Orbi:"-Zeilen und der Car-Modus-Status wurden dadurch 50-mal pro
Sekunde neu geschrieben, der Roh-RMS ungeglättet. Auf dem Handy (und im Auto)
wirkt das als permanentes Zappeln/„Dödeln" der unteren Anzeige.

Zusätzlich geprüft und in Ordnung: Zustandsrückkehr hängt nicht (turn_done,
Queue-Ende, Barge-In und Fehlerpfade setzen `idle` korrekt —
test_voice_live_zuverlaessigkeit deckt das ab).

## Änderung
- `frontend/app.js`: neue reine Funktion `pegelAnzeigeSchritt(vorher, roh,
  msSeitLetzter)` — **Peak-Hold mit weichem Abfall** (0,94 pro Frame: Balken
  steigt sofort, fällt sichtbar ruhig) und **Anzeige-Drosselung** (Anstieg
  sofort; sonst höchstens alle 150 ms ein UI-Update statt 50 Hz).
- `processPcmFrame20ms()` nutzt die Schritt-Funktion; `this._pegelAnzeige` /
  `this._pegelLetzteAnzeigeMs` (Konstruktor + `startCall()` + Mut-Pfad
  initialisiert). `this.rmsLevel` bleibt der Rohwert für Barge-In-Schwellen.
- Cache-Bump: `app.js?v=20261212A`.

## Verifikation
- `frontend/tests/test_sprachsteuerung_frontend.js` Abschnitt 5b (8 neue
  Prüfungen: Anstieg sofort, Peak-Hold-Abfall gedrosselt, 150-ms-Grenze,
  Gleichstand kein Update, ungültige Werte robust, Frame-Loop nutzt die
  gedrosselte Anzeige, kein ungedrosseltes `updateDiagnoseUi` mehr).
- Voller Node-Lauf `pytest tests/test_frontend_node.py` grün.
- Backend-Voice-Suite (13 Dateien, inkl. test_voice_session,
  test_voice_live_zuverlaessigkeit, Barge-In, Orbi-Namen): 149 passed.

## Grenze
Der ursprüngliche Screenshot (aus #343 angefragt) lag nicht vor; die
Eingrenzung basiert auf Code-Befund (50-Hz-Pfad) und ist als Ruheanzeige
umgesetzt. Richtige Abnahme: Fahrtest im Auto/Handy — danach ggf. nachziehen.
