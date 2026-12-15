# Changelog: Bericht-Knöpfe + Mahlzeiten nachtragen im Alltagsblatt (12.11.2026)

Freitags-Pfad, Schritt 2 (Wunsch Sebastian: Bericht am Handy öffnen und drucken;
„Mahlzeiten rückwirkend?" — beides jetzt bedienbar).

## Was neu ist

- Alltagsblatt, neuer Abschnitt **„Bericht"**:
  - Knöpfe **„3 Tage"** / **„7 Tage"** laden `GET /api/alltag/bericht`
    (Schlüssel über den zentralen Fetch in `app.js`) und öffnen das fertige
    HTML in einem neuen Fenster. Kann die Ansicht keine neuen Fenster
    (WebView), wird der Bericht als Datei
    `alltagsbericht-<N>-tage-<Datum>.html` heruntergeladen.
  - Druck-Hinweis: Im Fenster „Drucken" wählen → als PDF speichern/teilen.
- **„Mahlzeiten nachtragen"**: prüft alte Einträge (Modell, maskiert, nur
  lesend) und zeigt Anzahl + Beispiel; **„Vorschläge übernehmen"** legt neue
  Fassungen an (nichts wird überschrieben) und lädt Tag/Woche/Bericht neu.
- Route-Erweiterung: `{schreiben: true, kandidaten: [...]}` übernimmt GENAU
  die angezeigten Kandidaten — ohne zweite Modellrunde (neuer Zweig).
- Cache-Nummer `alltag.js` → `20261112A`.

## Belege

- `frontend/tests/test_alltag.js`: alle Prüfungen bestanden (**14 neue**:
  Dateiname, Knöpfe/hidden-Zustand in index.html, Schlüssel-Laden,
  Rückfall-Download, Kandidaten-Mitgabe, Neuladen nach Übernahme).
- pytest: `test_alltag_mahlzeiten` (8) + `test_alltag_bericht_route` (5) +
  `test_frontend_node` (72) = **85 passed**.
- Neuer Route-Test: Übernahme mit Kandidaten ruft den Strukturierer **0×**
  (keine Modellkosten beim zweiten Tipp).

## Offen (ehrlich)

- Handy-Abnahme: Bericht öffnen/drucken am Gerät (Sebastian); pCloud-Ablage
  weiter optional über den PC-Weg.
- Der scharfe Mahlzeiten-Lauf über echte Einträge bleibt sein Wort.
