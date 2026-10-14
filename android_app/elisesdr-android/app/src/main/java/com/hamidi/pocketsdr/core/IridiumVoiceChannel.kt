// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Kotlin port of the Iridium AMBE *channel* decoding of osmo-ir77 (Sylvain Munaut, AGPL-3.0+):
//   https://github.com/osmocom/osmo-ir77  (commit 6ac44638983f, 2023-08-29), directory codec/
//     ambe.c   ir77_ambe_decode_superframe()   -> order of operations, bad-frame rule
//     frame.c  ir77_ambe_interleave()          -> [deinterleave]
//              ir77_ambe_scramble()            -> [scramble]
//              ir77_ambe_prioritize()          -> [deprioritize]
//              ir77_ambe_frame_classify()      -> [classify]
//     ecc.c    golay23/golay24/hamming1511     -> [golay23Decode] [golay24Decode] [hamming1511Decode]
//     ecc_tables.h, tables.c (ir77_ambe_prio_tbl)
// Because this file is a line-by-line port of AGPL code, it is AGPL-3.0-or-later (see README_voice.md).

package com.hamidi.pocketsdr.core

/**
 * Iridium voice channel decoder: one 312-bit voice burst payload (`AmbeFrame.hex`) ->
 * 2 AMBE frames of 103 information bits, ready for the vocoder ([AmbeDecoder]).
 *
 * There is NO convolutional code / Viterbi in the Iridium voice channel. The coding is a
 * block code, per AMBE frame (156 coded bits -> 103 info bits):
 *
 * ```
 *  312-bit burst payload (90 ms of speech)
 *    │  inter-frame interleave: frame 0 = even bits, frame 1 = odd bits
 *    │  intra-frame interleave: 24-row block permutation over 156 bits   [deinterleave]
 *    ▼
 *  156 coded bits of one frame (45 ms):
 *    [  0.. 23]  Golay(24,12)   -> info  0..11   (12 most important bits, also the scrambler seed)
 *    [ 24.. 46]  Golay(23,12)   -> info 12..23   ┐
 *    [ 47.. 69]  Golay(23,12)   -> info 24..35   │ bits 24..122 are scrambled with a 16-bit LCG
 *    [ 70.. 92]  Golay(23,12)   -> info 36..47   │ seeded by the decoded Golay(24,12) word
 *    [ 93..107]  Hamming(15,11) -> info 48..58   │                                      [scramble]
 *    [108..122]  Hamming(15,11) -> info 59..69   ┘
 *    [123..155]  unprotected    -> info 70..102  (33 least important bits, not scrambled)
 *    ▼
 *  103 info bits in "priority" order -> table permutation -> 103 bits in parameter order
 *                                                                            [deprioritize]
 * ```
 *
 * Bit order of the input: `AmbeFrame.hex` is the 312 payload bits packed MSB-first, i.e. hex
 * digit 0 bit 3 is on-air payload bit 0. This is the toolkit's VOC `[..]` dump (payload_f).
 * The toolkit's bits_to_dfs.py reverses each byte and osmo-ir77 unpacks LSB-first
 * (osmo_pbit2ubit_ext(..., lsb_mode=1)), so both cancel and osmo-ir77 sees the same stream order
 * as [hexToBits] here. Verified on 6962 real VOC frames of the toolkit's rawall.parsed (45 % decode
 * with <= 3 Golay corrections; random data would give < 0.1 %).
 *
 * Pure Kotlin, no Android dependency: unit-tested on the JVM (IridiumVoiceChannelTest) against
 * golden vectors produced by the osmo-ir77 C code itself.
 */
object IridiumVoiceChannel {
    const val PAYLOAD_BITS = 312            // one voice burst = 1 superframe = 90 ms
    const val FRAMES_PER_BURST = 2
    const val CODED_BITS = 156              // per AMBE frame
    const val INFO_BITS = 103               // per AMBE frame, after FEC
    const val WORDS_PER_FRAME = 2           // 103 bits packed in 2 Longs (see packBits)
    const val SAMPLES_PER_FRAME = 360       // 45 ms @ 8 kHz (2 sub-frames of 180)

    /** osmo-ir77 drops a frame when the 3 Golay(23,12) words needed more than this many fixes. */
    const val MAX_GOLAY23_ERRORS = 6

    /** Same order as osmo-ir77 `enum ir77_ambe_frame_type` (the JNI side relies on it). */
    enum class FrameType { INVALID, SPEECH, SILENCE, TONE }

    /**
     * One channel-decoded AMBE frame.
     * @param bits 103 info bits in parameter (de-prioritized) order, one bit per Int
     * @param errors bits corrected per code word: [Golay24, Golay23 ×3, Hamming ×2]
     */
    class VoiceFrame(val bits: IntArray, val errors: IntArray, val type: FrameType) {
        /** ambe.c: `if ((err[1] + err[2] + err[3]) > 6) skip` (Golay24 and Hamming are not counted). */
        val ok: Boolean get() = errors[1] + errors[2] + errors[3] <= MAX_GOLAY23_ERRORS
        val packed: LongArray get() = packBits(bits)
    }

    /**
     * 312-bit payload hex -> 2 AMBE frames, each a LongArray(2) of 103 bits MSB-first (see [packBits]).
     * Frames failing the bad-frame rule are replaced by [SILENCE_FRAME]: the vocoder then outputs
     * 360 zero samples and keeps its state, exactly what osmo-ir77 does for a bad frame.
     */
    fun decode(hex312: String): List<LongArray> =
        decodeFrames(hex312).map { if (it.ok) it.packed else packBits(SILENCE_FRAME) }

    /** Same as [decode] with error counts and frame type (diagnostics / tests). */
    fun decodeFrames(hex312: String): List<VoiceFrame> {
        val sb = hexToBits(hex312)
        require(sb.size == PAYLOAD_BITS) { "voice payload must be $PAYLOAD_BITS bits, got ${sb.size}" }
        return List(FRAMES_PER_BURST) { decodeOne(deinterleave(sb, it)) }
    }

    /** ambe.c ir77_ambe_decode_superframe(), loop body, from "De-FEC" to "Classify". */
    private fun decodeOne(fb: IntArray): VoiceFrame {
        val fr = IntArray(INFO_BITS)
        val err = IntArray(6)
        // 1. Golay(24,12) first: its decoded 12 data bits are the scrambler seed
        val g24 = golay24Decode(fb, 0, fr, 0)
        val seed = g24 and 0xfff
        err[0] = g24 ushr 12
        // 2. remove the scrambling of the 99 bits covered by the 5 other code words
        scramble(fb, 24, CODED_BITS - 24 - 33, seed)
        // 3. remaining code words
        err[1] = golay23Decode(fb, 24, fr, 12) ushr 12
        err[2] = golay23Decode(fb, 47, fr, 24) ushr 12
        err[3] = golay23Decode(fb, 70, fr, 36) ushr 12
        err[4] = hamming1511Decode(fb, 93, fr, 48)
        err[5] = hamming1511Decode(fb, 108, fr, 59)
        // 4. 33 unprotected bits
        System.arraycopy(fb, 123, fr, 70, 33)
        // 5. priority order -> parameter order
        val lin = deprioritize(fr)
        return VoiceFrame(lin, err, classify(lin))
    }

    // ---- interleaving ---------------------------------------------------------------------------

    /**
     * frame.c ir77_ambe_interleave(lin, il, il_step=2, N=156, dir=1), called with il = sb + frame.
     *
     * Two levels:
     *  - inter-frame: frame `f` (0/1) owns superframe bits 2*p + f (il_step = 2, base offset f);
     *  - intra-frame: linear bit k comes from frame-local position IL_POS[k], built below.
     *
     * Building IL_POS (same arithmetic as the C loop, N = 156 -> div = 6, mod = 12):
     * linear bits are taken in rows of 24; row j starts at position j, then each step adds
     * div+1 = 7 for the first `mod` = 12 steps (i = 1..12) and div = 6 for the next 11 (i = 13..23):
     *   row 0: 0, 7, 14, ..., 84, 90, 96, ..., 150
     *   row 1: 1, 8, 15, ..., 85, 91, ..., 151
     *   ...
     *   row 6: 6, 13, ..., 83          (only 156 - 6*24 = 12 bits)
     * i.e. writing the frame row-wise into 7 columns and reading column-wise. It is a permutation of
     * 0..155 (checked by a unit test). This is NOT self-inverse: [interleave] is the encoder side.
     */
    internal val IL_POS: IntArray = IntArray(CODED_BITS).also { pos ->
        val div = CODED_BITS / 24
        val mod = CODED_BITS % 24
        var il = 0; var i = 0; var j = 0
        for (lin in 0 until CODED_BITS) {
            pos[lin] = il
            i++
            if (i == 24) { i = 0; il = ++j }
            else il += div + (if (i > mod) 0 else 1)
        }
    }

    /** Superframe bits (312) -> coded bits (156) of frame [frame] (0 or 1). */
    fun deinterleave(sb: IntArray, frame: Int): IntArray =
        IntArray(CODED_BITS) { sb[2 * IL_POS[it] + frame] }

    /** Encoder side of [deinterleave]: writes frame [frame]'s coded bits into the superframe [sb]. */
    fun interleave(fb: IntArray, sb: IntArray, frame: Int) {
        for (k in 0 until CODED_BITS) sb[2 * IL_POS[k] + frame] = fb[k]
    }

    // ---- scrambler ------------------------------------------------------------------------------

    /**
     * frame.c ir77_ambe_scramble(): 16-bit LCG, v = (v*173 + 13849) mod 2^16, starting from
     * seed<<3; the key bit is the MSB (v >> 15). XOR -> self-inverse. In place on b[off, off+n).
     */
    fun scramble(b: IntArray, off: Int, n: Int, seed: Int) {
        var v = seed shl 3
        for (i in 0 until n) {
            v = (v * 173 + 13849) and 0xffff
            b[off + i] = b[off + i] xor (v ushr 15)
        }
    }

    // ---- priority order -------------------------------------------------------------------------

    /**
     * tables.c ir77_ambe_prio_tbl: (pos, len) runs. The k-th run takes the next `len` bits of the
     * priority-ordered frame and stores them at parameter-order positions pos..pos+len-1.
     * Sum of lengths = 103.
     */
    private val PRIO_TBL = intArrayOf(
        0, 6, 10, 3, 15, 3, 28, 8, 36, 6, 49, 8, 63, 7, 73, 7, 20, 2, 24, 2, 42, 7, 13, 1, 83, 4,
        93, 4, 6, 4, 14, 1, 18, 2, 87, 3, 97, 3, 57, 6, 70, 3, 80, 3, 90, 3, 100, 3, 22, 2, 26, 2,
    )

    /** frame.c ir77_ambe_prioritize(lin, prio, dir=1): priority order -> parameter order. */
    fun deprioritize(prio: IntArray): IntArray {
        val lin = IntArray(INFO_BITS)
        var p = 0
        for (r in PRIO_TBL.indices step 2) for (j in 0 until PRIO_TBL[r + 1]) lin[PRIO_TBL[r] + j] = prio[p++]
        return lin
    }

    /** frame.c ir77_ambe_prioritize(lin, prio, dir=0): parameter order -> priority order. */
    fun prioritize(lin: IntArray): IntArray {
        val prio = IntArray(INFO_BITS)
        var p = 0
        for (r in PRIO_TBL.indices step 2) for (j in 0 until PRIO_TBL[r + 1]) prio[p++] = lin[PRIO_TBL[r] + j]
        return prio
    }

    // ---- frame type -----------------------------------------------------------------------------

    /** frame.c ir77_ambe_frame_classify(): first 4 bits != 1111 -> speech; else next 2 bits: 0 silence, 1 tone. */
    fun classify(lin: IntArray): FrameType {
        if (bitsToInt(lin, 0, 4) != 0xf) return FrameType.SPEECH
        return when (bitsToInt(lin, 4, 2)) {
            0 -> FrameType.SILENCE
            1 -> FrameType.TONE
            else -> FrameType.INVALID
        }
    }

    /** A canonical silence frame (1111 00 0...0), substituted for frames that fail the FEC check. */
    val SILENCE_FRAME: IntArray = IntArray(INFO_BITS).also { for (k in 0 until 4) it[k] = 1 }

    // ---- Golay(23,12) / Golay(24,12) ------------------------------------------------------------
    // Systematic codes, data in the 12 MSBs of the code word, check bits in the LSBs.

    /** ecc_tables.h _golay23_syn_tbl: check bits contributed by data bit 11..0 (generator 0xC75). */
    private val GOLAY23_SYN = intArrayOf(0x63a, 0x31d, 0x7b4, 0x3da, 0x1ed, 0x6cc, 0x366, 0x1b3, 0x6e3, 0x54b, 0x49f, 0x475)
    /** ecc_tables.h _golay24_syn_tbl: Golay(23,12) check bits + overall parity bit appended (LSB). */
    private val GOLAY24_SYN = intArrayOf(0xc75, 0x63b, 0xf68, 0x7b4, 0x3da, 0xd99, 0x6cd, 0x367, 0xdc6, 0xa97, 0x93e, 0x8eb)

    /** ecc.c _golay_syndrome(): XOR of the table rows selected by the 12 data bits (MSB first). */
    private fun golaySyndrome(data: Int, tbl: IntArray): Int {
        var s = 0
        for (i in 0 until 12) if (data and (1 shl (11 - i)) != 0) s = s xor tbl[i]
        return s
    }

    /**
     * ecc_tables.h _golay23_dec_tbl (syndrome -> 23-bit error pattern), regenerated instead of
     * copied: Golay(23,12) is perfect, so each of the 2048 syndromes has exactly one error pattern
     * of weight <= 3. Checked against the osmo-ir77 static table: 0 mismatches out of 2048.
     */
    private val GOLAY23_DEC = IntArray(2048).also { t ->
        fun put(e: Int) { t[golaySyndrome(e ushr 11, GOLAY23_SYN) xor (e and 0x7ff)] = e }
        for (a in 0 until 23) {
            put(1 shl a)
            for (b in a + 1 until 23) {
                put((1 shl a) or (1 shl b))
                for (c in b + 1 until 23) put((1 shl a) or (1 shl b) or (1 shl c))
            }
        }
    }

    /**
     * ecc.c ir77_ambe_golay23_decode(): 23 bits at inp[io] -> 12 bits at out[oo].
     * Returns (bit errors fixed shl 12) or (12-bit data word).
     */
    fun golay23Decode(inp: IntArray, io: Int, out: IntArray, oo: Int): Int {
        val cw = bitsToInt(inp, io, 23)
        var data = cw ushr 11
        val syn = golaySyndrome(data, GOLAY23_SYN) xor (cw and 0x7ff)
        var w = 0
        if (syn != 0) {
            val e = GOLAY23_DEC[syn]
            data = data xor (e ushr 11)
            w = Integer.bitCount(e)
        }
        intToBits(data, out, oo, 12)
        return (w shl 12) or data
    }

    /**
     * ecc.c ir77_ambe_golay24_decode(): 24 bits -> 12 bits. Returns (bit errors shl 12) or data;
     * the 12-bit data word is the scrambler seed.
     * Faithful to osmo-ir77, including its shortcut: the 23-bit table is indexed with syn >> 1,
     * i.e. the extra parity bit is ignored (the "FIXME" in ecc.c), so 4-error words are not flagged.
     */
    fun golay24Decode(inp: IntArray, io: Int, out: IntArray, oo: Int): Int {
        val cw = bitsToInt(inp, io, 24)
        var data = cw ushr 12
        val syn = golaySyndrome(data, GOLAY24_SYN) xor (cw and 0xfff)
        var w = 0
        if (syn != 0) {
            val e = GOLAY23_DEC[syn ushr 1]
            data = data xor (e ushr 11)
            w = Integer.bitCount(e)
        }
        intToBits(data, out, oo, 12)
        return (w shl 12) or data
    }

    fun golay23Encode(data12: Int): Int = (data12 shl 11) or golaySyndrome(data12, GOLAY23_SYN)
    fun golay24Encode(data12: Int): Int = (data12 shl 12) or golaySyndrome(data12, GOLAY24_SYN)

    // ---- Hamming(15,11) -------------------------------------------------------------------------

    /** ecc_tables.h _ham1511_mask_tbl: code-word bits covered by each of the 4 parity checks. */
    private val HAM_MASK = intArrayOf(0x7f08, 0x78e4, 0x66d2, 0x55b1)
    /** ecc_tables.h _ham1511_fix_tbl: syndrome -> index (from LSB) of the bit to flip. */
    private val HAM_FIX = intArrayOf(-1, 0, 1, 4, 2, 5, 6, 7, 3, 8, 9, 10, 11, 12, 13, 14)

    private fun hammingSyndrome(v: Int): Int {
        var s = 0
        for (m in HAM_MASK) s = (s shl 1) or (Integer.bitCount(v and m) and 1)
        return s
    }

    /** ecc.c ir77_ambe_hamming1511_decode(): 15 bits -> 11 bits; returns 1 if a bit was fixed. */
    fun hamming1511Decode(inp: IntArray, io: Int, out: IntArray, oo: Int): Int {
        var cw = bitsToInt(inp, io, 15)
        val s = hammingSyndrome(cw)
        if (s != 0) cw = cw xor (1 shl HAM_FIX[s])
        intToBits(cw ushr 4, out, oo, 11)
        return if (s != 0) 1 else 0
    }

    fun hamming1511Encode(data11: Int): Int { val cw = data11 shl 4; return cw or hammingSyndrome(cw) }

    // ---- encoder (tests / documentation of the forward direction) --------------------------------

    /** 2 frames of 103 parameter-order bits -> 312-bit payload hex. Exact inverse of [decodeFrames]. */
    fun encode(frames: List<IntArray>): String {
        require(frames.size == FRAMES_PER_BURST && frames.all { it.size == INFO_BITS })
        val sb = IntArray(PAYLOAD_BITS)
        for ((f, lin) in frames.withIndex()) {
            val fr = prioritize(lin)
            val fb = IntArray(CODED_BITS)
            val seed = bitsToInt(fr, 0, 12)
            intToBits(golay24Encode(seed), fb, 0, 24)
            intToBits(golay23Encode(bitsToInt(fr, 12, 12)), fb, 24, 23)
            intToBits(golay23Encode(bitsToInt(fr, 24, 12)), fb, 47, 23)
            intToBits(golay23Encode(bitsToInt(fr, 36, 12)), fb, 70, 23)
            intToBits(hamming1511Encode(bitsToInt(fr, 48, 11)), fb, 93, 15)
            intToBits(hamming1511Encode(bitsToInt(fr, 59, 11)), fb, 108, 15)
            System.arraycopy(fr, 70, fb, 123, 33)
            scramble(fb, 24, CODED_BITS - 24 - 33, seed)
            interleave(fb, sb, f)
        }
        return bitsToHex(sb)
    }

    // ---- bit helpers ----------------------------------------------------------------------------

    /**
     * Packs bits (one per Int, first bit first) MSB-first into Longs: bit k -> word k/64,
     * bit position 63 - k%64. 103 bits -> LongArray(2), word 1 holds bits 64..102 in its 39 MSBs
     * and zeros below. The JNI side (ir77_voice.c) unpacks with the same rule.
     */
    fun packBits(bits: IntArray): LongArray {
        val w = LongArray((bits.size + 63) / 64)
        for (k in bits.indices) if (bits[k] != 0) w[k / 64] = w[k / 64] or (1L shl (63 - k % 64))
        return w
    }

    /** Inverse of [packBits]. */
    fun unpackBits(w: LongArray, n: Int): IntArray =
        IntArray(n) { k -> ((w[k / 64] ushr (63 - k % 64)) and 1L).toInt() }

    fun hexToBits(hex: String): IntArray =
        IntArray(hex.length * 4) { k -> (Character.digit(hex[k / 4], 16) shr (3 - k % 4)) and 1 }

    fun bitsToHex(bits: IntArray): String = buildString {
        for (k in bits.indices step 4) {
            var n = 0
            for (b in 0 until 4) n = (n shl 1) or (if (k + b < bits.size) bits[k + b] else 0)
            append("0123456789abcdef"[n])
        }
    }

    private fun bitsToInt(b: IntArray, off: Int, n: Int): Int {
        var v = 0
        for (i in 0 until n) v = (v shl 1) or b[off + i]
        return v
    }

    private fun intToBits(v: Int, b: IntArray, off: Int, n: Int) {
        for (i in 0 until n) b[off + i] = (v ushr (n - 1 - i)) and 1
    }
}
