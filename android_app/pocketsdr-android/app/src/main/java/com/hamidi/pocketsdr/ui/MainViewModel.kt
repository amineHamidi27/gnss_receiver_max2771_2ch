// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui

import android.app.Application
import android.hardware.usb.UsbDevice
import androidx.lifecycle.AndroidViewModel
import com.hamidi.pocketsdr.core.NativeSdr
import com.hamidi.pocketsdr.core.ReceiverEngine
import com.hamidi.pocketsdr.core.ReceiverUiState
import com.hamidi.pocketsdr.data.AppSettings
import com.hamidi.pocketsdr.data.SettingsStore
import com.hamidi.pocketsdr.service.ReceiverService
import com.hamidi.pocketsdr.usb.FrontEndInfo
import com.hamidi.pocketsdr.usb.UsbFrontEnd
import com.hamidi.pocketsdr.usb.FirmwareLoader
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow

class MainViewModel(app: Application) : AndroidViewModel(app) {
    private val store = SettingsStore(app)
    private val usb = UsbFrontEnd(app)
    private var device: UsbDevice? = null

    val settings: StateFlow<AppSettings> = store.settings
    val receiver: StateFlow<ReceiverUiState> = ReceiverEngine.state
    val track: StateFlow<List<com.hamidi.pocketsdr.core.TrackPoint>> = ReceiverEngine.track

    fun clearTrack() = ReceiverEngine.clearTrack()

    /** Saves the trajectory as GPX; returns the file or null if there is no point yet. */
    fun exportTrack(): java.io.File? = ReceiverEngine.exportGpx(getApplication())

    private val _frontEnd = MutableStateFlow<FrontEndInfo?>(null)
    val frontEnd: StateFlow<FrontEndInfo?> = _frontEnd.asStateFlow()

    private val _toast = MutableStateFlow<String?>(null)
    val toast: StateFlow<String?> = _toast.asStateFlow()

    val confFiles: List<String> = ReceiverEngine.confFiles(app)
    val outputDir: String = ReceiverEngine.outputDir(app).absolutePath
    val coreVersion: String = runCatching { NativeSdr.nativeGetVersion() }.getOrDefault("?")

    init { refreshDevice() }

    @Volatile private var loadingFirmware = false

    fun refreshDevice() {
        device = usb.find()
        _frontEnd.value = device?.let { usb.info(it) }
        if (device != null) { loadingFirmware = false; return }
        usb.findBlankFx2()?.let { loadFirmware(it) }
    }

    /** Blank FX2 detected: ask permission, load the firmware into RAM, wait for 04B4:1004. */
    private fun loadFirmware(blank: UsbDevice) {
        if (loadingFirmware) return
        loadingFirmware = true
        _toast.value = "Blank FX2 detected (04B4:8613): loading the firmware…"
        usb.requestPermission(blank) { granted ->
            if (!granted) {
                loadingFirmware = false
                _toast.value = "USB permission denied for the blank FX2"
                return@requestPermission
            }
            viewModelScope.launch(Dispatchers.IO) {
                val err = FirmwareLoader.load(getApplication(), blank)
                if (err != null) {
                    loadingFirmware = false
                    _toast.value = err
                    return@launch
                }
                _toast.value = "Firmware loaded, waiting for the board (04B4:1004)…"
                repeat(40) {                       // re-enumeration takes ~2 s
                    delay(250)
                    if (usb.find() != null) {
                        withContext(Dispatchers.Main) { refreshDevice() }
                        return@launch
                    }
                }
                loadingFirmware = false
                _toast.value = "The board did not come back as 04B4:1004 (unplug / replug)"
            }
        }
    }

    fun updateSettings(transform: (AppSettings) -> AppSettings) = store.update(transform)

    fun toggleSignal(id: String) = store.update {
        it.copy(signals = if (id in it.signals) it.signals - id else it.signals + id)
    }

    fun startReceiver() {
        refreshDevice()
        val dev = device
        if (dev == null) {
            _toast.value = if (usb.findBlankFx2() != null) "Firmware is being loaded, try again in a few seconds"
                           else "No MAX2771 front-end found. Plug it in with an OTG adapter."
            return
        }
        usb.requestPermission(dev) { granted ->
            refreshDevice()
            if (granted) ReceiverService.start(getApplication(), dev)
            else _toast.value = "USB permission denied"
        }
    }

    fun stopReceiver() = ReceiverService.stop(getApplication())

    fun setGain(ch: Int, gain: Int) = ReceiverEngine.setGain(ch, gain)

    fun toastShown() { _toast.value = null }
}
