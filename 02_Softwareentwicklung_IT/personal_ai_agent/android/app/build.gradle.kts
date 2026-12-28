import java.security.MessageDigest

plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "de.sebastian.heyagent"
    compileSdk = 35

    defaultConfig {
        // Leicht aenderbar: nur hier (und namespace oben, falls das Paket umbenannt wird).
        applicationId = "de.sebastian.heyagent"
        minSdk = 29
        targetSdk = 35
        versionCode = 12
        versionName = "0.12-meldungen"
        // sherpa-onnx bringt native Bibliotheken mit; das Handy braucht nur diese.
        ndk { abiFilters += "arm64-v8a" }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
        }
    }

    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
}

// Weckwort (Issue #11): Bibliothek und Modell kommen beim Bau aus den Releases, nicht aus dem Repo.
val weckwortModell: Configuration by configurations.creating { isTransitive = false }
val weckwortBibliothek: Configuration by configurations.creating { isTransitive = false }

val weckwortAssets by tasks.registering(Sync::class) {
    val summen = mapOf(
        weckwortBibliothek to "0a8a733aeec4da28f0a22375606ee1c7d8b9c7125babd707a9a0d4e3a3975087",
        weckwortModell to "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a",
    )
    inputs.files(weckwortBibliothek)
    inputs.property("summen", summen.values.joinToString())
    from({ tarTree(resources.bzip2(weckwortModell.singleFile)) }) {
        include(
            "*/encoder-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
            "*/decoder-epoch-12-avg-2-chunk-16-left-64.onnx",
            "*/joiner-epoch-12-avg-2-chunk-16-left-64.int8.onnx",
            "*/tokens.txt",
        )
        eachFile { path = "weckwort/" + name.replace("-epoch-12-avg-2-chunk-16-left-64", "") }
        includeEmptyDirs = false
    }
    into(layout.buildDirectory.dir("weckwort-assets"))
    doFirst {
        summen.forEach { (quelle, soll) ->
            val ist = MessageDigest.getInstance("SHA-256").digest(quelle.singleFile.readBytes())
                .joinToString("") { "%02x".format(it) }
            check(ist == soll) { "Pruefsumme falsch: ${quelle.singleFile.name}" }
        }
    }
}
android.sourceSets["main"].assets.srcDir(layout.buildDirectory.dir("weckwort-assets"))
tasks.named("preBuild") { dependsOn(weckwortAssets) }

dependencies {
    // Offline-Erkennung frei waehlbarer Weckwoerter (Apache-2.0).
    val sherpa = "k2-fsa.sherpa-onnx:sherpa-onnx-static-link-onnxruntime:2.0.4@aar"
    implementation(sherpa)
    weckwortBibliothek(sherpa)
    weckwortModell("k2-fsa.sherpa-onnx:sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01:kws-models@tar.bz2")
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    // Verschluesselter Schluesselspeicher (Android-Keystore). MasterKey gibt es ab 1.1.0-alpha.
    implementation("androidx.security:security-crypto:1.1.0-alpha06")
    // Schlaf der Uhr aus Health Connect lesen (nur READ_SLEEP, Issue #12).
    // beta01 ist die letzte Version fuer compileSdk 35 / AGP 8.7 (ab beta02: compileSdk 36, AGP 8.9.1).
    implementation("androidx.health.connect:connect-client:1.1.0-beta01")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    // Stuendliches Alltags-Pop-up (S7). 2.9.1: letzte Fassung fuer compileSdk 34/35.
    implementation("androidx.work:work-runtime-ktx:2.9.1")

    testImplementation("junit:junit:4.13.2")
}
