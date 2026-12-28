# readFREE Mobile

Android-App readFREE Mobile mit lokalem PDF-Textimport, gestreamter
Cache-Verarbeitung über Android SAF (Storage Access Framework) und einer
Material-3-Lesemodus-Oberfläche im Hell- und Dunkelmodus.

## Architektur

- **Engine-freie PDF-Domänenlogik** (`de.sebastian.readfree.pdf`:
  `PdfModelle.kt`, `TextabschnittZerleger.kt`, `PdfTextImport.kt`,
  `PdfCacheKopie.kt`):
  - Zerlegt extrahierte PDF-Seiten an Leerzeilen in normalisierte Absätze mit
    deterministischen Abschnitt-IDs (`s<Seite>-a<Absatz>-<sha1_8>`).
  - Kopiert Eingabestreams blockweise in den privaten App-Cache (`pdf-import`),
    warnt ab `50 MiB` (`istGrosseDatei`), bricht über `150 MiB` sofort unter
    Löschung der temporären Datei ab und kapselt Fehlerfälle (`Leer`,
    `KeinLesbarerText`, `Passwortgeschuetzt`, `Beschaedigt`, `Lesefehler`,
    `SpeicherMangel`, `ZuGross`).
- **PdfBox-Android-Adapter** (`PdfBoxTextQuelle.kt`): bindet
  `com.tom-roush:pdfbox-android:2.0.27.0` hinter `PdfTextQuelle` an und fängt
  zusätzlich `OutOfMemoryError` als `ImportFehler.SpeicherMangel` ab.
- **UI & Import-Orchestrierung** (`de.sebastian.readfree.ui` & `MainActivity.kt`):
  - `LeseZustand` (`Leer`, `Laden`, `Inhalt`, `Fehler`) und
    `PdfImportKoordinator` (garantiert sofortiges Löschen der Cache-Datei im
    `finally`-Block nach dem Parsen).
  - `LeseViewModel` hält den Lesezustand über Konfigurationswechsel hinweg und
    importiert Streams über einen Hintergrund-Executor mit Generationszähler.
  - `MainActivity` öffnet PDFs ausschließlich auf Nutzertipp per
    `ActivityResultContracts.OpenDocument()`, berücksichtigt Edge-to-Edge
    Systembar-Insets (`ViewCompat.setOnApplyWindowInsetsListener`), nutzt
    Material-3-DayNight-Farbattribute und stellt Absätze über
    `AbschnittAdapter` im `RecyclerView` dar.

## Testen & Bauen

Für den lokalen Build muss `JAVA_HOME` auf ein installiertes JDK 17 zeigen (`ANDROID_HOME` auf das Android-SDK).

```powershell
.\gradlew.bat testDebugUnitTest --rerun assembleDebug --console=plain
```

In GitHub Actions baut und prüft der Job `android_test` in [`.github/workflows/readfree.yml`](../../../.github/workflows/readfree.yml) das Modul unter Ubuntu (Temurin JDK 17) mit `bash ./gradlew testDebugUnitTest assembleDebug --no-daemon --stacktrace`, lädt Testberichte (`readfree-mobile-testberichte`) und die Debug-APK (`readfree-mobile-debug-apk`) als Artefakte hoch und prüft auf `local.properties`/Keystore-Dateien sowie ungesicherte Testreste.

Die Unit- und Robolectric-Tests (`@Config(sdk = [34])`, `Robolectric 4.13`,
`androidx.test:core:1.6.1`, `unitTests.isIncludeAndroidResources = true`) prüfen
Domänenlogik, `PdfCacheKopie`, `PdfBoxTextQuelle`, `PdfImportKoordinator` (inkl.
Cache-Bereinigung und `OutOfMemoryError`-Abfang) sowie alle `MainActivity`-Zustände
ohne Emulator oder angeschlossenes Gerät.

## Installieren

```bash
adb install -r app/build/outputs/apk/debug/app-debug.apk
```

## Datenschutz

Das PDF bleibt vollständig auf dem Gerät; temporäre Cache-Kopien werden direkt
nach dem Parsen gelöscht. Die App nutzt kein Netzwerk und `AndroidManifest.xml`
fordert keine Berechtigungen an (`0` `<uses-permission>`-Einträge).

## Stand

S3 + Android-CI umgesetzt: lokale Lesemodus-Oberfläche (`MainActivity`,
`RecyclerView`, Hell-/Dunkelmodus, Edge-to-Edge), SAF-Dateiauswahl per Tipp,
gestreamte Cache-Kopie mit 50-MiB-Hinweis / 150-MiB-Schutzgrenze, OOM-Abfang,
sofortige Cache-Bereinigung nach dem Parsen sowie automatisierte GitHub-CI
(`android_test` in `.github/workflows/readfree.yml`). Offen: physische
Geräteabnahme am Testgerät sowie spätere Issues für PDF-Seitenanzeige und
Sprachausgabe (TTS).
