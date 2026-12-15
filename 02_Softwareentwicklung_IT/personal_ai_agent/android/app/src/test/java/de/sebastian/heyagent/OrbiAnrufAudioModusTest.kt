package de.sebastian.heyagent

import android.media.AudioManager
import org.junit.Assert.*
import org.junit.Test

class OrbiAnrufAudioModusTest {
    private class AudioFake(var modus: Int = AudioManager.MODE_NORMAL) {
        val gesetzt = mutableListOf<Int>()
        val orbi = OrbiAnrufAudioModus({ modus }, {
            modus = it
            gesetzt.add(it)
        })
    }

    @Test
    fun telefonmodusEndetBeimAuflegen() {
        val fak = AudioFake()
        assertTrue(fak.orbi.starten())
        assertTrue(fak.orbi.starten())
        fak.orbi.beenden()
        fak.orbi.beenden()
        assertEquals(
            listOf(AudioManager.MODE_IN_COMMUNICATION, AudioManager.MODE_NORMAL),
            fak.gesetzt,
        )
    }

    @Test
    fun andererAnrufWirdNichtUebernommen() {
        for (laufenderModus in listOf(AudioManager.MODE_IN_CALL, AudioManager.MODE_IN_COMMUNICATION)) {
            val fak = AudioFake(laufenderModus)
            assertFalse(fak.orbi.starten())
            fak.orbi.beenden()
            assertTrue(fak.gesetzt.isEmpty())
        }
    }

    @Test
    fun auflegenUeberschreibtKeineSpaetereTelefonumschaltung() {
        val fak = AudioFake()
        assertTrue(fak.orbi.starten())
        fak.modus = AudioManager.MODE_IN_CALL
        fak.orbi.beenden()
        assertEquals(AudioManager.MODE_IN_CALL, fak.modus)
        assertEquals(listOf(AudioManager.MODE_IN_COMMUNICATION), fak.gesetzt)
    }

    @Test
    fun wennAndroidDenModusAblehntWirdKeinNormalmodusErzwungen() {
        val gesetzt = mutableListOf<Int>()
        val orbi = OrbiAnrufAudioModus({ AudioManager.MODE_NORMAL }, { gesetzt.add(it) })
        assertFalse(orbi.starten())
        orbi.beenden()
        assertEquals(listOf(AudioManager.MODE_IN_COMMUNICATION), gesetzt)
    }
}
