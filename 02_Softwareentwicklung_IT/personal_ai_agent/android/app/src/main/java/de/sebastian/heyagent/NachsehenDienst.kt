package de.sebastian.heyagent

import android.accessibilityservice.AccessibilityService
import android.annotation.SuppressLint
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.graphics.Color
import android.graphics.PixelFormat
import android.graphics.Rect
import android.os.Build
import android.os.Bundle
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
import android.widget.Toast
import androidx.core.content.ContextCompat

/**
 * Bedienungshilfe "Am Handy nachsehen" (Issue #65).
 *
 * Ohne laufenden Auftrag tut der Dienst nichts. Im Auftrag zeigt er eine Leiste und liest nur das Fenster
 * der gewaehlten App. Regeln: [NachsehenRegel].
 * - Mitlesen: Nur ein Tipp auf "Seite lesen" liest. Der Dienst bedient nichts.
 * - Selbst suchen (nach Zustimmung): Er oeffnet die Suche der App, schreibt den Begriff in ein erkanntes
 *   Suchfeld, blaettert und liest. Sonst bedient er nichts. Regeln: [SuchRegel], [SuchAblauf].
 */
class NachsehenDienst : AccessibilityService() {

    private val uhr = Handler(Looper.getMainLooper())
    private val speicher by lazy { NachsehenSpeicher(this) }
    private var auftrag: NachsehenAuftrag? = null
    private var leiste: View? = null
    private var stand: TextView? = null
    private var suche: Suche? = null

    private class Suche(val app: SuchApp, val begriff: String) {
        val ablauf = SuchAblauf(app)
    }

    private val takt = Runnable { suchTakt() }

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
            suche = null
            return false
        }
        uhr.postDelayed(zeitAus, NachsehenAuftrag.DAUER_MS)
        return true
    }

    /** Wie [beginnen], sucht aber selbst nach [begriff]. Nur nach der Zustimmung im Dialog. */
    fun suchen(app: SuchApp, appName: String, begriff: String): Boolean {
        if (!speicher.suchenErlaubt) return false
        abbrechen("ersetzt")
        suche = Suche(app, begriff)
        if (!beginnen(app.paket, appName)) {
            suche = null
            return false
        }
        uhr.postDelayed(takt, SuchAblauf.TAKT_MS)
        return true
    }

    private fun suchTakt() {
        val s = suche ?: return
        val a = auftrag ?: return
        if (!speicher.suchenErlaubt || !NachsehenRegel.erlaubt(a.paket, speicher.freigegeben())) {
            return abbrechen("nicht freigegeben")
        }
        val weiter = try {
            schritt(s, a)
        } catch (e: RuntimeException) {
            Log.w(TAG, "Suche fehlgeschlagen: ${e.javaClass.simpleName}")
            gescheitert("Fehler beim Suchen")
            false
        }
        if (weiter) uhr.postDelayed(takt, SuchAblauf.TAKT_MS)
    }

    /** false = Suche ist zu Ende. */
    private fun schritt(s: Suche, a: NachsehenAuftrag): Boolean {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) clearCache()
        val wurzel = fensterVon(a.paket)
        val elemente = wurzel?.let(::alle).orEmpty()
        val felder = elemente.map { merkmale(it) }
        val feld = SuchRegel.eindeutigesFeld(felder, s.app)?.let { elemente[it] }
        val knopf = wurzel?.let { w -> elemente.firstNotNullOfOrNull { suchknopf(it, w, s.app) } }
        val entwurf = felder.any { SuchRegel.istEntwurf(it) }
        val imChat = feld == null && felder.any { it.sichtbar && it.editierbar }
        when (s.ablauf.naechster(Sicht(wurzel != null, feld != null, knopf != null, entwurf, imChat))) {
            Schritt.WARTEN -> Unit
            Schritt.KNOPF -> knopf?.performAction(AccessibilityNodeInfo.ACTION_CLICK)
            Schritt.ZURUECK -> performGlobalAction(GLOBAL_ACTION_BACK)
            Schritt.EINGEBEN -> if (feld == null || !eingeben(feld, s)) {
                gescheitert("Suchfeld nimmt nichts an")
                return false
            }
            Schritt.LESEN -> {
                seiteLesen()
                if (auftrag == null) return false
                if (elemente.none(::blaettern)) {
                    fertig()
                    return false
                }
            }
            Schritt.FERTIG -> {
                fertig()
                return false
            }
            Schritt.KEIN_FENSTER -> {
                gescheitert("App nicht zu sehen")
                return false
            }
            Schritt.KEIN_SUCHFELD -> {
                gescheitert("kein Suchfeld gefunden")
                return false
            }
        }
        return true
    }

    private fun eingeben(feld: AccessibilityNodeInfo, s: Suche): Boolean {
        feld.performAction(AccessibilityNodeInfo.ACTION_FOCUS)
        val inhalt = Bundle().apply {
            putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, s.begriff)
        }
        if (!feld.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, inhalt)) return false
        if (s.app.eingabetaste && Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            feld.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.id)
        }
        return true
    }

    /** Blaettert eine Liste weiter. Seitenwechsler (Reiter) bleiben unberuehrt. */
    private fun blaettern(k: AccessibilityNodeInfo): Boolean {
        val art = k.className?.toString().orEmpty()
        if (!k.isScrollable || !k.isVisibleToUser || art.contains("Pager") || art.contains("Horizontal")) return false
        if (k.collectionInfo?.rowCount == 1) return false
        return k.performAction(AccessibilityNodeInfo.ACTION_SCROLL_FORWARD)
    }

    /** Das anzutippende Element, wenn [k] ein Suchknopf ist und auf dem Weg dorthin nichts Gesperrtes liegt. */
    private fun suchknopf(k: AccessibilityNodeInfo, wurzel: AccessibilityNodeInfo, app: SuchApp): AccessibilityNodeInfo? {
        val e = merkmale(k)
        if (!SuchRegel.istSuchknopf(e.copy(oben = true), app)) return null       // billige Vorpruefung
        val eltern = generateSequence(k) { it.parent }.take(NachsehenRegel.MAX_TIEFE).toList()
        val ziel = eltern.take(4).indexOfFirst { it.isClickable && it.isEnabled }
        if (ziel < 0) return null
        val fenster = Rect().also(wurzel::getBoundsInScreen)
        val lage = Rect().also(k::getBoundsInScreen)
        val genau = e.copy(
            oben = lage.bottom <= fenster.top + fenster.height() / 4,
            inListe = eltern.drop(1).any { it.isScrollable },
        )
        return if (SuchRegel.istSuchknopf(genau, app, eltern.take(ziel + 1).map(::merkmale))) eltern[ziel] else null
    }

    private fun alle(wurzel: AccessibilityNodeInfo): List<AccessibilityNodeInfo> {
        val ziel = mutableListOf<AccessibilityNodeInfo>()
        fun gehe(k: AccessibilityNodeInfo, tiefe: Int) {
            if (ziel.size >= NachsehenRegel.MAX_KNOTEN || tiefe > NachsehenRegel.MAX_TIEFE) return
            ziel += k
            for (i in 0 until k.childCount) k.getChild(i)?.let { gehe(it, tiefe + 1) }
        }
        gehe(wurzel, 0)
        return ziel
    }

    private fun merkmale(k: AccessibilityNodeInfo) = SuchElement(
        id = k.viewIdResourceName,
        text = k.text?.toString(),
        hinweis = k.hintText?.toString(),
        beschreibung = k.contentDescription?.toString(),
        editierbar = k.isEditable,
        geheim = k.isPassword,
        sichtbar = k.isVisibleToUser,
    )

    private fun gescheitert(grund: String) {
        abbrechen(grund)
        Toast.makeText(this, getString(R.string.nachsehen_suche_gescheitert, grund), Toast.LENGTH_LONG).show()
        zurueckZurApp()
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
        if (suche == null) stand?.text = when (ergebnis) {
            Lesung.GELESEN -> getString(R.string.nachsehen_gelesen, a.seiten)
            Lesung.VOLL -> getString(R.string.nachsehen_voll)
            Lesung.FALSCHE_APP -> getString(R.string.nachsehen_falsche_app, a.appName)
            else -> getString(R.string.nachsehen_nichts_neues)
        }
    }

    private fun fertig() {
        val a = auftrag ?: return
        val begriff = suche?.begriff
        aufraeumen()
        speicher.protokollieren(a.paket, a.seiten, a.zeichen, if (begriff == null) "fertig" else "selbst gesucht")
        if (a.seiten > 0) {
            ablage.ablegen(Gelesen(a.appName, a.text(), begriff), SystemClock.elapsedRealtime())
            uhr.removeCallbacks(ablageAus)
            uhr.postDelayed(ablageAus, NachsehenAblage.HALTBAR_MS)
        }
        zurueckZurApp()
    }

    private fun zurueckZurApp() {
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
        suche = null
        uhr.removeCallbacks(zeitAus)
        uhr.removeCallbacks(takt)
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
            this.text = suche?.let { getString(R.string.nachsehen_leiste_suche, appName, it.begriff) }
                ?: getString(R.string.nachsehen_leiste, appName)
        }
        val knoepfe = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL
            if (suche == null) {
                addView(knopf(R.string.nachsehen_seite_lesen) { seiteLesen() })
                addView(knopf(R.string.nachsehen_fertig) { fertig() })
            }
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
