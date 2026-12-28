package de.sebastian.heyagent

import android.app.Activity
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import android.util.Log
import android.widget.Toast
import androidx.appcompat.app.AlertDialog

/**
 * Native Dialoge zu "Am Handy nachsehen" (Issue #65). Freigaben und die Wahl der App laufen nur hier,
 * nie ueber die Seite: Die Seite darf den Ablauf bloss anstossen.
 */
class NachsehenDialoge(private val activity: Activity) {

    private data class App(val paket: String, val name: String)

    private val speicher = NachsehenSpeicher(activity)
    private var offen: AlertDialog? = null

    fun starten() {
        if (offen?.isShowing == true) return
        when {
            NachsehenDienst.instanz == null -> einschaltenAnbieten()
            speicher.freigegeben().isEmpty() -> freigaben()
            else -> appWaehlen()
        }
    }

    /** Selbst suchen: nur bekannte Apps, nur freigegebene, beim ersten Mal nur nach ausdruecklichem Ja. */
    fun suchen(kennung: String?, roh: String?) {
        if (offen?.isShowing == true) return
        val app = SuchApp.zu(kennung) ?: return
        val begriff = SuchRegel.begriff(roh) ?: return
        when {
            NachsehenDienst.instanz == null -> einschaltenAnbieten()
            !NachsehenRegel.erlaubt(app.paket, speicher.freigegeben()) -> {
                Toast.makeText(activity, R.string.nachsehen_erst_freigeben, Toast.LENGTH_LONG).show()
                freigaben()
            }
            !speicher.suchenErlaubt -> zustimmen { sucheBeginnen(app, begriff) }
            else -> sucheBeginnen(app, begriff)
        }
    }

    private fun zustimmen(danach: () -> Unit) {
        offen = AlertDialog.Builder(activity)
            .setTitle(R.string.nachsehen_suchen_titel)
            .setMessage(R.string.nachsehen_suchen_text)
            .setPositiveButton(R.string.nachsehen_suchen_ja) { _, _ ->
                speicher.suchenErlaubt = true
                danach()
            }
            .setNegativeButton(R.string.mikro_abbrechen, null)
            .show()
    }

    private fun sucheBeginnen(app: SuchApp, begriff: String) {
        val start = if (app.adresse != null) {
            Intent(Intent.ACTION_VIEW, Uri.parse(app.adresse)).setPackage(app.paket)
        } else {
            activity.packageManager.getLaunchIntentForPackage(app.paket)
        }
        val name = installierteApps().firstOrNull { it.paket == app.paket }?.name
        val dienst = NachsehenDienst.instanz
        if (start == null || name == null || dienst == null || !dienst.suchen(app, name, begriff)) {
            Toast.makeText(activity, R.string.nachsehen_geht_nicht, Toast.LENGTH_LONG).show()
            return
        }
        if (!oeffnen(start)) dienst.abbrechen("App nicht geöffnet")
    }

    fun schliessen() {
        offen?.dismiss()
        offen = null
    }

    private fun einschaltenAnbieten() {
        offen = AlertDialog.Builder(activity)
            .setTitle(R.string.nachsehen_titel)
            .setMessage(R.string.nachsehen_einschalten)
            .setPositiveButton(R.string.mikro_einstellungen) { _, _ ->
                oeffnen(Intent(Settings.ACTION_ACCESSIBILITY_SETTINGS))
            }
            .setNegativeButton(R.string.mikro_abbrechen, null)
            .show()
    }

    private fun appWaehlen() {
        val frei = speicher.freigegeben()
        val apps = installierteApps().filter { it.paket in frei }
        if (apps.isEmpty()) return freigaben()
        offen = AlertDialog.Builder(activity)
            .setTitle(R.string.nachsehen_welche_app)
            .setItems(apps.map { it.name }.toTypedArray()) { _, i -> beginnen(apps[i]) }
            .setPositiveButton(R.string.nachsehen_freigaben) { _, _ -> freigaben() }
            .setNeutralButton(R.string.nachsehen_protokoll) { _, _ -> protokoll() }
            .setNegativeButton(R.string.mikro_abbrechen, null)
            .show()
    }

    private fun freigaben() {
        val apps = installierteApps()
        val gewaehlt = speicher.freigegeben().toMutableSet()
        offen = AlertDialog.Builder(activity)
            .setTitle(R.string.nachsehen_freigaben_titel)
            .setMultiChoiceItems(
                apps.map { it.name }.toTypedArray(),
                BooleanArray(apps.size) { apps[it].paket in gewaehlt },
            ) { _, i, an -> if (an) gewaehlt.add(apps[i].paket) else gewaehlt.remove(apps[i].paket) }
            .setPositiveButton(R.string.key_speichern) { _, _ ->
                speicher.freigeben(gewaehlt)
                if (gewaehlt.isNotEmpty()) appWaehlen()
            }
            .setNegativeButton(R.string.mikro_abbrechen, null)
            .show()
    }

    private fun protokoll() {
        offen = AlertDialog.Builder(activity)
            .setTitle(R.string.nachsehen_protokoll)
            .setMessage(speicher.protokoll().joinToString("\n\n").ifEmpty { activity.getString(R.string.nachsehen_leer) })
            .setPositiveButton(android.R.string.ok, null)
            .apply {
                if (speicher.suchenErlaubt) {
                    setNeutralButton(R.string.nachsehen_suchen_nein) { _, _ -> speicher.suchenErlaubt = false }
                }
            }
            .show()
    }

    private fun beginnen(app: App) {
        val start = activity.packageManager.getLaunchIntentForPackage(app.paket)
        val dienst = NachsehenDienst.instanz
        if (start == null || dienst == null || !dienst.beginnen(app.paket, app.name)) {
            Toast.makeText(activity, R.string.nachsehen_geht_nicht, Toast.LENGTH_LONG).show()
            return
        }
        if (!oeffnen(start)) dienst.abbrechen("App nicht geöffnet")
    }

    /** Apps mit Startsymbol, ohne die fest gesperrten. */
    private fun installierteApps(): List<App> {
        val pm = activity.packageManager
        return pm.queryIntentActivities(Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)
            .map { App(it.activityInfo.packageName, it.loadLabel(pm).toString()) }
            .distinctBy { it.paket }
            .filterNot { NachsehenRegel.gesperrt(it.paket) }
            .sortedBy { it.name.lowercase() }
    }

    private fun oeffnen(absicht: Intent): Boolean = try {
        activity.startActivity(absicht)
        true
    } catch (e: RuntimeException) {
        Log.w("HeyAgent", "Nachsehen: Oeffnen fehlgeschlagen (${e.javaClass.simpleName})")
        false
    }
}
