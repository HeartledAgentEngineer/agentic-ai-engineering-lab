package de.sebastian.readfree.pdf

import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.ByteArrayInputStream
import java.io.File
import java.io.IOException
import java.io.InputStream

class PdfCacheKopieTest {

    @Rule
    @JvmField
    val tempOrdner = TemporaryFolder()

    private fun zaehleDateienImCache(cacheOrdner: File): List<File> {
        return cacheOrdner.walkTopDown().filter { it.isFile }.toList()
    }

    @Test
    fun kopiereStream_normalerStreamKopiertExaktUndLoescheSicherEntferntDatei() {
        val cacheOrdner = tempOrdner.newFolder("cache")
        val cacheKopie = PdfCacheKopie(
            cacheOrdner = cacheOrdner,
            warnSchwelleBytes = 1024L,
            maxBytes = 4096L
        )
        val inhalt = "Hallo PDF-Cache mit äöüß".toByteArray(Charsets.UTF_8)

        val ergebnis = cacheKopie.kopiereStream(ByteArrayInputStream(inhalt))

        assertTrue("Erwartet Erfolg, war: $ergebnis", ergebnis is CacheKopieErgebnis.Erfolg)
        val erfolg = ergebnis as CacheKopieErgebnis.Erfolg
        assertEquals(inhalt.size.toLong(), erfolg.bytes)
        assertFalse(erfolg.istGrosseDatei)
        assertTrue(erfolg.datei.exists())
        assertArrayEquals(inhalt, erfolg.datei.readBytes())

        cacheKopie.loescheSicher(erfolg.datei)
        assertFalse(erfolg.datei.exists())
        assertTrue(zaehleDateienImCache(cacheOrdner).isEmpty())
    }

    @Test
    fun kopiereStream_abWarnSchwelleMarkiertAlsGrosseDatei() {
        val cacheOrdner = tempOrdner.newFolder("cache")
        val cacheKopie = PdfCacheKopie(
            cacheOrdner = cacheOrdner,
            warnSchwelleBytes = 64L,
            maxBytes = 256L
        )
        val inhalt = ByteArray(80) { 0x41 }

        val ergebnis = cacheKopie.kopiereStream(ByteArrayInputStream(inhalt))

        assertTrue("Erwartet Erfolg, war: $ergebnis", ergebnis is CacheKopieErgebnis.Erfolg)
        val erfolg = ergebnis as CacheKopieErgebnis.Erfolg
        assertEquals(80L, erfolg.bytes)
        assertTrue(erfolg.istGrosseDatei)

        cacheKopie.loescheSicher(erfolg.datei)
        assertTrue(zaehleDateienImCache(cacheOrdner).isEmpty())
    }

    @Test
    fun kopiereStream_ueberMaxBytesLiefertZuGrossUndLoeschtTemporaereDatei() {
        val cacheOrdner = tempOrdner.newFolder("cache")
        val cacheKopie = PdfCacheKopie(
            cacheOrdner = cacheOrdner,
            warnSchwelleBytes = 64L,
            maxBytes = 128L
        )
        val inhalt = ByteArray(200) { 0x42 }

        val ergebnis = cacheKopie.kopiereStream(ByteArrayInputStream(inhalt))

        assertTrue("Erwartet ZuGross, war: $ergebnis", ergebnis is CacheKopieErgebnis.ZuGross)
        val zuGross = ergebnis as CacheKopieErgebnis.ZuGross
        assertEquals(128L, zuGross.maxBytes)
        assertTrue(zuGross.geleseneBytes > 128L)
        assertTrue("Cache-Ordner muss nach Abbruch leer sein", zaehleDateienImCache(cacheOrdner).isEmpty())
    }

    @Test
    fun kopiereStream_ioExceptionMittendrinLiefertFehlerUndLoeschtTemporaereDatei() {
        val cacheOrdner = tempOrdner.newFolder("cache")
        val cacheKopie = PdfCacheKopie(
            cacheOrdner = cacheOrdner,
            warnSchwelleBytes = 64L,
            maxBytes = 1024L
        )
        val fehlerStream = object : InputStream() {
            private var schritt = 0
            override fun read(): Int {
                if (schritt < 10) {
                    schritt++
                    return 0x25
                }
                throw IOException("Lesefehler im Stream")
            }

            override fun read(b: ByteArray, off: Int, len: Int): Int {
                if (schritt == 0) {
                    b[off] = 0x25
                    b[off + 1] = 0x50
                    schritt = 2
                    return 2
                }
                throw IOException("Lesefehler im Stream")
            }
        }

        val ergebnis = cacheKopie.kopiereStream(fehlerStream)

        assertTrue("Erwartet Fehler, war: $ergebnis", ergebnis is CacheKopieErgebnis.Fehler)
        assertTrue("Cache-Ordner muss nach I/O-Fehler leer sein", zaehleDateienImCache(cacheOrdner).isEmpty())
    }
}
