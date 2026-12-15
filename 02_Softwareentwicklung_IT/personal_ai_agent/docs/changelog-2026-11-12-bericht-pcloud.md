# Changelog: Bericht direkt in die pCloud (12.11.2026, Abend)

**Sebastians Frage:** „wohin wird das PDF gespeichert — in die pCloud?" und
**Abnahme-Optimum:** „pCloud-Upload" des Berichts.

## Was jetzt geht

- **Neuer Knopf „☁️ In die pCloud"** in der Bericht-Vorschau: Der fertige
  Bericht (3/7 Tage) geht **ohne PC** direkt in Sebastians pCloud (oberste
  Ebene, Dateiname `Alltagsprotokoll TT.MM.JJJJ - TT.MM.JJJJ.html`).
- **Route:** `POST /api/alltag/bericht/pcloud` mit `{"tage": 3|7}` (Standard 7).
  Ehrliche Fehler: 400 bei anderer Tageszahl, 503 mit klarer Meldung, wenn der
  pCloud-Zugang fehlt oder pCloud nicht antwortet.
- **Service:** `PCloudService.hochladen(name, daten, typ)` — POST `uploadfile`
  gegen die pCloud-API (dieselbe Token-Quelle wie der lesende Zugang, nie
  geloggt).

## Was bewusst NICHT drin ist

- Kein Server-PDF: Im Backend gibt es keinen PDF-Renderer (nur pdfminer zum
  Lesen), und ungefragt wird nichts installiert. **Das PDF bleibt der
  🖨-Weg** (Android-Druck „In Dateien speichern" → Downloads; von dort
  Teilen → pCloud — die pCloud-App ist auf dem Handy installiert).
- Kein Ordner-Zwang: die Datei landet in der obersten Ebene, Sebastian
  sortiert selbst.

## Belege

- 25 passed in `test_alltag_schlafbloecke_anschluss.py` — darunter vier neue:
  Upload-Ablauf (HTML enthält Auswertung/Tabellen, keine Originalworte),
  ehrlicher 503 ohne Zugang, 400 bei `tage=5`, Standard 7 ohne Body.
- Frontend: `test_alltag_bericht_druck.js` und `test_alltag_mahlzeiten.js`
  grün (Knopf + Funktion im gerenderten HTML).
- Live-Test am Handy: Route aufgerufen, Datei liegt in der pCloud (Beleg im
  Übergabe-Log).
