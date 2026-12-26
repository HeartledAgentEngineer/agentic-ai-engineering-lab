package de.sebastian.readfree.pdf

import java.security.MessageDigest

object TextabschnittZerleger {

    private val LEERZEILEN_MUSTER = Regex("\\n\\s*\\n+")
    private val HORIZONTALER_ABSTAND_MUSTER = Regex("[ \\t]+")

    fun normalisiereText(roh: String): String {
        val ohneWeicheTrennstriche = roh
            .replace("\r\n", "\n")
            .replace("\r", "\n")
            .replace("\u00AD", "")
            .replace('\u00A0', ' ')

        return ohneWeicheTrennstriche
            .split('\n')
            .joinToString("\n") { zeile ->
                zeile.replace(HORIZONTALER_ABSTAND_MUSTER, " ").trim()
            }
            .trim()
    }

    fun berechneAbschnittId(seite: Int, absatzIndex: Int, normalisierterText: String): String {
        val digest = MessageDigest.getInstance("SHA-1")
            .digest(normalisierterText.toByteArray(Charsets.UTF_8))
        val sha1Acht = digest
            .take(4)
            .joinToString("") { byte -> "%02x".format(byte) }
        return "s$seite-a$absatzIndex-$sha1Acht"
    }

    fun zerlegeSeiten(seiten: List<RohSeite>): List<Textabschnitt> {
        val ergebnis = mutableListOf<Textabschnitt>()

        for (seite in seiten) {
            val vereinheitlicht = seite.text
                .replace("\r\n", "\n")
                .replace("\r", "\n")

            val rohAbsaetze = vereinheitlicht.split(LEERZEILEN_MUSTER)
            var absatzIndex = 0

            for (rohAbsatz in rohAbsaetze) {
                val normalisiert = normalisiereText(rohAbsatz)
                    .replace('\n', ' ')
                    .replace(HORIZONTALER_ABSTAND_MUSTER, " ")
                    .trim()

                if (normalisiert.isEmpty()) {
                    continue
                }

                absatzIndex += 1
                val id = berechneAbschnittId(
                    seite = seite.seitennummer,
                    absatzIndex = absatzIndex,
                    normalisierterText = normalisiert
                )
                ergebnis.add(
                    Textabschnitt(
                        id = id,
                        seite = seite.seitennummer,
                        absatzIndex = absatzIndex,
                        text = normalisiert
                    )
                )
            }
        }

        return ergebnis
    }
}
