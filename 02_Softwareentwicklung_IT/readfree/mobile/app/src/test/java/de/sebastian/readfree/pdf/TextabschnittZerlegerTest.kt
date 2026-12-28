package de.sebastian.readfree.pdf

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class TextabschnittZerlegerTest {

    @Test
    fun normalisiereText_entferntWeicheTrennstricheUndNormalisiertLeerzeichenUndZeilenenden() {
        val roh = "  Ü\u00ADber\u00A0große\t\tBäume\r\nund   Straße\r  "
        val normalisiert = TextabschnittZerleger.normalisiereText(roh)
        assertEquals("Über große Bäume\nund Straße", normalisiert)
    }

    @Test
    fun zerlegeSeiten_erkenntAbsaetzeUeberLeerzeilenUndIgnoriertLeereAbsaetze() {
        val seite = RohSeite(
            seitennummer = 1,
            text = "\r\n  Erster Absatz mit ä, ö, ü und ß.\r\n  Zweite Zeile im selben Absatz.\r\n\r\n   \r\n\r\nZweiter\u00A0Absatz\u00ADteil.\r\n\r\n"
        )

        val abschnitte = TextabschnittZerleger.zerlegeSeiten(listOf(seite))

        assertEquals(2, abschnitte.size)
        assertEquals(1, abschnitte[0].seite)
        assertEquals(1, abschnitte[0].absatzIndex)
        assertEquals("Erster Absatz mit ä, ö, ü und ß. Zweite Zeile im selben Absatz.", abschnitte[0].text)

        assertEquals(1, abschnitte[1].seite)
        assertEquals(2, abschnitte[1].absatzIndex)
        assertEquals("Zweiter Absatzteil.", abschnitte[1].text)
    }

    @Test
    fun berechneAbschnittId_hatExaktesFormatUndIstDeterministisch() {
        val seite = RohSeite(1, "Ein deutscher Beispielsatz mit Umlauten: äöüß.")
        val lauf1 = TextabschnittZerleger.zerlegeSeiten(listOf(seite))
        val lauf2 = TextabschnittZerleger.zerlegeSeiten(listOf(seite))

        assertEquals(1, lauf1.size)
        val id1 = lauf1[0].id
        val id2 = lauf2[0].id

        assertTrue(
            "Erwartetes ID-Format ^s\\d+-a\\d+-[0-9a-f]{8}$, war aber: $id1",
            Regex("^s\\d+-a\\d+-[0-9a-f]{8}$").matches(id1)
        )
        assertTrue(id1.startsWith("s1-a1-"))
        assertEquals(id1, id2)
    }

    @Test
    fun identischerTextInZweiAbsaetzenAufDerselbenSeite_bekommtUnterschiedlicheIds() {
        val seite = RohSeite(
            seitennummer = 1,
            text = "Wiederholter Absatz.\n\nWiederholter Absatz."
        )

        val abschnitte = TextabschnittZerleger.zerlegeSeiten(listOf(seite))

        assertEquals(2, abschnitte.size)
        assertTrue(abschnitte[0].id.startsWith("s1-a1-"))
        assertTrue(abschnitte[1].id.startsWith("s1-a2-"))
        assertNotEquals(abschnitte[0].id, abschnitte[1].id)
    }
}
