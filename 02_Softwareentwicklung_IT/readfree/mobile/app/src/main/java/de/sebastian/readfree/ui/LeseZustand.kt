package de.sebastian.readfree.ui

import de.sebastian.readfree.pdf.Textabschnitt

sealed class LeseZustand {
    data object Leer : LeseZustand()

    data class Laden(val dateiname: String?) : LeseZustand()

    data class Inhalt(
        val dateiname: String,
        val seitenAnzahl: Int,
        val abschnitte: List<Textabschnitt>,
        val grosseDateiHinweis: Boolean = false
    ) : LeseZustand()

    data class Fehler(
        val dateiname: String?,
        val meldung: String
    ) : LeseZustand()
}
