# Changelog: Alltagsprotokoll Schnellkorrektur & Grundgefühle (Gleichmut, Liebe)

**Datum:** 2026-11-07 · **Komponente:** `personal_ai_agent` (Backend & Frontend)

---

## Kontext & Problem
1. **Fehlertoleranz bei Spracheingaben:** Wenn eine Spracheingabe im Alltagsprotokoll ungenau transkribiert wurde, musste der Nutzer bisher über „Ändern" den vollständigen Rückfrage-Ablauf (Stimmung → Anspannung → Gefühle → Tätigkeit) erneut durchlaufen und den gesamten Text neu einsprechen.
2. **Gefühlsspektrum erweitert:** Neben den sechs Ekman-Grundgefühlen (Freude, Trauer, Angst, Ärger, Ekel, Überraschung) fehlten neutrale/stoische Gemütszustände („Gleichmut" / „Gleichgültigkeit") sowie positive relationale Gefühle („Liebe").

---

## Änderungen

### 1. Backend: Grundgefühle Gleichmut & Liebe (`alltag_struktur.py`)
- `GRUNDGEFUEHLE` um `Gleichmut` und `Liebe` auf 8 Werte erweitert:
  `("Freude", "Trauer", "Angst", "Ärger", "Ekel", "Überraschung", "Gleichmut", "Liebe")`.
- `GEFUEHL_SYNONYME` ergänzt:
  - *gleichmut, gleichgültigkeit, gelassenheit, neutral* -> `Gleichmut`
  - *liebe, zuneigung, verliebtheit, verbundenheit* -> `Liebe`
  - *Hinweis:* `"ruhe"` wird bewusst nicht gemappt, um das bestehende Test- und Trennungsverhalten zu wahren.

### 2. Frontend: Inline-Schnellkorrektur (`alltag.js`, `style.css`, `index.html`)
- **Stift-Knopf (`✏️`):** Jeder Eintrag vom Typ `stunde` (im regulären Tagesablauf wie auch innerhalb von Wachphasen) erhält einen Stift-Knopf `alltag-edit-<id>`.
- **Inline-Editor (`alltagInlineEditor`):**
  - Textfeld mit bisheriger Aktivität (`e.aktivitaet || e.originalworte`) vorausgefüllt.
  - Diktat-Mikrofon (`🎙`) zum Anhängen von Sprache direkt in das Feld.
  - Speichern (`💾`) und Abbrechen (`✖`).
  - Tastaturkürzel: `Enter` speichert sofort, `Escape` bricht ab.
  - Speichern sendet `PATCH /api/alltag/eintrag/<id>` mit `{"aktivitaet": "<text>"}` und aktualisiert die Ansicht unmittelbar.
- **CSS-Klassen:** `.alltag-edit-zeile` und `.alltag-edit-feld` in `style.css`.
- **Cache-Busting:** Bumps in `index.html` (`style.css?v=20261107A`, `alltag.js?v=20261107B`).

---

## Verifikation
- `test_alltag_struktur.py`: 62 Tests bestanden (Backend-Gefühlserweiterung und Synonym-Mapping verifiziert).
- `test_alltag.js`: Alle Prüfungen bestanden (inkl. 9b Schnellkorrektur und 8 Grundgefühle mit Gleichmut/Liebe).
- Tor-Prüflauf (`tor.py`): Vollständig grün.
