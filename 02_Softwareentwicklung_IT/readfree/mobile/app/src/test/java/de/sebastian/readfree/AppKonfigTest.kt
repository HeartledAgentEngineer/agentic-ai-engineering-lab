package de.sebastian.readfree

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class AppKonfigTest {

    @Test
    fun anzeigenameEnthaeltReadFree() {
        assertTrue(AppKonfig.ANZEIGENAME.contains("readFREE"))
    }

    @Test
    fun versionIstErwartet() {
        assertEquals("0.1.0", AppKonfig.VERSION)
    }
}
