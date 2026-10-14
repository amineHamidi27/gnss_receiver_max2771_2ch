// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr

import com.hamidi.pocketsdr.core.NativeSdr
import java.io.File
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.log10
import kotlin.math.sin
import kotlin.test.Test
import kotlin.test.assertTrue

/**
 * Real-time check of the Inmarsat downconverter with the board on USB (skipped otherwise):
 * INMARSAT_LIVE=1 ./gradlew test --tests '*InmarsatLive*'
 * Starts the receiver with pocket_board_INMARSAT_1553MHz.conf, follows 1554.8953 MHz on CH2 for
 * 15 s and checks the stream (rate, no gap) and the carrier level above the noise.
 */
class InmarsatLiveTest {
    @Test fun followsCarrierInRealTime() {
        if (System.getenv("INMARSAT_LIVE") != "1") return
        val conf = File(System.getProperty("elisesdr.assets"), "conf/pocket_board_INMARSAT_1553MHz.conf").path
        NativeSdr.nativeInit("")
        assertTrue(NativeSdr.nativeStartDevice(-1, arrayOf("L1CA"), intArrayOf(1), conf,
                                               intArrayOf(), arrayOf(), ""), "receiver start")
        try {
            Thread.sleep(1500)
            println("INMARSAT live: state %d rfinfo %s".format(NativeSdr.nativeGetState(), NativeSdr.nativeGetRfInfo().joinToString(limit = 8)))
            assertTrue(NativeSdr.nativeDdcStart(2, 1554.8953e6 - 1553.0e6), "ddc start")
            val re = ArrayList<Double>(800_000); val im = ArrayList<Double>(800_000)
            val t0 = System.currentTimeMillis()
            while (System.currentTimeMillis() - t0 < 15_000) {
                val iq = NativeSdr.nativeDdcRead()
                for (k in 0 until iq.size / 2) { re += iq[2 * k].toDouble(); im += iq[2 * k + 1].toDouble() }
                Thread.sleep(100)
            }
            val rate = NativeSdr.nativeDdcRate(); val gaps = NativeSdr.nativeDdcGaps()
            NativeSdr.nativeDdcStop()
            // averaged spectrum, 2048 points
            val n = 2048
            val psd = psd(re, im, n)
            val df = rate / n
            fun bin(hz: Double) = (n / 2 + hz / df).toInt()
            val noise = ((bin(3000.0)..bin(6000.0)) + (bin(-6000.0)..bin(-3000.0))).map { psd[it] }.sorted().let { it[it.size / 2] }
            val band = (bin(-900.0)..bin(900.0)).map { psd[it] }.average()
            val level = 10 * log10(band / noise)
            println("INMARSAT live: %d samples in 15 s, rate %.1f S/s (%.0f s of signal), gaps %d, carrier level %+.1f dB"
                .format(re.size, rate, re.size / rate, gaps, level))
            assertTrue(re.size / rate > 13.5, "stream keeps up")
            assertTrue(gaps == 0, "no gap")
            assertTrue(level > 3.0, "carrier visible")
        } finally {
            NativeSdr.nativeStop()
        }
    }

    private fun psd(re: List<Double>, im: List<Double>, n: Int): DoubleArray {
        val acc = DoubleArray(n); val m = re.size / n
        val c = DoubleArray(n) { 0.5 - 0.5 * cos(2 * PI * it / (n - 1)) }
        val tw = Array(n) { k -> doubleArrayOf(cos(-2 * PI * k / n), sin(-2 * PI * k / n)) }
        for (f in 0 until m) {
            val xr = DoubleArray(n) { re[f * n + it] * c[it] }; val xi = DoubleArray(n) { im[f * n + it] * c[it] }
            fft(xr, xi)
            for (k in 0 until n) acc[(k + n / 2) % n] += xr[k] * xr[k] + xi[k] * xi[k]
        }
        return acc
    }

    private fun fft(re: DoubleArray, im: DoubleArray) {
        val n = re.size; var j = 0
        for (i in 1 until n) {
            var bit = n shr 1
            while (j and bit != 0) { j = j xor bit; bit = bit shr 1 }
            j = j xor bit
            if (i < j) { var t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t }
        }
        var len = 2
        while (len <= n) {
            for (i in 0 until n step len) for (k in 0 until len / 2) {
                val a = -2 * PI * k / len; val wr = cos(a); val wi = sin(a)
                val p = i + k; val q = p + len / 2
                val xr = re[q] * wr - im[q] * wi; val xi = re[q] * wi + im[q] * wr
                re[q] = re[p] - xr; im[q] = im[p] - xi; re[p] += xr; im[p] += xi
            }
            len = len shl 1
        }
    }
}
