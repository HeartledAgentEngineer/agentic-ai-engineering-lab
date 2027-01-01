package de.sebastian.heyagent

import android.media.AudioDeviceInfo
import org.junit.Assert.assertEquals
import org.junit.Test

class OrbiAnrufAusgangTest {
    @Test fun nurBekannteAusgaenge() {
        assertEquals("bluetooth", orbiAusgang(AudioDeviceInfo.TYPE_BLUETOOTH_SCO))
        assertEquals("bluetooth", orbiAusgang(AudioDeviceInfo.TYPE_BLE_HEADSET))
        assertEquals("lautsprecher", orbiAusgang(AudioDeviceInfo.TYPE_BUILTIN_SPEAKER))
        assertEquals("hoerer", orbiAusgang(AudioDeviceInfo.TYPE_BUILTIN_EARPIECE))
        assertEquals("kabel", orbiAusgang(AudioDeviceInfo.TYPE_USB_HEADSET))
        assertEquals("unbekannt", orbiAusgang(null))
        assertEquals("unbekannt", orbiAusgang(-1))
    }
}