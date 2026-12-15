package de.sebastian.readfree.pdf

import java.io.File

class PdfTextImport(private val quelle: PdfTextQuelle) {

    fun importiere(datei: File): ImportErgebnis {
        if (!datei.exists() || !datei.isFile || !datei.canRead()) {
            return ImportErgebnis.Fehler(
                ImportFehler.Lesefehler("Datei existiert nicht oder ist nicht lesbar: ${datei.name}")
            )
        }
        if (datei.length() == 0L) {
            return ImportErgebnis.Fehler(ImportFehler.Leer)
        }

        return when (val roh = quelle.extrahiereSeiten(datei)) {
            is RohExtraktion.Fehler -> ImportErgebnis.Fehler(roh.fehler)
            is RohExtraktion.Erfolg -> {
                if (roh.seiten.isEmpty()) {
                    ImportErgebnis.Fehler(ImportFehler.Leer)
                } else {
                    val abschnitte = TextabschnittZerleger.zerlegeSeiten(roh.seiten)
                    if (abschnitte.isEmpty()) {
                        ImportErgebnis.Fehler(ImportFehler.KeinLesbarerText)
                    } else {
                        ImportErgebnis.Erfolg(
                            seitenAnzahl = roh.seiten.size,
                            abschnitte = abschnitte
                        )
                    }
                }
            }
        }
    }
}
