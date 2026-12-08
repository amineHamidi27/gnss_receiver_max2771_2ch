// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses RTKLIB by Tomoji Takasu (BSD-2-Clause)

package com.hamidi.pocketsdr.core

import android.content.Context
import android.util.Log
import com.hamidi.pocketsdr.data.AppSettings
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import kotlin.math.cos

enum class NtripState { OFF, CONNECTING, STREAMING, ERROR }

/** Solution quality, same values as SOLQ_* in rtklib.h. */
object RtkQuality {
    const val NONE = 0; const val FIX = 1; const val FLOAT = 2; const val DGPS = 4; const val SINGLE = 5
    fun label(q: Int) = when (q) {
        FIX -> "FIX"; FLOAT -> "FLOAT"; DGPS -> "DGPS"; SINGLE -> "SINGLE"; else -> "NONE"
    }
}

/** Native status (rtk_engine.c, nativeRtkStatus). */
data class RtkStatus(
    val stat: Int = 0,
    val latDeg: Double = 0.0, val lonDeg: Double = 0.0, val heightM: Double = 0.0,
    val sdE: Double = 0.0, val sdN: Double = 0.0, val sdU: Double = 0.0,
    val ratio: Double = 0.0, val ns: Int = 0, val ageSec: Double = 0.0, val baselineM: Double = 0.0,
    val baseKnown: Boolean = false,
    val baseLat: Double = 0.0, val baseLon: Double = 0.0, val baseH: Double = 0.0,
    val baseEpochs: Long = 0, val stationId: Int = 0,
    val nFix: Long = 0, val nSol: Long = 0, val bytes: Long = 0,
    val solTow: Double = 0.0, val baseNobs: Int = 0, val roverStat: Int = 0,
) {
    val fixRate: Double get() = if (nSol > 0) 100.0 * nFix / nSol else 0.0

    companion object {
        fun from(a: DoubleArray) = if (a.size < 26) RtkStatus() else RtkStatus(
            stat = a[1].toInt(), latDeg = a[2], lonDeg = a[3], heightM = a[4],
            sdE = a[5], sdN = a[6], sdU = a[7], ratio = a[8], ns = a[9].toInt(), ageSec = a[10],
            baselineM = a[11], baseLat = a[12], baseLon = a[13], baseH = a[14],
            baseEpochs = a[15].toLong(), stationId = a[16].toInt(), nFix = a[17].toLong(),
            nSol = a[18].toLong(), bytes = a[19].toLong(), solTow = a[20], baseKnown = a[21] != 0.0,
            baseNobs = a[22].toInt(), roverStat = a[25].toInt(),
        )
    }
}

/** One point of the horizontal scatter plot. */
data class RtkPoint(val latDeg: Double, val lonDeg: Double, val stat: Int)

data class RtkUiState(
    val running: Boolean = false,
    val ntrip: NtripState = NtripState.OFF,
    val message: String = "",
    val mount: String = "",
    val rateBps: Double = 0.0,
    val lastBaseEpochMs: Long = 0,
    val status: RtkStatus = RtkStatus(),
    val points: List<RtkPoint> = emptyList(),
    val posFile: String = "",
    val engineMsg: String = "",
    val traceFile: String = "",
) {
    /** Age of the base corrections: from the solution, else time since the last base epoch. */
    val correctionAgeSec: Double
        get() = if (status.stat == RtkQuality.FIX || status.stat == RtkQuality.FLOAT) status.ageSec
                else if (lastBaseEpochMs > 0) (System.currentTimeMillis() - lastBaseEpochMs) / 1000.0
                else Double.NaN
}

/** NTRIP corrections + RTKLIB rtkpos (native), observed by the RTK screens. */
object RtkEngine {
    private const val TAG = "RtkEngine"
    private const val MAX_POINTS = 1800

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow(RtkUiState())
    val state: StateFlow<RtkUiState> = _state.asStateFlow()

    private var ntripJob: Job? = null
    private var pollJob: Job? = null
    @Volatile private var client: NtripClient? = null

    fun navsys(systems: Set<String>): Int {
        var m = 0
        if ("GPS" in systems) m = m or NativeSdr.SYS_GPS
        if ("GAL" in systems) m = m or NativeSdr.SYS_GAL
        if ("BDS" in systems) m = m or NativeSdr.SYS_CMP
        if ("QZS" in systems) m = m or NativeSdr.SYS_QZS
        if ("GLO" in systems) m = m or NativeSdr.SYS_GLO
        return if (m == 0) NativeSdr.SYS_GPS else m
    }

    fun start(ctx: Context, s: AppSettings) {
        if (_state.value.running) stop()
        val pos = if (s.rtkLogPos) {
            val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
            File(ReceiverEngine.outputDir(ctx), "elisesdr_$stamp.pos").absolutePath
        } else ""
        NativeSdr.nativeRtkConfig(
            s.rtkMode, s.rtkArMode, s.rtkFreqs, s.rtkRatio, navsys(s.rtkSystems), s.elMaskDeg,
            s.rtkBaseFromRtcm, s.rtkBaseLat, s.rtkBaseLon, s.rtkBaseH, pos,
        )
        // RTKLIB trace only on request (Setup): level 3 writes a lot at every epoch
        val trace = if (s.rtkTrace) {
            val stamp2 = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(Date())
            File(ReceiverEngine.outputDir(ctx), "elisesdr_${stamp2}_rtktrace.txt").absolutePath
        } else ""
        // two-antenna L1+L2: the antenna offset and the L2 table are alternatives, offset wins
        val l2ant = s.rtkFreqs >= 2 && (s.rtkL2AntE != 0.0 || s.rtkL2AntN != 0.0 || s.rtkL2AntU != 0.0)
        NativeSdr.nativeRtkL2Corr(if (s.rtkFreqs >= 2 && !l2ant) s.rtkL2Corr else "")
        if (l2ant) NativeSdr.nativeRtkL2AntOffset(s.rtkL2AntE / 100.0, s.rtkL2AntN / 100.0, s.rtkL2AntU / 100.0)
        else NativeSdr.nativeRtkL2AntOffset(0.0, 0.0, 0.0)
        // slip detector: 5 cm threshold, consensus fit (mode 1), validated on 2026-10-22 / 10-25
        NativeSdr.nativeRtkTdcp(if (s.rtkTdcp) 1 else 0, 0.05, 1)
        NativeSdr.nativeRtkFixGuard(s.rtkFixGuardSec)
        // C/N0 weighting: k fitted on the 2026-10-22/25 code residuals, 45 dB-Hz reference
        NativeSdr.nativeRtkCn0Weight(if (s.rtkCn0Weight) 1 else 0, 4.8, 2.5, 45.0)
        NativeSdr.nativeRtkMinAmb(s.rtkMinAmb)
        NativeSdr.nativeRtkStart()
        NativeSdr.nativeRtkTrace(trace, if (s.rtkTrace) 3 else 0)
        _state.value = RtkUiState(running = true, ntrip = NtripState.CONNECTING, mount = s.rtkMount,
                                  posFile = pos, traceFile = trace, message = "Connecting to ${s.rtkCaster}:${s.rtkPort}…")
        if (s.rtkMount.isEmpty()) {
            _state.update { it.copy(ntrip = NtripState.ERROR, message = "Choose a mountpoint in Setup") }
        } else {
            ntripJob = scope.launch(Dispatchers.IO) { ntripLoop(s) }
        }
        pollJob = scope.launch { pollLoop() }
    }

    fun stop() {
        ntripJob?.cancel(); ntripJob = null
        client?.close(); client = null
        pollJob?.cancel(); pollJob = null
        NativeSdr.nativeRtkStop()
        _state.update { it.copy(running = false, ntrip = NtripState.OFF, rateBps = 0.0, message = "") }
    }

    fun clearPoints() = _state.update { it.copy(points = emptyList()) }

    /** Sourcetable of the configured caster, sorted by distance to the last rover position. */
    fun sourcetable(s: AppSettings): List<Mountpoint> {
        val pvt = ReceiverEngine.state.value.pvt
        val st = _state.value.status
        val (lat, lon) = when {
            pvt != null && pvt.hasFix -> pvt.latDeg to pvt.lonDeg
            st.stat != 0 -> st.latDeg to st.lonDeg
            else -> Double.NaN to Double.NaN
        }
        return NtripClient(s.rtkCaster, s.rtkPort, s.rtkUser, s.rtkPassword).sourcetable(lat, lon)
    }

    private suspend fun ntripLoop(s: AppSettings) {
        var backoff = 2000L
        while (currentCoroutineContext().isActive) {
            val c = NtripClient(s.rtkCaster, s.rtkPort, s.rtkUser, s.rtkPassword)
            client = c
            var received = 0L
            var t0 = System.currentTimeMillis()
            try {
                _state.update { it.copy(ntrip = NtripState.CONNECTING, message = "Connecting to ${s.rtkCaster}…") }
                c.stream(s.rtkMount, if (s.rtkSendGga) ({ NativeSdr.nativeRtkGga() }) else null) { buf, n ->
                    NativeSdr.nativeRtkInput(buf, n)
                    received += n
                    val now = System.currentTimeMillis()
                    if (now - t0 >= 1000) {
                        val rate = received * 1000.0 / (now - t0)
                        received = 0; t0 = now
                        _state.update { it.copy(ntrip = NtripState.STREAMING, rateBps = rate, message = "") }
                    }
                    backoff = 2000L
                }
                _state.update { it.copy(ntrip = NtripState.ERROR, rateBps = 0.0, message = "Caster closed the connection") }
            } catch (e: Exception) {
                if (!currentCoroutineContext().isActive) return
                Log.w(TAG, "NTRIP: ${e.message}")
                _state.update { it.copy(ntrip = NtripState.ERROR, rateBps = 0.0, message = e.message ?: "NTRIP error") }
            }
            delay(backoff)
            backoff = (backoff * 2).coerceAtMost(30_000L)
        }
    }

    private suspend fun pollLoop() {
        var lastEpochs = 0L
        var lastTow = -1.0
        while (currentCoroutineContext().isActive) {
            val st = RtkStatus.from(NativeSdr.nativeRtkStatus())
            _state.update { ui ->
                var pts = ui.points
                if (st.solTow != lastTow && (st.stat == RtkQuality.FIX || st.stat == RtkQuality.FLOAT ||
                        st.stat == RtkQuality.DGPS) && st.latDeg != 0.0) {
                    pts = (pts + RtkPoint(st.latDeg, st.lonDeg, st.stat)).takeLast(MAX_POINTS)
                }
                ui.copy(
                    status = st, points = pts, engineMsg = NativeSdr.nativeRtkMessage(),
                    lastBaseEpochMs = if (st.baseEpochs != lastEpochs) System.currentTimeMillis() else ui.lastBaseEpochMs,
                )
            }
            lastEpochs = st.baseEpochs
            lastTow = st.solTow
            delay(1000)
        }
    }

    /** East / north offsets (m) of the points from their mean. */
    fun enOffsets(points: List<RtkPoint>): Triple<List<Pair<Double, Double>>, Double, Double> {
        if (points.isEmpty()) return Triple(emptyList(), 0.0, 0.0)
        val lat0 = points.sumOf { it.latDeg } / points.size
        val lon0 = points.sumOf { it.lonDeg } / points.size
        val k = Math.PI / 180.0 * 6378137.0
        return Triple(points.map { ((it.lonDeg - lon0) * k * cos(lat0 * Math.PI / 180.0)) to ((it.latDeg - lat0) * k) },
                      lat0, lon0)
    }
}
