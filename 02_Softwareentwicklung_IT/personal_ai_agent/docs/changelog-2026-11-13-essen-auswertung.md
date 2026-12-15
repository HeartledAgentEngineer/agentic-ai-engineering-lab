# Essen-Auswertung (13.11.2026)

Sebastian: „Ich möchte bitte das alles wieder sehen von den letzten Tagen, von
den letzten beiden Wochen … zusätzlich noch den Reiter mit Essen … aber soll es
auch automatisch aus meinen Angaben die Mahlzeiten schon rausnehmen … manchmal
verwende ich einige Mahlzeiten doppelt, dann müsste natürlich das zusammengeführt
werden, dass es nur eine Mahlzeit ist. Und manchmal esse ich auch mittags und
abends das Gleiche."

## Was neu ist

- **`alltag_mahlzeiten.auswertung(tage=14)`** (neu): wertet die Mahlzeiten der
  letzten Tage aus — je Tag die Mahlzeiten (Zeit + Text), Anzahl je Tag,
  Gesamtsumme und **Wiederholungen** (wie oft dasselbe Essen vorkam, mit den
  Tagen). Nichts wird verändert oder gelöscht — nur gezählt.
- **Doppelte zusammengeführt:** gleicher Text innerhalb von **60 Minuten**
  zählt einmal (versehentlich doppelt diktiert). **Mittags und abends dasselbe**
  bleibt **zweimal** — es liegt mehr als eine Stunde auseinander.
- **`GET /api/alltag/essen/auswertung?tage=14`** (neu; 1–60 Tage): liefert die
  Auswertung. Kaputte Werte werden begrenzt, Lesefehler sind ehrliche Meldungen.
- **Essen-Reiter zeigt die Auswertung** („Auswertung (14 Tage)"): Status-Zeile
  mit Summe, Liste der Wiederholungen („🔁 Brötchen — 4× (06. 07. 09. 12.)") und
  Liste „Was ich gegessen habe" — je Tag Datum, Anzahl und die Mahlzeiten mit
  Uhrzeit. Kein `innerHTML` (createElement/appendChild).

## Hinweis zur Datenlage

`eintrag_anhaengen` verkettet Startzeiten automatisch („Anschluss"): jeder neue
Eintrag beginnt dort, wo der vorige endete. Die Auswertung zählt deshalb die
**gespeicherten** Einträge — doppelt Diktiertes liegt dadurch nah beieinander
(< 60 Minuten) und wird zusammengeführt.

## Tests

- `backend/tests/test_alltag_schlafbloecke_anschluss.py`: 3 neue Tests
  (doppelte zusammenführen inkl. mittags/abends dasselbe, Wiederholungen zählen,
  leerer Tag zählt mit) — 30 passed in der Datei.
- `frontend/tests/test_alltag_mahlzeiten.js`: Abschnitt 3+4 neu (Auswertungs-
  Bereich in der Seite, Routen-Aufruf, Summen-Status, Wiederholungs-Zeile,
  Essen-Reiter lädt die Auswertung) — alle Prüfungen bestanden.

## Geplant als Nächstes (Sebastian)

- **Kalorienschätzer** für die Mahlzeiten (Schätzung, klar als Schätzung
  gekennzeichnet).
