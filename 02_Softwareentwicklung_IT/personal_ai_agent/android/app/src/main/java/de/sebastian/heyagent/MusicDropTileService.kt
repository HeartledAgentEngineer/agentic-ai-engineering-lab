package de.sebastian.heyagent

import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Handler
import android.os.Looper
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import android.util.Log
import java.net.HttpURLConnection
import java.net.URL

/**
 * Schnelleinstellungs-Kachel "Music Drop" (12.11.2026, Wunsch Sebastian):
 * Ein Tipp schaltet den Sonos-Music-Drop-Modus im App-Backend an oder aus —
 * dieselbe Route wie die Seite (``POST /api/sonos/drop``). Beim Einschalten
 * holt die Kachel die App nach vorn (dort laeuft die Pegelmessung der Seite).
 *
 * Der API-Schluessel liegt im verschluesselten Speicher ([KeySpeicher]) und wird
 * nie protokolliert. Netzarbeit laeuft auf einem Hintergrund-Thread; die
 * Kachel-Oberflaeche wird nur auf dem Haupt-Thread angefasst.
 */
class MusicDropTileService : TileService() {

    private val handler = Handler(Looper.getMainLooper())

    override fun onStartListening() {
        super.onStartListening()
        Thread {
            val an = holen()
            if (an != null) {
                handler.post { zeigen(an) }
            }
        }.start()
    }

    override fun onClick() {
        super.onClick()
        Thread {
            val vorher = holen()
            val ziel = MusicDropRegel.zielZustand(vorher)
            val erfolg = setzen(ziel)
            handler.post {
                if (erfolg) {
                    zeigen(ziel)
                    if (ziel) oeffnen()
                }
                // Misserfolg: Zustand unveraendert lassen; die naechste
                // onStartListening-Runde holt den echten Stand nach.
            }
        }.start()
    }

    private fun zeigen(an: Boolean) {
        qsTile?.apply {
            state = if (an) Tile.STATE_ACTIVE else Tile.STATE_INACTIVE
            label = MusicDropRegel.KACHEL_LABEL
            icon = Icon.createWithResource(applicationContext, R.drawable.ic_music_drop)
            updateTile()
        }
    }

    private fun oeffnen() {
        try {
            val absicht = Intent(this, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            @Suppress("DEPRECATION")
            startActivityAndCollapse(absicht)
        } catch (problem: Exception) {
            Log.w(TAG, "App oeffnen fehlgeschlagen: ${problem.javaClass.simpleName}")
        }
    }

    private fun holen(): Boolean? = try {
        MusicDropRegel.modusAusStand(anfrage("GET", "/api/sonos/stand", null, 2500))
    } catch (problem: Exception) {
        null
    }

    private fun setzen(an: Boolean): Boolean = try {
        anfrage("POST", "/api/sonos/drop", "{\"an\": $an}", 4000)
        true
    } catch (problem: Exception) {
        false
    }

    /** Kleine Loopback-Anfrage; wirft bei Fehlern (Aufrufer faengt). */
    private fun anfrage(methode: String, pfad: String, koerper: String?, timeoutMs: Int): String {
        val url = URL("http://${AppKonfig.BACKEND_HOST}:${AppKonfig.BACKEND_PORT}$pfad")
        val verbindung = (url.openConnection() as HttpURLConnection).apply {
            requestMethod = methode
            connectTimeout = timeoutMs
            readTimeout = timeoutMs
            useCaches = false
            KeySpeicher(applicationContext).holen()?.let {
                setRequestProperty(AppKonfig.KEY_HEADER, it)
            }
        }
        try {
            if (koerper != null) {
                verbindung.doOutput = true
                verbindung.setRequestProperty("Content-Type", "application/json")
                verbindung.outputStream.use { it.write(koerper.toByteArray(Charsets.UTF_8)) }
            }
            val code = verbindung.responseCode
            val strom = if (code in 200..299) verbindung.inputStream else verbindung.errorStream
            val text = strom?.bufferedReader(Charsets.UTF_8)?.use { it.readText() } ?: ""
            if (code !in 200..299) throw IllegalStateException("HTTP $code")
            return text
        } finally {
            verbindung.disconnect()
        }
    }

    private companion object {
        const val TAG = "MusicDropTile"
    }
}
