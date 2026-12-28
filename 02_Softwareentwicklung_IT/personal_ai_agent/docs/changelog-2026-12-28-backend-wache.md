# Backend-Wache: Das Backend kommt von selbst zurück (28.12.2026, Issue #17)

## Ursache

Am Gerät gemessen mit `dumpsys activity exit-info com.termux`: 7 von 16 Beendigungen lagen 2 bis 5 Sekunden
nach einer vollen Stunde, Grund `KILL UID`, Beschreibung `SmartBackground` oder `Foreground kill`. Dahinter
steckt Motorolas Akku-App `com.motorola.batterycare`. Akku-Ausnahme, Wakelock und Vordergrunddienst waren
gesetzt und halfen nicht. Speichermangel war nur einmal der Grund.

## Änderung

- **`BackendWache` in der Android-App:** Ein WorkManager-Lauf sieht eine Minute nach jeder vollen Stunde nach.
  Erst nach drei Fehlversuchen (je bis 3 s, 5 s Pause) gilt das Backend als beendet. Dann startet die App es über
  den stillen Termux-Weg. Termux geht dabei nie sichtbar auf.
- **Schalter im Checks-Fenster** (`frontend/backend_wache.js`, nur in der App sichtbar): an oder aus, dazu Anzahl
  und Zeitpunkt der Anstöße. Voreinstellung: an.
- App-Version 0.10-wache (10).

## Grenzen

- Das Beenden selbst verhindert die App nicht. Eine Aufgabe, die gerade läuft, bricht zur vollen Stunde ab.
- Android darf den Lauf im Ruhezustand verschieben, dann kommt das Backend später zurück.
- Braucht das Termux von F-Droid oder GitHub. Das Termux aus dem Play Store hat keinen stillen Startweg.
- „Angestoßen“ heißt: Der Startauftrag ging an Termux. Ob das Backend danach lief, zeigt der nächste Lauf.

**Bibliotheks-Check:** WorkManager ist schon eingebunden. Keine neue Abhängigkeit.
