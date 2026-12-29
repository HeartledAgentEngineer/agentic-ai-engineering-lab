package de.sebastian.heyagent

/** Apps, in denen Hey Agent selbst suchen kann. Die Seite nennt nur die Kennung, nie ein Paket. */
enum class SuchApp(
    val kennung: String,
    val paket: String,
    /** Fester Einstieg statt des Startbildschirms. */
    val adresse: String? = null,
    /** Muss im Suchfeld stehen, damit nicht versehentlich ganz YouTube durchsucht wird. */
    val feldMuss: Regex? = null,
    /** Eingabetaste noetig. Nie fuer WhatsApp: Dort schickt sie die Eingabe womoeglich an Meta AI. */
    val eingabetaste: Boolean = false,
) {
    SIGNAL("signal", "org.thoughtcrime.securesms"),
    TELEGRAM("telegram", "org.telegram.messenger"),
    WHATSAPP("whatsapp", "com.whatsapp"),
    YOUTUBE(
        "youtube", "com.google.android.youtube", "https://www.youtube.com/feed/history",
        Regex("verlauf|history", RegexOption.IGNORE_CASE), eingabetaste = true,
    );

    companion object {
        fun zu(kennung: String?): SuchApp? = entries.firstOrNull { it.kennung == kennung }
    }
}

/** Merkmale eines Elements, soweit sie fuer die Suche zaehlen. */
data class SuchElement(
    val id: String? = null,
    val text: String? = null,
    val hinweis: String? = null,
    val beschreibung: String? = null,
    val editierbar: Boolean = false,
    val geheim: Boolean = false,
    val sichtbar: Boolean = true,
    /** Im oberen Viertel des Fensters, wo Apps ihre Suche haben. */
    val oben: Boolean = false,
    /** In einer blaetterbaren Liste, also dort, wo fremde Texte stehen. */
    val inListe: Boolean = false,
)

/**
 * Selbst suchen (Issue #65, Stufe 1b): Was ist ein Suchfeld, was ein Suchknopf? Reine Logik ohne Android.
 * Beruehrt wird nur, was die App selbst als Suche ausweist. Fremder Text (Nachrichten, Bot-Knoepfe, Titel)
 * darf nie bestimmen, worauf getippt wird. Im Zweifel passiert nichts.
 */
object SuchRegel {
    const val MAX_BEGRIFF = 100

    private val SUCHE = Regex("""(?:such(?:e|en)|search)(?:\s+.*)?""", RegexOption.IGNORE_CASE)
    private val SUCH_ID = Regex("(?:^|_)search(?:_|$|(?:View|Input|EditText|Button)$)", RegexOption.IGNORE_CASE)
    private val KNOPF = Regex("suche|suchen|search", RegexOption.IGNORE_CASE)
    private val VERLAUF = Regex("(wiedergabe)?verlauf durchsuchen|search (watch )?history", RegexOption.IGNORE_CASE)
    private val NIE = Regex(
        "send|web|absend|anruf|call|lösch|delete|entfern|remove|clear|kauf|buy|bezahl|pay|voice|sprach|mikro|mic\\b",
        RegexOption.IGNORE_CASE,
    )

    /** Einzeiliger Suchbegriff oder null. */
    fun begriff(roh: String?): String? =
        roh.orEmpty().map { if (it.isISOControl()) ' ' else it }.joinToString("").replace(Regex("\\s+"), " ").trim()
            .take(MAX_BEGRIFF).ifEmpty { null }

    private fun kurzeId(e: SuchElement) = e.id.orEmpty().substringAfterLast('/')

    fun istSuchfeld(e: SuchElement, app: SuchApp): Boolean {
        if (!e.editierbar || e.geheim || !e.sichtbar) return false
        val teile = listOf(e.hinweis.orEmpty().trim(), e.beschreibung.orEmpty().trim())
        if ((teile + kurzeId(e)).any { NIE.containsMatchIn(it) }) return false
        if (app.feldMuss != null) return teile.any { VERLAUF.matches(it) }
        return SUCH_ID.containsMatchIn(kurzeId(e)) || teile.any { SUCHE.matches(it) }
    }

    /** Bei mehreren Eingabefeldern niemals das erste auf Verdacht beschreiben. */
    fun eindeutigesFeld(elemente: List<SuchElement>, app: SuchApp): Int? {
        val i = elemente.indices.singleOrNull { elemente[it].sichtbar && elemente[it].editierbar }
        return i?.takeIf { istSuchfeld(elemente[it], app) }
    }

    /**
     * [weg] sind die Elemente vom gefundenen bis zu dem, das den Tipp bekommt. Jedes davon muss frei von
     * gesperrten Woertern sein, sonst traefe der Tipp z. B. den Anrufknopf um ein Suchsymbol herum.
     */
    fun istSuchknopf(e: SuchElement, app: SuchApp, weg: List<SuchElement> = emptyList()): Boolean {
        if (e.editierbar || e.geheim || !e.sichtbar || (weg + e).any(::gesperrt)) return false
        val beschreibung = e.beschreibung.orEmpty().trim()
        // YouTube: Der Verlauf hat seine Suche in der Liste. Nur der genaue Wortlaut zaehlt.
        if (app.feldMuss != null) return VERLAUF.matches(e.text.orEmpty().trim()) || VERLAUF.matches(beschreibung)
        // Messenger: Kennung aus der App oder Beschreibung ausserhalb von Listen, nie sichtbarer Text.
        return e.oben && (SUCH_ID.containsMatchIn(kurzeId(e)) || (!e.inListe && KNOPF.matches(beschreibung)))
    }

    private fun gesperrt(e: SuchElement): Boolean =
        listOf(kurzeId(e), e.text.orEmpty(), e.beschreibung.orEmpty()).any { NIE.containsMatchIn(it) }

    /** Ein anderes Eingabefeld ist zu sehen: Die App steht in einem Chat. Dort wird nie auf etwas getippt. */
    fun istAnderesFeld(e: SuchElement, app: SuchApp): Boolean = e.editierbar && e.sichtbar && !istSuchfeld(e, app)

    /** Ein fremdes Eingabefeld mit Inhalt: Dort koennte ein Entwurf stehen, also nicht zurueckgehen. */
    fun istEntwurf(e: SuchElement): Boolean =
        e.editierbar && e.sichtbar && !e.text.isNullOrBlank() && e.text != e.hinweis
}

/** Was gerade zu sehen ist. */
data class Sicht(
    val fenster: Boolean,
    val feld: Boolean = false,
    val knopf: Boolean = false,
    val entwurf: Boolean = false,
    val imChat: Boolean = false,
)

enum class Schritt { WARTEN, KNOPF, ZURUECK, EINGEBEN, LESEN, FERTIG, KEIN_FENSTER, KEIN_SUCHFELD }

/** Ablauf einer Suche, ein Schritt je Takt. Jeder Zweig ist begrenzt, deshalb endet er immer. */
class SuchAblauf(private val app: SuchApp) {
    private var gewartet = 0
    private var knoepfe = 0
    private var zurueck = 0
    private var ruhe = -1        // -1 = noch nichts eingegeben, sonst Takte bis zum Lesen
    private var gelesen = 0

    fun naechster(s: Sicht): Schritt {
        if (!s.fenster) return if (++gewartet > MAX_WARTEN) Schritt.KEIN_FENSTER else Schritt.WARTEN
        if (ruhe > 0) { ruhe--; return Schritt.WARTEN }
        if (ruhe == 0) return if (++gelesen > MAX_SEITEN) Schritt.FERTIG else Schritt.LESEN
        if (s.feld) { ruhe = RUHE; return Schritt.EINGEBEN }
        if (s.knopf && !s.imChat && knoepfe < MAX_KNOPF) { knoepfe++; gewartet = 0; return Schritt.KNOPF }
        if (++gewartet <= GEDULD) return Schritt.WARTEN
        // Die App kann noch in einem Chat stehen; die Suche liegt eine Ebene darueber.
        if (app.adresse == null && !s.entwurf && zurueck < MAX_ZURUECK) { zurueck++; gewartet = 0; return Schritt.ZURUECK }
        return Schritt.KEIN_SUCHFELD
    }

    companion object {
        const val TAKT_MS = 700L
        const val MAX_SEITEN = 6
        private const val MAX_WARTEN = 12
        private const val GEDULD = 4
        private const val MAX_KNOPF = 2
        private const val MAX_ZURUECK = 2
        private const val RUHE = 3
    }
}
