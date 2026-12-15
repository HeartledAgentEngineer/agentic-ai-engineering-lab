# Changelog 2026-11-26: Mitternachts-Nachtrag für vergangenen Zieltag — Issue #171

## Hintergrund
Wurde nach Mitternacht (z. B. `00:19`) ein Nachtrag ohne explizite Uhrzeit für den Vortag erstellt, landete der Zeitraum ohne vorherigen Eintrag auf `Vortag-1 23:19 – Zieltag 00:19`, also am Tagesanfang statt am Ende des Zieltags.

## Änderungen
- **`backend/app/router/alltag.py`:**
  - Hilfsfunktion `_jetzt()` ergänzt (ersetzt direkten `datetime.now().astimezone()`-Aufruf in `eintrag_aus_satz()`).
  - Bei `nachtrag_tag < jetzt.date()` ohne explizite `zeit` und `0 <= jetzt.hour < 4` wird `23:59` des Zieltags als Endpunkt angesetzt; `_einschlafen_am_tag(nachtrag_tag)` kappt diesen ggf. weiter auf das Einschlafen der Uhr. So bleiben `von` und `bis` vollständig im Zieltag.

## Tests
- Neu: `backend/tests/test_alltag_nachtrag_mitternacht.py` (feste Uhr `00:19` ohne/mit Schlafbeginn, mit expliziter `zeit`, sowie für heute).
