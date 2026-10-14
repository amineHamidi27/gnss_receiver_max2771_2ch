// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Iridium frame parsing, ported from iridium-toolkit bitsparser.py
// ((c) Sec & schneider, 2-Clause BSD, https://github.com/muccc/iridium-toolkit), default mode:
// same classification (IMS, ITL, IBC, LCW, IRA, with the frequency classes), same
// de-interleavers and BCH codes, same acceptance rules (first blocks exact codewords,
// later blocks corrected up to 2 bits, parity checked on the corrected block).
// Bits are in the toolkit's internal order (symbol bits swapped with respect to gr-iridium,
// which the demodulator's two spectral orientations cover).

package com.hamidi.pocketsdr.core

import kotlin.math.PI
import kotlin.math.atan2
import kotlin.math.sqrt

/** Satellite position extracted from an IRA (Ring Alert) frame. */
data class IraPosition(
    val satId: Int,
    val beamId: Int,
    val xKm: Int, val yKm: Int, val zKm: Int,    // ECEF in units of 4 km
    val lat: Double, val lon: Double, val altKm: Int,
    val isSpaceVehicle: Boolean,   // alt > 100 km → SV position; else spot-beam ground point
    val pages: List<IraPage> = emptyList(),
)

data class IraPage(val tmsi: Long, val mscId: Int)

/** Broadcast frame with optional Iridium system time (LBFC). */
data class IbcInfo(
    val satId: Int?,
    val beamId: Int?,
    val bcType: Int,
    val iriTime: Long? = null,     // L-Band Frame Counter (90 ms ticks) when present
    val slot: Int? = null,         // broadcast slot (0: 1st, 1: 4th)
)

/** Parsed LCW (link control word) content. */
data class LcwInfo(
    val type: Int,                 // frame type (lcw1)
    val tag: String,
    val content: String,
    val lcw2: Int = 0,             // 6 data bits
    val lcw3: Int = 0,             // 21 data bits
)

/** Voice payload of a duplex burst (raw AMBE, decode externally). */
data class AmbeFrame(val index: Int, val hex: String)

/** ITL (time & location) broadcast: satellite plane / slot. */
data class ItlInfo(
    val version: Int,
    val plane: Int?,
    val sat: String,               // "S01".."S11", "R01".."R03" or "---"
    val mt: String,                // message type
    val msg: List<String>,         // remaining PRS values (7-bit) or raw hex
) {
    /** Slot number in the plane (1..11) when [sat] is "Sxx". */
    val slot: Int? get() = if (sat.startsWith("S")) sat.substring(1).toIntOrNull() else null
}

/** IDA (data channel) fragment. */
data class IdaInfo(
    val cont: Boolean,             // more fragments follow
    val ctr: Int,                  // fragment counter (0..7)
    val len: Int,                  // payload length (bytes), 0 = none
    val crcOk: Boolean,
    val data: ByteArray,           // payload (first len bytes when len > 0)
    val raw: ByteArray = data,     // the 20 data bytes of the frame
)

/** IMS (messaging / pager) frame; body fields are null when the frame has no body. */
data class ImsInfo(
    val block: Int,
    val group: String,             // "A" or 0..3
    val frame: Int,
    val bchBlocks: Int,
    val ric: Int? = null,
    val fmt: Int? = null,          // 5: ASCII, 3: BCD
    val seq: Int? = null,
    val ctr: Int = 0, val ctrMax: Int = 0,
    val checksum: Int = -1,        // message checksum (ASCII)
    val pktCsumOk: Boolean = false,
    val ascii: String? = null,     // printable form
    val chars: ByteArray? = null,  // 7-bit characters (ASCII) for reassembly
    val bcd: String? = null,
)

/** High-level frame classification after bit-level parsing. */
/** IAQ (uplink acquisition): handset random id. */
data class IaqInfo(val rid: Int, val crcOk: Boolean)

enum class IridiumMsgType { IRA, IBC, ITL, IDA, IMS, IAQ, LCW, VOICE, UNKNOWN }

data class ParsedFrame(
    val msgType: IridiumMsgType,
    val frameKind: String = "unknown",
    val uplink: Boolean = false,
    val ira: IraPosition? = null,
    val ibc: IbcInfo? = null,
    val lcw: LcwInfo? = null,
    val itl: ItlInfo? = null,
    val ida: IdaInfo? = null,
    val ims: ImsInfo? = null,
    val iaq: IaqInfo? = null,
    val ambeFrames: List<AmbeFrame> = emptyList(),
    val bcHex: String = "",
    val lcwHex: String = "",
    /** Bits corrected by BCH in the ECC blocks, -1 if not applicable. */
    val bchErrors: Int = -1,
    /** Why the toolkit flags this frame: msgType is then UNKNOWN, except soft errors (IDA zero2). */
    val error: String? = null,
)

/** BCH code over 31-bit words (MSB first), corrects up to 2 errors (toolkit bch.py nrepair). */
internal class Bch31(private val poly: Int) {
    private val deg = 31 - Integer.numberOfLeadingZeros(poly)
    val dataBits = 31 - deg
    private val table: HashMap<Int, Int> = HashMap<Int, Int>(1024).apply {
        put(0, 0)
        for (i in 0 until 31) put(rem(1 shl i), 1 shl i)
        for (i in 0 until 31) for (j in i + 1 until 31) put(rem((1 shl i) or (1 shl j)), (1 shl i) or (1 shl j))
    }

    fun rem(word: Int): Int {
        var w = word
        for (i in 30 downTo deg) if ((w ushr i) and 1 == 1) w = w xor (poly shl (i - deg))
        return w
    }

    /** Error pattern (0 = codeword), null if more than 2 errors. */
    fun errorPattern(word: Int): Int? = table[rem(word)]
}

object IridiumFrameParser {
    private val BCH_RA = Bch31(1207)        // ringalert_bch_poly (IRA, IBC)
    private val BCH_MS = Bch31(1897)        // messaging_bch_poly (IMS)
    private val BCH_DA = Bch31(3545)        // acch_bch_poly (IDA)
    private const val POLY_HDR = 29         // IBC header, LCW1 BCH(7,3)
    private const val POLY_LCW2 = 465       // LCW2 BCH(14,6), one bit missing
    private const val POLY_LCW3 = 41        // LCW3 BCH(26,21)
    private const val IBC_LEN = 131 * 2     // IBC data bits (64 symbol preamble)
    private const val LCW_LEN = 46
    private const val PAYLOAD_LEN = 312

    // 24-bit access codes (12-symbol unique word), iridium-toolkit iridium_access / uplink_access.
    private const val ACCESS_DL = "001100000011000011110011"
    private const val ACCESS_UL = "110011000011110011111100"
    private const val HEADER_MS = "00110011111100110011001111110011"
    private val HEADER_TL = "11" + "0".repeat(94)

    private const val FILL1 = "10100010011100111011111101101101"
    private const val FILL2 = "01010100010001011100001011100110"

    // frequency classes (toolkit f_simplex / f_duplex)
    private const val F_SIMPLEX = (1626104e3 - 36e3 - 1e3) * (1 - 100e-6)
    private const val F_DUPLEX = (1625979e3 + 36e3 + 1e3) * (1 + 100e-6)

    private val LCW_TBL = intArrayOf(
        40, 39, 36, 35, 32, 31, 28, 27, 24, 23, 20, 19, 16, 15, 12, 11, 8, 7, 4, 3,
        41, 38, 37, 34, 33, 30, 29, 26, 25, 22, 21, 18, 17, 14, 13, 10, 9, 6, 5, 2,
        1, 46, 45, 44, 43, 42)

    private fun err(msg: String, ul: Boolean) = ParsedFrame(IridiumMsgType.UNKNOWN, uplink = ul, error = msg)

    /**
     * Classify and parse a frame starting with its 24-bit access code. [freqHz]: absolute burst
     * frequency, for the toolkit's frequency classes (NaN: no frequency classification).
     */
    fun parse(frameBits: IntArray, freqHz: Double = Double.NaN): ParsedFrame {
        if (frameBits.size < 24) return err("too short", false)
        val access = bitsToString(frameBits, 0, 24)
        val ul = when (access) {                     // exact, as the toolkit without --uw-ec
            ACCESS_DL -> false
            ACCESS_UL -> true
            else -> return err("access code missing", false)
        }
        val d = frameBits.copyOfRange(24, frameBits.size)
        val fc = !freqHz.isNaN()
        val simplex = !fc || freqHz > F_SIMPLEX
        val duplex = !fc || freqHz < F_DUPLEX
        val noUl = !(fc && ul)

        val r = when {
            simplex && noUl && startsWith(d, HEADER_MS) -> parseMs(d)
            simplex && noUl && startsWith(d, HEADER_TL) -> parseItl(d)
            duplex && noUl && isIbc(d) -> parseIbc(d)
            duplex && isLcw(d) -> parseLcw(d)
            simplex && noUl && isIra(d) -> parseIra(d)
            duplex && ul && d.size >= 2 * 26 && d.size < 2 * 50 -> parseIaq(d)
            else -> ParsedFrame(IridiumMsgType.UNKNOWN,
                error = if (d.size < 64) "too short" else "unknown type")
        }
        return r.copy(uplink = ul)
    }

    // ---- classification (exact codewords, toolkit default) ----

    private fun isIbc(d: IntArray): Boolean {
        if (d.size <= 6 + 64) return false
        if (divide(POLY_HDR, bitsToInt(d, 0, 6)) != 0) return false
        return deInterleave(d, 6, 64).all { BCH_RA.rem(bitsToInt(it, 0, 31)) == 0 }
    }

    private fun isLcw(d: IntArray): Boolean {
        if (d.size <= 64) return false
        return lcwWords(d) != null
    }

    private fun isIra(d: IntArray): Boolean {
        if (d.size < 96) return false
        return deInterleave3(d, 0).all { BCH_RA.rem(bitsToInt(it, 0, 31)) == 0 }
    }

    // ---- IRA (ring alert) ----

    private fun parseIra(d: IntArray): ParsedFrame {
        val blocks = deInterleave3(d, 0).toMutableList()
        var off = 96
        while (off + 64 <= d.size) { blocks += deInterleave(d, off, 64); off += 64 }
        removeFill(blocks)
        val (bits, errs) = ecc32(blocks, BCH_RA) ?: return err("Parity error", false)
        if (bits.size < 63) return err("RA content too short", false)

        val satId = bitsToInt(bits, 0, 7)
        val beamId = bitsToInt(bits, 7, 6)
        val x = signed12(bits, 13)
        val y = signed12(bits, 25)
        val z = signed12(bits, 37)
        val (lat, lon, altKm) = xyzToGeo(x, y, z)

        // pages of 42 bits, ended by an all-1 page
        val pages = mutableListOf<IraPage>()
        var p = 63
        while (p + 42 <= bits.size) {
            if ((p until p + 42).all { bits[it] == 1 }) break
            pages.add(IraPage(bitsToLong(bits, p, 32), bitsToInt(bits, p + 34, 5)))
            p += 42
        }
        val ira = IraPosition(satId, beamId, x, y, z, lat, lon, altKm, altKm > 100, pages)
        return ParsedFrame(IridiumMsgType.IRA, frameKind = "ring alert", ira = ira, bchErrors = errs)
    }

    // ---- IBC (broadcast) ----

    private fun parseIbc(d: IntArray): ParsedFrame {
        val bcType = bitsToInt(d, 0, 6) ushr 4      // 2 data bits of the header
        val blocks = ArrayList<IntArray>()
        val end = minOf(IBC_LEN, d.size)
        var off = 6
        while (off + 64 <= end) { blocks += deInterleave(d, off, 64); off += 64 }
        val (bits, errs) = ecc32(blocks, BCH_RA) ?: return err("Parity error", false)
        if (bits.isEmpty()) return err("BCH decode failed", false)
        val groups = (0 until minOf(bits.size / 42, 4)).map { bits.copyOfRange(42 * it, 42 * it + 42) }

        var satId: Int? = null; var beamId: Int? = null; var slot: Int? = null; var iriTime: Long? = null
        if (bcType == 0 && groups.isNotEmpty()) {
            satId = bitsToInt(groups[0], 0, 7)
            beamId = bitsToInt(groups[0], 7, 6)
            slot = bitsToInt(groups[0], 14, 1)
        }
        if (bcType == 0 && groups.size >= 2 && bitsToInt(groups[1], 0, 6) == 1) {
            iriTime = bitsToLong(groups[1], 10, 32)
        }
        val hex = groups.joinToString(" ") { "%011X".format(bitsToLong(it, 0, 42)) }
        return ParsedFrame(IridiumMsgType.IBC, frameKind = "broadcast",
            ibc = IbcInfo(satId, beamId, bcType, iriTime, slot), bcHex = hex, bchErrors = errs)
    }

    // ---- ITL (time & location) ----

    private fun parseItl(d: IntArray): ParsedFrame {
        if (d.size < 96 + 768) return err("ITL content too short", false)
        val sym = deDqpsk(d, 96, 768)
        val iBits = IntArray(sym.size); val qBits = IntArray(sym.size)
        for (k in sym.indices) {                     // split_qpsk
            iBits[k] = if (sym[k] == 1 || sym[k] == 2) 1 else 0
            qBits[k] = if (sym[k] >= 2) 1 else 0
        }
        val iHex = hexBytes(iBits); val qHex = hexBytes(qBits)          // 48 bytes each
        val i0 = iHex.substring(0, 32); val i1 = iHex.substring(32)
        val q = (0 until 4).map { qHex.substring(24 * it, 24 * it + 24) }

        val version = IridiumItlTables.PRS_HDR.indexOf(i0)
        if (version < 0) return err("ITL PRS I#0 (version) unknown", false)
        if (version == 0) {
            return ParsedFrame(IridiumMsgType.ITL, frameKind = "time/location",
                itl = ItlInfo(0, null, "-", "-", emptyList()))
        }
        val msg = ArrayList<Any>()
        val plane: Int
        if (version == 1) {
            plane = IridiumItlTables.MAP_PLANE_V1[i1] ?: return err("ITL V1 PRS I#1 (plane) unknown", false)
            for ((k, x) in q.withIndex()) {
                val v = IridiumItlTables.MAP_PRS_V1[x]
                if (v != null) msg.add(v)
                else if (k == 0 || (msg[0] as? Int ?: 0) < 77) return err("ITL V1 PRS Q#$k unknown", false)
                else msg.add(x)
            }
        } else {
            plane = IridiumItlTables.MAP_PLANE[i1] ?: return err("ITL V2 PRS I#1 (plane) unknown", false)
            for ((k, x) in q.withIndex()) {
                val v = IridiumItlTables.MAP_PRS[x]
                if (v != null) msg.add(v)
                else if (k == 0 || msg[0] != 108) return err("ITL V2 PRS Q#$k unknown", false)
                else msg.add(x)
            }
            if (msg[0] != 108) {                     // sanity check of the PRS sets
                val sanity = q.joinToString("") { (IridiumItlTables.MAP_PRS_TYPE[it] ?: 9).toString() }
                val ok = if (plane % 2 == 0) sanity in setOf("0123", "1032") else sanity in setOf("2301", "3210")
                if (!ok) return err("ITL V2 PRS from unexpected set", false)
            }
        }
        val (sat, mt) = mapSat(msg[0] as Int, version) ?: return err("ITL invalid sat ID", false)
        val rest = msg.drop(1).map { if (it is Int) Integer.toBinaryString(it).padStart(7, '0') else it as String }
        return ParsedFrame(IridiumMsgType.ITL, frameKind = "time/location",
            itl = ItlInfo(version, plane, sat, mt, rest))
    }

    /** toolkit itl.map_sat(): satellite and message type from the first PRS value. */
    private fun mapSat(num: Int, version: Int): Pair<String, String>? = when {
        version == 2 -> when {
            num == 77 -> "---" to "M08"
            num < 66 -> "S%02d".format(num % 11 + 1) to "M%02d".format(num / 11 + 1)
            num in 82..84 -> "R%02d".format((num - 82) % 3 + 1) to "N01"
            num in 85..95 -> "S%02d".format(num - 84) to "N02"
            num in 96..107 -> "R%02d".format((num - 96) % 3 + 1) to "N%02d".format((num - 96) / 3 + 3)
            num == 108 -> "---" to "SSS"
            num == 111 -> "---" to "N08"
            else -> "---" to "%03d".format(num)
        }
        num < 88 -> "S%02d".format(num % 11 + 1) to "M%02d".format(num / 11 + 1)
        else -> null
    }

    // ---- IAQ (uplink acquisition) ----

    private fun parseIaq(d: IntArray): ParsedFrame {
        // BPSK symbols: 00 -> 0, 11 -> 1, anything else is not BPSK
        val sym = IntArray(26) {
            when (d[2 * it] * 2 + d[2 * it + 1]) { 0 -> 0; 3 -> 1; else -> return err("IAQ content not BPSK", false) }
        }
        val rid = intArrayOf(4, 6, 8, 10, 5, 7, 9, 11).fold(0) { v, k -> (v shl 1) or sym[k] }
        val b0 = (0 until 4).fold(0) { v, k -> (v shl 1) or sym[k] }
        val b1 = (4 until 12).fold(0) { v, k -> (v shl 1) or sym[k] }
        val ridCrc = (12 until 26).fold(0) { v, k -> (v shl 1) or sym[k] }
        var crc = 0                                   // CRC-16 poly 0x5101, init 0, then >> 2
        for (byte in intArrayOf(b0, b1)) {
            crc = crc xor (byte shl 8)
            repeat(8) { crc = if (crc and 0x8000 != 0) ((crc shl 1) xor 0x5101) and 0xFFFF else (crc shl 1) and 0xFFFF }
        }
        return ParsedFrame(IridiumMsgType.IAQ, frameKind = "acquisition", iaq = IaqInfo(rid, ridCrc == crc ushr 2))
    }

    // ---- IMS (messaging / pager) ----

    private fun parseMs(d: IntArray): ParsedFrame {
        val blocks = ArrayList<IntArray>()
        var off = 32
        while (off + 64 <= d.size) { blocks += deInterleave(d, off, 64); off += 64 }
        removeFill(blocks)
        val (bits, errs) = ecc32(blocks, BCH_MS) ?: return err("Parity error", false)
        if (bits.isEmpty()) return err("BCH decode failed", false)
        var b = (0 until bits.size / 21).map { bits.copyOfRange(21 * it, 21 * it + 21) }.toMutableList()
        val b0 = b[0]
        val msType = b0[0]
        if (bitsToInt(b0, 1, 4) != 0) return err("zero1 not 0000", false)
        val block = bitsToInt(b0, 5, 4)
        val frame = bitsToInt(b0, 9, 6)
        val bchBlocks = bitsToInt(b0, 15, 4)
        val group = if (msType == 1) "A" else bitsToInt(b0, 19, 2).toString()
        if (bchBlocks < 2) return err("length field in header too small", false)
        if (bchBlocks * 2 > b.size) return err("Not enough data received", false)
        if (bchBlocks * 2 < b.size) b = b.subList(0, 2 * bchBlocks).toMutableList()
        b.removeAt(0)
        if (group == "A") {
            if (b.size < 2) return err("not enough data in acquisition group message", false)
            repeat(if (b.size >= 4) 4 else 2) { b.removeAt(0) }
        }
        repeat(2) {                                   // up to two all-1 trailer blocks
            if (b.isNotEmpty() && b.last()[0] == 1) {
                if (!b.last().all { it == 1 }) return err("trailer exists, but not all-1", false)
                b.removeAt(b.size - 1)
            }
        }
        val head = ImsInfo(block, group, frame, bchBlocks)
        val ok = ParsedFrame(IridiumMsgType.IMS, frameKind = "messaging", ims = head, bchErrors = errs)
        if (b.isEmpty()) return ok

        // ---- body ----
        val rest0 = b.flatMap { it.drop(1) }.toIntArray()            // without the "odd" bits
        if (rest0.size <= 27) return err("message too short(body)", false)
        var ric = 0
        for (k in 21 downTo 0) ric = (ric shl 1) or rest0[k]        // 22 bits, reversed
        val fmt = bitsToInt(rest0, 22, 5)
        val rest = rest0.copyOfRange(27, rest0.size)
        if (rest.size <= 16) return err("incomplete MSG body", false)
        val seq = bitsToInt(rest, 0, 6)
        if (bitsToInt(rest, 6, 4) != 0) return err("zero1 is not all-zero", false)
        val data = rest.copyOfRange(16, rest.size)
        if (data.size < 5) return ok.copy(ims = head.copy(ric = ric, fmt = fmt, seq = seq))

        return when (fmt) {
            5 -> parseMsAscii(b, data, head.copy(ric = ric, fmt = fmt, seq = seq), errs)
            3 -> {
                val md = data.copyOfRange(1, data.size)
                val bcd = (0 until (md.size + 3) / 4).joinToString("") {
                    "%x".format(bitsToInt(md, 4 * it, minOf(4, md.size - 4 * it)))
                }
                ParsedFrame(IridiumMsgType.IMS, frameKind = "pager BCD", bchErrors = errs,
                    ims = head.copy(ric = ric, fmt = fmt, seq = seq, bcd = bcd))
            }
            else -> err("unknown msg_format", false)
        }
    }

    private fun parseMsAscii(blocks: List<IntArray>, data: IntArray, head: ImsInfo, errs: Int): ParsedFrame {
        if (blocks.size < 3) return err("message too short(csum)", false)
        val (csOk, _) = msgChecksum(blocks.subList(1, blocks.size))
        var rest = data.copyOfRange(5, data.size)
        var ctr = 0; var ctrMax = 0
        if (data[4] == 1) {                           // length bit
            val lfl = bitsToInt(rest, 0, 4)
            if (lfl == 0) return err("len_field_len unexpectedly 0", false)
            if (rest.size < 4 + 2 * lfl) return err("message too short(lfl)", false)
            ctr = bitsToInt(rest, 4, lfl)
            ctrMax = bitsToInt(rest, 4 + lfl, lfl)
            rest = rest.copyOfRange(4 + 2 * lfl, rest.size)
            if (lfl > 2) return err("len_field_len not 1 or 2", false)
        }
        if (rest.size < 8) return err("message too short(ascii)", false)
        if (rest[0] != 0) return err("zero2 is not zero", false)
        val checksum = bitsToInt(rest, 1, 7)
        val md = rest.copyOfRange(8, rest.size)
        val n = md.size / 7
        val chars = ByteArray(n) { bitsToInt(md, 7 * it, 7).toByte() }
        val sb = StringBuilder()
        var end = false
        for (c in chars) {
            val v = c.toInt()
            if (v == 3) end = true else if (end) return err("ETX inside ascii", false)
            if (v < 32 || v == 127) sb.append("[$v]") else sb.append(v.toChar())
        }
        return ParsedFrame(IridiumMsgType.IMS, frameKind = "pager", bchErrors = errs,
            ims = head.copy(ctr = ctr, ctrMax = ctrMax, checksum = checksum, pktCsumOk = csOk,
                ascii = sb.toString(), chars = chars))
    }

    /** toolkit msg_checksum(): 10-bit packet checksum over the BCH blocks (after the RIC block). */
    private fun msgChecksum(blocks: List<IntArray>): Pair<Boolean, Int> {
        val cv = IntArray(10) { k -> if (k < 3) blocks[0][18 + k] else blocks[1][1 + k - 3] }
        var csumVal = 0
        for (k in 9 downTo 0) csumVal = (csumVal shl 1) or cv[k]
        var csum = 0
        for ((idx, c) in blocks.withIndex()) {
            if (idx != 1) csum += bitsToInt(c, 0, 8)
            csum += bitsToInt(c, 8, 8)
            if (idx != 0) csum += bitsToInt(c, 16, 5)
        }
        return ((csumVal + csum) % 1024 == 1023) to csumVal
    }

    // ---- LCW (link control word) + payload ----

    /** (lcw1, lcw2 with its 14th bit, lcw3) when all three are exact codewords. */
    private fun lcwWords(d: IntArray): Triple<Int, Int, Int>? {
        val l = IntArray(LCW_LEN) { d[LCW_TBL[it] - 1] }
        val lcw1 = bitsToInt(l, 0, 7)
        val lcw3 = bitsToInt(l, 20, 26)
        if (divide(POLY_HDR, lcw1) != 0 || divide(POLY_LCW3, lcw3) != 0) return null
        val l2 = bitsToInt(l, 7, 13) shl 1           // the 14th bit is not transmitted: try both
        val lcw2 = intArrayOf(l2, l2 or 1).firstOrNull { divide(POLY_LCW2, it) == 0 } ?: return null
        return Triple(lcw1, lcw2, lcw3)
    }

    private fun parseLcw(d: IntArray): ParsedFrame {
        val (lcw1, lcw2, lcw3) = lcwWords(d)!!
        val ft = lcw1 ushr 4                        // 3 data bits
        val d2 = lcw2 ushr 8                        // 6 data bits
        val d3 = lcw3 ushr 5                        // 21 data bits
        val info = lcwInfo(ft, d2, d3)
        val kind = when (ft) {
            0 -> "voice"; 1 -> "IP data"; 2 -> "SBD data"; 3 -> "inband sig"; 7 -> "sync"
            else -> "lcw ft$ft"
        }
        val lcwHex = "%01X.%02X.%06X".format(ft, d2, d3)
        val payload = d.copyOfRange(LCW_LEN, minOf(d.size, LCW_LEN + PAYLOAD_LEN))
        if (ft <= 3 && payload.size < PAYLOAD_LEN) return err("Not enough data in data packet", false)
        return when (ft) {
            0 -> {
                val hex = buildString { for (k in 0 until PAYLOAD_LEN / 8) append("%02x".format(bitsToInt(payload, 8 * k, 8))) }
                ParsedFrame(IridiumMsgType.VOICE, frameKind = kind, lcw = info,
                    ambeFrames = listOf(AmbeFrame(0, hex)), lcwHex = lcwHex)
            }
            2 -> parseIda(payload, info, lcwHex)
            else -> ParsedFrame(IridiumMsgType.LCW, frameKind = kind, lcw = info, lcwHex = lcwHex)
        }
    }

    /** toolkit IridiumLCWMessage (ft 2) + IridiumLCWECCMessage + IridiumDAMessage. */
    private fun parseIda(p: IntArray, info: LcwInfo, lcwHex: String): ParsedFrame {
        val blocks = ArrayList<IntArray>()
        for (off in 0 until 2 * 124 step 124) {
            val (o, e) = deInterleave(p, off, 124)              // 62 + 62 bits
            val oe = o + e
            val c = (0 until 4).map { oe.copyOfRange(31 * it, 31 * it + 31) }
            blocks += listOf(c[3], c[1], c[2], c[0])
        }
        val (o, e) = deInterleave(p, 248, 64)
        blocks += e.copyOfRange(1, 32); blocks += o.copyOfRange(1, 32)
        // BCH(31,20), no parity bit; stop at the first uncorrectable block
        val out = ArrayList<Int>(200)
        var fixed = 0
        for (b in blocks) {
            val raw = bitsToInt(b, 0, 31)
            val ep = BCH_DA.errorPattern(raw) ?: break
            fixed += Integer.bitCount(ep)
            val cw = raw xor ep
            for (k in 0 until 20) out.add((cw ushr (30 - k)) and 1)
        }
        val bch = out.toIntArray()
        if (bch.isEmpty()) return err("BCH decode failed", false)
        if (bitsToInt(bch, 17, 3) != 0) return err("zero1 not 0", false)
        if (bch.size < 9 * 20 + 16) return err("Not enough data in data packet", false)
        val cont = bch[3] == 1
        val ctr = bitsToInt(bch, 5, 3)
        val len = bitsToInt(bch, 11, 5)
        var crcOk = false
        val data: ByteArray
        var raw: ByteArray? = null
        if (len > 0) {
            // CRC-16/CCITT-FALSE over header (20 bits) + 12 zero bits + data and CRC
            val s = IntArray(20 + 12 + (bch.size - 4 - 20))
            for (k in 0 until 20) s[k] = bch[k]
            for (k in 20 until bch.size - 4) s[12 + k] = bch[k]
            crcOk = crc16CcittFalse(s) == 0
            raw = ByteArray(20) { bitsToInt(bch, 20 + 8 * it, 8).toByte() }
            data = raw.copyOf(minOf(len, 20))
        } else {
            val n = (minOf(bch.size, 220) - 20 + 7) / 8
            data = ByteArray(n) { bitsToInt(bch, 20 + 8 * it, minOf(8, minOf(bch.size, 220) - 20 - 8 * it)).toByte() }
        }
        // soft error: the toolkit flags the frame but still prints it, and its IDA reassembler uses it
        val zero2 = bch.size > 196 && bitsToInt(bch, 196, bch.size - 196) != 0
        return ParsedFrame(IridiumMsgType.IDA, frameKind = "SBD data", lcw = info, lcwHex = lcwHex,
            ida = IdaInfo(cont, ctr, len, crcOk, data, raw ?: data), bchErrors = fixed,
            error = if (zero2) "zero2 not 0" else null)
    }

    private fun crc16CcittFalse(bits: IntArray): Int {
        var crc = 0xFFFF
        for (byte in 0 until bits.size / 8) {
            crc = crc xor (bitsToInt(bits, 8 * byte, 8) shl 8)
            repeat(8) { crc = if (crc and 0x8000 != 0) ((crc shl 1) xor 0x1021) and 0xFFFF else (crc shl 1) and 0xFFFF }
        }
        return crc
    }

    /** LCW2/LCW3 meaning, as iridium-toolkit pretty_lcw(). */
    private fun lcwInfo(ft: Int, d2: Int, d3: Int): LcwInfo {
        val b = wordToBits(d3, 21)
        val lft = d2 ushr 4; val code = d2 and 0xF
        fun f(from: Int, to: Int) = bitsToInt(b, from, to - from)
        val (tag, content) = when (lft) {
            0 -> "maint" to when (code) {
                6 -> "geoloc"
                15 -> "<silent>"
                12 -> "maint[1] lqi=${f(19, 21)} power=${f(16, 19)}"
                0 -> "sync status=${f(1, 2)} dtoa=${f(3, 13)} dfoa=${f(13, 21)}"
                3 -> "maint[2] lqi=${f(1, 3)} power=${f(3, 6)} f_dtoa=${f(6, 13)} f_dfoa=${f(13, 20)}"
                1 -> "switch dtoa=${f(3, 13)} dfoa=${f(13, 21)}"
                else -> "rsrvd($code)"
            }
            1 -> "acchl" to if (code == 1) "acchl msg_type=${f(1, 4)} block=${f(4, 5)} sapi=${f(5, 8)}" else "rsrvd($code)"
            2 -> "hndof" to when (code) {
                12 -> "handoff_cand"
                3 -> "handoff_resp cand=${if (f(2, 3) == 0) 'P' else 'S'} denied=${f(3, 4)} " +
                     "slot=${1 + f(6, 8)} sband_up=${f(8, 13)} sband_dn=${f(13, 18)}"
                15 -> "<silent>"
                else -> "rsrvd($code)"
            }
            else -> "rsrvd" to "<$code>"
        }
        return LcwInfo(ft, tag, content, d2, d3)
    }

    /** Iridium time counter (90 ms ticks) to UTC (ms). */
    fun lbfcToUtcMs(lbfc: Long): Long {
        // Iridium epoch ERA3, 2025-02-14T18:14:17Z, in use since 2026-01-14 (iridium-toolkit
        // util.py fmt_iritime). The former ERA2 epoch (2014-05-11T14:23:55Z) is ~10.8 years off.
        val iridiumEpochMs = 1_739_556_857_000L
        return iridiumEpochMs + lbfc * 90L
    }

    // ---- ECC: BCH(31,21) + parity per 32-bit block (toolkit IridiumECCMessage) ----

    /**
     * 21-bit data of each block, stopped at the first uncorrectable block, and bits corrected;
     * null when a corrected block fails its parity (the toolkit then rejects the frame).
     */
    private fun ecc32(blocks: List<IntArray>, bch: Bch31): Pair<IntArray, Int>? {
        val out = ArrayList<Int>(21 * blocks.size)
        var fixed = 0
        for (b in blocks) {
            val raw = bitsToInt(b, 0, 31)
            val e = bch.errorPattern(raw) ?: break
            val nerr = Integer.bitCount(e)
            val cw = raw xor e
            if (nerr > 0 && (Integer.bitCount(cw) + b[31]) % 2 == 1) return null   // parity of the corrected block
            fixed += nerr
            for (k in 0 until bch.dataBits) out.add((cw ushr (30 - k)) and 1)
        }
        return out.toIntArray() to fixed
    }

    /** Remove the optional FILL pattern (pairs of blocks) at the end (IRA, IMS). */
    private fun removeFill(blocks: MutableList<IntArray>) {
        while (blocks.size >= 2 && bitdiff(blocks[blocks.size - 2], FILL1) <= 2 &&
               bitdiff(blocks[blocks.size - 1], FILL2) <= 2) {
            blocks.removeAt(blocks.size - 1); blocks.removeAt(blocks.size - 1)
        }
    }

    // ---- De-interleaving (toolkit: symbol = bits (2k+1, 2k), i.e. swapped) ----

    /** toolkit de_interleave() of [n] bits at [off]: (odd, even). */
    private fun deInterleave(input: IntArray, off: Int, n: Int): List<IntArray> {
        val ns = n / 2
        val odd = IntArray(n / 2 + n % 2); val even = IntArray(n / 2)
        var p = 0
        for (s in ns - 1 downTo 0 step 2) { odd[p++] = input[off + 2 * s + 1]; odd[p++] = input[off + 2 * s] }
        p = 0
        for (s in ns - 2 downTo 0 step 2) { even[p++] = input[off + 2 * s + 1]; even[p++] = input[off + 2 * s] }
        return listOf(odd, even)
    }

    private fun deInterleave3(input: IntArray, off: Int): List<IntArray> {
        val out = List(3) { IntArray(32) }
        for (k in 0 until 3) {
            var p = 0
            for (s in 47 - k downTo 0 step 3) { out[k][p++] = input[off + 2 * s + 1]; out[k][p++] = input[off + 2 * s] }
        }
        return out
    }

    /** toolkit de_dqpsk(): bits -> absolute QPSK symbols (0..3). */
    private fun deDqpsk(bits: IntArray, off: Int, n: Int): IntArray {
        val imap = intArrayOf(0, 1, 3, 2)
        val s = IntArray(n / 2) { imap[bits[off + 2 * it] * 2 + bits[off + 2 * it + 1]] }
        for (c in 1 until s.size) s[c] = (s[c - 1] + s[c]) % 4
        return s
    }

    // ---- helpers ----

    /** Remainder of [value] by [poly] in GF(2), MSB first (toolkit nndivide). */
    private fun divide(poly: Int, value: Int): Int {
        val deg = 31 - Integer.numberOfLeadingZeros(poly)
        var v = value
        for (i in 30 downTo deg) if ((v ushr i) and 1 == 1) v = v xor (poly shl (i - deg))
        return v
    }

    private fun hexBytes(bits: IntArray) = buildString {
        for (k in 0 until bits.size / 8) append("%02x".format(bitsToInt(bits, 8 * k, 8)))
    }

    private fun xyzToGeo(x: Int, y: Int, z: Int): Triple<Double, Double, Int> {
        val xy = sqrt((x * x + y * y).toDouble())
        val lat = atan2(z.toDouble(), xy) * 180.0 / PI
        val lon = atan2(y.toDouble(), x.toDouble()) * 180.0 / PI
        val altKm = (sqrt((x * x + y * y + z * z).toDouble()) * 4.0 - 6378 + 23).toInt()
        return Triple(lat, lon, altKm)
    }

    private fun signed12(bits: IntArray, off: Int): Int {
        val mag = bitsToInt(bits, off + 1, 11)
        return if (bits[off] != 0) mag - (1 shl 11) else mag
    }

    private fun startsWith(bits: IntArray, s: String) =
        bits.size >= s.length && s.indices.all { bits[it] == s[it] - '0' }

    private fun wordToBits(word: Int, n: Int) = IntArray(n) { i -> (word shr (n - 1 - i)) and 1 }

    private fun bitsToInt(bits: IntArray, from: Int, len: Int): Int {
        var v = 0
        for (i in from until minOf(from + len, bits.size)) v = (v shl 1) or bits[i]
        return v
    }

    private fun bitsToLong(bits: IntArray, from: Int, len: Int): Long {
        var v = 0L
        for (i in from until minOf(from + len, bits.size)) v = (v shl 1) or bits[i].toLong()
        return v
    }

    private fun bitdiff(bits: IntArray, s: String) = s.indices.count { bits[it] != s[it] - '0' }

    private fun bitsToString(bits: IntArray, from: Int, len: Int): String =
        buildString { for (i in from until minOf(from + len, bits.size)) append(bits[i]) }

    private fun hamming(a: String, b: String): Int {
        val n = minOf(a.length, b.length)
        return (0 until n).count { a[it] != b[it] } + kotlin.math.abs(a.length - b.length)
    }
}
