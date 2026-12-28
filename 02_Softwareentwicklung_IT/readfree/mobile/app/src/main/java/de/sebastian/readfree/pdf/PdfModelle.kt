package de.sebastian.readfree.pdf

import java.io.File

data class RohSeite(
    val seitennummer: Int,
    val text: String
)

data class Textabschnitt(
    val id: String,
    val seite: Int,
    val absatzIndex: Int,
    val text: String
)

sealed class ImportFehler(val meldung: String) {
    data object Leer : ImportFehler("Die gewählte Datei ist leer oder enthält keine Seiten.")
    data object KeinLesbarerText : ImportFehler("In diesem PDF wurde kein lesbarer Text gefunden (z. B. reiner Scan).")
    data object Passwortgeschuetzt : ImportFehler("Dieses PDF ist passwortgeschützt und kann nicht geöffnet werden.")
    data class Beschaedigt(val ursache: String? = null) :
        ImportFehler("Die Datei ist kein gültiges PDF oder beschädigt.")
    data class Lesefehler(val ursache: String? = null) :
        ImportFehler("Die Datei konnte nicht gelesen werden.")
    data object SpeicherMangel :
        ImportFehler("Für dieses PDF reicht der verfügbare Arbeitsspeicher auf dem Gerät nicht aus.")
    data class ZuGross(val maxMegabyte: Int) :
        ImportFehler("Die gewählte Datei ist größer als das lokale Limit von $maxMegabyte MB.")
}

sealed class RohExtraktion {
    data class Erfolg(val seiten: List<RohSeite>) : RohExtraktion()
    data class Fehler(val fehler: ImportFehler) : RohExtraktion()
}

sealed class ImportErgebnis {
    data class Erfolg(val seitenAnzahl: Int, val abschnitte: List<Textabschnitt>) : ImportErgebnis()
    data class Fehler(val fehler: ImportFehler) : ImportErgebnis()
}

fun interface PdfTextQuelle {
    fun extrahiereSeiten(datei: File): RohExtraktion
}
