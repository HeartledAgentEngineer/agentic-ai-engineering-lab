# Changelog 11.12.2026 — Kalender-Anbindung über ICS-Feeds (Issue #358, Teil 1)

**Auslöser:** Sebastian (10.12.2026): „kalenderplug in fehlt auch noch" —
Termine lesen und im Chat abfragen können.

## Was neu ist

- **`backend/app/services/kalender_service.py` (neu):** rein lesender Abruf
  der eigenen Kalender-Feeds (Google/Outlook „Geheimer Link im iCal-Format").
  Der ICS-Parser ist bewusst **dependency-frei** (kein `icalendar`-Paket):
  Zeilen-Faltung (RFC 5545), `VALUE=DATE` (ganztägig), `TZID=`-Zeiten,
  `Z`-Zeiten (UTC → Europe/Berlin via `zoneinfo`), Text-Escapes (`\,` `\;`
  `\n`), `STATUS:CANCELLED` wird übersprungen, mehrere Feeds werden
  zusammengeführt (Duplikate je Termin-Kennung nur einmal).
- **Quellen lokal, nie im Repo:** `KALENDER_ICS` (einzelne URL) oder
  `~/.config/heyagent/kalender.json` (Pfad per `KALENDER_JSON` überschreibbar)
  mit `{"feeds": [{"name": "Privat", "url": "https://…"}]}`. Ohne Quelle:
  ehrliche Meldung („Keine Kalender-Quelle eingerichtet …"), kein Rate-Spiel.
- **Chat-/Sprach-Werkzeug `kalender_termine`** („Was steht diese Woche an?",
  „Habe ich morgen Termine?"): Zeitraum 1–31 Tage, Standard 7; deutsche
  Ausgabe mit Wochentag, ganztägig/Uhrzeit und Ort. Registriert in
  `werkzeuge.py` (REGISTER 29 → 30) und `faehigkeiten.py` (Stichwörter
  kalender/termin/termine/verabredung/ics).
- **`tzdata>=2024.1`** in `backend/requirements.txt` (zoneinfo-Zeitzonen für
  Windows; auf Termux liefert das System die Daten zusätzlich).

## Belege

- Neu `backend/tests/test_kalender_service.py` (12 Tests, vollständig offline
  mit synthetischen ICS-Daten): Zeitformen, Faltung, Escapes, Fenster,
  Sortierung, Duplikat-Feeds, defekte Quelle neben guter Quelle, Abruf-Wurf,
  leeres Fenster, ehrliche Meldung ohne Quelle.
- Lauf: `pytest tests/test_kalender_service.py tests/test_werkzeuge.py
  tests/test_daten_aendern_werkzeuge.py -q` → **46 passed**.

## Noch offen (bewusst)

- **Sebastians Feed-Links** eintragen (geheime ICS-Links, bleiben lokal) —
  erst dann ist der Live-Beleg am Gerät möglich; das Issue #358 bleibt dafür
  offen („Teil von #358").
- Anzeige in der App (Monats-/Wochenansicht) ist ein späterer Schritt.
