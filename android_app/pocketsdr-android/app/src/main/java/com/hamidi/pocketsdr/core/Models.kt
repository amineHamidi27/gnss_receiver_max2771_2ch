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
) {
    /** Constellation letter: G, E, C, R, J, I. */
    val system: Char get() = sat.firstOrNull() ?: '?'

    companion object {
        fun parseAll(text: String): List<ChannelStatus> =
            text.lineSequence().mapNotNull { line ->
                val f = line.split('\t')
                if (f.size < 11) return@mapNotNull null
                ChannelStatus(
                    sat = f[0], sig = f[1], prn = f[2].toIntOrNull() ?: 0,
                    rfch = f[3].toIntOrNull() ?: 0,
                    cn0 = f[4].toDoubleOrNull() ?: 0.0,
                    doppler = f[5].toDoubleOrNull() ?: 0.0,
                    lockSec = f[6].toDoubleOrNull() ?: 0.0,
                    towValid = f[7].toIntOrNull() ?: 0,
                    elDeg = f[8].toDoubleOrNull() ?: -1.0,
                    azDeg = f[9].toDoubleOrNull() ?: 0.0,
                    used = f[10] == "1",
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
) {
    val hasFix: Boolean get() = stat != 0 && (latDeg != 0.0 || lonDeg != 0.0)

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
            return PvtSolution(
                time = if (f[0].startsWith("1970")) "" else f[0],  // no time yet
                latDeg = f[1].toDoubleOrNull() ?: 0.0,
                lonDeg = f[2].toDoubleOrNull() ?: 0.0,
                heightM = f[3].toDoubleOrNull() ?: 0.0,
                nsUsed = f[4].toIntOrNull() ?: 0,
                nsat = f[5].toIntOrNull() ?: 0,
                stat = f[6].toIntOrNull() ?: 0,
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
    val totalMB: Double = 0.0,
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
                nrfch = n, fs = v[1], rateMBs = v[2], bufferUse = v[3],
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
)
