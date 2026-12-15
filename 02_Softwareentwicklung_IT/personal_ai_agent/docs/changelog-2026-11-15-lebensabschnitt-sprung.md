# Lebensabschnitt-Sprung im Bild-Editor (15.11.2026, A2 aus der Restliste 12.11.)

Sebastian (12.11.2026): „Im Bild-Editor: markierten Gesichts-Rahmen auswählen →
‚Lebensabschnitt von <Name>' — springt zur Person und deren zeitlichen
Abschnitten."

## Was neu ist

Im Bild-Vollbild (Cloud-Bild bearbeiten) gibt es neben „Person suchen" einen
Knopf **„🕰 Lebensabschnitt"**:

- Ist der markierte Rahmen einer **benannten Person** zugeordnet, zeigt der
  Knopf **„🕰 Lebensabschnitt von <Name>"** und ist aktiv; ohne Namen ist er
  gedimmt und sagt freundlich „Zuerst einen benannten Rahmen antippen."
- Ein Tipp schließt das Vollbild und springt in die **Ansicht „Bekannte"** direkt
  auf **diese Person** — dort stehen ihre **Lebensabschnitte & Erinnerungen**
  (die Ansicht `#gruppen-person-lebensabschnitte` mit Karten, Jahren und
  Begleiterlisten gab es bereits; es fehlte nur der Weg vom Bild dorthin).

Es wurde **kein** neuer Dienst gebaut: `lebensabschnitte_service` und
`window.gruppenPersonOeffnen` existierten; der Sprung nutzt sie.

## Technik

- `frontend/app.js`: Knopf `#vollbild-lebensabschnitt` in der Werkzeugleiste
  (nach dem Personen-Knopf); die vorhandene `personWahlMalen`-Pflege setzt
  `dataset.person`, Dimmen und Beschriftung je markiertem Rahmen. Beim Tipp:
  `ov.remove()` (Vollbild zu) → `window.appAktiviereTab('gruppen')` →
  `window.gruppenOeffnen()` → `window.gruppenPersonOeffnen(name)`, alles
  null-sicher, mit ehrlicher Meldung im Fehlerfall. Cache-Bump
  `app.js?v=20261113B`.
- `frontend/tests/test_bild_lebensabschnitt.js` (neu, 12 Prüfungen): Knopf,
  Pflege über den markierten Rahmen, Sprung-Reihenfolge (Vollbild schließt
  zuerst), ehrliche Meldung ohne Namen. In `test_frontend_node.py` eingetragen.
- **Läufe:** die neue Testdatei grün; `test_frontend_node` **86 passed**.

## Restliste-Stand (12.11.)

A1 (Bild→Anlass) ✅ · **A2 (Lebensabschnitt) ✅** · B3–B5 (Anlassgruppen-UI)
offen · C/D (Telefonmodus, Geräte-Abnahmen) warten auf Sebastians Feldtest ·
E13 voller Prüflauf läuft.
