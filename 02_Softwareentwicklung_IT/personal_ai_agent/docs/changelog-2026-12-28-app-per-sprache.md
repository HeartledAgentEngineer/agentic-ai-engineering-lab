# Die App per Sprache bedienen (28.12.2026, Issue #62)

Jeder Hauptbereich, die Unterbereiche von Alltag und Orbit sowie die Fenster Gedächtnis, Selbsttest, Modellauswahl und Menü lassen sich jetzt per Sprache öffnen. Einträge im Alltag und Erinnerungen lassen sich diktieren.

| Sagen | Wirkung |
|---|---|
| „Öffne Sonos / Orbit / Mahlzeiten / Schlaf / den Tagesablauf / das Gedächtnis / den Selbsttest / die Modellauswahl / das Menü“ | öffnet das Ziel, offene Fenster gehen vorher zu |
| „Wochenansicht anzeigen“, „Zeige die Tagesansicht“ | schaltet im Alltag um |
| „Schließ das Fenster“, „Eine Ebene zurück“ | schließt das Oberste: Menü, Fenster, dann Bereich |
| „Trag ein: 14 Uhr Spaziergang“ | legt den Text im Alltag bereit, gespeichert ist noch nichts |
| „Eintragen“ | speichert den bereitgelegten Text |
| „Erinnerung: Rad reparieren“ | legt „Merk dir: …“ im Chat bereit |
| „Absenden“ | schickt die Chatnachricht ab |

**Regeln**
- Ein Befehl muss der ganze Satz sein. „Wie war mein Schlaf letzte Woche?“ bleibt eine Frage an Orbi.
- Speichern und Absenden brauchen immer einen zweiten Satz. Im Gespräch mit Orbi gilt „eintragen“ nur direkt nach einem vorbereiteten Eintrag, sonst beantwortet es Orbis Rückfrage.
- Die Oberfläche führt nur Ziele aus ihrer festen Liste aus (`SPRACH_ZIELE` in `frontend/app.js`). Der Server erkennt sie über `ZIELE` in `backend/app/services/sprachbefehl_service.py`; ein Test vergleicht beide Listen. Löschen ist nicht dabei.
- Im Telefonmodus (Auto) bleibt der Bildschirm unverändert.

**Grenzen:** Einzelne Knöpfe innerhalb der Bereiche, zum Beispiel ein bestimmter Lautsprecher in Sonos oder ein Feld im Personenprofil, sind nicht dabei. Android-eigene Teile ebenso nicht.

**Bibliothek:** keine. Es sind feste Sätze auf der vorhandenen Befehlserkennung, ohne Modellaufruf.

Tests: `backend/tests/test_sprachbedienung.py`, `frontend/tests/test_sprachbedienung.js`. Mit dem Mikrofon am Handy noch nicht erprobt.
