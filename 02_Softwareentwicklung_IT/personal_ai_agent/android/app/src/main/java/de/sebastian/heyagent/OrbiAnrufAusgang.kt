package de.sebastian.heyagent

import android.media.AudioDeviceInfo

/** Nur die Art des Android-Gesprächsgeräts, nie Gerätenamen oder Adressen. */
internal fun orbiAusgang(typ: Int?): String = when (typ) {
    AudioDeviceInfo.TYPE_BLUETOOTH_SCO, AudioDeviceInfo.TYPE_BLE_HEADSET,
    AudioDeviceInfo.TYPE_BLE_SPEAKER, AudioDeviceInfo.TYPE_BLUETOOTH_A2DP -> "bluetooth"
    AudioDeviceInfo.TYPE_BUILTIN_SPEAKER -> "lautsprecher"
    AudioDeviceInfo.TYPE_BUILTIN_EARPIECE -> "hoerer"
    AudioDeviceInfo.TYPE_WIRED_HEADSET, AudioDeviceInfo.TYPE_WIRED_HEADPHONES,
    AudioDeviceInfo.TYPE_USB_HEADSET, AudioDeviceInfo.TYPE_USB_DEVICE -> "kabel"
    else -> "unbekannt"
}
