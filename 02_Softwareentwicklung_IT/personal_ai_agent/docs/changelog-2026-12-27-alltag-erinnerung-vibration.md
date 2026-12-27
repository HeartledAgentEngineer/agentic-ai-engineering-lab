# 2026-12-27: Alltag-Erinnerung sichtbar und mit Vibration (Issue #42)

## Problem
Die Android-App hatte `POST_NOTIFICATIONS`, aber kein `VIBRATE` im Manifest. `AlltagErinnerung` richtete den Kanal `alltag_erinnerung` mit `IMPORTANCE_LOW` und die Meldung mit `PRIORITY_LOW` ein — dadurch blieb die Erinnerung still und ohne Vibration.

## Änderung
- `android/app/src/main/AndroidManifest.xml`: `<uses-permission android:name="android.permission.VIBRATE" />` ergänzt.
- `android/app/src/main/java/de/sebastian/heyagent/AlltagErinnerung.kt`:
  - Neue reine Konfigurations- und Regelstruktur `AlltagErinnerungKanal` (`KANAL_ID = "alltag_erinnerung_v2"`, `IMPORTANCE_DEFAULT`, `PRIORITY_DEFAULT`, `VIBRATION_AKTIV = true`, `VIBRATION_MUSTER = [0, 250, 150, 250]`).
  - Neue Kanal-ID `alltag_erinnerung_v2`, weil Android die Wichtigkeit eines bereits angelegten Kanals nachträglich nicht anhebt; der alte `IMPORTANCE_LOW`-Kanal `alltag_erinnerung` wird anschließend entfernt.
  - Schutz gegen Umgehung expliziter Abschaltungen: `istExplizitAbgeschaltet()` prüft vor dem Anlegen, ob der bestehende oder neue Kanal vom Nutzer auf `IMPORTANCE_NONE` gestellt wurde, und unterdrückt die Meldung in diesem Fall.
  - `NotificationCompat.Builder` nutzt `PRIORITY_DEFAULT`, `DEFAULT_VIBRATE` und `setVibrate(VIBRATION_MUSTER)`; `setOnlyAlertOnce(true)`, `VISIBILITY_PRIVATE`, Sperrbildschirm-Kurzfassung, Schlafregeln und Stundenberechnung bleiben unverändert.
- `android/app/src/test/java/de/sebastian/heyagent/AlltagErinnerungRegelTest.kt`: neue JVM-Tests für Kanal-Konfiguration, Vibrationsmuster, `IMPORTANCE_NONE`-Schutz und Manifest-Prüfung.

## Grenze der Prüfung
Geprüft sind Android-Unit-Tests und Kanal-/Manifest-Konfiguration im Build (`testDebugUnitTest`). Die tatsächliche physische Vibration auf dem Handy erfordert eine getrennte Geräteabnahme nach Installation der neuen APK.
