// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Random
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.sin

/** DQPSK burst built like a real Iridium downlink frame -> the demodulator finds the unique word. */
class IridiumDemodTest {
    private val access = "001100000011000011110011"           // iridium-toolkit iridium_access

    /**
     * bits -> Gray differential symbols (gr-iridium: 00->0 01->1 11->2 10->3) -> IQ at [fs]
     * (rectangular symbols, any number of samples per symbol), optionally mirrored.
     */
    private fun burst(bits: String, fs: Double, mirror: Boolean, rnd: Random): FloatArray {
        val sym = List(16) { 0 } + bits.chunked(2).map { when (it) { "00" -> 0; "01" -> 1; "11" -> 2; else -> 3 } }
        val sps = fs / IridiumDemod.SYM_RATE
        val n = ((sym.size + 40) * sps).toInt()
        val iq = FloatArray(2 * n)
        var ph = 0.7; var last = -1
        for (k in 0 until n) {
            val s = (k / sps).toInt() - 20
            val on = s >= 0 && s < sym.size
            if (on && s != last) { ph += sym[s] * PI / 2; last = s }
            val q = if (mirror) -1 else 1
            iq[2 * k] = ((if (on) cos(ph) else 0.0) + 0.05 * rnd.nextGaussian()).toFloat()
            iq[2 * k + 1] = ((if (on) q * sin(ph) else 0.0) + 0.05 * rnd.nextGaussian()).toFloat()
        }
        return iq
    }

    @Test fun findsDownlinkUniqueWordBothMirrors() {
        val rnd = Random(3)
        val payload = (1..400).joinToString("") { if (rnd.nextBoolean()) "1" else "0" }
        for (mirror in listOf(false, true)) {
            val r = IridiumDemod.demod(burst(access + payload, 250_000.0, mirror, rnd), 250_000.0)
            assertTrue("demod ok", r.ok)
            assertEquals("mirror=$mirror", "downlink", r.direction)
        }
    }

    /** Whole chain on a ring alert, at a non-integer number of samples per symbol (6.04). */
    @Test fun decodesRingAlertAtFractionalSamplesPerSymbol() {
        val rnd = Random(5)
        val fs = 151_000.0
        for (mirror in listOf(false, true)) {
            val r = IridiumDemod.demod(burst(access + IridiumVectors.IRA, fs, mirror, rnd), fs)
            assertEquals("mirror=$mirror", IridiumMsgType.IRA, r.msgType)
            assertEquals(42, r.satId); assertEquals(17, r.beamId)
            assertEquals(0, r.bchErrors)
        }
    }
}
