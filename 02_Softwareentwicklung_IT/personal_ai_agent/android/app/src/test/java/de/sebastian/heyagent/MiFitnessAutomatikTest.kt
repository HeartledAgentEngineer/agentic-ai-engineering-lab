package de.sebastian.heyagent

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** Tests fuer die Mi-Fitness-Automatik (Auftrag Sebastian, 12.11.2026). */
class MiFitnessAutomatikTest {

    @Test
    fun beimErstenMalWirdGeoeffnet() {
        assertTrue(MiFitnessAutomatik.sollOeffnen(0L, 1_000_000L))
    }

    @Test
    fun vorDemMindestabstandWirdNichtGeoeffnet() {
        assertFalse(MiFitnessAutomatik.sollOeffnen(1_000_000L, 1_000_000L + 10L * 60L * 1000L))
    }

    @Test
    fun nachDemMindestabstandWirdWiederGeoeffnet() {
        assertTrue(MiFitnessAutomatik.sollOeffnen(1_000_000L, 1_000_000L + 31L * 60L * 1000L))
    }

    @Test
    fun verstellteUhrSpammtNicht() {
        assertFalse(MiFitnessAutomatik.sollOeffnen(2_000_000L, 1_000_000L))
    }

    @Test
    fun waehrendDerAufnahmeWirdNieUnterbrochen() {
        assertFalse(MiFitnessAutomatik.sollOeffnen(0L, 1_000_000L, aufnahmeLaeuft = true))
        assertFalse(
            MiFitnessAutomatik.sollOeffnen(
                0L, 1_000_000L, aufnahmeLaeuft = true, letzteBeruehrungMs = 900_000L))
    }

    @Test
    fun kurzNachEinerBeruehrungWirdNichtGeoeffnet() {
        assertFalse(MiFitnessAutomatik.sollOeffnen(0L, 1_000_000L, letzteBeruehrungMs = 995_000L))
    }

    @Test
    fun nachDerBedienruheWirdWiederGeoeffnet() {
        assertTrue(MiFitnessAutomatik.sollOeffnen(0L, 1_000_000L, letzteBeruehrungMs = 985_000L))
    }

    @Test
    fun ohneBeruehrungGiltNurDerMindestabstand() {
        assertTrue(MiFitnessAutomatik.sollOeffnen(0L, 1_000_000L, letzteBeruehrungMs = 0L))
    }

    @Test
    fun rueckkehrImFensterZaehlt() {
        assertTrue(MiFitnessAutomatik.rueckkehrVonMiFitness(1_000_000L, 1_000_000L + 5L * 60L * 1000L))
    }

    @Test
    fun rueckkehrNachDemFensterZaehltNicht() {
        assertFalse(MiFitnessAutomatik.rueckkehrVonMiFitness(1_000_000L, 1_000_000L + 16L * 60L * 1000L))
    }

    @Test
    fun ohneOeffnenKeineRueckkehr() {
        assertFalse(MiFitnessAutomatik.rueckkehrVonMiFitness(0L, 1_000_000L))
    }
}
