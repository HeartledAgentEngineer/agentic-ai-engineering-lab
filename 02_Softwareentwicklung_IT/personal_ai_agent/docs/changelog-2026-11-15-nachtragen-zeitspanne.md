# Changelog 15.11.2026 — Nachtragen: Zeitspanne richtig, Zeile raus

**Auslöser (Sebastian, 15.11. abends, am Gerät):** „Wenn ich einen Tag
nachgetragen habe, wurde die Zeitspanne nicht vom Aufstehen bis zum
Schlafengehen gesetzt, sondern irgendwie bis 12 Uhr. War so eine dreieinige
Zeile mit Auswahl der Uhrzeit. Bitte entfernen. Man muss natürlich, wenn man
nachtragt, das vom Aufstehen bis zum wieder Einschlafen, die komplette Zeit
zählen."

## Was geändert ist

1. **Die Nachtrag-Zeile samt Uhrzeit-Feld ist entfernt** (`index.html`). Kein
   Hinweissatz, keine Uhren-Auswahl, kein 12:00-Vorgabewert mehr in der
   Oberfläche.
2. **Die Zeitspanne macht jetzt der Server** (`POST /api/alltag/eintrag`, nur
   das Datum kommt mit):
   - **Start = „vom Aufstehen":** Der Eintrag schließt an den letzten Eintrag
     des nachgetragenen Tages an; ist der Tag noch leer, setzt er am Aufwachen
     der Uhr-Nacht an (`aufwachzeit_fuer_tag`).
   - **Ende = „bis zum wieder Einschlafen":** Liegt das Einschlafen des Tages
     (früheste Uhr-Nacht, die an diesem Tag beginnt) vor der aktuellen
     Uhrzeit, endet der Nachtrag dort.
   - Nie wird an den Vortag angeschlossen (Versatz wäre falsch).
   - Ohne Uhrzeit-Feld gilt die **aktuelle Uhrzeit** als Bezug — kein 12:00
     mehr. `zeit` (HH:MM) bleibt als optionale Backend-Angabe für Sonderfälle.

## Tests (belegt)

- `backend/tests/test_alltag_schlafbloecke_anschluss.py`:
  - `test_nachtrag_ohne_zeit_nimmt_die_aktuelle_uhrzeit` (ersetzt den
    12:00-Test),
  - `test_nachtrag_endet_am_einschlafen` (Nacht beginnt heute vor 2 Std. →
    Ende dort),
  - `test_nachtrag_startet_am_aufwachen_wenn_tag_leer` (Nacht gestern 23:00 →
    heute 07:00 → Start 07:00; **ehrlicher Skip vor 8 Uhr**).
  - `test_router_zerlegt_am_nickerchen`: läuft nur, wenn der Nickerchen-Beginn
    in 9–19 Uhr fällt (`NICKERCHEN_STUNDEN`) — sonst Skip statt falsch-rot.
- `frontend/tests/test_alltag_nachtrag.js` neu gefasst: Zeile und Feld weg,
  nur `datum` geht mit, kein `body.zeit`, Sende-Weg ohne `zustand`-Zugriff.
- Lauf: **134 passed, 1 skipped** (backend/tests der Alltag-Dateien +
  test_frontend_node).

## Betrieb

Cache-Bump `alltag.js?v=20261113J`. In der App **🔄** tippen — dann ist der
neue Stand da.
