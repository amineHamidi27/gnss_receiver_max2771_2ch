// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.sqrt

/** Kotlin SGP4 against the Python sgp4 package (tle_orbits.pv_ecef), Celestrak iridium-NEXT of 2026-12-06. */
class Sgp4Test {
    private class V(val name: String, val t: Double, val p: DoubleArray, val v: DoubleArray)
    private fun V(n: String, t: Double, x: Double, y: Double, z: Double, vx: Double, vy: Double, vz: Double) =
        V(n, t, doubleArrayOf(x, y, z), doubleArrayOf(vx, vy, vz))

    private val ref = listOf(
        V("IRIDIUM 106", 1796521670.284317, 605168.474, -7133222.143, -5.620, -53.89377, 4.97014, 7448.75278),
        V("IRIDIUM 106", 1796525270.284317, 780613.392, 5801915.457, -4127773.821, -715.70353, -4222.14283, -6078.14297),
        V("IRIDIUM 106", 1796651270.284317, 344062.447, -7150719.667, -21529.182, -53.85984, 10.33580, -7448.56221),
        V("IRIDIUM 103", 1796526602.233064, -1959027.775, -6885793.945, -7.481, -48.70776, 23.55883, 7448.54413),
        V("IRIDIUM 103", 1796530202.233064, 2783810.931, 5149956.038, -4127313.730, -2163.84290, -3695.30039, -6078.57879),
        V("IRIDIUM 103", 1796656202.233064, -2209343.314, -6809327.445, -20877.003, -46.83471, 28.22252, -7448.78490),
        V("IRIDIUM 109", 1796527150.218143, -2225423.931, -6804261.316, 2.694, -47.78828, 25.41182, 7448.65361),
        V("IRIDIUM 109", 1796530750.218143, 2982217.052, 5037897.782, -4127130.567, -2305.84470, -3608.18278, -6078.63481),
        V("IRIDIUM 109", 1796656750.218143, -2472657.518, -6718299.343, -20512.553, -45.86352, 29.73532, -7448.68450),
    )

    @Test fun matchesPythonSgp4() {
        val sats = Tle.parseAll(TLE).associateBy { it.name }
        assertEquals(3, sats.size)
        for (r in ref) {
            val s = sats.getValue(r.name)
            val e = s.ecef(r.t)
            val dp = sqrt((0..2).sumOf { (e[it] - r.p[it]) * (e[it] - r.p[it]) })
            val dv = sqrt((0..2).sumOf { (e[it + 3] - r.v[it]) * (e[it + 3] - r.v[it]) })
            assertTrue("${r.name} t=${r.t}: position off by $dp m", dp < 2.0)
            assertTrue("${r.name} t=${r.t}: velocity off by $dv m/s", dv < 0.01)
        }
    }

    @Test fun epochIsRead() {
        val s = Tle.parseAll(TLE).first()
        assertEquals(1796521670.284317, s.epochUnix, 1e-3)
    }

    companion object {
        const val TLE = """IRIDIUM 106
1 41917U 17003A   26340.07488755  .00000023  00000+0  12259-5 0  9990
2 41917  86.3968  16.6779 0002310  89.8350 270.3110 14.34217671517844
IRIDIUM 103
1 41918U 17003B   26340.13197029 -.00000010  00000+0 -10757-4 0  9997
2 41918  86.3967  16.5535 0002093  97.4690 262.6743 14.34217698517871
IRIDIUM 109
1 41919U 17003C   26340.13831271  .00000009  00000+0 -38466-5 0  9997
2 41919  86.3970  16.6132 0002020  93.6223 266.5204 14.34217393517844
"""
    }

    /** Celestrak supplemental GP (operator ephemerides, classification 'C' in line 1): read and propagated. */
    @Test fun readsSupplementalGp() {
        val f = listOf("../../experiments/261205_geoloc_qdg/tle/iridium-supgp_261206.tle",
            "../../../experiments/261205_geoloc_qdg/tle/iridium-supgp_261206.tle").map { java.io.File(it) }.firstOrNull { it.exists() }
        org.junit.Assume.assumeTrue("SupGP file of the experiment not found", f != null)
        val all = Tle.parseAll(f!!.readText())
        assertEquals(80, all.size)
        val s = all.first { it.name.trim() == "IRIDIUM 106" }
        val e = s.ecef(1796576400.0)
        // python sgp4 (tle_orbits.pv_ecef): position m, velocity m/s
        val p = doubleArrayOf(4216892.3, 4663592.8, 3412455.6); val v = doubleArrayOf(-2444.948, -2592.007, 6540.27)
        val dp = sqrt((0..2).sumOf { (e[it] - p[it]) * (e[it] - p[it]) })
        val dv = sqrt((0..2).sumOf { (e[it + 3] - v[it]) * (e[it + 3] - v[it]) })
        assertTrue("position differs by $dp m", dp < 50.0)
        assertTrue("velocity differs by $dv m/s", dv < 0.05)
    }
}
