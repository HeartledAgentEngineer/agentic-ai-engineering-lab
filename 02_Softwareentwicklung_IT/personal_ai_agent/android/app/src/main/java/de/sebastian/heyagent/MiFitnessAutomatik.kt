package de.sebastian.heyagent

/**
 * Mi-Fitness-Automatik (Auftrag Sebastian, 12.11.2026).
 *
 * Beim Start der Agent-App wird die Mi-Fitness-App EINMAL kurz in den
 * Vordergrund geholt: Nur waehrend sie offen ist, synchronisiert die Uhr nach
 * Health Connect - danach holt die Agent-App beim Zurueckkehren frisch den
 * Schlaf. Komplett "im Hintergrund" geht unter Android nicht: Apps duerfen
 * andere Apps nicht heimlich starten; der kurze Vordergrund-Wechsel ist der
 * saubere, erlaubte Weg.
 *
 * Reine Logik, JUnit-getestet (wie die uebrigen Regeln der App). Der
 * Mindestabstand haelt den Wechsel ertraeglich, wenn die App oft geoeffnet wird.
 */
object MiFitnessAutomatik {

    /** Paketname der Mi-Fitness-App (Xiaomi Wearable). */
    const val PAKET = "com.xiaomi.wearable"

    /** Hoechstens so oft automatisch oeffnen (30 Minuten). */
    const val MINDESTABSTAND_MS = 30L * 60L * 1000L

    /** So lange gilt "wir kommen gerade von Mi Fitness zurueck". */
    const val RUECKKEHR_FENSTER_MS = 15L * 60L * 1000L

    /**
     * So lange nach der letzten Beruehrung gilt die Seite als "in Benutzung":
     * Der Vordergrund-Wechsel zu Mi Fitness unterbricht dann nicht (15.11.2026,
     * Sebastians Wunsch: erst aufnehmen, der Abgleich laeuft spaeter).
     */
    const val BEDIENRUHE_MS = 8L * 1000L

    /**
     * true, wenn die Mi-Fitness-App jetzt geoeffnet werden soll.
     *
     * Der Wechsel in den Vordergrund hat Vorrang-Regeln (15.11.2026):
     * 1. Laeuft gerade eine Aufnahme ([aufnahmeLaeuft], meldet die Seite ueber die
     *    Bruecke), wird NIE unterbrochen.
     * 2. Wurde die Seite vor weniger als [BEDIENRUHE_MS] beruehrt, auch nicht -
     *    der Abgleich kommt spaeter, wenn er nicht stoert.
     * 3. Sonst gilt der Mindestabstand wie bisher.
     */
    fun sollOeffnen(
        letztesOeffnenMs: Long,
        jetztMs: Long,
        aufnahmeLaeuft: Boolean = false,
        letzteBeruehrungMs: Long = 0L,
    ): Boolean {
        if (aufnahmeLaeuft) return false
        if (letzteBeruehrungMs > 0L && jetztMs >= letzteBeruehrungMs &&
            (jetztMs - letzteBeruehrungMs) < BEDIENRUHE_MS
        ) {
            return false
        }
        if (letztesOeffnenMs <= 0L) return true
        if (jetztMs < letztesOeffnenMs) return false       // Uhr kaputt/verstellt: nicht spammen
        return (jetztMs - letztesOeffnenMs) >= MINDESTABSTAND_MS
    }

    /** true, wenn diese Rueckkehr vermutlich von Mi Fitness kommt (frische Schlafdaten!). */
    fun rueckkehrVonMiFitness(oeffnenMs: Long, jetztMs: Long): Boolean {
        if (oeffnenMs <= 0L) return false
        if (jetztMs < oeffnenMs) return false
        return (jetztMs - oeffnenMs) <= RUECKKEHR_FENSTER_MS
    }
}
