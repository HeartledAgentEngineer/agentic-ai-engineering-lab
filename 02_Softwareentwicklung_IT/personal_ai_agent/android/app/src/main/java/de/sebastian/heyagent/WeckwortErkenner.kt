package de.sebastian.heyagent

import android.content.res.AssetManager
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.KeywordSpotter
import com.k2fsa.sherpa.onnx.KeywordSpotterConfig
import com.k2fsa.sherpa.onnx.OnlineModelConfig
import com.k2fsa.sherpa.onnx.OnlineTransducerModelConfig

/** Erkennt die Weckwoerter lokal (sherpa-onnx). Ton bleibt im Arbeitsspeicher. */
class WeckwortErkenner(assets: AssetManager, woerter: String = WeckwortRegel.WOERTER) : AutoCloseable {
    private val erkenner = KeywordSpotter(
        assets,
        KeywordSpotterConfig(
            featConfig = FeatureConfig(sampleRate = RATE, featureDim = 80),
            modelConfig = modell(),
            // Die Woerter kommen ueber den Strom; die Bibliothek verlangt trotzdem eine Datei.
            keywordsFile = "weckwort_woerter.txt",
        ),
    )
    private val strom = erkenner.createStream(woerter)

    /** Nimmt Ton entgegen (16 kHz) und meldet ein erkanntes Weckwort, sonst null. */
    fun hoere(ton: FloatArray): String? {
        strom.acceptWaveform(ton, RATE)
        var treffer: String? = null
        while (erkenner.isReady(strom)) {
            erkenner.decode(strom)
            val wort = erkenner.getResult(strom).keyword
            if (wort.isNotBlank()) {
                treffer = wort
                erkenner.reset(strom)
            }
        }
        return treffer
    }

    override fun close() {
        strom.release()
        erkenner.release()
    }

    companion object {
        const val RATE = 16_000

        fun modell() = OnlineModelConfig(
            transducer = OnlineTransducerModelConfig(
                encoder = "weckwort/encoder.int8.onnx",
                decoder = "weckwort/decoder.onnx",
                joiner = "weckwort/joiner.int8.onnx",
            ),
            tokens = "weckwort/tokens.txt",
            modelType = "zipformer2",
        )
    }
}
