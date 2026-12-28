package de.sebastian.heyagent

import android.accessibilityservice.AccessibilityService
import android.annotation.SuppressLint
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Color
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.util.Log
import android.view.Gravity
import android.view.View
import android.view.WindowManager
import android.view.accessibility.AccessibilityEvent
import android.view.accessibility.AccessibilityNodeInfo
import android.view.accessibility.AccessibilityWindowInfo
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.core.content.ContextCompat

/**
 * Bedienungshilfe "Am Handy nachsehen" (Issue #65, Stufe 1): liest nur. Kein Tippen, Wischen oder
 * Schreiben in fremden Apps (canPerformGestures=false, kein performAction).
 *
 * Ohne laufenden Auftrag tut der Dienst nichts. Im Auftrag zeigt er eine Leiste; nur ein Tipp auf
 * "Seite lesen" liest, und nur das Fenster der gewaehlten App. Regeln: [NachsehenRegel].
 */
class NachsehenDienst : AccessibilityService() {

    private val uhr = Handler(Looper.getMainLooper())
    private val speicher by lazy { NachsehenSpeicher(this) }
    private var auftrag: NachsehenAuftrag? = null
    private var leiste: View? = null
    private var stand: TextView? = null

    private val zeitAus = Runnable { abbrechen("Zeit abgelaufen") }

    private val bildschirmAus = object : BroadcastReceiver() {
        override fun onReceive(context: Context?, intent: Intent?) = abbrechen("Bildschirm aus")
    }

    override fun onServiceConnected() {
        super.onServiceConnected()
        instanz = this
        ContextCompat.registerReceiver(
            this, bildschirmAus, IntentFilter(Intent.ACTION_SCREEN_OFF), ContextCompat.RECEIVER_NOT_EXPORTED,
        )
    }

    /** Ereignisse fremder Apps werden bewusst nicht ausgewertet. */
    override fun onAccessibilityEvent(event: AccessibilityEvent?) = Unit

    override fun onInterrupt() = Unit

    override fun onDestroy() {
        abbrechen("Dienst beendet")
        ablage.leeren()
        if (instanz === this) {
            instanz = null
            runCatching { unregisterReceiver(bildschirmAus) }
        }
        super.onDestroy()
    }

    /** Beginnt einen Auftrag und zeigt die Leiste. false = nicht erlaubt oder Leiste nicht moeglich. */
    fun beginnen(paket: String, appName: String): Boolean {
        abbrechen("ersetzt")
        ablage.leeren()
        if (!NachsehenRegel.erlaubt(paket, speicher.freigegeben())) return false
        auftrag = NachsehenAuftrag(paket, appName, SystemClock.elapsedRealtime())
        if (!leisteZeigen(appName)) {
            auftrag = null
            return false
        }
        uhr.postDelayed(zeitAus, NachsehenAuftrag.DAUER_MS)
        return true
    }

    /** Beendet den Auftrag und verwirft alles Gelesene. */
    fun abbrechen(grund: String) {
        val a = auftrag ?: return
        aufraeumen()
        speicher.protokollieren(a.paket, a.seiten, a.zeichen, "verworfen: $grund")
    }

    private fun seiteLesen() {
        val a = auftrag ?: return
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) clearCache()
        val wurzel = fensterVon(a.paket)
        val ergebnis = try {
            a.seiteLesen(wurzel?.packageName?.toString(), speicher.freigegeben(), SystemClock.elapsedRealtime()) {
                wurzel?.let { NachsehenRegel.zeilen(knoten(it)) }.orEmpty()
            }
        } catch (e: RuntimeException) {
            Log.w(TAG, "Lesen fehlgeschlagen: ${e.javaClass.simpleName}")
            Lesung.NICHTS_NEUES
        }
        when (ergebnis) {
            Lesung.ABGELAUFEN -> return abbrechen("Zeit abgelaufen")
            Lesung.NICHT_FREIGEGEBEN -> return abbrechen("nicht freigegeben")
            else -> Unit
        }
        stand?.text = when (ergebnis) {
            Lesung.GELESEN -> getString(R.string.nachsehen_gelesen, a.seiten)
            Lesung.VOLL -> getString(R.string.nachsehen_voll)
            Lesung.FALSCHE_APP -> getString(R.string.nachsehen_falsche_app, a.appName)
            else -> getString(R.string.nachsehen_nichts_neues)
        }
    }

    private fun fertig() {
        val a = auftrag ?: return
        aufraeumen()
        speicher.protokollieren(a.paket, a.seiten, a.zeichen, "fertig")
        if (a.seiten > 0) {
            ablage.ablegen(Gelesen(a.appName, a.text()), SystemClock.elapsedRealtime())
            uhr.removeCallbacks(ablageAus)
            uhr.postDelayed(ablageAus, NachsehenAblage.HALTBAR_MS)
        }
        try {
            startActivity(
                Intent(this, MainActivity::class.java)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            )
        } catch (e: RuntimeException) {
            Log.w(TAG, "Rueckkehr zur App nicht moeglich: ${e.javaClass.simpleName}")
        }
    }

    private fun aufraeumen() {
        auftrag = null
        uhr.removeCallbacks(zeitAus)
        leiste?.let { ansicht -> runCatching { getSystemService(WindowManager::class.java).removeView(ansicht) } }
        leiste = null
        stand = null
    }

    /** Das sichtbare App-Fenster genau dieser App (keine Leiste, keine Tastatur, keine zweite App daneben). */
    private fun fensterVon(paket: String): AccessibilityNodeInfo? =
        windows.asSequence()
            .filter { it.type == AccessibilityWindowInfo.TYPE_APPLICATION }
            .mapNotNull { it.root }
            .firstOrNull { it.packageName?.toString() == paket }

    private fun knoten(info: AccessibilityNodeInfo): LeseKnoten = LeseKnoten(
        text = info.text?.toString(),
        beschreibung = info.contentDescription?.toString(),
        geheim = info.isPassword,
        editierbar = info.isEditable,
        sichtbar = info.isVisibleToUser,
        kinder = { (0 until info.childCount).asSequence().mapNotNull { info.getChild(it) }.map(::knoten) },
    )

    @SuppressLint("SetTextI18n")
    private fun leisteZeigen(appName: String): Boolean {
        val rand = (12 * resources.displayMetrics.density).toInt()
        val text = TextView(this).apply {
            setTextColor(Color.WHITE)
            this.text = getString(R.string.nachsehen_leiste, appName)
        }
        val knoepfe = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            addView(knopf(R.string.nachsehen_seite_lesen) { seiteLesen() })
            addView(knopf(R.string.nachsehen_fertig) { fertig() })
            addView(knopf(R.string.nachsehen_verwerfen) { abbrechen("vom Nutzer") })
        }
        val kasten = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            setBackgroundColor(Color.rgb(20, 40, 30))
            setPadding(rand, rand, rand, rand)
            addView(text)
            addView(knoepfe)
        }
        val lage = WindowManager.LayoutParams(
            WindowManager.LayoutParams.MATCH_PARENT,
            WindowManager.LayoutParams.WRAP_CONTENT,
            WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE,
            PixelFormat.TRANSLUCENT,
        ).apply { gravity = Gravity.BOTTOM }
        return try {
            getSystemService(WindowManager::class.java).addView(kasten, lage)
            leiste = kasten
            stand = text
            true
        } catch (e: RuntimeException) {
            Log.w(TAG, "Leiste nicht moeglich: ${e.javaClass.simpleName}")
            false
        }
    }

    private fun knopf(beschriftung: Int, aktion: () -> Unit) = Button(this).apply {
        setText(beschriftung)
        isAllCaps = false
        layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
        setOnClickListener { aktion() }
    }

    companion object {
        private const val TAG = "HeyAgent"

        /** Nur gesetzt, solange der Nutzer die Bedienungshilfe eingeschaltet hat. */
        @Volatile
        var instanz: NachsehenDienst? = null
            private set

        val ablage = NachsehenAblage()
        private val ablageAus = Runnable { ablage.leeren() }
    }
}
