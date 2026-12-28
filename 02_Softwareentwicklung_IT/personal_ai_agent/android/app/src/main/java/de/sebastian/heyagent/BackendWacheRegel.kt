package de.sebastian.heyagent

import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.temporal.ChronoUnit

enum class WacheErgebnis { LAEUFT, ANGESTOSSEN, NICHT_MOEGLICH }

/** Reine Regel der [BackendWache], ohne Android (JUnit-getestet). */
object BackendWacheRegel {

    /** Motorolas Akku-App beendet Apps 2 bis 10 s nach der vollen Stunde (gemessen). Danach nachsehen. */
    private val NACH_DER_STUNDE: Duration = Duration.ofMinutes(1)

    /** Ein Backend unter Last antwortet verspaetet. Erst nach drei Fehlversuchen gilt es als beendet. */
    private const val VERSUCHE = 3
    private const val ZEITLIMIT_MS = 3_000L
    private const val PAUSE_MS = 5_000L

    fun wartezeitMs(jetzt: Instant, zone: ZoneId): Long {
        val stunde = jetzt.atZone(zone).truncatedTo(ChronoUnit.HOURS)
        val diese = stunde.plus(NACH_DER_STUNDE).toInstant()
        val ziel = if (jetzt < diese) diese else stunde.plusHours(1).plus(NACH_DER_STUNDE).toInstant()
        return Duration.between(jetzt, ziel).toMillis()
    }

    fun pruefen(
        pruefer: HealthPruefer,
        starter: BackendStarter,
        schlafen: (Long) -> Unit = { Thread.sleep(it) },
    ): WacheErgebnis {
        for (versuch in 1..VERSUCHE) {
            if (pruefer.istErreichbar(ZEITLIMIT_MS)) return WacheErgebnis.LAEUFT
            if (versuch < VERSUCHE) schlafen(PAUSE_MS)
        }
        return if (starter.stillerAnstoss()) WacheErgebnis.ANGESTOSSEN else WacheErgebnis.NICHT_MOEGLICH
    }
}
