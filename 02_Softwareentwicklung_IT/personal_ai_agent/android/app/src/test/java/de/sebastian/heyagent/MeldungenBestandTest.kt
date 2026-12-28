package de.sebastian.heyagent

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MeldungenBestandTest {
    private val jetzt = 100_000_000L
    private fun m(text: String, zeit: Long = jetzt) = Meldung("Mia", "Mia", text, zeit)

    @Test
    fun wiederholteBenachrichtigungZaehltEinmal() {
        val b = MeldungenBestand()
        assertTrue(b.dazu(listOf(m("Hallo")), jetzt))
        assertFalse(b.dazu(listOf(m("Hallo")), jetzt))
        assertTrue(b.dazu(listOf(m("Hallo"), m("Da?", jetzt + 5)), jetzt + 5))
        assertEquals(listOf("Hallo", "Da?"), b.stand(jetzt + 5).map { it.text })
    }

    @Test
    fun altesVerfaelltUndLeeresZaehltNicht() {
        val b = MeldungenBestand()
        assertFalse(b.dazu(listOf(m(" "), m("alt", jetzt - MeldungenBestand.HALTBAR_MS - 1)), jetzt))
        b.dazu(listOf(m("Hallo")), jetzt)
        assertEquals(0, b.stand(jetzt + MeldungenBestand.HALTBAR_MS + 1).size)
    }

    @Test
    fun hoechstensZweihundertUndDieNeuestenBleiben() {
        val b = MeldungenBestand()
        b.dazu((1L..250L).map { m("n$it", jetzt + it) }, jetzt + 250)
        val stand = b.stand(jetzt + 250)
        assertEquals(MeldungenBestand.HOECHSTENS, stand.size)
        assertEquals("n250", stand.last().text)
    }

    @Test
    fun gruppennameOhneAnzahl() {
        assertEquals("Chor", MeldungenBestand.gruppenname("Chor (3 Nachrichten)"))
        assertEquals("Chor (alt)", MeldungenBestand.gruppenname("Chor (alt)"))
        assertEquals(null, MeldungenBestand.gruppenname(" "))
    }

    @Test
    fun leerenVergisstAlles() {
        val b = MeldungenBestand()
        b.dazu(listOf(m("Hallo")), jetzt)
        b.leeren()
        assertEquals(0, b.stand(jetzt).size)
    }
}
