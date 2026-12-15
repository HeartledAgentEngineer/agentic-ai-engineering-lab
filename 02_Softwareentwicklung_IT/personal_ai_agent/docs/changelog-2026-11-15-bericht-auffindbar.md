# Bericht leichter finden + Korrigieren-Sprung (15.11.2026)

Sebastian: „Wo kann ich denn den Bericht, Wochenbericht abrufen?" und „ist es
jetzt auch schon möglich, in der Berichtsansicht Korrekturen an den
dahinterliegenden Datensätzen zu machen?"

## Was sich geändert hat

- Der Bericht-Bereich im Alltag heißt jetzt **„Bericht & Wochenbericht"** und
  erklärt sich selbst: „3 Tage = Kurzbericht · 7 Tage = Wochenbericht. Öffnet als
  Vorschau — dort ‚Als PDF speichern' oder ‚In die pCloud'. Ändern: im
  Tagesablauf bei jedem Eintrag ‚Ändern' tippen."
- Der Knopf **„✏️ Im Alltag korrigieren"** in der Berichts-Vorschau **springt
  jetzt wirklich hin**: Vorschau schließen, Normal-Reiter, Tagesansicht — dort
  hängt an jedem Eintrag „Ändern“/„Löschen" (append-only: neue Fassung, nichts
  überschrieben). Vorher zeigte er nur einen Hinweis.

## Wo der Bericht liegt (für die Antwort)

Alltag → Reiter **Normal** → nach unten: **Bericht & Wochenbericht** → Knöpfe
**3 Tage** / **7 Tage** (7 Tage = Wochenbericht). In der Vorschau: „🖨 Als PDF
speichern" und „☁️ In die pCloud". Im **Woche**-Modus steht der Bereich direkt
unter der Wochenliste.

## Stand der „direkten Bericht-Bearbeitung" (S4)

Im Bericht selbst kann man noch **nicht** tippen — das ist der geplante letzte
große Schritt (Plan `2026-11-15-nachtragen-und-ansichten.md`, S4: jede
Information und Quelle anpassbar). Schon jetzt ändert man die dahinterliegenden
Datensätze im Alltag: Tageseinträge (Ändern/Löschen), Mahlzeiten (✏️ 🎙 🗑),
Nachtragen für vergangene Tage — die Berichte lesen dieselben Daten und zeigen
Änderungen sofort.

## Tests

- `frontend/tests/test_alltag_unterreiter.js`: +3 Prüfungen (Überschrift,
  Hinweis mit 3/7 Tagen und pCloud, Korrigieren-Sprung in Normal+Tag).
- `backend/tests/test_frontend_node.py`: **85 passed**.
- Cache-Bump `alltag.js?v=20261113H`.
