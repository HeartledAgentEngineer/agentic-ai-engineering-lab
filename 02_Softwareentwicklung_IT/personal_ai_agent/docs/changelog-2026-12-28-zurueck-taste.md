# Zurück-Taste schließt Bereiche statt die App (#591)

Aus Bekannte, Alltag, Sonos und Orbit führt die Zurück-Taste in den Chat. Erst aus dem Chat heraus beendet sie die App. Das Kreuz, der Klick neben das Blatt und in Orbit die Escape-Taste schließen weiterhin, ohne die Seite zu verlassen.

**Ursache:** Die Navigation zeigte das Blatt, bevor Alltag seinen Verlaufseintrag anlegen konnte. Bekannte, Sonos und Orbit hatten gar keinen. Das Kreuz in Alltag ging trotzdem immer einen Schritt zurück.

**Lösung:** `frontend/app.js` führt einen gemeinsamen Eintrag für diese vier Bereiche. Ein Wechsel zwischen ihnen legt keinen zweiten an, beim Schließen wird er wieder abgebaut. Zurück löst dasselbe aus wie das Kreuz, damit jedes Modul Aufnahme und Zeitgeber selbst beendet. `frontend/alltag.js` greift nicht mehr in den Verlauf ein. Öffnet die Erinnerung das Alltag-Blatt direkt, meldet es sich ebenfalls bei `app.js` an. Erzählen behält seine eigenen Ebenen.

Eine Bibliothek ist dafür nicht nötig, die Verlaufsfunktionen des Browsers reichen.

Geprüft mit `frontend/tests/test_zurueck_bereiche.js` (vor der Korrektur rot) und den übrigen Frontend-Prüfungen. Ein Test der installierten App steht noch aus.
