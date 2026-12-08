// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlin.math.abs
import kotlin.math.roundToLong

enum class IfType(val label: String, val mitigation: String) {
    DC("DC / LO leakage", "Zero-IF offset of the MAX2771. Harmless for most satellites; the notch removes it."),
    CLOCK("Board clock harmonic", "Spur of the 24 MHz TCXO or 48 MHz FX2 clock. Notch, ferrite on the USB cable, shielding."),
    IMAGE("I/Q image", "Mirror of another line caused by I/Q imbalance. Removed with the original line by the notch."),
    CW("Narrowband (CW) interference", "Continuous carrier, external or from the board. The notch removes it with negligible signal loss."),
    SWEPT("Swept / chirp jammer", "Frequency moves (personal privacy device). Cannot be notched: move away, pulse blanking helps a little."),
    PARTIAL("Partial-band interference", "Several hundred kHz wide. The notch only reduces it; narrower IF filter or shielding."),
    PULSED("Pulsed interference", "Bursts (radar, DME, satellite phones, electrical noise). Pulse blanking removes the affected samples."),
    WIDEBAND("Wideband interference / blockage", "C/N0 dropped on every satellite without a visible line: wideband jammer or antenna masked. No digital fix."),
    SATURATION("ADC saturation", "Too many full-scale samples: gain too high or a strong interferer near the band."),
}

data class Interference(
    val ch: Int,                 // RF channel, 1-based
    val type: IfType,
    val freqHz: Double = Double.NaN,   // from the LO
    val levelDb: Double = Double.NaN,  // above the local noise floor
    val notched: Boolean = false,
    val detail: String = "",
)

/**
 * Detects and classifies interference from the PSD, the sample histogram, the pulse statistics
 * of ifm.c and the C/N0 of the tracked satellites; manages the automatic notch filters.
 */
object InterferenceAnalyzer {
    private const val SPUR_DB = 8.0       // line above the local floor
    private const val MAX_NOTCH = 4

    private val _items = MutableStateFlow<List<Interference>>(emptyList())
    val items: StateFlow<List<Interference>> = _items.asStateFlow()

    private val prevSpurs = HashMap<Int, List<Double>>()      // ch -> spur freqs of the previous poll
    private val seenTwice = HashMap<Int, MutableMap<Long, Int>>()
    private val notches = HashMap<Int, MutableList<Double>>()   // ch -> sticky notch freqs
    private var cn0Base = Double.NaN
    private var polls = 0
    var notchEnabled = false
        private set

    fun reset(notch: Boolean, blank: Boolean) {
        prevSpurs.clear(); seenTwice.clear(); notches.clear()
        cn0Base = Double.NaN; polls = 0
        notchEnabled = notch
        NativeSdr.nativeIfmReset()
        NativeSdr.nativeIfmSetBlanking(blank)
        _items.value = emptyList()
    }

    fun setNotch(on: Boolean) {
        notchEnabled = on
        if (!on) {
            notches.keys.forEach { NativeSdr.nativeIfmSetNotches(it - 1, DoubleArray(0)) }
            notches.clear()
        }
    }

    fun setBlanking(on: Boolean) = NativeSdr.nativeIfmSetBlanking(on)

    private fun freqOf(i: Int, n: Int, fs: Double, complex: Boolean) =
        if (complex) (i - n / 2) * fs / n else i * fs / 2 / n

    /** One analysis, called every second with the spectra and channel status. */
    fun analyze(views: List<RfChannelView>, fs: Double, chs: List<ChannelStatus>) {
        if (fs <= 0) return
        polls++
        val out = ArrayList<Interference>()
        for (v in views) {
            val n = v.psd.size
            if (n < 16) continue
            val complex = v.iq == 2
            val bin = (if (complex) fs else fs / 2) / n
            val psd = v.psd.map { it.toDouble() }

            // ---- lines: local maxima well above the local median ----
            data class Spur(val i: Int, val f: Double, val db: Double, val width: Int)
            val spurs = ArrayList<Spur>()
            for (i in 2 until n - 2) {
                if (!psd[i].isFinite() || psd[i] < psd[i - 1] || psd[i] < psd[i + 1]) continue
                val lo = maxOf(0, i - 16); val hi = minOf(n, i + 17)
                val local = psd.subList(lo, hi).filter { it.isFinite() }.sorted()
                val med = local[local.size / 2]
                if (psd[i] - med < SPUR_DB) continue
                var w = 1
                var k = i - 1; while (k >= 0 && psd[k] > med + 4) { w++; k-- }
                k = i + 1; while (k < n && psd[k] > med + 4) { w++; k++ }
                spurs += Spur(i, freqOf(i, n, fs, complex), psd[i] - med, w)
            }
            val prev = prevSpurs[v.index].orEmpty()
            prevSpurs[v.index] = spurs.map { it.f }

            for (s in spurs) {
                val absF = v.lo + s.f
                fun nearHarm(clk: Double) = abs(absF - Math.round(absF / clk) * clk) < 2 * bin
                val mirror = complex && spurs.any { o -> o !== s && abs(o.f + s.f) < 1.5 * bin && o.db > s.db + 6 }
                val stable = prev.any { abs(it - s.f) < 2 * bin }
                val moved = !stable && prev.any { abs(it - s.f) < 20 * bin }
                val type = when {
                    complex && abs(s.f) < 2 * bin -> IfType.DC
                    mirror -> IfType.IMAGE
                    s.width > 6 -> IfType.PARTIAL
                    moved && polls > 2 -> IfType.SWEPT
                    nearHarm(24e6) || nearHarm(48e6) || nearHarm(12e6) -> IfType.CLOCK
                    else -> IfType.CW
                }
                // automatic notch: stable narrow lines seen twice
                var notched = false
                if (notchEnabled && type != IfType.SWEPT && type != IfType.PARTIAL) {
                    val key = (s.f / bin).roundToLong()
                    val m = seenTwice.getOrPut(v.index) { HashMap() }
                    m[key] = (m[key] ?: 0) + 1
                    val list = notches.getOrPut(v.index) { ArrayList() }
                    if (m[key]!! >= 2 && list.none { abs(it - s.f) < 2 * bin } && list.size < MAX_NOTCH) {
                        list += s.f
                        NativeSdr.nativeIfmSetNotches(v.index - 1, list.toDoubleArray())
                    }
                    notched = list.any { abs(it - s.f) < 2 * bin }
                }
                out += Interference(v.index, type, s.f, s.db, notched,
                    "%.3f MHz from LO (%.3f MHz)%s".format(s.f / 1e6, absF / 1e6,
                        if (type == IfType.CLOCK) " · near a 12/24/48 MHz harmonic" else ""))
            }
            // lines already notched (they no longer show in the spectrum)
            notches[v.index].orEmpty().filter { f -> spurs.none { abs(it.f - f) < 2 * bin } }.forEach { f ->
                out += Interference(v.index, if (complex && abs(f) < 2 * bin) IfType.DC else IfType.CW, f,
                                    Double.NaN, true, "%.3f MHz from LO · removed by the notch".format(f / 1e6))
            }

            // ---- pulses (ifm.c) ----
            val st = NativeSdr.nativeIfmStats(v.index - 1)
            if (st.size >= 4 && (st[0] > 1e-3 || st[1] >= 3)) {
                out += Interference(v.index, IfType.PULSED, detail =
                    "%.0f bursts/s · %.2f %% of the samples%s".format(st[1], st[0] * 100,
                        if (st[2] > 0) " · blanked" else ""), notched = st[2] > 0)
            }

            // ---- saturation (histogram) ----
            val h = v.hist
            if (h.values.isNotEmpty()) {
                val maxAbs = h.values.maxOf { abs(it) }
                val tot = h.i.sum()
                val full = h.values.indices.filter { abs(h.values[it]) == maxAbs }.sumOf { h.i[it] }
                if (tot > 0 && maxAbs > 1 && full / tot > 0.45) {
                    out += Interference(v.index, IfType.SATURATION,
                        detail = "%.0f %% of the samples at full scale (normal ≈ 33 %%)".format(100 * full / tot))
                }
            }
        }

        // ---- wideband: C/N0 of every satellite dropped, no line explains it ----
        val cn0 = chs.map { it.cn0 }.filter { it > 0 }.sorted()
        if (cn0.size >= 4) {
            val med = cn0[cn0.size / 2]
            if (cn0Base.isNaN() || med > cn0Base) cn0Base = if (cn0Base.isNaN()) med else cn0Base + 0.1 * (med - cn0Base)
            if (cn0Base - med > 4.0 && out.none { it.type == IfType.CW || it.type == IfType.PARTIAL }) {
                out += Interference(0, IfType.WIDEBAND,
                    detail = "median C/N0 %.1f dB-Hz, %.1f dB below the session reference".format(med, cn0Base - med))
            }
        }
        _items.value = out.sortedWith(compareBy({ it.ch }, { it.type.ordinal }))
    }
}
