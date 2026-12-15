# Mahlzeiten tagesweise, anpassbar, per Sprache, mit automatischer Kalorienschätzung (15.11.2026)

Sebastian: „kallorienschätzung automatisch ergänzen und anpassbar, mahlzeiten
auch übersprache anpassbar machen bitte" (+ davor: „mahlzeiten auch tagesweise
und anpassbar").

## Was neu ist (im Alltag → Unterreiter „🍽 Mahlzeiten")

- **Tagesauswahl:** ◀ **Heute** ▶ — die Liste zeigt die Mahlzeiten genau dieses
  Tages. ＋ Eintragen trägt für den gewählten Tag ein (gestern/vorgestern
  inklusive).
- **Kalorien automatisch:** Beim Öffnen werden fehlende Kalorien **einmal**
  geschätzt — EIN Modellaufruf für alle offenen Mahlzeiten, jede Schätzung wird
  als **neue Fassung** gespeichert (append-only, nichts überschrieben). Danach
  stehen die Werte sofort da, ohne weiteren Aufruf.
- **Anpassbar je Zeile:**
  - 🎙 **per Sprache** — aufnehmen („nenn es Vollkornbrötchen", „das waren 300
    Kalorien", „die Mahlzeit bitte löschen"); EIN Modellaufruf setzt die
    Anweisung streng geprüft um, gespeichert wird über die bestehenden
    append-only-Wege.
  - ✏️ **ändern** — Zeit, Text und Kalorien direkt in der Zeile (Kalorien
    0–5000 geprüft), gespeichert als neue Fassung (PATCH, `explizite_zeit`
    setzt der Server).
  - 🗑 **löschen** — mit Rückfrage, über den bestehenden Löschweg.
- Nutzer-Korrektur aus derselben Stunde: **ein übergeordneter Tag/Woche-Umschalter
  für alle Reiter** (nicht je Unterreiter) — im Plan als S5 vermerkt.

## Technik

- `backend/app/services/alltag_speicher.py`: `kalorien` in `FELDER_STUNDE`.
- `backend/app/services/alltag_mahlzeiten.py`: die Auswertung liefert je Mahlzeit
  jetzt `id` und `kalorien`.
- `backend/app/services/essen_kalorien.py`: `fehlende_schaetzen(tage)` —
  schätzt nur, was noch keine Kalorien hat (ein Aufruf), speichert per
  `korrigieren`.
- `backend/app/services/essen_anweisung.py` (neu): `anwenden(mahlzeit, anweisung)`
  — ein Modellaufruf, streng geprüft (`essen`/`kalorien`/`loeschen`), speichert
  nichts, wirft nie; Log nur Modell/Dauer/Zeichen/Kosten.
- `backend/app/router/alltag.py`: `POST /essen/schaetzen?tage=N`,
  `POST /essen/anweisung {id, text}`, `/mahlzeiten` liefert `kalorien`.
- `frontend/alltag.js`: Tagesauswahl, Zeilen mit kcal + 🎙/✏️/🗑, Inline-Ändern,
  Auto-Schätzung, `aufnahmeStarten(ziel, feldKnopf, zweck)` kann einen eigenen
  Empfänger fürs Transkript; `_isoMitZone` für Zeitänderungen.
  Cache-Bumps `alltag.js?v=20261113F`, `style.css?v=20261113C`.

## Gefundener und behobener Bug (S1-Nachtrag)

`alltagSenden` liegt **außerhalb** der Modul-IIFE — der Nachtrag-Code aus S1 las
dort `zustand` und `el`: ein `ReferenceError` beim Senden. Jetzt reicht der
Aufrufer die Nachtrag-Daten als **Parameter** durch (`_nachtragFuer()` innerhalb
der IIFE); `alltagSenden` fasst nichts Modul-fremdes mehr an. Hätte der volle
Node-Lauf vor dem S1-Commit gegriffen, wäre er sofort aufgefallen — Lehre: vor
jedem Commit den **vollen** `test_frontend_node` laufen lassen.

Außerdem: `test_router_zerlegt_am_nickerchen` war **tageszeit-abhängig** (Sitzung
fest um 14:33 — morgens in der Zukunft, keine Zerlegung). Jetzt relativ zu
„jetzt" (90/45 Minuten vorher) — reproduzierbar zu jeder Tageszeit.

## Tests

- `test_essen_kalorien.py`: +2 (nur fehlende werden geschätzt und als neue
  Fassung gespeichert; ohne offene kein Aufruf).
- `test_essen_anweisung.py` (neu, 9): ändern/Kalorien/löschen, uneindeutig,
  unlesbar, Route ändern/löschen/404/400.
- `test_alltag_schlafbloecke_anschluss.py`: +1 (Tagesliste liefert kalorien);
  Zerlegungs-Test deterministisch.
- `test_alltag_mahlzeiten.js`: +13 Prüfungen (Abschnitt 7).
- **Voller Lauf: 141 passed** (`test_frontend_node`, Alltag- und Essens-Gruppe).
