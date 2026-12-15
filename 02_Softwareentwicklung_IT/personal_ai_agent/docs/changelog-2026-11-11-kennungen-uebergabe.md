# Gruppen-Mittelpunkte (kennungen.json) aufs Handy — 11.11.2026

## Was

`kennungen.json` (die 128-dimensionalen Gruppen-Mittelpunkte aus dem
PC-Gruppieren) kommt jetzt auf beiden Übergabewegen mit aufs Handy:

- **Kabel**: `termux/start-vorbereiten.sh` (Schritt 5) nimmt `kennungen.json`
  in die Übernahmeliste auf; `tools/handy/gruppen_aufs_handy.py --dateien
  kennungen.json --senden` legt sie in den Download-Ordner.
- **Kabellos**: `tools/pcloud/uebergabe_hochladen.py --dateien kennungen.json
  --schreiben` lädt sie nach `/Agent/uebergabe`; das Handy holt sie beim Start
  mit `termux/pcloud-uebernehmen.sh` (der Weg holt ohnehin alle Dateien des
  Ordners — hier war keine Code-Änderung nötig).

## Warum

Der Quiz-Knopf **„Neu sortieren"** (`POST /api/gruppen/neu-vorsortieren`) braucht
die Mittelpunkte, um offene Gruppen den benannten Personen zuzuordnen. Am Handy
fehlten sie; die App zeigte die ehrliche Meldung „Die Gruppen-Mittelpunkte
(kennungen.json) fehlen hier. Sie entstehen beim Gruppieren am PC." (von
Sebastian am 11.11.2026 gemeldet).

## Datenschutz

`kennungen.json` enthält Gesichtsvektoren. Freigegeben fürs eigene Gerät am
10.10.2026 (eigenes Gerät, eigenes pCloud-Konto, kein fremder Anbieter) — im
Code kommentiert in `termux/pcloud-uebernehmen.sh` und
`tools/pcloud/uebergabe_hochladen.py`.

## Grenzen / Pflege

Die Datei entsteht beim Gruppieren am PC (`tools/foto_sortierung/
personen_gruppieren.py --schreiben`). Nach jedem neuen Gruppieren erneut
übertragen (Befehl oben). Beide Wege sind idempotent (sha256) und sichern
vorhandene Fassungen als `*.vorher` bzw. `*.vor_<datum>`.

## Belege 11.11.2026

- Trockenlauf + Upload: `kennungen.json` (3.854.640 Bytes, sha256 2c8b9a08705e…,
  fileid 112204298005) in `/Agent/uebergabe/`.
- Tests: siehe Commit.
