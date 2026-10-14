// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlin.math.abs
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sqrt

data class LoopTunerState(
    val active: Boolean = false,
    val pllHz: Double = 0.0,
    val fllWideHz: Double = 0.0,
    val fllNarrowHz: Double = 0.0,
    val jitterHz: Double = Double.NaN,   // common (oscillator) frequency jitter
    val cn0Ref: Double = Double.NaN,     // C/N0 used for the thermal noise (25th percentile)
    val losses: Int = 0,                 // loss of lock events in the last window
    val reason: String = "",
)

/**
 * Automatic PLL / FLL bandwidth (Settings > Auto loop bandwidth).
 *
 * Every poll (0.5 s) the Doppler of each locked satellite is recorded. A satellite's own
 * Doppler changes slowly (< 1 Hz/s) and is removed by its mean rate over the window; what is
 * left and common to all satellites is the frequency jitter of the receiver oscillator (TCXO,
 * wind, temperature). Every UPDATE_S seconds the PLL bandwidth that minimises the total phase
 * error is chosen (Kaplan & Hegarty, Understanding GPS, §5.6):
 *   thermal  σt = 57.3 sqrt(Bn / C/N0 (1 + 1 / (2 T C/N0)))  deg
 *   dynamic  σd ≈ 360 · 0.7845 / (2π) · jitter / Bn           deg (3rd-order loop, ω0 = Bn/0.7845)
 * The weakest satellites (25th percentile of C/N0) set the thermal term. Losses of lock add a
 * margin. Changes are limited to ±5 Hz per update. FLL wide = PLL, FLL narrow = PLL / 2.
 * The bandwidths are global to the receiver (Pocket SDR sdr_b_pll / sdr_b_fll_*).
 */
object LoopTuner {
    private const val UPDATE_S = 10.0
    private const val POLL_S = 0.5
    private const val WINDOW = (20 / POLL_S).toInt()          // 20 s of history
    private const val T_COH = 0.01                            // coherent integration (s)
    private val PLL_GRID = (5..40).map { it.toDouble() }

    private val _state = MutableStateFlow(LoopTunerState())
    val state: StateFlow<LoopTunerState> = _state.asStateFlow()

    private val history = HashMap<String, ArrayDeque<Double>>()   // key sat/sig -> Doppler
    private val lastLock = HashMap<String, Double>()
    private val common = ArrayDeque<Double>()
    private var losses = 0
    private var elapsed = 0.0
    private var pll = 20.0

    fun reset(startPll: Double, active: Boolean) {
        history.clear(); lastLock.clear(); common.clear()
        losses = 0; elapsed = 0.0; pll = startPll
        _state.value = LoopTunerState(active = active, pllHz = pll, fllWideHz = pll, fllNarrowHz = pll / 2,
                                      reason = if (active) "measuring…" else "")
    }

    /** Feed one poll of channel status; returns new bandwidths (pll, fllW, fllN) when they change. */
    fun update(chs: List<ChannelStatus>): Triple<Double, Double, Double>? {
        if (!_state.value.active) return null
        if (AlgoLab.state.value.running.isNotEmpty()) return null      // lab test in progress
        if (RtkEngine.state.value.running) return null                 // RTK: keep the PLL constant (no cycle slips)
        // losses of lock: a channel disappears or its lock time restarts
        val seen = HashSet<String>()
        for (c in chs) {
            val k = c.sat + "/" + c.sig
            seen += k
            val prev = lastLock[k]
            if (prev != null && c.lockSec + POLL_S < prev) losses++
            lastLock[k] = c.lockSec
            history.getOrPut(k) { ArrayDeque() }.apply { addLast(c.doppler); while (size > WINDOW) removeFirst() }
        }
        for (k in lastLock.keys - seen) { if ((lastLock[k] ?: 0.0) > 5.0) losses++; lastLock.remove(k); history.remove(k) }

        // common jitter: median over satellites of (ΔDoppler - mean ΔDoppler of that satellite)
        val res = ArrayList<Double>()
        for (h in history.values) {
            if (h.size < 6) continue
            val d = (1 until h.size).map { h[it] - h[it - 1] }
            res += d.last() - d.average()
        }
        if (res.size >= 3) {
            common.addLast(res.sorted()[res.size / 2])
            while (common.size > WINDOW) common.removeFirst()
        }

        elapsed += POLL_S
        if (elapsed < UPDATE_S || common.size < 10) return null
        elapsed = 0.0

        val jitter = sqrt(common.sumOf { it * it } / common.size)
        val cn0s = chs.map { it.cn0 }.filter { it > 0 }.sorted()
        if (cn0s.isEmpty()) return null
        val cn0 = cn0s[(cn0s.size - 1) / 4]
        val cl = 10.0.pow(cn0 / 10.0)
        fun total(bn: Double): Double {
            val th = 57.3 * sqrt(bn / cl * (1 + 1 / (2 * T_COH * cl)))
            val dy = 360.0 * 0.7845 / (2 * Math.PI) * jitter / bn
            return sqrt(th * th + dy * dy)
        }
        var best = PLL_GRID.minBy { total(it) }
        val lossNow = losses
        if (lossNow >= 2) best += 5.0                       // margin when satellites drop out
        losses = 0
        val target = best.coerceIn(5.0, 40.0)
        val next = (pll + (target - pll).coerceIn(-5.0, 5.0)).roundToInt().toDouble()
        val changed = abs(next - pll) >= 2.0
        if (changed) pll = next
        _state.value = LoopTunerState(
            active = true, pllHz = pll, fllWideHz = pll, fllNarrowHz = (pll / 2).coerceAtLeast(2.0),
            jitterHz = jitter, cn0Ref = cn0, losses = lossNow,
            reason = "TCXO jitter %.1f Hz · weak sats %.0f dB-Hz · %d lock losses → PLL %.0f Hz (σφ %.0f°)"
                .format(jitter, cn0, lossNow, pll, total(pll)),
        )
        return if (changed) Triple(pll, pll, (pll / 2).coerceAtLeast(2.0)) else null
    }
}
