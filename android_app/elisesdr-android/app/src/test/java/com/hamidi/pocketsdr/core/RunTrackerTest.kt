// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.Random
import kotlin.math.cos

/** Run distance from simulated noisy 1 Hz fixes (noise of our single-point fixes: ~3.6 m rms 2D). */
class RunTrackerTest {
    private val lat0 = 45.0
    private val lon0 = 5.0
    private val k = Math.toRadians(1.0) * 6378137.0
    private val rnd = Random(1)
    private val sigma = 3.6 / Math.sqrt(2.0)          // per axis

    /** Feeds a fix at north / east offsets (m) plus noise. */
    private fun RunTracker.fix(t: Double, n: Double, e: Double) =
        feed(t, lat0 + (n + sigma * rnd.nextGaussian()) / k,
                lon0 + (e + sigma * rnd.nextGaussian()) / (k * cos(Math.toRadians(lat0))))

    @Test fun standingStillCountsAlmostNothing() {
        val r = RunTracker()
        for (t in 0 until 600) r.fix(t.toDouble(), 0.0, 0.0)
        assertTrue("phantom distance ${r.distanceM} m in 10 min", r.distanceM < 20)
    }

    @Test fun straightRunDistanceAndSplit() {
        val r = RunTracker()
        for (t in 0..600) r.fix(t.toDouble(), 0.0, 3.0 * t)       // 3 m/s = 5:33 /km, 1800 m
        assertEquals(1800.0, r.distanceM, 1800 * 0.03)
        assertEquals(1, r.splits.size)
        assertEquals(333.0, r.splits[0], 10.0)
        assertEquals(3.0, r.speed(), 0.4)
    }

    @Test fun loopRunWithTurns() {
        val r = RunTracker()
        // 100 m x 50 m rectangle, 3 laps at 3 m/s = 900 m
        val per = 300.0
        for (t in 0..300) {
            val s = (3.0 * t) % per
            val (n, e) = when {
                s < 100 -> 0.0 to s
                s < 150 -> (s - 100) to 100.0
                s < 250 -> 50.0 to (250 - s)
                else -> (300 - s) to 0.0
            }
            r.fix(t.toDouble(), n, e)
        }
        // tight corners every 50-100 m: smoothing cuts them, up to ~7 % short
        assertEquals(900.0, r.distanceM, 900 * 0.08)
    }

    @Test fun outlierIsRejected() {
        val r = RunTracker()
        for (t in 0 until 60) r.fix(t.toDouble(), 0.0, 3.0 * t)
        val before = r.distanceM
        assertTrue(!r.feed(60.0, lat0 + 500 / k, lon0))           // 500 m jump in 1 s
        r.fix(61.0, 0.0, 183.0)
        assertTrue(r.distanceM - before < 15)
        assertEquals(1, r.rejected)
    }

    @Test fun pauseGapIsNotCounted() {
        val r = RunTracker()
        for (t in 0..100) r.fix(t.toDouble(), 0.0, 3.0 * t)        // 300 m
        r.resume()                                                // walked 200 m away while paused
        for (t in 200..300) r.fix(t.toDouble(), 200.0, 300.0 + 3.0 * (t - 200))   // 300 m more
        // each start / resume loses ~15 m while the smoothing window fills
        assertEquals(600.0, r.distanceM, 45.0)
    }

    // ---- Doppler velocity (as sports watches) -------------------------------------------

    /** Doppler velocity (east, north) of a receiver moving east at [v] m/s, noise [sv] m/s per axis. */
    private fun vel(v: Double, sv: Double) = (v + sv * rnd.nextGaussian()) to sv * rnd.nextGaussian()

    private fun RunTracker.fixV(t: Double, n: Double, e: Double, v: Pair<Double, Double>) =
        feed(t, lat0 + n / k, lon0 + e / (k * cos(Math.toRadians(lat0))), v.first, v.second)

    @Test fun standingAtWindowWithDopplerCountsAlmostNothing() {
        // 2026-10-12 at the window: Doppler speed 1-3 m/s of noise (1.2 m/s per axis), fixes
        // drifting slowly by ~10 m. Raw Doppler sum would give ~1.6 m per second.
        val r = RunTracker()
        var n = 0.0; var e = 0.0
        for (t in 0 until 600) {
            n = 0.98 * n + 2.0 * rnd.nextGaussian(); e = 0.98 * e + 2.0 * rnd.nextGaussian()
            r.fixV(t.toDouble(), n + 2 * rnd.nextGaussian(), e + 2 * rnd.nextGaussian(), vel(0.0, 1.2))
        }
        assertTrue(r.usesDoppler)
        assertTrue("phantom distance ${r.distanceM} m in 10 min", r.distanceM < 30)
    }

    @Test fun runOutdoorWithDopplerAndStop() {
        val r = RunTracker()
        for (t in 0..300) r.fixV(t.toDouble(), 3 * rnd.nextGaussian(), 3.0 * t + 3 * rnd.nextGaussian(), vel(3.0, 0.15))
        for (t in 301..420) r.fixV(t.toDouble(), 3 * rnd.nextGaussian(), 900.0 + 3 * rnd.nextGaussian(), vel(0.0, 0.15))
        assertEquals(900.0, r.distanceM, 900 * 0.03)
        assertEquals(0.0, r.speed(), 0.01)
    }

    @Test fun runAtWindowNoiseStillCounted() {
        val r = RunTracker()
        for (t in 0..300) r.fixV(t.toDouble(), 5 * rnd.nextGaussian(), 3.0 * t + 5 * rnd.nextGaussian(), vel(3.0, 1.2))
        assertEquals(900.0, r.distanceM, 900 * 0.10)
    }

    @Test fun parsesGnssTime() {
        assertEquals(1.5, RunTracker.parseTime("2026/10/11 16:21:28.500")!! -
                          RunTracker.parseTime("2026/10/11 16:21:27.000")!!, 1e-6)
    }
}
