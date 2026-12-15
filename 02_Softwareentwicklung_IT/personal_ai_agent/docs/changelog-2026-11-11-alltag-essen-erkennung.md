# Änderungsprotokoll: Mahlzeiten aus dem Diktat erkennen und anzeigen (11.11.2026)

**Datum:** 11.11.2026
**Bereich:** `02_Softwareentwicklung_IT/personal_ai_agent`
**Autor:** Hermes
**Grundlage:** Sebastians Auftrag 11.11.2026 („Mahlzeiten beobachten — genug und regelmäßig essen, ohne Stress"); aufgelöste offene Entscheidung D (Essen im Schema).

---

## 1. Ausgangslage & Entscheidung

- Das Feld `essen` war im Speicher seit S1 **erlaubt** (`alltag_speicher.FELDER_STUNDE`), wurde aber **nirgends erzeugt oder angezeigt** („Entscheidung D steht aus").
- Sebastian hat im Chat entschieden: **automatisch aus dem Diktat erkennen** (wie Tätigkeiten). Bewusst **keine Rückfrage** — erfasst wird, was gesagt wird; nichts wird erfunden und niemand wird zum Eintragen gedrängt.

## 2. Änderungen

### Backend

1. **`backend/app/services/alltag_struktur.py`** — der eine Modellaufruf bekommt das Feld `essen`:
   - `baue_nachricht` nennt es („nur wenn es ums Essen oder Trinken geht … sonst null");
   - `pruefen` übernimmt es wie `aktivitaet`: Whitespace-normalisiert, auf `MAX_ESSEN = 200` gekappt, Nicht-String zählt als keine Angabe; das Feld steht **nur** im Eintrag, wenn wirklich etwas erkannt wurde;
   - der Rückfall ohne Modell (`nur_originalworte`) enthält weiterhin kein `essen` (dort wird nichts erkannt);
   - Kopf-Docstring angepasst (Entscheidung D aufgelöst).
2. **`backend/app/services/alltag_auswertung.py`** — Anzeige:
   - `stunden_zeile` zeigt `🍽 <Text>` (läuft durch denselben Schwärzer wie die Tätigkeit);
   - `tag_kennzahlen` zählt `mahlzeiten` je Tag (Einträge mit nicht-leerem Essen);
   - `_tageszeile` und `woche()` (Feld `mahlzeiten` je Tageszeile) nennen die Zahl.
3. **`backend/app/services/alltag_rechnen.py`** — Docstring von `fehlende_felder`: Essen wird nie nachgefragt (Code unverändert).

### Frontend

4. **`frontend/alltag.js`** — `alltagEintragText` zeigt `🍽 …` in der Tageszeile; `alltagWochenWerte` zeigt „n Mahlzeit(en)" in der Wochenzeile. Cache-Bump `alltag.js?v=20261111C` in `index.html`.

### Tests

5. `backend/tests/test_alltag_struktur.py` — 4 neue Tests: erkannt / nicht erfunden (auch Nicht-String) / normalisiert und gekappt / Nachricht nennt Feld + Rückfall bleibt ohne.
6. `backend/tests/test_alltag_auswertung.py` — 4 neue Tests: Zeile zeigt Essen, Schwärzung in der Zeile, Kennzahlen zählen, Tageszeile nennt.
7. `backend/tests/test_alltag_woche.py` — `mahlzeiten` in der Tageszeile (Bestandstest angepasst) + Zähl-Test.
8. `frontend/tests/test_alltag.js` — 3 neue Fälle (Eintragszeile mit Essen, Wochenzeile mit 3 bzw. 1 Mahlzeit).

## 3. Verifikation

- Kernlauf: `pytest tests/test_alltag_struktur.py tests/test_alltag_auswertung.py tests/test_alltag_woche.py -q` → **69 passed** (9 neue Tests waren vorher rot).
- Breite Gruppe: `pytest tests/ -q -k alltag` → **205 passed** Exit 0.
- Frontend: `node tests/test_alltag.js` → alle Prüfungen bestanden, Exit 0.
- Voller Lauf (Werkstatt): siehe Commit/PR-Beleg.
- Handy-Abnahme (diktiertes Essen erscheint in der Zeile): offen — nach Pull durch Sebastian.

## 4. Grenzen (bewusst)

- Erkennung nur über den Modellweg; der Rückfall ohne Modell erkennt nichts (dann fehlt das Feld, kein Fehler).
- Kein manuelles Bearbeiten/Löschen des Essens-Feldes in der Oberfläche (Folgeschritt); Anzahl Mahlzeiten = Anzahl Einträge mit Essensangabe.
- Keine Kalorienzählung (Sebastians Wahl: kein Stress).
