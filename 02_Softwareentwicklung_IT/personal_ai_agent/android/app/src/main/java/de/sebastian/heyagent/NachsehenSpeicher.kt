package de.sebastian.heyagent

import android.content.Context
import java.text.DateFormat
import java.util.Date

/** Freigegebene Apps und Protokoll, nur auf diesem Geraet. Die Seite kommt hier nicht heran. */
class NachsehenSpeicher(ctx: Context) {

    private val ablage = ctx.applicationContext.getSharedPreferences("handy_nachsehen", Context.MODE_PRIVATE)

    fun freigegeben(): Set<String> =
        ablage.getStringSet(APPS, emptySet()).orEmpty().filterNot(NachsehenRegel::gesperrt).toSet()

    fun freigeben(pakete: Set<String>) {
        ablage.edit().putStringSet(APPS, pakete.filterNot(NachsehenRegel::gesperrt).toSet()).apply()
    }

    /** Einmalige Zustimmung, dass die App in freigegebenen Apps selbst sucht. */
    var suchenErlaubt: Boolean
        get() = ablage.getBoolean(SUCHEN, false)
        set(wert) = ablage.edit().putBoolean(SUCHEN, wert).apply()

    fun protokoll(): List<String> = ablage.getString(PROTOKOLL, "").orEmpty().lines().filter { it.isNotBlank() }

    /** Nur Zeit, Paket und Mengen, nie Inhalt. */
    fun protokollieren(paket: String, seiten: Int, zeichen: Int, ausgang: String) {
        val zeit = DateFormat.getDateTimeInstance(DateFormat.SHORT, DateFormat.SHORT).format(Date())
        val zeile = "$zeit · $paket · $seiten Seiten, $zeichen Zeichen · $ausgang"
        ablage.edit().putString(PROTOKOLL, (listOf(zeile) + protokoll()).take(MAX_EINTRAEGE).joinToString("\n")).apply()
    }

    private companion object {
        const val APPS = "apps"
        const val SUCHEN = "suchen_erlaubt"
        const val PROTOKOLL = "protokoll"
        const val MAX_EINTRAEGE = 50
    }
}
