# Changelog: Mi-Fitness-Automatik beim App-Start (12.11.2026, morgens)

**Auftrag (Sebastian, wörtlich):** „dass das mal passiert, mal [Mi Fitness]
einmal startet, einmal ganz kurz in den Vordergrund holen, aktualisieren,
wieder rausgehen und in die App gehen."

**Hintergrund:** Die Uhr synchronisiert nur, während die Mi-Fitness-App offen
ist; ohne diesen Sync fehlt Health Connect die Schlafnacht, und der erste
Eintrag des Tages läuft ins Leere. Bisher musste Sebastian Mi Fitness von Hand
öffnen.

## Was neu ist (App-Version 0.6-mifitness-start)

- **Beim App-Start** öffnet die Agent-App einmal kurz Mi Fitness
  (`com.xiaomi.wearable`) — höchstens alle 30 Minuten, damit es nicht nervt.
- **Beim Zurückkehren** (innerhalb von 15 Minuten nach dem Öffnen) holt die
  App automatisch **frisch den Schlaf** aus Health Connect und überträgt ihn.
- Ohne installierte Mi-Fitness-App überspringt sie es still (Log).
- Komplett „im Hintergrund" verbietet Android (Apps dürfen andere Apps nicht
  heimlich starten) — der kurze Vordergrund-Wechsel ist der saubere Weg.

## Belege

- Neue reine Logik `MiFitnessAutomatik.kt` + `MiFitnessAutomatikTest.kt`
  (7 Tests: Mindestabstand, verstellte Uhr, Rückkehr-Fenster).
- `./gradlew :app:testDebugUnitTest :app:assembleDebug` → **BUILD SUCCESSFUL**
  (7m 2s, alle Unit-Tests grün). APK wie üblich auf pCloud
  (`/Agent/uebergabe/app-debug.apk`), Installation durch Sebastian.

## Offen

- Reale Abnahme am Handy: Beim nächsten App-Start muss Mi Fitness kurz
  aufgehen und danach der Schlaf frisch ankommen.
