# Changelog: Vom Bild zum Anlass springen (12.11.2026, Abend)

**Sebastians Wunsch:** „Ich bin gerade auf einem Bild … und kann noch nicht vom
Bild aus zu den anderen Bildern des Anlasses springen."

## Was jetzt geht

- **Knopf „📖 Zum Anlass" im Bild-Vollbild:** ein Tipp genügt — das Bild sucht
  per neuer Route seine Anlässe und springt zum neuesten Anlass (alle Bilder
  in der gewohnten Anlass-Ansicht, Wischen inklusive).
- **Route** `GET /api/erzaehlen/bilder/{fileid}/anlaesse`: nutzt die
  bestehende Rückwärtssuche `anlaesse_zu_kennungen` (nur lesend, nur Klartext;
  unbekannte Bilder liefern eine leere Liste, kaputte Kennungen 400).
- Ehrliche Meldung, wenn ein Bild in keinem Anlass liegt.

## Belege

- `backend/tests/test_bild_anlaesse.py` neu: Bild→Anlass, unbekannt=leer,
  Route 200/leer, kaputte Kennung 400 — 4 passed.
- `frontend/tests/test_bild_anlass_sprung.js` neu: Knopf, Routen-Aufruf,
  Öffner-Aufruf, ehrliche Meldung, Export `window.erzaehlAnlassOeffnen` —
  alle Prüfungen bestanden.
- Cache-Bumps `app.js?v=20261112C`, `erzaehlen.js?v=20261108D`.
