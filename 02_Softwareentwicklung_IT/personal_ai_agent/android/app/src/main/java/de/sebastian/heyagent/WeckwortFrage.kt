package de.sebastian.heyagent

import java.io.ByteArrayOutputStream
import kotlin.math.sqrt

/**
 * Nimmt die Frage direkt nach dem Weckwort auf (Issue #11), waehrend App und Backend noch starten.
 * Nur im Arbeitsspeicher. Stuecke zu je 100 ms, 16 kHz, PCM16.
 */
class WeckwortFrage(grundrauschen: Float) {
    private val schwelle = (grundrauschen * 3).coerceIn(0.012f, 0.08f)
    private val ton = ByteArrayOutputStream()
    private var stuecke = 0
    private var laut = 0
    private var stille = 0

    /** true, sobald die Frage zu Ende ist oder keine kommt. */
    fun nimm(puffer: ShortArray, anzahl: Int): Boolean {
        stuecke++
        if (pegel(puffer, anzahl) >= schwelle) {
            laut++
            stille = 0
        } else {
            stille++
        }
        // Lange Pausen kuerzen: Der Server beendet einen Satz schon nach 440 ms Stille.
        if (stille <= PAUSE_BEHALTEN) {
            for (i in 0 until anzahl) {
                ton.write(puffer[i].toInt() and 0xff)
                ton.write(puffer[i].toInt() shr 8)
            }
        }
        val gesprochen = laut >= MINDESTENS
        return when {
            stuecke >= HOECHSTENS -> true
            gesprochen -> stille >= STILLE_ENDE
            else -> stuecke >= WARTEN_AUF_BEGINN
        }
    }

    /** Die Aufnahme, oder leer, wenn nach dem Weckwort nichts gesagt wurde. */
    fun ergebnis(): ByteArray = if (laut >= MINDESTENS) ton.toByteArray() else ByteArray(0)

    companion object {
        const val PAUSE_BEHALTEN = 3        // 0,3 s
        const val MINDESTENS = 4            // 0,4 s Sprache, damit der Signalton nicht als Frage zaehlt
        const val STILLE_ENDE = 12          // 1,2 s Stille beenden die Frage
        const val WARTEN_AUF_BEGINN = 25    // 2,5 s
        const val HOECHSTENS = 200          // 20 s

        fun pegel(puffer: ShortArray, anzahl: Int): Float {
            if (anzahl <= 0) return 0f
            var summe = 0.0
            for (i in 0 until anzahl) summe += (puffer[i] / 32768.0).let { it * it }
            return sqrt(summe / anzahl).toFloat()
        }
    }
}
