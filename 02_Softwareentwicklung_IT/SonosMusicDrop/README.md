# SonosMusicDrop

Früherer Name: „Sonos Focus Ducker" — seit 11.11.2026 überall umbenannt
(Fenster, Tray, Log, Desktop-Starter).

Windows-Tool, das die Sonos-Lautstärke automatisch absenkt („duckt“), sobald
etwas anderes um Aufmerksamkeit konkurriert – und danach wieder sanft hochfährt.

**Auslöser (Trigger):**

- **Trigger-Apps:** Prozesse, deren Ton duckt. Im Dashboard frei erweiterbar
  (jede App mit Audio-Session erscheint dort als Häkchen-Zeile). Typische
  Einträge: `chrome.exe`, `msedge.exe` (Browser), `powershell.exe`
  (Screenshot-Vorleser), `pythonw.exe` (readFREE, OrbitDesk/Orbi),
  `claude.exe`, `chatgpt.exe`, `gemini.exe`, `hermes.exe` (KI-Apps mit Sprache).
- **Mikrofon (mit Voice-Erkennung & Rauschunterdrückung):** Sobald eine beliebige
  App aufnimmt („Gate“) **und** echte Stimme im Sprachband (~130–3500 Hz) über
  der Schwelle erkannt wird, wird geduckt – Mikrofon-Stöße/Tastaturklicks
  (Crest-Faktor) und Tiefton-Rumpeln werden ausgefiltert, und eine Hysterese
  verhindert Ruckeln bei leiseren Silben. Bei reinen Diktier-Apps wie
  `typeFREE.exe` duckt die Musik sofort beim Aufnahmestart ohne Schwellwert-Verzögerung.
  Es wird nichts aufgezeichnet oder gespeichert.

**Modus:** Ducking (Ziel-Lautstärke, Standard 15 %) oder Auto-Pause (Wiedergabe
pausieren). Dazu Sofort-Stopp, Absturzsicherung (Original-Lautstärken werden
auch nach einem Absturz wiederhergestellt) und System-Tray.

## Starten

Am einfachsten: **Doppelklick auf „SonosMusicDrop" auf dem Desktop** — startet
lautlos, das Fenster erscheint; Schließen legt die App in den Tray.

Aus dem Projektordner:

    .venv\Scripts\python.exe -m src.main              # Dashboard + Tray
    .venv\Scripts\pythonw.exe -m src.main --minimized # direkt in den Tray
    .venv\Scripts\python.exe -m src.main --headless   # ohne GUI (Strg+C beendet)

Log: `sonosmusicdrop.log` im Projektordner.

Einmalige Einrichtung (falls nötig):

    py -3.12 -m venv .venv
    .venv\Scripts\python.exe -m pip install -r requirements.txt

Hinweis: Den Projektpfad kurz halten (Windows-Grenze von 260 Zeichen –
ein tieferer Pfad verhindert z. B., dass customtkinter lädt).

## Konfiguration

Alles im Dashboard regelbar; gespeichert in `config.json` (Projektordner):
Trigger-Apps, Peak-Schwelle, Hold-Time, Ducking-Ziele, Modus, Sonos-Gruppen,
`mic_enabled` / `mic_threshold` (Mikrofon), Stream-Port/-Bitrate.

Der **PC → Sonos Live-Stream** liegt zusammengeklappt am unteren Rand der
Einstellungen („▸ PC → Sonos Live-Stream (optional)") — bewusst nicht auf der
Hauptfläche.

**Mikrofon-Schwelle kalibrieren:** `tools\test_mic.py` zeigt live Gate +
Pegel. Normal hineinsprechen – der angezeigte Peak gehört über
`mic_threshold` (Slider „Mikrofon-Schwelle“), damit ausgelöst wird.

## Stereopaare (Links/Rechts)

Je Stereopaar (auch wenn mehrere Paare zu einer Gruppe zusammengefasst sind)
zeigt die Gruppenliste beide Seiten an (z. B. „Links: ohne
Mikrofon · Rechts: mit Mikrofon“ – bei den Roams das Unterscheidungsmerkmal,
sonst die IP-Endung). Darunter:

- **Lautstärke-Slider:** zeigt die **echte** Lautstärke des Paars und stellt sie
  ein (setzt den Master beider Seiten) – so lassen sich mehrere Paare einer
  Gruppe gegeneinander ausbalancieren; die Balance verschiebt danach relativ dazu.
- **Balance-Slider:** verschiebt die Kanal-Lautstärken Links (LF) / Rechts (RF)
  gegeneinander; die Anzeige daneben zeigt beide Werte.
- **„Nur links/rechts hören“:** schaltet die ANDERE Seite für 3 s stumm und
  stellt sie danach exakt wieder her – damit findest du heraus, welche Box
  physisch links bzw. rechts steht.

## Prüfen

    .venv\Scripts\python.exe -m pytest tests -q     # Offline-Tests (kein Gerät nötig)
    .venv\Scripts\python.exe tools\test_mic.py      # Mikrofon-Trigger live
    .venv\Scripts\python.exe -m src.audio_monitor   # Audio-Peaks live

Live-Tests gegen die echten Sonos-Boxen (`tools\test_engine.py` dämpft kurz
10 → 5 → 10) und der PC→Sonos-Stream verändern Zustand an den Geräten –
bewusst nur auf Zuruf.

## Projektstruktur

    src/        Programm (config, engine, audio_monitor, mic_monitor,
                sonos_controller, gui, stream_server, local_ducker,
                audio_sessions, recovery)
    tools/      Testwerkzeuge (stummer Testton, Engine-E2E, Mikrofon, GUI-Erkennung)
    tests/      Offline-Tests (pytest)
    config.json Einstellungen (wird beim ersten Start mit Defaults angelegt)

## Stand & offene Punkte

- Gate: `.venv\Scripts\python.exe -m pytest tests -q` → **47 grün, Exit 0** (20.11.2026).
- Live belegt: Ducking und Restore inkl. Erhalt ungleicher Paar-Lautstärken
  (Spreizung 12/10 bleibt nach Duck + Restore erhalten), Setzen pro Paar,
  Mikrofon-Gate, lokales Spotify-Ducking, Absturz-Wiederherstellung, Tray/Dashboard.
- Noch nicht am Gerät geprüft: Auto-Pause mit laufender Musik; Stream-Start bei
  schlafender Box (Pfad robuster gebaut); Mikrofon-Trigger im Alltag (Schwelle
  justieren mit `tools\test_mic.py`).
- Letzte Arbeitsrunden im Detail: siehe `UEBERGABE.md` im Projektordner.
- GUI (11.11.2026): Fenster öffnet groß, aber komplett innerhalb des Arbeitsbereichs
  (Breite 1040) — beide Stereopaare ohne Scrollen sichtbar. Links EINE Sektion:
  Sonos-Gruppen obenauf, direkt darunter (durch dünne Linie getrennt) Modus,
  Ducking-Ziel Sonos, Hold-Time + Stream-Panel. Rechts eine
  durchgehende Spalte bis nach unten: Mikrofon (Haken + Pegel), darunter
  Peak-Schwelle, Mikrofon-Schwelle und Nachlauf Mikrofon (1–10 s: so lange bleibt
  die Musik nach dem letzten Wort leise – verhindert Pumpen in Sprechpausen; wirkt
  zusätzlich zur Hold-Time), darunter die Trigger-Apps. Lokale Spotify-Einstellungen
  liegen im aufgeklappten PC→Sonos-Stream-Panel (nur dort nötig).
- Trigger-Liste (11.11.2026): Programme per Eingabefeld „+ Hinzufügen" aufnehmen
  (z. B. comet.exe) und per „×" je Zeile wieder entfernen. „L blinken"/„R blinken"
  je Stereopaar lässt die Status-LED genau dieser Box dreimal blinken — damit lassen
  sich die beiden baugleichen Boxen eines Paars auseinanderhalten.
- Live-Stream (11.11.2026): Beim PC→Sonos-Stream wird der PC lokal stummgeschaltet —
  der Loopback nimmt weiter auf (gemessen), es gibt also keinen Doppelklang mehr.
  Beim Stoppen kehrt der vorherige Lautsprecher-Zustand zurück; nach einem Absturz
  räumt der nächste Start automatisch auf.
- Erkennung (11.11.2026): Fällt die Multicast-Erkennung nach langer Laufzeit aus
  (Sonos-Boxen begrenzen M-SEARCH-Anfragen), probiert die App automatisch die zuletzt
  bekannten Box-IPs direkt per TCP und scannt danach das Netz mit längerem Zeitfenster –
  sie findet die Boxen so selbst wieder, ganz ohne Neustart.
- Box-Details (11.11.2026): Modellname und Akkustand je Box in der Paar-Zeile
  (z. B. „Sonos Roam SL" vs „Sonos Roam" — die beiden Kleinen unterscheiden sich;
  „Akku 84 %", Blitz bei Ladung); Balance mit größerem Regler, wirkt live beim
  Ziehen, Knopf „Mitte" für L = R.
- Voice-Erkennung, Gesamtlautstärke & Player-Steuerung (20.11.2026):
  - **Voice-Erkennung (`analyze_voice_block`):** Sprachband-Filter (~130–3500 Hz),
    Klick-/Stoß-Unterdrückung (Crest-Faktor & Nulldurchgangsrate), Hysterese (60 %
    Halteschwelle im Satz), kein Weglaufen des adaptiven Grundpegels bei lauter
    Musik + offenem Zoom-Mikrofon sowie Sofort-Ducking für `typeFREE`.
  - **Gesamtlautstärke & Song-Steuerung:** Regler „Gesamtlautstärke" oben in der
    Sonos-Sektion steuert alle verbundenen Boxen gemeinsam; darunter Live-Anzeige
    des aktuellen Songs (`♫ Interpret – Titel`) inklusive kleinem **Spotify-/Sonos-Albumcover**
    (44×44 px, asynchron geladen) sowie den Player-Buttons `⏮`, `▶ Start` / `⏸ Pause`,
    `⏹` (Stop) und `⏭ Skip`.
  - **Taskleisten-Hover-Buttons:** Beim Überfahren des Taskleisten-Icons erscheinen
    unter der Fenstervorschau `⏮` · `⏯` · `⏹` · `⏭` (`src/win_media_controls.py`,
    `ITaskbarList3`); das Tray-Menü hat zusätzlich „Start / Pause" und „Nächster Song".
  - **Funktionstaste `Pause` (systemweit, `RegisterHotKey`):** steuert **nur Sonos**,
    die Leertaste bleibt für YouTube. Spielt Sonos → pausieren (auch wenn ein Video
    läuft; eine Auto-Pause wird dabei dauerhaft); spielt nichts und ein Trigger-Programm
    (Browser/YouTube) ist hörbar → Sonos bleibt aus; sonst → Sonos startet.
    Ist die Taste schon von einer anderen App belegt, steht das im Log.
  - Neustart der laufenden App: `powershell -File tools\restart_app.ps1`.
