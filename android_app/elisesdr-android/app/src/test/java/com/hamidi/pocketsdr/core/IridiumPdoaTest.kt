// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Random
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.sin

/** Two antennas: phase of a burst between the channels, and the QDG / two-step consistency check. */
class IridiumPdoaTest {
    private val fs = 150e3

    /** Same QPSK burst on both channels, channel 2 delayed in phase by [dphi], independent noise ([snrDb]). */
    private fun pair(dphi: Double, snrDb: Double, rnd: Random): Triple<FloatArray, FloatArray, Double> {
        val nPre = 225; val nTone = 384; val nData = 2400; val n = nPre + nTone + nData + nPre
        val sig = Math.pow(10.0, -snrDb / 20) * 0.7071
        val a = FloatArray(2 * n); val b = FloatArray(2 * n)
        var sym = 0.0
        for (k in 0 until n) {
            val on = k in nPre until nPre + nTone + nData
            if (k >= nPre + nTone && (k - nPre - nTone) % 6 == 0) sym = PI / 4 + PI / 2 * rnd.nextInt(4)
            val th = 2 * PI * 1234.0 * k / fs + (if (k >= nPre + nTone) sym else 0.0)
            val amp = if (on) 1.0 else 0.0
            a[2 * k] = (amp * cos(th) + rnd.nextGaussian() * sig).toFloat()
            a[2 * k + 1] = (amp * sin(th) + rnd.nextGaussian() * sig).toFloat()
            b[2 * k] = (amp * cos(th - dphi) + rnd.nextGaussian() * sig).toFloat()
            b[2 * k + 1] = (amp * sin(th - dphi) + rnd.nextGaussian() * sig).toFloat()
        }
        return Triple(a, b, (nPre + nTone).toDouble())             // unique word right after the preamble
    }

    @Test fun phaseOfABurstPair() {
        val rnd = Random(5)
        for (d in doubleArrayOf(0.3, -2.0, 3.0)) {
            val (a, b, uw) = pair(d, 10.0, rnd)
            val (a0, a1) = IridiumPdoa.window(uw, fs)
            val p = IridiumPdoa.phase(a, b, a0, a1)
            assertNotNull(p)
            val err = atan2(sin(p!!.dphi - d), cos(p.dphi - d))
            assertTrue("dphi ${p.dphi} for $d", abs(err) < Math.toRadians(3.0))   // modulation cancels
            assertTrue("coherence ${p.coh}", p.coh > 0.8)
        }
    }

    @Test fun noiseOnlyHasLowCoherence() {
        val rnd = Random(6)
        val a = FloatArray(4000) { rnd.nextGaussian().toFloat() }
        val b = FloatArray(4000) { rnd.nextGaussian().toFloat() }
        assertTrue(IridiumPdoa.phase(a, b, 0, 2000)!!.coh < 0.1)
        assertNull("empty window", IridiumPdoa.phase(a, b, 100, 105))
        assertNull("no power", IridiumPdoa.phase(FloatArray(400), b, 0, 200))
    }

    /** Peak of a fine map (41 x 41, +-15 km): a smooth bump 2.3 km north, 1.1 km west of the centre. */
    @Test fun mapPeakIsRefinedBetweenGridPoints() {
        val n = 41; val half = 15e3; val step = 2 * half / (n - 1)
        val pn = 2300.0; val pe = -1100.0
        val v = FloatArray(n * n) { g ->
            val dn = -half + (g / n) * step - pn; val de = -half + (g % n) * step - pe
            (-(dn * dn) / (2 * 4e3 * 4e3) - (de * de) / (2 * 9e3 * 9e3)).toFloat()      // elongated east-west
        }
        val p = QdgSolver.mapPeak(v, n, half, 47.0, 6.0)!!
        val e = QdgSolver.horizErr(p[0], p[1], 47.0 + Math.toDegrees(pn / 6371e3),
            6.0 + Math.toDegrees(pe / (6371e3 * cos(Math.toRadians(47.0)))))
        assertTrue("peak error $e m (grid step $step m)", e < 30.0)
        assertNull(QdgSolver.mapPeak(FloatArray(9) { Float.NaN }, 3, 1e3, 47.0, 6.0))
        assertNull("flat map", QdgSolver.mapPeak(FloatArray(n * n) { 1f }, n, half, 47.0, 6.0))
        // monotonic map (true peak north of the window): peak on the border, no fix
        assertNull("border peak", QdgSolver.mapPeak(FloatArray(n * n) { g -> (g / n).toFloat() }, n, half, 47.0, 6.0))
    }

    /** Error log: km north / east / horizontal against the GNSS fix, and never a coordinate. */
    @Test fun errLineHasErrorsOnly() {
        val g = PvtSolution("t", 47.123456, 6.654321, 300.0, 8, 9, 5)
        val dLat = Math.toDegrees(1.0 / 6371.0)                                  // 1 km north
        val dLon = Math.toDegrees(-2.0 / (6371.0 * cos(Math.toRadians(g.latDeg))))  // 2 km west
        val q = QdgFix(g.latDeg + dLat, g.lonDeg, 12.0, 0.8, 1.0, rejectedKm = 600.0, refined = true)
        val s = QdgFix(g.latDeg, g.lonDeg + dLon, 15.0, 0.95, 2.0)
        val l = IridiumQdg.errLine(1000L, 600.0, 900, 900, 120, true, g, q, s)
        fun field(k: String) = Regex("\"$k\":([^,}]+)").find(l)!!.groupValues[1]
        assertEquals(1.0, field("qdg_dn_km").toDouble(), 1e-3)
        assertEquals(0.0, field("qdg_de_km").toDouble(), 1e-3)
        assertEquals(-2.0, field("s2_de_km").toDouble(), 1e-3)
        assertEquals("600.0", field("qdg_rejected_km")); assertEquals("true", field("qdg_refined"))
        assertFalse("no latitude", l.contains("47.1")); assertFalse("no longitude", l.contains("6.65"))
        val none = IridiumQdg.errLine(1000L, 60.0, 50, 50, 0, false, null, null, null)
        assertEquals("null", Regex("\"qdg_err_km\":([^,}]+)").find(none)!!.groupValues[1])
        assertTrue(none.endsWith("}\n"))
    }

    @Test fun qdgOnASecondaryPeakIsRejected() {
        val twoStep = QdgSolver.Result(46.0, 3.0, 20.0, 0.0, 0.97)
        assertTrue("same fix", QdgSolver.consistent(QdgSolver.Result(46.001, 3.002, 22.0, 0.0, 0.5), twoStep))
        // 2026-12-07 PDOA capture: QDG 1348 km away with b -318 Hz
        assertFalse("far peak", QdgSolver.consistent(QdgSolver.Result(46.0, -14.5, -318.0, 0.0, 0.5), twoStep))
        assertFalse("same place, other b", QdgSolver.consistent(QdgSolver.Result(46.0, 3.0, 120.0, 0.0, 0.5), twoStep))
        assertEquals(true, QdgSolver.consistent(QdgSolver.Result(46.3, 3.0, 20.0, 0.0, 0.5), twoStep))   // 33 km
    }
}
