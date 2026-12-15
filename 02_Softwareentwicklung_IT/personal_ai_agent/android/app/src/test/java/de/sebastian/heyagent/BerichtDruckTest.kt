package de.sebastian.heyagent

import org.junit.Assert.assertEquals
import org.junit.Test

/** Tests fuer den Bericht-Druck (Auftrag Sebastian, 12.11.2026). */
class BerichtDruckTest {

    @Test
    fun normalerNameBleibt() {
        assertEquals("alltagsbericht-7-tage-2026-11-12.html", BerichtDruck.nameSaeubern("alltagsbericht-7-tage-2026-11-12.html"))
    }

    @Test
    fun leererNameBekommtStandard() {
        assertEquals(BerichtDruck.STANDARD_NAME, BerichtDruck.nameSaeubern(null))
        assertEquals(BerichtDruck.STANDARD_NAME, BerichtDruck.nameSaeubern("   "))
    }

    @Test
    fun pfadUndSonderzeichenWerdenErsetzt() {
        assertEquals("etc-passwd", BerichtDruck.nameSaeubern("../../etc/passwd"))
        // Nicht-ASCII wird ersetzt, nicht umgeschrieben. Trennzeichen am Rand fallen weg.
        assertEquals("Bericht-mit-Umlaut", BerichtDruck.nameSaeubern("Bericht mit Umlaut äö"))
        assertEquals("Bericht-Teil--2.pdf", BerichtDruck.nameSaeubern("Bericht/Teil: 2.pdf"))
        assertEquals(BerichtDruck.STANDARD_NAME, BerichtDruck.nameSaeubern("äö"))
    }

    @Test
    fun zulangeNamenWerdenGekuerzt() {
        val lang = "a".repeat(200)
        assertEquals(80, BerichtDruck.nameSaeubern(lang).length)
    }
}
