package de.sebastian.heyagent

import android.content.Context
import android.util.Log
import androidx.work.CoroutineWorker
import androidx.work.ExistingWorkPolicy
import androidx.work.OneTimeWorkRequestBuilder
import androidx.work.WorkManager
import androidx.work.WorkerParameters
import java.time.Instant
import java.time.ZoneId
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import org.json.JSONObject

/**
 * Haelt das Backend verfuegbar (Issue #17). Motorolas Akku-App beendet Termux zur vollen Stunde, trotz
 * Akku-Ausnahme und Wakelock. Hey Agent selbst wird nicht beendet und stoesst den Start kurz danach
 * unsichtbar wieder an. Abschaltbar im Checks-Fenster, damit ein bewusst beendetes Backend aus bleibt.
 */
object BackendWache {
    private const val ARBEIT = "backend-wache"
    private const val SPEICHER = "backend_wache"
    private const val TAG = "HeyAgent"

    private fun speicher(ctx: Context) = ctx.getSharedPreferences(SPEICHER, Context.MODE_PRIVATE)

    fun an(ctx: Context): Boolean = speicher(ctx).getBoolean("an", true)

    fun schalten(ctx: Context, an: Boolean) {
        speicher(ctx).edit().putBoolean("an", an).apply()
        if (an) planen(ctx) else WorkManager.getInstance(ctx).cancelUniqueWork(ARBEIT)
    }

    /** Beim App-Start: Ein schon geplanter Lauf bleibt, ein fehlender kommt dazu. */
    fun planen(ctx: Context) = einreihen(ctx, ExistingWorkPolicy.KEEP)

    /** Aus dem laufenden Worker: anhaengen, denn REPLACE wuerde ihn selbst abbrechen. */
    fun naechstenPlanen(ctx: Context) = einreihen(ctx, ExistingWorkPolicy.APPEND_OR_REPLACE)

    private fun einreihen(ctx: Context, regel: ExistingWorkPolicy) {
        if (!an(ctx)) return
        val warten = BackendWacheRegel.wartezeitMs(Instant.now(), ZoneId.systemDefault())
        val arbeit = OneTimeWorkRequestBuilder<BackendWacheWorker>()
            .setInitialDelay(warten, TimeUnit.MILLISECONDS)
            .build()
        WorkManager.getInstance(ctx).enqueueUniqueWork(ARBEIT, regel, arbeit)
    }

    fun nachsehen(ctx: Context) {
        val ergebnis = BackendWacheRegel.pruefen(HttpHealthPruefer(), TermuxLauncher(ctx))
        Log.i(TAG, "Backend-Wache: $ergebnis")
        val p = speicher(ctx)
        val neu = p.edit().putLong("geprueft_ms", System.currentTimeMillis()).putString("ergebnis", ergebnis.name)
        if (ergebnis == WacheErgebnis.ANGESTOSSEN) {
            neu.putInt("neustarts", p.getInt("neustarts", 0) + 1).putLong("neustart_ms", System.currentTimeMillis())
        }
        neu.apply()
    }

    /** Fuer die Anzeige im Checks-Fenster; 0 = noch nie. */
    fun stand(ctx: Context): String {
        val p = speicher(ctx)
        return JSONObject()
            .put("an", an(ctx))
            .put("geprueft_ms", p.getLong("geprueft_ms", 0L))
            .put("ergebnis", p.getString("ergebnis", ""))
            .put("neustarts", p.getInt("neustarts", 0))
            .put("neustart_ms", p.getLong("neustart_ms", 0L))
            .toString()
    }
}

class BackendWacheWorker(ctx: Context, params: WorkerParameters) : CoroutineWorker(ctx, params) {
    override suspend fun doWork(): Result {
        try {
            if (BackendWache.an(applicationContext)) {
                withContext(Dispatchers.IO) { BackendWache.nachsehen(applicationContext) }
            }
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            Log.w("HeyAgent", "Backend-Wache: ${e.javaClass.simpleName}")
        }
        BackendWache.naechstenPlanen(applicationContext)
        return Result.success()
    }
}
