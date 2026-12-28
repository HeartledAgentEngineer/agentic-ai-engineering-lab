package de.sebastian.readfree.pdf

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File

class PdfTextImportTest {

    @Rule
    @JvmField
    val tempOrdner = TemporaryFolder()

    private fun erzeugeDatei(name: String = "test.pdf", inhalt: ByteArray = "%PDF-1.4".toByteArray()): File {
        val datei = tempOrdner.newFile(name)
        datei.writeBytes(inhalt)
        return datei
    }

    @Test
    fun importiere_mehrseitigesDokumentLiefertSeitenAnzahlAbschnitteUndStabileIds() {
        val datei = erzeugeDatei("dokument.pdf")
        val quelle = PdfTextQuelle {
            RohExtraktion.Erfolg(
                listOf(
                    RohSeite(1, "Erste Seite, erster Absatz.\n\nErste Seite, zweiter Absatz."),
                    RohSeite(2, "Zweite Seite mit ä, ö, ü und ß.")
                )
            )
        }
        val importer = PdfTextImport(quelle)

        val ergebnis1 = importer.importiere(datei)
        val ergebnis2 = importer.importiere(datei)

        assertTrue(ergebnis1 is ImportErgebnis.Erfolg)
        assertTrue(ergebnis2 is ImportErgebnis.Erfolg)
        val erfolg1 = ergebnis1 as ImportErgebnis.Erfolg
        val erfolg2 = ergebnis2 as ImportErgebnis.Erfolg

        assertEquals(2, erfolg1.seitenAnzahl)
        assertEquals(3, erfolg1.abschnitte.size)
        assertEquals(erfolg1.abschnitte.map { it.id }, erfolg2.abschnitte.map { it.id })
        assertEquals(1, erfolg1.abschnitte[0].seite)
        assertEquals(1, erfolg1.abschnitte[0].absatzIndex)
        assertEquals(1, erfolg1.abschnitte[1].seite)
        assertEquals(2, erfolg1.abschnitte[1].absatzIndex)
        assertEquals(2, erfolg1.abschnitte[2].seite)
        assertEquals(1, erfolg1.abschnitte[2].absatzIndex)
    }

    @Test
    fun importiere_nichtExistierendeDateiLiefertLesefehler() {
        val nichtVorhanden = File(tempOrdner.root, "gibt_es_nicht.pdf")
        val importer = PdfTextImport { RohExtraktion.Erfolg(emptyList()) }

        val ergebnis = importer.importiere(nichtVorhanden)

        assertTrue(ergebnis is ImportErgebnis.Fehler)
        assertTrue((ergebnis as ImportErgebnis.Fehler).fehler is ImportFehler.Lesefehler)
    }

    @Test
    fun importiere_leereNullByteDateiLiefertLeer() {
        val leereDatei = erzeugeDatei("beispiel_leer.pdf", ByteArray(0))
        val importer = PdfTextImport {
            throw AssertionError("Quelle darf bei 0-Byte-Datei nicht aufgerufen werden")
        }

        val ergebnis = importer.importiere(leereDatei)

        assertEquals(ImportErgebnis.Fehler(ImportFehler.Leer), ergebnis)
    }

    @Test
    fun importiere_quelleLiefertNullSeitenLiefertLeer() {
        val datei = erzeugeDatei("keine_seiten.pdf")
        val importer = PdfTextImport { RohExtraktion.Erfolg(emptyList()) }

        val ergebnis = importer.importiere(datei)

        assertEquals(ImportErgebnis.Fehler(ImportFehler.Leer), ergebnis)
    }

    @Test
    fun importiere_quelleLiefertNurLeerzeichenLiefertKeinLesbarerText() {
        val datei = erzeugeDatei("scan.pdf")
        val importer = PdfTextImport {
            RohExtraktion.Erfolg(
                listOf(
                    RohSeite(1, "   \r\n\t\u00A0\n  "),
                    RohSeite(2, "\n\n")
                )
            )
        }

        val ergebnis = importer.importiere(datei)

        assertEquals(ImportErgebnis.Fehler(ImportFehler.KeinLesbarerText), ergebnis)
    }

    @Test
    fun importiere_quelleLiefertFehlerWerdenSauberDurchgereicht() {
        val datei = erzeugeDatei("fehler.pdf")
        val fehlerFaelle = listOf(
            ImportFehler.Passwortgeschuetzt,
            ImportFehler.Beschaedigt("Kopfzeile fehlt"),
            ImportFehler.Lesefehler("Zugriff verweigert")
        )

        for (erwarteterFehler in fehlerFaelle) {
            val importer = PdfTextImport { RohExtraktion.Fehler(erwarteterFehler) }
            val ergebnis = importer.importiere(datei)
            assertEquals(ImportErgebnis.Fehler(erwarteterFehler), ergebnis)
        }
    }
}
