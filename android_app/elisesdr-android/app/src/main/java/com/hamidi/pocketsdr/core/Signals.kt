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
        GnssSignal("L2CM", "GPS", "L2", 1..32),
        GnssSignal("L5I", "GPS", "L5", 1..32),
        GnssSignal("L5Q", "GPS", "L5", 1..32),
        GnssSignal("E1B", "Galileo", "E1", 1..36),
        GnssSignal("E1C", "Galileo", "E1", 1..36),
        GnssSignal("E5AI", "Galileo", "E5a", 1..36),
        GnssSignal("E5BI", "Galileo", "E5b", 1..36),
        GnssSignal("E6B", "Galileo", "E6", 1..36),
        GnssSignal("B1I", "BeiDou", "B1", 1..63),
        GnssSignal("B1CD", "BeiDou", "B1C", 19..63),
        GnssSignal("B2AD", "BeiDou", "B2a", 19..63),
        GnssSignal("B3I", "BeiDou", "B3", 1..63),
        GnssSignal("G1CA", "GLONASS", "G1", -7..6),  // frequency channel numbers
        GnssSignal("G2CA", "GLONASS", "G2", -7..6),
        GnssSignal("L6D", "QZSS", "L6", 193..202),
        GnssSignal("I5S", "NavIC", "L5", 1..14),
    )

    fun byId(id: String): GnssSignal? = all.firstOrNull { it.id == id }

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
