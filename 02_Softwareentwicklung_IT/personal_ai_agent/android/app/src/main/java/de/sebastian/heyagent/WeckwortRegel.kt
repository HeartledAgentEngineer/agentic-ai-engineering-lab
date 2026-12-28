package de.sebastian.heyagent

/** Reine Regeln des Weckworts (Issue #11), ohne Android-Klassen. */
object WeckwortRegel {
    /**
     * Silben des englischen Modells. Deutsche Aussprache versteht es anders: "Hey Orbi" kommt als
     * HEY ALL BE an, "Hey Agent" als HEY AGAIN (gemessen mit WeckwortProbe am 28.12.2026).
     */
    private val ORBI = listOf(
        "\u2581HE Y \u2581OR B I", "\u2581HE Y \u2581OR B Y", "\u2581HE Y \u2581OR \u2581BE", "\u2581HE Y \u2581OR \u2581BY",
        "\u2581HE Y \u2581ALL \u2581BE", "\u2581HE N RY \u2581ALL \u2581BE", "\u2581HE \u2581ALL \u2581BE",
    )
    private val AGENT = listOf(
        "\u2581HE Y \u2581A G ENT", "\u2581HE Y \u2581AGAIN", "\u2581HE Y \u2581AGAIN T", "\u2581HE N RY \u2581AGAIN",
    )

    /** ":" hebt die Silben an, "#" ist die Schwelle, hinter "@" steht die Meldung, "/" trennt. */
    val WOERTER = (ORBI.map { it to "HEY_ORBI" } + AGENT.map { it to "HEY_AGENT" })
        .joinToString("/") { (silben, name) -> "$silben :2.0 #0.10 @$name" }

    /** Nach einem Treffer so lange auf den Gespraechsbeginn warten, dann wieder zuhoeren. */
    const val WARTEN_AUF_GESPRAECH_MS = 60_000L

    /** Ein Treffer gilt nur kurz: Wer die App spaeter oeffnet, soll kein Gespraech ausloesen. */
    const val WUNSCH_GILT_MS = 45_000L

    fun wunschGilt(gehoertMs: Long, jetztMs: Long): Boolean =
        gehoertMs > 0 && jetztMs - gehoertMs in 0..WUNSCH_GILT_MS

    /** Darf das Mikrofon offen sein? Waehrend eines Gespraechs oder einer Aufnahme nie. */
    fun zuhoeren(an: Boolean, belegt: Boolean, trefferMs: Long, jetztMs: Long): Boolean =
        an && !belegt && (trefferMs == 0L || jetztMs - trefferMs >= WARTEN_AUF_GESPRAECH_MS)

    /** Nach einer fremden Aufnahme erst so spaet wieder zuhoeren: Viele Apps nehmen in kurzen Stuecken auf. */
    const val PAUSE_NACH_FREMD_MS = 3_000L

    /** Nimmt eine andere App auf (oder ein anderer Teil dieser App)? ``eigene`` = 0, solange der Dienst nicht aufnimmt. */
    fun fremdeAufnahme(aufnahmen: Collection<Int>, eigene: Int): Boolean = aufnahmen.any { it != eigene }

    /** ``fremdMs`` = zuletzt gesehene fremde Aufnahme oder Telefonat, 0 = nie. */
    fun mikrofonFrei(fremdMs: Long, jetztMs: Long): Boolean = fremdMs == 0L || jetztMs - fremdMs >= PAUSE_NACH_FREMD_MS

    /** So viele 100-ms-Stuecke rechnet der Erkenner nach dem letzten Geraeusch weiter. */
    const val NACHLAUF = 15

    /** So viele stille Stuecke bekommt er vor einem Geraeusch nachgereicht, damit der Wortanfang nicht fehlt. */
    const val VORLAUF = 5

    /** Lohnt sich das Rechnen? Bei Stille ruht der Erkenner, das spart Akku. */
    fun istLaut(pegel: Float, rauschen: Float): Boolean = pegel >= (rauschen * 2f).coerceIn(0.002f, 0.03f)

    fun alsFliesskomma(puffer: ShortArray, anzahl: Int): FloatArray =
        FloatArray(anzahl) { puffer[it] / 32768.0f }
}
