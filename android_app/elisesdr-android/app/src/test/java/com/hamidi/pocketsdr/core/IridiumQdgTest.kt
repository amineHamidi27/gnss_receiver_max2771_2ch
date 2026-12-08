// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File
import java.util.Random
import kotlin.math.PI
import kotlin.math.cos
import kotlin.math.pow
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

/** Real-time QDG (IridiumQdg): burst compression and position search on synthetic bursts. */
class IridiumQdgTest {
    private val fs = 150e3

    /** Burst as the native detector extracts it: 1.5 ms of noise, 2.56 ms of carrier at [f0], 15 ms of QPSK. */
    private fun burst(f0: Double, snrDb: Double, rnd: Random): FloatArray {
        val nPre = (1.5e-3 * fs).toInt(); val nTone = (2.56e-3 * fs).toInt(); val nData = (15e-3 * fs).toInt()
        val n = nPre + nTone + nData + nPre
        val a = sqrt(Math.pow(10.0, snrDb / 10))         // noise variance 1 per sample
        val iq = FloatArray(2 * n)
        var sym = 0.0
        for (i in 0 until n) {
            var re = rnd.nextGaussian() / sqrt(2.0); var im = rnd.nextGaussian() / sqrt(2.0)
            val ph = 2 * PI * f0 * i / fs
            if (i in nPre until nPre + nTone) { re += a * cos(ph); im += a * sin(ph) }
            else if (i in nPre + nTone until nPre + nTone + nData) {
                if ((i - nPre - nTone) % 6 == 0) sym = rnd.nextInt(4) * PI / 2 + PI / 4   // 25 ksym/s
                re += a * cos(ph + sym); im += a * sin(ph + sym)
            }
            iq[2 * i] = re.toFloat(); iq[2 * i + 1] = im.toFloat()
        }
        return iq
    }

    @Test fun compressFindsThePreambleTone() {
        val rnd = Random(3)
        val fRf = QdgCompress.F_RA - 21_000.0                    // burst centre, Doppler -21 kHz
        val f0 = 1234.5                                          // carrier offset from the centre
        val t0 = 1_796_521_670.0
        val b = QdgCompress.compress(burst(f0, 10.0, rnd), fs, fRf, t0)
        assertNotNull(b)
        assertEquals(fRf - QdgCompress.F_RA + f0, b!!.foa, 8.0)
        assertEquals(t0 + 1.5e-3 + 1.28e-3, b.t, 1.0e-3)        // centre of the preamble frame
        assertTrue("peak ${b.peakDb} dB", b.peakDb > 25.0)
        assertTrue(b.k.size in 1..QdgCompress.MAX_KEPT)
    }

    @Test fun noiseOnlyIsRejected() {
        val rnd = Random(4)
        val iq = FloatArray(2 * 3000) { (rnd.nextGaussian() / sqrt(2.0)).toFloat() }
        val hits = (0 until 20).count {
            for (i in iq.indices) iq[i] = (rnd.nextGaussian() / sqrt(2.0)).toFloat()
            QdgCompress.compress(iq, fs, QdgCompress.F_RA, 0.0) != null
        }
        assertTrue("$hits / 20 noise bursts accepted", hits <= 2)
    }

    @Test fun plateauCentreStaysOnTheConnectedPlateau() {
        val ng = 5; val nB = 3
        val c = DoubleArray(ng * ng * nB) { 0.0 }
        fun set(gi: Int, gj: Int, j: Int) { c[(gi * ng + gj) * nB + j] = 10.0 }
        set(0, 0, 1); set(0, 1, 1)                 // plateau 1, met first
        set(4, 4, 1)                               // plateau 2, disjoint: must not pull the centre
        val r = QdgSolver.plateauCentre(c, ng, nB)!!
        assertEquals(0.0, r[0], 1e-12); assertEquals(0.5, r[1], 1e-12); assertEquals(1.0, r[2], 1e-12)
    }

    @Test fun flatCostIsNoFix() {
        assertEquals(null, QdgSolver.plateauCentre(DoubleArray(5 * 5 * 3) { -7.0 }, 5, 3))
    }

    private fun tleFile(): File? = listOf(
        "../../experiments/261205_geoloc_qdg/tle/iridium-NEXT_261206.tle",
        "../../../experiments/261205_geoloc_qdg/tle/iridium-NEXT_261206.tle",
    ).map { File(it) }.firstOrNull { it.exists() }

    /**
     * Bursts every 0.5 s for 600 s from the satellites in view of a known point, receiver offset -154 Hz,
     * 30 dB tone (main lobe kept), FOA noise 10 Hz, one noise bin per burst: both methods find the point.
     */
    @Test fun solverFindsTheReceiver() {
        val f = tleFile()
        assumeTrue("TLE file of the experiment not found", f != null)
        val tles = Tle.parseAll(f!!.readText())
        assertTrue(tles.size > 60)
        val lat = 45.0; val lon = 5.0; val h = 300.0; val bTrue = -154.0
        val x = QdgSolver.llh2ecef(lat, lon, h)
        val t0 = tles[0].epochUnix + 7200.0
        val rnd = Random(7)
        val binHz = fs / 4096
        val obs = ArrayList<QdgSolver.Obs>()
        val c = 299792458.0
        var k = 0
        while (k < 1200) {
            val t = t0 + k * 0.5
            k++
            val vis = tles.mapNotNull { s ->
                val e = s.ecef(t)
                val r = doubleArrayOf(e[0] - x[0], e[1] - x[1], e[2] - x[2])
                val rho = sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2])
                val xn = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2])
                if ((r[0] * x[0] + r[1] * x[1] + r[2] * x[2]) / (rho * xn) > sin(Math.toRadians(5.0)))
                    -QdgCompress.F_RA / c * (r[0] * e[3] + r[1] * e[4] + r[2] * e[5]) / rho else null
            }
            if (vis.isEmpty()) continue
            val fd = vis[rnd.nextInt(vis.size)] + bTrue
            val kp = (fd / binHz).roundToInt()
            val ks = ArrayList<Int>(); val vs = ArrayList<Float>()
            for (d in -10..10) {
                val u = (d - (fd / binHz - kp)) / 10.7
                val sinc = if (u == 0.0) 1.0 else sin(PI * u) / (PI * u)
                val v = 1000.0 * sinc * sinc
                if (v > 6.9) { ks += kp + d; vs += v.toFloat() }
            }
            val kn = kp - 437 + rnd.nextInt(875)
            if (kn !in ks) { ks += kn; vs += 8f }
            val order = ks.indices.sortedBy { ks[it] }
            val b = QdgBurst(t, fd + rnd.nextGaussian() * 10.0, 30.0,
                IntArray(order.size) { ks[order[it]] }, FloatArray(order.size) { vs[order[it]] },
                kp, kp - 437, kp + 437, binHz)
            obs += QdgSolver.Obs(b, QdgSolver.states(tles, t, 46.5, 2.5))
        }
        val t1 = System.nanoTime()
        val q = QdgSolver.solve(obs, h, 46.5, 2.5, qdg = true)!!
        val t2 = System.nanoTime()
        val s = QdgSolver.solve(obs, h, 46.5, 2.5, qdg = false)!!
        val t3 = System.nanoTime()
        val eq = QdgSolver.horizErr(q.lat, q.lon, lat, lon); val es = QdgSolver.horizErr(s.lat, s.lon, lat, lon)
        println("QDG (sum, paper) %.0f m b %+.0f Hz (%.1f s) | two-step %.0f m b %+.0f Hz (%.1f s) | %d bursts".format(
            eq, q.b, (t2 - t1) / 1e9, es, s.b, (t3 - t2) / 1e9, obs.size))
        val qm = QdgSolver.solve(obs, h, 46.5, 2.5, qdg = true, sumOverSats = false)!!
        val em = QdgSolver.horizErr(qm.lat, qm.lon, lat, lon)
        println("QDG association by max: %.0f m b %+.0f Hz".format(em, qm.b))
        // the fine table (no dilation, interpolated) peaks at the truth
        var bestC = Double.NEGATIVE_INFINITY; var bestD = intArrayOf()
        for (dn in -1000..1000 step 250) for (de in -1000..1000 step 250) for (db in -20..20 step 10) {
            val la = lat + Math.toDegrees(dn / 6371e3); val lo = lon + Math.toDegrees(de / (6371e3 * cos(Math.toRadians(lat))))
            val cst = QdgSolver.qdgCost(obs.subList(0, 300), h, la, lo, bTrue + db, 0.0)
            if (cst > bestC) { bestC = cst; bestD = intArrayOf(dn, de, db) }
        }
        assertEquals(listOf(0, 0, 0), bestD.toList())
        assertTrue("QDG (max) error $em m", em < 500.0)
        assertTrue("QDG error $eq m", eq < 500.0)
        assertTrue("two-step error $es m", es < 500.0)
        assertEquals(bTrue, q.b, 15.0)
        assertEquals(bTrue, s.b, 15.0)
        // score maps of the screen: coarse map of the QDG (61 x 61) peaks near the fix, fine map at the truth
        val cm = q.coarse!!
        assertEquals(q.coarseN * q.coarseN, cm.size)
        val ic = cm.indices.maxByOrNull { cm[it] }!!
        val stepC = 2 * q.coarseHalf / (q.coarseN - 1)
        val cdn = -q.coarseHalf + (ic / q.coarseN) * stepC; val cde = -q.coarseHalf + (ic % q.coarseN) * stepC
        val tdn = Math.toRadians(lat - 46.5) * 6371e3; val tde = Math.toRadians(lon - 2.5) * 6371e3 * cos(Math.toRadians(46.5))
        assertTrue("coarse map peak %.0f km from the truth".format(kotlin.math.hypot(cdn - tdn, cde - tde) / 1e3),
            kotlin.math.hypot(cdn - tdn, cde - tde) < 3 * stepC)
        val n = 21; val half = 5e3
        val fm = QdgSolver.scoreMap(obs.subList(0, 300), h, lat, lon, bTrue, half, n)!!
        val iF = fm.indices.maxByOrNull { fm[it] }!!
        assertEquals("fine map peak at the centre", (n / 2) * n + n / 2, iF)
    }

    /** Ring-alert bursts every [dt] s from the satellites in view of ([lat], [lon], [h]), receiver offset [bOf] (t - t0). */
    private fun synth(tles: List<Tle>, lat: Double, lon: Double, h: Double, n: Int, dt: Double,
                      bOf: (Double) -> Double, rnd: Random): List<QdgSolver.Obs> {
        val x = QdgSolver.llh2ecef(lat, lon, h)
        val xn = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2])
        val t0 = tles[0].epochUnix + 7200.0
        val binHz = fs / 4096; val c = 299792458.0
        val obs = ArrayList<QdgSolver.Obs>()
        for (k in 0 until n) {
            val t = t0 + k * dt
            val vis = tles.mapNotNull { s ->
                val e = s.ecef(t)
                val r = doubleArrayOf(e[0] - x[0], e[1] - x[1], e[2] - x[2])
                val rho = sqrt(r[0] * r[0] + r[1] * r[1] + r[2] * r[2])
                if ((r[0] * x[0] + r[1] * x[1] + r[2] * x[2]) / (rho * xn) > sin(Math.toRadians(5.0)))
                    -QdgCompress.F_RA / c * (r[0] * e[3] + r[1] * e[4] + r[2] * e[5]) / rho else null
            }
            if (vis.isEmpty()) continue
            val fd = vis[rnd.nextInt(vis.size)] + bOf(t - t0)
            val kp = (fd / binHz).roundToInt()
            val ks = ArrayList<Int>(); val vs = ArrayList<Float>()
            for (d in -10..10) {
                val u = (d - (fd / binHz - kp)) / 10.7
                val sinc = if (u == 0.0) 1.0 else sin(PI * u) / (PI * u)
                val v = 1000.0 * sinc * sinc
                if (v > 6.9) { ks += kp + d; vs += v.toFloat() }
            }
            val kn = kp - 437 + rnd.nextInt(875)
            if (kn !in ks) { ks += kn; vs += 8f }
            val order = ks.indices.sortedBy { ks[it] }
            val b = QdgBurst(t, fd + rnd.nextGaussian() * 10.0, 30.0,
                IntArray(order.size) { ks[order[it]] }, FloatArray(order.size) { vs[order[it]] },
                kp, kp - 437, kp + 437, binHz)
            obs += QdgSolver.Obs(b, QdgSolver.states(tles, t, 46.5, 2.5))
        }
        return obs
    }

    /**
     * 50 min of bursts with a TCXO drifting by -40 Hz (as on 2026-12-07): the drift profile found at the
     * two-step fix recovers the slope, and both methods stay on the receiver once it is applied.
     */
    @Test fun driftOfTheReceiverOffsetIsCorrected() {
        val f = tleFile()
        assumeTrue("TLE file of the experiment not found", f != null)
        val tles = Tle.parseAll(f!!.readText())
        val lat = 45.0; val lon = 5.0; val h = 300.0
        val dur = 3000.0
        val bOf = { t: Double -> -134.0 - 40.0 * t / dur }
        var obs = synth(tles, lat, lon, h, 1200, dur / 1200, bOf, Random(11))
        fun err(r: QdgSolver.Result) = QdgSolver.horizErr(r.lat, r.lon, lat, lon)
        val q0 = QdgSolver.solve(obs, h, 46.5, 2.5, qdg = true)!!
        val s0 = QdgSolver.solve(obs, h, 46.5, 2.5, qdg = false)!!
        var s = s0; var q = q0
        var d: QdgSolver.Drift? = null
        repeat(2) {                                             // two solves of the app (every 30 s)
            d = QdgSolver.drift(obs, h, s.lat, s.lon, s.b)
            assertNotNull(d)
            obs = obs.map { o -> QdgSolver.Obs(o.burst, o.pv, d!!.at(o.burst.t)) }
            s = QdgSolver.solve(obs, h, 46.5, 2.5, qdg = false)!!
            q = QdgSolver.solve(obs, h, 46.5, 2.5, qdg = true)!!
        }
        val slope = d!!.slope * dur
        println("drift: no correction QDG %.0f m b %+.0f, two-step %.0f m b %+.0f | corrected QDG %.0f m b %+.0f, two-step %.0f m b %+.0f | profile %.1f Hz pp, slope %.1f Hz / 50 min".format(
            err(q0), q0.b, err(s0), s0.b, err(q), q.b, err(s), s.b, d!!.span, slope))
        assertEquals("drift over the session", -40.0, slope, 10.0)
        assertEquals("b = mean offset", -154.0, s.b, 8.0)
        assertTrue("QDG error ${err(q)} m", err(q) < 500.0)
        assertTrue("two-step error ${err(s)} m", err(s) < 500.0)
        // estimated at a fix 3 km east (along the ridge): the slope is still the TCXO one, and the next solves
        // come back to the receiver instead of keeping the wrong place
        val raw = obs.map { o -> QdgSolver.Obs(o.burst, o.pv) }
        val wrongLon = lon + Math.toDegrees(3000.0 / (6371e3 * cos(Math.toRadians(lat))))
        var dw = QdgSolver.drift(raw, h, lat, wrongLon, s0.b)!!
        val slopeW = dw.slope * dur
        var sw = s0
        repeat(2) {
            val o2 = raw.map { o -> QdgSolver.Obs(o.burst, o.pv, dw.at(o.burst.t)) }
            sw = QdgSolver.solve(o2, h, 46.5, 2.5, qdg = false)!!
            dw = QdgSolver.drift(o2, h, sw.lat, sw.lon, sw.b) ?: dw
        }
        println("drift at a fix 3 km east: slope %.1f Hz / 50 min, two-step after 2 solves %.0f m".format(slopeW, err(sw)))
        assertEquals("slope from a wrong fix", -40.0, slopeW, 15.0)
        assertTrue("two-step from a wrong fix ${err(sw)} m", err(sw) < 500.0)
        // a slope beyond the TCXO limit is refused
        val steep = synth(tles, lat, lon, h, 600, 5.0, { t -> -154.0 + 0.1 * t }, Random(13))
        val ss = QdgSolver.solve(steep, h, 46.5, 2.5, qdg = false)
        if (ss != null) assertEquals(null, QdgSolver.drift(steep, h, lat, lon, -154.0 + 0.05 * 3000))
        // without drift the profile stays flat
        val flat = synth(tles, lat, lon, h, 600, 3.0, { -154.0 }, Random(12))
        val sf = QdgSolver.solve(flat, h, 46.5, 2.5, qdg = false)!!
        val df = QdgSolver.drift(flat, h, sf.lat, sf.lon, sf.b)!!
        assertTrue("flat profile ${df.span} Hz", df.span < 6.0)
    }

    /** Whole-burst x^4 frequency: preamble + QPSK burst, 15 dB, 150 kS/s: within 1 Hz (FFT bins are ~9 Hz). */
    @Test fun fineFrequencyOfAQpskBurst() {
        val fs = 150e3; val sps = 6; val rnd = Random(3)
        for (f in doubleArrayOf(1234.567, -2871.2, 40.9)) {
            val nSym = 64 + 400; val n = nSym * sps + 600
            val iq = FloatArray(2 * n)
            val uw = 300 + 64 * sps
            for (k in 0 until n) {
                val s = (k - 300) / sps
                val ph = if (s < 0 || s >= nSym) Double.NaN else if (s < 64) PI / 4 else PI / 4 + PI / 2 * rnd.nextInt(4)
                val a = if (ph.isNaN()) 0.0 else 1.0
                val th = 2 * PI * f * k / fs + (if (ph.isNaN()) 0.0 else ph)
                val sig = 10.0.pow(-15.0 / 20) * 0.7071
                iq[2 * k] = (a * cos(th) + rnd.nextGaussian() * sig).toFloat()
                iq[2 * k + 1] = (a * sin(th) + rnd.nextGaussian() * sig).toFloat()
            }
            val est = IridiumQdg.fineFreqHz(iq, fs, f + 7.0, uw.toDouble())    // start 7 Hz off, as a coarse bin
            assertEquals("f = $f", f, est, 1.0)
            assertTrue("no UW: no estimate", IridiumQdg.fineFreqHz(iq, fs, f, Double.NaN).isNaN())
        }
    }
}
