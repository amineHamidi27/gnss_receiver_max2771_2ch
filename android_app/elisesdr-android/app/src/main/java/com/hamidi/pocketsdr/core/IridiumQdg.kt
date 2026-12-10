// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.hypot
import kotlin.math.ln
import kotlin.math.max
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

/*
 * Real-time quasi-direct geolocation (QDG, Pojani et al., EuGRD 2026 / arXiv 2606.22751) with the roles
 * swapped: the Iridium satellites (orbits from TLE) are the moving emitters, the receiver is the unknown.
 * Port of experiments/261205_geoloc_qdg (iri_bursts.py, iri_solve.py), fed by the bursts the native
 * detector already extracts:
 *  - every burst of the simplex channels (ring alert 1626.270833 MHz and, since 2026-12-09, the 4 messaging
 *    channels 1626.104-1626.229 MHz; +-45 kHz of Doppler) is compressed: spectrum
 *    of its 2.56 ms preamble (unmodulated carrier), bins above a CFAR threshold kept (QDG table), and the
 *    interpolated peak (FOA, for the two-step method);
 *  - every 30 s, both methods search position (lat, lon, height fixed) and receiver offset b, coarse to fine.
 * Differences from the Python chain: bursts come from the native detector (6 dB in 23 kHz bins: weaker
 * bursts are missed), the noise level is the median of the burst's own band, at most 64 bins per burst,
 * at most MAX_SOLVE bursts per method and per solve (uniform subsampling).
 */

/** One compressed simplex burst (ring alert or messaging channel). Frequencies in Hz from F_RA. */
class QdgBurst(
    val t: Double,              // unix s (system clock) at the centre of the preamble frame
    val foa: Double,            // interpolated peak (two-step measurement)
    val peakDb: Double,         // SNR of the best bin (dB)
    val k: IntArray,            // kept bins (index from F_RA in bins of binHz), sorted
    val v: FloatArray,          // their SNR (linear)
    val kPeak: Int,
    val kLo: Int, val kHi: Int, // band of the table (bins)
    val binHz: Double,
    val ch: DoubleArray = QdgCompress.RA_ONLY,   // candidate simplex channels (Hz from F_RA), see QdgCompress.candidates
)

object QdgCompress {
    const val F_RA = 1626.270833e6
    const val DOP_WIN = 45e3            // |burst centre - F_RA| accepted (Doppler +-36 kHz + TCXO)
    private const val PRE_S = 2.56e-3   // simplex preamble (64 symbols of carrier)
    private const val SCAN_S = 12e-3    // the preamble is at the start of the extracted burst
    private const val NFFT = 4096       // 36.6 Hz bins at 150 kS/s
    private const val BAND_HZ = 16e3    // around the burst centre (inside the 20 kHz extraction filter)
    private const val PFA_BIN = 1e-3
    private const val PFA_FRAME = 1e-2
    const val MAX_KEPT = 64

    /** Channel spacing (Hz): 10 MHz / 240 frequency accesses (iridium-toolkit util.py, channel_width). */
    const val CH_HZ = 1e7 / 240
    /**
     * Simplex channels from F_RA (Hz): the 4 messaging channels (1626.104, 1626.146, 1626.188, 1626.229 MHz:
     * pager / IMS bursts, same satellites, same 2.56 ms preamble) and the ring alert (0).
     */
    val SIMPLEX = doubleArrayOf(-4 * CH_HZ, -3 * CH_HZ, -2 * CH_HZ, -CH_HZ, 0.0)
    val RA_ONLY = doubleArrayOf(0.0)
    /** Doppler (+-36 kHz) + receiver offset: a channel is a candidate when the burst is within this of it. */
    const val CAND_HZ = 38e3

    /**
     * Candidate channels of a burst at [foa] Hz from F_RA. The spacing (41.7 kHz) is smaller than the Doppler
     * span (72 kHz): most bursts have 2 candidates, the solver keeps the one that fits (as it does for the
     * satellites). [messaging] false: ring alert only (the bursts were all taken as ring alert before 2026-12-09).
     */
    fun candidates(foa: Double, messaging: Boolean): DoubleArray {
        if (!messaging) return RA_ONLY
        val c = SIMPLEX.filter { abs(foa - it) <= CAND_HZ }.toDoubleArray()
        return if (c.isEmpty()) RA_ONLY else c
    }

    /** The detector burst centred at [fRf] (absolute Hz) may hold a simplex burst of the channels in use. */
    fun accepts(fRf: Double, messaging: Boolean): Boolean =
        fRf - F_RA <= DOP_WIN && fRf - F_RA >= (if (messaging) SIMPLEX[0] else 0.0) - DOP_WIN

    /**
     * Compress one burst: interleaved I/Q [iq] at [fs], baseband 0 = [fRf] (absolute Hz), first sample at
     * unix time [t0]. Null when no frame has a tone above the frame threshold. [messaging]: candidate channels
     * include the 4 messaging channels (else ring alert only).
     */
    fun compress(iq: FloatArray, fs: Double, fRf: Double, t0: Double, messaging: Boolean = false): QdgBurst? {
        val n = iq.size / 2
        val w = (PRE_S * fs).roundToInt()
        val hop = max(1, w / 2)
        if (n < w || w > NFFT) return null
        val binHz = fs / NFFT
        val kb = floor(BAND_HZ / binHz).toInt()
        val nb = 2 * kb + 1
        val re = DoubleArray(NFFT); val im = DoubleArray(NFFT)
        val pw = DoubleArray(nb); val best = DoubleArray(nb)
        var bestPk = -1.0; var bestStart = 0
        val last = min(n - w, (SCAN_S * fs).toInt())
        var st = 0
        while (st <= last) {
            java.util.Arrays.fill(re, 0.0); java.util.Arrays.fill(im, 0.0)
            for (i in 0 until w) { re[i] = iq[2 * (st + i)].toDouble(); im[i] = iq[2 * (st + i) + 1].toDouble() }
            fft(re, im)
            var pk = 0.0
            for (j in 0 until nb) {
                val idx = (j - kb + NFFT) % NFFT
                val p = re[idx] * re[idx] + im[idx] * im[idx]
                pw[j] = p
                if (p > pk) pk = p
            }
            // compare frames on the peak relative to their median (a modulated frame has a high mean)
            val rel = pk / max(median(pw), 1e-30)
            if (rel > bestPk) { bestPk = rel; bestStart = st; System.arraycopy(pw, 0, best, 0, nb) }
            st += hop
        }
        if (bestPk < 0) return null
        val noise = max(median(best) / ln(2.0), 1e-30)            // exponential noise: median = ln2 x mean
        var jPk = 0
        for (j in 0 until nb) { best[j] /= noise; if (best[j] > best[jPk]) jPk = j }
        val thrFrame = ln(nb / PFA_FRAME)
        if (best[jPk] < thrFrame) return null
        var d = 0.0
        if (jPk in 1 until nb - 1) {
            val y0 = best[jPk - 1]; val y1 = best[jPk]; val y2 = best[jPk + 1]
            val den = y0 - 2 * y1 + y2
            if (den != 0.0) d = (0.5 * (y0 - y2) / den).coerceIn(-0.5, 0.5)
        }
        // kept bins: SNR above the bin threshold, strongest MAX_KEPT
        val thrBin = -ln(PFA_BIN)
        val cand = (0 until nb).filter { best[it] > thrBin }.sortedByDescending { best[it] }.take(MAX_KEPT).sorted()
        // index from F_RA: baseband bin (j - kb) + centre offset in bins
        // (the sub-bin remainder of the centre, < 18 Hz, is dropped: within the +-1 bin of the finest table)
        val off = ((fRf - F_RA) / binHz).roundToInt()
        val k = IntArray(cand.size) { cand[it] - kb + off }
        val v = FloatArray(cand.size) { best[cand[it]].toFloat() }
        val foa = (jPk - kb + d) * binHz + fRf - F_RA
        val t = t0 + (bestStart + w / 2.0) / fs
        return QdgBurst(t, foa, 10 * kotlin.math.log10(best[jPk]), k, v, jPk - kb + off, off - kb, off + kb, binHz,
            candidates(foa, messaging))
    }

    private fun median(a: DoubleArray): Double { val s = a.copyOf(); s.sort(); return s[s.size / 2] }

    /** In-place radix-2 complex FFT (size a power of two). */
    fun fft(re: DoubleArray, im: DoubleArray) {
        val n = re.size
        var j = 0
        for (i in 1 until n) {
            var bit = n shr 1
            while (j and bit != 0) { j = j xor bit; bit = bit shr 1 }
            j = j xor bit
            if (i < j) { var t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t }
        }
        var len = 2
        while (len <= n) {
            val ang = -2.0 * Math.PI / len
            val wr = cos(ang); val wi = sin(ang)
            var i = 0
            while (i < n) {
                var cr = 1.0; var ci = 0.0
                for (k in 0 until len / 2) {
                    val a = i + k; val b = a + len / 2
                    val xr = re[b] * cr - im[b] * ci; val xi = re[b] * ci + im[b] * cr
                    re[b] = re[a] - xr; im[b] = im[a] - xi
                    re[a] += xr; im[a] += xi
                    val ncr = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = ncr
                }
                i += len
            }
            len = len shl 1
        }
    }
}

/** Position search, QDG and two-step, as iri_solve.py. */
object QdgSolver {
    private const val C = 299792458.0
    private const val A_WGS = 6378137.0
    private const val E2 = 6.69437999014e-3
    const val THR2_DB = 13.0
    /** Predictions per burst at most (visible satellites x candidate channels). */
    private const val PRED_MAX = 256

    /** (grid half-size m, step m, b half-range Hz, b step Hz, table half-width Hz, two-step clip Hz). */
    private val LEVELS = arrayOf(
        doubleArrayOf(1200e3, 40e3, 1500.0, 250.0, 793.0, 1200.0),
        doubleArrayOf(120e3, 10e3, 800.0, 100.0, 244.0, 600.0),
        doubleArrayOf(30e3, 2e3, 250.0, 25.0, 92.0, 300.0),
        doubleArrayOf(8e3, 500.0, 120.0, 10.0, 0.0, 100.0),
        doubleArrayOf(400.0, 25.0, 10.0, 2.0, 0.0, 50.0),
        doubleArrayOf(40.0, 5.0, 2.0, 1.0, 0.0, 50.0),
    )
    // Fine levels: table width 0 with linear interpolation between bins. The Python chain kept +-1 bin
    // there: the peak then becomes a ~110 Hz plateau along which position and b slide together (2.1 km on
    // synthetic bursts, 2026-12-06; 1.27 km against 0.54 km for the two-step on the real 10 min capture).

    /**
     * [coarse]: QDG cost of the first level (max over b), [coarseN] x [coarseN] points (row = north index,
     * from south), +-[coarseHalf] m around the search centre; null for the two-step.
     */
    class Result(val lat: Double, val lon: Double, val b: Double, val cost: Double, val quality: Double,
                 val coarse: FloatArray? = null, val coarseN: Int = 0, val coarseHalf: Double = 0.0)

    /**
     * A burst with the states of the satellites that may see the search area: 6 doubles each (ECEF).
     * [fOff]: receiver frequency change at the burst time (Hz, from [Drift]): the burst is expected at
     * Doppler + b + fOff, so b is the mean offset of a drifting TCXO (the profile has a zero mean).
     */
    class Obs(val burst: QdgBurst, val pv: DoubleArray, val fOff: Double = 0.0)

    /**
     * Linear receiver frequency drift: fOff(t) = slope (t - tRef), zero at the mean burst time [tRef] (b stays
     * the mean offset). 2026-12-07 app session: b went from 277 to 237 Hz in 50 min (TCXO, temperature); with
     * one constant b over the growing window the QDG fix slid 3.7 km east along its ridge. One slope, not free
     * bins: a position error or a satellite's own offset changes the residual pass by pass (~10 min) and
     * would be absorbed by free bins, reinforcing a wrong fix; a single line over the session hardly takes it.
     */
    class Drift(val tRef: Double, val slope: Double, val t0: Double, val t1: Double) {
        fun at(x: Double): Double = slope * (x - tRef)
        /** Change over the bursts used (Hz). */
        val span: Double get() = slope * (t1 - t0)
    }

    /** Largest TCXO drift accepted (Hz/s): 2 Hz/min, 2.5 times the 2026-12-07 one; a larger slope is an error. */
    const val MAX_DRIFT_HZ_S = 2.0 / 60

    /**
     * Drift of the bursts [obs] (strong ones, above THR2_DB) at a previous fix ([lat], [lon], [h], [b]):
     * residual FOA - Doppler - b, the satellite being the one nearest to Doppler + b + current fOff and within
     * [tol] Hz of it; median per [binS] s bin with at least [minPerBin] bursts; line through the bin medians
     * weighted by their burst counts. Null with fewer than [minBins] bins or a slope above MAX_DRIFT_HZ_S.
     */
    fun drift(obs: List<Obs>, h: Double, lat: Double, lon: Double, b: Double, binS: Double = 300.0,
              tol: Double = 60.0, minPerBin: Int = 15, minBins: Int = 3): Drift? {
        val use = obs.filter { it.burst.peakDb > THR2_DB }
        if (use.isEmpty()) return null
        val x = llh2ecef(lat, lon, h)
        val xn = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2])
        val t0 = use.minOf { it.burst.t }
        val bins = HashMap<Int, ArrayList<Double>>()
        val times = HashMap<Int, ArrayList<Double>>()
        val buf = DoubleArray(PRED_MAX)
        for (o in use) {
            var best = Double.NaN; var raw = 0.0
            val np = predict(o, x, x[0] / xn, x[1] / xn, x[2] / xn, 0.0, buf)
            for (i in 0 until np) {
                val r = o.burst.foa - buf[i] - b
                if (best.isNaN() || abs(r - o.fOff) < abs(best)) { best = r - o.fOff; raw = r }
            }
            if (best.isNaN() || abs(best) > tol) continue
            val k = floor((o.burst.t - t0) / binS).toInt()
            bins.getOrPut(k) { ArrayList() } += raw
            times.getOrPut(k) { ArrayList() } += o.burst.t
        }
        val keys = bins.keys.filter { bins[it]!!.size >= minPerBin }.sorted()
        if (keys.size < minBins) return null
        fun med(l: List<Double>): Double { val v = l.sorted(); val n = v.size; return if (n % 2 == 1) v[n / 2] else 0.5 * (v[n / 2 - 1] + v[n / 2]) }
        var sw = 0.0; var st = 0.0; var sf = 0.0
        val tb = DoubleArray(keys.size); val fb = DoubleArray(keys.size); val wb = DoubleArray(keys.size)
        for ((i, k) in keys.withIndex()) {
            tb[i] = times[k]!!.average(); fb[i] = med(bins[k]!!); wb[i] = bins[k]!!.size.toDouble()
            sw += wb[i]; st += wb[i] * tb[i]; sf += wb[i] * fb[i]
        }
        val tm = st / sw; val fm = sf / sw
        var num = 0.0; var den = 0.0
        for (i in keys.indices) { num += wb[i] * (tb[i] - tm) * (fb[i] - fm); den += wb[i] * (tb[i] - tm) * (tb[i] - tm) }
        if (den <= 0.0) return null
        val slope = num / den
        if (!slope.isFinite() || abs(slope) > MAX_DRIFT_HZ_S) return null
        return Drift(tm, slope, use.minOf { it.burst.t }, use.maxOf { it.burst.t })
    }

    fun llh2ecef(latDeg: Double, lonDeg: Double, h: Double): DoubleArray {
        val la = Math.toRadians(latDeg); val lo = Math.toRadians(lonDeg)
        val n = A_WGS / sqrt(1 - E2 * sin(la) * sin(la))
        return doubleArrayOf((n + h) * cos(la) * cos(lo), (n + h) * cos(la) * sin(lo), (n * (1 - E2) + h) * sin(la))
    }

    /** Horizontal distance (m) between two points, as horiz_err. */
    fun horizErr(lat: Double, lon: Double, refLat: Double, refLon: Double): Double {
        val k = Math.toRadians(1.0) * 6371e3
        return hypot((lat - refLat) * k, (lon - refLon) * k * cos(Math.toRadians(refLat)))
    }

    /** Dilated table of one burst (max over +-w bins) over [lo, hi] bins, and its noise mean mu. */
    private class Table(val lo: Int, val d: FloatArray, val mu: Double, val w: Int) {
        /** [f] Hz from F_RA falls inside the burst's band (where the table has data). */
        fun inBand(f: Double, inv: Double): Boolean {
            if (w > 0) { val idx = Math.round(f * inv).toInt() - lo; return idx >= 0 && idx < d.size }
            val i = floor(f * inv - lo).toInt()
            return i >= 0 && i + 1 < d.size                       // same bounds as at()
        }
        /** Value at [f] Hz from F_RA: nearest bin, or linear interpolation when w = 0. */
        fun at(f: Double, inv: Double): Double {
            if (w > 0) {
                val idx = Math.round(f * inv).toInt() - lo
                return if (idx >= 0 && idx < d.size) d[idx].toDouble() else 0.0
            }
            val x = f * inv - lo
            val i = floor(x).toInt()
            if (i < 0 || i + 1 >= d.size) return 0.0
            val fr = x - i
            return d[i] * (1 - fr) + d[i + 1] * fr
        }
    }

    private fun table(b: QdgBurst, w: Int): Table {
        val lo = b.kLo - w; val hi = b.kHi + w
        val d = FloatArray(hi - lo + 1)
        for (i in b.k.indices) {
            val c = b.k[i] - lo; val v = b.v[i]
            for (j in max(0, c - w)..min(d.size - 1, c + w)) if (v > d[j]) d[j] = v
        }
        // noise mean over the band, outside the peak region (tone main lobe + margin), as dilate()
        val excl = w + (1220.0 / b.binHz).roundToInt()
        var s = 0.0; var n = 0
        for (kk in b.kLo..b.kHi) {
            if (abs(kk - b.kPeak) <= excl) continue
            s += d[kk - lo]; n++
        }
        return Table(lo, d, if (n > 0) s / n else 0.0, w)
    }

    /**
     * Best (lat, lon, b) for [obs] at height [h], searching around ([lat0], [lon0]).
     * [qdg] true: QDG; false: two-step on the bursts above THR2_DB.
     */
    fun solve(obs: List<Obs>, h: Double, lat0: Double, lon0: Double, qdg: Boolean, elMaskDeg: Double = 0.0,
              sumOverSats: Boolean = true, cancelled: () -> Boolean = { false }): Result? {
        val use = if (qdg) obs else obs.filter { it.burst.peakDb > THR2_DB }
        if (use.isEmpty()) return null
        val sinMask = sin(Math.toRadians(elMaskDeg))
        var latC = lat0; var lonC = lon0; var b = 0.0
        var bestCost = 0.0
        val K = use.size
        val tables = HashMap<Int, Array<Table>>()
        val fdBuf = DoubleArray(PRED_MAX)
        var coarse: FloatArray? = null; var coarseN = 0; var coarseHalf = 0.0
        for ((li, lv) in LEVELS.withIndex()) {
            val half = lv[0]; val step = lv[1]; val bh = lv[2]; val bs = lv[3]; val wHz = lv[4]; val tau = lv[5]
            val w = (wHz / use[0].burst.binHz).roundToInt()
            if (qdg && w !in tables) tables.clear()                     // widths only shrink: free the old ones
            val tab = if (qdg) tables.getOrPut(w) { Array(K) { table(use[it].burst, w) } } else null
            val nB = ((2 * bh) / bs).roundToInt() + 1
            val bl = DoubleArray(nB) { b - bh + it * bs }
            val ng = ((2 * half) / step).roundToInt() + 1
            val cosLat = cos(Math.toRadians(latC))
            val all = DoubleArray(ng * ng * nB)
            val row = DoubleArray(nB)
            for (gi in 0 until ng) for (gj in 0 until ng) {
                if (gj == 0 && cancelled()) return null
                val dn = -half + gi * step; val de = -half + gj * step
                val lat = latC + Math.toDegrees(dn / 6371e3)
                val lon = lonC + Math.toDegrees(de / (6371e3 * cosLat))
                val x = llh2ecef(lat, lon, h)
                val xn = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2])
                val ux = x[0] / xn; val uy = x[1] / xn; val uz = x[2] / xn
                java.util.Arrays.fill(row, 0.0)
                for (kk in 0 until K) {
                    val o = use[kk]
                    val ns = predict(o, x, ux, uy, uz, sinMask, fdBuf)
                    if (qdg && sumOverSats) {
                        val t = tab!![kk]
                        val inv = 1.0 / o.burst.binHz
                        if (o.burst.ch.size > 1) {
                            for (j in 0 until nB) row[j] += bestHypothesis(t, inv, fdBuf, ns, bl[j] + o.fOff)
                        } else {
                            for (si in 0 until ns) {
                                val fd = fdBuf[si]
                                for (j in 0 until nB) row[j] += t.at(fd + bl[j] + o.fOff, inv) - t.mu
                            }
                        }
                    } else if (qdg) {
                        // association by max: burst k was sent by one satellite, the one that fits best
                        val t = tab!![kk]
                        val inv = 1.0 / o.burst.binHz
                        for (j in 0 until nB) {
                            var m = 0.0
                            for (si in 0 until ns) { val dv = t.at(fdBuf[si] + bl[j] + o.fOff, inv); if (dv > m) m = dv }
                            row[j] += m
                        }
                    } else {
                        val foa = o.burst.foa - o.fOff; val tau2 = tau * tau
                        for (j in 0 until nB) {
                            var m = tau2
                            for (si in 0 until ns) { val r = foa - fdBuf[si] - bl[j]; val r2 = r * r; if (r2 < m) m = r2 }
                            row[j] -= m
                        }
                    }
                }
                System.arraycopy(row, 0, all, (gi * ng + gj) * nB, nB)
            }
            if (li == 0 && qdg) {
                coarse = FloatArray(ng * ng) { g ->
                    var m = Double.NEGATIVE_INFINITY
                    for (j in 0 until nB) m = max(m, all[g * nB + j])
                    m.toFloat()
                }
                coarseN = ng; coarseHalf = half
            }
            // ties (a saturated table gives a plateau): centre of the connected tied region around the best
            // point, not the first point met; a plateau over most of the grid carries no information
            val c = plateauCentre(all, ng, nB) ?: return null
            val latPrev = latC
            latC = latPrev + Math.toDegrees((-half + c[0] * step) / 6371e3)
            lonC += Math.toDegrees((-half + c[1] * step) / (6371e3 * cosLat))
            b = bl[0] + c[2] * bs; bestCost = c[3]
        }
        val q = if (qdg) bestCost / K else fitShare(use, h, latC, lonC, b, sinMask)
        return Result(latC, lonC, b, bestCost, q, coarse, coarseN, coarseHalf)
    }

    /**
     * QDG cost (sum over satellites, interpolated tables as the fine levels) on [n] x [n] points, +-[halfM]
     * around ([latC], [lonC]) at offset [b]: index gi * n + gj, gi north (from south), gj east (from west).
     */
    fun scoreMap(obs: List<Obs>, h: Double, latC: Double, lonC: Double, b: Double, halfM: Double, n: Int,
                 cancelled: () -> Boolean = { false }): FloatArray? {
        if (obs.isEmpty() || n < 2) return null
        val tabs = Array(obs.size) { table(obs[it].burst, 0) }
        val step = 2 * halfM / (n - 1)
        val cosLat = cos(Math.toRadians(latC))
        val buf = DoubleArray(PRED_MAX)
        val out = FloatArray(n * n)
        for (gi in 0 until n) {
            if (cancelled()) return null
            for (gj in 0 until n) {
                val lat = latC + Math.toDegrees((-halfM + gi * step) / 6371e3)
                val lon = lonC + Math.toDegrees((-halfM + gj * step) / (6371e3 * cosLat))
                val x = llh2ecef(lat, lon, h)
                val xn = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2])
                var cost = 0.0
                for (k in obs.indices) {
                    val o = obs[k]; val t = tabs[k]; val inv = 1.0 / o.burst.binHz
                    val np = predict(o, x, x[0] / xn, x[1] / xn, x[2] / xn, 0.0, buf)
                    if (o.burst.ch.size > 1) cost += bestHypothesis(t, inv, buf, np, b + o.fOff)
                    else for (i in 0 until np) cost += t.at(buf[i] + b + o.fOff, inv) - t.mu
                }
                out[gi * n + gj] = cost.toFloat()
            }
        }
        return out
    }

    /**
     * Burst frequencies (Hz from F_RA, before b and fOff) predicted at receiver [x] (ECEF; [ux], [uy], [uz] its
     * unit vector) for every satellite of [o] above [sinMask] and every candidate channel of the burst: channel
     * offset + Doppler at that channel's carrier. Written to [out] (prediction of candidate c of the i-th visible
     * satellite at i * nc + c, nc = number of candidates); returns the count.
     */
    internal fun predict(o: Obs, x: DoubleArray, ux: Double, uy: Double, uz: Double, sinMask: Double,
                         out: DoubleArray): Int {
        val pv = o.pv; val ch = o.burst.ch
        var n = 0; var s = 0
        while (s < pv.size) {
            val rx = pv[s] - x[0]; val ry = pv[s + 1] - x[1]; val rz = pv[s + 2] - x[2]
            val rho = sqrt(rx * rx + ry * ry + rz * rz)
            if ((rx * ux + ry * uy + rz * uz) / rho > sinMask) {
                if (n + ch.size > out.size) return n
                val rr = (rx * pv[s + 3] + ry * pv[s + 4] + rz * pv[s + 5]) / rho
                for (oc in ch) out[n++] = oc - (QdgCompress.F_RA + oc) / C * rr
            }
            s += 6
        }
        return n
    }

    /**
     * QDG term of a burst with several candidate channels: the best (satellite, channel) hypothesis only,
     * max over the predictions inside the burst's band of (table - mu), -mu when none is in band (the
     * value a one-channel burst gets out of band: at() = 0), so leaving the band is never rewarded. Summing all
     * hypotheses (as for the satellites of a one-channel burst) adds the wrong channel's score: on the
     * 2026-12-09 session (messaging on) the global QDG search peaked 80-120 km away at every solve.
     * [pred]: [np] predictions (Hz from F_RA), [off]: b + fOff.
     */
    private fun bestHypothesis(t: Table, inv: Double, pred: DoubleArray, np: Int, off: Double): Double {
        var best = Double.NEGATIVE_INFINITY
        for (i in 0 until np) {
            val f = pred[i] + off
            if (!t.inBand(f, inv)) continue
            val v = t.at(f, inv) - t.mu
            if (v > best) best = v
        }
        return if (best == Double.NEGATIVE_INFINITY) -t.mu else best
    }

    /**
     * Cost cube [all] (gi, gj, j) -> (gi, gj, j) centre (fractional indices) of the connected region of
     * cells tied with the maximum (6-neighbours), and the maximum. Null when that region covers more than
     * half of the cube (no information: no burst fits anywhere).
     */
    internal fun plateauCentre(all: DoubleArray, ng: Int, nB: Int): DoubleArray? {
        var best = Double.NEGATIVE_INFINITY; var ib = -1
        for (i in all.indices) if (all[i] > best) { best = all[i]; ib = i }
        if (ib < 0 || !best.isFinite()) return null
        val tol = 1e-9 * abs(best) + 1e-12
        val seen = BooleanArray(all.size)
        val stack = IntArray(all.size)
        var sp = 0; stack[sp++] = ib; seen[ib] = true
        var n = 0; var si = 0.0; var sj = 0.0; var sb = 0.0
        while (sp > 0) {
            val c = stack[--sp]
            val j = c % nB; val g = c / nB; val gi = g / ng; val gj = g % ng
            n++; si += gi; sj += gj; sb += j
            fun push(a: Int, bb: Int, cc: Int) {
                if (a < 0 || a >= ng || bb < 0 || bb >= ng || cc < 0 || cc >= nB) return
                val k = (a * ng + bb) * nB + cc
                if (!seen[k] && all[k] >= best - tol) { seen[k] = true; stack[sp++] = k }
            }
            push(gi - 1, gj, j); push(gi + 1, gj, j); push(gi, gj - 1, j); push(gi, gj + 1, j)
            push(gi, gj, j - 1); push(gi, gj, j + 1)
        }
        if (n > all.size / 2) return null
        return doubleArrayOf(si / n, sj / n, sb / n, best)
    }

    /** QDG cost at one point, table half-width [wHz] (diagnostics and tests). */
    internal fun qdgCost(obs: List<Obs>, h: Double, lat: Double, lon: Double, b: Double, wHz: Double,
                         sumOverSats: Boolean = true): Double {
        val w = (wHz / obs[0].burst.binHz).roundToInt()
        val x = llh2ecef(lat, lon, h)
        val xn = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2])
        var cost = 0.0
        val buf = DoubleArray(PRED_MAX)
        for (o in obs) {
            val t = table(o.burst, w)
            val inv = 1.0 / o.burst.binHz
            var m = 0.0
            val np = predict(o, x, x[0] / xn, x[1] / xn, x[2] / xn, 0.0, buf)
            if (sumOverSats && o.burst.ch.size > 1) { cost += bestHypothesis(t, inv, buf, np, b + o.fOff); continue }
            for (i in 0 until np) {
                val dv = t.at(buf[i] + b + o.fOff, inv)
                if (sumOverSats) cost += dv - t.mu else if (dv > m) m = dv
            }
            if (!sumOverSats) cost += m
        }
        return cost
    }

    /** Share of the two-step bursts within [tol] Hz of a satellite prediction at the fix. */
    private fun fitShare(use: List<Obs>, h: Double, lat: Double, lon: Double, b: Double, sinMask: Double,
                         tol: Double = 50.0): Double {
        val x = llh2ecef(lat, lon, h)
        val xn = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2])
        var ok = 0
        val buf = DoubleArray(PRED_MAX)
        for (o in use) {
            val np = predict(o, x, x[0] / xn, x[1] / xn, x[2] / xn, sinMask, buf)
            if ((0 until np).any { abs(o.burst.foa - buf[it] - b - o.fOff) < tol }) ok++
        }
        return ok.toDouble() / use.size
    }

    /**
     * The QDG and two-step fixes agree: within [maxKm] and [maxHz] of offset b. The QDG cost can have a second
     * peak far along the same parallel (2026-12-07: 1348 km, b -318 Hz against +20 Hz; app: ~1000 km for 5 min)
     * that the two-step method, on strong bursts only, does not pick: a QDG fix that disagrees is rejected.
     */
    fun consistent(qdg: Result, twoStep: Result, maxKm: Double = 50.0, maxHz: Double = 50.0): Boolean =
        horizErr(qdg.lat, qdg.lon, twoStep.lat, twoStep.lon) <= maxKm * 1e3 && abs(qdg.b - twoStep.b) <= maxHz

    /**
     * Peak of a score map [v] (n x n, gi north from south, gj east from west, +-[halfM] m around
     * ([latC], [lonC])), refined by a parabola through the neighbours on each axis: (lat, lon), or null
     * if the map has no finite value, no distinct peak (max - median < [minContrast] x (max - min): flat or
     * monotonic map) or its peak on the border (the true peak may be outside the map). Used to refine the QDG around the two-step fix when the global QDG
     * search is rejected (its own peak, in the right area).
     */
    fun mapPeak(v: FloatArray, n: Int, halfM: Double, latC: Double, lonC: Double, minContrast: Double = 0.2): DoubleArray? {
        var best = -1
        for (i in v.indices) if (v[i].isFinite() && (best < 0 || v[i] > v[best])) best = i
        if (best < 0) return null
        val gi = best / n; val gj = best % n
        if (gi == 0 || gj == 0 || gi == n - 1 || gj == n - 1) return null
        val fin = v.filter { it.isFinite() }.sorted()
        val range = (fin.last() - fin.first()).toDouble()
        if (range <= 0.0 || (fin.last() - fin[fin.size / 2]) < minContrast * range) return null
        fun at(i: Int, j: Int) = if (i in 0 until n && j in 0 until n && v[i * n + j].isFinite()) v[i * n + j].toDouble() else Double.NaN
        fun vertex(a: Double, b: Double, c: Double): Double {
            val d = a - 2 * b + c
            return if (a.isFinite() && c.isFinite() && d < 0) (0.5 * (a - c) / d).coerceIn(-0.5, 0.5) else 0.0
        }
        val di = vertex(at(gi - 1, gj), at(gi, gj), at(gi + 1, gj))
        val dj = vertex(at(gi, gj - 1), at(gi, gj), at(gi, gj + 1))
        val step = 2 * halfM / (n - 1)
        val dn = -halfM + (gi + di) * step; val de = -halfM + (gj + dj) * step
        return doubleArrayOf(latC + Math.toDegrees(dn / 6371e3), lonC + Math.toDegrees(de / (6371e3 * cos(Math.toRadians(latC)))))
    }

    /** Satellite states at time [t] for the satellites above [elMinDeg] seen from ([lat0], [lon0]). */
    fun states(tles: List<Tle>, t: Double, lat0: Double, lon0: Double, elMinDeg: Double = -20.0): DoubleArray {
        val x = llh2ecef(lat0, lon0, 0.0)
        val xn = sqrt(x[0] * x[0] + x[1] * x[1] + x[2] * x[2])
        val sinMin = sin(Math.toRadians(elMinDeg))
        val out = ArrayList<Double>()
        for (s in tles) {
            val e = runCatching { s.ecef(t) }.getOrNull() ?: continue
            val rx = e[0] - x[0]; val ry = e[1] - x[1]; val rz = e[2] - x[2]
            val rho = sqrt(rx * rx + ry * ry + rz * rz)
            if ((rx * x[0] + ry * x[1] + rz * x[2]) / (rho * xn) > sinMin) for (v in e) out += v
        }
        return out.toDoubleArray()
    }
}

/**
 * [rejectedKm]: the global QDG search was rejected, its peak disagreeing with the two-step fix by this distance
 * (null: accepted). The fix is then the QDG peak of the fine map around the two-step fix ([lat], [lon], b of
 * the two-step fix), or the rejected global fix when there is no fine map ([refined] false).
 */
data class QdgFix(val lat: Double, val lon: Double, val bHz: Double, val quality: Double, val errKm: Double?,
                  val rejectedKm: Double? = null, val refined: Boolean = false)
/**
 * Score map for the screen: [v] n x n (gi north from south, gj east from west), +-[halfKm] around its centre.
 * Markers in km from the centre: solution (fix) and GNSS reference (null without fix).
 * [latC], [lonC]: centre, kept in memory only for the desktop map overlay (never written to a file or log).
 */
class QdgMap(val n: Int, val halfKm: Double, val v: FloatArray, val fixDnKm: Double, val fixDeKm: Double,
             val refDnKm: Double?, val refDeKm: Double?, val latC: Double = Double.NaN, val lonC: Double = Double.NaN)
data class QdgPoint(val minutes: Double, val errQdgKm: Double?, val err2sKm: Double?)

data class QdgState(
    val running: Boolean = false,
    val tleSats: Int = 0,
    val tleAgeH: Double = Double.NaN,
    val tleMessage: String = "",
    val bursts: Int = 0,
    val spanS: Double = 0.0,
    val usedQdg: Int = 0,
    val used2s: Int = 0,
    val clockSource: String = "",
    val solving: Boolean = false,
    val solveMs: Long = 0,
    val qdg: QdgFix? = null,
    val twoStep: QdgFix? = null,
    val history: List<QdgPoint> = emptyList(),
    val mapCoarse: QdgMap? = null,
    val mapFine: QdgMap? = null,
    val hasRef: Boolean = false,
    val message: String = "",
    val messaging: Boolean = true,            // messaging channels used in this session
)

/** Real-time engine: collects simplex bursts from IridiumEngine, solves every SOLVE_S seconds. */
object IridiumQdg {
    // Supplemental GP (Celestrak, from the Iridium operator's ephemerides) first: with the public GP the Doppler
    // behaved as if the satellites were ~50 ms (~400 m) late along track (2026-12-06, 245 IRA frames against
    // the GNSS-calibrated TCXO: tau -45 +- 7 ms with GP, +8 +- 5 ms with SupGP). Public GP as fallback.
    private const val TLE_URL = "https://celestrak.org/NORAD/elements/supplemental/sup-gp.php?FILE=iridium&FORMAT=tle"
    private const val TLE_URL_GP = "https://celestrak.org/NORAD/elements/gp.php?GROUP=iridium-NEXT&FORMAT=tle"
    private const val TLE_FILE = "iridium-supgp.tle"
    private const val TLE_FILE_GP = "iridium-NEXT.tle"
    private const val TLE_MAX_AGE_H = 24.0
    private const val MIN_REFEREE = 30        // strong bursts for the two-step fix to reject a QDG fix
    private const val SOLVE_S = 30L
    private const val MIN_BURSTS = 40
    private const val MIN_SPAN_S = 60.0
    private const val MAX_BURSTS = 20000
    const val MAX_SOLVE = 1200
    private const val DEFAULT_LAT = 46.5    // search centre without GNSS fix (France), +-1200 km
    private const val DEFAULT_LON = 2.5
    private const val FINE_HALF_M = 15e3    // fine score map: +-15 km around the QDG fix, 41 x 41 points
    private const val FINE_N = 41
    private const val DRIFT_MIN_SPAN_S = 900.0   // TCXO drift correction from 15 min of bursts (~-40 Hz / 50 min seen)

    /** Folder of the TLE file (set by the platform before start). */
    @Volatile var dir: File? = null
    @Volatile private var heightM = -1.0
    /**
     * Use the 4 simplex messaging channels as well as the ring alert (2026-12-09). Read at [start]: one value
     * per session, written in the error log ("messaging") so that sessions can be compared.
     */
    @Volatile var messaging = true
    @Volatile private var sessionMessaging = true

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    // one thread at most for the heavy search: the demodulators keep the others
    @OptIn(kotlinx.coroutines.ExperimentalCoroutinesApi::class)
    private val solveDispatcher = Dispatchers.Default.limitedParallelism(1)
    private val _state = MutableStateFlow(QdgState())
    val state: StateFlow<QdgState> = _state.asStateFlow()

    // messaging: value of the session that accepted the burst (accepts and compress agree across a restart)
    private class Raw(val iq: FloatArray, val fs: Double, val fRf: Double, val t0: Double, val session: Int,
                      val messaging: Boolean)
    @Volatile private var input: Channel<Raw>? = null
    @Volatile private var session = 0
    private val jobs = ArrayList<Job>()
    private val bursts = ArrayList<QdgBurst>()
    @Volatile private var tles: List<Tle> = emptyList()
    private var t0Session = Double.NaN

    fun setHeight(h: Double) { heightM = h }

    /**
     * Carrier frequency (baseband Hz) of a QPSK burst, refined around [f0] Hz: the x^4 line over the burst
     * ([uw] = unique-word sample, from the preamble 2.56 ms before to 9 ms after: an IRA burst, not the next one),
     * maximised by golden-section search over +-15 Hz (the demodulator takes the x^4 FFT peak without
     * interpolation: ~9 Hz bins at 150 kS/s; main lobe of the 11.6 ms window +-22 Hz). NaN without UW.
     */
    fun fineFreqHz(iq: FloatArray, fs: Double, f0: Double, uw: Double): Double {
        if (!uw.isFinite()) return Double.NaN
        val n = iq.size / 2
        val a = max(0, (uw - 2.56e-3 * fs).toInt())
        val b = min(n, (uw + 9e-3 * fs).toInt())
        if (b - a < 64) return Double.NaN
        val m = b - a
        val xr = DoubleArray(m); val xi = DoubleArray(m)
        for (i in 0 until m) {
            val r = iq[2 * (a + i)].toDouble(); val q = iq[2 * (a + i) + 1].toDouble()
            val r2 = r * r - q * q; val q2 = 2 * r * q
            xr[i] = r2 * r2 - q2 * q2; xi[i] = 2 * r2 * q2
        }
        fun mag(f: Double): Double {                   // |sum x^4 exp(-j 2 pi 4 f i / fs)|^2, by rotation
            val w = -2 * Math.PI * 4 * f / fs
            val cr = cos(w); val ci = sin(w)
            var pr = 1.0; var pi = 0.0; var sr = 0.0; var si = 0.0
            for (i in 0 until m) {
                sr += xr[i] * pr - xi[i] * pi; si += xr[i] * pi + xi[i] * pr
                val t = pr * cr - pi * ci; pi = pr * ci + pi * cr; pr = t
                if (i and 1023 == 1023) { val h = hypot(pr, pi); pr /= h; pi /= h }
            }
            return sr * sr + si * si
        }
        var lo = f0 - 15.0; var hi = f0 + 15.0
        val g = (sqrt(5.0) - 1) / 2
        var c = hi - g * (hi - lo); var d = lo + g * (hi - lo)
        var fc = mag(c); var fd = mag(d)
        repeat(40) {
            if (fc > fd) { hi = d; d = c; fd = fc; c = hi - g * (hi - lo); fc = mag(c) }
            else { lo = c; c = d; fc = fd; d = lo + g * (hi - lo); fd = mag(d) }
        }
        return (lo + hi) / 2
    }

    // decoded IRA frames, for checking the solution offline (verif_ira.py): satellite number, beam,
    // position sent by the satellite, burst frequency. The pages (subscriber TMSI) are not written.
    private var iraOut: java.io.BufferedWriter? = null
    @Volatile var iraFile: File? = null
        private set
    /** True while decoded IRA frames are written (the extra frequency estimates are only computed then). */
    val iraLogging: Boolean get() = iraOut != null

    @Synchronized fun logIra(ira: IraPosition, freqHz: Double, snrDb: Double, wallMs: Long, bchErrors: Int,
                             clockOffS: Double, freqQdgHz: Double = Double.NaN, freqFineHz: Double = Double.NaN) {
        val w = iraOut ?: return
        if (!freqHz.isFinite()) return
        fun num(v: Double, f: String) = if (v.isFinite()) f.format(java.util.Locale.US, v) else "null"
        // x, y, z: raw IRA units (4 km), direction only (the IRA altitude is biased)
        val ok = runCatching {
            w.write("{\"wall_ms\":$wallMs,\"clock_off_s\":${num(clockOffS, "%.4f")}," +
                "\"sat\":${ira.satId},\"beam\":${ira.beamId},\"x\":${ira.xKm},\"y\":${ira.yKm},\"z\":${ira.zKm}," +
                "\"alt_km\":${ira.altKm},\"sv\":${ira.isSpaceVehicle},\"freq_hz\":${num(freqHz, "%.1f")}," +
                "\"freq_qdg_hz\":${num(freqQdgHz, "%.2f")},\"freq_fine_hz\":${num(freqFineHz, "%.2f")}," +
                "\"snr_db\":${num(snrDb, "%.1f")},\"bch_err\":$bchErrors}\n")
            w.flush()
        }.isSuccess
        if (!ok) { runCatching { w.close() }; iraOut = null }        // disk full / IO error: stop logging
    }

    // decoded IBC (broadcast, duplex band) frames: satellite, beam, burst frequency. Used offline to see which
    // satellites the broadcast channels add to the ring alerts (more satellites -> more geometry for the fix).
    private var ibcOut: java.io.BufferedWriter? = null

    @Synchronized fun logIbc(ibc: IbcInfo, freqHz: Double, snrDb: Double, wallMs: Long, bchErrors: Int, clockOffS: Double) {
        val w = ibcOut ?: return
        if (!freqHz.isFinite()) return
        fun num(v: Double, f: String) = if (v.isFinite()) f.format(java.util.Locale.US, v) else "null"
        val ok = runCatching {
            w.write("{\"wall_ms\":$wallMs,\"clock_off_s\":${num(clockOffS, "%.4f")}," +
                "\"sat\":${ibc.satId ?: "null"},\"beam\":${ibc.beamId ?: "null"},\"bc_type\":${ibc.bcType}," +
                "\"slot\":${ibc.slot ?: "null"},\"lbfc\":${ibc.iriTime ?: "null"},\"freq_hz\":${num(freqHz, "%.1f")}," +
                "\"snr_db\":${num(snrDb, "%.1f")},\"bch_err\":$bchErrors}\n")
            w.flush()
        }.isSuccess
        if (!ok) { runCatching { w.close() }; ibcOut = null }        // disk full / IO error: stop logging
    }

    // compressed simplex bursts, exactly what the solver gets, so that a session can be replayed offline with
    // another solver (experiments/261209_iridium_session): no position in this file. The GNSS reference goes
    // to prive/ref_*.jsonl (local subfolder, never to be shared) and the TLE used to tle_*.tle.
    // Own lock (not the object monitor): a slow flush never blocks start()/stop() called from the UI thread.
    // Lines may be out of time order (compression runs on several threads): the replay sorts by t.
    private val logLock = Any()
    private var burstOut: java.io.BufferedWriter? = null
    private var refOut: java.io.BufferedWriter? = null
    private var stamp: String? = null           // guarded by logLock, with the session it belongs to
    private var stampSession = -1

    /** One JSON line per compressed burst (frequencies in Hz from F_RA, t = system clock, unix s). */
    internal fun burstLine(b: QdgBurst, clockOffS: Double): String {
        fun num(v: Double, f: String) = if (v.isFinite()) f.format(java.util.Locale.US, v) else "null"
        val sb = StringBuilder(64 * 14 + 256)
        sb.append("{\"t\":").append(num(b.t, "%.4f")).append(",\"clock_off_s\":").append(num(clockOffS, "%.4f"))
            .append(",\"foa\":").append(num(b.foa, "%.2f")).append(",\"peak_db\":").append(num(b.peakDb, "%.2f"))
            .append(",\"bin_hz\":").append(num(b.binHz, "%.6f")).append(",\"k_peak\":").append(b.kPeak)
            .append(",\"k_lo\":").append(b.kLo).append(",\"k_hi\":").append(b.kHi).append(",\"ch\":[")
        b.ch.forEachIndexed { i, c -> if (i > 0) sb.append(','); sb.append(num(c, "%.3f")) }
        sb.append("],\"k\":[")
        b.k.forEachIndexed { i, k -> if (i > 0) sb.append(','); sb.append(k) }
        sb.append("],\"v\":[")
        b.v.forEachIndexed { i, v -> if (i > 0) sb.append(','); sb.append(num(v.toDouble(), "%.4g")) }
        return sb.append("]}\n").toString()
    }

    private fun logBurst(ses: Int, b: QdgBurst, clockOffS: Double) {
        synchronized(logLock) {
            if (ses != stampSession) return
            val w = burstOut ?: return
            val ok = runCatching { w.write(burstLine(b, clockOffS)); w.flush() }.isSuccess
            if (!ok) { runCatching { w.close() }; burstOut = null }      // disk full / IO error: stop logging
        }
    }

    /** GNSS reference at each solve (local only: this file holds the receiver position). */
    private fun logRef(ses: Int, wallMs: Long, p: PvtSolution, h: Double, clockOffS: Double) {
        synchronized(logLock) {
            if (ses != stampSession) return
            val w = refOut ?: return
            fun num(v: Double, f: String) = if (v.isFinite()) f.format(java.util.Locale.US, v) else "null"
            val ok = runCatching {
                w.write("{\"wall_ms\":$wallMs,\"stat\":${p.stat},\"lat\":${num(p.latDeg, "%.7f")}," +
                    "\"lon\":${num(p.lonDeg, "%.7f")},\"h_gnss\":${num(p.heightM, "%.1f")},\"h_used\":${num(h, "%.1f")}," +
                    "\"clock_off_s\":${num(clockOffS, "%.4f")},\"messaging\":$sessionMessaging}\n")
                w.flush()
            }.isSuccess
            if (!ok) { runCatching { w.close() }; refOut = null }
        }
    }

    /**
     * Copy of the TLE text the session starts with (SupGP is overwritten every day and not archived by
     * Celestrak). Written once per session: a later reloadTle() does not replace it (the first solves used it).
     */
    private fun saveSessionTle(ses: Int, text: String) {
        synchronized(logLock) {
            if (ses != stampSession) return
            val d = dir ?: return
            val s = stamp ?: return
            val f = File(d, "tle_$s.tle")
            if (!f.exists()) runCatching { f.writeText(text) }
        }
    }

    // one line per solution (every SOLVE_S s): error of the QDG and two-step fixes against the GNSS fix, in km
    // (north, east, horizontal), for the accuracy over a long session (experiments/261205_geoloc_qdg/qdg_err.py).
    // Only differences are written, never a position. The solution uses all the bursts since the start (up to
    // MAX_BURSTS), so the error is the error after span_s of integration.
    private var errOut: java.io.BufferedWriter? = null
    @Volatile var errFile: File? = null
        private set

    /** One JSON line of the error log; null fields when there is no fix or no GNSS reference. */
    internal fun errLine(wallMs: Long, spanS: Double, bursts: Int, usedQdg: Int, used2s: Int, iridiumTime: Boolean,
                         gnss: PvtSolution?, qdg: QdgFix?, twoStep: QdgFix?, driftHz: Double = Double.NaN): String {
        fun num(v: Double?, f: String) = if (v != null && v.isFinite()) f.format(java.util.Locale.US, v) else "null"
        fun part(p: String, x: QdgFix?): String {
            val g = gnss?.takeIf { it.hasFix }
            val dn = if (x != null && g != null) Math.toRadians(x.lat - g.latDeg) * 6371.0 else null
            val de = if (x != null && g != null)
                Math.toRadians((x.lon - g.lonDeg + 540.0) % 360.0 - 180.0) * 6371.0 * cos(Math.toRadians(g.latDeg)) else null
            return "\"${p}_err_km\":${num(x?.errKm, "%.3f")},\"${p}_dn_km\":${num(dn, "%.3f")}," +
                "\"${p}_de_km\":${num(de, "%.3f")},\"${p}_b_hz\":${num(x?.bHz, "%.1f")},\"${p}_quality\":${num(x?.quality, "%.3f")}"
        }
        return "{\"wall_ms\":$wallMs,\"span_s\":${num(spanS, "%.0f")},\"bursts\":$bursts,\"used_qdg\":$usedQdg," +
            "\"used_2s\":$used2s,\"iridium_time\":$iridiumTime,\"gnss_stat\":${gnss?.stat ?: "null"}," +
            "\"drift_pp_hz\":${num(driftHz, "%.1f")},\"messaging\":$sessionMessaging," +
            part("qdg", qdg) + ",\"qdg_rejected_km\":${num(qdg?.rejectedKm, "%.1f")},\"qdg_refined\":${qdg?.refined ?: "null"}," +
            part("s2", twoStep) + "}\n"
    }

    @Synchronized private fun logErr(ses: Int, line: String) {
        if (ses != session) return
        val w = errOut ?: return
        val ok = runCatching { w.write(line); w.flush() }.isSuccess
        if (!ok) { runCatching { w.close() }; errOut = null }        // disk full / IO error: stop logging
    }

    @Synchronized fun start() {
        stop()
        sessionMessaging = messaging
        session++
        // one stamp for all the files of the session (pairing offline)
        val s = java.text.SimpleDateFormat("yyyyMMdd_HHmmss", java.util.Locale.US).format(java.util.Date())
        errFile = null
        errOut = dir?.let { d ->
            runCatching {
                d.mkdirs()
                val f = File(d, "qdg_err_$s.jsonl")
                f.bufferedWriter().also { errFile = f }
            }.getOrNull()
        }
        iraOut = dir?.let { d ->
            runCatching {
                d.mkdirs()
                val f = File(d, "ira_$s.jsonl")
                iraFile = f
                f.bufferedWriter()
            }.getOrNull()
        }
        ibcOut = dir?.let { d ->
            runCatching {
                File(d, "ibc_$s.jsonl")
                    .bufferedWriter()
            }.getOrNull()
        }
        synchronized(logLock) {
            stamp = s
            stampSession = session
            burstOut = dir?.let { d -> runCatching { File(d, "burst_$s.jsonl").bufferedWriter() }.getOrNull() }
            refOut = dir?.let { d ->
                runCatching { File(d, "prive").also { it.mkdirs() }.let { File(it, "ref_$s.jsonl") }.bufferedWriter() }.getOrNull() }
        }
        synchronized(bursts) { bursts.clear() }
        t0Session = Double.NaN
        _state.value = QdgState(running = true, message = "Chargement des orbites (TLE)…", messaging = sessionMessaging)
        val ch = Channel<Raw>(256)
        input = ch
        val ses = session
        jobs += scope.launch { loadTle(force = false, ses = ses) }
        jobs += scope.launch { for (r in ch) addRaw(r) }
        jobs += scope.launch { solveLoop() }
    }

    @Synchronized fun stop() {
        runCatching { iraOut?.close() }; iraOut = null
        runCatching { ibcOut?.close() }; ibcOut = null
        runCatching { errOut?.close() }; errOut = null
        synchronized(logLock) {
            runCatching { burstOut?.close() }; burstOut = null
            runCatching { refOut?.close() }; refOut = null
            stamp = null; stampSession = -1
        }
        input?.close(); input = null
        jobs.forEach { it.cancel() }; jobs.clear()
        _state.update { it.copy(running = false, solving = false) }
    }

    fun reloadTle() { val ses = session; scope.launch { loadTle(force = true, ses = ses) } }

    /** Called by the detector for every extracted burst; keeps those of the simplex channels in use. */
    fun offer(iq: FloatArray, fs: Double, fRf: Double, wallMs: Long) {
        val m = sessionMessaging
        if (!QdgCompress.accepts(fRf, m)) return
        input?.trySend(Raw(iq, fs, fRf, wallMs / 1000.0, session, m))
    }

    private fun addRaw(r: Raw) {
        val b = runCatching { QdgCompress.compress(r.iq, r.fs, r.fRf, r.t0, r.messaging) }.getOrNull() ?: return
        synchronized(bursts) {
            if (r.session != session) return                      // burst of a previous session
            bursts += b
            if (bursts.size > MAX_BURSTS) bursts.removeAt(0)
            if (t0Session.isNaN()) t0Session = b.t
            _state.update { it.copy(bursts = bursts.size, spanS = b.t - t0Session) }
        }
        logBurst(r.session, b, IridiumEngine.state.value.clockOffsetMedianS)
    }

    private suspend fun loadTle(force: Boolean, ses: Int) {
        // SupGP and the public GP fallback live in separate files: a GP file is never taken for SupGP, and while
        // only GP is cached the SupGP download is retried at every start
        val f = dir?.let { File(it, TLE_FILE) }
        val fGp = dir?.let { File(it, TLE_FILE_GP) }
        fun age(x: File?) = x?.takeIf { it.exists() }?.let { (System.currentTimeMillis() - it.lastModified()) / 3.6e6 }
        val ageH = age(f)
        val GP_WARN = "TLE publics (GP) : ~400 m d'erreur le long de la trace, SupGP indisponibles"
        var msg = ""
        var text: String? = null
        var age = Double.NaN
        if (force || ageH == null || ageH > TLE_MAX_AGE_H) {
            fun fetch(url: String): String? = runCatching {
                val c = URL(url).openConnection() as HttpURLConnection
                c.connectTimeout = 15000; c.readTimeout = 20000
                c.setRequestProperty("User-Agent", "EliseSDR")
                c.inputStream.bufferedReader().use { it.readText() }
            }.getOrNull()?.takeIf { Tle.parseAll(it).size >= 10 }
            fun save(to: File?, t: String) = runCatching {
                to?.parentFile?.mkdirs()
                val tmp = to?.let { File(it.path + ".tmp") }
                tmp?.writeText(t); if (tmp != null && !tmp.renameTo(to)) { to.writeText(t); tmp.delete() }
            }
            val sup = withContext(Dispatchers.IO) { fetch(TLE_URL) }
            if (sup != null) {
                save(f, sup); text = sup; age = 0.0
                msg = "TLE téléchargés (Celestrak, opérateur, SupGP)"
            } else if (ageH != null) {
                msg = "SupGP non téléchargés : anciens SupGP utilisés"
            } else {
                val gp = withContext(Dispatchers.IO) { fetch(TLE_URL_GP) }
                if (gp != null) { save(fGp, gp); text = gp; age = 0.0; msg = "Téléchargés : $GP_WARN" }
            }
        }
        if (text == null && f != null && f.exists()) { text = runCatching { f.readText() }.getOrNull(); age = ageH ?: Double.NaN }
        if (text == null && fGp != null && fGp.exists()) {
            text = runCatching { fGp.readText() }.getOrNull(); age = age(fGp) ?: Double.NaN
            if (msg.isEmpty() || !msg.contains("GP)")) msg = GP_WARN
        }
        if (text == null && msg.isEmpty()) msg = "Pas de TLE : connexion internet nécessaire une fois"
        val list = text?.let { Tle.parseAll(it) } ?: emptyList()
        tles = list
        if (list.isNotEmpty()) text?.let { saveSessionTle(ses, it) }
        if (age.isFinite() && age > 7 * 24) msg += " — TLE de plus de 7 jours : erreur de plusieurs km possible"
        _state.update { it.copy(tleSats = list.size, tleAgeH = age, tleMessage = msg,
            message = if (list.isEmpty()) msg else it.message.takeUnless { m -> m.startsWith("Chargement") } ?: "") }
    }

    private suspend fun solveLoop() {
        var drift: QdgSolver.Drift? = null                 // TCXO drift profile from the previous solve
        while (currentCoroutineContext().isActive) {
            delay(SOLVE_S * 1000)
            val tl = tles
            val ses = session                                          // a late solve must not log into the next session
            val snap = synchronized(bursts) { bursts.toList() }
            val span = if (snap.size > 1) snap.last().t - snap.first().t else 0.0
            if (tl.isEmpty()) continue
            if (snap.size < MIN_BURSTS || span < MIN_SPAN_S) {
                _state.update { it.copy(message = "En attente : ${snap.size} salves simplex sur %.0f s (il en faut $MIN_BURSTS sur ${MIN_SPAN_S.toInt()} s)".format(span)) }
                continue
            }
            _state.update { it.copy(solving = true) }
            val t0 = System.currentTimeMillis()
            // time: Iridium time (IBC frames) when available, else the system clock
            val ir = IridiumEngine.state.value
            val off = ir.clockOffsetMedianS
            // off = system clock - Iridium transmit time (clock error + propagation): t - off is the transmit
            // time, when the satellite state is wanted
            val corr = if (off.isFinite()) -off else 0.0
            val clock = if (off.isFinite()) "temps Iridium (IBC), correction %+.0f ms".format(corr * 1e3) else "horloge du PC (pas encore de trame IBC)"
            val pvt = ReceiverEngine.state.value.pvt?.takeIf { it.stat != 0 }
            val lat0 = pvt?.let { Math.round(it.latDeg / 5.0) * 5.0 } ?: DEFAULT_LAT
            val lon0 = pvt?.let { Math.round(it.lonDeg / 5.0) * 5.0 } ?: DEFAULT_LON
            val h = when { heightM >= 0 -> heightM; pvt != null -> pvt.heightM; else -> 200.0 }
            pvt?.let { logRef(ses, t0, it, h, off) }
            fun pick(src: List<QdgBurst>): List<QdgBurst> =
                if (src.size <= MAX_SOLVE) src else List(MAX_SOLVE) { src[(it.toLong() * src.size / MAX_SOLVE).toInt()] }
            val qdgB = pick(snap)
            val twoB = pick(snap.filter { it.peakDb > QdgSolver.THR2_DB })
            val dr = drift?.takeIf { span >= DRIFT_MIN_SPAN_S }
            fun obs(l: List<QdgBurst>) = l.map { QdgSolver.Obs(it, QdgSolver.states(tl, it.t + corr, lat0, lon0), dr?.at(it.t) ?: 0.0) }
            val job = currentCoroutineContext()[Job]
            val cancelled = { job?.isActive == false }
            val obsQ = withContext(solveDispatcher) { obs(qdgB) }
            val r1 = withContext(solveDispatcher) {
                runCatching { QdgSolver.solve(obsQ, h, lat0, lon0, qdg = true, cancelled = cancelled) }.getOrNull() }
            val obs2 = withContext(solveDispatcher) { obs(twoB) }
            val r2 = withContext(solveDispatcher) {
                runCatching { QdgSolver.solve(obs2, h, lat0, lon0, qdg = false, cancelled = cancelled) }.getOrNull() }
            // drift profile for the next solve, at the two-step fix (FOA of the strong bursts): only once the
            // window is long enough for the TCXO to drift more than the burst frequency noise
            // the last valid profile is kept when a new one cannot be estimated (no jump of the fix for one solve)
            if (r2 != null && span >= DRIFT_MIN_SPAN_S)
                runCatching { QdgSolver.drift(obs2, h, r2.lat, r2.lon, r2.b) }.getOrNull()?.let { drift = it }
            // a QDG fix on a secondary peak (far from the two-step fix, other b) is rejected; the fine map is
            // then drawn around the two-step fix. The two-step fix is the referee only on enough strong bursts
            // (with a few it can be anywhere and would reject a good QDG fix)
            val rejected = r1 != null && r2 != null && twoB.size >= MIN_REFEREE && !QdgSolver.consistent(r1, r2)
            val fc = if (rejected) r2 else r1
            val fine = fc?.let { r ->
                withContext(solveDispatcher) {
                    runCatching { QdgSolver.scoreMap(obsQ, h, r.lat, r.lon, r.b, FINE_HALF_M, FINE_N, cancelled) }.getOrNull() }
            }
            if (!currentCoroutineContext().isActive) return            // stopped meanwhile: no stale result
            fun fix(r: QdgSolver.Result?) = r?.let {
                QdgFix(it.lat, it.lon, it.b, it.quality, pvt?.let { p -> QdgSolver.horizErr(it.lat, it.lon, p.latDeg, p.lonDeg) / 1e3 })
            }
            val f1 = fix(r1)?.let { f ->
                if (!rejected) return@let f
                val dKm = QdgSolver.horizErr(r1!!.lat, r1.lon, r2!!.lat, r2.lon) / 1e3
                // QDG refined in the right area: peak of its cost on the fine map around the two-step fix
                val pk = fine?.let { QdgSolver.mapPeak(it, FINE_N, FINE_HALF_M, r2.lat, r2.lon) }
                if (pk == null) f.copy(rejectedKm = dKm)
                else QdgFix(pk[0], pk[1], r2.b, Double.NaN,                 // quality of r1 would be the false peak's
                    pvt?.let { p -> QdgSolver.horizErr(pk[0], pk[1], p.latDeg, p.lonDeg) / 1e3 }, dKm, refined = true)
            }
            val f2 = fix(r2)
            // km offsets from a map centre, on the solver's local grid (north, east)
            fun dne(lat: Double, lon: Double, latC: Double, lonC: Double) = Pair(
                Math.toRadians(lat - latC) * 6371.0, Math.toRadians(lon - lonC) * 6371.0 * cos(Math.toRadians(latC)))
            val mapC = r1?.coarse?.let { v ->
                val f = dne(r1.lat, r1.lon, lat0, lon0)
                val rf = pvt?.let { dne(it.latDeg, it.lonDeg, lat0, lon0) }
                QdgMap(r1.coarseN, r1.coarseHalf / 1e3, v, f.first, f.second, rf?.first, rf?.second, lat0, lon0)
            }
            val mapF = fine?.let { v ->
                val rf = pvt?.let { dne(it.latDeg, it.lonDeg, fc!!.lat, fc.lon) }
                QdgMap(FINE_N, FINE_HALF_M / 1e3, v, 0.0, 0.0, rf?.first, rf?.second, fc!!.lat, fc.lon)
            }
            val pt = QdgPoint(span / 60.0, f1?.errKm, f2?.errKm)
            _state.update {
                it.copy(solving = false, solveMs = System.currentTimeMillis() - t0, qdg = f1, twoStep = f2,
                    usedQdg = qdgB.size, used2s = twoB.size, clockSource = clock, hasRef = pvt != null,
                    history = (it.history + pt).takeLast(240), mapCoarse = mapC, mapFine = mapF, message = "")
            }
            logErr(ses, errLine(System.currentTimeMillis(), span, snap.size, qdgB.size, twoB.size, off.isFinite(), pvt, f1, f2,
                dr?.span ?: Double.NaN))
        }
    }
}
