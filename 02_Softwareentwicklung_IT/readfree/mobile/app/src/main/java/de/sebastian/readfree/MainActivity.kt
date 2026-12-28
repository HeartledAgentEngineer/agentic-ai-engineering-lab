package de.sebastian.readfree

import android.content.ContentResolver
import android.net.Uri
import android.os.Bundle
import android.provider.OpenableColumns
import android.view.View
import android.widget.TextView
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.lifecycle.ViewModelProvider
import androidx.recyclerview.widget.LinearLayoutManager
import androidx.recyclerview.widget.RecyclerView
import com.google.android.material.button.MaterialButton
import de.sebastian.readfree.pdf.PdfBoxTextQuelle
import de.sebastian.readfree.pdf.PdfCacheKopie
import de.sebastian.readfree.pdf.PdfTextImport
import de.sebastian.readfree.ui.AbschnittAdapter
import de.sebastian.readfree.ui.LeseViewModel
import de.sebastian.readfree.ui.LeseZustand
import de.sebastian.readfree.ui.PdfImportKoordinator

class MainActivity : AppCompatActivity() {

    private lateinit var viewModel: LeseViewModel
    private lateinit var abschnittAdapter: AbschnittAdapter
    private lateinit var koordinator: PdfImportKoordinator

    private lateinit var kopfzeileTitel: TextView
    private lateinit var kopfzeileMeta: TextView
    private lateinit var btnAndereDatei: MaterialButton
    private lateinit var grosseDateiHinweis: TextView
    private lateinit var startBereich: View
    private lateinit var ladeBereich: View
    private lateinit var fehlerBereich: View
    private lateinit var fehlerText: TextView
    private lateinit var abschnitteListe: RecyclerView

    private val pdfAuswahlLauncher =
        registerForActivityResult(ActivityResultContracts.OpenDocument()) { uri ->
            if (uri != null) {
                importiereUri(uri)
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        enableEdgeToEdge()
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        val hauptContainer = findViewById<View>(R.id.haupt_container)
        val basisLinks = hauptContainer.paddingLeft
        val basisOben = hauptContainer.paddingTop
        val basisRechts = hauptContainer.paddingRight
        val basisUnten = hauptContainer.paddingBottom
        ViewCompat.setOnApplyWindowInsetsListener(hauptContainer) { ansicht, insets ->
            val systemBars = insets.getInsets(WindowInsetsCompat.Type.systemBars())
            ansicht.setPadding(
                basisLinks + systemBars.left,
                basisOben + systemBars.top,
                basisRechts + systemBars.right,
                basisUnten + systemBars.bottom
            )
            insets
        }

        kopfzeileTitel = findViewById(R.id.kopfzeile_titel)
        kopfzeileMeta = findViewById(R.id.kopfzeile_meta)
        btnAndereDatei = findViewById(R.id.btn_andere_datei)
        grosseDateiHinweis = findViewById(R.id.grosse_datei_hinweis)
        startBereich = findViewById(R.id.start_bereich)
        ladeBereich = findViewById(R.id.lade_bereich)
        fehlerBereich = findViewById(R.id.fehler_bereich)
        fehlerText = findViewById(R.id.fehler_text)
        abschnitteListe = findViewById(R.id.abschnitte_liste)

        findViewById<TextView>(R.id.anzeigename).text = AppKonfig.ANZEIGENAME

        abschnittAdapter = AbschnittAdapter()
        abschnitteListe.layoutManager = LinearLayoutManager(this)
        abschnitteListe.adapter = abschnittAdapter

        val pdfQuelle = PdfBoxTextQuelle().apply {
            initialisiere(applicationContext)
        }
        koordinator = PdfImportKoordinator(
            cacheKopie = PdfCacheKopie(cacheDir),
            pdfImport = PdfTextImport(pdfQuelle)
        )

        viewModel = ViewModelProvider(this)[LeseViewModel::class.java]
        viewModel.zustand.observe(this, ::rendereZustand)

        val oeffneDateiauswahl = View.OnClickListener {
            pdfAuswahlLauncher.launch(arrayOf("application/pdf"))
        }
        findViewById<MaterialButton>(R.id.btn_pdf_oeffnen).setOnClickListener(oeffneDateiauswahl)
        btnAndereDatei.setOnClickListener(oeffneDateiauswahl)
        findViewById<MaterialButton>(R.id.btn_fehler_andere_datei).setOnClickListener(oeffneDateiauswahl)
    }

    private fun importiereUri(uri: Uri) {
        val appResolver = applicationContext.contentResolver
        val standardName = getString(R.string.standard_dateiname)
        viewModel.ladePdfAusStream(
            ermittleDateiname = { ermittleDateiname(appResolver, uri, standardName) },
            oeffneStream = { appResolver.openInputStream(uri) },
            koordinator = koordinator
        )
    }

    private fun rendereZustand(zustand: LeseZustand) {
        startBereich.visibility = if (zustand is LeseZustand.Leer) View.VISIBLE else View.GONE
        ladeBereich.visibility = if (zustand is LeseZustand.Laden) View.VISIBLE else View.GONE
        fehlerBereich.visibility = if (zustand is LeseZustand.Fehler) View.VISIBLE else View.GONE
        abschnitteListe.visibility = if (zustand is LeseZustand.Inhalt) View.VISIBLE else View.GONE

        when (zustand) {
            is LeseZustand.Leer -> {
                kopfzeileTitel.text = AppKonfig.ANZEIGENAME
                kopfzeileMeta.visibility = View.GONE
                btnAndereDatei.visibility = View.GONE
                grosseDateiHinweis.visibility = View.GONE
                abschnittAdapter.setzeAbschnitte(emptyList())
            }

            is LeseZustand.Laden -> {
                kopfzeileTitel.text = zustand.dateiname ?: AppKonfig.ANZEIGENAME
                kopfzeileMeta.visibility = View.GONE
                btnAndereDatei.visibility = View.GONE
                grosseDateiHinweis.visibility = View.GONE
            }

            is LeseZustand.Inhalt -> {
                kopfzeileTitel.text = zustand.dateiname
                kopfzeileMeta.text = formatiereMeta(zustand.seitenAnzahl, zustand.abschnitte.size)
                kopfzeileMeta.visibility = View.VISIBLE
                btnAndereDatei.visibility = View.VISIBLE
                grosseDateiHinweis.visibility =
                    if (zustand.grosseDateiHinweis) View.VISIBLE else View.GONE
                abschnittAdapter.setzeAbschnitte(zustand.abschnitte)
            }

            is LeseZustand.Fehler -> {
                kopfzeileTitel.text = zustand.dateiname ?: AppKonfig.ANZEIGENAME
                kopfzeileMeta.visibility = View.GONE
                btnAndereDatei.visibility = View.VISIBLE
                grosseDateiHinweis.visibility = View.GONE
                fehlerText.text = zustand.meldung
                abschnittAdapter.setzeAbschnitte(emptyList())
            }
        }
    }

    private fun formatiereMeta(seitenAnzahl: Int, abschnitteAnzahl: Int): String {
        val seitenText = if (seitenAnzahl == 1) "1 Seite" else "$seitenAnzahl Seiten"
        val absatzText = if (abschnitteAnzahl == 1) "1 Absatz" else "$abschnitteAnzahl Absätze"
        return "$seitenText · $absatzText"
    }

    internal fun setzeZustandFuerTest(zustand: LeseZustand) {
        viewModel.setzeZustandFuerTest(zustand)
    }

    companion object {
        private fun ermittleDateiname(
            contentResolver: ContentResolver,
            uri: Uri,
            standardDateiname: String
        ): String {
            try {
                contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)
                    ?.use { cursor ->
                        if (cursor.moveToFirst()) {
                            val spaltenIndex = cursor.getColumnIndex(OpenableColumns.DISPLAY_NAME)
                            if (spaltenIndex >= 0) {
                                val name = cursor.getString(spaltenIndex)
                                if (!name.isNullOrBlank()) {
                                    return name
                                }
                            }
                        }
                    }
            } catch (_: SecurityException) {
                // Fallback auf Pfadsegment oder Standardnamen
            } catch (_: IllegalArgumentException) {
                // Fallback auf Pfadsegment oder Standardnamen
            }
            return uri.lastPathSegment
                ?.substringAfterLast('/')
                ?.takeIf { it.isNotBlank() }
                ?: standardDateiname
        }
    }
}
