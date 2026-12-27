# Changelog 2026-12-27 — Android-Tests ohne Nutzerdaten in GitHub Actions (Issue #560)

## Anlass
Der Projektworkflow `.github/workflows/personal-ai-agent.yml` führte bisher nur die Python-/Node-Suite aus; Änderungen unter `android/` wurden in GitHub Actions nicht über Gradle geprüft.

## Änderungen
- **`.github/workflows/personal-ai-agent.yml`:**
  - `changes` gibt zusätzlich `android_relevant` aus (`true` bei Änderungen unter `02_Softwareentwicklung_IT/personal_ai_agent/android/`, an der Workflow-Datei selbst sowie bei Push auf `main`, Handstart und Nachtlauf).
  - Neuer Job `android_test` (`runs-on: ubuntu-latest`, Temurin JDK 17, `gradle/actions/setup-gradle@v4`):
    - Fail-closed-Schutz gegen private Dateien (`local.properties`, `*.keystore`, `*.jks`).
    - Führt `./gradlew testDebugUnitTest assembleDebug --no-daemon --stacktrace` rein synthetisch ohne Nutzerdaten aus.
    - Schreibt ausgeführte vs. übersprungene Testzahlen aus den JUnit-XML-Dateien ins Job-Summary und lädt ausschließlich die XML-Testberichte als Artefakt hoch (keine APK, keine automatische Installation auf dem Produktivgerät).
  - Sammel-Check `Personal AI Agent ok` hängt nun an `[changes, test, android_test]`, macht ausgeführte vs. ausgelassene Prüfungen im Job-Summary sichtbar und bricht bei jedem Fehler in `android_test` rot ab.
- **`backend/tests/test_ci_android_workflow.py`:**
  - Prüft Workflow-Struktur, Sicherheitsgrenzen (kein `self-hosted`, kein `adb install`) sowie die Gate-Logik für grüne Läufe, Fehlerpfade und unbetroffene PRs.

## Bewusst getrennt lokal auf dem Testgerät (nicht in GitHub Actions)
Folgende Prüfungen erfordern echte Hardware, Android-Systemdienste oder das lokale Netz und verbleiben getrennt lokal mit Testprofil:
- Mikrofon-, Audio- und Kommunikationsmodus-Tests (Echokompensation, Barge-in, Bluetooth/Android Auto)
- Physische Benachrichtigungs-Vibration, Hintergrundbetrieb / Doze / WorkManager-Laufzeit
- Health-Connect-Schlaflesung auf dem Gerät
- Echte WLAN-/Tailscale-Verbindung zum PC und zum Produktiv-Backend
- Keine automatische APK-Installation auf dem Produktivgerät
