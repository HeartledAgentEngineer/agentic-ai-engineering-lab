package de.sebastian.readfree.ui

import android.view.View
import android.widget.TextView
import androidx.recyclerview.widget.RecyclerView
import de.sebastian.readfree.MainActivity
import de.sebastian.readfree.R
import de.sebastian.readfree.pdf.Textabschnitt
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.Robolectric
import org.robolectric.RobolectricTestRunner
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config

@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class MainActivityTest {

    @Test
    fun beimStart_zeigtStartbereichUndStartetKeineDateiauswahlAutomatisch() {
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()

        assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.start_bereich).visibility)
        assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.btn_pdf_oeffnen).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.abschnitte_liste).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.fehler_bereich).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.lade_bereich).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.grosse_datei_hinweis).visibility)
        assertNull(shadowOf(activity).nextStartedActivity)
    }

    @Test
    fun zustandLaden_zeigtLadebereich() {
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()

        activity.setzeZustandFuerTest(LeseZustand.Laden("dokument.pdf"))

        assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.lade_bereich).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.start_bereich).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.abschnitte_liste).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.fehler_bereich).visibility)
    }

    @Test
    fun zustandInhalt_zeigtRecyclerViewMetazeileUndOptionalGrossdateiHinweis() {
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()
        val abschnitte = listOf(
            Textabschnitt("s1-a1-11111111", 1, 1, "Erster Absatz auf Seite eins."),
            Textabschnitt("s1-a2-22222222", 1, 2, "Zweiter Absatz auf Seite eins."),
            Textabschnitt("s2-a1-33333333", 2, 1, "Erster Absatz auf Seite zwei."),
            Textabschnitt("s2-a2-44444444", 2, 2, "Zweiter Absatz auf Seite zwei.")
        )

        activity.setzeZustandFuerTest(
            LeseZustand.Inhalt(
                dateiname = "handbuch.pdf",
                seitenAnzahl = 2,
                abschnitte = abschnitte,
                grosseDateiHinweis = false
            )
        )

        val liste = activity.findViewById<RecyclerView>(R.id.abschnitte_liste)
        val metaText = activity.findViewById<TextView>(R.id.kopfzeile_meta).text.toString()

        assertEquals(View.VISIBLE, liste.visibility)
        assertEquals(4, liste.adapter?.itemCount)
        assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.btn_andere_datei).visibility)
        assertEquals("handbuch.pdf", activity.findViewById<TextView>(R.id.kopfzeile_titel).text.toString())
        assertTrue("Meta erwartet Seiten- und Absatzanzahl, war: $metaText", metaText.contains("2") && metaText.contains("4"))
        assertEquals(View.GONE, activity.findViewById<View>(R.id.grosse_datei_hinweis).visibility)

        activity.setzeZustandFuerTest(
            LeseZustand.Inhalt(
                dateiname = "gross.pdf",
                seitenAnzahl = 2,
                abschnitte = abschnitte,
                grosseDateiHinweis = true
            )
        )

        assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.grosse_datei_hinweis).visibility)
    }

    @Test
    fun zustandFehler_zeigtFehlermeldungUndAndereDateiButton() {
        val activity = Robolectric.buildActivity(MainActivity::class.java).setup().get()
        val meldung = "Die Datei ist kein gültiges PDF oder beschädigt."

        activity.setzeZustandFuerTest(LeseZustand.Fehler("kaputt.pdf", meldung))

        assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.fehler_bereich).visibility)
        assertEquals(meldung, activity.findViewById<TextView>(R.id.fehler_text).text.toString())
        assertEquals(View.VISIBLE, activity.findViewById<View>(R.id.btn_andere_datei).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.abschnitte_liste).visibility)
        assertEquals(View.GONE, activity.findViewById<View>(R.id.start_bereich).visibility)
    }
}
