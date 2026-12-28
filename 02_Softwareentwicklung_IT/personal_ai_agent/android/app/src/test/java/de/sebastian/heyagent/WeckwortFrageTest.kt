package de.sebastian.heyagent

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WeckwortFrageTest {
    private val still = ShortArray(1600)
    private val laut = ShortArray(1600) { if (it % 2 == 0) 6000 else -6000 }
    private fun WeckwortFrage.nimm(stueck: ShortArray) = nimm(stueck, stueck.size)

    @Test
    fun ohneFrageEndetDasWartenLeer() {
        val f = WeckwortFrage(0.001f)
        repeat(WeckwortFrage.WARTEN_AUF_BEGINN - 1) { assertFalse(f.nimm(still)) }
        assertTrue(f.nimm(still))
        assertEquals(0, f.ergebnis().size)
    }

    @Test
    fun signaltonIstKeineFrage() {
        val f = WeckwortFrage(0.001f)
        repeat(3) { f.nimm(laut) }
        while (!f.nimm(still)) Unit
        assertEquals(0, f.ergebnis().size)
    }

    @Test
    fun frageEndetNachStilleUndPausenWerdenGekuerzt() {
        val f = WeckwortFrage(0.001f)
        repeat(5) { assertFalse(f.nimm(laut)) }
        repeat(8) { assertFalse(f.nimm(still)) }
        repeat(5) { assertFalse(f.nimm(laut)) }
        repeat(WeckwortFrage.STILLE_ENDE - 1) { assertFalse(f.nimm(still)) }
        assertTrue(f.nimm(still))
        assertEquals((5 + 3 + 5 + 3) * 3200, f.ergebnis().size)
    }

    @Test
    fun laengerAlsZwanzigSekundenWirdBeendet() {
        val f = WeckwortFrage(0.001f)
        repeat(WeckwortFrage.HOECHSTENS - 1) { assertFalse(f.nimm(laut)) }
        assertTrue(f.nimm(laut))
    }

    @Test
    fun tonBleibtUnveraendert() {
        val f = WeckwortFrage(0f)
        repeat(4) { f.nimm(laut) }
        val b = f.ergebnis()
        assertEquals(6000, (b[0].toInt() and 0xff) or (b[1].toInt() shl 8))
        assertEquals(-6000, (b[2].toInt() and 0xff) or (b[3].toInt() shl 8))
    }
}
