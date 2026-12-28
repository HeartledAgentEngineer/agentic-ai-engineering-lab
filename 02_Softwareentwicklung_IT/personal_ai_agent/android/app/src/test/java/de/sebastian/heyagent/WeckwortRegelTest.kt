package de.sebastian.heyagent

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class WeckwortRegelTest {
    @Test
    fun jedeSchreibweiseMeldetEinBekanntesWort() {
        val eintraege = WeckwortRegel.WOERTER.split("/")
        assertTrue(eintraege.all { it.matches(Regex("\u2581HE .+ :2\\.0 #0\\.10 @HEY_(ORBI|AGENT)")) })
        assertEquals(setOf("HEY_ORBI", "HEY_AGENT"), eintraege.map { it.substringAfter("@") }.toSet())
    }

    @Test
    fun hoertNurEingeschaltetUndBeiFreiemMikrofon() {
        assertTrue(WeckwortRegel.zuhoeren(an = true, belegt = false, trefferMs = 0, jetztMs = 5))
        assertFalse(WeckwortRegel.zuhoeren(an = false, belegt = false, trefferMs = 0, jetztMs = 5))
        assertFalse(WeckwortRegel.zuhoeren(an = true, belegt = true, trefferMs = 0, jetztMs = 5))
    }

    @Test
    fun gibtDasMikrofonFuerAndereFreiUndHoertDanachWeiter() {
        assertFalse(WeckwortRegel.fremdeAufnahme(emptyList(), eigene = 0))
        assertFalse(WeckwortRegel.fremdeAufnahme(listOf(7), eigene = 7))
        assertTrue(WeckwortRegel.fremdeAufnahme(listOf(7, 8), eigene = 7))
        assertTrue(WeckwortRegel.fremdeAufnahme(listOf(8), eigene = 0))
        assertTrue(WeckwortRegel.mikrofonFrei(fremdMs = 0, jetztMs = 5))
        assertFalse(WeckwortRegel.mikrofonFrei(fremdMs = 1_000, jetztMs = 3_999))
        assertTrue(WeckwortRegel.mikrofonFrei(fremdMs = 1_000, jetztMs = 4_000))
    }

    @Test
    fun nachTrefferPauseBisZumGespraechUndDannWieder() {
        assertFalse(WeckwortRegel.zuhoeren(true, false, trefferMs = 1_000, jetztMs = 60_999))
        assertTrue(WeckwortRegel.zuhoeren(true, false, trefferMs = 1_000, jetztMs = 61_000))
    }

    @Test
    fun alterTrefferStartetKeinGespraech() {
        assertFalse(WeckwortRegel.wunschGilt(0, 10))
        assertTrue(WeckwortRegel.wunschGilt(1_000, 46_000))
        assertFalse(WeckwortRegel.wunschGilt(1_000, 46_001))
    }

    @Test
    fun beiStilleRuhtDerErkenner() {
        assertFalse(WeckwortRegel.istLaut(0.001f, 0.0005f))
        assertTrue(WeckwortRegel.istLaut(0.004f, 0.0005f))
        assertFalse(WeckwortRegel.istLaut(0.025f, 0.02f))
        assertTrue(WeckwortRegel.istLaut(0.03f, 0.05f))      // auch im lauten Auto wird noch gerechnet
    }

    @Test
    fun tonWirdAufEinsSkaliert() {
        val ton = WeckwortRegel.alsFliesskomma(shortArrayOf(Short.MIN_VALUE, 0, 16384, 99), 3)
        assertEquals(listOf(-1f, 0f, 0.5f), ton.toList())
    }
}
