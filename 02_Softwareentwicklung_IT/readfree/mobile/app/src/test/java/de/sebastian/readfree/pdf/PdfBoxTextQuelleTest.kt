package de.sebastian.readfree.pdf

import androidx.test.core.app.ApplicationProvider
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.File

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class PdfBoxTextQuelleTest {

    @Rule
    @JvmField
    val tempOrdner = TemporaryFolder()

    private lateinit var quelle: PdfBoxTextQuelle
    private lateinit var importer: PdfTextImport

    @Before
    fun einrichten() {
        quelle = PdfBoxTextQuelle()
        quelle.initialisiere(ApplicationProvider.getApplicationContext())
        importer = PdfTextImport(quelle)
    }

    private fun ladeTestPdf(dateiname: String): File {
        val ziel = tempOrdner.newFile(dateiname)
        val strom = javaClass.classLoader!!.getResourceAsStream("pdf/$dateiname")
            ?: throw IllegalStateException("Test-Ressource pdf/$dateiname nicht gefunden")
        strom.use { input ->
            ziel.outputStream().use { output ->
                input.copyTo(output)
            }
        }
        return ziel
    }

    @Test
    fun importiere_beispielNormalLiefertZweiSeitenDeutscheAbsaetzeUndStabileIds() {
        val datei = ladeTestPdf("beispiel_normal.pdf")

        val ergebnis1 = importer.importiere(datei)
        val ergebnis2 = importer.importiere(datei)

        assertTrue("Erwartet Erfolg, war: $ergebnis1", ergebnis1 is ImportErgebnis.Erfolg)
        assertTrue(ergebnis2 is ImportErgebnis.Erfolg)
        val erfolg1 = ergebnis1 as ImportErgebnis.Erfolg
        val erfolg2 = ergebnis2 as ImportErgebnis.Erfolg

        assertEquals(2, erfolg1.seitenAnzahl)

        val seite1 = erfolg1.abschnitte.filter { it.seite == 1 }
        val seite2 = erfolg1.abschnitte.filter { it.seite == 2 }
        assertEquals("Seite 1 muss genau 2 getrennte Absätze liefern: $seite1", 2, seite1.size)
        assertEquals("Seite 2 muss genau 2 getrennte Absätze liefern: $seite2", 2, seite2.size)

        assertTrue(seite1[0].id.startsWith("s1-a1-"))
        assertTrue(seite1[1].id.startsWith("s1-a2-"))
        assertTrue(seite2[0].id.startsWith("s2-a1-"))
        assertTrue(seite2[1].id.startsWith("s2-a2-"))

        assertEquals(
            "Willkommen bei readFREE Mobile. Diese Anwendung zerlegt deutsche Dokumente in übersichtliche Absätze.",
            seite1[0].text
        )
        assertEquals(
            "Besondere Zeichen wie ä, ö, ü und ß müssen bei der Textextraktion zuverlässig und ohne Verfälschung erhalten bleiben.",
            seite1[1].text
        )
        assertEquals(
            "Auf der zweiten Seite folgen weitere Hinweise zur klaren Darstellung. Größere Abstände trennen einzelne Sinnabschnitte sauber voneinander.",
            seite2[0].text
        )
        assertEquals(
            "Jeder Absatz erhält eine stabile Kennung für Lesezeichen und Fortschritt.",
            seite2[1].text
        )

        assertEquals(erfolg1.abschnitte.map { it.id }, erfolg2.abschnitte.map { it.id })
    }

    @Test
    fun importiere_beispielLeerLiefertLeer() {
        val datei = ladeTestPdf("beispiel_leer.pdf")

        val ergebnis = importer.importiere(datei)

        assertEquals(ImportErgebnis.Fehler(ImportFehler.Leer), ergebnis)
    }

    @Test
    fun importiere_beispielKaputtLiefertBeschaedigt() {
        val datei = ladeTestPdf("beispiel_kaputt.pdf")

        val ergebnis = importer.importiere(datei)

        assertTrue("Erwartet Fehler, war: $ergebnis", ergebnis is ImportErgebnis.Fehler)
        assertTrue(
            "Erwartet Beschaedigt, war: ${(ergebnis as ImportErgebnis.Fehler).fehler}",
            ergebnis.fehler is ImportFehler.Beschaedigt
        )
    }

    @Test
    fun importiere_beispielPasswortLiefertPasswortgeschuetzt() {
        val datei = ladeTestPdf("beispiel_passwort.pdf")

        val ergebnis = importer.importiere(datei)

        assertEquals(ImportErgebnis.Fehler(ImportFehler.Passwortgeschuetzt), ergebnis)
    }

    @Test
    fun importiere_beispielScanOhneTextLiefertKeinLesbarerText() {
        val datei = ladeTestPdf("beispiel_scan_ohne_text.pdf")

        val ergebnis = importer.importiere(datei)

        assertEquals(ImportErgebnis.Fehler(ImportFehler.KeinLesbarerText), ergebnis)
    }
}
