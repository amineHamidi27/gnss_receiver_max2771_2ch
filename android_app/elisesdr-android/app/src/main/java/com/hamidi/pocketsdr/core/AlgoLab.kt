// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Tunes the Pocket SDR core by Tomoji Takasu (BSD-2-Clause) through sdr_rcv_setopt()

package com.hamidi.pocketsdr.core

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlin.math.cos
import kotlin.math.sqrt

/** One receiver algorithm parameter (key of Pocket SDR sdr_rcv_setopt). */
data class AlgoParam(
    val key: String, val label: String, val hint: String, val unit: String,
    val choices: List<Double>, val fmt: String = "%.2f",
)

data class AlgoProfile(val name: String, val description: String, val values: Map<String, Double>)

/** Result of one timed test. */
data class LabRun(
    val profile: String,
    val values: Map<String, Double>,
    val seconds: Int,
    val availability: Double,      // % of seconds with a position
    val meanUsed: Double,          // satellites used in the solution
    val meanLocked: Double,        // locked channels
    val meanCn0: Double,           // dB-Hz over locked channels
    val losses: Int,               // lock losses
    val spread2d: Double,          // m rms around the mean position (NaN if < 2 fixes)
    val ttff: Double,              // s to the first fix in the run (NaN if no fix, 0 if already fixed)
) {
    /** Higher is better: availability first, then satellites, stability and precision. */
    val score: Double get() = availability + 3.0 * meanUsed + meanLocked - 0.5 * losses -
        (if (spread2d.isNaN()) 30.0 else minOf(spread2d, 30.0))
}

data class LabState(
    val values: Map<String, Double> = AlgoLab.DEFAULT,
    val profile: String = "Board 20 Hz",
    val running: String = "",      // profile under test, "" = idle
    val progress: Double = 0.0,    // 0..1 of the current test
    val autoIndex: Int = -1,       // auto-optimise: index in PROFILES, -1 = off
    val live: LabRun? = null,      // metrics of the test in progress
    val runs: List<LabRun> = emptyList(),
    val message: String = "",
)

/**
 * Algorithm lab: applies sets of tracking / acquisition parameters to the running receiver,
 * measures their effect over a fixed time and compares them. Parameters act immediately on the
 * tracking loops; acquisition parameters act on the next satellite searches.
 */
object AlgoLab {
    val PARAMS = listOf(
        AlgoParam("t_acq", "Acquisition integration", "Longer = finds weaker satellites, slower search", "s",
                  listOf(0.01, 0.02, 0.04, 0.08, 0.16), "%.2f"),
        AlgoParam("max_dop", "Acquisition Doppler range", "Wider if the TCXO is far off (cold)", "Hz",
                  listOf(3000.0, 5000.0, 8000.0, 10000.0), "±%.0f"),
        AlgoParam("thres_cn0_l", "Lock threshold", "Lower = accepts weaker satellites (more false locks)", "dB-Hz",
                  listOf(28.0, 30.0, 32.0, 33.0, 34.0, 36.0), "%.0f"),
        AlgoParam("thres_cn0_u", "Loss threshold", "Lower = keeps weak satellites longer", "dB-Hz",
                  listOf(20.0, 22.0, 25.0, 28.0), "%.0f"),
        AlgoParam("lost_th", "Loss tolerance", "Bad 0.5 s windows before a satellite is dropped", "windows",
                  listOf(2.0, 4.0, 8.0, 12.0), "%.0f"),
        AlgoParam("thres_pli", "Phase lock minimum", "Lower = tolerates a noisy PLL (unstable TCXO)", "",
                  listOf(0.10, 0.15, 0.25, 0.40), "%.2f"),
        AlgoParam("b_pll", "PLL bandwidth", "Wider follows TCXO jumps, narrower rejects noise", "Hz",
                  listOf(5.0, 10.0, 15.0, 20.0, 25.0, 30.0), "%.0f"),
        AlgoParam("b_fll_w", "FLL bandwidth (wide)", "Frequency pull-in", "Hz",
                  listOf(5.0, 10.0, 15.0, 20.0, 30.0), "%.0f"),
        AlgoParam("b_fll_n", "FLL bandwidth (narrow)", "Frequency loop after pull-in", "Hz",
                  listOf(2.0, 5.0, 8.0, 10.0, 15.0), "%.0f"),
        AlgoParam("b_dll", "DLL bandwidth", "Code loop", "Hz", listOf(0.1, 0.25, 0.5, 1.0), "%.2f"),
        AlgoParam("t_dll", "DLL integration", "Longer = less code noise at low C/N0", "s",
                  listOf(0.01, 0.02, 0.05, 0.1), "%.2f"),
        AlgoParam("sp_corr", "Correlator spacing", "Narrow resists multipath, wide is more robust", "chip",
                  listOf(0.1, 0.25, 0.5), "%.2f"),
        AlgoParam("el_mask", "Elevation mask", "Lower = more satellites, noisier ones", "°",
                  listOf(5.0, 10.0, 15.0, 20.0), "%.0f"),
    )

    val DEFAULT = mapOf(
        "t_acq" to 0.02, "max_dop" to 5000.0, "thres_cn0_l" to 34.0, "thres_cn0_u" to 25.0,
        "lost_th" to 4.0, "thres_pli" to 0.25, "b_pll" to 20.0, "b_fll_w" to 20.0, "b_fll_n" to 10.0,
        "b_dll" to 0.5, "t_dll" to 0.02, "sp_corr" to 0.25, "el_mask" to 15.0,
    )

    val PROFILES = listOf(
        AlgoProfile("Pocket SDR default", "Original loops (5 Hz PLL), good TCXO and clear sky",
            DEFAULT + mapOf("b_pll" to 5.0, "b_fll_w" to 5.0, "b_fll_n" to 2.0, "b_dll" to 0.25)),
        AlgoProfile("Board 20 Hz", "Current setting of this board (unstable TCXO)", DEFAULT),
        AlgoProfile("Weak signal", "Trees, wet antenna, indoor window: longer integrations, tolerant thresholds",
            DEFAULT + mapOf("t_acq" to 0.08, "max_dop" to 8000.0, "thres_cn0_l" to 30.0, "thres_cn0_u" to 22.0,
                            "lost_th" to 8.0, "thres_pli" to 0.15, "b_pll" to 15.0, "b_fll_w" to 15.0,
                            "b_fll_n" to 8.0, "b_dll" to 0.25, "t_dll" to 0.05, "sp_corr" to 0.5, "el_mask" to 5.0)),
        AlgoProfile("Cold / wind", "TCXO jumping (cold, wind on the board): wide loops, tolerant lock",
            DEFAULT + mapOf("t_acq" to 0.04, "max_dop" to 8000.0, "thres_cn0_u" to 23.0, "lost_th" to 8.0,
                            "thres_pli" to 0.15, "b_pll" to 30.0, "b_fll_w" to 30.0, "b_fll_n" to 15.0,
                            "el_mask" to 10.0)),
        AlgoProfile("Urban multipath", "Buildings: narrow correlator, higher mask, strict lock",
            DEFAULT + mapOf("sp_corr" to 0.1, "el_mask" to 20.0, "thres_cn0_l" to 35.0)),
    )

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow(LabState())
    val state: StateFlow<LabState> = _state.asStateFlow()
    private var job: Job? = null

    /** Applies values to the receiver now (no effect when it is stopped: applied at the next start). */
    fun apply(values: Map<String, Double>, profile: String = "Custom") {
        values.forEach { (k, v) -> NativeSdr.nativeSetOption(k, v) }
        _state.update { it.copy(values = values, profile = profile) }
    }

    fun setValue(key: String, v: Double) = apply(_state.value.values + (key to v))

    fun encode(values: Map<String, Double>) = values.entries.joinToString(";") { "${it.key}=${it.value}" }
    fun decode(s: String): Map<String, Double> = DEFAULT + s.split(';').mapNotNull {
        val kv = it.split('='); if (kv.size == 2) kv[1].toDoubleOrNull()?.let { v -> kv[0] to v } else null
    }.toMap()

    fun clearRuns() = _state.update { it.copy(runs = emptyList()) }

    fun stop() {
        job?.cancel(); job = null
        _state.update { it.copy(running = "", progress = 0.0, autoIndex = -1, message = "Stopped") }
    }

    /** Timed test of the current values. */
    fun runTest(seconds: Int) {
        if (job?.isActive == true) return
        val st = _state.value
        job = scope.launch {
            measure(st.profile, st.values, seconds)?.let { r -> _state.update { it.copy(runs = it.runs + r) } }
            _state.update { it.copy(running = "", progress = 0.0, live = null) }
        }
    }

    /** Tries every profile for [seconds] each, then keeps the best one. */
    fun autoOptimise(seconds: Int) {
        if (job?.isActive == true) return
        job = scope.launch {
            val results = ArrayList<LabRun>()
            for ((i, p) in PROFILES.withIndex()) {
                _state.update { it.copy(autoIndex = i) }
                apply(p.values, p.name)
                delay(5000)                               // let the loops settle on the new values
                val r = measure(p.name, p.values, seconds) ?: return@launch
                results += r
                _state.update { it.copy(runs = it.runs + r) }
            }
            val best = results.maxBy { it.score }
            apply(best.values, best.profile)
            _state.update { it.copy(running = "", progress = 0.0, autoIndex = -1, live = null,
                message = "Best: ${best.profile} (score %.0f) — applied".format(best.score)) }
        }
    }

    private suspend fun measure(name: String, values: Map<String, Double>, seconds: Int): LabRun? {
        _state.update { it.copy(running = name, progress = 0.0, message = "") }
        var fixes = 0; var used = 0.0; var locked = 0.0; var cn0 = 0.0; var nCn0 = 0; var losses = 0
        var ttff = Double.NaN
        val pos = ArrayList<Pair<Double, Double>>()
        val lastLock = HashMap<String, Double>()
        var lastTime = ""
        for (t in 1..seconds) {
            delay(1000)
            val rx = ReceiverEngine.state.value
            if (rx.state != ReceiverState.RUNNING) {
                _state.update { it.copy(running = "", message = "Receiver stopped: test cancelled") }
                return null
            }
            val chs = rx.channels
            locked += chs.size
            chs.filter { it.cn0 > 0 }.forEach { cn0 += it.cn0; nCn0++ }
            val seen = HashSet<String>()
            for (c in chs) {
                val k = c.sat + "/" + c.sig; seen += k
                val p = lastLock[k]
                if (p != null && c.lockSec + 1.0 < p) losses++
                lastLock[k] = c.lockSec
            }
            (lastLock.keys - seen).toList().forEach { if ((lastLock[it] ?: 0.0) > 5) losses++; lastLock.remove(it) }
            val pvt = rx.pvt
            if (pvt != null && pvt.hasFix) {
                fixes++; used += pvt.nsUsed
                if (pvt.time != lastTime) pos += pvt.latDeg to pvt.lonDeg
                lastTime = pvt.time
                if (ttff.isNaN()) ttff = (t - 1).toDouble()
            }
            val live = summary(name, values, t, fixes, used, locked, cn0, nCn0, losses, pos, ttff)
            _state.update { it.copy(progress = t.toDouble() / seconds, live = live) }
        }
        return summary(name, values, seconds, fixes, used, locked, cn0, nCn0, losses, pos, ttff)
    }

    private fun summary(name: String, values: Map<String, Double>, n: Int, fixes: Int, used: Double,
                        locked: Double, cn0: Double, nCn0: Int, losses: Int,
                        pos: List<Pair<Double, Double>>, ttff: Double): LabRun {
        var spread = Double.NaN
        if (pos.size >= 2) {
            val la = pos.sumOf { it.first } / pos.size; val lo = pos.sumOf { it.second } / pos.size
            val k = Math.PI / 180 * 6378137.0; val c = cos(la * Math.PI / 180)
            spread = sqrt(pos.sumOf { val dn = (it.first - la) * k; val de = (it.second - lo) * k * c; dn * dn + de * de } / pos.size)
        }
        return LabRun(name, values, n, 100.0 * fixes / n, if (fixes > 0) used / fixes else 0.0,
                      locked / n, if (nCn0 > 0) cn0 / nCn0 else 0.0, losses, spread, ttff)
    }
}
