// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.ln
import kotlin.math.roundToInt
import kotlin.math.sin
import kotlin.math.sqrt

/**
 * Result of demodulating one Iridium burst.
 * DQPSK demodulation + framing + BCH decoding of the public channels (IRA / IBC / LCW).
 * Voice payloads (AMBE) are counted but NOT decoded — codec is patented.
 */
data class DemodResult(
    val ok: Boolean,
    val nSym: Int = 0,
    val freqOffHz: Double = 0.0,
    val evmPct: Double = 0.0,
    val snrDb: Double = 0.0,
    val preambleSym: Int = 0,
    val direction: String = "",
    val syncHex: String = "",
    val bits: String = "",
    val constellation: List<Pair<Float, Float>> = emptyList(),
    val message: String = "",

    val frameKind: String = "",
    val bcHex: String = "",
    val bcOk: Boolean = false,
    val lcwHex: String = "",
    val lcwOk: Boolean = false,
    val satId: Int? = null,
    val beamId: Int? = null,
    val text: String = "",
    val voiceFrames: Int = 0,

    // Extended frame parsing (IRA / IBC / LCW / voice)
    val msgType: IridiumMsgType = IridiumMsgType.UNKNOWN,
    val ira: IraPosition? = null,
    val ibc: IbcInfo? = null,
    val lcw: LcwInfo? = null,
    val ambeFrames: List<AmbeFrame> = emptyList(),
    val iriTimeUtcMs: Long? = null,
    /** Bits corrected by BCH in the ECC blocks, -1 = not applicable. */
    val bchErrors: Int = -1,
    /** Full parsing result (ITL, IDA, IMS, IAQ, uplink, toolkit error). */
    val frame: ParsedFrame? = null,
    /** Position of the first unique-word symbol in the input samples (fractional), NaN if none. */
    val uwSample: Double = Double.NaN,
    /** Absolute burst frequency (input centre + estimated offset), NaN if the centre is unknown. */
    val freqHz: Double = Double.NaN,
    /** Start of another unique word after this frame (back-to-back burst), NaN if none. */
    val nextUwSample: Double = Double.NaN,
)

/**
 * Iridium BCH(31,21), g(x) = x^10 + x^7 + x^5 + x^4 + x^2 + x + 1 (1207, iridium-toolkit
 * ringalert_bch_poly), MSB first. Corrects up to 2 bit errors.
 */
object IridiumBch {
    private const val G = 1207
    private const val N = 31

    private val syndromes: HashMap<Int, Int> by lazy {
        val m = HashMap<Int, Int>(1 + N + N * (N - 1) / 2)
        m[0] = 0
        for (i in 0 until N) m[syndrome(1 shl i)] = 1 shl i
        for (i in 0 until N) for (j in i + 1 until N)
            m[syndrome((1 shl i) or (1 shl j))] = (1 shl i) or (1 shl j)
        m
    }

    /** Remainder of the 31-bit word by g(x): full division, bits 30 down to 10 (21 steps). */
    fun syndrome(word: Int): Int {
        var w = word
        for (i in N - 1 downTo 10)
            if ((w ushr i) and 1 == 1) w = w xor (G shl (i - 10))
        return w and 0x3FF
    }

    /** Error pattern of [word] (0 if it is a codeword), or null if >2 errors. */
    fun errorPattern(word: Int): Int? = syndromes[syndrome(word)]

    /** Number of bit errors corrected in [word] (0..2), or null if >2 errors. */
    fun errors(word: Int): Int? = errorPattern(word)?.let { Integer.bitCount(it) }

    /** Returns the 21 information bits, or null if >2 errors. */
    fun decode(word: Int): Int? {
        val e = errorPattern(word) ?: return null
        return (word xor e) ushr 10
    }
}

/** Iridium DQPSK demodulator. Symbol rate 25 kbaud. */
object IridiumDemod {
    const val SYM_RATE = 25000.0

    // Unique words as absolute phases (cumulated differential symbols, relative to the
    // preamble), from iridium-toolkit bitsparser.py (UW_DOWNLINK / UW_UPLINK / NXT_UW_*).
    private val UWS = listOf(
        "downlink" to intArrayOf(0, 2, 2, 2, 2, 0, 0, 0, 2, 0, 0, 2),
        "uplink" to intArrayOf(2, 2, 0, 0, 0, 2, 0, 0, 2, 0, 2, 2),
        "downlink NEXT" to intArrayOf(2, 2, 0, 2, 2, 0, 2, 0, 2, 0, 2, 2),
        "uplink NEXT" to intArrayOf(0, 2, 0, 0, 0, 0, 0, 0, 2, 0, 2, 0),
    )

    /**
     * Demodulates every burst of [iq]. Bursts sent back to back on the same frequency (TDMA
     * slots, 0.1 ms guard, joined by the RRC tails) are extracted together: after each frame,
     * another unique word further on starts the next one, demodulated from its own preamble.
     */
    fun demodAll(iq: FloatArray, fs: Double, centerHz: Double = Double.NaN, maxOffHz: Double = 5e3): List<DemodResult> {
        val n = iq.size / 2
        val sps = fs / SYM_RATE
        val out = ArrayList<DemodResult>()
        var start = 0
        while (out.size < 6 && n - start > 40 * sps) {
            var d = demod(iq.copyOfRange(2 * start, 2 * n), fs, centerHz, maxOffHz)
            val next = d.nextUwSample
            if (!next.isNaN()) {
                // again without the next burst, so that it does not bias timing and frequency
                val end = start + (next - 14 * sps).toInt()
                val d1 = demod(iq.copyOfRange(2 * start, 2 * end), fs, centerHz, maxOffHz)
                if (d1.frame != null && d1.frame.msgType != IridiumMsgType.UNKNOWN) d = d1
            }
            out.add(d.copy(uwSample = d.uwSample + start, nextUwSample = Double.NaN))
            if (next.isNaN()) break
            start += maxOf(1, (next - 14 * sps).toInt())             // inside the next preamble
        }
        return out
    }

    /**
     * [centerHz]: absolute frequency of the input centre (NaN: unknown, no frequency classes);
     * [maxOffHz]: largest carrier offset searched from the centre.
     */
    fun demod(iq: FloatArray, fs: Double, centerHz: Double = Double.NaN, maxOffHz: Double = 18e3): DemodResult {
        val n = iq.size / 2
        val sps = (fs / SYM_RATE)
        val isps = sps.roundToInt()
        if (isps < 2 || n < 20 * isps) return DemodResult(false, message = "Burst too short")

        val re = DoubleArray(n) { iq[2 * it].toDouble() }
        val im = DoubleArray(n) { iq[2 * it + 1].toDouble() }

        val env = DoubleArray(n) { hypot(re[it], im[it]) }
        val peak = env.max()
        if (peak < 1e-6) return DemodResult(false, message = "No signal in grab")
        val thr = 0.4 * peak
        var a = 0; while (a < n && env[a] < thr) a++
        var b = n - 1; while (b > a && env[b] < thr) b--
        b = minOf(n - 1, b + 3 * isps)            // keep the last symbols (RRC tail below the threshold)
        if (b - a < 20 * isps) return DemodResult(false, message = "Burst envelope too short")

        val noise = (env.take(a).takeIf { it.size > 8 }?.let { rms(it) } ?: (0.1 * peak))
        val sig = rms(env.toList().subList(a, b + 1))
        val snr = 20.0 * log10(sig / (noise + 1e-9))

        val m = b - a + 1
        // carrier from the preamble (unmodulated, constant phase): spectrum of its first symbols.
        // Not from the whole burst: some payloads are tones (sync frames: f0 - 6.25 kHz) and the
        // symbol-rate lines of x^4 (f0 +- 6.25 kHz) can exceed the carrier line.
        val np = minOf(m / 4, 14 * isps)
        val nfp = 2048
        val pr0 = DoubleArray(nfp); val pi0 = DoubleArray(nfp)
        for (i in 0 until np) { pr0[i] = re[a + i]; pi0[i] = im[a + i] }
        fft(pr0, pi0, false)
        val kl = minOf(nfp / 2 - 1, (maxOffHz / fs * nfp).toInt())
        var kp = 0; var pp = -1.0
        for (kk in -kl..kl) { val k = (kk + nfp) % nfp; val p = pr0[k] * pr0[k] + pi0[k] * pi0[k]; if (p > pp) { pp = p; kp = kk } }
        val fPre = kp * fs / nfp
        // refinement: carrier line of x^4 over the whole burst, within +-1.5 kHz of the preamble's
        val nf = nextPow2(m)
        val fr = DoubleArray(nf); val fi = DoubleArray(nf)
        for (i in 0 until m) {
            var xr = re[a + i]; var xi = im[a + i]
            var pr = xr; var pi = xi
            repeat(3) { val t = pr * xr - pi * xi; pi = pr * xi + pi * xr; pr = t }
            fr[i] = pr; fi[i] = pi
        }
        fft(fr, fi, false)
        val k0 = (4 * fPre / fs * nf).toInt(); val kw = (4 * 1500.0 / fs * nf).toInt() + 1
        var kmax = k0; var pmax = -1.0
        for (kk in k0 - kw..k0 + kw) {
            val k = ((kk % nf) + nf) % nf
            val p = fr[k] * fr[k] + fi[k] * fi[k]; if (p > pmax) { pmax = p; kmax = kk }
        }
        val freqOff = kmax.toDouble() / nf * fs / 4.0

        val h = rrc(0.4, 6, sps)
        val dr = DoubleArray(m); val di = DoubleArray(m)
        for (i in 0 until m) {
            val ph = -2.0 * PI * freqOff * (a + i) / fs
            val c = cos(ph); val s = sin(ph)
            dr[i] = re[a + i] * c - im[a + i] * s
            di[i] = re[a + i] * s + im[a + i] * c
        }
        val mr = conv(dr, h); val mi = conv(di, h)

        // symbol timing: sps is generally not an integer (fs / 25 kbaud), so the symbols are
        // read at off + j * sps by linear interpolation, off chosen for the maximum energy
        fun at(x: DoubleArray, t: Double): Double {
            val k = t.toInt(); val u = t - k
            return if (k + 1 < m) x[k] * (1 - u) + x[k + 1] * u else x[minOf(k, m - 1)]
        }
        var off = 0.0; var be = -1.0
        for (o in 0 until 4 * isps) {                       // quarter-sample steps over one symbol
            val t0 = o / 4.0
            var e = 0.0; var c = 0
            var t = t0
            while (t <= m - 1) { val xr = at(mr, t); val xi = at(mi, t); e += xr * xr + xi * xi; c++; t = t0 + c * sps }
            if (c > 0 && e / c > be) { be = e / c; off = t0 }
        }
        val sr = ArrayList<Double>(); val si = ArrayList<Double>()
        var ts = off
        while (ts <= m - 1) { sr.add(at(mr, ts)); si.add(at(mi, ts)); ts = off + sr.size * sps }
        val nsym = sr.size
        if (nsym < 16) return DemodResult(false, message = "Too few symbols")

        val amp = (0 until nsym).sumOf { hypot(sr[it], si[it]) } / nsym
        val cons = ArrayList<Pair<Float, Float>>(nsym)
        var evmAcc = 0.0
        for (j in 0 until nsym) {
            val x = sr[j] / amp; val y = si[j] / amp
            cons.add(x.toFloat() to y.toFloat())
            val ix = if (x >= 0) 0.70710678 else -0.70710678
            val iy = if (y >= 0) 0.70710678 else -0.70710678
            evmAcc += (x - ix) * (x - ix) + (y - iy) * (y - iy)
        }
        val evm = sqrt(evmAcc / nsym) * 100.0

        val sym = IntArray(nsym - 1)
        for (j in 1 until nsym) {
            val pr = sr[j] * sr[j - 1] + si[j] * si[j - 1]
            val pi = si[j] * sr[j - 1] - sr[j] * si[j - 1]
            sym[j - 1] = (((atan2(pi, pr) / (PI / 2)).roundToInt()) % 4 + 4) % 4
        }

        var pre = 0; while (pre < sym.size && sym[pre] == sym[0]) pre++

        // The spectrum of the MAX2771 may be mirrored: that swaps the differential symbols
        // 1 and 3. Decode both ways and keep the one that gives a valid frame.
        val absFreq = centerHz + freqOff
        val f1 = frame(sym, absFreq)
        val f2 = frame(IntArray(sym.size) { (4 - sym[it]) % 4 }, absFreq)
        val best = if (f2.score > f1.score) f2 else f1
        val parsed = best.parsed
        var txt = ""
        parsed.ira?.let { p ->
            val posLabel = if (p.isSpaceVehicle) "SV" else "beam"
            txt = "IRA $posLabel sat=${p.satId} beam=${p.beamId} " +
                  "(%+.2f, %+.2f) alt=${p.altKm}km".format(p.lat, p.lon) +
                  p.pages.joinToString("") { " PAGE(tmsi:%08x msc:%02d)".format(it.tmsi, it.mscId) }
        }
        parsed.ibc?.let { b ->
            txt = "IBC bc_type=${b.bcType}" + (b.satId?.let { " sat=$it beam=${b.beamId}" } ?: "") +
                  (b.iriTime?.let { " lbfc=$it" } ?: "")
        }
        parsed.itl?.let { txt = "ITL V${it.version} P${it.plane ?: "-"} ${it.sat} ${it.mt}" }
        parsed.ida?.let { txt = "IDA ctr=${it.ctr} len=${it.len}${if (it.cont) " cont" else ""} CRC ${if (it.crcOk) "ok" else "bad"}" }
        parsed.ims?.let { m ->       // no message content here (shown only on request, Messages)
            txt = "IMS ${parsed.frameKind}" + (m.ric?.let { " ric=$it seq=${m.seq}" } ?: "") +
                  ((m.ascii ?: m.bcd)?.let { " (${m.chars?.size ?: it.length} chars)" } ?: "")
        }
        parsed.iaq?.let { txt = "IAQ rid=${it.rid} CRC ${if (it.crcOk) "ok" else "bad"}" }
        parsed.lcw?.let { if (txt.isEmpty()) txt = "LCW ${parsed.frameKind} ${it.tag}: ${it.content}" }
        val iriTime = parsed.ibc?.iriTime?.let { IridiumFrameParser.lbfcToUtcMs(it) }

        val bitsHex = symHex(sym.copyOfRange(0, minOf(sym.size, 48)))
        return DemodResult(
            ok = true, nSym = nsym, freqOffHz = freqOff, evmPct = evm, snrDb = snr,
            preambleSym = pre, direction = best.dir, syncHex = best.syncHex, bits = bitsHex,
            constellation = cons,
            message = "%d symbols, EVM %.0f%%, SNR %.0f dB, %s".format(nsym, evm, snr, parsed.frameKind),
            frameKind = parsed.frameKind, bcHex = parsed.bcHex, bcOk = parsed.ibc != null,
            lcwHex = parsed.lcwHex, lcwOk = parsed.lcw != null,
            satId = parsed.ira?.satId ?: parsed.ibc?.satId, beamId = parsed.ira?.beamId ?: parsed.ibc?.beamId,
            text = txt, voiceFrames = parsed.ambeFrames.size,
            msgType = parsed.msgType, ira = parsed.ira, ibc = parsed.ibc,
            lcw = parsed.lcw, ambeFrames = parsed.ambeFrames, iriTimeUtcMs = iriTime,
            bchErrors = parsed.bchErrors, frame = parsed,
            uwSample = if (best.uwFound) a + off + (best.uwStart + 1) * sps else Double.NaN,
            nextUwSample = if (best.uwFound) nextUw(best.sym, best.uwStart + 60)?.let { a + off + (it + 1) * sps } ?: Double.NaN
                           else Double.NaN,
            freqHz = absFreq,
        )
    }

    private class Frame(val dir: String, val syncHex: String, val parsed: ParsedFrame,
                        val uwStart: Int, val uwFound: Boolean, val sym: IntArray = IntArray(0)) {
        val score get() = (if (dir != "unknown") 1 else 0) +
                          (if (parsed.msgType != IridiumMsgType.UNKNOWN) 4 else 0)
    }

    /**
     * Unique word (12 symbols) search, then frame parsing (iridium-toolkit rules). The burst
     * starts with noise and the preamble (16 or 64 symbols): first exact match within the first
     * 100 symbols, else the first one with <= 2 symbol errors.
     */
    private fun frame(sym: IntArray, freqHz: Double): Frame {
        val last = minOf(100, sym.size - 12)
        for (maxErr in 0..2) for (start in 0 until last) {
            for ((name, uw) in UWS) if (uwErrors(sym, start, uw) <= maxErr) {
                val parsed = IridiumFrameParser.parse(symbolsToBits(sym, start), freqHz)
                return Frame(name, symHex(sym.copyOfRange(start, start + 12)), parsed, start, true, sym)
            }
        }
        return Frame("unknown", "", ParsedFrame(IridiumMsgType.UNKNOWN, error = "no unique word"), 0, false)
    }

    // ---- helpers ----

    /** First unique word (<= 1 symbol error) from symbol [from] on, null if none. */
    private fun nextUw(sym: IntArray, from: Int): Int? {
        for (start in from until sym.size - 12) for ((_, uw) in UWS) if (uwErrors(sym, start, uw) <= 1) return start
        return null
    }

    /** Symbol errors of the 12 differential symbols at [start], compared as absolute phases (cumulated). */
    private fun uwErrors(sym: IntArray, start: Int, uw: IntArray): Int {
        var ph = 0; var e = 0
        for (k in 0 until 12) { ph = (ph + sym[start + k]) % 4; if (ph != uw[k]) e++ }
        return e
    }

    private fun symHex(sym: IntArray): String {
        val sb = StringBuilder(); var acc = 0; var nb = 0
        for (s in sym) { acc = (acc shl 2) or s; nb += 2; if (nb == 8) { sb.append("%02X".format(acc)); acc = 0; nb = 0 } }
        if (nb > 0) sb.append("%02X".format(acc shl (8 - nb)))
        return sb.toString()
    }

    /** 2 bits per differential symbol, MSB first. */
    private fun symbolsToBits(sym: IntArray, from: Int): IntArray {
        if (from >= sym.size) return IntArray(0)
        val n = sym.size - from
        val out = IntArray(n * 2)
        for (i in 0 until n) {
            val s = sym[from + i] and 3                 // Gray, as gr-iridium: 0->00 1->01 2->11 3->10
            out[2 * i] = (s ushr 1) and 1
            out[2 * i + 1] = ((s ushr 1) xor s) and 1
        }
        return out
    }

    private fun rms(v: List<Double>) = sqrt(v.sumOf { it * it } / v.size)
    private fun log10(x: Double) = ln(x) / ln(10.0)

    private fun rrc(beta: Double, span: Int, sps: Double): DoubleArray {
        val N = (span * sps).toInt()
        val h = DoubleArray(2 * N + 1)
        var e = 0.0
        for (idx in h.indices) {
            val t = (idx - N) / sps
            h[idx] = when {
                abs(t) < 1e-8 -> 1 - beta + 4 * beta / PI
                abs(abs(t) - 1 / (4 * beta)) < 1e-6 ->
                    beta / sqrt(2.0) * ((1 + 2 / PI) * sin(PI / (4 * beta)) + (1 - 2 / PI) * cos(PI / (4 * beta)))
                else -> (sin(PI * t * (1 - beta)) + 4 * beta * t * cos(PI * t * (1 + beta))) /
                        (PI * t * (1 - (4 * beta * t) * (4 * beta * t)))
            }
            e += h[idx] * h[idx]
        }
        val norm = sqrt(e); for (idx in h.indices) h[idx] /= norm
        return h
    }

    private fun conv(x: DoubleArray, h: DoubleArray): DoubleArray {
        val n = x.size; val m = h.size; val half = m / 2
        val y = DoubleArray(n)
        for (i in 0 until n) {
            var acc = 0.0
            var k = 0
            while (k < m) { val j = i + k - half; if (j in 0 until n) acc += x[j] * h[k]; k++ }
            y[i] = acc
        }
        return y
    }

    private fun nextPow2(n: Int): Int { var p = 1; while (p < n) p = p shl 1; return p }

    private fun fft(re: DoubleArray, im: DoubleArray, inv: Boolean) {
        val n = re.size
        var j = 0
        for (i in 1 until n) {
            var bit = n shr 1
            while (j and bit != 0) { j = j xor bit; bit = bit shr 1 }
            j = j or bit
            if (i < j) { var t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t }
        }
        var len = 2
        while (len <= n) {
            val ang = (if (inv) 2 else -2) * PI / len
            val wr = cos(ang); val wi = sin(ang)
            var i = 0
            while (i < n) {
                var cr = 1.0; var ci = 0.0
                for (k in 0 until len / 2) {
                    val ur = re[i + k]; val ui = im[i + k]
                    val vr = re[i + k + len / 2] * cr - im[i + k + len / 2] * ci
                    val vi = re[i + k + len / 2] * ci + im[i + k + len / 2] * cr
                    re[i + k] = ur + vr; im[i + k] = ui + vi
                    re[i + k + len / 2] = ur - vr; im[i + k + len / 2] = ui - vi
                    val t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t
                }
                i += len
            }
            len = len shl 1
        }
    }
}