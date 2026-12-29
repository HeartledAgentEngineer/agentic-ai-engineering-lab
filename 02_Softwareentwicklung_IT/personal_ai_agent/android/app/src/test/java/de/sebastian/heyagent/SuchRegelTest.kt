package de.sebastian.heyagent

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Selbst suchen (Issue #65, Stufe 1b), nur erfundene Oberflaechen. */
class SuchRegelTest {

    private val feld = SuchElement(id = "x:id/search_input", editierbar = true)

    @Test
    fun nurEinErkanntesSuchfeldWirdBeschrieben() {
        assertTrue(SuchRegel.istSuchfeld(feld, SuchApp.SIGNAL))
        assertTrue(SuchRegel.istSuchfeld(SuchElement(hinweis = "Suchen", editierbar = true), SuchApp.TELEGRAM))
        listOf(
            SuchElement(hinweis = "Nachricht", editierbar = true),
            SuchElement(id = "x:id/entry", text = "suche ich", editierbar = true),
            feld.copy(geheim = true), feld.copy(sichtbar = false), feld.copy(editierbar = false),
        ).forEach { assertFalse("$it", SuchRegel.istSuchfeld(it, SuchApp.SIGNAL)) }
    }

    @Test
    fun beiYoutubeZaehltNurDerVerlauf() {
        assertFalse(SuchRegel.istSuchfeld(feld.copy(hinweis = "YouTube durchsuchen"), SuchApp.YOUTUBE))
        assertFalse(SuchRegel.istSuchknopf(SuchElement(beschreibung = "Suche"), SuchApp.YOUTUBE))
        assertTrue(SuchRegel.istSuchfeld(feld.copy(hinweis = "Wiedergabeverlauf durchsuchen"), SuchApp.YOUTUBE))
        assertTrue(SuchRegel.istSuchknopf(SuchElement(text = "Wiedergabeverlauf durchsuchen"), SuchApp.YOUTUBE))
    }

    @Test
    fun suchknopfJaSendenUndAnrufenNie() {
        listOf(
            SuchElement(beschreibung = "Suche", oben = true), SuchElement(id = "x:id/my_search_bar", oben = true),
            SuchElement(id = "x:id/my_search_bar", text = "Frag Meta AI oder suche", oben = true, inListe = true),
        ).forEach { assertTrue("$it", SuchRegel.istSuchknopf(it, SuchApp.WHATSAPP)) }
        listOf(
            SuchElement(beschreibung = "Senden"), SuchElement(id = "x:id/search_clear"),
            SuchElement(id = "x:id/research_button"),
            SuchElement(beschreibung = "Sprachsuche"), SuchElement(text = "Ich suche dich morgen auf"),
            SuchElement(id = "x:id/search", beschreibung = "Anrufen"), SuchElement(text = "Chat"),
        ).forEach { assertFalse("$it", SuchRegel.istSuchknopf(it.copy(oben = true), SuchApp.WHATSAPP)) }
    }

    @Test
    fun fremderTextBestimmtNieDasZiel() {
        listOf(
            SuchElement(text = "Suchen", oben = true), SuchElement(text = "Wohnung suchen", oben = true),
            SuchElement(beschreibung = "Suchen", oben = true, inListe = true), SuchElement(beschreibung = "Suchen"),
            SuchElement(id = "x:id/search_web_button", oben = true),
        ).forEach { assertFalse("$it", SuchRegel.istSuchknopf(it, SuchApp.TELEGRAM)) }
        assertFalse(SuchRegel.istSuchknopf(SuchElement(text = "Mein Suchverlauf: search history erklaert"), SuchApp.YOUTUBE))
    }

    @Test
    fun gesperrterRahmenUmEinSuchsymbolSperrtDenTipp() {
        val symbol = SuchElement(id = "x:id/search_icon", oben = true)
        assertTrue(SuchRegel.istSuchknopf(symbol, SuchApp.SIGNAL, listOf(symbol, SuchElement(id = "x:id/toolbar"))))
        listOf(SuchElement(id = "x:id/voice_search_btn"), SuchElement(beschreibung = "Suchverlauf löschen"), SuchElement(beschreibung = "Anrufen"))
            .forEach { assertFalse("$it", SuchRegel.istSuchknopf(symbol, SuchApp.SIGNAL, listOf(symbol, it))) }
    }

    @Test
    fun entwurfWirdErkannt() {
        assertTrue(SuchRegel.istEntwurf(SuchElement(text = "Hallo", hinweis = "Nachricht", editierbar = true)))
        assertFalse(SuchRegel.istEntwurf(SuchElement(text = "Nachricht", hinweis = "Nachricht", editierbar = true)))
    }

    @Test
    fun eingabetasteNieInMessengern() {
        assertEquals(listOf(SuchApp.YOUTUBE), SuchApp.entries.filter { it.eingabetaste })
        SuchApp.entries.forEach { assertFalse(it.name, NachsehenRegel.gesperrt(it.paket)) }
        assertNull(SuchApp.zu("com.example.bank"))
    }

    @Test
    fun begriffWirdEinzeiligUndKurz() {
        assertEquals("a b", SuchRegel.begriff(" a\n b "))
        assertNull(SuchRegel.begriff(" \n"))
        assertEquals(SuchRegel.MAX_BEGRIFF, SuchRegel.begriff("x".repeat(500))?.length)
    }

    @Test
    fun imChatWirdNieGetipptSondernZurueckgegangen() {
        assertTrue(SuchRegel.istAnderesFeld(SuchElement(hinweis = "Nachricht", editierbar = true), SuchApp.SIGNAL))
        assertFalse(SuchRegel.istAnderesFeld(feld, SuchApp.SIGNAL))
        val s = lauf(SuchApp.TELEGRAM) { Sicht(true, knopf = true, imChat = true) }
        assertFalse(Schritt.KNOPF in s)
        assertTrue(Schritt.ZURUECK in s)
    }

    private fun lauf(app: SuchApp, sicht: (List<Schritt>) -> Sicht): List<Schritt> {
        val ablauf = SuchAblauf(app)
        val schritte = mutableListOf<Schritt>()
        while (schritte.size < 200) {
            schritte += ablauf.naechster(sicht(schritte))
            if (schritte.last() in setOf(Schritt.FERTIG, Schritt.KEIN_FENSTER, Schritt.KEIN_SUCHFELD)) return schritte
        }
        throw AssertionError("endet nicht")
    }

    @Test
    fun knopfDannEingebenDannBegrenztLesen() {
        val s = lauf(SuchApp.SIGNAL) { Sicht(true, feld = Schritt.KNOPF in it, knopf = true) }.filter { it != Schritt.WARTEN }
        assertEquals(listOf(Schritt.KNOPF, Schritt.EINGEBEN) + List(SuchAblauf.MAX_SEITEN) { Schritt.LESEN } + Schritt.FERTIG, s)
    }

    @Test
    fun ausEinemChatZurueckAberNieMitEntwurfOderInYoutube() {
        assertEquals(2, lauf(SuchApp.SIGNAL) { Sicht(true) }.count { it == Schritt.ZURUECK })
        assertEquals(0, lauf(SuchApp.SIGNAL) { Sicht(true, entwurf = true) }.count { it == Schritt.ZURUECK })
        assertEquals(0, lauf(SuchApp.YOUTUBE) { Sicht(true) }.count { it == Schritt.ZURUECK })
        assertEquals(Schritt.KEIN_FENSTER, lauf(SuchApp.SIGNAL) { Sicht(false) }.last())
    }

    @Test
    fun keineTeilwoerterUndKeineGesperrtenFelder() {
        for (hinweis in listOf("Nachricht an Besucher", "Research", "Suche löschen", "Suchen und senden")) {
            assertFalse(SuchRegel.istSuchfeld(SuchElement(hinweis = hinweis, editierbar = true), SuchApp.SIGNAL))
        }
        assertFalse(SuchRegel.istSuchfeld(feld.copy(id = "x:id/research_input"), SuchApp.SIGNAL))
        assertFalse(SuchRegel.istSuchfeld(feld.copy(hinweis = "History"), SuchApp.YOUTUBE))
    }

    @Test
    fun nurEinSichtbaresEingabefeld() {
        val nachricht = SuchElement(hinweis = "Nachricht", editierbar = true)
        assertNull(SuchRegel.eindeutigesFeld(listOf(feld, nachricht), SuchApp.SIGNAL))
        assertNull(SuchRegel.eindeutigesFeld(listOf(feld, feld), SuchApp.SIGNAL))
        assertEquals(1, SuchRegel.eindeutigesFeld(listOf(nachricht.copy(sichtbar = false), feld), SuchApp.SIGNAL))
    }
}
