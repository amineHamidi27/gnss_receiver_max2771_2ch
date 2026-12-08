// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Higher-level Iridium decoding, ported from the iridium-toolkit reassembler
// ((c) Sec & schneider, 2-Clause BSD, https://github.com/muccc/iridium-toolkit):
// ida.py (IDA fragments), sbd.py (SBD and ACARS), msg.py (pager messages), itl.py (itlmap:
// internal satellite id -> plane / slot), ppm.py (receiver clock against Iridium time).
// Not ported: idapp / mtpos (GSM layer 3: subscriber identities, dialled numbers, handset
// positions) and the AMBE voice decoder.
// All times are in seconds on the receiver sample clock (t = sample index / fs), as the
// toolkit's frame timestamps.

package com.hamidi.pocketsdr.core

/** A decoded frame with its reception data. */
class IridiumFrameEvent(
    val t: Double,                 // s, receiver sample clock (UW of the frame)
    val wallMs: Long,              // UTC (system clock) at t
    val freqHz: Double,            // absolute burst frequency
    val levelDb: Double,
    val frame: ParsedFrame,
)

data class SbdMessage(val t: Double, val wallMs: Long, val ul: Boolean, val typ: String,
                      val prehdr: ByteArray, val data: ByteArray)

data class AcarsMessage(
    val t: Double, val wallMs: Long, val ul: Boolean,
    val hdr: ByteArray,                // 8-byte header of unknown meaning (0x03 ...), may be empty
    val mode: String, val reg: String, val ack: String, val label: String, val labelName: String?,
    val blockId: String, val seq: String?, val flight: String?, val text: String, val cont: Boolean,
)

data class PagerMessage(val t: Double, val wallMs: Long, val ric: Int, val seq: Int, val fmt: Int,
                        val text: String, val correct: Boolean, val parts: Int = 0, val csum: Int = -1)

// ---- IDA fragments -> packets (ida.py ReassembleIDA.process) ----------------------------------

class IdaReassembler {
    private class Frag(val freq: Double, val times: MutableList<Double>, var ctr: Int,
                       var data: ByteArray, val ul: Boolean)
    private val buf = ArrayList<Frag>()
    private var oTime = 0.0; private var oData: ByteArray? = null; private var oFreq = 0.0
    var ok = 0; private set
    var fragments = 0; private set
    var broken = 0; private set
    var dupes = 0; private set

    /** One CRC-checked IDA fragment; returns a complete packet (data, ul, freq) or null. */
    fun add(t: Double, freq: Double, ul: Boolean, ida: IdaInfo): Triple<ByteArray, Boolean, Double>? {
        if (!ida.crcOk) return null
        // as the toolkit's IDA line: payload, or all 20 bytes when the bytes after it are not zero
        val d = if (ida.len in 1..19 && (ida.len + 1 until 20).any { ida.raw[it].toInt() != 0 }) ida.raw else ida.data
        if (t in (oTime - 1)..(oTime + 1) && oData?.contentEquals(d) == true && freq > oFreq - 200 && freq < oFreq + 200) {
            dupes++; return null
        }
        oTime = t; oData = d; oFreq = freq

        for ((idx, f) in buf.withIndex()) {
            if (freq > f.freq - 260 && freq < f.freq + 260 && t >= f.times.last() && t <= f.times.last() + 280 &&
                (f.ctr + 1) % 8 == ida.ctr && f.ul == ul) {
                buf.removeAt(idx)
                f.data += d; f.times.add(t)
                if (ida.cont) {
                    buf.add(Frag(freq, f.times, ida.ctr, f.data, ul))
                    fragments++
                    expire(t)
                    return null
                }
                ok++
                return Triple(f.data, ul, f.freq)
            }
        }
        when {
            ida.ctr == 0 && !ida.cont -> return Triple(d, ul, freq)
            ida.ctr == 0 -> { fragments++; buf.add(Frag(freq, mutableListOf(t), 0, d, ul)) }
            else -> { broken++; fragments++ }                     // orphan
        }
        expire(t)
        return null
    }

    private fun expire(t: Double) {
        val i = buf.indexOfFirst { it.times.last() + 1000 <= t }
        if (i >= 0) { buf.removeAt(i); broken++ }
    }
}

// ---- IDA packets -> SBD messages (sbd.py ReassembleIDASBD.process_l2) -----------------------

class SbdReassembler {
    private class Multi(var no: Int, val cnt: Int, var pkt: SbdMessage, val t: Double)
    private val multi = ArrayList<Multi>()
    var short = 0; private set
    var single = 0; private set
    var multiOk = 0; private set
    var broken = 0; private set

    fun add(t: Double, wallMs: Long, ul: Boolean, pkt: ByteArray): SbdMessage? {
        fun u(i: Int) = pkt[i].toInt() and 0xFF
        if (pkt.size < 5) return null
        if (!((u(0) == 0x76 && u(1) != 5) || (u(0) == 0x06 && u(1) == 0))) return null
        if (u(0) == 0x76) {
            if (ul && (u(1) < 0x0c || u(1) > 0x0e)) return null
            if (!ul && (u(1) < 0x08 || u(1) > 0x0b)) return null
        }
        if (u(0) == 0x06 && u(2) !in setOf(0x00, 0x10, 0x20, 0x40, 0x50, 0x70)) return null
        val typ = "%02x%02x".format(u(0), u(1))
        var data = pkt.copyOfRange(2, pkt.size)
        var prehdr = ByteArray(0)
        val msgcnt: Int
        var msgno: Int
        if (typ == "0600") {
            if (data[0].toInt() != 0x20 || data.size < 29) return null
            prehdr = data.copyOfRange(0, 29); data = data.copyOfRange(29, data.size)
            msgcnt = prehdr[15].toInt() and 0xFF
            msgno = if (msgcnt == 0) 0 else 1
        } else {
            if (typ == "7608") {
                val n = if (data[0].toInt() == 0x20) 5 else 7
                if (data.size < n) return null
                prehdr = data.copyOfRange(0, n); data = data.copyOfRange(n, data.size)
                msgcnt = prehdr[3].toInt() and 0xFF
            } else msgcnt = -1
            if (ul && data.size >= 3 && (data[0].toInt() == 0x50 || data[0].toInt() == 0x51)) {
                prehdr = data.copyOfRange(0, 3); data = data.copyOfRange(3, data.size)
            }
            if (data.isEmpty()) msgno = 0
            else if (data.size > 3 && data[0].toInt() == 0x10) {
                val len = data[1].toInt() and 0xFF
                msgno = data[2].toInt() and 0xFF
                data = data.copyOfRange(3, data.size)
                if (data.size < len) return null                    // too short
                if (data.size > len) data = data.copyOfRange(0, len)
            } else msgno = 0
        }
        val p = SbdMessage(t, wallMs, ul, typ, prehdr, data)
        multi.removeAll { (it.t + 5 < t).also { e -> if (e) broken++ } }
        return when {
            msgno == 0 -> { short++; p }
            msgcnt == 1 && msgno == 1 -> { single++; p }
            msgcnt > 1 -> { multi.add(Multi(msgno, msgcnt, p, t)); null }
            msgno > 1 -> {
                for (i in multi.indices.reversed()) {
                    val m = multi[i]
                    if (msgno == m.no + 1 && msgno <= m.cnt && m.pkt.ul == ul) {
                        m.pkt = m.pkt.copy(data = m.pkt.data + data, typ = m.pkt.typ + typ)
                        if (msgno < m.cnt) { m.no++; return null }
                        if (msgno == m.cnt) { multi.removeAt(i); multiOk++; return m.pkt }
                    }
                }
                broken++; null
            }
            else -> null
        }
    }
}

// ---- SBD -> ACARS (sbd.py ReassembleIDASBDACARS.consume_l2) -------------------------------

object AcarsDecoder {
    private val LABELS = mapOf(
        "_\u007f" to "Demand mode", "H1" to "Message to/from terminal", "52" to "Ground UTC request",
        "C1" to "Uplink to cockpit printer No.1", "C2" to "Uplink to cockpit printer No.2",
        "C3" to "Uplink to cockpit printer No.3", "Q0" to "Link Test",
    )

    /** ACARS message of an SBD payload, null if not ACARS or with errors (toolkit default). */
    fun decode(sbd: SbdMessage): AcarsMessage? {
        var d = sbd.data
        if (d.size <= 2 || d[0].toInt() != 1) return null
        d = d.copyOfRange(1, d.size)
        var csum = ByteArray(0)
        if (d.last().toInt() == 0x7f) {
            if (d.size < 3) return null
            csum = d.copyOfRange(d.size - 3, d.size - 1); d = d.copyOfRange(0, d.size - 3)
        }
        var hdr = ByteArray(0)
        if (d.isNotEmpty() && d[0].toInt() == 0x3) {
            hdr = d.copyOfRange(0, minOf(8, d.size)); d = if (d.size > 8) d.copyOfRange(8, d.size) else ByteArray(0)
        }
        if (csum.isEmpty() || crc16Kermit(d + csum) != 0) return null        // CRC_MISSING / CRC_FAIL
        if (d.size < 13) return null                                         // TRUNCATED
        if (d.any { Integer.bitCount(it.toInt() and 0xFF) % 2 == 0 }) return null   // PARITY_FAIL
        val a = ByteArray(d.size) { (d[it].toInt() and 0x7f).toByte() }
        fun s(from: Int, to: Int) = String(a.copyOfRange(from, to), Charsets.ISO_8859_1)
        val label = s(9, 11)
        var rest = a.copyOfRange(12, a.size)
        if (rest.isEmpty()) return null
        val cont = when (rest.last().toInt()) {
            0x03 -> false
            0x17 -> true
            else -> return null                                              // ETX incorrect
        }
        rest = rest.copyOfRange(0, rest.size - 1)
        var seq: String? = null; var flight: String? = null; var txt = ""
        if (rest.isNotEmpty() && rest[0].toInt() == 2) {
            val r = String(rest, Charsets.ISO_8859_1)
            if (sbd.ul && r.length >= 11) { seq = r.substring(1, 5); flight = r.substring(5, 11); txt = r.substring(11) }
            else txt = r.substring(1)
        }
        return AcarsMessage(sbd.t, sbd.wallMs, sbd.ul, hdr, s(0, 1), s(1, 8).trimStart('.'),
            if (a[8].toInt() == 21) "NAK" else s(8, 9), label, LABELS[label], s(11, 12), seq, flight, txt, cont)
    }

    /** CRC-16/KERMIT (reflected 0x1021, init 0). */
    private fun crc16Kermit(b: ByteArray): Int {
        var crc = 0
        for (x in b) {
            crc = crc xor (x.toInt() and 0xFF)
            repeat(8) { crc = if (crc and 1 != 0) (crc ushr 1) xor 0x8408 else crc ushr 1 }
        }
        return crc
    }
}

// ---- pager messages (msg.py ReassembleMSG) --------------------------------------------------

class PagerReassembler {
    private class Msg(val ric: Int, val fmt: Int, val seq: Int, val pcnt: Int, val csum: Int, val t: Double,
                      val wallMs: Long) {
        val parts = arrayOfNulls<Any>(pcnt + 1)      // ByteArray (fmt 5) or String (fmt 3)
        var done = false; var sent = false
        val complete get() = parts.all { it != null }
        fun content(): String = when (fmt) {
            5 -> {
                var b = parts.fold(ByteArray(0)) { acc, p -> acc + (p as ByteArray) }
                while (b.isNotEmpty() && b.last().toInt() == 3) b = b.copyOfRange(0, b.size - 1)
                String(b, Charsets.ISO_8859_1)
            }
            else -> parts.joinToString("") { it as String }.trimEnd('c')
        }
        val correct get() = when (fmt) {
            5 -> csum == 127 - content().sumOf { it.code } % 128
            else -> content().all { it.isDigit() } && content().isNotEmpty()
        }
    }
    private val buf = LinkedHashMap<String, Msg>()

    fun add(t: Double, wallMs: Long, ims: ImsInfo): PagerMessage? {
        val ric = ims.ric ?: return null; val seq = ims.seq ?: return null; val fmt = ims.fmt ?: return null
        val part: Any; val ctr: Int; val max: Int; val csum: Int
        when {
            fmt == 5 && ims.chars != null -> {
                if (!ims.pktCsumOk) return null                     // broken packet
                part = ims.chars; ctr = ims.ctr; max = ims.ctrMax; csum = ims.checksum
            }
            fmt == 3 && ims.bcd != null -> { part = ims.bcd; ctr = 0; max = 0; csum = -1 }
            else -> return null
        }
        val id = "%07d %04d %d".format(ric, seq, fmt)
        buf[id]?.let { old ->
            if (old.csum != csum && (t - old.t > 600 || ctr >= old.parts.size)) buf.remove(id)
        }
        val msg = buf.getOrPut(id) { Msg(ric, fmt, seq, max, csum, t, wallMs) }
        if (ctr < msg.parts.size) { msg.done = false; msg.parts[ctr] = part }
        for ((k, m) in buf.entries.toList()) {
            if (m.complete && !m.done && !m.sent) {
                m.done = true
                if (m.correct) { m.sent = true; return PagerMessage(m.t, m.wallMs, m.ric, m.seq, m.fmt, m.content(), true, m.pcnt, m.csum) }
            }
            if (m.t + 2000 <= t) { buf.remove(k); break }
        }
        return null
    }
}

// ---- satellites: IRA positions, ITL plane / slot (itl.py itlmap) ----------------------------

/** One Iridium satellite seen in ring alerts. */
data class IridiumSat(
    val satId: Int,
    val lat: Double, val lon: Double, val altKm: Int,
    val lastT: Double, val lastWallMs: Long,
    val beams: Set<Int>,
    val count: Int,
    val planeSlot: String? = null,          // "P3S07" from ITL, majority vote
)

class IridiumSatMap {
    private val sats = HashMap<Int, IridiumSat>()
    private val votes = HashMap<Int, HashMap<String, Int>>()
    private val recentIra = ArrayDeque<IridiumFrameEvent>()
    private val recentItl = ArrayDeque<IridiumFrameEvent>()

    fun add(e: IridiumFrameEvent) {
        val f = e.frame
        f.ira?.let { ira ->
            if (ira.isSpaceVehicle) {
                val o = sats[ira.satId]
                sats[ira.satId] = IridiumSat(ira.satId, ira.lat, ira.lon, ira.altKm, e.t, e.wallMs,
                    (o?.beams ?: emptySet()) + ira.beamId, (o?.count ?: 0) + 1, o?.planeSlot)
            }
            push(recentIra, e)
        }
        if (f.itl?.slot != null && f.itl.plane != null) push(recentItl, e)
        match()
    }

    private fun push(q: ArrayDeque<IridiumFrameEvent>, e: IridiumFrameEvent) {
        q.addLast(e); while (q.size > 32) q.removeFirst()
    }

    /** ITL and IRA sent at the same time by the same satellite, 4 channels apart (toolkit itlmap). */
    private fun match() {
        val chw = 1e7 / (30 * 8)
        for (itl in recentItl) for (ira in recentIra) {
            if (kotlin.math.abs(itl.t - ira.t) < 1e-4 &&
                kotlin.math.abs((ira.freqHz - itl.freqHz) - 4 * chw) < 300) {
                val i = itl.frame.itl!!
                val ps = "P%dS%02d".format(i.plane, i.slot)
                val id = ira.frame.ira!!.satId
                val v = votes.getOrPut(id) { HashMap() }
                v[ps] = (v[ps] ?: 0) + 1
                sats[id]?.let { s -> sats[id] = s.copy(planeSlot = v.maxByOrNull { it.value }!!.key) }
            }
        }
        recentItl.removeAll { itl -> recentIra.any { kotlin.math.abs(itl.t - it.t) < 1e-4 } }
    }

    fun snapshot(): List<IridiumSat> = sats.values.sortedByDescending { it.lastT }

    /** Plane / slot -> internal satellite id seen most often there (toolkit itlmap table). */
    fun slotTable(): Map<String, Int> {
        val bySlot = HashMap<String, HashMap<Int, Int>>()
        for ((sat, v) in votes) for ((ps, n) in v) bySlot.getOrPut(ps) { HashMap() }[sat] = n
        return bySlot.mapValues { (_, m) -> m.maxByOrNull { it.value }!!.key }
    }
}

// ---- receiver clock against Iridium time (ppm.py) -------------------------------------------

/**
 * Each IBC with its Iridium time (LBFC) gives one point (receiver time, Iridium time) at the
 * start of the burst. The slope gives the sample clock error of the front-end (TCXO) in ppm.
 * As the toolkit, no correction of the propagation delay (2.6-10 ms, changing along a pass):
 * the estimate needs several minutes of data.
 */
class IridiumPpm {
    private val pts = ArrayList<Pair<Double, Double>>()     // (receiver s, Iridium s)
    private val offsets = ArrayDeque<Double>()               // last system clock - Iridium time values
    var wallOffsetS = Double.NaN; private set                // system clock - Iridium time (s)
    var restarts = 0; private set

    @Synchronized fun add(e: IridiumFrameEvent) {
        val b = e.frame.ibc ?: return
        val lbfc = b.iriTime ?: return
        val slot = b.slot ?: return
        if (e.frame.bchErrors != 0) return                    // "perfect" frames only
        val iri = (IridiumFrameParser.lbfcToUtcMs(lbfc) / 1000.0) +
            (slot * 3 * (8280 + 100) + 1000 + 20320 + 1240 + 4 * (8280 + 220) + 20 + 64500 / 25) * 1e-6
        // receiver restarted (new conf, replug): its sample count, so its time, starts again from 0.
        // Mixing both origins gave slopes of -1218 ppm on 2026-12-06: start a new fit.
        if (pts.isNotEmpty() && e.t < pts.last().first - 1.0) { pts.clear(); offsets.clear(); restarts++ }
        pts.add(e.t to iri)
        if (pts.size > 20000) pts.removeAt(0)
        wallOffsetS = e.wallMs / 1000.0 - iri
        offsets.addLast(wallOffsetS)
        if (offsets.size > 101) offsets.removeFirst()
    }

    /** Median of the last ~100 (system clock - Iridium time) values, NaN before 5 points. */
    val wallOffsetMedianS: Double
        @Synchronized get() = if (offsets.size < 5) Double.NaN else offsets.sorted()[offsets.size / 2]

    val count: Int @Synchronized get() = pts.size
    val spanS: Double @Synchronized get() = if (pts.size < 2) 0.0 else pts.last().second - pts.first().second

    /** Least-squares slope of (receiver - Iridium) time against Iridium time, in ppm. */
    @Synchronized fun ppm(): Double? {
        if (pts.size < 10 || spanS < 60) return null
        val x0 = pts[0].second; val y0 = pts[0].first - pts[0].second
        var sx = 0.0; var sy = 0.0; var sxx = 0.0; var sxy = 0.0
        for ((u, i) in pts) { val x = i - x0; val y = (u - i) - y0; sx += x; sy += y; sxx += x * x; sxy += x * y }
        val n = pts.size.toDouble()
        val den = n * sxx - sx * sx
        return if (den <= 0) null else (n * sxy - sx * sy) / den * 1e6
    }
}

// ---- received samples against the PC clock --------------------------------------------------

/**
 * Slope of the sample count (samples written by the USB reader / fs) against the monotonic PC
 * clock, in ppm. The TCXO and the PC clock are both within a few ppm, so a slope of hundreds of
 * ppm means samples lost before the counter (USB / FX2 FIFO overflow), which nothing else counts.
 * Points every >= 1 s; reset when the count goes back (receiver restarted).
 */
class SampleRateMeter(private val maxPts: Int = 3600) {
    private val pts = ArrayList<Pair<Double, Double>>()     // (PC s, samples / fs s)
    private var lastSamples = -1.0

    @Synchronized fun add(pcS: Double, samples: Double, fs: Double) {
        if (fs <= 0 || samples <= 0) return
        if (samples < lastSamples) pts.clear()
        lastSamples = samples
        if (pts.isNotEmpty() && pcS - pts.last().first < 1.0) return
        pts.add(pcS to samples / fs)
        if (pts.size > maxPts) pts.removeAt(0)
    }

    val spanS: Double @Synchronized get() = if (pts.size < 2) 0.0 else pts.last().first - pts.first().first

    /** Least-squares slope of (sample time - PC time) against PC time, in ppm; null before 30 s. */
    @Synchronized fun ppm(): Double? {
        if (pts.size < 10 || spanS < 30) return null
        val x0 = pts[0].first; val y0 = pts[0].second - pts[0].first
        var sx = 0.0; var sy = 0.0; var sxx = 0.0; var sxy = 0.0
        for ((pc, smp) in pts) { val x = pc - x0; val y = (smp - pc) - y0; sx += x; sy += y; sxx += x * x; sxy += x * y }
        val n = pts.size.toDouble()
        val den = n * sxx - sx * sx
        return if (den <= 0) null else (n * sxy - sx * sy) / den * 1e6
    }
}
