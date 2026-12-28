package de.sebastian.heyagent

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Reine JVM-Tests zu "Am Handy nachsehen" (Issue #65), nur erfundene Texte. */
class NachsehenRegelTest {

    private val messenger = "org.example.messenger"
    private val frei = setOf(messenger)

    private fun blatt(text: String?, beschreibung: String? = null) = LeseKnoten(text, beschreibung)
    private fun ast(vararg k: LeseKnoten, text: String? = null, beschreibung: String? = null) =
        LeseKnoten(text, beschreibung, kinder = { k.asSequence() })

    @Test
    fun heikleAppsSindFestGesperrt() {
        listOf(
            "com.android.settings", "com.android.systemui", "com.termux", "com.termux.api", "de.sebastian.heyagent",
            "com.paypal.android.p2pmobile", "com.example.meinebank", "com.starfinanz.smob.android.sfinanzstatus",
            "com.google.android.apps.authenticator2", "com.x8bit.bitwarden", "de.number26.android", "android", "", " ",
            "Com.Example.BANK",
        ).forEach { assertTrue(it, NachsehenRegel.gesperrt(it)) }
        listOf(
            "com.whatsapp", "org.thoughtcrime.securesms", "com.google.android.youtube", "com.facebook.katana",
            "com.instagram.android", "com.spotify.music", "com.android.chrome", messenger,
        ).forEach { assertFalse(it, NachsehenRegel.gesperrt(it)) }
    }

    @Test
    fun ohneFreigabeOderGesperrtWirdNichtsGelesen() {
        assertFalse(NachsehenRegel.erlaubt(messenger, emptySet()))
        assertFalse(NachsehenRegel.erlaubt("com.android.settings", setOf("com.android.settings")))
        assertTrue(NachsehenRegel.erlaubt(messenger, frei))
    }

    @Test
    fun passwortUndEingabefelderFallenSamtInhaltWeg() {
        val geheim = LeseKnoten("geheim", null, geheim = true, kinder = { sequenceOf(blatt("auch geheim")) })
        val eingabe = LeseKnoten("Entwurf", null, editierbar = true, kinder = { sequenceOf(blatt("Entwurf 2")) })
        val verdeckt = LeseKnoten("verdeckt", null, sichtbar = false)
        assertEquals(listOf("Hallo"), NachsehenRegel.zeilen(ast(geheim, eingabe, verdeckt, blatt("Hallo"))))
    }

    @Test
    fun beschreibungZaehltNurOhneText() {
        val baum = ast(blatt("Text", "doppelt"), blatt(null, "Symbol"), beschreibung = "Rahmen")
        assertEquals(listOf("Text", "Symbol"), NachsehenRegel.zeilen(baum))
    }

    @Test(timeout = 20_000)
    fun endloserBaumBrichtAb() {
        fun endlos(): LeseKnoten = LeseKnoten("x", null, kinder = { generateSequence { endlos() } })
        assertTrue(NachsehenRegel.zeilen(endlos()).size <= NachsehenRegel.MAX_KNOTEN)
    }

    @Test
    fun beimBlaetternBleibtNurNeues() {
        val seite = listOf("Kopf", "a", "b", "c", "Fuss")
        assertEquals(seite, NachsehenRegel.neues(emptyList(), seite))
        assertEquals(emptyList<String>(), NachsehenRegel.neues(seite, seite))
        assertEquals(listOf("d"), NachsehenRegel.neues(seite, listOf("Kopf", "b", "c", "d", "Fuss")))
        assertEquals(listOf("z"), NachsehenRegel.neues(seite, listOf("Kopf", "z", "a", "b", "Fuss")))
        assertEquals(listOf("x", "y"), NachsehenRegel.neues(seite, listOf("Kopf", "x", "y", "Fuss")))
    }

    @Test
    fun auftragPrueftVorJedemLesen() {
        val a = NachsehenAuftrag(messenger, "Beispiel", 1000)
        val nie = { throw AssertionError("darf nicht lesen") }
        assertEquals(Lesung.FALSCHE_APP, a.seiteLesen("org.example.andere", frei, 2000, nie))
        assertEquals(Lesung.FALSCHE_APP, a.seiteLesen(null, frei, 2000, nie))
        assertEquals(Lesung.NICHT_FREIGEGEBEN, a.seiteLesen(messenger, emptySet(), 2000, nie))
        assertEquals(Lesung.ABGELAUFEN, a.seiteLesen(messenger, frei, 1000 + NachsehenAuftrag.DAUER_MS, nie))
        assertEquals(Lesung.ABGELAUFEN, a.seiteLesen(messenger, frei, 0, nie))
        assertEquals(0, a.seiten)
        assertEquals(Lesung.GELESEN, a.seiteLesen(messenger, frei, 2000) { listOf("Hallo", "Du") })
        assertEquals(Lesung.NICHTS_NEUES, a.seiteLesen(messenger, frei, 2000) { listOf("Hallo", "Du") })
        assertEquals("[Seite 1]\nHallo\nDu", a.text())
    }

    @Test
    fun mengeIstBegrenzt() {
        val voll = NachsehenAuftrag(messenger, "Beispiel", 0)
        assertEquals(Lesung.GELESEN, voll.seiteLesen(messenger, frei, 1) { listOf("x".repeat(NachsehenAuftrag.MAX_ZEICHEN + 5)) })
        assertEquals(NachsehenAuftrag.MAX_ZEICHEN, voll.zeichen)
        assertEquals(Lesung.VOLL, voll.seiteLesen(messenger, frei, 1) { listOf("y") })
        val viele = NachsehenAuftrag(messenger, "Beispiel", 0)
        repeat(NachsehenAuftrag.MAX_SEITEN) { i -> viele.seiteLesen(messenger, frei, 1) { listOf("Seite $i") } }
        assertEquals(Lesung.VOLL, viele.seiteLesen(messenger, frei, 1) { listOf("mehr") })
    }

    @Test
    fun ablageGibtNurEinmalUndNichtZuSpaet() {
        val ablage = NachsehenAblage()
        val text = Gelesen("Beispiel", "Hallo")
        ablage.ablegen(text, 0)
        assertEquals(text, ablage.abholen(1))
        assertNull(ablage.abholen(2))
        ablage.ablegen(text, 0)
        assertNull(ablage.abholen(NachsehenAblage.HALTBAR_MS))
        ablage.ablegen(text, 0)
        ablage.leeren()
        assertNull(ablage.abholen(1))
    }

    /** Waechter: Genau diese Aktionen, jede genau einmal (Stufe 1b, Suche). Jede weitere braucht einen eigenen Auftrag. */
    @Test
    fun dienstKannNurSuchenUndBlaettern() {
        val quelle = File("src/main/java/de/sebastian/heyagent/NachsehenDienst.kt").readText()
            .lines().filterNot { it.trimStart().startsWith("*") || it.trimStart().startsWith("/") }.joinToString("\n")
        val aktionen = Regex("perform(?:Global)?Action\\(([^,)]*)").findAll(quelle).map { it.groupValues[1].substringAfter("NodeInfo.") }
        assertEquals(
            listOf(
                "ACTION_CLICK", "GLOBAL_ACTION_BACK", "ACTION_FOCUS", "ACTION_SET_TEXT",
                "AccessibilityAction.ACTION_IME_ENTER.id", "ACTION_SCROLL_FORWARD",
            ),
            aktionen.toList(),
        )
        assertEquals(aktionen.count(), Regex("perform(Global)?Action").findAll(quelle).count())
        listOf("dispatchGesture", "takeScreenshot").forEach { assertFalse(it, quelle.contains(it)) }
        val einstellung = File("src/main/res/xml/nachsehen_dienst.xml").readText()
        assertTrue(einstellung.contains("canPerformGestures=\"false\""))
        assertFalse(einstellung.contains("canTakeScreenshot"))
    }
}
