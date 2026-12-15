# Changelog 15.11.2026 — Tage im Oberanlass mit Erinnerung (B4)

**Aus Sebastian Anlass-Wunsch (11.–15.11.):** „… und darin nach Tagen sortiert,
sodass ich zum ganzen Anlass und zu jedem Tag Erinnerungen speichern kann."

## Was gebaut ist

In jeder aufgeklappten Oberanlass-Karte gibt es jetzt den Bereich **„📅 Tage"**:

1. **Tag anlegen („＋ Tag"):** Datum (nativer Datums-Wähler des Handys), ein
   Titel („Strand") und optional die Erinnerung. Die Tage werden im Backend
   nach Datum sortiert geführt (ohne Datum ans Ende).
2. **Erinnerung je Tag:** Antippen des Notiz-Textes öffnet ein Feld direkt am
   Tag — ✓ speichert (Enter geht auch). Leere Tage zeigen
   „(Erinnerung eintragen …)".
3. **Tag entfernen (✕):** nimmt genau diesen Tag aus dem Oberanlass.
4. **Backend:** `anlassgruppen._tage_saeubern` trägt je Tag jetzt `notiz`
   (max. 500 Zeichen, `TAG_NOTIZ_MAX_LAENGE`); gespeichert wird weiter
   append-only über dieselbe Route — die vorige Fassung bleibt erhalten.

**Bilder je Tag:** Die Bild-Zuordnung pro Tag (Fotos aus den Unteranlässen
dieses Tages in einer Tages-Ansicht) ist bewusst noch nicht dabei — die
Unteranlässe mit allen Bildern sind in der Karte einen Tipp entfernt (↗).
Das ist der nächste Anlass-Schritt (B5-Nähe).

## Tests (belegt)

- `backend/tests/test_anlassgruppen.py`: 2 neue Tests (Notiz je Tag kommt
  zurück; zu lange Notiz → klarer Fehler) — **11 passed**.
- `frontend/tests/test_anlassgruppen.js`: +6 Prüfungen (Tage-Sektion,
  deutsches Datum, Erinnerung bearbeiten, Anlege-Felder, append-only über die
  Tage-Liste, Entfernen).
- `pytest tests/test_frontend_node.py tests/test_anlassgruppen.py -q` →
  **99 passed**.
- Cache-Bumps: `erzaehlen.js?v=20261116E`, `style.css?v=20261116D`.

## Offen (ehrlich)

- Tages-Ansicht mit den Fotos des Tages (siehe oben).
- Handy-Abnahme (Sebastian): auswählen, zusammenlegen, Tag + Erinnerung —
  nach dem 🔄.
