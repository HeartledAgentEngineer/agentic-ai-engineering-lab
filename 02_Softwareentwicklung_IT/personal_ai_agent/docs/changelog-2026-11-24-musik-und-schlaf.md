# Changelog 2026-11-24 — Musik und Schlaf verknüpfen

## Anlass & Ziel

Wunsch Sebastian: möglichst viele Daten über ihn verknüpfen, damit neue Erkenntnisse entstehen, und
die Schlafdaten im Protokoll auch erfragen können. Bisher standen die Musikhistorie (stats.fm) und die
Schlafnächte der Uhr nebeneinander, ohne Bezug. Neu beantwortet der Agent im Chat Fragen wie
„Schlafe ich schlechter, wenn ich abends noch Musik höre?“.

Plan und Entscheidungen E1–E10: `.hermes/plans/musik-und-schlaf.md`.

## Datenschutz- & Drittanbieter-Einordnung

* **Kein neuer Drittanbieter.** Es bleibt der rein lesende Opt-in-Abruf öffentlicher stats.fm-Profildaten
  (freigegeben am 21.11.2026). Neu ist nur der Endpunkt `GET /users/{benutzer}/streams` mit
  `after`/`before` (Millisekunden), `limit`, `offset`, `order`.
* **Was verlässt das Gerät:** wie bisher nur der Benutzername im URL-Pfad und technische Zeitstempel.
  Keine Schlafdaten, keine Stimmung, keine Namen gehen an stats.fm.
* **Richtung Sprachmodell:** Der Werkzeugtext enthält nur Zählungen, Schnitte und Uhrzeiten, **keine
  Songtitel** (Plan E9) und keine Namen. Keine medizinische Bewertung; der Text endet mit
  „Nur ein Zusammenhang, kein Beweis.“
* **Ohne stats.fm-Einrichtung** findet kein Netzaufruf statt; der Agent sagt dann, dass der Musikverlauf fehlt.

## Umsetzung

1. **Abruf einzelner Streams (`backend/app/services/statsfm_service.py`):**
   - `_endzeit_lesen(wert)`: `endTime` als ISO-Text (mit `Z`) oder Epoch-ms → zeitzonenbehaftete UTC-Zeit.
   - `streams_im_zeitraum(after_ms, before_ms, benutzer=None, abruf=None, seite=200, max_seiten=10)`:
     blättert über `offset`, prüft jedes Stream-Ende gegen das Fenster (Streams außerhalb werden gezählt
     und verworfen), kappt nach `max_seiten` (`gekappt: True`). Ergebnis
     `{ok, eingerichtet, streams: [{ende, minuten}], verworfen, gekappt}`. Fehler führen zu `ok: False`,
     nie zu einer Ausnahme.

2. **Rechnen (neu `backend/app/services/musik_schlaf.py`, kein Netz):**
   - Nacht-Zuordnung unverändert aus `alltag_auswertung` (eine Nacht je Tag des Aufwachens).
   - `abend_kennzahlen()`: Musikminuten in den 3 Std. vor dem Einschlafen, Abstand des letzten
     Stream-Endes, „Musik beim Einschlafen“ (Stream endet bis 30 Min. danach), „mit Musik“ (bis 60 Min.
     vorher oder beim Einschlafen).
   - `fenster_ms()`: Abruffenster vom frühesten Einschlafen − 3 Std. bis zum spätesten + 30 Min.
   - `musik_und_schlaf_text()`: Kopfzeile mit Zählungen, Abendschnitt; ab je 3 Nächten pro Gruppe der
     Vergleich von Schlafdauer, Einschlafzeit, Tiefschlaf und Stimmung am Tag danach.
   - Eigenes Modul, damit die offenen Schlaf-PRs (#78–#87) nicht in Konflikt geraten.

3. **Chat-Werkzeug (`backend/app/services/werkzeuge.py`, `backend/app/services/faehigkeiten.py`):**
   - Neues lesendes Werkzeug `musik_und_schlaf` (Argument `tage`, Standard 28, 7–90), registriert hinter
     `musik_zu_anlass`; Eintrag in `FAEHIGKEITEN["kann"]`.

## Tests

`backend/tests/test_musik_und_schlaf.py` (12 Tests, nur erfundene Daten, Fake-Abruf, zeitzonenfest):
Blättern und Fensterprüfung, Kappen bei `max_seiten`, nicht eingerichtet / Abruffehler, Kennzahlen über
Mitternacht, inklusive Grenzen (genau 3 Std. vorher, beim Einschlafen, 30 Min. danach), ohne Musik, Musik mehr als eine Stunde vorher, Vergleich mit Text (ohne Songtitel, kein
doppelter Punkt nach „Min.“), zu wenige Nächte, Meldungen ohne Daten, Registrierung, Abruffenster des
Werkzeugs.

Angepasst: Die Zählprüfungen in `test_werkzeuge.py` und `test_daten_aendern_werkzeuge.py` erwarten jetzt
28 statt 27 Werkzeuge (`REGISTER` 27 → 28).

## Nicht-Ziele

Kein Push-Hinweis und keine Oberfläche (Plan); die Auswertung ist über den Chat erreichbar.
