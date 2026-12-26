package de.sebastian.readfree.pdf

import androidx.test.core.app.ApplicationProvider
import de.sebastian.readfree.ui.LeseZustand
import de.sebastian.readfree.ui.PdfImportKoordinator
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FilterInputStream
import java.io.IOException
import java.io.InputStream

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class PdfImportKoordinatorTest {

    @Rule
    @JvmField
    val tempOrdner = TemporaryFolder()

    private lateinit var cacheOrdner: File
    private lateinit var cacheKopie: PdfCacheKopie
    private lateinit var pdfBoxQuelle: PdfBoxTextQuelle
    private lateinit var koordinator: PdfImportKoordinator

    @Before
    fun einrichten() {
        cacheOrdner = tempOrdner.newFolder("cache")
        cacheKopie = PdfCacheKopie(cacheOrdner)
        pdfBoxQuelle = PdfBoxTextQuelle().apply {
            initialisiere(ApplicationProvider.getApplicationContext())
        }
        koordinator = PdfImportKoordinator(cacheKopie, PdfTextImport(pdfBoxQuelle))
    }

    private fun oeffneTestPdfStream(dateiname: String): InputStream {
        return javaClass.classLoader!!.getResourceAsStream("pdf/$dateiname")
            ?: throw IllegalStateException("Test-Ressource pdf/$dateiname nicht gefunden")
    }

    private fun cacheIstLeer(): Boolean {
        return cacheOrdner.walkTopDown().none { it.isFile }
    }

    @Test
    fun verarbeiteStream_beispielNormalLiefertInhaltUndBereinigtCache() {
        val zustand = oeffneTestPdfStream("beispiel_normal.pdf").use { stream ->
            koordinator.verarbeiteStream("beispiel_normal.pdf", stream)
        }

        assertTrue("Erwartet Inhalt, war: $zustand", zustand is LeseZustand.Inhalt)
        val inhalt = zustand as LeseZustand.Inhalt
        assertEquals("beispiel_normal.pdf", inhalt.dateiname)
        assertEquals(2, inhalt.seitenAnzahl)
        assertEquals(4, inhalt.abschnitte.size)
        assertFalse(inhalt.grosseDateiHinweis)
        assertTrue(inhalt.abschnitte.any { it.text.contains("ä, ö, ü und ß") })
        assertTrue("Cache-Ordner muss nach Import leer sein", cacheIstLeer())
    }

    @Test
    fun verarbeiteStream_beispielKaputtLiefertFehlerUndBereinigtCache() {
        val zustand = oeffneTestPdfStream("beispiel_kaputt.pdf").use { stream ->
            koordinator.verarbeiteStream("beispiel_kaputt.pdf", stream)
        }

        assertTrue("Erwartet Fehler, war: $zustand", zustand is LeseZustand.Fehler)
        assertEquals(
            ImportFehler.Beschaedigt().meldung,
            (zustand as LeseZustand.Fehler).meldung
        )
        assertTrue("Cache-Ordner muss nach Fehler leer sein", cacheIstLeer())
    }

    @Test
    fun verarbeiteStream_beispielPasswortLiefertFehlerUndBereinigtCache() {
        val zustand = oeffneTestPdfStream("beispiel_passwort.pdf").use { stream ->
            koordinator.verarbeiteStream("beispiel_passwort.pdf", stream)
        }

        assertEquals(
            LeseZustand.Fehler("beispiel_passwort.pdf", ImportFehler.Passwortgeschuetzt.meldung),
            zustand
        )
        assertTrue("Cache-Ordner muss nach Passwortfehler leer sein", cacheIstLeer())
    }

    @Test
    fun verarbeiteStream_beispielScanOhneTextLiefertFehlerUndBereinigtCache() {
        val zustand = oeffneTestPdfStream("beispiel_scan_ohne_text.pdf").use { stream ->
            koordinator.verarbeiteStream("beispiel_scan_ohne_text.pdf", stream)
        }

        assertEquals(
            LeseZustand.Fehler("beispiel_scan_ohne_text.pdf", ImportFehler.KeinLesbarerText.meldung),
            zustand
        )
        assertTrue("Cache-Ordner muss nach Scan-Fehler leer sein", cacheIstLeer())
    }

    @Test
    fun verarbeiteStream_ueberMaxBytesLiefertLimitFehlerUndBereinigtCache() {
        val strikterKoordinator = PdfImportKoordinator(
            cacheKopie = PdfCacheKopie(cacheOrdner, warnSchwelleBytes = 64L, maxBytes = 128L),
            pdfImport = PdfTextImport(pdfBoxQuelle)
        )

        val zustand = strikterKoordinator.verarbeiteStream(
            "riesig.pdf",
            ByteArrayInputStream(ByteArray(512) { 0x25 })
        )

        assertTrue("Erwartet Fehler, war: $zustand", zustand is LeseZustand.Fehler)
        val fehler = zustand as LeseZustand.Fehler
        assertEquals(ImportFehler.ZuGross(1).meldung, fehler.meldung)
        assertTrue("Cache-Ordner muss nach Limit-Abbruch leer sein", cacheIstLeer())
    }

    @Test
    fun verarbeiteStream_outOfMemoryErrorInQuelleLiefertSpeicherMangelUndBereinigtCache() {
        val oomKoordinator = PdfImportKoordinator(
            cacheKopie = cacheKopie,
            pdfImport = PdfTextImport { throw OutOfMemoryError("Zu wenig RAM") }
        )

        val zustand = oeffneTestPdfStream("beispiel_normal.pdf").use { stream ->
            oomKoordinator.verarbeiteStream("beispiel_normal.pdf", stream)
        }

        assertEquals(
            LeseZustand.Fehler("beispiel_normal.pdf", ImportFehler.SpeicherMangel.meldung),
            zustand
        )
        assertTrue("Cache-Ordner muss nach OOM leer sein", cacheIstLeer())
    }

    @Test
    fun verarbeiteStream_ioExceptionBeimCloseLiefertFehlerUndBereinigtCache() {
        val streamMitCloseFehler = object : FilterInputStream(oeffneTestPdfStream("beispiel_normal.pdf")) {
            override fun close() {
                try {
                    super.close()
                } finally {
                    throw IOException("Close fehlgeschlagen")
                }
            }
        }

        val zustand = koordinator.verarbeiteStream("beispiel_normal.pdf", streamMitCloseFehler)

        assertTrue("Erwartet Fehler, war: $zustand", zustand is LeseZustand.Fehler)
        val fehler = zustand as LeseZustand.Fehler
        assertEquals("beispiel_normal.pdf", fehler.dateiname)
        assertEquals(ImportFehler.Lesefehler().meldung, fehler.meldung)
        assertTrue("Cache-Ordner muss trotz close()-IOException leer sein", cacheIstLeer())
    }
}
