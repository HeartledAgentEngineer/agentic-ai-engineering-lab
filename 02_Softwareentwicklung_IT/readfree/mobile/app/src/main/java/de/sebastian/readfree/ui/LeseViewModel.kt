package de.sebastian.readfree.ui

import android.os.Handler
import android.os.Looper
import androidx.lifecycle.LiveData
import androidx.lifecycle.MutableLiveData
import androidx.lifecycle.ViewModel
import de.sebastian.readfree.pdf.ImportFehler
import java.io.IOException
import java.io.InputStream
import java.util.concurrent.ExecutorService
import java.util.concurrent.Executors
import java.util.concurrent.atomic.AtomicInteger

class LeseViewModel @JvmOverloads constructor(
    private val executor: ExecutorService = Executors.newSingleThreadExecutor()
) : ViewModel() {

    private val _zustand = MutableLiveData<LeseZustand>(LeseZustand.Leer)
    val zustand: LiveData<LeseZustand> = _zustand

    val aktuellerZustand: LeseZustand
        get() = _zustand.value ?: LeseZustand.Leer

    private val generation = AtomicInteger(0)
    private val mainHandler = Handler(Looper.getMainLooper())

    fun ladePdfAusStream(
        ermittleDateiname: () -> String,
        oeffneStream: () -> InputStream?,
        koordinator: PdfImportKoordinator
    ) {
        val meineGeneration = generation.incrementAndGet()
        veroeffentlicheZustand(meineGeneration, LeseZustand.Laden(dateiname = null))

        executor.execute {
            if (generation.get() != meineGeneration) return@execute

            var aktuellerDateiname: String? = null
            val ergebnis = try {
                val dateiname = ermittleDateiname()
                aktuellerDateiname = dateiname
                if (generation.get() != meineGeneration) return@execute
                veroeffentlicheZustand(meineGeneration, LeseZustand.Laden(dateiname))

                val stream = oeffneStream()
                if (stream == null) {
                    LeseZustand.Fehler(
                        dateiname = dateiname,
                        meldung = ImportFehler.Lesefehler("Die ausgewählte Datei konnte nicht geöffnet werden.").meldung
                    )
                } else {
                    koordinator.verarbeiteStream(dateiname, stream)
                }
            } catch (_: OutOfMemoryError) {
                LeseZustand.Fehler(aktuellerDateiname, ImportFehler.SpeicherMangel.meldung)
            } catch (e: SecurityException) {
                LeseZustand.Fehler(aktuellerDateiname, ImportFehler.Lesefehler(e.message).meldung)
            } catch (e: IllegalArgumentException) {
                LeseZustand.Fehler(aktuellerDateiname, ImportFehler.Lesefehler(e.message).meldung)
            } catch (e: IOException) {
                LeseZustand.Fehler(aktuellerDateiname, ImportFehler.Lesefehler(e.message).meldung)
            }

            if (generation.get() == meineGeneration) {
                veroeffentlicheZustand(meineGeneration, ergebnis)
            }
        }
    }

    internal fun setzeZustandFuerTest(neuerZustand: LeseZustand) {
        val meineGeneration = generation.incrementAndGet()
        veroeffentlicheZustand(meineGeneration, neuerZustand)
    }

    private fun veroeffentlicheZustand(erwarteteGeneration: Int, neuerZustand: LeseZustand) {
        if (Looper.myLooper() == Looper.getMainLooper()) {
            if (generation.get() == erwarteteGeneration) {
                _zustand.value = neuerZustand
            }
        } else {
            mainHandler.post {
                if (generation.get() == erwarteteGeneration) {
                    _zustand.value = neuerZustand
                }
            }
        }
    }

    override fun onCleared() {
        generation.incrementAndGet()
        mainHandler.removeCallbacksAndMessages(null)
        executor.shutdownNow()
        super.onCleared()
    }
}
