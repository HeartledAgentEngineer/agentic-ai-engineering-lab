# Übergabe an Claude — SonosMusicDrop (früher „Sonos Focus Ducker")

Stand: 10.11.2026, ~15:45 · von Hermes (Sebastians PC-Sitzung).
Projektordner: `02_Softwareentwicklung_IT/SonosMusicDrop` · App läuft (Neustart 15:31).
Änderungen liegen **uncommitted** im Arbeitsbaum (der ganze Projektordner ist im
Workspace-Repo noch untracked — nichts committen ohne Absprache mit Sebastian).

## Was heute geändert wurde

1. **Ducking scharf gestellt:** `config.json` → `duck_volume_percent` = **0** (beim Sprechen
   komplett stumm, danach sanfte Rampe zurück auf den gemerkten Wert). GUI-Slider
   „Ducking-Ziel Sonos" geht jetzt 0–50 (vorher ab 5). Live belegt im Log:
   `Ducking … : 15 -> 0` / `Restore … -> 15`, mehrfach am 10.11. (z. B. 13:20).
2. **GUI aufgeräumt (Sebastians Wünsche):** Fenster 980 breit, linke Spalte (Boxen) breiter
   als rechts (3:2). Der „PC → Sonos Live-Stream" liegt jetzt **eingeklappt unten in den
   Einstellungen** („▸ PC → Sonos Live-Stream (optional)", `stream_toggle`/`_toggle_stream_panel`).
3. **Neu: „Lautstärke"-Regler pro Stereopaar (ersetzt „Pegel").** Sebastian will die **echte**
   Lautstärke sehen und die Paare gegeneinander ausbalancieren — die alten 100 % waren die
   Kanal-Gains (LF/RF) und für ihn irreführend. Jetzt:
   - Anzeige = **Master-Wert** (z. B. 9 %), bei ungleichen Seiten „L x · R y".
   - Setzen = beide Seiten des Paars auf denselben Master: `set_pair_volume(uid, pair_key, v)`
     → `_do_pair_vol` (Kanal „Master", tolerant wenn eine Seite streikt).
   - Poller füllt `PairMember.master` (ein Abruf über das erste erreichbare Mitglied).
   - Balance (Kanäle LF/RF) bleibt unverändert darunter; Slider-Flag `vol_drag`.
4. README nachgezogen (Stereopaare + Stream-Ort).

## Belege

- Gate: `.venv\Scripts\python.exe -m pytest tests -q` → **21 passed**; `import src.gui` ok.
- Sichtprüfung: Fenster-Screenshot + Bildauswertung (neue Struktur da, Stream eingeklappt).
- App läuft: `pythonw -m src.main`, Log `sonosmusicdrop.log`: „Engine gestartet", „Sonos: n Gruppe(n) gefunden".

## Offen — bitte von hier übernehmen

1. **Live-Beweis fürs Setzen pro Paar fehlt** (bewusst nicht gemacht: Sebastian baute gerade
   die Boxen in der Sonos-App um, Topologie wechselte minütlich). Sobald beide Paare
   (Moves + Roams) wieder online sind: Werte setzen (z. B. Moves 20 / Roams 15), zurücklesen,
   Ergebnis belegen. Fertige Helfer (Hermes-Skill `sonos-focus-ducker-pflege`, Pfad
   `%LOCALAPPDATA%\hermes\skills\sonos-focus-ducker-pflege\scripts\`):
   `paar_sonde.py` (nur lesen) · `paar_vol_test.py` (setzt, prüft, stellt zurück) ·
   `gui_screenshot.ps1` (Fenster nach vorn + PNG).
2. **Offene Frage Ducking vs. Paar-Unterschiede:** Ob `SetGroupVolume` (Duck/Restore) ungleiche
   Paar-Lautstärken erhält, ist nicht empirisch geprüft. Falls nach jedem Sprech-Zyklus beide
   Paare gleich laut sind: Masters beim Duck sichern, nach dem Restore wieder setzen.
3. **Discovery-Hinweis:** Multicast-Discovery fällt derzeit oft aus — der Netz-Scan-Fallback im
   Controller fängt das (Log „Multicast-Discovery ohne Ergebnis – scanne Netz …" ist normal, + ~7 s).
4. **Vorsicht:** Bei laufender Umkonfiguration in der Sonos-App keine Live-Schreibzugriffe
   auf die Boxen. Bei pausierter Musik sind Setz-Tests unhörbar — trotzdem vorher Sebastian fragen.

Sebastian kann dir diese Datei direkt nennen („lies die Übergabe im SonosMusicDrop-Ordner").

---

## Nachtrag Claude Code, 10.11.2026 (Session local_af5d9c91) – weiterhin uncommitted

1. **Mikrofon-Trigger** (`src/mic_monitor.py`, Plan `.hermes/plans/sonos-mic-trigger-pumpen.md`):
   Gate (86–608 ms gemessen) läuft jetzt im eigenen Thread → `poll()` ≤ 0,8 ms; Gate-Entprellung
   1,5 s + Stream-Nachlauf 5 s statt sofort zu; Attack 3 Blöcke, Mikro-Nachlauf 1,5 s,
   adaptive Schwelle gegen Lautsprecher-Übersprechen (Faktor 2,5). Messhelfer:
   `tools/check_mic_poll_timing.py`. **Am echten Raum (Musik laut + sprechen) noch nicht geprüft.**
2. **„offline“-Anzeige** (`src/sonos_controller.py`): OFFLINE erst nach 3 Fehlschlägen am Stück,
   davor `NO_RESPONSE` („antwortet nicht (schläft?)“); Fehler bei Paar-Details machen die Gruppe
   nicht mehr offline; nach 3 Fehlschlägen automatischer Topologie-Refresh (≤ alle 30 s,
   `request_rediscover` = `Engine.refresh_sonos_async`).
3. **Getrennt gemeldete Paar-Partner:** Sonos meldete den linken Move (.130) als eigene unsichtbare
   Gruppe. Discovery holt solche Boxen über die Kanal-Map zurück ins Paar (`PairMember.separate`,
   `_GroupRuntime.partners`, `_member_device` findet sie). Live belegt (nur lesend): Moves-Paar
   L .130 + R .32 vollständig erkannt.
4. Gate: `.venv\Scripts\python.exe -m pytest tests -q` → **26 passed** (neu: `tests/test_sonos_status.py`,
   erweitert: `tests/test_mic_monitor.py`). Diagnose: `tools/check_status.py`, `tools/check_topology.py`.

**Live-Befund zuletzt:** Eine gemeinsame Gruppe (Coordinator Roam .105) mit Moves-Paar + Roam .105.
Der rechte Roam (.129) steht in der Kanal-Map, wird von Sonos aber in **keiner** Gruppe gemeldet
(schläft/aus/nicht im WLAN) – das Roams-Paar ist dadurch unvollständig.

**Live-Test 10.11. (mit Sebastians OK, Musik pausiert, `tools/live_pair_test.py`):**
- Setzen pro Paar/Box: Moves-Paar 12 / Roam .105 10 → exakt zurückgelesen ✔ (Offen-Punkt 1 erledigt).
- Echter Duck (Ziel 0) + Restore: Spreizung **geht verloren** (12/10 → 11/11) ✘ (Offen-Punkt 2 beantwortet).
- Ausgangswerte (9 / 8, Gruppe 8) exakt wiederhergestellt ✔.
- Zusätzlich gefunden: Worker verwirft ältere Befehle derselben Gruppe → zwei `set_pair_volume`
  kurz hintereinander = erster geht verloren.

**Behoben 10.11. abends (Sebastians „Ja, beheben“):**
- Worker: nur Zustandsbefehle (duck/restore/restore_instant/pause/resume) ersetzen sich
  (`STATE_COMMANDS`, `_collapse_commands`); Paar-Lautstärke, Balance, Seiten-Probe laufen immer,
  in Reihenfolge. Restore-Rampe bricht nur noch bei neuem Zustandsbefehl ab (`_state_cmd_pending`).
- Spreizung: Poller liest vorab den Master jeder Box (`snapshot_masters`, inkl. Partner); Duck
  bleibt ein SetGroupVolume; Restore rampt jede Box auf ihren eigenen Wert (`_restore_boxes`,
  parallel). Rückfall Gruppen-Rampe, wenn eine Box nicht lesbar war. Recovery speichert `boxes`.
- Gate: **32 passed** (neu `tests/test_sonos_restore.py`).
- Live-Test wiederholt (beide Paare jetzt vollständig, Roam .129 wieder da): 12/10 → Duck 0/0 →
  Restore **12/10 ✔ Spreizung erhalten**, Ausgang 9/8 exakt zurück ✔.
- **Laufende App ist noch alter Code → Neustart nötig.**

**Stream-Fehler 18:06 (Screenshot Sebastian):** `play_uri` an Coordinator .32 (Moves R) →
Connect-Timeout an `/ZoneGroupTopology/Control` (soco prüft vor play_uri die Topologie), danach
auch der Stopp (2 × 3 s). Letzte Aktivität vorher 16:47 → wahrscheinlich Akku-Schlaf der Moves.
Um 20:41 antwortet .32 einwandfrei. Kein Fehler im Stream-Pfad belegt.
**Robuster gemacht (Sebastians OK):** `Engine.start_stream` erkennt „Box nimmt nichts an“
(`_unreachable`: requests ConnectionError/Timeout), liest die Topologie einmal blockierend neu
(`_rediscover_blocking`), findet die Gruppe über ihre Box-UIDs wieder (`_find_group`, auch bei
neuem Coordinator) und versucht es erneut. Sonst verständliche `StreamError`-Meldung („schläft die
Box (Akku)? …“); an eine nicht erreichbare Box geht kein Stopp mehr (sparte 3 s). Andere Fehler
unverändert. Tests `tests/test_stream_start.py`; Gate **36 passed, Exit 0**.
Am echten Gerät mit schlafender Box **nicht** geprüft.

**Weiter offen:** Optional: fehlenden Paar-Partner in der GUI als
„Partner fehlt“ anzeigen.
