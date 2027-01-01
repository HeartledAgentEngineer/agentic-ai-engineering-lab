package de.sebastian.heyagent

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.ApplicationInfo
import android.content.pm.PackageManager
import android.graphics.Bitmap
import android.media.AudioManager
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.text.InputType
import android.util.Log
import android.view.View
import android.print.PrintManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebMessage
import android.webkit.WebMessagePort
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.ProgressBar
import android.widget.TextView
import android.widget.Toast
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AlertDialog
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.health.connect.client.PermissionController
import androidx.lifecycle.lifecycleScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/**
 * Vollbild-WebView auf das lokale Backend (Termux, 127.0.0.1:8080).
 *
 * Ablauf: (ggf. einmalig API-Schluessel erfragen) -> BackendWaechter prueft /health,
 * startet bei Bedarf Termux und wartet bis zu 60 s -> WebView laedt die Seite.
 * Waehrenddessen zeigt ein Ladebildschirm den Status; bei Misserfolg eine klare
 * Meldung mit den Knoepfen "Termux oeffnen" und "Erneut versuchen".
 */
class MainActivity : AppCompatActivity() {

    private lateinit var webView: WebView
    private var ausgangAbmelden: (() -> Unit)? = null
    private var orbiAudioPort: WebMessagePort? = null
    private val orbiAnrufAudio by lazy {
        val audio = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        OrbiAnrufAudioModus({ audio.mode }, { audio.mode = it })
    }
    private lateinit var ladeAnsicht: View
    private lateinit var ladeFortschritt: ProgressBar
    private lateinit var ladeStatus: TextView
    private lateinit var knopfTermux: Button
    private lateinit var knopfErneut: Button

    private lateinit var keySpeicher: KeySpeicher
    private lateinit var termux: TermuxLauncher

    @Volatile
    private var beendet = false

    @Volatile
    private var laeuft = false

    /** Was gerade angezeigt wird (nur auf dem UI-Thread gesetzt). Start = Ladebildschirm. */
    private var ansicht = Ansicht.LADEN

    /** Laeuft gerade eine Nachkontrolle (onResume)? Verhindert doppelte Pruefungen. */
    @Volatile
    private var nachkontrolleLaeuft = false

    /** Mikrofon-Anfrage der Seite, die auf den Android-Dialog wartet. */
    private var offeneMikrofonAnfrage: PermissionRequest? = null

    /**
     * Android-Dialog "Hey Agent darf Audio aufnehmen?". Nach zweimaligem Ablehnen zeigt Android
     * ihn nicht mehr (shouldShowRequestPermissionRationale ist dann false) - dann bietet die App
     * die App-Einstellungen an.
     */
    private val mikrofonErlaubnis =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { erlaubt ->
            val anfrage = offeneMikrofonAnfrage
            offeneMikrofonAnfrage = null
            if (erlaubt) {
                anfrage?.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
            } else {
                anfrage?.deny()
                if (!shouldShowRequestPermissionRationale(Manifest.permission.RECORD_AUDIO)) {
                    einstellungenAnbieten()
                }
            }
        }

    /** Datei-Anfrage der Seite (Bueroklammer), die auf die Android-Dateiauswahl wartet. */
    private var offeneDateiAuswahl: ValueCallback<Array<Uri>>? = null

    /**
     * Android-Dateiauswahl (Fotos, Downloads, Drive ...). Sie braucht keine Speicher-Erlaubnis:
     * Android gibt der App nur die gewaehlten Dateien frei, und nur fuer diesen einen Zugriff.
     */
    private val dateiAuswahl =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { ergebnis ->
            val rueckruf = offeneDateiAuswahl
            offeneDateiAuswahl = null
            val daten = ergebnis.data
            val clip = daten?.clipData
            val mehrere = if (clip == null) emptyList() else (0 until clip.itemCount).mapNotNull { clip.getItemAt(it).uri }
            val auswahl = DateiAuswahlRegel.gewaehlt(ergebnis.resultCode == Activity.RESULT_OK, daten?.data, mehrere)
            rueckruf?.onReceiveValue(auswahl?.toTypedArray())
        }

    /** Aus dem Alltags-Pop-up geoeffnet: die Seite startet mit ?alltag=aufnahme (S7). */
    private var alltagAufnahme = false

    /** Benachrichtigungen pro App-Start hoechstens einmal erfragen. */
    private var benachrichtigungGefragt = false
    private var bildschirmGefragt = false

    /** Android-13-Dialog "Hey Agent darf Benachrichtigungen senden?" (erst beim Alltagsprotokoll). */
    private val benachrichtigungErlaubnis =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { erlaubt ->
            if (erlaubt) AlltagErinnerung.aktualisieren(this)
        }

    /** "Am Handy nachsehen" (Issue #65): Freigaben und App-Wahl laufen nur ueber native Dialoge. */
    private val nachsehen by lazy { NachsehenDialoge(this) }

    private val schlafLeser by lazy { SchlafLeser(this) }

    /** Schlaf wird pro App-Start einmal still abgeglichen (nur mit erteilter Erlaubnis). */
    private var schlafAutomatischVersucht = false

    /** Mi-Fitness-Automatik (12.11.2026): Zeitpunkt des letzten automatischen Oeffnens. */
    private var miFitnessZuletztMs = 0L

    /** Zeitpunkt der letzten Beruehrung der Seite (0 = noch keine). */
    @Volatile
    private var letzteBeruehrungMs = 0L

    /** Meldet die Seite eine laufende Aufnahme (Bruecke)? Dann kein Vordergrund-Wechsel. */
    @Volatile
    private var aufnahmeLaeuft = false

    /**
     * Pruef-Raster fuer den Mi-Fitness-Abgleich (15.11.2026): statt direkt nach
     * dem Laden zu wechseln, wird alle 5 s geprueft (hoechstens 60 s lang) - der
     * Wechsel kommt so erst, wenn Sebastian nicht gerade tippt oder aufnimmt.
     */
    private val miFitnessPruefer = Handler(Looper.getMainLooper())
    private var miFitnessPruefungen = 0
    private val miFitnessAuftrag = object : Runnable {
        override fun run() {
            if (beendet || ansicht != Ansicht.SEITE) return
            miFitnessPruefungen += 1
            if (miFitnessOeffnenWennFaellig()) return
            if (miFitnessPruefungen * MI_FITNESS_PRUEF_ABSTAND_MS < MI_FITNESS_PRUEF_FENSTER_MS) {
                miFitnessPruefer.postDelayed(this, MI_FITNESS_PRUEF_ABSTAND_MS)
            }
        }
    }

    /** Offscreen-WebView fuer den Bericht-Druck (12.11.2026); wird nach dem Druck verworfen. */
    private var druckWebView: WebView? = null

    /** Health-Connect-Dialog "Hey Agent darf Schlaf lesen?" (nur nach Knopfdruck auf der Seite). */
    private val schlafErlaubnis =
        registerForActivityResult(PermissionController.createRequestPermissionResultContract()) { erteilt ->
            if (erteilt.containsAll(SchlafLeser.ERLAUBNIS)) {
                schlafLesenUndSenden()
                bildschirmAnbieten()
            } else {
                schlafMelden("Keine Erlaubnis für Schlafdaten. Bitte in Health Connect erlauben.")
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)
        randAbstaendeSetzen()

        webView = findViewById(R.id.webview)
        ladeAnsicht = findViewById(R.id.lade_ansicht)
        ladeFortschritt = findViewById(R.id.lade_fortschritt)
        ladeStatus = findViewById(R.id.lade_status)
        knopfTermux = findViewById(R.id.knopf_termux)
        knopfErneut = findViewById(R.id.knopf_erneut)

        keySpeicher = KeySpeicher(this)
        termux = TermuxLauncher(this)
        alltagAufnahme = intent?.getBooleanExtra(AlltagErinnerung.EXTRA_AUFNAHME, false) == true
        AlltagErinnerung.planen(this)
        BackendWache.planen(this)
        WeckwortDienst.starten(this)

        webViewEinrichten()

        knopfTermux.setOnClickListener {
            if (!termux.termuxOeffnen()) {
                Toast.makeText(this, "Termux ist nicht installiert.", Toast.LENGTH_LONG).show()
            }
        }
        knopfErneut.setOnClickListener { backendStarten() }

        // Zurueck-Taste = WebView-Verlauf; erst wenn kein Verlauf mehr da ist, beendet sie die App.
        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (webView.visibility == View.VISIBLE && webView.canGoBack()) {
                    webView.goBack()
                } else {
                    isEnabled = false
                    onBackPressedDispatcher.onBackPressed()
                }
            }
        })

        if (keySpeicher.holen() == null && !keySpeicher.frageUebersprungen()) {
            keyAbfragen { backendStarten() }
        } else {
            backendStarten()
        }
    }

    /**
     * Android 15 (targetSdk 35) zeichnet jede App bis unter Status- und Navigationsleiste.
     * Ohne Abstand lag die Kopfzeile der Seite unter der Benachrichtigungsleiste. Der Abstand
     * nimmt auch die Tastatur (ime) mit, damit das Eingabefeld sichtbar bleibt.
     */
    private fun randAbstaendeSetzen() {
        val wurzel = findViewById<View>(android.R.id.content)
        ViewCompat.setOnApplyWindowInsetsListener(wurzel) { v, insets ->
            val rand = insets.getInsets(
                WindowInsetsCompat.Type.systemBars() or
                    WindowInsetsCompat.Type.displayCutout() or
                    WindowInsetsCompat.Type.ime(),
            )
            v.setPadding(rand.left, rand.top, rand.right, rand.bottom)
            WindowInsetsCompat.CONSUMED
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun webViewEinrichten() {
        // Chrome-Inspektion (chrome://inspect) nur in Debug-Builds.
        if ((applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0) {
            WebView.setWebContentsDebuggingEnabled(true)
        }
        webView.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
            // Vorlesen (TTS-MP3) in der Seite soll ohne Extra-Tipp starten duerfen (Spec 5.5).
            mediaPlaybackRequiresUserGesture = false
            setSupportMultipleWindows(false)
        }
        webView.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(
                view: WebView,
                request: WebResourceRequest,
            ): Boolean {
                val uri = request.url
                if (istBackend(uri)) return false
                // Fremde Adressen nie in unserer WebView (hat Zugriff auf den lokalen Server) laden.
                try {
                    startActivity(Intent(Intent.ACTION_VIEW, uri))
                } catch (e: Exception) {
                    Log.w(TAG, "Externe Adresse nicht geoeffnet: ${e.javaClass.simpleName}")
                }
                return true
            }

            override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {
                orbiAudiokanalSchliessen()
                WeckwortDienst.mikrofonBelegt(false)    // ein Neuladen beendet jedes Gespraech der Seite
                super.onPageStarted(view, url, favicon)
            }

            override fun onPageFinished(view: WebView, url: String?) {
                orbiAudiokanalEinrichten(view, Uri.parse(url.orEmpty()))
                weckwortGespraech()
                if (istBackend(Uri.parse(url.orEmpty()))) MeldungenDienst.senden(applicationContext)
                if (!schlafAutomatischVersucht && istBackend(Uri.parse(url ?: ""))) {
                    schlafAutomatischVersucht = true
                    schlafAbgleichen(fragen = false)
                    // Danach die Uhr anstupsen (Auftrag 12.11.2026): Mi Fitness
                    // kurz oeffnen, syncen lassen, zurueckkommen - der onResume
                    // holt dann die frischen Schlafdaten. Seit 15.11.2026 im
                    // 5-s-Raster und nur, wenn nichts unterbrochen wird.
                    miFitnessPruefungStarten()
                }
            }

            override fun onReceivedError(
                view: WebView,
                request: WebResourceRequest,
                error: WebResourceError,
            ) {
                // Nur Fehler der Hauptseite (nicht einzelner Bilder) fuehren zur Fehleransicht.
                if (request.isForMainFrame) {
                    zeigeFehler("Die Seite konnte nicht geladen werden (${error.description}).")
                }
            }
        }
        webView.webChromeClient = object : WebChromeClient() {
            // Mikrofon fuer die Seite des eigenen Backends (Sprachaufnahme im Chat). Kamera und
            // fremde Seiten nie. Regel: MikrofonRegel (JUnit-getestet).
            override fun onPermissionRequest(request: PermissionRequest) {
                val erlaubt = ContextCompat.checkSelfPermission(
                    this@MainActivity, Manifest.permission.RECORD_AUDIO,
                ) == PackageManager.PERMISSION_GRANTED
                when (MikrofonRegel.entscheide(istBackend(request.origin), request.resources.toList(), erlaubt)) {
                    Freigabe.ERLAUBEN -> request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
                    Freigabe.ANDROID_FRAGEN -> {
                        offeneMikrofonAnfrage?.deny()
                        offeneMikrofonAnfrage = request
                        mikrofonErlaubnis.launch(Manifest.permission.RECORD_AUDIO)
                    }
                    Freigabe.ABLEHNEN -> request.deny()
                }
            }

            // Bueroklammer der Seite: Ohne diese Methode tut <input type="file"> in einer WebView
            // still gar nichts (kein Dialog, keine Fehlermeldung). Nur fuer das eigene Backend.
            override fun onShowFileChooser(
                view: WebView,
                filePathCallback: ValueCallback<Array<Uri>>,
                fileChooserParams: WebChromeClient.FileChooserParams,
            ): Boolean {
                if (!istBackend(Uri.parse(view.url ?: ""))) return false
                // Eine noch offene Anfrage beantworten, sonst reagiert die Seite nie wieder.
                offeneDateiAuswahl?.onReceiveValue(null)
                val typen = DateiAuswahlRegel.mimeTypen(fileChooserParams.acceptTypes)
                val absicht = Intent(Intent.ACTION_GET_CONTENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = DateiAuswahlRegel.intentTyp(typen)
                    if (typen.size > 1) putExtra(Intent.EXTRA_MIME_TYPES, typen.toTypedArray())
                    putExtra(
                        Intent.EXTRA_ALLOW_MULTIPLE,
                        fileChooserParams.mode == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE,
                    )
                }
                return try {
                    offeneDateiAuswahl = filePathCallback
                    dateiAuswahl.launch(absicht)
                    true
                } catch (e: ActivityNotFoundException) {
                    // false = WebView behandelt es selbst; der Rueckruf darf dann nicht kommen.
                    offeneDateiAuswahl = null
                    Log.w(TAG, "Keine Dateiauswahl auf dem Geraet: ${e.javaClass.simpleName}")
                    false
                }
            }
        }
        // Knopf "Mit Uhr abgleichen" der Seite (schlaf.js). Die WebView laedt nur das eigene
        // Backend (fremde Adressen gehen nach aussen); jede Antwort prueft das zusaetzlich.
        webView.addJavascriptInterface(SchlafBruecke(), "HeyAgentSchlaf")
        // PDF vorlesen mit der Stimme auf dem Geraet (readfree.js, Issue #726).
        webView.addJavascriptInterface(leser, "HeyReader")
        // Stand des Alltagsprotokolls (alltag.js) fuer das Pop-up (S7).
        webView.addJavascriptInterface(AlltagBruecke(), "HeyAgentAlltag")
        webView.addJavascriptInterface(NachsehenBruecke(), "HeyAgentNachsehen")
        webView.addJavascriptInterface(WacheBruecke(), "HeyAgentWache")
        webView.addJavascriptInterface(WeckwortBruecke(), "HeyAgentWeckwort")
        webView.addJavascriptInterface(MeldungenBruecke(), "HeyAgentMeldungen")
        // „In Benutzung"-Spur (15.11.2026): solange Sebastian tippt oder wischt,
        // verschiebt sich der Mi-Fitness-Abgleich nach hinten.
        webView.setOnTouchListener { _, _ ->
            letzteBeruehrungMs = System.currentTimeMillis()
            false
        }
    }

    private inner class SchlafBruecke {
        @JavascriptInterface
        fun abgleichen() {
            runOnUiThread { schlafAbgleichen(fragen = true) }
        }
    }

    /** Issue #65: Die Seite darf nur anstossen und das Fertige einmal abholen. */
    private inner class NachsehenBruecke {
        @JavascriptInterface
        fun starten() {
            runOnUiThread { if (istBackend(Uri.parse(webView.url ?: ""))) nachsehen.starten() }
        }

        @JavascriptInterface
        fun suchen(app: String?, begriff: String?) {
            runOnUiThread { if (istBackend(Uri.parse(webView.url ?: ""))) nachsehen.suchen(app, begriff) }
        }

        @JavascriptInterface
        fun abholen() {
            runOnUiThread {
                if (!istBackend(Uri.parse(webView.url ?: ""))) return@runOnUiThread
                val da = NachsehenDienst.ablage.abholen(SystemClock.elapsedRealtime()) ?: return@runOnUiThread
                val json = JSONObject().put("app", da.appName).put("text", da.text).putOpt("begriff", da.begriff)
                seiteAufrufen("window.handyNachsehenZeigen && window.handyNachsehenZeigen($json)")
            }
        }
    }

    /** Issue #17: Schalter und Stand der stuendlichen Backend-Wache. */
    private inner class WacheBruecke {
        @JavascriptInterface
        fun stand(): String = BackendWache.stand(this@MainActivity)

        @JavascriptInterface
        fun schalten(an: Boolean) {
            runOnUiThread { if (istBackend(Uri.parse(webView.url ?: ""))) BackendWache.schalten(this@MainActivity, an) }
        }
    }

    /** Issue #11: Schalter und Stand des Weckworts. */
    private inner class WeckwortBruecke {
        @JavascriptInterface
        fun stand(): String = WeckwortDienst.stand(this@MainActivity)

        @JavascriptInterface
        fun schalten(an: Boolean) {
            runOnUiThread { if (istBackend(Uri.parse(webView.url ?: ""))) weckwortSchalten(an) }
        }
    }

    /** Issue #519: Schalter und Stand; die Texte selbst gehen nie ueber diese Bruecke. */
    private inner class MeldungenBruecke {
        @JavascriptInterface
        fun stand(): String = MeldungenDienst.stand(this@MainActivity)

        @JavascriptInterface
        fun schalten(an: Boolean) {
            runOnUiThread { if (istBackend(Uri.parse(webView.url ?: ""))) meldungenSchalten(an) }
        }
    }

    private fun meldungenSchalten(an: Boolean) {
        MeldungenDienst.schalten(this, an)
        if (!an || MeldungenDienst.zugriff(this)) return
        AlertDialog.Builder(this)
            .setTitle(R.string.meldungen_titel)
            .setMessage(R.string.meldungen_text)
            .setPositiveButton(R.string.mikro_einstellungen) { _, _ ->
                runCatching { startActivity(Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)) }
            }
            .setNegativeButton(R.string.key_spaeter, null)
            .show()
    }

    private val weckwortErlaubnis =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { erlaubt ->
            if (erlaubt) weckwortSchalten(true) else einstellungenAnbieten()
        }

    private fun weckwortSchalten(an: Boolean) {
        val erlaubt = ContextCompat.checkSelfPermission(this, Manifest.permission.RECORD_AUDIO) ==
            PackageManager.PERMISSION_GRANTED
        if (an && !erlaubt) {
            weckwortErlaubnis.launch(Manifest.permission.RECORD_AUDIO)
            return
        }
        WeckwortDienst.schalten(this, an)
        if (an && !Settings.canDrawOverlays(this)) {
            AlertDialog.Builder(this)
                .setTitle(R.string.weckwort_vorn_titel)
                .setMessage(R.string.weckwort_vorn_text)
                .setPositiveButton(R.string.mikro_einstellungen) { _, _ ->
                    runCatching {
                        startActivity(
                            Intent(Settings.ACTION_MANAGE_OVERLAY_PERMISSION, Uri.fromParts("package", packageName, null)),
                        )
                    }
                }
                .setNegativeButton(R.string.key_spaeter, null)
                .show()
        }
    }

    /** Nach dem Weckwort das Gespraech beginnen, sobald die Seite steht. */
    private fun weckwortGespraech() {
        if (beendet || ansicht != Ansicht.SEITE || !istBackend(Uri.parse(webView.url ?: ""))) return
        if (WeckwortDienst.frageLaeuft) {       // erst ausreden lassen
            miFitnessPruefer.postDelayed({ weckwortGespraech() }, 200)
            return
        }
        // Base64 enthaelt keine Anfuehrungszeichen und kann den Aufruf nicht verlassen.
        val frage = WeckwortDienst.wunschAbholen() ?: return
        seiteAufrufen("window.orbiWeckwortGehoert && window.orbiWeckwortGehoert('$frage')")
    }

    /** Nach dem Laden im 5-s-Raster pruefen, ob die Uhr abgeglichen werden darf. */
    private fun miFitnessPruefungStarten() {
        miFitnessPruefungen = 0
        miFitnessPruefer.removeCallbacks(miFitnessAuftrag)
        miFitnessPruefer.postDelayed(miFitnessAuftrag, MI_FITNESS_PRUEF_ABSTAND_MS)
    }

    private inner class AlltagBruecke {
        /** Meldet die Seite eine laufende Aufnahme? (15.11.2026) */
        @JavascriptInterface
        fun beschaeftigt(an: Boolean) {
            aufnahmeLaeuft = an
            WeckwortDienst.mikrofonBelegt(an)
        }

        /** {ok, schlaeft, letzter_eintrag, ...} aus /api/alltag/offen - nur Zeitpunkt und Schlaf. */
        @JavascriptInterface
        fun standSetzen(json: String?) {
            if (json == null || json.length > 2000) return
            runOnUiThread {
                if (!istBackend(Uri.parse(webView.url ?: ""))) return@runOnUiThread
                if (!AlltagErinnerung.standSetzen(this@MainActivity, json)) return@runOnUiThread
                benachrichtigungAnfragen()
                // Bildschirm-Abfrage (Binder-Aufruf) nicht im UI-Thread.
                lifecycleScope.launch(Dispatchers.IO) { AlltagErinnerung.aktualisieren(this@MainActivity) }
            }
        }

        /**
         * Auftrag 12.11.2026: Den Alltagsbericht als PDF exportieren — der
         * Agent macht es selbst aufs Handy. Der Bericht (fertiges HTML) laedt
         * in eine Offscreen-WebView; Androids Druckrahmen bietet dann
         * "In Dateien speichern" (PDF) oder einen Drucker. Kein PC noetig.
         */
        @JavascriptInterface
        fun berichtDrucken(html: String?, name: String?) {
            if (html.isNullOrBlank() || html.length > 3_000_000) return
            val druckName = BerichtDruck.nameSaeubern(name)
            runOnUiThread {
                if (!istBackend(Uri.parse(webView.url ?: ""))) return@runOnUiThread
                try {
                    druckWebView?.destroy()
                    val druck = WebView(this@MainActivity)
                    druck.settings.javaScriptEnabled = false
                    druck.layout(0, 0, 800, 1200)
                    druck.webViewClient = object : WebViewClient() {
                        override fun onPageFinished(view: WebView?, url: String?) {
                            try {
                                val manager = getSystemService(Context.PRINT_SERVICE) as? PrintManager
                                if (manager == null) { Log.w(TAG, "Kein Druckdienst verfuegbar"); return }
                                manager.print(druckName, druck.createPrintDocumentAdapter(druckName), null)
                                Log.i(TAG, "Bericht-Druck geoeffnet: $druckName")
                            } catch (e: Exception) {
                                Log.w(TAG, "Bericht-Druck fehlgeschlagen: ${e.javaClass.simpleName}")
                            }
                        }
                    }
                    druckWebView = druck
                    druck.loadDataWithBaseURL(null, html, "text/html", "utf-8", null)
                } catch (e: Exception) {
                    Log.w(TAG, "Bericht-Druck nicht moeglich: ${e.javaClass.simpleName}")
                }
            }
        }
    }

    private fun benachrichtigungAnfragen() {
        if (benachrichtigungGefragt || AlltagErinnerung.darfBenachrichtigen(this)) return
        benachrichtigungGefragt = true
        benachrichtigungErlaubnis.launch(Manifest.permission.POST_NOTIFICATIONS)
    }

    /** Antippen des Pop-ups bei laufender App (singleTask): Seite mit Aufnahme neu laden. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (!intent.getBooleanExtra(AlltagErinnerung.EXTRA_AUFNAHME, false)) return
        alltagAufnahme = true
        if (ansicht == Ansicht.SEITE) seiteLaden()
    }

    /**
     * Auftrag 12.11.2026: Mi Fitness einmal kurz oeffnen (nur waehrend sie offen
     * ist, synchronisiert die Uhr). Android erlaubt kein stilles Oeffnen aus dem
     * Hintergrund - der kurze Vordergrund-Wechsel beim App-Start ist der saubere
     * Weg; Sebastian geht zurueck und onResume holt die frischen Daten.
     */
    private fun miFitnessOeffnenWennFaellig(): Boolean {
        try {
            val vorlieben = getSharedPreferences("heyagent", MODE_PRIVATE)
            val zuletzt = vorlieben.getLong("mi_fitness_zuletzt", 0L)
            val jetzt = System.currentTimeMillis()
            if (!MiFitnessAutomatik.sollOeffnen(zuletzt, jetzt, aufnahmeLaeuft, letzteBeruehrungMs)) {
                return false
            }
            val absicht = packageManager.getLaunchIntentForPackage(MiFitnessAutomatik.PAKET)
            if (absicht == null) {
                Log.i(TAG, "Mi Fitness ist nicht installiert - Automatik ueberspringt")
                return false
            }
            vorlieben.edit().putLong("mi_fitness_zuletzt", jetzt).apply()
            miFitnessZuletztMs = jetzt
            Log.i(TAG, "Mi-Fitness-Automatik: oeffne Mi Fitness (Sync mit der Uhr)")
            Toast.makeText(this, R.string.mi_fitness_hinweis, Toast.LENGTH_SHORT).show()
            startActivity(absicht)
            return true
        } catch (e: Exception) {
            Log.w(TAG, "Mi Fitness konnte nicht geoeffnet werden: ${e.javaClass.simpleName}")
            return false
        }
    }

    /** Schlaf aus Health Connect holen; ohne Erlaubnis nur dann fragen, wenn [fragen] (Knopf). */
    private fun schlafAbgleichen(fragen: Boolean) {
        if (!SchlafLeser.verfuegbar(this)) {
            if (fragen) schlafMelden("Health Connect ist auf diesem Handy nicht verfügbar.")
            return
        }
        lifecycleScope.launch {
            val erlaubt = try {
                schlafLeser.hatErlaubnis()
            } catch (e: Exception) {
                Log.w(TAG, "Health-Connect-Erlaubnis nicht lesbar: ${e.javaClass.simpleName}")
                false
            }
            // S13: Auf Knopfdruck auch Puls und Hintergrund-Lesen erfragen, falls etwas davon fehlt.
            val zusatzFehlt = fragen && !try {
                schlafLeser.hatAlles()
            } catch (e: Exception) {
                true
            }
            when {
                erlaubt && !zusatzFehlt -> {
                    schlafLesenUndSenden()
                    if (fragen) bildschirmAnbieten()
                }
                fragen -> schlafErlaubnis.launch(schlafLeser.anzufragen())
            }
        }
    }

    /** S13b: Einmal je App-Start den Nutzungsdatenzugriff anbieten (Bildschirm an/aus fuer den Live-Schlaf). */
    private fun bildschirmAnbieten() {
        if (bildschirmGefragt || BildschirmLeser.erlaubt(this)) return
        bildschirmGefragt = true
        AlertDialog.Builder(this)
            .setTitle(R.string.bildschirm_titel)
            .setMessage(R.string.bildschirm_hinweis)
            .setPositiveButton(R.string.bildschirm_einstellungen) { _, _ ->
                try {
                    startActivity(Intent(Settings.ACTION_USAGE_ACCESS_SETTINGS))
                } catch (e: Exception) {
                    Log.w(TAG, "Nutzungsdaten-Einstellung nicht geoeffnet: ${e.javaClass.simpleName}")
                }
            }
            .setNegativeButton(R.string.mikro_abbrechen, null)
            .show()
    }

    private fun schlafLesenUndSenden() {
        lifecycleScope.launch {
            try {
                val naechte = withContext(Dispatchers.IO) { schlafLeser.naechte() }
                // Nur die Anzahl ins Log, keine Zeiten (Gesundheitsdaten).
                Log.i(TAG, "Schlaf: ${naechte.size} Sitzungen an die Seite")
                seiteAufrufen(SchlafUebertragung.jsAufruf(SchlafUebertragung.json(naechte)))
                // Bildschirm-Abfrage (Binder-Aufruf) nicht im UI-Thread.
                withContext(Dispatchers.IO) {
                    AlltagErinnerung.aufwachenMerken(this@MainActivity, naechte.map { it.ende })
                    AlltagErinnerung.aktualisieren(this@MainActivity)
                }
            } catch (e: Exception) {
                Log.w(TAG, "Schlaf lesen fehlgeschlagen: ${e.javaClass.simpleName}")
                schlafMelden("Schlafdaten konnten nicht gelesen werden.")
            }
        }
    }

    private fun schlafMelden(text: String) = seiteAufrufen(SchlafUebertragung.meldungAufruf(text))

    /** JavaScript nur in die Seite des eigenen Backends geben. */
    private fun seiteAufrufen(code: String) {
        if (istBackend(Uri.parse(webView.url ?: ""))) webView.evaluateJavascript(code, null)
    }

    private fun istBackend(uri: Uri): Boolean =
        uri.scheme == "http" &&
            (uri.host == AppKonfig.BACKEND_HOST || uri.host == "localhost") &&
            uri.port == AppKonfig.BACKEND_PORT

    /** Mikrofon dauerhaft abgelehnt: direkt in die App-Einstellungen (Berechtigungen) fuehren. */
    private fun einstellungenAnbieten() {
        AlertDialog.Builder(this)
            .setTitle(R.string.mikro_titel)
            .setMessage(R.string.mikro_hinweis)
            .setPositiveButton(R.string.mikro_einstellungen) { _, _ ->
                try {
                    startActivity(
                        Intent(
                            Settings.ACTION_APPLICATION_DETAILS_SETTINGS,
                            Uri.fromParts("package", packageName, null),
                        ),
                    )
                } catch (e: Exception) {
                    Log.w(TAG, "App-Einstellungen nicht geoeffnet: ${e.javaClass.simpleName}")
                }
            }
            .setNegativeButton(R.string.mikro_abbrechen, null)
            .show()
    }

    /** Einfache Eingabemaske fuer den API-Schluessel (Passwortfeld). */
    private fun keyAbfragen(danach: () -> Unit) {
        val feld = EditText(this).apply {
            inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD
            hint = getString(R.string.key_titel)
            setSingleLine(true)
        }
        AlertDialog.Builder(this)
            .setTitle(R.string.key_titel)
            .setMessage(R.string.key_hinweis)
            .setView(feld)
            .setCancelable(false)
            .setPositiveButton(R.string.key_speichern) { _, _ ->
                val wert = feld.text.toString().trim()
                if (wert.isEmpty() || !keySpeicher.speichern(wert)) {
                    keySpeicher.merkeUebersprungen()
                }
                danach()
            }
            .setNegativeButton(R.string.key_spaeter) { _, _ ->
                keySpeicher.merkeUebersprungen()
                danach()
            }
            .show()
    }

    /** Health-Check + ggf. Termux-Start im Hintergrund-Thread, Status auf dem UI-Thread. */
    private fun backendStarten() {
        if (laeuft) return
        laeuft = true
        zeigeLaden("")
        Thread {
            val waechter = BackendWaechter(HttpHealthPruefer(), termux)
            val ergebnis = waechter.sicherstellen(
                abgebrochen = { beendet },
                meldung = { phase, text ->
                    if (phase != Phase.FEHLER) runOnUiThread { ladeStatus.text = text }
                },
            )
            // Messwert fuer das Pruefkriterium A1b: Zeit bis "bereit".
            Log.i(TAG, "Backend-Start: bereit=${ergebnis.bereit} dauer=${ergebnis.dauerMs} ms grund=${ergebnis.grund}")
            laeuft = false
            if (beendet) return@Thread
            runOnUiThread {
                if (ergebnis.bereit) {
                    seiteLaden()
                } else {
                    val text = BackendStartLogik().fehlerText(
                        ergebnis.grund ?: FehlerGrund.ZEITUEBERSCHREITUNG,
                    )
                    zeigeFehler(text)
                }
            }
        }.start()
    }

    /**
     * Zurueck in der App (auch ueber heyagent://start oder aus der Dateiauswahl): pruefen, ob
     * das Backend noch lebt. Android kann die Termux-Sitzung samt Backend jederzeit beenden;
     * Regel und Begruendung stehen in [Nachkontrolle].
     */
    override fun onResume() {
        super.onResume()
        MeldungenDienst.senden(applicationContext)      // Zugriff geaendert oder Backend neu gestartet?
        // Auftrag 12.11.2026: Sind wir gerade von Mi Fitness zurueck (dort hat
        // die Uhr nach Health Connect gesynct)? Dann sofort frische Schlafdaten
        // holen - einmal je Rueckkehr.
        if (MiFitnessAutomatik.rueckkehrVonMiFitness(miFitnessZuletztMs, System.currentTimeMillis())) {
            miFitnessZuletztMs = 0L
            Log.i(TAG, "Zurueck von Mi Fitness - gleiche Schlafdaten ab")
            schlafAbgleichen(fragen = false)
        }
        if (nachkontrolleLaeuft || !Nachkontrolle.sollPruefen(ansicht, laeuft)) return
        nachkontrolleLaeuft = true
        val ansichtVorher = ansicht
        Thread {
            val erreichbar = Nachkontrolle.erreichbar(HttpHealthPruefer())
            nachkontrolleLaeuft = false
            if (beendet) return@Thread
            runOnUiThread {
                // Hat sich inzwischen etwas geaendert (Start laeuft, andere Ansicht), nichts tun.
                if (laeuft || ansicht != ansichtVorher) return@runOnUiThread
                when (Nachkontrolle.entscheide(ansicht, erreichbar)) {
                    Wiederkehr.NEU_STARTEN -> {
                        Log.i(TAG, "Nachkontrolle: Backend weg - starte neu")
                        backendStarten()
                    }
                    Wiederkehr.SEITE_LADEN -> {
                        Log.i(TAG, "Nachkontrolle: Backend wieder da - lade Seite")
                        seiteLaden()
                    }
                    // Erst wenn die Seite stehen bleibt; nach einem Neuladen holt sie selbst ab.
                    Wiederkehr.NICHTS -> {
                        seiteAufrufen("window.handyNachsehenAbholen && window.handyNachsehenAbholen()")
                        weckwortGespraech()
                    }
                }
            }
        }.start()
    }

    private fun seiteLaden() {
        ansicht = Ansicht.SEITE
        // Der Kopf gilt nur fuer die erste Anfrage (Dokument). Die Seite holt sich den Schluessel
        // fuer ihre fetch-Aufrufe selbst (Meta-Feld agent-schluessel, vom Backend eingesetzt) - siehe README.
        val kopf = keySpeicher.holen()?.let { mapOf(AppKonfig.KEY_HEADER to it) } ?: emptyMap()
        webView.visibility = View.VISIBLE
        ladeAnsicht.visibility = View.GONE
        // Version im Query (12.11.2026): jeder App-Stand laedt sicher frisch
        // vom Server — WebView-/SW-Caches umgehen so Deployments nicht mehr.
        val version = try { packageManager.getPackageInfo(packageName, 0).longVersionCode } catch (e: Exception) { 0L }
        val adresse = AlltagErinnerungRegel.frischeUrl(AlltagErinnerungRegel.startUrl(alltagAufnahme), version)
        alltagAufnahme = false
        webView.loadUrl(adresse, kopf)
    }

    private fun zeigeLaden(text: String) {
        ansicht = Ansicht.LADEN
        webView.visibility = View.INVISIBLE
        ladeAnsicht.visibility = View.VISIBLE
        ladeFortschritt.visibility = View.VISIBLE
        knopfTermux.visibility = View.GONE
        knopfErneut.visibility = View.GONE
        ladeStatus.text = text
    }

    private fun zeigeFehler(text: String) {
        ansicht = Ansicht.FEHLER
        webView.visibility = View.INVISIBLE
        ladeAnsicht.visibility = View.VISIBLE
        ladeFortschritt.visibility = View.GONE
        ladeStatus.text = text
        knopfTermux.visibility = View.VISIBLE
        knopfErneut.visibility = View.VISIBLE
    }

    private fun ausgangStoppen() {
        val abmelden = ausgangAbmelden
        ausgangAbmelden = null
        runCatching { abmelden?.invoke() }
    }

    @android.annotation.TargetApi(31)
    private fun ausgangZeigen(port: WebMessagePort) {
        ausgangStoppen()
        val audio = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        var aktiv = true
        fun melden(typ: Int?) {
            if (!aktiv || beendet || orbiAudioPort !== port) return
            runCatching { port.postMessage(WebMessage("ausgang:" + orbiAusgang(typ))) }
        }
        val listener = AudioManager.OnCommunicationDeviceChangedListener { melden(it?.type) }
        audio.addOnCommunicationDeviceChangedListener(mainExecutor, listener)
        ausgangAbmelden = {
            aktiv = false
            audio.removeOnCommunicationDeviceChangedListener(listener)
        }
        melden(audio.communicationDevice?.type)
    }

    private fun orbiAudiokanalEinrichten(view: WebView, uri: Uri) {
        if (beendet || !istBackend(uri) || !istBackend(Uri.parse(view.url.orEmpty()))) return
        orbiAudiokanalSchliessen()
        val ports = view.createWebMessageChannel()
        val empfanger = ports[0]
        orbiAudioPort = empfanger
        empfanger.setWebMessageCallback(object : WebMessagePort.WebMessageCallback() {
            override fun onMessage(port: WebMessagePort, message: WebMessage) {
                if (beendet || orbiAudioPort !== port || !istBackend(Uri.parse(view.url.orEmpty()))) return
                try {
                    when (message.data) {
                        "start" -> if (view.isShown && hasWindowFocus()) {
                            if (orbiAnrufAudio.starten() && android.os.Build.VERSION.SDK_INT >= 31) {
                                ausgangZeigen(port)
                            }
                        }
                        "stop" -> {
                            ausgangStoppen()
                            orbiAnrufAudio.beenden()
                        }
                    }
                } catch (e: RuntimeException) {
                    Log.w(TAG, "Orbi-Audiomodus nicht verfügbar: ${e.javaClass.simpleName}")
                }
            }
        })
        try {
            // Der Port ist nur für das Hauptdokument an genau dieser Backend-Origin bestimmt.
            val origin = Uri.Builder().scheme(uri.scheme).encodedAuthority(uri.encodedAuthority).build()
            view.postWebMessage(WebMessage("orbi-anruf-audio-v1", arrayOf(ports[1])), origin)
        } catch (e: RuntimeException) {
            orbiAudiokanalSchliessen()
            runCatching { ports[1].close() }
            Log.w(TAG, "Orbi-Audiokanal nicht verfügbar: ${e.javaClass.simpleName}")
        }
    }

    private fun orbiAudiokanalSchliessen() {
        val port = orbiAudioPort ?: return
        ausgangStoppen()
        orbiAudioPort = null
        runCatching { port.close() }
        runCatching { orbiAnrufAudio.beenden() }.onFailure {
            Log.w(TAG, "Orbi-Audiomodus konnte nicht beendet werden: ${it.javaClass.simpleName}")
        }
    }

    private val leser = LeserBruecke()

    private inner class LeserBruecke {
        private var tts: android.speech.tts.TextToSpeech? = null
        private var offen: Pair<String, String>? = null

        private fun fertig(id: String?, ok: Boolean) = runOnUiThread {
            if (!beendet && id != null && id.matches(Regex("[0-9]+-[0-9]+"))) {
                webView.evaluateJavascript("window.readfreeFertig?.('$id',$ok)", null)
            }
        }

        private fun lesen() {
            val (text, id) = offen ?: return
            offen = null
            val motor = tts
            val stimme = motor?.voices?.firstOrNull {
                it.locale.language in setOf("de", "deu") && !it.isNetworkConnectionRequired &&
                    "notInstalled" !in it.features.orEmpty()
            }
            if (motor == null || stimme == null || motor.setVoice(stimme) != 0 ||
                motor.speak(text, android.speech.tts.TextToSpeech.QUEUE_FLUSH, null, id) != 0
            ) fertig(id, false)
        }

        @JavascriptInterface
        fun speak(text: String, id: String) = runOnUiThread {
            if (beendet || text.length > 1000 || !id.matches(Regex("[0-9]+-[0-9]+"))) return@runOnUiThread
            offen = text to id
            if (tts != null) {
                lesen()
                return@runOnUiThread
            }
            tts = android.speech.tts.TextToSpeech(applicationContext) { status ->
                webView.post {
                    if (beendet) return@post
                    if (status != 0) {
                        fertig(offen?.second, false)
                        schliessen()
                    } else {
                        tts?.setOnUtteranceProgressListener(object : android.speech.tts.UtteranceProgressListener() {
                            override fun onStart(id: String?) {}
                            override fun onDone(id: String?) = fertig(id, true)
                            override fun onError(id: String?) = fertig(id, false)
                        })
                        lesen()
                    }
                }
            }
        }

        @JavascriptInterface
        fun stop() = runOnUiThread { offen = null; tts?.stop(); Unit }

        fun schliessen() {
            offen = null
            tts?.shutdown()
            tts = null
        }
    }

    override fun onDestroy() {
        leser.schliessen()
        beendet = true
        WeckwortDienst.mikrofonBelegt(false)
        nachsehen.schliessen()
        orbiAudiokanalSchliessen()
        miFitnessPruefer.removeCallbacks(miFitnessAuftrag)
        offeneMikrofonAnfrage?.deny()
        offeneMikrofonAnfrage = null
        offeneDateiAuswahl?.onReceiveValue(null)
        offeneDateiAuswahl = null
        druckWebView?.destroy()
        druckWebView = null
        webView.destroy()
        super.onDestroy()
    }

    private companion object {
        const val TAG = "HeyAgent"

        /** Abstand der Mi-Fitness-Pruefungen und das Gesamtfenster nach dem Laden. */
        const val MI_FITNESS_PRUEF_ABSTAND_MS = 5_000L
        const val MI_FITNESS_PRUEF_FENSTER_MS = 60_000L
    }
}
