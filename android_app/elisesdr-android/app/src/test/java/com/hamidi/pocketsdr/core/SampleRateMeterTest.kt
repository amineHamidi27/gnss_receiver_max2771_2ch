// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class SampleRateMeterTest {
    private val fs = 24e6

    @Test fun exactRateGivesZero() {
        val m = SampleRateMeter()
        for (k in 0..120) m.add(1000.0 + k, k * fs, fs)
        assertEquals(0.0, m.ppm()!!, 1e-6)
    }

    @Test fun lostSamplesGiveNegativePpm() {
        val m = SampleRateMeter()
        // 0.1218 % of the samples never reach the counter
        for (k in 1..180) m.add(k.toDouble(), k * fs * (1 - 1218e-6), fs)
        assertEquals(-1218.0, m.ppm()!!, 0.01)
    }

    @Test fun pollJitterAveragesOut() {
        val m = SampleRateMeter()
        val r = java.util.Random(1)
        for (k in 1..300) { val t = k + 0.02 * r.nextDouble(); m.add(t + 0.005 * r.nextDouble(), t * fs, fs) }
        assertEquals(0.0, m.ppm()!!, 20.0)
    }

    @Test fun restartClearsAndShortSpanIsNull() {
        val m = SampleRateMeter()
        for (k in 1..100) m.add(k.toDouble(), k * fs * 0.99, fs)
        m.add(101.0, 1e6, fs)                    // receiver restarted
        assertNull(m.ppm())
    }
}
