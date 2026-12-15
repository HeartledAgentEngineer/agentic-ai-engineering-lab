package de.sebastian.heyagent

import android.media.AudioManager

/** Verwaltet nur den Kommunikationsmodus, den dieser Orbi-Anruf selbst gesetzt hat. */
internal class OrbiAnrufAudioModus(
    private val liesModus: () -> Int,
    private val setzeModus: (Int) -> Unit,
) {
    private var besitztModus = false

    fun starten(): Boolean {
        val modus = liesModus()
        if (besitztModus) return modus == AudioManager.MODE_IN_COMMUNICATION
        // Keinen bestehenden Telefon- oder VoIP-Anruf einer anderen App übernehmen.
        if (modus != AudioManager.MODE_NORMAL) return false
        setzeModus(AudioManager.MODE_IN_COMMUNICATION)
        besitztModus = liesModus() == AudioManager.MODE_IN_COMMUNICATION
        return besitztModus
    }

    fun beenden() {
        if (!besitztModus) return
        besitztModus = false
        if (liesModus() == AudioManager.MODE_IN_COMMUNICATION) {
            setzeModus(AudioManager.MODE_NORMAL)
        }
    }
}
