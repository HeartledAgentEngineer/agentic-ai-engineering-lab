package de.sebastian.heyagent

import java.time.ZoneId
import java.time.ZonedDateTime
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Issue #17: Das Backend kommt nach dem stuendlichen Beenden durch Android von selbst zurueck. */
class BackendWacheRegelTest {

    private val zone = ZoneId.of("Europe/Berlin")

    private fun wartezeit(stunde: Int, minute: Int, sekunde: Int): Long =
        BackendWacheRegel.wartezeitMs(ZonedDateTime.of(2026, 12, 28, stunde, minute, sekunde, 0, zone).toInstant(), zone)

    @Test
    fun naechsterLaufLiegtKurzNachDerVollenStunde() {
        assertEquals(31 * 60_000L, wartezeit(14, 30, 0))
        assertEquals(60_000L, wartezeit(15, 0, 0))
        assertEquals(2 * 60_000L, wartezeit(23, 59, 0))
    }

    @Test
    fun einLaufKurzNachDerStundePlantErstDieNaechste() {
        assertEquals(60 * 60_000L, wartezeit(15, 1, 0))
        assertEquals(60 * 60_000L - 5_000L, wartezeit(15, 1, 5))
    }

    @Test
    fun laufendesBackendBleibtUnangetastet() {
        var gestartet = 0
        val ergebnis = pruefe(listOf(true)) { gestartet++; true }
        assertEquals(WacheErgebnis.LAEUFT, ergebnis)
        assertEquals(0, gestartet)
    }

    @Test
    fun kurzBeschaeftigtesBackendWirdNichtNeuGestartet() {
        var gestartet = 0
        val ergebnis = pruefe(listOf(false, false, true)) { gestartet++; true }
        assertEquals(WacheErgebnis.LAEUFT, ergebnis)
        assertEquals(0, gestartet)
    }

    @Test
    fun beendetesBackendWirdGenauEinmalAngestossen() {
        var gestartet = 0
        val ergebnis = pruefe(listOf(false, false, false)) { gestartet++; true }
        assertEquals(WacheErgebnis.ANGESTOSSEN, ergebnis)
        assertEquals(1, gestartet)
    }

    @Test
    fun nichtMoeglicherStartWirdGemeldet() {
        assertEquals(WacheErgebnis.NICHT_MOEGLICH, pruefe(listOf(false, false, false)) { false })
    }

    /** Aus dem Hintergrund darf Termux nie sichtbar aufgehen: nur der stille Weg zaehlt. */
    @Test
    fun startetNurAufDemStillenWeg() {
        var sichtbar = 0
        BackendWacheRegel.pruefen(
            object : HealthPruefer { override fun istErreichbar(timeoutMs: Long) = false },
            object : BackendStarter {
                override fun starte(): Boolean { sichtbar++; return true }
                override fun stillerAnstoss() = true
            },
            schlafen = {},
        )
        assertEquals(0, sichtbar)
    }

    private fun pruefe(antworten: List<Boolean>, still: () -> Boolean): WacheErgebnis {
        val rest = antworten.iterator()
        var pausen = 0
        val ergebnis = BackendWacheRegel.pruefen(
            object : HealthPruefer { override fun istErreichbar(timeoutMs: Long) = rest.next() },
            object : BackendStarter {
                override fun starte(): Boolean = error("sichtbarer Start aus dem Hintergrund")
                override fun stillerAnstoss() = still()
            },
            schlafen = { pausen++ },
        )
        assertFalse("jede Antwort wird gebraucht", rest.hasNext())
        assertTrue(pausen == antworten.size - 1)
        return ergebnis
    }
}
