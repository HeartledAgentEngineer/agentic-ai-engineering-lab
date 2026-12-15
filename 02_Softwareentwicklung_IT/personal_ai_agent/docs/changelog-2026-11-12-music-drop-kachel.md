# Changelog: Schnelleinstellungskachel „Music Drop" (12.11.2026)

**Wunsch Sebastian:** Music Drop beim Runterziehen der Android-Schnelleinstellungen
per Kachel ein-/ausschalten („muss ich mir so ein Symbol dafür ausdenken" →
erster Entwurf: Musik-Note mit Abwärtspfeil).

## Was neu ist

- `MusicDropTileService.kt` — die Kachel schaltet `POST /api/sonos/drop`
  (an/aus); beim Einschalten kommt die App nach vorn (dort läuft die
  Pegelmessung der Seite). Beim Aufziehen der Schnelleinstellungen wird der
  echte Zustand aus `GET /api/sonos/stand` geholt; Fehler lassen den Zustand
  unverändert (es wird nichts geraten).
- `MusicDropRegel.kt` (+ `MusicDropRegelTest`) — reine Regeln ohne Android:
  Stand-Antwort tolerant lesen, Tipp schaltet um; ohne bekannten Zustand gilt
  „einschalten versuchen".
- `ic_music_drop.xml` — Kachel-Symbol (Musik-Note + Drop-Pfeil), erster Entwurf.
- `AndroidManifest.xml` — TileService mit `BIND_QUICK_SETTINGS_TILE` +
  `QS_TILE`-Action; `build.gradle.kts` → **versionCode 5 / „0.5-musicdrop"**;
  `android/.gitignore` um `.kotlin/` ergänzt; README um den Kachel-Abschnitt.

## Belege

- `./gradlew :app:testDebugUnitTest :app:assembleDebug` mit JDK 17
  (`~/.gradle/jdks/eclipse_adoptium-17-amd64-windows.2`): **BUILD SUCCESSFUL**
  (2m33s); APK `app/build/outputs/apk/debug/app-debug.apk`, 16.004.607 Bytes.
- Alle Android-Unit-Tests grün: **87 Tests, 0 Fehler** (darunter
  `MusicDropRegelTest` mit 3).
- Erster Lauf rot: zwei fehlende `verbindung.`-Präfixe im HTTP-Block —
  behoben, zweiter Lauf grün.

## Offen (ehrlich)

- **Installation aufs Handy nur nach Sebastians OK** (Update der eigenen App;
  gleiche Signatur vorausgesetzt). Danach: Kachel in den Schnelleinstellungen
  hinzufügen, tippen, Modus an/aus.
- Live-Test an den Sonos-Boxen nur mit Sebastians Wissen (Hausregel); die
  Box-Adressen kommen beim Einrichten in die `sonos_drop.json` auf dem Gerät.
- Ohne die Sonos-Frontend-Seite (Schritt SONOS-S2) startet die Kachel den
  Modus und holt die App nach vorn — die Pegelmessung dort folgt mit S2.
