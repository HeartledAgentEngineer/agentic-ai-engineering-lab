package de.sebastian.readfree.ui

import de.sebastian.readfree.pdf.CacheKopieErgebnis
import de.sebastian.readfree.pdf.ImportErgebnis
import de.sebastian.readfree.pdf.ImportFehler
import de.sebastian.readfree.pdf.PdfCacheKopie
import de.sebastian.readfree.pdf.PdfTextImport
import java.io.File
import java.io.IOException
import java.io.InputStream

/**
 * Orchestriert den lokalen PDF-Import aus einem Eingabestream über eine temporäre Cache-Kopie
 * und garantiert deren Bereinigung auch bei Extraktionsfehlern, Close-Fehlern oder Speicherknappheit.
 */
class PdfImportKoordinator(
    private val cacheKopie: PdfCacheKopie,
    private val pdfImport: PdfTextImport
) {

    fun verarbeiteStream(dateiname: String, eingabe: InputStream): LeseZustand {
        var cacheDatei: File? = null
        return try {
            val kopie: CacheKopieErgebnis
            try {
                kopie = cacheKopie.kopiereStream(eingabe)
                if (kopie is CacheKopieErgebnis.Erfolg) {
                    cacheDatei = kopie.datei
                }
            } finally {
                eingabe.close()
            }

            when (kopie) {
                is CacheKopieErgebnis.ZuGross -> {
                    val maxMb = (kopie.maxBytes / BYTES_PRO_MEGABYTE).toInt().coerceAtLeast(1)
                    LeseZustand.Fehler(dateiname, ImportFehler.ZuGross(maxMb).meldung)
                }

                is CacheKopieErgebnis.Fehler -> {
                    LeseZustand.Fehler(dateiname, ImportFehler.Lesefehler(kopie.ursache).meldung)
                }

                is CacheKopieErgebnis.Erfolg -> {
                    when (val ergebnis = pdfImport.importiere(kopie.datei)) {
                        is ImportErgebnis.Erfolg -> LeseZustand.Inhalt(
                            dateiname = dateiname,
                            seitenAnzahl = ergebnis.seitenAnzahl,
                            abschnitte = ergebnis.abschnitte,
                            grosseDateiHinweis = kopie.istGrosseDatei
                        )

                        is ImportErgebnis.Fehler -> LeseZustand.Fehler(
                            dateiname = dateiname,
                            meldung = ergebnis.fehler.meldung
                        )
                    }
                }
            }
        } catch (_: OutOfMemoryError) {
            LeseZustand.Fehler(dateiname, ImportFehler.SpeicherMangel.meldung)
        } catch (e: SecurityException) {
            LeseZustand.Fehler(dateiname, ImportFehler.Lesefehler(e.message).meldung)
        } catch (e: IOException) {
            LeseZustand.Fehler(dateiname, ImportFehler.Lesefehler(e.message).meldung)
        } finally {
            cacheDatei?.let(cacheKopie::loescheSicher)
        }
    }

    private companion object {
        const val BYTES_PRO_MEGABYTE = 1024L * 1024L
    }
}
