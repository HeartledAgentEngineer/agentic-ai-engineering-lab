# Kalorienschätzer (13.11.2026)

Sebastian: „wir sollten es noch mal erweitern, quasi um ein Kalorienschätzer."

## Was neu ist

- **`essen_kalorien.schaetzen(texte)`** (neu, `backend/app/services/essen_kalorien.py`):
  EIN Modellaufruf (dasselbe günstige Modell wie die Alltag-Struktur, über
  OpenRouter mit `data_collection: deny`) schätzt grob kcal je Mahlzeit. Die
  Antwort wird streng geprüft: genau ein Posten je geliefertem Text
  (Reihenfolge), kcal nur als ganze Zahl 0–5000 — sonst `None`. Speichert
  nichts, wirft nie; ins Log gehen nur Modell, Dauer, Zahl und Kosten.
- **`POST /api/alltag/essen/kalorien?tage=7`** (neu; 1–14 Tage): nimmt die
  Auswertung (Doppelte zusammengeführt), schätzt in EINEM Aufruf und liefert
  je Tag `gesamt_kcal`, die Posten (Zeit, Text, kcal) und die Summe. Ohne
  Mahlzeiten oder ohne Schlüssel kommt eine ehrliche Meldung — nichts wird
  erfunden. Die Antwort trägt den Hinweis **„Grobe Schätzung — keine
  medizinische Angabe."**
- **Essen-Reiter**: neuer Abschnitt „Kalorien" mit Knopf **„🔢 Kalorien
  schätzen"** — nach dem Tipp zeigt die App je Tag die Summe mit den Einzelwerten
  („Do 13.11. — 1.850 kcal (250 + 600 + 1.000)"), die Gesamt-Zeile und den
  Schätz-Hinweis. Kein `innerHTML` (createElement/appendChild).

## Tests

- `backend/tests/test_essen_kalorien.py` (neu): 9 Tests — Reihenfolge/Mapping,
  unlesbare Antwort, fehlende Posten → `None`, unsinnige kcal → `None`, leere
  Liste, Netzfehler, Route mit Tagessummen, Route ohne Mahlzeiten, Modellfehler
  wird durchgereicht. Alle 9 passed.
- `frontend/tests/test_alltag_mahlzeiten.js`: Abschnitt 5 neu (Knopf, Status,
  Tagesliste, Routen-Aufruf, ehrliche Meldung, Schätz-Hinweis, Verdrahtung).

## Kosten

Ein Aufruf je Tipp auf den Knopf, dasselbe günstige Modell wie die Alltag-
Struktur. Die Antwort nennt `kosten_usd` (OpenRouter-Usage) — sie steht im
Log und in der Antwort, nicht in der Oberfläche.
