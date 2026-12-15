# Changelog: Bericht als Tabellen-Auswertung + Mahlzeiten sichtbar (12.11.2026)

**Wunsch (Sebastian):** „mehr Auswertung tabellarisch statt Auflistung von
allem" und „was ist mit den Mahlzeiten?"

## Was neu ist (backend/app/services/alltag_export.py)

- **„Auswertung: Tage im Überblick"** (Tabelle, direkt nach den Grafiken):
  pro Tag **Schlaf (Uhr)**, **Aufgewacht**, **Stimmung Ø**, **Anspannung Ø**,
  **Einträge**, **Mahlzeiten** — mit fettgedruckter **Schnitt-Zeile**.
- **„Zusammenhänge"**: die Zusammenhangstexte der Wochenauswertung
  (`alltag_auswertung.woche`) stehen jetzt auch im Bericht — als
  „Zusammenhänge, keine Beweise"; fällt die Rechnung aus, fehlt der Block
  still (der Bericht scheitert nie daran).
- **„Mahlzeiten"** (Tabelle Tag | Zeit | Was) aus den `essen`-Feldern; ohne
  erfasste Mahlzeiten steht ein ehrlicher Hinweis statt einer leeren Tabelle.
- **Einträge je Tag als Tabelle** (Zeit | Tätigkeit | Stimmung | Anspannung |
  Gefühle | Mahlzeit) statt Aufzählung; **Uhr-Sitzungen als Tabelle**
  (Zeit | Art | Dauer | Phasen). Anhang „Originalworte" bleibt getrennt.
- Datenschutz unverändert: keine KI-Interpretation, fehlende Angaben als
  „nicht erfasst", Lücken werden nicht ergänzt.

## Nachtrag (gleicher Abend, am echten Bericht aufgefallen)

- **Überlappende Uhr-Sitzungen zählen einmal:** Die Uhr liefert mehrere sich
  überlappende Sitzungen; stumpfes Addieren zeigte „17:12" bzw. „24:06" Schlaf
  für eine Nacht. Die Spannen werden jetzt verschmolzen (Union, über Mitternacht
  korrekt), Nickerchen zählen nicht — wie die Wochen-Auswertung.
- **Aufwachzeit kurz:** Die Spalte zeigt „06:40" statt des langen Roh-Textes
  mit Quellzeit-Hinweis. Beide Punkte mit Tests (`12 passed`).

## Belege

- `tests/test_alltag_export.py` — **10 passed** (zwei Struktur-Kriterien auf die
  Tabellenform gezogen: Dauer-Zelle + Spaltenkopf, Anspannung-0 als Zelle).
- Geräteprobe folgt: Handy-Bericht nach Pull ziehen und als Bild zeigen.

## Offen

- Die echten Einträge tragen bisher **kein einziges Mahlzeiten-Feld**
  („🍽 nicht erfasst" in allen 35 Zeilen) — die Mahlzeiten-Erkennung kam erst am
  11.11.; der Nachlauf („Mahlzeiten nachtragen") wurde nie übernommen. Sobald
  übernommen, füllt sich die Mahlzeiten-Tabelle von selbst.
