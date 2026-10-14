// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import java.io.File
import java.nio.ByteBuffer
import java.nio.ByteOrder

/** WAV writer and call grouping (vocoder replaced by a fake: no native library). */
class VoiceAssemblerTest {
    @get:Rule val tmp = TemporaryFolder()

    private fun le(b: ByteArray) = ByteBuffer.wrap(b).order(ByteOrder.LITTLE_ENDIAN)
    private fun ascii(b: ByteArray, off: Int) = String(b, off, 4, Charsets.US_ASCII)

    @Test fun wavHeaderIs8kMono16Bit() {
        val pcm = ShortArray(720) { (it * 37).toShort() }
        val b = Wav.bytes(pcm, 8000)
        assertEquals(44 + 2 * 720, b.size)
        val h = le(b)
        assertEquals("RIFF", ascii(b, 0)); assertEquals(b.size - 8, h.getInt(4))
        assertEquals("WAVE", ascii(b, 8))
        assertEquals("fmt ", ascii(b, 12)); assertEquals(16, h.getInt(16))
        assertEquals(1, h.getShort(20).toInt())             // PCM
        assertEquals(1, h.getShort(22).toInt())             // mono
        assertEquals(8000, h.getInt(24))                    // sample rate
        assertEquals(16000, h.getInt(28))                   // byte rate
        assertEquals(2, h.getShort(32).toInt())             // block align
        assertEquals(16, h.getShort(34).toInt())            // bits per sample
        assertEquals("data", ascii(b, 36)); assertEquals(2 * 720, h.getInt(40))
        for (i in pcm.indices) assertEquals(pcm[i], h.getShort(44 + 2 * i))   // little-endian samples
    }

    /** Burst whose 2 frames carry [id] in word 0 (so the vocoder input order can be checked). */
    private fun burst(id: Long) = listOf(longArrayOf(id shl 8, 0), longArrayOf((id shl 8) or 1, 0))

    @Test fun groupsByGapSortsAndWritesWav() {
        val seen = ArrayList<LongArray>()
        val va = VoiceAssembler({ tmp.root }, { w -> seen += w; ShortArray(w.size / 2 * 360) { 1 } })
        val t0 = 1_700_000_000_000L
        // 5 bursts 90 ms apart, delivered out of order
        for (k in listOf(0, 2, 1, 3, 4)) va.add(t0 + 90L * k, burst(k.toLong()), false, 1621.5e6 + k)
        assertTrue(va.flushIfGap(t0 + 4 * 90 + 300).isEmpty())          // gap not exceeded yet
        val msgs = va.flushIfGap(t0 + 4 * 90 + 301)
        assertEquals(1, msgs.size)
        val m = msgs[0]
        assertEquals("Voice", m.kind); assertEquals(t0, m.wallMs)
        assertTrue(m.summary, m.summary.startsWith("Voice DL, 1621.500 MHz, 0.5 s, 5 bursts"))
        // vocoder got the 10 frames in time order
        assertEquals(1, seen.size)
        assertEquals(20, seen[0].size)
        for (k in 0 until 10) assertEquals((k / 2L shl 8) or (k % 2L), seen[0][2 * k])
        val f = File(m.content)
        assertTrue(f.exists())
        assertEquals(44L + 2 * 10 * 360, f.length())
        assertTrue(va.flushIfGap(t0 + 10_000).isEmpty())                // nothing left
    }

    @Test fun splitsDirectionsAndChannels() {
        val va = VoiceAssembler({ tmp.root }, { w -> ShortArray(w.size / 2 * 360) })
        val t0 = 1_000_000L
        for (k in 0 until 4) {
            va.add(t0 + 90L * k, burst(k.toLong()), false, 1621.50e6)    // DL
            va.add(t0 + 90L * k + 45, burst(k.toLong()), true, 1621.50e6) // UL, same channel
            va.add(t0 + 90L * k + 20, burst(k.toLong()), false, 1622.00e6) // other call
        }
        val msgs = va.flushIfGap(t0 + 10_000)
        assertEquals(3, msgs.size)
        assertEquals(setOf(false to "1621.500", true to "1621.500", false to "1622.000"),
                     msgs.map { it.uplink to it.summary.substringAfter(", ").substringBefore(" MHz") }.toSet())
    }

    @Test fun wallClockOnlyWhenNoKey() {
        val va = VoiceAssembler({ tmp.root }, { w -> ShortArray(w.size / 2 * 360) })
        va.add(0, burst(0)); va.add(200, burst(1)); va.add(400, burst(2))     // gaps < 300 ms: one call
        va.add(1000, burst(3))                                               // gap 600 ms: new call
        assertEquals(1, va.flushIfGap(800).size)
        assertEquals(1, va.flushAll().size)
    }

    @Test fun noOutputFolderStillReports() {
        val va = VoiceAssembler({ null }, { error("vocoder must not run without output") })
        va.add(0, burst(0))
        val m = va.flushAll().single()
        assertEquals("(no output folder)", m.content)
    }
}
