package de.sebastian.heyagent

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

/** Regeln der Music-Drop-Kachel (12.11.2026). */
class MusicDropRegelTest {

    @Test
    fun standKommtKompaktUndMitLeerzeichen() {
        assertEquals(true, MusicDropRegel.modusAusStand("{\"ok\":true,\"an\":true,\"geduckt\":false}"))
        assertEquals(false, MusicDropRegel.modusAusStand("{ \"an\": false }"))
        assertEquals(false, MusicDropRegel.modusAusStand("{\"an\":false"))
    }

    @Test
    fun standOhneFeldIstUnklar() {
        assertNull(MusicDropRegel.modusAusStand("{\"ok\":true}"))
        assertNull(MusicDropRegel.modusAusStand(""))
    }

    @Test
    fun tippSchaltetUm() {
        assertEquals(false, MusicDropRegel.zielZustand(true))
        assertEquals(true, MusicDropRegel.zielZustand(false))
        assertEquals(true, MusicDropRegel.zielZustand(null))
    }
}
