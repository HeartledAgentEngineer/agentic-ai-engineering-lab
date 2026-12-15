# Changelog 29.11.2026 — Nachtrag-Tests mit fester Uhr (Issue #167)

**Auslöser:** Issue #167 — zwei Tests in
`backend/tests/test_alltag_schlafbloecke_anschluss.py` nutzten `datetime.now()`
und wurden kurz nach Mitternacht rot (belegt: Volltest 25.11., 00:14–00:31;
derselbe Code um 23:14 grün). Zusätzlich hatte ein dritter Test nachts einen
ehrlichen Skip.

## Was geändert ist (nur Tests — kein Verhalten im Code)

1. **Neuer Helfer `_feste_uhr(monkeypatch, iso)`:** nutzt die bereits
   vorhandene, genau dafür gebaute Router-Funktion `alltag._jetzt()` und setzt
   sie im Test fest.
2. **`test_nachtrag_ohne_zeit_nimmt_die_aktuelle_uhrzeit`** ist jetzt
   parametrisiert über **00:19 UND 14:00**. Erwartung jetzt prüfbar und
   eindeutig: der Eintrag beginnt und endet immer am **Zieldatum** — nach
   Mitternacht greift die **23:59-Regel aus #171**, nie der Vortag.
3. **`test_nachtrag_endet_am_einschlafen`** läuft ebenfalls mit beiden festen
   Uhren; der Schlafbeginn `jetzt − 2 Std.` fällt damit deterministisch.
4. **`test_nachtrag_startet_am_aufwachen_wenn_tag_leer`** nutzt die feste Uhr
   14:00 — das Aufwachen (07:00) liegt damit immer in der Vergangenheit, der
   uhrzeitabhängige Skip nachts entfällt.

## Verhalten nach Mitternacht

Wie in #171 geklärt: **gewollt** (23:59-Regel), nicht Fehler im Code. Diese
Änderung macht nur die Tests deterministisch — die Produktionslogik ist
unangetastet.

## Beleg

```
pytest tests/test_alltag_schlafbloecke_anschluss.py tests/test_alltag_nachtrag_mitternacht.py -q
→ 44 passed (vorher 42; die beiden Nachtrag-Tests je zwei feste Uhren)
```

Die zwei Fixpunkte 00:19 und 14:00 sind exakt die im Issue genannten
Prüfzeiten.
