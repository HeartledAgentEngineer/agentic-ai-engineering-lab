# Changelog 24.11.2026 — Orbi spricht oder hört zu: Sonos wird leiser (S3)

Slice S3 aus `.hermes/plans/alignment-sprachmodus-orbi.md`. Die Entscheidungen hat Claude am 24.11.
nach Best Practice getroffen (Sebastians Auftrag); sie stehen dort.

## Anlass
Der Tisch-Fall: Musik läuft laut, Sebastian redet mit Orbi. Annahme 5 und F5 sagen: Hört oder spricht
Orbi, wird Sonos automatisch leiser, bis wieder Ruhe ist.

## Verhalten
- Verbindet sich der Orbi-Sprachkanal (WebSocket `/api/voice/stream/{id}`), wird die Musik sofort
  geduckt. Im Modus „Pause“ wird sie pausiert.
- Sie bleibt das **ganze Gespräch** über leise. Im Vollduplex hört Orbi ständig zu. Würde je Zustand
  geduckt, ginge die Musik zwischen den Sätzen auf und ab.
- Nach dem Auflegen oder einem Verbindungsabbruch kommt sie mit dem Nachlauf zurück (Standard 2 s):
  - Ist Music Drop an, erledigt das `tick()`.
  - Ist Music Drop aus, erledigt das ein Zeitgeber.

  Verbindet sich Orbi kurz neu (das Handy versucht es bis zu 3-mal), bleibt die Musik leise.
- Das Ducken hängt an der **Verbindung**, nicht an der Sitzung. Eine abgebrochene Verbindung beendet
  die Sitzung nicht, die Musik bliebe sonst bis zum Aufräumen (30 min) leise.
- Ohne eingerichtete Boxen passiert nichts. Abschaltbar ist es über `orbi_ducken` (Standard an) per
  `POST /api/sonos/drop`. Einen Schalter in der Oberfläche gibt es noch nicht.

## Änderung
- Neu `backend/app/services/orbi_sonos.py`, `halten(quelle, aktiv)`:
  - Ein Hintergrund-Thread arbeitet die Aufträge aus einer Warteschlange in Reihenfolge ab. Netzaufrufe
    bremsen Orbi nie, und ein schnelles Trennen kann nicht vor dem Halten ankommen.
  - Fehler (Box weg, kein WLAN im Auto) werden nur protokolliert.
- `backend/app/services/sonos_drop.py`, `DropEngine`:
  - `extern_halten(quelle, aktiv)` mit Halter-Menge, Zeitgeber (`zeitgeber`, für Tests austauschbar)
    und Sperre.
  - `tick()` stellt nicht zurück, solange Orbi hält; das gilt auch bei Sensor-Ausfall.
  - `schalten(an=False)` stellt nicht zurück, solange Orbi hält.
  - Neue Einstellung `orbi_ducken` (gespeichert); der Stand zeigt `orbi_ducken` und `orbi_haelt`.
- `backend/app/router/voice_stream.py`: `orbi_sonos.halten(..., True)` nach dem Verbindungsaufbau,
  `(..., False)` im `finally`.
- `backend/app/router/sonos.py`: `/drop` nimmt `orbi_ducken` (boolean) an.
- `backend/tests/conftest.py`: neue autouse-Fixture `_sonos_nie_echt`. Sie legt `SONOS_DROP_PFAD` und
  `SONOS_RECOVERY_PFAD` in tmp-Ordner und setzt `ORBI_SONOS_KOPPLUNG_AUS=1`. Vorher lasen Tests
  `~/sonos_drop.json` mit echten Box-Adressen.

## Tests (nur Attrappen, kein Netz)
Neu `backend/tests/test_orbi_duckt_sonos.py`:
- Halten duckt sofort; ohne Boxen oder mit `orbi_ducken=False` passiert nichts (Einstellung gespeichert).
- Bei laufendem Drop stellt `tick` nicht zurück, solange Orbi hält.
- Freigeben wirkt mit Nachlauf, bei Drop aus über den Zeitgeber.
- Ein Neuverbinden vor Ablauf hält die Musik leise.
- Bei zwei Haltern gibt erst der letzte frei; ein unbekannter Halter ist harmlos.
- Die Kopplung ist in Tests aus, arbeitet sonst der Reihe nach und übersteht Fehler.
- Der WebSocket hält beim Verbinden und gibt beim Trennen frei.
- Tests fassen die echten Sonos-Dateien nicht an.
- Wettlauf-Tests (je ein zweiter Thread genau im kritischen Moment):
  - Orbi verbindet neu, während `tick` zurückstellen will → die Musik bleibt leise.
  - Music Drop und Orbi ducken gleichzeitig → nur ein Ducken, danach Rückkehr auf das Original (40, nicht 15).
  - `pegel()` wartet nie auf die Sperre: Ist sie belegt, wird der Block übersprungen, der nächste duckt.

## Nachbesserung nach dem Hermes-Einwand
- Hermes (EINWAND):
  - `tick()` las die Halter ohne Sperre.
  - Verband Orbi genau zwischen Prüfung und `_zurueck()` neu, duckte `extern_halten` nicht, weil die Musik
    schon geduckt war.
  - `tick` stellte trotzdem zurück, und die Musik blieb das ganze Gespräch laut.
- Dieselbe Ursache an einer zweiten Stelle, beim Bau gefunden:
  - `pegel()` duckte ebenfalls ohne Sperre.
  - Ducken Music Drop und Orbi gleichzeitig, merkt sich der zweite Schnappschuss die schon geduckte
    Lautstärke als Original.
- Reparatur:
  - `tick()`, `schalten(False)` und das Ducken in `pegel()` prüfen und handeln unter `_extern_lock`, so wie
    schon `extern_halten`.
  - Die Sperre ist ein RLock und die einzige der Engine, eine Verklemmung ist also nicht möglich.
  - `pegel()` greift **nicht blockierend** zu (`acquire(blocking=False)`). Der `/pegel`-Endpunkt ist `async`.
    Würde er warten, während die Wache eine Rampe zurückstellt (bis 5 s), stünde die ganze Event-Schleife
    still, auch Orbis Sprachkanal. Ist die Sperre belegt, wird nur dieser Block übersprungen. Der nächste
    laute Block (~0,1 s später) duckt.
  - `schalten(False)` (`/drop`, ebenfalls `async`) kann jetzt höchstens ein laufendes Ducken abwarten.
    Netzaufrufe im Endpunkt gab es dort schon vorher (vorbestehend); es ist ein seltener Handgriff.
- Bewusst unverändert: `sofort_stopp` ist ein ausdrücklicher Handgriff und stellt weiterhin sofort zurück.

## Prüflauf
- Volltest (`pytest tests/ -n 4`, einschließlich aller JS-Tests über `test_frontend_node.py`):
  **6923 grün, 4 übersprungen, 0 rot** (vor der Nachbesserung).
- Volltest nach der Nachbesserung: **6924 grün, 4 übersprungen, 2 rot**, beide in `test_schnellstart.py`
  (Zeittests der Termux-Skripte, von S3 nicht berührt). Sie sind lastabhängig: Einzeln liefen sie dreimal
  mit wechselnden Fehlern (9,9 s / 9,0 s / Zeitüberschreitung), und auch auf `main` ohne S3 (Arbeitsbaum S2a)
  sind sie rot („zu langsam: 4,34 s“). Den Rechner lastete gleichzeitig die pCloud-/rclone-Synchronisation aus;
  der Lauf dauerte 49 statt 13 Minuten. Vorbestehend, kein S3-Fehler.
- Gegenproben:
  - Ohne den Umbau in `backend/app` schlagen 9 der 12 ersten Tests fehl.
  - Die beiden Wettlauf-Tests waren vor der Reparatur rot: „Orbi hält, die Musik muss leise sein“ und
    `[15, 15] == [15]`.
  - Der Nicht-Warten-Test war vor der Änderung rot: „pegel() hat 5.03 s gewartet“.
- Nicht geprüft: echte Boxen. Die Tests arbeiten nur mit Attrappen; der Praxistest am Tisch steht aus.
