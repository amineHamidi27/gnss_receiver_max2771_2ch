// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.core

/** A GNSS signal supported by the Pocket SDR core, with its default PRN set. */
data class GnssSignal(
    val id: String,          // Pocket SDR signal ID (sdr_code.c)
    val system: String,      // human-readable constellation
    val band: String,
    val prns: IntRange,
)

object Signals {
    val all: List<GnssSignal> = listOf(
        GnssSignal("L1CA", "GPS", "L1", 1..32),
        GnssSignal("L1CP", "GPS", "L1", 1..32),
        GnssSignal("L1CD", "GPS", "L1", 1..32),   // L1C data (25 % of the L1C power, pilot L1CP is easier)
        GnssSignal("L2CM", "GPS", "L2", 1..32),
        GnssSignal("L2CL", "GPS", "L2", 1..32),   // pilote L2 (sans donnees, meilleur en signal faible)
        GnssSignal("L5I", "GPS", "L5", 1..32),
        GnssSignal("L5Q", "GPS", "L5", 1..32),
        GnssSignal("E1B", "Galileo", "E1", 1..36),
        GnssSignal("E1C", "Galileo", "E1", 1..36),
        GnssSignal("E5AI", "Galileo", "E5a", 1..36),
        GnssSignal("E5AQ", "Galileo", "E5a", 1..36),   // E5a pilot
        GnssSignal("E5BI", "Galileo", "E5b", 1..36),
        GnssSignal("E5BQ", "Galileo", "E5b", 1..36),   // E5b pilot
        GnssSignal("E6B", "Galileo", "E6", 1..36),
        GnssSignal("E6C", "Galileo", "E6", 1..36),     // E6 pilot
        GnssSignal("B1I", "BeiDou", "B1", 1..63),
        GnssSignal("B1CD", "BeiDou", "B1C", 19..63),
        GnssSignal("B1CP", "BeiDou", "B1C", 19..63),   // B1C pilot (75 % of the B1C power)
        GnssSignal("B2I", "BeiDou", "B2", 1..63),      // BeiDou-2 (C01-C18); the ENSMM base sends it (C7I)
        GnssSignal("B2BI", "BeiDou", "B2b", 19..63),   // BeiDou-3, same carrier as B2I/E5b
        GnssSignal("B2AD", "BeiDou", "B2a", 19..63),
        GnssSignal("B2AP", "BeiDou", "B2a", 19..63),   // B2a pilot
        GnssSignal("B3I", "BeiDou", "B3", 1..63),
        GnssSignal("G1CA", "GLONASS", "G1", -7..6),  // frequency channel numbers
        GnssSignal("G2CA", "GLONASS", "G2", -7..6),
        GnssSignal("L6D", "QZSS", "L6", 193..202),
        GnssSignal("I5S", "NavIC", "L5", 1..14),
    )

    fun byId(id: String): GnssSignal? = all.firstOrNull { it.id == id }

    /** Primary code period (s) of each signal, as sdr_code_cyc() in Pocket SDR. */
    val codeCycSec: Map<String, Double> = mapOf(
        "L1CP" to 10e-3, "L1CD" to 10e-3, "B1CD" to 10e-3, "B1CP" to 10e-3,
        "E1B" to 4e-3, "E1C" to 4e-3, "L6D" to 4e-3,
        "L2CM" to 20e-3, "L2CL" to 1.5,
    ).withDefault { 1e-3 }

    /**
     * Native memory (bytes) taken by the channels of [selected] at [fs] samples/s: per PRN
     * Pocket SDR allocates N = fs * T samples for the acquisition code FFT (16 N bytes), the
     * resampled tracking code banks (10 N) and the channel buffer (2 N), plus ~2 N transient.
     * L2CL (T = 1.5 s) at 24 MS/s is ~1 GB per PRN: 32 PRNs freeze and kill the phone.
     */
    fun channelMemoryBytes(selected: Collection<String>, fs: Double): Double =
        selected.sumOf { id ->
            val n = byId(id)?.prns?.count() ?: 0
            n * 30.0 * fs * codeCycSec.getValue(id)
        }

    /** Sampling rate (Hz) from the conf file name ("…_24MHz.conf"), 24 MHz if absent. */
    fun confFs(name: String): Double =
        Regex("""(\d+(?:\.\d+)?)MHz""").find(name)?.groupValues?.get(1)?.toDoubleOrNull()?.times(1e6) ?: 24e6

    /** Carrier frequency (Hz) of each signal, to match signals with RF channels. */
    val freqHz: Map<String, Double> = mapOf(
        "L1CA" to 1575.42e6, "L1CP" to 1575.42e6, "L1CD" to 1575.42e6, "E1B" to 1575.42e6, "E1C" to 1575.42e6,
        "B1CD" to 1575.42e6, "B1CP" to 1575.42e6,
        "L2CM" to 1227.60e6, "L2CL" to 1227.60e6, "L5I" to 1176.45e6, "L5Q" to 1176.45e6, "E5AI" to 1176.45e6,
        "E5AQ" to 1176.45e6, "B2AD" to 1176.45e6, "B2AP" to 1176.45e6, "I5S" to 1176.45e6,
        "E5BI" to 1207.14e6, "E5BQ" to 1207.14e6, "B2I" to 1207.14e6, "B2BI" to 1207.14e6,
        "E6B" to 1278.75e6, "E6C" to 1278.75e6, "L6D" to 1278.75e6, "B1I" to 1561.098e6,
        "B3I" to 1268.52e6, "G1CA" to 1602.0e6, "G2CA" to 1246.0e6,
    )

    /**
     * IF filter code (FBW) of each [CHn] section of a conf file, -1 when absent. Used by the core to
     * correct the group delay of each filter in the pseudoranges (sdr_pvt.c if_filter_delay).
     */
    fun confFbw(text: String): List<Int> {
        val out = ArrayList<Int>()
        var cur = -2
        for (line in text.lineSequence()) {
            val l = line.substringBefore('#').trim()
            if (l.startsWith("[CH")) { if (cur != -2) out += cur; cur = -1; continue }
            val kv = l.split('=')
            if (cur != -2 && kv.size == 2 && kv[0].trim() == "FBW") cur = kv[1].trim().toIntOrNull() ?: -1
        }
        if (cur != -2) out += cur
        return out
    }

    /** LO frequency (Hz) of each [CHn] section of a MAX2771 conf file (24 MHz TCXO). */
    fun confLo(text: String): List<Double> {
        val los = ArrayList<Double>()
        var f = HashMap<String, Double>()
        fun flush() {
            val ndiv = f["NDIV"] ?: return; val rdiv = f["RDIV"] ?: return
            val frac = if ((f["INT_PLL"] ?: 0.0) == 1.0) 0.0 else (f["FDIV"] ?: 0.0) / 1048576.0
            los += 24e6 / rdiv * (ndiv + frac)
        }
        for (line in text.lineSequence()) {
            val l = line.substringBefore('#').trim()
            if (l.startsWith("[CH")) { if (f.isNotEmpty()) flush(); f = HashMap(); continue }
            val kv = l.split('=')
            if (kv.size == 2) kv[1].trim().toDoubleOrNull()?.let { f[kv[0].trim()] = it }
        }
        if (f.isNotEmpty()) flush()
        return los
    }

    /**
     * -RFCH options sending every selected signal to the ONE RF channel whose LO is closest
     * (Pocket SDR's own rule for 2-channel boards sends all L-band-high signals to CH1, wrong for
     * e.g. E5b/L2). One channel only: tracking on both channels of an L1/L1 conf doubles the
     * tracking threads (136 at 24 MS/s for L1CA + E1B) and freezes the phone. To track on both
     * channels on purpose, put "-RFCH <sig>:1,2" in the extra options.
     */
    /** A signal is on an RF channel when within this distance of its LO (±12 MHz window at 24 MS/s). */
    const val RFCH_TOL_HZ = 11.5e6

    fun rfchOptions(selected: Collection<String>, los: List<Double>, tolHz: Double = RFCH_TOL_HZ): String =
        selected.mapNotNull { id ->
            val f = freqHz[id] ?: return@mapNotNull null
            val ch = los.indices.filter { kotlin.math.abs(los[it] - f) < tolHz }
                .minByOrNull { kotlin.math.abs(los[it] - f) } ?: return@mapNotNull null
            "-RFCH $id:${ch + 1}"
        }.joinToString(" ")

    /** Expand selected signal IDs into the (sig, prn) arrays sdr_rcv_new() expects. */
    fun expand(selected: Collection<String>): Pair<Array<String>, IntArray> {
        val sigs = ArrayList<String>()
        val prns = ArrayList<Int>()
        for (id in selected) {
            val s = byId(id) ?: continue
            for (prn in s.prns) {
                sigs += s.id
                prns += prn
            }
        }
        return sigs.toTypedArray() to prns.toIntArray()
    }
}
