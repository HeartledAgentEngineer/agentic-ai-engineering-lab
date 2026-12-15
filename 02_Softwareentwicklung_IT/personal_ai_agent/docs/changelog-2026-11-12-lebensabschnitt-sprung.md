# Changelog: Vom markierten Charakter zum Lebensabschnitt (12.11.2026, Nacht)

**Sebastians Wunsch:** „wenn ich einen Charakter ausgewählt hab, den Kasten, der
markiert ist, möchte ich zu dem Lebensabschnitt dieser Person springen können."

## Was jetzt geht

- **Knopf „📅 Lebensabschnitt"** in der Personen-Leiste des Bild-Editors/
  Vollbilds: Er nimmt den **markierten** Charakter (bzw. die erste benannte
  Person) und springt in die **Personenansicht** — dort stehen die
  Lebensabschnitte der Person bereits (Karten mit Jahren, Begleitern und
  Aussage, `lebensabschnitte_fuer_person`).
- Ohne benannte Person im Bild: ehrliche Meldung („Kein Name im Bild — erst
  eine Person benennen.").
- Neu exportiert: `window.gruppenPersonOeffnen` (gruppen_quiz.js) — derselbe
  Weg, den die Personenliste schon benutzt.

## Belege

- `frontend/tests/test_bild_anlass_sprung.js` erweitert (A2-Prüfungen:
  Knopf, Aufruf mit dem markierten Namen, ehrliche Meldung, Export) — alle
  Prüfungen bestanden; `test_tab_leiste.js` ebenfalls grün.
- Cache-Bumps `app.js?v=20261112D`, `gruppen_quiz.js?v=20261108E`.
