package de.sebastian.readfree.ui

import androidx.test.core.app.ApplicationProvider
import de.sebastian.readfree.pdf.PdfBoxTextQuelle
import de.sebastian.readfree.pdf.PdfCacheKopie
import de.sebastian.readfree.pdf.PdfTextImport
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import java.io.InputStream
import java.util.concurrent.AbstractExecutorService
import java.util.concurrent.CountDownLatch
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class LeseViewModelTest {

    @Rule
    @JvmField
    val tempOrdner = TemporaryFolder()

    private class WarteschlangenExecutor : AbstractExecutorService() {
        val aufgaben = ArrayDeque<Runnable>()
        private var beendet = false

        override fun execute(command: Runnable) {
            aufgaben.addLast(command)
        }

        fun fuehreNaechsteAus() {
            aufgaben.removeFirst().run()
            shadowOf(android.os.Looper.getMainLooper()).idle()
        }

        override fun shutdown() {
            beendet = true
        }

        override fun shutdownNow(): MutableList<Runnable> {
            beendet = true
            val rest = aufgaben.toMutableList()
            aufgaben.clear()
            return rest
        }

        override fun isShutdown(): Boolean = beendet
        override fun isTerminated(): Boolean = beendet
        override fun awaitTermination(timeout: Long, unit: TimeUnit): Boolean = true
    }

    private lateinit var executor: WarteschlangenExecutor
    private lateinit var viewModel: LeseViewModel
    private lateinit var koordinator: PdfImportKoordinator

    @Before
    fun einrichten() {
        executor = WarteschlangenExecutor()
        viewModel = LeseViewModel(executor)
        val quelle = PdfBoxTextQuelle().apply {
            initialisiere(ApplicationProvider.getApplicationContext())
        }
        koordinator = PdfImportKoordinator(
            cacheKopie = PdfCacheKopie(tempOrdner.newFolder("cache")),
            pdfImport = PdfTextImport(quelle)
        )
    }

    private fun oeffneTestPdfStream(dateiname: String): InputStream {
        return javaClass.classLoader!!.getResourceAsStream("pdf/$dateiname")
            ?: throw IllegalStateException("Test-Ressource pdf/$dateiname nicht gefunden")
    }

    @Test
    fun ladePdfAusStream_ermitteltDateinameUndOeffnetStreamErstImExecutor() {
        val verlauf = mutableListOf<LeseZustand>()
        viewModel.zustand.observeForever { verlauf.add(it) }

        var nameErmittelt = false
        var streamGeoeffnet = false

        viewModel.ladePdfAusStream(
            ermittleDateiname = {
                nameErmittelt = true
                "bericht.pdf"
            },
            oeffneStream = {
                streamGeoeffnet = true
                oeffneTestPdfStream("beispiel_normal.pdf")
            },
            koordinator = koordinator
        )

        // Synchron darf weder Dateiname abgefragt noch Stream geöffnet werden (kein UI-Thread-ANR).
        assertFalse(nameErmittelt)
        assertFalse(streamGeoeffnet)
        assertEquals(LeseZustand.Laden(null), viewModel.aktuellerZustand)

        executor.fuehreNaechsteAus()

        assertTrue(nameErmittelt)
        assertTrue(streamGeoeffnet)
        assertEquals(
            listOf(
                LeseZustand.Leer,
                LeseZustand.Laden(null),
                LeseZustand.Laden("bericht.pdf")
            ),
            verlauf.take(3)
        )
        assertTrue(verlauf.last() is LeseZustand.Inhalt)
        val inhalt = verlauf.last() as LeseZustand.Inhalt
        assertEquals("bericht.pdf", inhalt.dateiname)
        assertEquals(2, inhalt.seitenAnzahl)
        assertEquals(4, inhalt.abschnitte.size)
    }

    @Test
    fun ladePdfAusStream_neuereGenerationVerwirftVeraltetesErgebnis() {
        viewModel.ladePdfAusStream(
            ermittleDateiname = { "alt.pdf" },
            oeffneStream = { oeffneTestPdfStream("beispiel_normal.pdf") },
            koordinator = koordinator
        )
        viewModel.ladePdfAusStream(
            ermittleDateiname = { "neu.pdf" },
            oeffneStream = { oeffneTestPdfStream("beispiel_normal.pdf") },
            koordinator = koordinator
        )

        // Veraltete Aufgabe 1 darf Zustand nicht mit "alt.pdf" überschreiben.
        executor.fuehreNaechsteAus()
        assertEquals(LeseZustand.Laden(null), viewModel.aktuellerZustand)

        // Aktuelle Aufgabe 2 liefert Ergebnis für "neu.pdf".
        executor.fuehreNaechsteAus()
        assertTrue(viewModel.aktuellerZustand is LeseZustand.Inhalt)
        assertEquals("neu.pdf", (viewModel.aktuellerZustand as LeseZustand.Inhalt).dateiname)
    }

    @Test
    fun ladePdfAusStream_nullStreamUndNameFehlerLiefernFehlerZustand() {
        viewModel.ladePdfAusStream(
            ermittleDateiname = { "unlesbar.pdf" },
            oeffneStream = { null },
            koordinator = koordinator
        )
        executor.fuehreNaechsteAus()

        assertTrue(viewModel.aktuellerZustand is LeseZustand.Fehler)
        assertEquals("unlesbar.pdf", (viewModel.aktuellerZustand as LeseZustand.Fehler).dateiname)

        viewModel.ladePdfAusStream(
            ermittleDateiname = { throw SecurityException("Kein Zugriff") },
            oeffneStream = { oeffneTestPdfStream("beispiel_normal.pdf") },
            koordinator = koordinator
        )
        executor.fuehreNaechsteAus()

        assertTrue(viewModel.aktuellerZustand is LeseZustand.Fehler)
        assertEquals(null, (viewModel.aktuellerZustand as LeseZustand.Fehler).dateiname)
    }

    @Test
    fun ladePdfAusStream_verspaetetesMainLooperErgebnisVonAuftragAUeberschreibtAuftragBNicht() {
        val hintergrundExecutor = Executors.newSingleThreadExecutor()
        val auftragBBlockiert = CountDownLatch(1)
        val echtesViewModel = LeseViewModel(hintergrundExecutor)
        try {
            val auftragABeendet = CountDownLatch(1)

            // Auftrag A läuft vollständig auf einem echten Hintergrund-Thread bis zum Posten auf den Main-Looper.
            echtesViewModel.ladePdfAusStream(
                ermittleDateiname = { "alt.pdf" },
                oeffneStream = { oeffneTestPdfStream("beispiel_normal.pdf") },
                koordinator = koordinator
            )
            hintergrundExecutor.execute { auftragABeendet.countDown() }
            assertTrue("Auftrag A muss auf Hintergrund-Thread fertig werden", auftragABeendet.await(5, TimeUnit.SECONDS))

            // Auftrag B startet auf dem Main-Thread (Generation erhöht, Laden(null) gesetzt),
            // bevor der Main-Looper die geposteten Callbacks von Auftrag A abarbeitet.
            echtesViewModel.ladePdfAusStream(
                ermittleDateiname = {
                    auftragBBlockiert.await(5, TimeUnit.SECONDS)
                    "neu.pdf"
                },
                oeffneStream = { oeffneTestPdfStream("beispiel_normal.pdf") },
                koordinator = koordinator
            )

            // Jetzt Main-Looper abarbeiten: A's verspätete Callbacks dürfen B nicht überschreiben.
            shadowOf(android.os.Looper.getMainLooper()).idle()

            assertEquals(LeseZustand.Laden(null), echtesViewModel.aktuellerZustand)
        } finally {
            auftragBBlockiert.countDown()
            hintergrundExecutor.shutdownNow()
        }
    }
}
