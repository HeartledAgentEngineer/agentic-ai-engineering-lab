package de.sebastian.heyagent

/** Ein Element auf dem Bildschirm, losgeloest von Android (dadurch JUnit-testbar). */
class LeseKnoten(
    val text: String?,
    val beschreibung: String?,
    val geheim: Boolean = false,
    val editierbar: Boolean = false,
    val sichtbar: Boolean = true,
    val kinder: () -> Sequence<LeseKnoten> = { emptySequence() },
)

/**
 * Am Handy nachsehen (Issue #65, Stufe 1 "nur lesen"): Was darf gelesen werden, und was davon?
 * Reine Logik ohne Android.
 */
object NachsehenRegel {

    const val MAX_KNOTEN = 3000
    const val MAX_TIEFE = 80
    const val MAX_ZEILE = 4000

    /** Nie lesbar, auch nicht nach Freigabe: ganze Paketnamen samt Unterpaketen. */
    private val GESPERRTE_PAKETE = listOf(
        "de.sebastian.heyagent", "com.termux", "android",
        "com.android.settings", "com.android.systemui", "com.android.vending", "com.android.keychain",
        "com.android.packageinstaller", "com.google.android.packageinstaller",
        "com.android.permissioncontroller", "com.google.android.permissioncontroller",
        "com.miui.securitycenter", "com.google.android.gms",
        // Banken und Bezahlen ohne sprechenden Namensteil
        "de.dkb", "de.ingdiba", "com.db", "de.number26", "de.comdirect", "de.fiduciagad", "de.consorsfinanz",
        "com.traderepublic", "de.traderepublic", "com.revolut", "com.transferwise", "com.starfinanz", "com.barclays",
        // Ausweis und Anmeldung
        "com.governikus", "com.duosecurity", "com.okta", "com.azure.authenticator", "com.beemdevelopment.aegis",
        "com.agilebits", "com.onepassword", "com.callpod", "proton.android.pass", "com.x8bit",
    )

    /** Nie lesbar: Pakete, deren Name einen dieser Teile enthaelt. */
    private val GESPERRTE_TEILE = listOf(
        "bank", "sparkasse", "finanz", "finance", "broker", "trading", "crypto", "wallet", "pay", "klarna",
        "pushtan", "phototan", "securego", "authenticator", "password", "passwort", "passwd", "keepass",
        "lastpass", "dashlane", "enpass", "nordpass", "bitwarden", "vault", "ausweis", "elster",
    )

    /** true = diese App wird nie gelesen und gar nicht erst angeboten. */
    fun gesperrt(paket: String): Boolean {
        val p = paket.trim().lowercase()
        if (p.isEmpty()) return true
        return GESPERRTE_PAKETE.any { p == it || (it != "android" && p.startsWith("$it.")) } ||
            GESPERRTE_TEILE.any { p.contains(it) }
    }

    fun erlaubt(paket: String, freigegeben: Set<String>): Boolean = paket in freigegeben && !gesperrt(paket)

    /**
     * Sichtbarer Text von oben nach unten. Passwort- und Eingabefelder fallen samt Inhalt weg.
     * Die Beschreibung (z. B. eines Symbols) zaehlt nur, wo sonst kein Text steht.
     */
    fun zeilen(wurzel: LeseKnoten): List<String> {
        val ziel = mutableListOf<String>()
        var rest = MAX_KNOTEN
        fun gehe(k: LeseKnoten, tiefe: Int) {
            if (rest <= 0) return
            rest--              // auch zu tiefe Knoten zaehlen, sonst endet eine endlose Geschwisterreihe dort nie
            if (tiefe > MAX_TIEFE) return
            if (k.geheim || k.editierbar || !k.sichtbar) return
            val vorher = ziel.size
            val eigener = saeubern(k.text)
            if (eigener.isNotEmpty()) ziel += eigener
            for (kind in k.kinder()) {
                if (rest <= 0) break
                gehe(kind, tiefe + 1)
            }
            if (ziel.size == vorher) saeubern(k.beschreibung).let { if (it.isNotEmpty()) ziel += it }
        }
        gehe(wurzel, 0)
        return ziel
    }

    private fun saeubern(text: String?): String =
        text.orEmpty().filter { it == '\n' || !it.isISOControl() }.trim().take(MAX_ZEILE)

    /**
     * Was die neue Seite gegenueber der vorigen wirklich Neues zeigt. Beim Blaettern bleiben Kopf und
     * Fuss gleich, und ein Teil des Inhalts ueberlappt (nach unten wie nach oben).
     */
    fun neues(vorige: List<String>, neue: List<String>): List<String> {
        if (vorige.isEmpty()) return neue
        val kurz = minOf(vorige.size, neue.size)
        val kopf = (0 until kurz).takeWhile { vorige[it] == neue[it] }.size
        val fuss = (1..(kurz - kopf)).takeWhile { vorige[vorige.size - it] == neue[neue.size - it] }.size
        val alt = vorige.subList(kopf, vorige.size - fuss)
        val mitte = neue.subList(kopf, neue.size - fuss)
        for (n in minOf(alt.size, mitte.size) downTo 1) {
            if (alt.takeLast(n) == mitte.take(n)) return mitte.drop(n)
            if (alt.take(n) == mitte.takeLast(n)) return mitte.dropLast(n)
        }
        return mitte
    }
}

/** Ergebnis eines Tipps auf "Seite lesen". */
enum class Lesung { GELESEN, NICHTS_NEUES, FALSCHE_APP, NICHT_FREIGEGEBEN, ABGELAUFEN, VOLL }

/** Ein laufender Auftrag: genau eine App, begrenzte Zeit, begrenzte Menge. Haelt den Text nur im Speicher. */
class NachsehenAuftrag(val paket: String, val appName: String, private val beginnMs: Long) {

    private val seitenTexte = mutableListOf<String>()
    private var letzteSeite: List<String> = emptyList()

    val seiten: Int get() = seitenTexte.size
    var zeichen = 0
        private set

    fun abgelaufen(jetztMs: Long): Boolean = jetztMs < beginnMs || jetztMs - beginnMs >= DAUER_MS

    /** [fensterPaket] ist die App, deren Fenster wirklich zu sehen ist; [lesen] laeuft erst nach allen Pruefungen. */
    fun seiteLesen(
        fensterPaket: String?,
        freigegeben: Set<String>,
        jetztMs: Long,
        lesen: () -> List<String>,
    ): Lesung {
        if (abgelaufen(jetztMs)) return Lesung.ABGELAUFEN
        if (!NachsehenRegel.erlaubt(paket, freigegeben)) return Lesung.NICHT_FREIGEGEBEN
        if (fensterPaket != paket) return Lesung.FALSCHE_APP
        if (seiten >= MAX_SEITEN || zeichen >= MAX_ZEICHEN) return Lesung.VOLL
        val seite = lesen()
        val neu = NachsehenRegel.neues(letzteSeite, seite)
        if (seite.isNotEmpty()) letzteSeite = seite
        if (neu.isEmpty()) return Lesung.NICHTS_NEUES
        val text = neu.joinToString("\n").take(MAX_ZEICHEN - zeichen)
        seitenTexte += text
        zeichen += text.length
        return Lesung.GELESEN
    }

    fun text(): String = seitenTexte.withIndex().joinToString("\n\n") { (i, t) -> "[Seite ${i + 1}]\n$t" }

    companion object {
        const val DAUER_MS = 5L * 60L * 1000L
        const val MAX_SEITEN = 30
        /** Passt samt Rahmen und eigener Frage in eine Chatnachricht (Grenze 10.000). */
        const val MAX_ZEICHEN = 8_000
    }
}

/** [begriff] steht nur bei einer selbst ausgefuehrten Suche; dann fragt die Seite Orbi gleich danach. */
data class Gelesen(val appName: String, val text: String, val begriff: String? = null)

/** Fertiger Text bis zur Abholung durch die Seite: einmal abholbar, hoechstens zehn Minuten, nur im Speicher. */
class NachsehenAblage {
    private var inhalt: Gelesen? = null
    private var seitMs = 0L

    @Synchronized
    fun ablegen(gelesen: Gelesen, jetztMs: Long) {
        inhalt = gelesen
        seitMs = jetztMs
    }

    @Synchronized
    fun abholen(jetztMs: Long): Gelesen? {
        val da = inhalt
        inhalt = null
        return da?.takeIf { jetztMs >= seitMs && jetztMs - seitMs < HALTBAR_MS }
    }

    @Synchronized
    fun leeren() {
        inhalt = null
    }

    companion object {
        const val HALTBAR_MS = 10L * 60L * 1000L
    }
}
