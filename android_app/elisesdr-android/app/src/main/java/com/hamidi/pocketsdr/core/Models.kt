// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.core

/** One tracked (locked) receiver channel. */
data class ChannelStatus(
    val sat: String,
    val sig: String,
    val prn: Int,
    val rfch: Int,
    val cn0: Double,
    val doppler: Double,
    val lockSec: Double,
    val towValid: Int,
    val elDeg: Double,
    val azDeg: Double,
    val used: Boolean,
    /** Carrier lock indicator cos(2 phi), -1..1 (1 = locked). Fields below are absent on old 11-field lines. */
    val pli: Double = Double.NaN,
    val bitSync: Boolean = false,
    val frameSync: Boolean = false,
    val reversed: Boolean = false,
    val navOk: Int = 0,
    val navErr: Int = 0,
    /** Time of week (s) or NaN. */
    val towS: Double = Double.NaN,
    /** A valid broadcast ephemeris is held for this satellite. */
    val eph: Boolean = false,
    /** ~120 s mean L1 ionospheric delay from P2-P1 (m), NaN if unavailable. */
    val ionoM: Double = Double.NaN,
) {
    /** Constellation letter: G, E, C, R, J, I. */
    val system: Char get() = sat.firstOrNull() ?: '?'

    companion object {
        fun parseAll(text: String): List<ChannelStatus> =
            text.lineSequence().mapNotNull { line ->
                val f = line.split('\t')
                if (f.size < 11) return@mapNotNull null
                val prn = f[2].toIntOrNull() ?: return@mapNotNull null
                val rfch = f[3].toIntOrNull() ?: return@mapNotNull null
                val cn0 = f[4].toDoubleOrNull()?.takeIf { it.isFinite() } ?: return@mapNotNull null
                val doppler = f[5].toDoubleOrNull()?.takeIf { it.isFinite() } ?: return@mapNotNull null
                val lockSec = f[6].toDoubleOrNull()?.takeIf { it.isFinite() } ?: return@mapNotNull null
                val towValid = f[7].toIntOrNull() ?: return@mapNotNull null
                val elDeg = f[8].toDoubleOrNull()?.takeIf { it.isFinite() } ?: return@mapNotNull null
                val azDeg = f[9].toDoubleOrNull()?.takeIf { it.isFinite() } ?: return@mapNotNull null
                val used = f[10].toIntOrNull() ?: return@mapNotNull null
                // prn: GLONASS G1CA/G2CA carry the frequency channel number (-7..6), so 0 and
                // negative values are valid. el: -90..90 (below the horizon possible, -1 = unknown).
                if (f[0].isBlank() || f[1].isBlank() || prn < -7 || rfch <= 0 ||
                    cn0 !in -10.0..100.0 || lockSec < 0.0 || elDeg !in -90.0..90.0 ||
                    azDeg !in 0.0..360.0 || used !in 0..1
                ) return@mapNotNull null
                // Optional tracking details (fields 12..20); missing or malformed -> defaults.
                fun d(i: Int) = f.getOrNull(i)?.toDoubleOrNull()?.takeIf { !it.isInfinite() } ?: Double.NaN
                fun n(i: Int) = f.getOrNull(i)?.toIntOrNull() ?: 0
                ChannelStatus(
                    sat = f[0], sig = f[1], prn = prn,
                    rfch = rfch, cn0 = cn0, doppler = doppler, lockSec = lockSec,
                    towValid = towValid, elDeg = elDeg, azDeg = azDeg, used = used == 1,
                    pli = d(11), bitSync = n(12) > 0, frameSync = n(13) > 0, reversed = n(14) > 0,
                    navOk = n(15), navErr = n(16), towS = d(17), eph = n(18) > 0, ionoM = d(19),
                )
            }.toList()
    }
}

/** PVT solution. [stat] follows RTKLIB SOLQ_* (0 none, 5 single, …). */
data class PvtSolution(
    val time: String,
    val latDeg: Double,
    val lonDeg: Double,
    val heightM: Double,
    val nsUsed: Int,
    val nsat: Int,
    val stat: Int,
    /** Doppler velocity east / north / up (m/s), null if not given by the engine. */
    val velEnu: DoubleArray? = null,
) {
    /** Horizontal speed from the Dopplers (m/s), or null. */
    val speedMs: Double? get() = velEnu?.let { kotlin.math.hypot(it[0], it[1]) }

    val hasFix: Boolean get() =
        stat != 0 && latDeg.isFinite() && latDeg in -90.0..90.0 &&
            lonDeg.isFinite() && lonDeg in -180.0..180.0 && heightM.isFinite()

    val statLabel: String
        get() = when (stat) {
            0 -> "NO FIX"
            1 -> "RTK FIX"
            2 -> "FLOAT"
            3 -> "SBAS"
            4 -> "DGPS"
            5 -> "FIX · SPP"
            6 -> "PPP"
            else -> "FIX"
        }

    companion object {
        fun parse(text: String): PvtSolution? {
            val f = text.split('\t')
            if (f.size < 7) return null
            val lat = f[1].toDoubleOrNull()?.takeIf { it.isFinite() && it in -90.0..90.0 } ?: return null
            val lon = f[2].toDoubleOrNull()?.takeIf { it.isFinite() && it in -180.0..180.0 } ?: return null
            val height = f[3].toDoubleOrNull()?.takeIf { it.isFinite() } ?: return null
            val nsUsed = f[4].toIntOrNull()?.takeIf { it >= 0 } ?: return null
            val nsat = f[5].toIntOrNull()?.takeIf { it >= 0 } ?: return null
            val stat = f[6].toIntOrNull()?.takeIf { it in 0..6 } ?: return null
            return PvtSolution(
                time = if (f[0].startsWith("1970")) "" else f[0],  // no time yet
                latDeg = lat, lonDeg = lon, heightM = height,
                nsUsed = nsUsed, nsat = nsat, stat = stat,
                velEnu = if (f.size >= 10) (7..9).map { f[it].toDoubleOrNull() ?: Double.NaN }
                    .takeIf { v -> v.all { it.isFinite() } }?.toDoubleArray() else null,
            )
        }
    }
}

/** IF stream and RF front-end status. */
data class RfInfo(
    val nrfch: Int = 0,
    val fs: Double = 0.0,
    val rateMBs: Double = 0.0,
    val bufferUse: Double = 0.0,
    val totalMB: Double = 0.0,          // received since start (integrated in ReceiverEngine)
    val nch: Int = 0,
    val nlock: Int = 0,
    val lo: List<Double> = emptyList(),
    val iq: List<Int> = emptyList(),   // 1: real (I), 2: complex (IQ)
) {
    companion object {
        fun from(v: DoubleArray): RfInfo {
            if (v.size < 7) return RfInfo()
            val n = v[0].toInt()
            return RfInfo(
                nrfch = n, fs = v[1], rateMBs = v[2] / 1e6, bufferUse = v[3],   // native rate in bytes/s
                totalMB = v[4], nch = v[5].toInt(), nlock = v[6].toInt(),
                lo = (0 until n).mapNotNull { v.getOrNull(7 + it) },
                iq = (0 until n).mapNotNull { v.getOrNull(7 + n + it)?.toInt() },
            )
        }
    }
}

/** I/Q sample histogram of one RF channel. */
data class Histogram(val values: List<Int>, val i: List<Double>, val q: List<Double>) {
    companion object {
        fun from(v: DoubleArray): Histogram {
            val n = v.firstOrNull()?.toInt() ?: 0
            if (n <= 0 || v.size < 1 + 3 * n) return Histogram(emptyList(), emptyList(), emptyList())
            return Histogram(
                values = (0 until n).map { v[1 + it].toInt() },
                i = (0 until n).map { v[1 + n + it] },
                q = (0 until n).map { v[1 + 2 * n + it] },
            )
        }
    }
}

/** Snapshot of one RF channel for the spectrum screen. */
data class RfChannelView(
    val index: Int,          // 1-based
    val lo: Double,          // Hz
    val iq: Int,             // 1: real (I), 2: complex (IQ)
    val psd: FloatArray,     // dB/Hz
    val hist: Histogram,
    val gain: Int,           // dB, 0 = AGC, -1 = n/a
)

enum class ReceiverState { IDLE, STARTING, RUNNING, FINISHED, ERROR }

data class ReceiverUiState(
    val state: ReceiverState = ReceiverState.IDLE,
    val message: String = "",
    val rf: RfInfo = RfInfo(),
    val channels: List<ChannelStatus> = emptyList(),
    val pvt: PvtSolution? = null,
    val rfViews: List<RfChannelView> = emptyList(),
    val elapsedSec: Long = 0,
)

/** One point of the receiver trajectory (one PVT epoch with a fix). */
data class TrackPoint(
    val time: String,
    val latDeg: Double,
    val lonDeg: Double,
    val heightM: Double,
    val nsUsed: Int,
    /** Doppler velocity east / north (m/s), null if unknown. */
    val velE: Double? = null,
    val velN: Double? = null,
    /** Solution quality (RtkQuality code): FIX / FLOAT from RTK, SINGLE for the point position. */
    val quality: Int = RtkQuality.SINGLE,
)
