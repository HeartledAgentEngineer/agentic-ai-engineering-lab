# Changelog: Mini-Gesichter aussortiert (12.11.2026, Sebastians Wort)

**Auftrag (Sebastian, 12.11.):** Die ganz kleinen/unsicheren Gesichter sollen
**gelöscht** werden — „wir können später immer noch mal einen Suchlauf machen".

## Ergebnis (echte Zahlen, zweimal belegt)

- Trockenlauf: 30.830 Zeilen im Bestand, **1.944 entfernt**, 28.886 bleiben.
- Ausgeführt im Anschluss: dieselben Zahlen, **geschrieben**.
- **Sicherung:** `~/foto_sortierung/personen_gruppen/gesicht_zuordnung.jsonl.vor_2026-11-12-0451`
  — der Rückweg (`zurueckholen`) ist eingebaut und getestet.
- **Handy-Übergabe:** die neue Fassung liegt in pCloud `/Agent/uebergabe/`
  (fileid 108912351235, 11,5 MB, sha256 aed8336d051c) — `pcloud-uebernehmen.sh`
  legt sie beim nächsten Start nach `~/foto_sortierung/` (mit eigener Sicherung).

## Was gebaut ist

- `gesichter_nachpruefung.kandidaten_aussortieren(max_px, score_unter, schreiben=False)`:
  entfernt **nur** Zeilen, die „klein UND unsicher" sind (Standard < 80 px UND
  Score < 0,7). Zeilen mit unlesbaren Werten, ohne bbox/score oder kaputte
  Zeilen werden **nie** angefasst. Trockenlauf ist Standard; geschrieben wird
  atomar (`.teil` + Ersetzen), vorher entsteht die Sicherungskopie.
- `gesichter_nachpruefung.zurueckholen(sicherung)`: macht eine Sicherung wieder
  zum Bestand — der jetzige Stand wird dabei selbst gesichert.
- **Kollisionsschutz (Testfund):** Sicherungsnamen bekommen bei Kollision
  `_2`, `_3`, … — sonst hätte ein zweiter Lauf in derselben Minute die erste
  Sicherung überschrieben (der Rückweg wäre still verloren gewesen).

## Belege

- `backend/tests/test_gesichter_aussortieren.py` (neu, 5 Tests): Trockenlauf
  ändert nichts; Schreiben entfernt genau die Kandidaten + legt Sicherung an;
  Schwellen greifen exakt (unter, nicht bis); `zurueckholen` stellt
  byte-gleich wieder her; fehlender Bestand = ehrlicher Fehler. Zusammen mit
  Nachprüfungs- und Quiz-Tests **107 passed**.

## Offen

- Handy-Abnahme: nach dem nächsten App-Start sollten die Mini-Gesichter aus
  allen Listen/Quiz-Sichten verschwunden sein.
