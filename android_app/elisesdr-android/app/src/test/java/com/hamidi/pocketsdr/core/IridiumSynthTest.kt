// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.DataInputStream
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Whole chain on synthetic IF made of real frames: bursts extracted by the native detector
 * (host build of iridium_bursts.c) -> demodulator -> parser, against the toolkit's decoding of
 * the same frames. IRIDIUM_SYNTH = prefix of <prefix>.bursts / .truth, IRIDIUM_CANON = toolkit
 * canonical lines of the source frames.
 */
class IridiumSynthTest {
    @Test fun chain() {
        val pre = System.getenv("IRIDIUM_SYNTH"); val canonPath = System.getenv("IRIDIUM_CANON")
        assumeTrue(pre != null && canonPath != null)
        val lo = 1622.25e6
        val truth = File("$pre.truth").readLines().map { it.split(" ") }
        val want = truth.map { it[0].toInt() }.toSet()
        val canon = HashMap<Int, String>()
        File(canonPath!!).forEachLine { l -> val i = l.substringBefore(' ').toInt(); if (i in want) canon[i] = l.substringAfter(' ') }

        data class Got(val t: Double, val f: Double, val c: String, val ok: Boolean)
        val got = ArrayList<Got>()
        val bytes = File("$pre.bursts").readBytes()
        val bb = ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        while (bb.remaining() >= 48) {
            val s0 = bb.double; val fso = bb.double; val f = bb.double; bb.double; bb.double; val n = bb.double.toInt()
            val iq = FloatArray(2 * n) { bb.float }
            for (d in IridiumDemod.demodAll(iq, fso, lo + f)) {
                val t = s0 / 12e6 + (if (d.uwSample.isNaN()) 0.0 else d.uwSample / fso)
                got.add(Got(t, d.freqHz, d.frame?.let { canonOf(it) } ?: "ERR", d.ok && !d.uwSample.isNaN()))
            }
        }
        var found = 0; var same = 0
        val dtErr = ArrayList<Double>(); val dfErr = ArrayList<Double>()
        for (r in truth) {
            val i = r[0].toInt(); val tt = r[1].toDouble(); val ft = r[2].toDouble()
            val g = got.filter { it.ok && kotlin.math.abs(it.t - tt) < 1e-3 && kotlin.math.abs(it.f - ft) < 10e3 }
                .minByOrNull { kotlin.math.abs(it.t - tt) }
            if (g == null) {
                val near = got.minByOrNull { kotlin.math.abs(it.t - tt) + kotlin.math.abs(it.f - ft) / 1e7 }
                println("MISS ${r[4]} snr=${r[3]} t=$tt nearest: dt=%.1f ms df=%.1f kHz ok=%s %s".format(
                    ((near?.t ?: 0.0) - tt) * 1e3, ((near?.f ?: 0.0) - ft) / 1e3, near?.ok, near?.c?.take(12)))
                continue
            }
            found++; dtErr.add((g.t - tt) * 1e6); dfErr.add(g.f - ft)
            if (g.c == canon[i]) same++ else println("DIFF ${r[4]} snr=${r[3]}: ${g.c.take(40)} / ${canon[i]?.take(40)}")
        }
        fun stat(v: List<Double>) = if (v.isEmpty()) "-" else "mean %.2f sd %.2f max %.2f".format(
            v.average(), kotlin.math.sqrt(v.map { (it - v.average()) * (it - v.average()) }.average()), v.maxOf { kotlin.math.abs(it) })
        println("bursts out ${got.size}, truth ${truth.size}, found $found, identical to toolkit $same")
        println("time error us: ${stat(dtErr)}   freq error Hz: ${stat(dfErr)}")
    }
}
