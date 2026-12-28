package de.sebastian.heyagent

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.SystemClock
import android.util.Log
import com.k2fsa.sherpa.onnx.OnlineRecognizer
import com.k2fsa.sherpa.onnx.OnlineRecognizerConfig
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Misst die Erkennung mit Tondateien (WAV, 16 kHz, mono, 16 Bit) aus dem App-Ordner `weckwort-probe`.
 * Das Mikrofon bleibt aus, Ergebnisse stehen im Log unter "WeckwortProbe".
 * Je `*.txt` im Ordner laeuft eine Runde mit diesen Weckwort-Zeilen, ohne Datei mit den eingebauten.
 * Android friert die App im Hintergrund bald ein: Mit `--es nur TEIL` und `--es runde TEIL` in kleinen Portionen messen.
 * Mit `--ez hoeren true` schreibt es stattdessen auf, was das Modell in jeder Datei versteht.
 */
class WeckwortProbe : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val warten = goAsync()
        Thread {
            try {
                val alle = ctx.getExternalFilesDir("weckwort-probe")?.listFiles().orEmpty().sortedBy { it.name }
                val toene = alle.filter { it.extension == "wav" && it.length() > 1_000 && intent.getStringExtra("nur").orEmpty() in it.name }
                if (intent.getBooleanExtra("hoeren", false)) {
                    hoeren(ctx, toene)
                } else {
                    val runden = alle.filter { it.extension == "txt" && intent.getStringExtra("runde").orEmpty() in it.name }
                        .associate { it.name to it.readLines().filter(String::isNotBlank).joinToString("/") }
                        .ifEmpty { mapOf("eingebaut" to WeckwortRegel.WOERTER) }
                    runden.forEach { (name, woerter) -> messen(ctx, name, woerter, toene) }
                }
                melden("FERTIG ${toene.size}")
            } catch (e: Throwable) {
                melden("ABBRUCH ${e.javaClass.simpleName} ${e.message}")
            } finally {
                warten.finish()
            }
        }.start()
    }

    private fun messen(ctx: Context, name: String, woerter: String, toene: List<File>) {
        for (datei in toene) {
            // Je Datei ein frischer Erkenner, damit sich die Dateien nicht beeinflussen.
            WeckwortErkenner(ctx.assets, woerter).use { erkenner ->
                val ton = lesen(datei)
                val beginn = SystemClock.elapsedRealtime()
                val treffer = mutableListOf<String>()
                for (von in ton.indices step 1_600) {
                    erkenner.hoere(ton.copyOfRange(von, minOf(von + 1_600, ton.size)))?.let(treffer::add)
                }
                repeat(10) { erkenner.hoere(FloatArray(1_600))?.let(treffer::add) }
                melden("$name ${datei.name} $treffer ${SystemClock.elapsedRealtime() - beginn} ms von ${ton.size / 16} ms")
            }
        }
    }

    private fun hoeren(ctx: Context, toene: List<File>) {
        val erkenner = OnlineRecognizer(ctx.assets, OnlineRecognizerConfig(modelConfig = WeckwortErkenner.modell()))
        for (datei in toene) {
            erkenner.createStream().use { strom ->
                strom.acceptWaveform(lesen(datei), WeckwortErkenner.RATE)
                strom.acceptWaveform(FloatArray(16_000), WeckwortErkenner.RATE)
                strom.inputFinished()
                while (erkenner.isReady(strom)) erkenner.decode(strom)
                melden("${datei.name} hoert ${erkenner.getResult(strom).tokens.joinToString(" ")}")
            }
        }
        erkenner.release()
    }

    private fun lesen(datei: File): FloatArray {
        val roh = datei.readBytes()
        val ton = ByteBuffer.wrap(roh, KOPF, roh.size - KOPF).order(ByteOrder.LITTLE_ENDIAN).asShortBuffer()
        return FloatArray(ton.remaining()) { ton.get() / 32768f }
    }

    private fun melden(text: String) = Log.i("WeckwortProbe", text)

    private companion object {
        const val KOPF = 46     // WAV-Kopf der Windows-Sprachausgabe
    }
}
