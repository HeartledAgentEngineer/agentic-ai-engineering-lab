# Changelog 07.12.2026: Schnellstart-Test lastfest (Issue #256)

## Befund
`tests/test_schnellstart.py::test_agent_ensure_kaltstart_blockiert_nicht_waehrend_vorbereitung_schlaeft`
fiel in 2 von 7 Volltests (`-n auto`) aus, einmal mit 3,61 s bei einer Grenze von 3,0 s. Einzeln lief er immer grün.

## Ursache
Der Test verglich die Laufzeit von `agent-ensure.sh` mit der Uhr. Unter Volllast startet Git Bash langsamer.
Die Laufzeit stieg deshalb über 3 s, obwohl `agent-ensure.sh` gar nicht blockierte. Die 6 s im Stub
`start-vorbereiten.sh` sind dagegen reine Wartezeit und verkürzen sich unter Last nicht.

## Änderung
Statt `dauer1 < 3.0` prüft der Test jetzt die Reihenfolge: Kehrt `agent-ensure.sh` zurück, darf `VORB_ENDE`
noch nicht im Protokoll stehen. Hätte der Aufruf auf die Vorbereitung gewartet, stünde es schon dort.
Gemessene Zeit, Meldung und alle übrigen Prüfungen (SERVER_START vor VORB_ENDE, Gegenprobe mit AUFTRAG) bleiben unverändert.
Gewählt wurde Weg (b) aus dem Issue: relativ zum Stub-Schlaf, nicht zur Uhr. (a), also serielles Ausführen,
hätte den Volltest verlängert. (c), eine höhere Grenze, hätte die Aussage geschwächt.

## Gegenprobe
In `termux/agent-ensure.sh` wurde vorübergehend `--abloesen` entfernt. Die Aktualisierung lief damit im Vordergrund.
Ergebnis: Der Test war rot mit „agent-ensure.sh hat auf die Vorbereitung gewartet (blockierender Kaltstart, 8.28s)“.
Danach wurde die Datei byte-genau wiederhergestellt.

## Nicht im Umfang
`test_import_app_main_laedt_keine_schweren_pakete`. Er fiel nur einmal aus, einzeln ist er grün, und sein Ausfall ist nicht belegt.
