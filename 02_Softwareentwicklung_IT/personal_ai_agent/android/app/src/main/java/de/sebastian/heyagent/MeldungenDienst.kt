package de.sebastian.heyagent

import android.app.Notification
import android.content.ComponentName
import android.content.Context
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.NotificationManagerCompat
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import org.json.JSONArray
import org.json.JSONObject

/**
 * Liest eingehende WhatsApp-Benachrichtigungen mit (Issue #519), damit Orbi sie auf Nachfrage kennt.
 * Zwei Schalter muessen an sein: der im Checks-Fenster und der Benachrichtigungszugriff in Android.
 * Andere Apps werden sofort verworfen. Texte stehen nie im Log und nie auf dem Speicher.
 */
class MeldungenDienst : NotificationListenerService() {
    override fun onListenerConnected() {
        if (!an(this)) return
        val offene = runCatching { activeNotifications?.toList() }.getOrNull().orEmpty()
        bestand.dazu(offene.flatMap(::lesen), System.currentTimeMillis())
        senden(applicationContext)          // auch ohne offene Nachricht: das Backend soll "an" kennen
    }

    /** Zugriff in Android entzogen: Bestand hier und im Backend vergessen (siehe [uebergeben]). */
    override fun onListenerDisconnected() = senden(applicationContext)

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        if (sbn == null || !an(this)) return
        aufnehmen(lesen(sbn))
    }

    private fun aufnehmen(neue: List<Meldung>) {
        if (bestand.dazu(neue, System.currentTimeMillis())) senden(applicationContext)
    }

    private fun lesen(sbn: StatusBarNotification): List<Meldung> {
        if (sbn.packageName !in MeldungenBestand.PAKETE) return emptyList()
        val meldung = sbn.notification ?: return emptyList()
        if (meldung.flags and Notification.FLAG_GROUP_SUMMARY != 0) return emptyList()
        return try {
            val stil = NotificationCompat.MessagingStyle.extractMessagingStyleFromNotification(meldung)
                ?: return emptyList()
            val gruppe = MeldungenBestand.gruppenname(stil.conversationTitle?.toString())
            stil.messages.mapNotNull { n ->
                val von = n.person?.name?.toString() ?: return@mapNotNull null      // ohne Person = selbst geschrieben
                Meldung(gruppe ?: von, von, n.text?.toString().orEmpty(), n.timestamp)
            }
        } catch (e: RuntimeException) {
            Log.w(TAG, "Benachrichtigung nicht lesbar: ${e.javaClass.simpleName}")
            emptyList()
        }
    }

    companion object {
        private const val TAG = "HeyAgent"
        private val bestand = MeldungenBestand()
        private val faden = Executors.newSingleThreadScheduledExecutor()
        private val geplant = AtomicBoolean(false)

        private fun speicher(ctx: Context) = ctx.getSharedPreferences("meldungen", Context.MODE_PRIVATE)

        fun an(ctx: Context): Boolean = speicher(ctx).getBoolean("an", false)

        fun zugriff(ctx: Context): Boolean =
            ctx.packageName in NotificationManagerCompat.getEnabledListenerPackages(ctx)

        fun schalten(ctx: Context, an: Boolean) {
            speicher(ctx).edit().putBoolean("an", an).apply()
            if (an) {
                // Schon erteilter Zugriff: neu verbinden, damit offene Benachrichtigungen gleich dabei sind.
                runCatching { requestRebind(ComponentName(ctx, MeldungenDienst::class.java)) }
            } else {
                bestand.leeren()
            }
            senden(ctx.applicationContext)
        }

        /**
         * Ganzen Bestand ans eigene Backend geben (nur 127.0.0.1). Schlaeft es, geht nichts verloren:
         * Bei jeder Rueckkehr in die App oder der naechsten Nachricht kommt wieder alles.
         */
        fun senden(ctx: Context) {
            if (!geplant.compareAndSet(false, true)) return
            faden.schedule({
                geplant.set(false)
                try {
                    uebergeben(ctx)
                } catch (e: Exception) {
                    Log.i(TAG, "Meldungen noch nicht uebergeben: ${e.javaClass.simpleName}")
                }
            }, 1, TimeUnit.SECONDS)
        }

        private fun uebergeben(ctx: Context) {
            val an = an(ctx) && zugriff(ctx)
            if (!an) bestand.leeren()
            val liste = JSONArray()
            if (an) {
                bestand.stand(System.currentTimeMillis()).forEach {
                    liste.put(JSONObject().put("chat", it.chat).put("von", it.von).put("text", it.text).put("zeit_ms", it.zeitMs))
                }
            }
            val adresse = URL("http://${AppKonfig.BACKEND_HOST}:${AppKonfig.BACKEND_PORT}/api/handy/meldungen")
            val verbindung = (adresse.openConnection() as HttpURLConnection).apply {
                requestMethod = "POST"
                connectTimeout = 2_500
                readTimeout = 5_000
                doOutput = true
                setRequestProperty("Content-Type", "application/json")
                KeySpeicher(ctx).holen()?.let { setRequestProperty(AppKonfig.KEY_HEADER, it) }
            }
            try {
                val koerper = JSONObject().put("an", an).put("meldungen", liste).toString()
                verbindung.outputStream.use { it.write(koerper.toByteArray(Charsets.UTF_8)) }
                Log.i(TAG, "Meldungen uebergeben: ${liste.length()}, HTTP ${verbindung.responseCode}")
            } finally {
                verbindung.disconnect()
            }
        }

        fun stand(ctx: Context): String = JSONObject()
            .put("an", an(ctx))
            .put("zugriff", zugriff(ctx))
            .put("anzahl", bestand.stand(System.currentTimeMillis()).size)
            .toString()
    }
}
