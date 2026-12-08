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

    // ---- run (sports-watch mode) ----
    val run: StateFlow<com.hamidi.pocketsdr.core.RunUiState> = com.hamidi.pocketsdr.core.RunEngine.state
    fun runStart() = com.hamidi.pocketsdr.core.RunEngine.start(getApplication())
    fun runPause() = com.hamidi.pocketsdr.core.RunEngine.pause()
    fun runResume() = com.hamidi.pocketsdr.core.RunEngine.resume()
    fun runStop() = com.hamidi.pocketsdr.core.RunEngine.stop(getApplication())
    fun runReset() = com.hamidi.pocketsdr.core.RunEngine.reset(getApplication())
    fun runLoadHistory() = com.hamidi.pocketsdr.core.RunEngine.loadHistory(getApplication())

    private val _frontEnd = MutableStateFlow<FrontEndInfo?>(null)
    val frontEnd: StateFlow<FrontEndInfo?> = _frontEnd.asStateFlow()

    private val _toast = MutableStateFlow<String?>(null)
    val toast: StateFlow<String?> = _toast.asStateFlow()

    /** Snapshot list: the Device screen recomposes when a config is imported. */
    val confFiles: MutableList<String> =
        androidx.compose.runtime.mutableStateListOf<String>().apply { addAll(ReceiverEngine.confFiles(app)) }

    /** Saves a config chosen with "Open a config file…" and selects it. */
    fun importConf(fileName: String, text: String) {
        runCatching { ReceiverEngine.importConf(getApplication(), fileName, text) }
            .onSuccess { name ->
                confFiles.clear(); confFiles.addAll(ReceiverEngine.confFiles(getApplication()))
                store.update { it.copy(confFile = name) }
                _toast.value = "Config $name imported and selected"
            }
            .onFailure { _toast.value = it.message ?: "Cannot import this file" }
    }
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

    val loopTuner: StateFlow<com.hamidi.pocketsdr.core.LoopTunerState> = com.hamidi.pocketsdr.core.LoopTuner.state

    val interference: StateFlow<List<com.hamidi.pocketsdr.core.Interference>> =
        com.hamidi.pocketsdr.core.InterferenceAnalyzer.items

    /** Notch / blanking can be switched while the receiver runs. */
    fun setNotch(on: Boolean) {
        store.update { it.copy(ifmNotch = on) }
        com.hamidi.pocketsdr.core.InterferenceAnalyzer.setNotch(on)
    }
    fun setBlanking(on: Boolean) {
        store.update { it.copy(ifmBlank = on) }
        com.hamidi.pocketsdr.core.InterferenceAnalyzer.setBlanking(on)
    }

    /** "CH1 1575.42 MHz: L1CA E1B · CH2 1227.60 MHz: L2CM" for the selected conf and signals. */
    fun rfchPreview(confFile: String, signals: Set<String>): List<Pair<String, Boolean>> {
        if (confFile.isEmpty()) return emptyList()
        val text = ReceiverEngine.confText(getApplication(), confFile) ?: return emptyList()
        return com.hamidi.pocketsdr.core.Signals.confLo(text).mapIndexed { i, lo ->
            val sig = signals.filter { id ->
                com.hamidi.pocketsdr.core.Signals.freqHz[id]?.let { kotlin.math.abs(it - lo) < com.hamidi.pocketsdr.core.Signals.RFCH_TOL_HZ } == true }
            val band = when { lo > 1.55e9 -> "L1/E1"; lo > 1.25e9 -> "L6/E6/B3/G2"; lo > 1.2e9 -> "L2/E5b"; else -> "L5/E5a" }
            ("CH${i + 1}  LO %.2f MHz (%s): ".format(lo / 1e6, band) +
                if (sig.isEmpty()) "no selected signal in this band" else sig.joinToString(" ")) to sig.isNotEmpty()
        }
    }

    // ---- Algorithm lab ---------------------------------------------------------
    val lab: StateFlow<com.hamidi.pocketsdr.core.LabState> = com.hamidi.pocketsdr.core.AlgoLab.state

    private fun labSaveIfKept() {
        if (settings.value.labParams.isNotEmpty())
            store.update { it.copy(labParams = com.hamidi.pocketsdr.core.AlgoLab.encode(lab.value.values)) }
    }
    fun labApply(values: Map<String, Double>, profile: String) {
        com.hamidi.pocketsdr.core.AlgoLab.apply(values, profile); labSaveIfKept()
    }
    fun labSet(key: String, v: Double) { com.hamidi.pocketsdr.core.AlgoLab.setValue(key, v); labSaveIfKept() }
    fun labKeep(on: Boolean) = store.update {
        it.copy(labParams = if (on) com.hamidi.pocketsdr.core.AlgoLab.encode(lab.value.values) else "")
    }
    fun labTest(seconds: Int) = com.hamidi.pocketsdr.core.AlgoLab.runTest(seconds)
    fun labAuto(seconds: Int) = com.hamidi.pocketsdr.core.AlgoLab.autoOptimise(seconds)
    fun labStop() = com.hamidi.pocketsdr.core.AlgoLab.stop()
    fun labClear() = com.hamidi.pocketsdr.core.AlgoLab.clearRuns()

    // ---- Iridium ---------------------------------------------------------------
    val iridium: StateFlow<com.hamidi.pocketsdr.core.IridiumState> = com.hamidi.pocketsdr.core.IridiumEngine.state
    fun iridiumStart() {
        // voice calls -> WAV files (only used when BuildConfig.IRIDIUM_VOICE)
        com.hamidi.pocketsdr.core.VoiceAssembler.outputDir = getApplication<Application>().getExternalFilesDir("iridium")
        // real-time QDG: Iridium TLE (Celestrak, refreshed when older than 24 h) kept there too
        com.hamidi.pocketsdr.core.IridiumQdg.dir = getApplication<Application>().getExternalFilesDir("iridium")
        com.hamidi.pocketsdr.core.IridiumEngine.start()
    }
    val iridiumQdg: StateFlow<com.hamidi.pocketsdr.core.QdgState> = com.hamidi.pocketsdr.core.IridiumQdg.state
    fun iridiumReloadTle() = com.hamidi.pocketsdr.core.IridiumQdg.reloadTle()
    fun iridiumStop() = com.hamidi.pocketsdr.core.IridiumEngine.stop()
    fun iridiumShowContent(on: Boolean) = com.hamidi.pocketsdr.core.IridiumEngine.setShowContent(on)
    fun iridiumListenVoiceChannel(id: Int?) = com.hamidi.pocketsdr.core.IridiumEngine.listenVoiceChannel(id)

    // ---- Inmarsat L-band (carrier -> audio for JAERO) ----
    val inmarsat: StateFlow<com.hamidi.pocketsdr.core.InmarsatState> = com.hamidi.pocketsdr.core.InmarsatEngine.state
    fun inmarsatStart() = com.hamidi.pocketsdr.core.InmarsatEngine.start()
    fun inmarsatStop() = com.hamidi.pocketsdr.core.InmarsatEngine.stop()
    fun inmarsatCarrier(hz: Double) = com.hamidi.pocketsdr.core.InmarsatEngine.setCarrier(hz)
    fun inmarsatChannel(ch: Int) = com.hamidi.pocketsdr.core.InmarsatEngine.setChannel(ch)
    fun inmarsatAudio(on: Boolean) = com.hamidi.pocketsdr.core.InmarsatEngine.setAudio(on)

    // ---- RTK ---------------------------------------------------------------
    val rtk: StateFlow<com.hamidi.pocketsdr.core.RtkUiState> = com.hamidi.pocketsdr.core.RtkEngine.state

    fun rtkStart() = com.hamidi.pocketsdr.core.RtkEngine.start(getApplication(), settings.value)
    fun rtkStop() = com.hamidi.pocketsdr.core.RtkEngine.stop()
    fun rtkClearPoints() = com.hamidi.pocketsdr.core.RtkEngine.clearPoints()

    /** Downloads the sourcetable in the background; result or error message via [onResult]. */
    fun loadMountpoints(onResult: (List<com.hamidi.pocketsdr.core.Mountpoint>?, String?) -> Unit) {
        viewModelScope.launch(Dispatchers.IO) {
            val r = runCatching { com.hamidi.pocketsdr.core.RtkEngine.sourcetable(settings.value) }
            withContext(Dispatchers.Main) {
                onResult(r.getOrNull(), r.exceptionOrNull()?.let { it.message ?: it.javaClass.simpleName })
            }
        }
    }
}
