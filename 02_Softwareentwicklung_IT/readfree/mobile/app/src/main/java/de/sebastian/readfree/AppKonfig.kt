package de.sebastian.readfree

/**
 * Reine Kotlin-Konfiguration ohne Android-Abhängigkeiten.
 * Dadurch als reiner JVM-Unit-Test (src/test) prüfbar, ohne Gerät.
 */
object AppKonfig {
    const val ANZEIGENAME = "readFREE Mobile"
    const val VERSION = "0.1.0"
    const val HINWEIS_START = "PDF öffnen — der Lesemodus folgt im nächsten Schritt."
}
