package de.sebastian.heyagent

/** Eine eingegangene Nachricht aus einer WhatsApp-Benachrichtigung. */
data class Meldung(val chat: String, val von: String, val text: String, val zeitMs: Long)

/** Kurzer Bestand neuer Nachrichten (Issue #519): nur im Arbeitsspeicher, begrenzt und verfallend. */
class MeldungenBestand {
    private val alle = LinkedHashSet<Meldung>()

    /** Android zeigt dieselbe Nachricht mehrfach; true nur, wenn etwas Neues dabei war. */
    @Synchronized
    fun dazu(neue: List<Meldung>, jetztMs: Long): Boolean {
        val geaendert = neue.map { it.copy(chat = it.chat.take(200), von = it.von.take(200), text = it.text.take(4000)) }
            .filter { it.text.isNotBlank() && it.zeitMs in (jetztMs - HALTBAR_MS)..(jetztMs + 60_000) }
            .fold(false) { neu, m -> alle.add(m) || neu }
        aufraeumen(jetztMs)
        return geaendert
    }

    @Synchronized
    fun stand(jetztMs: Long): List<Meldung> {
        aufraeumen(jetztMs)
        return alle.sortedBy { it.zeitMs }
    }

    @Synchronized
    fun leeren() = alle.clear()

    private fun aufraeumen(jetztMs: Long) {
        alle.removeAll { it.zeitMs < jetztMs - HALTBAR_MS }
        if (alle.size > HOECHSTENS) alle.removeAll(alle.sortedBy { it.zeitMs }.take(alle.size - HOECHSTENS).toSet())
    }

    companion object {
        const val HALTBAR_MS = 12 * 3_600_000L
        const val HOECHSTENS = 200
        private val ANZAHL = Regex("""\s*\(\d+ \p{L}+\)$""")

        /** WhatsApp haengt an Gruppennamen die Zahl der offenen Nachrichten an, zum Beispiel "Chor (3 Nachrichten)". */
        fun gruppenname(titel: String?): String? = titel?.replace(ANZAHL, "")?.trim()?.takeIf { it.isNotEmpty() }

        val PAKETE = setOf("com.whatsapp", "com.whatsapp.w4b")
    }
}
