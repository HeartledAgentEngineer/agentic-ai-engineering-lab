package de.sebastian.heyagent

import android.Manifest
import android.annotation.SuppressLint
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioRecord
import android.media.AudioRecordingConfiguration
import android.media.MediaRecorder
import android.media.ToneGenerator
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import android.provider.Settings
import android.util.Base64
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import org.json.JSONObject

/**
 * Hoert auf "Hey Orbi" und "Hey Agent" (Issue #11). Aus, bis der Nutzer es im Checks-Fenster einschaltet.
 * Ton wird weder gespeichert noch verschickt. Android zeigt dabei dauerhaft Meldung und Mikrofon-Punkt.
 */
class WeckwortDienst : Service() {
    @Volatile
    private var aktiv = false
    private var faden: Thread? = null

    // Issue #768: Nimmt eine andere App auf, laesst der Dienst das Mikrofon los.
    @Volatile
    private var aufnahmen: List<Int> = emptyList()

    @Volatile
    private var eigeneAufnahme = 0
    private var fremdMs = 0L
    private val audio by lazy { getSystemService(AudioManager::class.java) }
    private val aufnahmenBeobachter = object : AudioManager.AudioRecordingCallback() {
        override fun onRecordingConfigChanged(configs: List<AudioRecordingConfiguration>) {
            aufnahmen = configs.map { it.clientAudioSessionId }
        }
    }

    /** Darf der Dienst jetzt aufnehmen? Beim Telefonieren und solange andere aufnehmen nie. */
    private fun darfZuhoeren(): Boolean {
        val jetzt = SystemClock.elapsedRealtime()
        if (WeckwortRegel.fremdeAufnahme(aufnahmen, eigeneAufnahme) || audio.mode != AudioManager.MODE_NORMAL) fremdMs = jetzt
        return WeckwortRegel.mikrofonFrei(fremdMs, jetzt) && WeckwortRegel.zuhoeren(an(this), belegt, trefferMs, jetzt)
    }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == AUS) {
            schalten(this, false)
            return START_NOT_STICKY
        }
        try {
            val art = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE
            } else {
                0
            }
            ServiceCompat.startForeground(this, MELDUNG_DAUER, dauerMeldung(), art)
        } catch (e: RuntimeException) {
            Log.w(TAG, "Weckwort-Dienst nicht erlaubt: ${e.javaClass.simpleName}")
            stopSelf()
            return START_NOT_STICKY
        }
        if (faden == null) {
            aktiv = true
            laeuft = true
            aufnahmen = audio.activeRecordingConfigurations.map { it.clientAudioSessionId }
            audio.registerAudioRecordingCallback(aufnahmenBeobachter, null)
            faden = Thread(::lauschen, "weckwort").also { it.start() }
        }
        // Android darf einen Mikrofon-Dienst nicht aus dem Hintergrund neu starten; das macht die App beim Oeffnen.
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        aktiv = false
        laeuft = false
        verwerfen()
        runCatching { audio.unregisterAudioRecordingCallback(aufnahmenBeobachter) }
        faden?.interrupt()
        faden = null
        super.onDestroy()
    }

    private fun lauschen() {
        try {
            WeckwortErkenner(assets).use { erkenner ->
                while (aktiv) {
                    if (darfZuhoeren()) {
                        aufnehmen(erkenner)
                    } else {
                        Thread.sleep(300)
                    }
                }
            }
        } catch (_: InterruptedException) {
            // Dienst wird beendet.
        } catch (e: Throwable) {
            // Auch UnsatisfiedLinkError: Das Weckwort darf die App nie mitreissen.
            Log.w(TAG, "Weckwort beendet: ${e.javaClass.simpleName}")
            stopSelf()
        }
    }

    @SuppressLint("MissingPermission")      // schalten() und starten() pruefen die Erlaubnis
    private fun aufnehmen(erkenner: WeckwortErkenner) {
        val groesse = AudioRecord.getMinBufferSize(
            WeckwortErkenner.RATE, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
        ).coerceAtLeast(WeckwortErkenner.RATE)
        val mikro = AudioRecord(
            MediaRecorder.AudioSource.VOICE_RECOGNITION, WeckwortErkenner.RATE,
            AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, groesse,
        )
        try {
            if (mikro.state != AudioRecord.STATE_INITIALIZED) {
                Thread.sleep(5_000)
                return
            }
            eigeneAufnahme = mikro.audioSessionId       // vor dem Start, sonst gilt die eigene Aufnahme als fremd
            mikro.startRecording()
            frage = null        // eine alte, nie abgeholte Frage verfaellt
            var rauschen = 1f
            var wach = 0
            val vorlauf = ArrayDeque<FloatArray>()
            val puffer = ShortArray(WeckwortErkenner.RATE / 10)
            while (aktiv && darfZuhoeren()) {
                val anzahl = mikro.read(puffer, 0, puffer.size)
                if (anzahl <= 0) {
                    Thread.sleep(1_000)
                    return
                }
                // Leiseste Stelle zaehlt, steigt langsam mit, wenn es ringsum lauter wird.
                val pegel = WeckwortFrage.pegel(puffer, anzahl)
                rauschen = minOf(rauschen * 1.01f, pegel).coerceAtLeast(0.0005f)
                wach = if (WeckwortRegel.istLaut(pegel, rauschen)) WeckwortRegel.NACHLAUF else wach - 1
                vorlauf.addLast(WeckwortRegel.alsFliesskomma(puffer, anzahl))
                if (wach <= 0) {
                    if (vorlauf.size > WeckwortRegel.VORLAUF) vorlauf.removeFirst()
                    continue
                }
                var wort: String? = null
                while (vorlauf.isNotEmpty()) wort = erkenner.hoere(vorlauf.removeFirst()) ?: wort
                if (wort == null) continue
                Log.i(TAG, "Weckwort erkannt: $wort")
                frageLaeuft = true
                trefferMs = SystemClock.elapsedRealtime()
                wunschVerbraucht = false
                // App und Backend starten, waehrend hier schon die Frage aufgenommen wird.
                Thread(::wecken, "weckwort-wecken").start()
                val aufnahme = WeckwortFrage(rauschen)
                while (aktiv) {
                    val n = mikro.read(puffer, 0, puffer.size)
                    if (n <= 0 || aufnahme.nimm(puffer, n)) break
                }
                frage = if (aktiv) aufnahme.ergebnis() else null     // beim Ausschalten nichts behalten
                break
            }
        } finally {
            mikro.release()     // erst freigeben, dann darf das Gespraech das Mikrofon nehmen
            frageLaeuft = false
        }
    }

    private fun wecken() {
        val zaehler = speicher(this)
        zaehler.edit().putInt("treffer", zaehler.getInt("treffer", 0) + 1).apply()
        runCatching {
            // Kurz und leise: Der Ton landet am Anfang der Aufnahme.
            val ton = ToneGenerator(AudioManager.STREAM_NOTIFICATION, 60)
            ton.startTone(ToneGenerator.TONE_PROP_BEEP, 100)
            Thread.sleep(150)
            ton.release()
        }
        // Backend schon anstossen, waehrend die App nach vorn kommt.
        if (!HttpHealthPruefer().istErreichbar(1_500)) TermuxLauncher(this).stillerAnstoss()
        val offen = Settings.canDrawOverlays(this) && runCatching { startActivity(oeffnen()) }.isSuccess
        if (!offen) runCatching { trefferMelden() }
    }

    private fun oeffnen() = Intent(this, MainActivity::class.java)
        .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)

    private fun oeffnenSpaeter() = PendingIntent.getActivity(this, 11, oeffnen(), PendingIntent.FLAG_IMMUTABLE)

    private fun kanal(id: String, name: Int, wichtig: Int) {
        getSystemService(NotificationManager::class.java)
            .createNotificationChannel(NotificationChannel(id, getString(name), wichtig))
    }

    private fun dauerMeldung(): Notification {
        kanal("weckwort", R.string.weckwort_kanal, NotificationManager.IMPORTANCE_LOW)
        val aus = PendingIntent.getService(
            this, 12, Intent(this, WeckwortDienst::class.java).setAction(AUS), PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, "weckwort")
            .setSmallIcon(R.drawable.ic_launcher_monochrome)
            .setContentTitle(getString(R.string.weckwort_hoert))
            .setContentText(getString(R.string.weckwort_hoert_text))
            .setContentIntent(oeffnenSpaeter())
            .setOngoing(true)
            .addAction(0, getString(R.string.weckwort_aus), aus)
            .build()
    }

    /** Ohne "Ueber anderen Apps einblenden" darf die App nicht selbst nach vorn: antippen lassen. */
    private fun trefferMelden() {
        kanal("weckwort_treffer", R.string.weckwort_treffer_kanal, NotificationManager.IMPORTANCE_HIGH)
        val meldung = NotificationCompat.Builder(this, "weckwort_treffer")
            .setSmallIcon(R.drawable.ic_launcher_monochrome)
            .setContentTitle(getString(R.string.weckwort_treffer))
            .setContentIntent(oeffnenSpaeter())
            .setAutoCancel(true)
            .setTimeoutAfter(WeckwortRegel.WUNSCH_GILT_MS)
            .setPriority(NotificationCompat.PRIORITY_HIGH)
            .build()
        getSystemService(NotificationManager::class.java).notify(MELDUNG_TREFFER, meldung)
    }

    companion object {
        private const val TAG = "HeyAgent"
        private const val AUS = "de.sebastian.heyagent.WECKWORT_AUS"
        private const val MELDUNG_DAUER = 1101
        private const val MELDUNG_TREFFER = 1102

        @Volatile
        private var laeuft = false

        /** Gespraech oder Aufnahme der Seite: Das Weckwort gibt das Mikrofon frei. */
        @Volatile
        private var belegt = false

        /** Zeitpunkt des letzten Treffers, 0 = keiner offen. Nur im Prozess, fremde Apps koennen ihn nicht setzen. */
        @Volatile
        private var trefferMs = 0L

        @Volatile
        private var wunschVerbraucht = true

        private fun speicher(ctx: Context) = ctx.getSharedPreferences("weckwort", Context.MODE_PRIVATE)

        fun an(ctx: Context): Boolean = speicher(ctx).getBoolean("an", false)

        private fun mikrofonErlaubt(ctx: Context) = ContextCompat.checkSelfPermission(
            ctx, Manifest.permission.RECORD_AUDIO,
        ) == PackageManager.PERMISSION_GRANTED

        fun schalten(ctx: Context, an: Boolean) {
            speicher(ctx).edit().putBoolean("an", an).apply()
            if (an) {
                starten(ctx)
            } else {
                verwerfen()
                ctx.stopService(Intent(ctx, WeckwortDienst::class.java))
            }
        }

        /** Beim Oeffnen der App: laeuft weiter oder wird nach einem Neustart des Handys wieder gestartet. */
        fun starten(ctx: Context) {
            if (!an(ctx) || laeuft || !mikrofonErlaubt(ctx)) return
            try {
                ContextCompat.startForegroundService(ctx, Intent(ctx, WeckwortDienst::class.java))
            } catch (e: RuntimeException) {
                Log.w(TAG, "Weckwort nicht gestartet: ${e.javaClass.simpleName}")
            }
        }

        /** Die Seite meldet Beginn und Ende von Gespraech oder Aufnahme. */
        fun mikrofonBelegt(ja: Boolean) {
            // Nur ein beendetes Gespraech loescht den Treffer, nicht eine Meldung ohne Beginn.
            if (belegt && !ja) trefferMs = 0L
            belegt = ja
        }

        /** Wird nach dem Weckwort gerade noch die Frage gesprochen? */
        @Volatile
        var frageLaeuft = false
            private set

        @Volatile
        private var frage: ByteArray? = null

        /** Treffer und Aufnahme vergessen. */
        private fun verwerfen() {
            wunschVerbraucht = true
            trefferMs = 0L
            frage = null
        }

        /**
         * Einmal abholen: null = kein Gespraech gewuenscht, sonst die schon gesprochene Frage
         * (PCM16, 16 kHz, Base64), leer ohne Frage.
         */
        fun wunschAbholen(): String? {
            if (wunschVerbraucht) return null
            wunschVerbraucht = true
            val ton = frage
            frage = null
            if (!WeckwortRegel.wunschGilt(trefferMs, SystemClock.elapsedRealtime())) return null
            return Base64.encodeToString(ton ?: ByteArray(0), Base64.NO_WRAP)
        }

        fun stand(ctx: Context): String = JSONObject()
            .put("an", an(ctx))
            .put("laeuft", laeuft)
            .put("mikrofon", mikrofonErlaubt(ctx))
            .put("nach_vorn", Settings.canDrawOverlays(ctx))
            .put("treffer", speicher(ctx).getInt("treffer", 0))
            .toString()
    }
}
