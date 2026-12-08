// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.core

import java.io.File
import kotlin.math.atan2
import kotlin.math.sqrt

/**
 * Two antennas on the same Iridium LO (conf elise_IRIDIUM2: CH1 and CH2 on 1621.25 MHz): phase between the
 * antennas for every demodulated burst, written to `pdoa_YYYYMMDD_HHMMSS.jsonl` for the orientation solver
 * (experiments/261205_geoloc_qdg/pdoa_app.py). No raw I/Q is kept: one line per burst.
 * The native extractor gives both channels with the same downmix and filter, so
 * x1 conj(x2) does not depend on the modulation: the whole burst is used, not only the preamble.
 */
object IridiumPdoa {
    /** Coherence |sum x1 conj x2| / sqrt(sum |x1|^2 sum |x2|^2), phase arg(sum x1 conj x2) (rad), powers. */
    class Phase(val coh: Double, val dphi: Double, val p1: Double, val p2: Double, val n: Int)

    /** Window [a0, a1) (complex samples) of two interleaved I/Q arrays; null if empty or without power. */
    fun phase(iq1: FloatArray, iq2: FloatArray, a0: Int, a1: Int): Phase? {
        val lo = maxOf(0, a0); val hi = minOf(a1, iq1.size / 2, iq2.size / 2)
        if (hi - lo < 16) return null
        var sr = 0.0; var si = 0.0; var p1 = 0.0; var p2 = 0.0
        for (k in lo until hi) {
            val ar = iq1[2 * k].toDouble(); val ai = iq1[2 * k + 1].toDouble()
            val br = iq2[2 * k].toDouble(); val bi = iq2[2 * k + 1].toDouble()
            sr += ar * br + ai * bi; si += ai * br - ar * bi
            p1 += ar * ar + ai * ai; p2 += br * br + bi * bi
        }
        if (p1 <= 0.0 || p2 <= 0.0) return null
        return Phase(sqrt(sr * sr + si * si) / sqrt(p1 * p2), atan2(si, sr), p1 / (hi - lo), p2 / (hi - lo), hi - lo)
    }

    /** Window of one burst around its unique word [uwSample]: preamble (2.56 ms) and ~8 ms of data. */
    fun window(uwSample: Double, fs: Double): Pair<Int, Int> =
        Pair((uwSample - 2.56e-3 * fs).toInt(), (uwSample + 8e-3 * fs).toInt())

    private var out: java.io.BufferedWriter? = null
    @Volatile var file: File? = null
        private set
    @Volatile var count = 0L
        private set

    /** One burst; the file is opened at the first burst of a session (in IridiumQdg.dir). */
    @Synchronized fun log(wallMs: Long, clockOffS: Double, freqHz: Double, snrDb: Double, ph: Phase,
                          type: String, sat: Int?, beam: Int?) {
        if (!freqHz.isFinite() || !ph.dphi.isFinite()) return
        val w = out ?: open() ?: return
        fun num(v: Double, f: String) = if (v.isFinite()) f.format(java.util.Locale.US, v) else "null"
        val ok = runCatching {
            w.write("{\"wall_ms\":$wallMs,\"clock_off_s\":${num(clockOffS, "%.4f")},\"freq_hz\":${num(freqHz, "%.1f")}," +
                "\"snr_db\":${num(snrDb, "%.1f")},\"coh\":${num(ph.coh, "%.4f")},\"dphi_rad\":${num(ph.dphi, "%.5f")}," +
                "\"p1\":${num(ph.p1, "%.4g")},\"p2\":${num(ph.p2, "%.4g")},\"n\":${ph.n},\"type\":\"$type\"," +
                "\"sat\":${sat ?: "null"},\"beam\":${beam ?: "null"}}\n")
            w.flush()
        }.isSuccess
        if (ok) count++ else { runCatching { w.close() }; out = null }   // disk full / IO error: stop logging
    }

    private fun open(): java.io.BufferedWriter? {
        val d = IridiumQdg.dir ?: return null
        return runCatching {
            d.mkdirs()
            val f = File(d, "pdoa_%s.jsonl".format(java.text.SimpleDateFormat("yyyyMMdd_HHmmss", java.util.Locale.US).format(java.util.Date())))
            file = f; count = 0
            f.bufferedWriter()
        }.getOrNull()?.also { out = it }
    }

    @Synchronized fun stop() {
        runCatching { out?.close() }; out = null
        count = 0
    }
}
