// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.pow
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Near-earth SGP4 (Vallado, Crawford, Hujsak, Kelso 2006, "Revisiting Spacetrack Report #3"), WGS-72
 * constants and improved mode ('i'), as the Python sgp4 package used by experiments/261205_geoloc_qdg.
 * Deep-space (period >= 225 min) is not implemented: enough for Iridium (100 min).
 * Output in ECEF (TEME rotated by GMST, no polar motion: ~10 m), as tle_orbits.pv_ecef.
 */
class Tle private constructor(
    val name: String,
    private val jdEpoch: Double,
    private val bstar: Double,
    private val inclo: Double, private val nodeo: Double, private val ecco: Double,
    private val argpo: Double, private val mo: Double, noKozai: Double,
) {
    // ---- sgp4init (near earth) ----
    private val noUnkozai: Double
    private val isimp: Boolean
    private val con41: Double; private val x1mth2: Double; private val x7thm1: Double
    private val cc1: Double; private val cc4: Double; private val cc5: Double
    private val d2: Double; private val d3: Double; private val d4: Double
    private val delmo: Double; private val eta: Double; private val sinmao: Double
    private val argpdot: Double; private val omgcof: Double; private val xmcof: Double
    private val mdot: Double; private val nodedot: Double; private val nodecf: Double
    private val t2cof: Double; private val t3cof: Double; private val t4cof: Double; private val t5cof: Double
    private val xlcof: Double; private val aycof: Double

    val epochUnix: Double get() = (jdEpoch - 2440587.5) * 86400.0

    init {
        val x2o3 = 2.0 / 3.0
        val ss = 78.0 / RE + 1.0
        val qzms2t = ((120.0 - 78.0) / RE).pow(4)
        val eccsq = ecco * ecco
        val omeosq = 1.0 - eccsq
        val rteosq = sqrt(omeosq)
        val cosio = cos(inclo)
        val cosio2 = cosio * cosio
        val ak = (XKE / noKozai).pow(x2o3)
        val d1 = 0.75 * J2 * (3.0 * cosio2 - 1.0) / (rteosq * omeosq)
        var del = d1 / (ak * ak)
        val adel = ak * (1.0 - del * del - del * (1.0 / 3.0 + 134.0 * del * del / 81.0))
        del = d1 / (adel * adel)
        noUnkozai = noKozai / (1.0 + del)
        val ao = (XKE / noUnkozai).pow(x2o3)
        val sinio = sin(inclo)
        val po = ao * omeosq
        val con42 = 1.0 - 5.0 * cosio2
        con41 = -con42 - cosio2 - cosio2
        val posq = po * po
        val rp = ao * (1.0 - ecco)
        require(2.0 * Math.PI / noUnkozai < 225.0) { "deep-space orbit (not supported)" }

        isimp = rp < 220.0 / RE + 1.0
        var sfour = ss
        var qzms24 = qzms2t
        val perige = (rp - 1.0) * RE
        if (perige < 156.0) {
            sfour = perige - 78.0
            if (perige < 98.0) sfour = 20.0
            qzms24 = ((120.0 - sfour) / RE).pow(4)
            sfour = sfour / RE + 1.0
        }
        val pinvsq = 1.0 / posq
        val tsi = 1.0 / (ao - sfour)
        eta = ao * ecco * tsi
        val etasq = eta * eta
        val eeta = ecco * eta
        val psisq = abs(1.0 - etasq)
        val coef = qzms24 * tsi.pow(4)
        val coef1 = coef / psisq.pow(3.5)
        val cc2 = coef1 * noUnkozai * (ao * (1.0 + 1.5 * etasq + eeta * (4.0 + etasq)) +
            0.375 * J2 * tsi / psisq * con41 * (8.0 + 3.0 * etasq * (8.0 + etasq)))
        cc1 = bstar * cc2
        val cc3 = if (ecco > 1.0e-4) -2.0 * coef * tsi * J3OJ2 * noUnkozai * sinio / ecco else 0.0
        x1mth2 = 1.0 - cosio2
        cc4 = 2.0 * noUnkozai * coef1 * ao * omeosq * (eta * (2.0 + 0.5 * etasq) + ecco * (0.5 + 2.0 * etasq) -
            J2 * tsi / (ao * psisq) * (-3.0 * con41 * (1.0 - 2.0 * eeta + etasq * (1.5 - 0.5 * eeta)) +
                0.75 * x1mth2 * (2.0 * etasq - eeta * (1.0 + etasq)) * cos(2.0 * argpo)))
        cc5 = 2.0 * coef1 * ao * omeosq * (1.0 + 2.75 * (etasq + eeta) + eeta * etasq)
        val cosio4 = cosio2 * cosio2
        val temp1 = 1.5 * J2 * pinvsq * noUnkozai
        val temp2 = 0.5 * temp1 * J2 * pinvsq
        val temp3 = -0.46875 * J4 * pinvsq * pinvsq * noUnkozai
        mdot = noUnkozai + 0.5 * temp1 * rteosq * con41 + 0.0625 * temp2 * rteosq * (13.0 - 78.0 * cosio2 + 137.0 * cosio4)
        argpdot = -0.5 * temp1 * con42 + 0.0625 * temp2 * (7.0 - 114.0 * cosio2 + 395.0 * cosio4) +
            temp3 * (3.0 - 36.0 * cosio2 + 49.0 * cosio4)
        val xhdot1 = -temp1 * cosio
        nodedot = xhdot1 + (0.5 * temp2 * (4.0 - 19.0 * cosio2) + 2.0 * temp3 * (3.0 - 7.0 * cosio2)) * cosio
        omgcof = bstar * cc3 * cos(argpo)
        xmcof = if (ecco > 1.0e-4) -x2o3 * coef * bstar / eeta else 0.0
        nodecf = 3.5 * omeosq * xhdot1 * cc1
        t2cof = 1.5 * cc1
        xlcof = if (abs(cosio + 1.0) > 1.5e-12) -0.25 * J3OJ2 * sinio * (3.0 + 5.0 * cosio) / (1.0 + cosio)
                else -0.25 * J3OJ2 * sinio * (3.0 + 5.0 * cosio) / 1.5e-12
        aycof = -0.5 * J3OJ2 * sinio
        delmo = (1.0 + eta * cos(mo)).pow(3)
        sinmao = sin(mo)
        x7thm1 = 7.0 * cosio2 - 1.0
        if (!isimp) {
            val cc1sq = cc1 * cc1
            d2 = 4.0 * ao * tsi * cc1sq
            val temp = d2 * tsi * cc1 / 3.0
            d3 = (17.0 * ao + sfour) * temp
            d4 = 0.5 * temp * ao * tsi * (221.0 * ao + 31.0 * sfour) * cc1
            t3cof = d2 + 2.0 * cc1sq
            t4cof = 0.25 * (3.0 * d3 + cc1 * (12.0 * d2 + 10.0 * cc1sq))
            t5cof = 0.2 * (3.0 * d4 + 12.0 * cc1 * d3 + 6.0 * d2 * d2 + 15.0 * cc1sq * (2.0 * d2 + cc1sq))
        } else {
            d2 = 0.0; d3 = 0.0; d4 = 0.0; t3cof = 0.0; t4cof = 0.0; t5cof = 0.0
        }
    }

    /** TEME position (km) and velocity (km/s) at [tsince] minutes from the epoch: [x, y, z, vx, vy, vz]. */
    fun teme(tsince: Double): DoubleArray {
        val x2o3 = 2.0 / 3.0
        val t = tsince
        val xmdf = mo + mdot * t
        val argpdf = argpo + argpdot * t
        val nodedf = nodeo + nodedot * t
        var argpm = argpdf
        var mm = xmdf
        val t2 = t * t
        var nodem = nodedf + nodecf * t2
        var tempa = 1.0 - cc1 * t
        var tempe = bstar * cc4 * t
        var templ = t2cof * t2
        if (!isimp) {
            val delomg = omgcof * t
            val delm = xmcof * ((1.0 + eta * cos(xmdf)).pow(3) - delmo)
            val temp = delomg + delm
            mm = xmdf + temp
            argpm = argpdf - temp
            val t3 = t2 * t
            val t4 = t3 * t
            tempa = tempa - d2 * t2 - d3 * t3 - d4 * t4
            tempe += bstar * cc5 * (sin(mm) - sinmao)
            templ = templ + t3cof * t3 + t4 * (t4cof + t * t5cof)
        }
        val am = (XKE / noUnkozai).pow(x2o3) * tempa * tempa
        val nm = XKE / am.pow(1.5)
        var em = ecco - tempe
        if (em < 1.0e-6) em = 1.0e-6
        mm += noUnkozai * templ
        var xlm = mm + argpm + nodem
        nodem = mod2pi(nodem); argpm = mod2pi(argpm); xlm = mod2pi(xlm)
        mm = mod2pi(xlm - argpm - nodem)
        val sinip = sin(inclo); val cosip = cos(inclo)

        val axnl = em * cos(argpm)
        var temp = 1.0 / (am * (1.0 - em * em))
        val aynl = em * sin(argpm) + temp * aycof
        val xl = mm + argpm + nodem + temp * xlcof * axnl
        val u = mod2pi(xl - nodem)
        var eo1 = u
        var tem5 = 9999.9
        var ktr = 1
        var sineo1 = 0.0; var coseo1 = 0.0
        while (abs(tem5) >= 1.0e-12 && ktr <= 10) {
            sineo1 = sin(eo1); coseo1 = cos(eo1)
            tem5 = 1.0 - coseo1 * axnl - sineo1 * aynl
            tem5 = (u - aynl * coseo1 + axnl * sineo1 - eo1) / tem5
            if (abs(tem5) >= 0.95) tem5 = if (tem5 > 0.0) 0.95 else -0.95
            eo1 += tem5
            ktr++
        }
        val ecose = axnl * coseo1 + aynl * sineo1
        val esine = axnl * sineo1 - aynl * coseo1
        val el2 = axnl * axnl + aynl * aynl
        val pl = am * (1.0 - el2)
        require(pl >= 0.0) { "SGP4: semi-latus rectum < 0" }
        val rl = am * (1.0 - ecose)
        val rdotl = sqrt(am) * esine / rl
        val rvdotl = sqrt(pl) / rl
        val betal = sqrt(1.0 - el2)
        temp = esine / (1.0 + betal)
        val sinu = am / rl * (sineo1 - aynl - axnl * temp)
        val cosu = am / rl * (coseo1 - axnl + aynl * temp)
        var su = atan2(sinu, cosu)
        val sin2u = (cosu + cosu) * sinu
        val cos2u = 1.0 - 2.0 * sinu * sinu
        temp = 1.0 / pl
        val temp1 = 0.5 * J2 * temp
        val temp2 = temp1 * temp
        val mrt = rl * (1.0 - 1.5 * temp2 * betal * con41) + 0.5 * temp1 * x1mth2 * cos2u
        su -= 0.25 * temp2 * x7thm1 * sin2u
        val xnode = nodem + 1.5 * temp2 * cosip * sin2u
        val xinc = inclo + 1.5 * temp2 * cosip * sinip * cos2u
        val mvt = rdotl - nm * temp1 * x1mth2 * sin2u / XKE
        val rvdot = rvdotl + nm * temp1 * (x1mth2 * cos2u + 1.5 * con41) / XKE
        val sinsu = sin(su); val cossu = cos(su)
        val snod = sin(xnode); val cnod = cos(xnode)
        val sini = sin(xinc); val cosi = cos(xinc)
        val xmx = -snod * cosi; val xmy = cnod * cosi
        val ux = xmx * sinsu + cnod * cossu
        val uy = xmy * sinsu + snod * cossu
        val uz = sini * sinsu
        val vx = xmx * cossu - cnod * sinsu
        val vy = xmy * cossu - snod * sinsu
        val vz = sini * cossu
        val vk = RE * XKE / 60.0
        return doubleArrayOf(mrt * ux * RE, mrt * uy * RE, mrt * uz * RE,
            (mvt * ux + rvdot * vx) * vk, (mvt * uy + rvdot * vy) * vk, (mvt * uz + rvdot * vz) * vk)
    }

    /** ECEF position (m) and velocity (m/s) at a unix time (UTC used as UT1): [x, y, z, vx, vy, vz]. */
    fun ecef(unix: Double): DoubleArray {
        val jd = 2440587.5 + unix / 86400.0
        val s = teme((jd - jdEpoch) * 1440.0)
        val th = gmst(jd)
        val c = cos(th); val sn = sin(th)
        val px = (c * s[0] + sn * s[1]) * 1e3
        val py = (-sn * s[0] + c * s[1]) * 1e3
        val pz = s[2] * 1e3
        val vx = (c * s[3] + sn * s[4]) * 1e3 + W_E * py
        val vy = (-sn * s[3] + c * s[4]) * 1e3 - W_E * px
        return doubleArrayOf(px, py, pz, vx, vy, s[5] * 1e3)
    }

    companion object {
        // WGS-72 (the constants TLEs are made with)
        private const val MU = 398600.8
        const val RE = 6378.135
        private val XKE = 60.0 / sqrt(RE * RE * RE / MU)
        private const val J2 = 0.001082616
        private const val J3 = -0.00000253881
        private const val J4 = -0.00000165597
        private const val J3OJ2 = J3 / J2
        const val W_E = 7.2921151467e-5

        private fun mod2pi(a: Double): Double { val t = a % (2.0 * Math.PI); return if (t < 0) t + 2.0 * Math.PI else t }

        /** GMST (rad) of a Julian date (IAU 1982), as tle_orbits._gmst. */
        fun gmst(jd: Double): Double {
            val t = (jd - 2451545.0) / 36525.0
            val g = 67310.54841 + (876600.0 * 3600.0 + 8640184.812866) * t + 0.093104 * t * t - 6.2e-6 * t * t * t
            var s = g % 86400.0
            if (s < 0) s += 86400.0
            return Math.toRadians(s / 240.0)
        }

        private fun field(l: String, a: Int, b: Int) = l.substring(a - 1, b).trim()

        /** "12345-3" (assumed decimal point, exponent) -> 0.12345e-3. */
        private fun expField(s: String): Double {
            val t = s.trim()
            if (t.isEmpty()) return 0.0
            val sign = if (t.startsWith("-")) -1.0 else 1.0
            val body = t.trimStart('-', '+')
            val k = body.indexOfAny(charArrayOf('-', '+'), 1)
            if (k < 0) return sign * ("0.$body".toDoubleOrNull() ?: 0.0)
            val mant = "0." + body.substring(0, k)
            val ex = body.substring(k).toIntOrNull() ?: 0
            return sign * (mant.toDoubleOrNull() ?: 0.0) * 10.0.pow(ex)
        }

        /** One satellite from its two lines (and name). Null if the lines are not a valid TLE. */
        fun parse(name: String, l1: String, l2: String): Tle? = runCatching {
            if (!l1.startsWith("1 ") || !l2.startsWith("2 ") || l1.length < 63 || l2.length < 63) return null
            val yy = field(l1, 19, 20).toInt()
            val year = if (yy < 57) 2000 + yy else 1900 + yy
            val days = field(l1, 21, 32).toDouble()
            val jd0 = 367.0 * year - floor(7.0 * (year + floor(10.0 / 12.0)) * 0.25) + floor(275.0 / 9.0) + 1.0 + 1721013.5
            val jdEpoch = jd0 - 1.0 + days
            val bstar = expField(field(l1, 54, 61))
            val xpdotp = 1440.0 / (2.0 * Math.PI)
            val incl = Math.toRadians(field(l2, 9, 16).toDouble())
            val node = Math.toRadians(field(l2, 18, 25).toDouble())
            val ecc = ("0." + field(l2, 27, 33)).toDouble()
            val argp = Math.toRadians(field(l2, 35, 42).toDouble())
            val m = Math.toRadians(field(l2, 44, 51).toDouble())
            val n = field(l2, 53, 63).toDouble() / xpdotp
            Tle(name.trim(), jdEpoch, bstar, incl, node, ecc, argp, m, n)
        }.getOrNull()

        /** All satellites of a 3-line TLE text (name, line 1, line 2). Invalid entries are skipped. */
        fun parseAll(text: String): List<Tle> {
            val ls = text.lines().map { it.trimEnd() }.filter { it.isNotBlank() }
            val out = ArrayList<Tle>()
            var i = 0
            while (i + 2 < ls.size) {
                if (ls[i + 1].startsWith("1 ") && ls[i + 2].startsWith("2 ")) {
                    parse(ls[i], ls[i + 1], ls[i + 2])?.let { out += it }
                    i += 3
                } else i++
            }
            return out
        }
    }
}
