package de.sebastian.heyagent

/**
 * Bericht als PDF (Auftrag Sebastian, 12.11.2026): Der Agent auf dem Handy
 * exportiert den Alltagsbericht selbst — ueber Androids Druckrahmen
 * ("In Dateien speichern" schreibt das PDF). Diese Datei haelt die reine
 * Logik (Dateiname), damit sie testbar bleibt; der Druck selbst steckt in
 * [MainActivity.berichtDrucken].
 *
 * Reine Logik, JUnit-getestet.
 */
object BerichtDruck {

    const val STANDARD_NAME = "Alltagsprotokoll"

    /** Nur harmlose Zeichen im Drucknamen lassen; leer/zu lang wird gekuerzt. */
    fun nameSaeubern(name: String?): String {
        val roh = (name ?: "").trim()
        if (roh.isEmpty()) return STANDARD_NAME
        val sauber = roh.replace(Regex("[^A-Za-z0-9._-]"), "-").trim('-', '.')
        if (sauber.isEmpty()) return STANDARD_NAME
        return sauber.take(80)
    }
}
