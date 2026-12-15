# Changelog: Aufnahmedatum im Foto-Vollbild (12.11.2026)

**Wunsch Sebastian:** Im Foto-Vollbild soll das Datum sichtbar sein (Teil des
Foto-Feinschliffs: „Datum anzeigen, Gesichts-Kasten entmarkieren, Beschreibung
ganz ein/ausblenden, Griffleiste schiebbar").

## Was neu ist

- Beim Öffnen eines Fotos im Vollbild (Erzählen-Tab) zeigt **oben links** ein
  dezentes Etikett das Aufnahmedatum samt Zusatz — genau in der vorhandenen
  Schreibweise, z. B. `📅 15. Juli 2011, 14:30 Uhr · Original` bzw.
  `· korrigiert` (dieselbe Formatierung wie in der Bild-Zeile).
- Das Etikett **blockiert keine Gesten** (`pointer-events: none`) und
  verschwindet mit dem Vollbild (hängt am Overlay). Das ✕ bleibt oben rechts.
- Ohne Datum (andere Aufrufer wie das Quiz) bleibt alles wie bisher —
  die Anzeige ist rein zusätzlich (`if (optionen.datum)`).
- `erzaehlen.js` übergibt den Text über den neuen Helper `erzaehlDatumFuer`
  aus den bereits geladenen Bild-Infos — kein zusätzlicher Abruf.

## Belege

- `frontend/tests/test_bild_vollbild_datum.js` (neu): Anzeige-Struktur in
  `zeigeBildVollvollbild` + beide Erzählen-Übergabewege — alle grün.
- `node --check` auf app.js und erzaehlen.js sauber; Erzähl-Tests grün.

## Offen (ehrlich)

- **Handy-Abnahme** mit Sebastian.
- Die übrigen drei Teile des Foto-Wunsches (Gesichts-Kasten entmarkieren,
  Beschreibung ganz ein/ausblenden, Griffleiste schiebbar) brauchen seinen
  genauen Wortlaut — sie sind in der Übergabe als Klärungspunkte notiert,
  nicht geraten.
