// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.core

import android.content.Context
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbDeviceConnection
import android.util.Log
import com.hamidi.pocketsdr.data.AppSettings
import com.hamidi.pocketsdr.usb.UsbFrontEnd
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Owns the native receiver: start/stop, and polls its status into [state].
 * Driven by ReceiverService (lifecycle) and observed by the UI.
 */
object ReceiverEngine {
    private const val TAG = "ReceiverEngine"
    private const val PSD_POINTS = 256
    private const val POLL_MS = 500L

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow(ReceiverUiState())
    val state: StateFlow<ReceiverUiState> = _state.asStateFlow()

    /** Trajectory: one point per new PVT epoch with a fix, kept until cleared or a new session. */
    private val _track = MutableStateFlow<List<TrackPoint>>(emptyList())
    val track: StateFlow<List<TrackPoint>> = _track.asStateFlow()
    private const val MAX_TRACK = 20000

    fun clearTrack() { _track.value = emptyList() }

    private fun appendTrack(pvt: PvtSolution?) {
        if (pvt == null || !pvt.hasFix || pvt.time.isEmpty()) return
        val last = _track.value.lastOrNull()
        if (last != null && last.time == pvt.time) return
        val p = TrackPoint(pvt.time, pvt.latDeg, pvt.lonDeg, pvt.heightM, pvt.nsUsed)
        _track.value = (_track.value + p).takeLast(MAX_TRACK)
    }

    /** Writes the trajectory as GPX 1.1 in the output directory and returns the file. */
    fun exportGpx(ctx: Context): File? {
        val pts = _track.value
        if (pts.isEmpty()) return null
        val name = "track_" + SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date()) + ".gpx"
        val f = File(outputDir(ctx), name)
        f.bufferedWriter().use { w ->
            w.write("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n")
            w.write("<gpx version=\"1.1\" creator=\"EliseSDR\" xmlns=\"http://www.topografix.com/GPX/1/1\">\n")
            w.write("<trk><name>EliseSDR $name</name><trkseg>\n")
            for (p in pts) {
                val t = p.time.replace('/', '-').replace(' ', 'T').substringBefore('.') + "Z"
                w.write(String.format(Locale.US,
                    "<trkpt lat=\"%.9f\" lon=\"%.9f\"><ele>%.3f</ele><time>%s</time><sat>%d</sat></trkpt>\n",
                    p.latDeg, p.lonDeg, p.heightM, t, p.nsUsed))
            }
            w.write("</trkseg></trk>\n</gpx>\n")
        }
        return f
    }

    private var connection: UsbDeviceConnection? = null
    private var pollJob: Job? = null
    private var initialized = false

    /** Folder for NMEA / RTCM / log / raw IF outputs (visible in Files under Android/data). */
    fun outputDir(ctx: Context): File =
        File(ctx.getExternalFilesDir(null) ?: ctx.filesDir, "EliseSDR").apply { mkdirs() }

    fun confFiles(ctx: Context): List<String> =
        ctx.assets.list("conf")?.filter { it.endsWith(".conf") }?.sorted() ?: emptyList()

    suspend fun start(ctx: Context, device: UsbDevice, settings: AppSettings): Boolean =
        withContext(Dispatchers.Default) {
            if (_state.value.state == ReceiverState.RUNNING ||
                _state.value.state == ReceiverState.STARTING) return@withContext true
            _state.value = ReceiverUiState(state = ReceiverState.STARTING, message = "Starting…")

            if (!initialized) {
                NativeSdr.nativeInit("")
                initialized = true
            }
            NativeSdr.nativeSetOption("max_dop", settings.maxDopplerHz)
            NativeSdr.nativeSetOption("el_mask", settings.elMaskDeg)
            NativeSdr.nativeSetOption("epoch", settings.pvtIntervalSec)
            NativeSdr.nativeSetOption("b_pll", settings.pllBwHz)
            NativeSdr.nativeSetOption("b_fll_w", settings.fllWideHz)
            NativeSdr.nativeSetOption("b_fll_n", settings.fllNarrowHz)
            NativeSdr.nativeSetOption("b_dll", settings.dllBwHz)

            val conn = UsbFrontEnd(ctx).open(device)
            if (conn == null) {
                fail("Cannot open USB device (permission?)")
                return@withContext false
            }
            connection = conn

            val (sigs, prns) = Signals.expand(settings.signals)
            if (sigs.isEmpty()) {
                closeUsb()
                fail("Select at least one signal")
                return@withContext false
            }
            val conf = if (settings.confFile.isNotEmpty()) copyConf(ctx, settings.confFile) else ""
            val (types, paths) = outputs(ctx, settings)
            val opt = buildString {
                if (settings.fastAcq) append("-FAST_SRCH ")
                append(settings.extraOpt.trim())
            }.trim()

            Log.i(TAG, "start fd=${conn.fileDescriptor} nch=${sigs.size} conf=$conf opt=$opt")
            val ok = NativeSdr.nativeStartDevice(
                conn.fileDescriptor, sigs, prns, conf, types, paths, opt,
            )
            if (!ok) {
                closeUsb()
                fail("Receiver start failed — check logcat (tag PocketSDR)")
                return@withContext false
            }
            _state.value = ReceiverUiState(state = ReceiverState.RUNNING)
            clearTrack()
            startPolling()
            true
        }

    fun stop() {
        pollJob?.cancel()
        pollJob = null
        NativeSdr.nativeStop()
        closeUsb()
        _state.update { it.copy(state = ReceiverState.IDLE, message = "") }
    }

    fun setGain(ch: Int, gain: Int) {
        scope.launch { NativeSdr.nativeSetGain(ch, gain) }
    }

    private fun startPolling() {
        pollJob?.cancel()
        pollJob = scope.launch {
            val t0 = System.currentTimeMillis()
            var tick = 0
            while (isActive) {
                when (NativeSdr.nativeGetState()) {
                    0 -> { _state.update { it.copy(state = ReceiverState.IDLE) }; break }
                    2 -> { _state.update { it.copy(state = ReceiverState.FINISHED) }; break }
                }
                val rf = RfInfo.from(NativeSdr.nativeGetRfInfo())
                val chs = ChannelStatus.parseAll(NativeSdr.nativeGetChannels())
                    .sortedWith(compareBy({ it.system }, { it.sat }, { it.sig }))
                val pvt = PvtSolution.parse(NativeSdr.nativeGetPvt())
                appendTrack(pvt)
                // spectra are heavier: refresh every second
                val views = if (tick % 2 == 0) {
                    (1..rf.nrfch).map { ch ->
                        RfChannelView(
                            index = ch,
                            lo = rf.lo.getOrElse(ch - 1) { 0.0 },
                            iq = rf.iq.getOrElse(ch - 1) { 2 },
                            psd = NativeSdr.nativeGetPsd(ch, PSD_POINTS),
                            hist = Histogram.from(NativeSdr.nativeGetHist(ch)),
                            gain = NativeSdr.nativeGetGain(ch - 1),
                        )
                    }
                } else _state.value.rfViews
                _state.update {
                    it.copy(
                        state = ReceiverState.RUNNING, rf = rf, channels = chs, pvt = pvt,
                        rfViews = views, elapsedSec = (System.currentTimeMillis() - t0) / 1000,
                    )
                }
                tick++
                delay(POLL_MS)
            }
        }
    }

    private fun outputs(ctx: Context, s: AppSettings): Pair<IntArray, Array<String>> {
        val dir = outputDir(ctx)
        val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
        val types = ArrayList<Int>()
        val paths = ArrayList<String>()
        fun add(enabled: Boolean, type: Int, ext: String) {
            if (!enabled) return
            types += type
            paths += File(dir, "elisesdr_$stamp.$ext").absolutePath
        }
        add(s.outNmea, NativeSdr.STR_NMEA, "nmea")
        add(s.outRtcm, NativeSdr.STR_RTCM3, "rtcm3")
        add(s.outLog, NativeSdr.STR_LOG, "log")
        add(s.outRawIf, NativeSdr.STR_IFDATA, "bin")
        return types.toIntArray() to paths.toTypedArray()
    }

    private fun copyConf(ctx: Context, name: String): String {
        val out = File(ctx.filesDir, "conf/$name")
        out.parentFile?.mkdirs()
        ctx.assets.open("conf/$name").use { input ->
            out.outputStream().use { input.copyTo(it) }
        }
        return out.absolutePath
    }

    private fun closeUsb() {
        connection?.close()
        connection = null
    }

    private fun fail(msg: String) {
        Log.e(TAG, msg)
        _state.value = ReceiverUiState(state = ReceiverState.ERROR, message = msg)
    }
}
