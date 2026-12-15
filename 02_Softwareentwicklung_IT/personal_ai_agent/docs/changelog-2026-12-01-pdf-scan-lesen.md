# Changelog 01.12.2026: Eingescannte PDFs lesen (Issue #224)

## Problem
`datei_ansehen` las PDFs nur über die Textschicht (pdfminer). Eingescannte PDFs bestehen
aus Seitenbildern. Bei ihnen kam leerer Text heraus, und der Agent meldete
„enthält keinen lesbaren Text".

## Lösung
- Neu: `backend/app/services/pdf_scan.py`
  - `seitenbilder(pfad)` liefert je Seite ein JPEG mit höchstens 1600 px Kantenlänge.
    - Weg A: Rendern mit `pypdfium2`. Das Paket ist optional.
    - Weg B: Die eingebetteten Seitenbilder werden über pdfminer gezogen. Dafür
      braucht es keine neue Abhängigkeit, das ist der Weg für Termux. Unterstützt
      sind JPEG, JPEG2000 sowie Flate-Bitmaps (1 Bit, Grau, RGB). CCITT und JBIG2
      werden übersprungen.
  - `transkribieren(pfad)` schickt **alle** Seiten in Paketen zu je 6 Seiten an das
    Vision-Modell (`MODELL_VISION`). Der Aufruf läuft über den `OpenRouterZDRClient`,
    also mit erzwungenem ZDR und `data_collection: deny`.
    - Das Modell schreibt nur ab: Ankreuzfelder als `[x]`/`[ ]`, Tabellen zeilenweise.
    - Es speichert nichts und wirft nie.
    - Ins Log kommen nur Seitenzahl, Dauer und Modell.
- `werkzeuge._datei_ansehen`: Liefert eine PDF keinen Text, wird sie per
  Bilderkennung gelesen. Die Antwort sagt dazu, dass es eine Abschrift ist.
  Die Grenze liegt bei `MAX_ZEICHEN_SCAN = 40000`.
  Bei einer Kürzung nennt das Werkzeug die Seite der Schnittstelle (`_scan_kuerzen`).
- `werkzeuge.Ergebnis` hat das neue Feld `grenze` (Standard 6000). Damit kürzt `ausfuehren()` den
  Scan-Text nicht mehr nachträglich auf 6000 Zeichen. Für alle anderen Werkzeuge bleibt die
  Grenze gleich.
- `requirements.txt`: `pypdfium2` als optionales Paket für das Rendern von Scans.

## Entscheidungen von Sebastian
- Das Vision-Modell liest, wie bei Fotos. Lokales OCR gibt es nicht.
- Gelesen werden alle Seiten.

## Nicht im Umfang
- Chat-Upload (`router/upload.py`), dafür kommt ein eigenes Issue.
- Zwischenspeicher für Abschriften.

## Tests
`backend/tests/test_pdf_scan.py`, nur mit erfundenen, im Test erzeugten Bild-PDFs und
einem Fake-Client.
