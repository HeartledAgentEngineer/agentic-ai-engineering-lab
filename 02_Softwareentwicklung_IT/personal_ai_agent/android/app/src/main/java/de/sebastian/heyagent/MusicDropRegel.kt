package de.sebastian.heyagent

/**
 * Reine Regeln der Music-Drop-Kachel (12.11.2026, Wunsch Sebastian).
 * Ohne Android testbar (siehe [MusicDropRegelTest]).
 */
object MusicDropRegel {
    /** Beschriftung der Schnelleinstellungs-Kachel. */
    const val KACHEL_LABEL = "Music Drop"

    /**
     * Den Modus aus der Stand-Antwort des Backends lesen (``GET /api/sonos/stand``).
     * Bewusst grob tolerant: kommt das Feld nicht vor, gilt der Zustand als unklar
     * (``null``) — dann aendert die Kachel nichts.
     */
    fun modusAusStand(text: String): Boolean? {
        val bereinigt = text.replace(" ", "").replace("\n", "").replace("\r", "")
        return when {
            "\"an\":true" in bereinigt -> true
            "\"an\":false" in bereinigt -> false
            else -> null
        }
    }

    /** Ein Tipp schaltet um; ohne bekannten Zustand gilt: einschalten versuchen. */
    fun zielZustand(aktuell: Boolean?): Boolean = aktuell != true
}
