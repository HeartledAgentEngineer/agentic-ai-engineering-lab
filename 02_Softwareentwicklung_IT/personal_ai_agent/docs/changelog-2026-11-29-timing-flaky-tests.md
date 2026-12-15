# Changelog 29.11.2026 — Timing-flaky Tests entschärft (Issue #216)

**Auslöser:** Zwei volle Läufe auf main (`-n auto`) zeigten **wechselnde** rote
Kandidaten (6 → 2 fails, unterschiedliche Tests). Alle Kandidaten sind isoliert
grün — klassische Timing-/Lock-Effekte unter Volllast, kein Produktfehler.
Issue #216 sammelt die Belege.

## Ursachen (belegt aus den Logs)

1. **Pipe-Handle-Effekt (Windows):** In `test_schnellstart.py` erbte der
   abgekoppelt gestartete Hintergrund-Sleep das Pipe-Handle von
   `subprocess.run(capture_output=True)`. Dadurch wartete der Aufruf unter Last
   bis zum Sleep-Ende — **gemessen: 6.5 s statt ~1.5 s** (“Schnellstart zu
   langsam trotz Hintergrund-Sleep: 6.50s”). Die 3-s-Schwelle lag mitten im
   Schwankungsbereich.
2. **Zu kurze PID-Wartefenster:** Der Lock-Schutz-Test wartete nur 3 s auf die
   PID-Datei des Halte-Prozesses; unter Last startete Git-Bash langsamer → das
   Skript sah den Lock als verwaist.
3. **Harte 5-s-Schwellen** in `test_pruefkreis.py` neben echten
   Python-Subprozessen (Start unter Last schwankt).

## Änderungen (nur Tests, kein Produktcode)

- **`test_schnellstart.py` – agent-ensure:** Ausgabe in **Dateien** statt Pipes
  (beide Aufrufe) — das beendet den Pipe-Handle-Effekt an der Wurzel. Stub-Sleep
  4 → 6 s (größerer Abstand zur 3-s-Schwelle); Wartefenster 8 → 15 s (beide).
- **`test_schnellstart.py` – Lock:** Halte-Prozess `sleep 5` → `sleep 60`
  (wird im `finally` beendet); PID-Wartefenster 3 → 15 s.
- **`test_pruefkreis.py`:** Hilfsprozess `sleep(8)` → `sleep(20)` und die zwei
  Schwellen `< 5` → `< 15` — weiterhin **unter** der 30-s-Zeitgrenze und unter
  der Hilfsprozess-Dauer, d. h. ein echtes Blockieren fällt weiterhin auf.
- **`test_rueckweg_handy.py`:** **bewusst nicht angefasst** — der Fail stammte
  aus dem Lauf VOR #214 (LF-Stand); im zweiten Volllauf und 10× in Serie grün.
  Bleibt beobachtet (im Issue dokumentiert).

## Belege

- Isoliert: `pytest test_schnellstart.py test_pruefkreis.py -q` → **104 passed**.
- Serie: `test_g0_stufe2…` 10× → **10/10 passed**.
- **Parallele Last (3 gleichzeitige pytest-Prozesse):** schnellstart **5 passed**
  (43 s) + schnellstart **5 passed** (42 s) + pruefkreis **99 passed** (38 s) —
  alle grün, keine Flakes.
