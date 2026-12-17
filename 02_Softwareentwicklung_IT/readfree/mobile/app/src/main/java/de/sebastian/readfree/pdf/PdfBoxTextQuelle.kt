package de.sebastian.readfree.pdf

import android.content.Context
import com.tom_roush.pdfbox.android.PDFBoxResourceLoader
import com.tom_roush.pdfbox.pdmodel.PDDocument
import com.tom_roush.pdfbox.pdmodel.encryption.InvalidPasswordException
import com.tom_roush.pdfbox.text.PDFTextStripper
import java.io.File
import java.io.IOException

class PdfBoxTextQuelle : PdfTextQuelle {

    @Volatile
    private var initialisiert = false

    fun initialisiere(context: Context) {
        if (initialisiert) return
        synchronized(this) {
            if (!initialisiert) {
                PDFBoxResourceLoader.init(context.applicationContext)
                initialisiert = true
            }
        }
    }

    override fun extrahiereSeiten(datei: File): RohExtraktion {
        return try {
            PDDocument.load(datei).use { doc ->
                val seitenAnzahl = doc.numberOfPages
                if (seitenAnzahl == 0) {
                    return RohExtraktion.Fehler(ImportFehler.Leer)
                }

                val stripper = PDFTextStripper().apply {
                    lineSeparator = "\n"
                    // PDFTextStripper schreibt am Absatzende writeLineSeparator() + writeParagraphEnd(),
                    // sodass "\n" + "\n" = "\n\n" als Leerzeile für TextabschnittZerleger entsteht.
                    paragraphEnd = "\n"
                }

                val seiten = ArrayList<RohSeite>(seitenAnzahl)
                for (seitennummer in 1..seitenAnzahl) {
                    stripper.startPage = seitennummer
                    stripper.endPage = seitennummer
                    val text = stripper.getText(doc)
                    seiten.add(RohSeite(seitennummer = seitennummer, text = text))
                }
                RohExtraktion.Erfolg(seiten)
            }
        } catch (_: InvalidPasswordException) {
            RohExtraktion.Fehler(ImportFehler.Passwortgeschuetzt)
        } catch (e: IOException) {
            RohExtraktion.Fehler(ImportFehler.Beschaedigt(e.message))
        } catch (e: IllegalArgumentException) {
            RohExtraktion.Fehler(ImportFehler.Beschaedigt(e.message))
        } catch (_: OutOfMemoryError) {
            RohExtraktion.Fehler(ImportFehler.SpeicherMangel)
        }
    }
}
