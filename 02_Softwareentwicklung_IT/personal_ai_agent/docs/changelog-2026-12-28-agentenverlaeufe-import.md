# Agentenverläufe täglich ins Archiv am Handy (#653, Schritt 2)

Gespräche mit Claude Code, Codex, Antigravity und Hermes kommen vom PC in den Suchindex am Handy.

## Weg

1. **PC:** `tools/archiv/agentenverlaeufe_senden.py --schreiben` sammelt mit `agentenverlaeufe_lesen.py` und lädt das
   gepackte Paket nach `/Agent/verlaeufe` in die eigene pCloud. Gleicher Inhalt wird nicht noch einmal geladen.
   `tools/archiv/verlaeufe-taeglich.ps1 -Einrichten` meldet das für jeden Abend um 20:30 Uhr an, `-Entfernen` meldet es ab.
2. **Handy:** `tools/handy/agentenverlaeufe_importieren.py --schreiben` holt das Paket und hängt an, was fehlt. Im
   Tagesimport läuft das nur mit dem neuen Schalter `agentenverlaeufe` (Checks-Fenster, ab Werk aus).

## Regeln

- Jedes Programm ist eine eigene Quelle: `claude-code`, `codex`, `antigravity`, `hermes`.
- Angehängt wird in einer Transaktion. Ein kaputtes oder abgeschnittenes Paket schreibt nichts.
- Wiedererkannt wird eine Nachricht an Quelle, Rolle und Zeitpunkt. Ändern sich die Regeln zum Entfernen von
  Zugangsdaten, entsteht nichts doppelt; schon Gespeichertes behält seinen Text.
- Kein Sprachmodell, keine Vektoren: Gefunden wird bisher nur nach Wörtern. Die Bedeutungssuche ist ein eigener Schritt.
- Die Nummernbereiche jedes Laufs stehen in `meta` unter `agentenverlaeufe_importe` und sind der Rückweg.

`uebergabe_hochladen.py` bucht im Manifest jetzt den tatsächlichen Zielordner statt immer `/Agent/uebergabe`.

## Nachweis

`tests/test_agentenverlaeufe_import.py` und `tests/test_tageslauf.py` mit erfundenen Verläufen, ohne Netz. Der Lauf mit
echten Verläufen über die pCloud ans Handy steht noch aus.
