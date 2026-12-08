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
    private const val POLL_MS = 250L

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow(ReceiverUiState())
    val state: StateFlow<ReceiverUiState> = _state.asStateFlow()

    /** Trajectory: one point per new PVT epoch with a fix, kept until cleared or a new session. */
    private val _track = MutableStateFlow<List<TrackPoint>>(emptyList())
    val track: StateFlow<List<TrackPoint>> = _track.asStateFlow()
    private const val MAX_TRACK = 20000

    fun clearTrack() { _track.value = emptyList() }

    /** Source of the last track point, shown on the map: "RTK FIX", "RTK FLOAT" or "Point position". */
    private val _trackSource = MutableStateFlow("")
    val trackSource: StateFlow<String> = _trackSource.asStateFlow()

    private fun appendTrack(pvt: PvtSolution?) {
        if (pvt == null || !pvt.hasFix || pvt.time.isEmpty()) return
        val last = _track.value.lastOrNull()
        if (last != null && last.time == pvt.time) return
        // Map, run (distance, speed) and GPX use the RTK position when RTK runs in FIX or FLOAT with recent
        // base data: outdoors on 2026-10-13 the float solution spread ~0.25 m against ~7.6 m for the point
        // position, which made the track wander and the run distance grow while standing still.
        // Speed stays the Doppler velocity of the point solution (precise to ~0.1 m/s).
        val rtk = RtkEngine.state.value
        val st = rtk.status
        val useRtk = rtk.running && (st.stat == RtkQuality.FIX || st.stat == RtkQuality.FLOAT) &&
                     st.latDeg != 0.0 && st.ageSec < 10.0
        val p = if (useRtk) TrackPoint(pvt.time, st.latDeg, st.lonDeg, st.heightM, st.ns,
                                       pvt.velEnu?.get(0), pvt.velEnu?.get(1), st.stat)
                else TrackPoint(pvt.time, pvt.latDeg, pvt.lonDeg, pvt.heightM, pvt.nsUsed,
                                pvt.velEnu?.get(0), pvt.velEnu?.get(1))
        _trackSource.value = if (useRtk) "RTK " + RtkQuality.label(st.stat) else "Point position"
        _track.value = (_track.value + p).takeLast(MAX_TRACK)
        RunEngine.onFix(p)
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

    /** Signals per RF channel for the last start, shown on the Device screen. */
    @Volatile var lastRfchInfo: String = ""
        private set

    private var connection: UsbDeviceConnection? = null
    private var pollJob: Job? = null
    private var initialized = false

    /** Folder for NMEA / RTCM / log / raw IF outputs (visible in Files under Android/data). */
    fun outputDir(ctx: Context): File =
        File(ctx.getExternalFilesDir(null) ?: ctx.filesDir, "EliseSDR").apply { mkdirs() }

    /** Device configs imported by the user ("Open a config file…"), kept between sessions. */
    fun userConfDir(ctx: Context): File = File(ctx.filesDir, "userconf").apply { mkdirs() }

    /** Bundled configs (assets/conf) and imported ones; an imported config replaces a bundled one of the same name. */
    fun confFiles(ctx: Context): List<String> {
        val bundled = ctx.assets.list("conf")?.filter { it.endsWith(".conf") } ?: emptyList()
        val user = userConfDir(ctx).list()?.filter { it.endsWith(".conf") } ?: emptyList()
        return (bundled + user).distinct().sorted()
    }

    /** Text of a config: imported copy first, otherwise the bundled one; null if not found. */
    fun confText(ctx: Context, name: String): String? {
        val f = File(userConfDir(ctx), name)
        return if (f.isFile) f.readText()
               else runCatching { ctx.assets.open("conf/$name").bufferedReader().use { it.readText() } }.getOrNull()
    }

    /**
     * Imports a Pocket SDR device config chosen by the user. Returns the saved name, or throws
     * IllegalArgumentException with a message for the user if the file is not a usable config.
     */
    fun importConf(ctx: Context, fileName: String, text: String): String {
        require(text.length < 200_000) { "Not a config file (too large)" }
        val los = Signals.confLo(text)
        require(los.isNotEmpty()) { "Not a Pocket SDR config: no [CH1] section with NDIV / RDIV" }
        val base = fileName.substringAfterLast('/').substringAfterLast('\\')
            .replace(Regex("[^A-Za-z0-9._-]"), "_").ifEmpty { "imported" }
        val name = if (base.endsWith(".conf")) base else "$base.conf"
        File(userConfDir(ctx), name).writeText(text)
        return name
    }

    /** PLL ceiling: L2CM integrates 20 ms and a loop is stable only for Bn x T <= 0.25, so Bn <= 12.5 Hz.
     *  With 20 Hz (Bn x T = 0.4) Pocket SDR lost L2CM every 2 to 3 s; with 10 Hz it held 8 satellites for 190 s
     *  (capture of 2026-10-12). The bandwidth is global, so L1 runs at 10 Hz too. */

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
            NativeSdr.nativeSetOption("smooth", settings.codeSmoothSec)
            NativeSdr.nativeSetOption("ekf", if (settings.pvtEkf) 1.0 else 0.0)
            NativeSdr.nativeSetOption("slipchk", if (settings.pvtSlipCheck) 1.0 else 0.0)
            NativeSdr.nativeSetOption("b_pll", settings.pllBwHz)
            NativeSdr.nativeSetOption("b_fll_w", settings.fllWideHz)
            NativeSdr.nativeSetOption("b_fll_n", settings.fllNarrowHz)
            NativeSdr.nativeSetOption("b_dll", settings.dllBwHz)
            if (settings.labParams.isNotEmpty()) AlgoLab.apply(AlgoLab.decode(settings.labParams), "Saved lab")
            else AlgoLab.apply(AlgoLab.DEFAULT + mapOf(
                "b_pll" to settings.pllBwHz, "b_fll_w" to settings.fllWideHz, "b_fll_n" to settings.fllNarrowHz,
                "b_dll" to settings.dllBwHz, "el_mask" to settings.elMaskDeg, "max_dop" to settings.maxDopplerHz,
            ), "Settings")
            // no global loop band-width cap: sdr_ch.c caps each channel at Bn x T <= 0.2 (10 Hz
            // for the 20 ms L2CM), so the 1 ms L1 C/A keeps the requested PLL band-width
            val pll0 = if (settings.labParams.isNotEmpty()) AlgoLab.decode(settings.labParams)["b_pll"] ?: settings.pllBwHz
                       else settings.pllBwHz
            LoopTuner.reset(pll0, settings.autoLoops)
            InterferenceAnalyzer.reset(settings.ifmNotch, settings.ifmBlank)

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
            // refuse configurations whose channels do not fit in RAM (the phone would freeze,
            // then Android kills the app): e.g. L2CL alone at 24 MS/s needs ~30 GB
            val fs = Signals.confFs(settings.confFile)
            val needMB = Signals.channelMemoryBytes(settings.signals, fs) / 1e6
            val mi = android.app.ActivityManager.MemoryInfo()
            (ctx.getSystemService(Context.ACTIVITY_SERVICE) as android.app.ActivityManager).getMemoryInfo(mi)
            val budgetMB = minOf(mi.availMem / 2e6, 1500.0)
            Log.i(TAG, "channel memory estimate %.0f MB (budget %.0f MB, fs %.0f MHz)".format(needMB, budgetMB, fs / 1e6))
            if (needMB > budgetMB) {
                closeUsb()
                val worst = settings.signals.maxByOrNull { Signals.channelMemoryBytes(listOf(it), fs) } ?: ""
                fail("Not enough memory: %s at %.0f MHz needs ~%.0f MB (max %.0f MB). ".format(
                        settings.signals.joinToString("+"), fs / 1e6, needMB, budgetMB) +
                     (if (worst == "L2CL") "L2CL (1.5 s code) cannot be acquired alone: use L2CM. "
                      else "Remove $worst or ") + "use a lower sampling rate conf.")
                return@withContext false
            }
            val conf = if (settings.confFile.isNotEmpty()) copyConf(ctx, settings.confFile) else ""
            val (types, paths) = outputs(ctx, settings)
            // RF channel of each signal from the LO of each channel in the conf file
            val los = if (conf.isNotEmpty()) Signals.confLo(File(conf).readText()) else emptyList()
            // group delay of each IF filter removed from the pseudoranges (L1-L2 code bias of the conf)
            val fbw = if (conf.isNotEmpty()) Signals.confFbw(File(conf).readText()) else emptyList()
            NativeSdr.nativeSetOption("fbw1", (fbw.getOrNull(0) ?: -1).toDouble())
            NativeSdr.nativeSetOption("fbw2", (fbw.getOrNull(1) ?: -1).toDouble())
            val rfch = if (los.isNotEmpty() && !settings.extraOpt.contains("-RFCH"))
                           Signals.rfchOptions(settings.signals, los) else ""
            lastRfchInfo = if (los.isEmpty()) "" else los.mapIndexed { i, lo ->
                val sig = settings.signals.filter { id -> Signals.freqHz[id]?.let { kotlin.math.abs(it - lo) < Signals.RFCH_TOL_HZ } == true }
                "CH${i + 1} %.2f MHz: %s".format(lo / 1e6, if (sig.isEmpty()) "no selected signal" else sig.joinToString(" "))
            }.joinToString(" · ")
            val opt = buildString {
                if (settings.fastAcq) append("-FAST_SRCH ")
                append(rfch).append(' ')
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
        // keep a start error visible on the Device screen (the service stops right after it)
        _state.update { if (it.state == ReceiverState.ERROR) it else it.copy(state = ReceiverState.IDLE, message = "") }
    }

    fun setGain(ch: Int, gain: Int) {
        scope.launch { NativeSdr.nativeSetGain(ch, gain) }
    }

    private fun startPolling() {
        pollJob?.cancel()
        pollJob = scope.launch {
            val t0 = System.currentTimeMillis()
            var tick = 0
            var receivedMB = 0.0
            var tPrev = t0
            while (isActive) {
                when (NativeSdr.nativeGetState()) {
                    0 -> { _state.update { it.copy(state = ReceiverState.IDLE) }; break }
                    2 -> { _state.update { it.copy(state = ReceiverState.FINISHED) }; break }
                }
                val now = System.currentTimeMillis()
                val rf0 = RfInfo.from(NativeSdr.nativeGetRfInfo())
                receivedMB += rf0.rateMBs * (now - tPrev) / 1000.0
                tPrev = now
                val rf = rf0.copy(totalMB = receivedMB)
                val chs = ChannelStatus.parseAll(NativeSdr.nativeGetChannels())
                    .sortedWith(compareBy({ it.system }, { it.sat }, { it.sig }))
                if (tick % 2 == 0) LoopTuner.update(chs)?.let { (pll, fw, fn) ->
                    NativeSdr.nativeSetOption("b_pll", pll)
                    NativeSdr.nativeSetOption("b_fll_w", fw)
                    NativeSdr.nativeSetOption("b_fll_n", fn)
                    Log.i(TAG, "auto loops: PLL $pll FLL $fw/$fn Hz")
                }
                val pvt = PvtSolution.parse(NativeSdr.nativeGetPvt())
                appendTrack(pvt)
                val views = if (true) {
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
                if (tick % 4 == 0) InterferenceAnalyzer.analyze(views, rf.fs, chs)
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
        out.writeText(confText(ctx, name) ?: throw java.io.FileNotFoundException("config not found: $name"))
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
