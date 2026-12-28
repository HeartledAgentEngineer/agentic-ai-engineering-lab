package de.sebastian.readfree.pdf

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream

sealed class CacheKopieErgebnis {
    data class Erfolg(
        val datei: File,
        val bytes: Long,
        val istGrosseDatei: Boolean
    ) : CacheKopieErgebnis()

    data class ZuGross(
        val geleseneBytes: Long,
        val maxBytes: Long
    ) : CacheKopieErgebnis()

    data class Fehler(val ursache: String? = null) : CacheKopieErgebnis()
}

/**
 * Kopiert einen PDF-Eingabestream blockweise in den privaten App-Cache, ohne das Dokument
 * vollständig im Arbeitsspeicher zu puffern, und setzt harte Größen- und OOM-Grenzen durch.
 */
class PdfCacheKopie(
    private val cacheOrdner: File,
    private val warnSchwelleBytes: Long = WARN_SCHWELLE_BYTES,
    private val maxBytes: Long = MAX_BYTES
) {

    fun kopiereStream(eingabe: InputStream): CacheKopieErgebnis {
        val importOrdner = File(cacheOrdner, UNTERORDNER)
        var zielDatei: File? = null
        var behalteDatei = false

        return try {
            if (!importOrdner.exists() && !importOrdner.mkdirs() && !importOrdner.isDirectory) {
                return CacheKopieErgebnis.Fehler("Cache-Ordner konnte nicht angelegt werden.")
            }

            val tempDatei = File.createTempFile("import_", ".pdf", importOrdner)
            zielDatei = tempDatei

            val puffer = ByteArray(PUFFER_GROESSE)
            var gesamtBytes = 0L
            var limitUeberschritten = false

            // Ausgabestrom per .use() schließen, bevor im Fehler-/Limitfall gelöscht wird (wichtig auf Windows).
            FileOutputStream(tempDatei).use { ausgabe ->
                while (true) {
                    val gelesen = eingabe.read(puffer)
                    if (gelesen < 0) break
                    gesamtBytes += gelesen
                    if (gesamtBytes > maxBytes) {
                        limitUeberschritten = true
                        break
                    }
                    if (gelesen > 0) {
                        ausgabe.write(puffer, 0, gelesen)
                    }
                }
                if (!limitUeberschritten) {
                    ausgabe.flush()
                }
            }

            if (limitUeberschritten) {
                CacheKopieErgebnis.ZuGross(gesamtBytes, maxBytes)
            } else {
                behalteDatei = true
                CacheKopieErgebnis.Erfolg(
                    datei = tempDatei,
                    bytes = gesamtBytes,
                    istGrosseDatei = gesamtBytes >= warnSchwelleBytes
                )
            }
        } catch (e: IOException) {
            CacheKopieErgebnis.Fehler(e.message)
        } catch (e: SecurityException) {
            CacheKopieErgebnis.Fehler(e.message)
        } catch (e: OutOfMemoryError) {
            CacheKopieErgebnis.Fehler(e.message)
        } finally {
            if (!behalteDatei) {
                zielDatei?.let(::loescheSicher)
            }
        }
    }

    fun loescheSicher(datei: File) {
        try {
            if (datei.exists()) {
                datei.delete()
            }
        } catch (_: SecurityException) {
            // Best-effort Bereinigung ohne Abbruch
        }
    }

    companion object {
        const val WARN_SCHWELLE_BYTES = 50L * 1024L * 1024L
        const val MAX_BYTES = 150L * 1024L * 1024L
        const val PUFFER_GROESSE = 16 * 1024
        private const val UNTERORDNER = "pdf-import"
    }
}
