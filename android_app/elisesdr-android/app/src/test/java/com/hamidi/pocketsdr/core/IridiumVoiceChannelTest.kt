// SPDX-License-Identifier: AGPL-3.0-or-later
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import com.hamidi.pocketsdr.core.IridiumVoiceChannel.FrameType
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.random.Random

/** Iridium voice channel decoding (port of osmo-ir77 frame.c / ecc.c), pure JVM. */
class IridiumVoiceChannelTest {

    /**
     * Golden vectors: real VOC payloads (iridium-toolkit rawall.parsed, `[..]` hex = AmbeFrame.hex)
     * run through the osmo-ir77 C code (commit 6ac44638983f: ir77_ambe_interleave, golay24/23,
     * scramble, hamming1511, prioritize, frame_classify).
     * Per frame: "err0..err5:type:103 bits as hex (MSB first, 1 pad bit)"; type 1 speech, 2 silence, 3 tone.
     */
    private val GOLDEN = listOf(
        // error-free: speech, silence and tone frames
        "d8e0295153f28f105fdc7ce600f9b3d30c024900146a3929ce893e93e94629c1e11a2b3979535f 0,0,0,0,0,0:1:97a9344580fd9939a22b8c3da8 0,0,0,0,0,0:1:95e70445148cd7026183af7ffa",
        "c3fda29df8b84121a6446990da00424173e8480528358fb3d4c15cd8a92c4842920c464584b96d 0,0,0,0,0,0:1:b660810897ab2393d8ff5ea75c 0,0,0,0,0,0:2:f01b000bbf20398025e2e49b94",
        "e5fe8d2da62b3238094f1e99c1fd791b05c3c30b78f52c88f7575182994022044dc891461fe032 0,0,0,0,0,0:2:f025120a93f8398035f6e8df64 0,0,0,0,0,0:1:a72930086f39aaf36e2b49c50e",
        "cccf30ffc33cc33fcccfc33fccc0f300f0cf3f3000cc0cf0c0003cfcc3cc0c00c00cc0c300fcf3 0,0,0,0,0,0:2:f00ae0089f2cb980b187e8db84 0,0,0,0,0,0:2:f00ae0089f2cb980b187e8db84",
        "eccbe3eea53843280d1286669144a2f16819dc2571950b87a243b8b9d3a955c66431c55351aaee 0,0,0,0,0,0:2:f00ae004c989b98035f2e91994 0,0,0,0,0,0:3:f4311919191919191919191910",
        "83e6fb9c7c7337094b60587112aceaf4256ab57c62221a7660cdf8a4fbf21698fd7d1ec365ce0c 0,0,0,0,0,0:3:f428d919191919191919191910 0,0,0,0,0,0:1:349e72a16023ad977b4861f1a8",
        "c0f3380c393f011c0f030ee13d4410705a358808f19583edd8c4e0d510dfad07cc67873b77cd68 0,0,0,0,0,0:3:f4300909090909090909090900 0,0,0,0,0,0:3:f430b919191919191919191910",
        // corrected bit errors
        "07ab20d621f7b3000a323c561a28cfd0fa065947e9f035f4dc1de54b2a6cf4f13fb467a31e2751 1,0,1,0,1,0:1:d72c30085ce6b396f3a0483d68 1,0,0,0,0,0:1:733880f6761e5ce6a144a77228",
        "263bce5171b3e51b8b711cac38a1d31da9bae97ccbab88614138251be8d31402d6241c346e53f1 1,0,1,0,1,0:1:573883d1318774da4c0758aec0 1,1,1,0,0,0:1:56bd4ffa60c5bd6802d5a3539a",
        // bad frames (Golay23 errors 3+3+2 / 3+3+3 > 6): not AMBE speech, dropped by osmo-ir77
        "e4cc88043e56c19f295f5f1666ca72f237a91636ffc425849342f9d8060f2603b2ad23c9698e1f 3,3,3,2,1,1:1:ad75791012eb260abe7ec5ca62 3,3,3,3,1,1:3:f52e4c1fd2234a28cd2bd733cc",
    )

    private fun parseFrame(s: String): Triple<IntArray, Int, IntArray> {
        val (e, t, h) = s.split(":")
        return Triple(e.split(",").map { it.toInt() }.toIntArray(), t.toInt(),
                      IridiumVoiceChannel.hexToBits(h).copyOf(IridiumVoiceChannel.INFO_BITS))
    }

    @Test fun matchesOsmoIr77OnRealFrames() {
        for (line in GOLDEN) {
            val parts = line.split(" ")
            val frames = IridiumVoiceChannel.decodeFrames(parts[0])
            assertEquals(2, frames.size)
            for (i in 0 until 2) {
                val (err, type, bits) = parseFrame(parts[1 + i])
                assertArrayEquals("errors ${parts[0]} f$i", err, frames[i].errors)
                assertEquals("type ${parts[0]} f$i", FrameType.entries[type], frames[i].type)
                assertArrayEquals("bits ${parts[0]} f$i", bits, frames[i].bits)
            }
        }
    }

    @Test fun reencodingErrorFreeFramesGivesTheOnAirPayload() {
        for (line in GOLDEN.take(7)) {
            val hex = line.substringBefore(" ")
            val frames = IridiumVoiceChannel.decodeFrames(hex)
            assertEquals(hex, IridiumVoiceChannel.encode(frames.map { it.bits }))
        }
    }

    @Test fun badFramesAreReplacedBySilence() {
        val bad = GOLDEN.last().substringBefore(" ")
        val frames = IridiumVoiceChannel.decodeFrames(bad)
        assertFalse(frames[0].ok); assertFalse(frames[1].ok)
        val out = IridiumVoiceChannel.decode(bad)
        val silence = IridiumVoiceChannel.packBits(IridiumVoiceChannel.SILENCE_FRAME)
        for (w in out) assertArrayEquals(silence, w)
        assertEquals(FrameType.SILENCE, IridiumVoiceChannel.classify(IridiumVoiceChannel.SILENCE_FRAME))
    }

    @Test fun interleaverIsAPermutation() {
        val pos = IridiumVoiceChannel.IL_POS
        assertEquals(IridiumVoiceChannel.CODED_BITS, pos.size)
        assertEquals((0 until IridiumVoiceChannel.CODED_BITS).toList(), pos.sorted())
        // first row of the 24-row block: 0, 7, ..., 84 (+7 x12) then 90, ..., 150 (+6 x11)
        assertEquals((0..84 step 7).toList() + (90..150 step 6).toList(), pos.take(24))
        // frame 0 = even superframe bits, frame 1 = odd
        val sb = IntArray(312) { it and 1 }
        assertTrue(IridiumVoiceChannel.deinterleave(sb, 0).all { it == 0 })
        assertTrue(IridiumVoiceChannel.deinterleave(sb, 1).all { it == 1 })
    }

    @Test fun roundTripPreservesBitOrder() {
        val rnd = Random(77)
        repeat(200) {
            val src = List(2) { IntArray(IridiumVoiceChannel.INFO_BITS) { rnd.nextInt(2) } }
            val hex = IridiumVoiceChannel.encode(src)
            assertEquals(78, hex.length)
            val out = IridiumVoiceChannel.decodeFrames(hex)
            for (i in 0 until 2) {
                assertArrayEquals(src[i], out[i].bits)
                assertArrayEquals(IntArray(6), out[i].errors)
            }
            // public API: 2 frames x 2 Longs, same bits
            val packed = IridiumVoiceChannel.decode(hex)
            assertEquals(2, packed.size)
            for (i in 0 until 2) {
                if (!out[i].ok) continue
                assertEquals(IridiumVoiceChannel.WORDS_PER_FRAME, packed[i].size)
                assertArrayEquals(src[i], IridiumVoiceChannel.unpackBits(packed[i], IridiumVoiceChannel.INFO_BITS))
            }
        }
    }

    @Test fun correctsChannelErrors() {
        val rnd = Random(5)
        val src = List(2) { IntArray(IridiumVoiceChannel.INFO_BITS) { rnd.nextInt(2) } }
        val sb = IridiumVoiceChannel.hexToBits(IridiumVoiceChannel.encode(src))
        // coded-bit index k of frame f sits at superframe bit 2*IL_POS[k] + f
        fun flip(f: Int, k: Int) { val p = 2 * IridiumVoiceChannel.IL_POS[k] + f; sb[p] = sb[p] xor 1 }
        for (f in 0 until 2) {
            listOf(1, 9, 20).forEach { flip(f, it) }           // Golay24: 3 errors
            listOf(24, 30, 46).forEach { flip(f, it) }         // Golay23 #1: 3 errors (scrambled area)
            listOf(50, 60).forEach { flip(f, it) }             // Golay23 #2: 2 errors
            flip(f, 80)                                        // Golay23 #3: 1 error
            flip(f, 100); flip(f, 110)                         // each Hamming(15,11): 1 error
        }
        val out = IridiumVoiceChannel.decodeFrames(IridiumVoiceChannel.bitsToHex(sb))
        for (i in 0 until 2) {
            assertArrayEquals(src[i], out[i].bits)
            assertArrayEquals(intArrayOf(3, 3, 2, 1, 1, 1), out[i].errors)
            assertTrue(out[i].ok)
        }
    }

    @Test fun packBitsIsMsbFirst() {
        val b = IntArray(103)
        b[0] = 1; b[63] = 1; b[64] = 1; b[102] = 1
        val w = IridiumVoiceChannel.packBits(b)
        assertEquals(2, w.size)
        assertEquals(Long.MIN_VALUE or 1L, w[0])                   // bits 0 and 63
        assertEquals(Long.MIN_VALUE or (1L shl 25), w[1])          // bit 64 -> MSB, bit 102 -> 63-38
        assertArrayEquals(b, IridiumVoiceChannel.unpackBits(w, 103))
        // packed words read as hex are the golden 103-bit hex strings
        val (_, _, bits) = parseFrame(GOLDEN[0].split(" ")[1])
        val p = IridiumVoiceChannel.packBits(bits)
        assertEquals("97a9344580fd9939a22b8c3da8", "%016x%016x".format(p[0], p[1]).take(26))
    }
}
