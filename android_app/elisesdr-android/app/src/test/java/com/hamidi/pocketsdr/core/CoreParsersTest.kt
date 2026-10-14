// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Pure-JVM tests of the parsers (no device, no native library). */
class CoreParsersTest {

    // ---- Iridium BCH(31,21) ----------------------------------------------------------

    /** Systematic encoding: data << 10 | remainder of (data << 10) by g(x) = 1207 (toolkit). */
    private fun bchEncode(data: Int): Int {
        var r = data shl 10
        for (i in 30 downTo 10) if ((r ushr i) and 1 == 1) r = r xor (1207 shl (i - 10))
        return (data shl 10) or (r and 0x3FF)
    }

    @Test fun bchCorrectsUpToTwoErrors() {
        val data = 0x1A2B3C and 0x1FFFFF
        val cw = bchEncode(data)
        assertEquals(0, IridiumBch.syndrome(cw))
        assertEquals(data, IridiumBch.decode(cw))
        assertEquals(data, IridiumBch.decode(cw xor (1 shl 3)))
        assertEquals(data, IridiumBch.decode(cw xor (1 shl 3) xor (1 shl 27)))
    }

    // ---- Iridium frame parser -----------------------------------------------------------
    // Vectors made with the iridium-toolkit de-interleavers and BCH (bitsparser.py, bch.py):
    // the toolkit decodes exactly these fields from them.

    private fun bits(s: String) = IntArray(s.length) { s[it] - '0' }
    private val accessDl = "001100000011000011110011"

    @Test fun ringAlertIsDecoded() {
        val p = IridiumFrameParser.parse(bits(accessDl + IridiumVectors.IRA))
        assertEquals(IridiumMsgType.IRA, p.msgType)
        val ira = p.ira!!
        assertEquals(42, ira.satId); assertEquals(17, ira.beamId)
        assertEquals(1200, ira.xKm); assertEquals(-900, ira.yKm); assertEquals(1000, ira.zKm)
        assertEquals(listOf(IraPage(0xDEADBEEFL, 5)), ira.pages)
        assertEquals(0, p.bchErrors)
    }

    @Test fun ringAlertWithOneAndTwoBitErrorsIsCorrected() {
        for (flips in listOf(intArrayOf(5), intArrayOf(5, 40), intArrayOf(9))) {      // data bits (bit 2 is a parity bit)
            val f = bits(accessDl + IridiumVectors.IRA)
            // header blocks must be exact (toolkit default): errors only after the first 96 bits
            for (k in flips) f[24 + 96 + k % 64] = 1 - f[24 + 96 + k % 64]
            val p = IridiumFrameParser.parse(f)
            assertEquals(IridiumMsgType.IRA, p.msgType)
            assertEquals(listOf(IraPage(0xDEADBEEFL, 5)), p.ira!!.pages)
            assertEquals(flips.size, p.bchErrors)
        }
    }

    @Test fun broadcastGivesSatelliteAndIridiumTime() {
        val p = IridiumFrameParser.parse(bits(accessDl + IridiumVectors.IBC))
        assertEquals(IridiumMsgType.IBC, p.msgType)
        assertEquals(42, p.ibc!!.satId); assertEquals(17, p.ibc!!.beamId)
        assertEquals(0x0ABCDEF0L, p.ibc!!.iriTime)
    }

    @Test fun voiceLcwAndPayloadAreDecoded() {
        val p = IridiumFrameParser.parse(bits(accessDl + IridiumVectors.LCW))
        assertEquals(IridiumMsgType.VOICE, p.msgType)
        assertEquals("voice", p.frameKind)
        assertEquals("sync status=1 dtoa=513 dfoa=77", p.lcw!!.content)
        assertEquals(IridiumVectors.VOICE_HEX, p.ambeFrames.single().hex)
    }

    @Test fun randomPayloadIsNotDecoded() {
        val rnd = java.util.Random(7)
        var n = 0
        repeat(2000) {
            val f = bits(accessDl) + IntArray(400) { rnd.nextInt(2) }
            if (IridiumFrameParser.parse(f).msgType != IridiumMsgType.UNKNOWN) n++
        }
        assertTrue("false decodes: $n / 2000", n <= 2)
    }

    @Test fun wrongAccessCodeIsRejected() {
        val frame = bits("010101010101010101010101" + IridiumVectors.IRA)
        assertEquals(IridiumMsgType.UNKNOWN, IridiumFrameParser.parse(frame).msgType)
    }

    @Test fun iridiumEpochIsEra3() {
        assertEquals(1_739_556_857_000L, IridiumFrameParser.lbfcToUtcMs(0))      // 2025-02-14 18:14:17 UTC
        assertEquals(1_739_556_857_090L, IridiumFrameParser.lbfcToUtcMs(1))      // 90 ms ticks
    }

    // ---- Receiver status parsing --------------------------------------------------------

    @Test fun glonassAndLowSatellitesAreKept() {
        val text = "R05\tG1CA\t-3\t1\t41.2\t-1520.0\t12.5\t1\t-4.0\t250.0\t0\n" +   // GLONASS FCN -3, el < 0
                   "R07\tG1CA\t0\t1\t39.0\t800.0\t3.0\t0\t-1.0\t0.0\t0\n" +           // FCN 0, el unknown
                   "G12\tL1CA\t12\t1\t45.0\t2100.0\t30.0\t1\t35.0\t120.0\t1\n"
        val chs = ChannelStatus.parseAll(text)
        assertEquals(listOf("R05", "R07", "G12"), chs.map { it.sat })
        assertTrue(chs[2].used)
    }

    @Test fun corruptedChannelLineIsDropped() {
        val chs = ChannelStatus.parseAll("G12\tL1CA\t12\t1\tnan\t2100.0\t30.0\t1\t35.0\t120.0\t1\n")
        assertTrue(chs.isEmpty())
    }

    @Test fun pvtWithoutValidPositionIsNull() {
        assertNull(PvtSolution.parse("2026/10/09 20:00:00.000\tnan\t6.0\t300.0\t5\t8\t1"))
    }

    // ---- Signals / memory guard ---------------------------------------------------------

    @Test fun l2clAt24MHzIsRefused() {
        val fs = Signals.confFs("pocket_board_E5bL2_24MHz.conf")
        assertEquals(24e6, fs, 0.0)
        assertTrue(Signals.channelMemoryBytes(listOf("L2CL"), fs) > 10e9)          // ~35 GB
        assertTrue(Signals.channelMemoryBytes(listOf("L1CA", "E1B"), fs) < 200e6)
    }

    @Test fun l1b1ConfPutsGpsGalileoAndBeidouOnCh1() {
        // assets are read from the module directory (Gradle unit-test working dir)
        val text = java.io.File("src/main/assets/conf/pocket_board_L1B1_24MHz.conf").readText()
        val los = Signals.confLo(text)
        assertEquals(1568.28e6, los[0], 1.0)
        assertEquals(1227.60e6, los[1], 1.0)
        assertEquals("-RFCH L1CA:1 -RFCH E1B:1 -RFCH B1I:1", Signals.rfchOptions(listOf("L1CA", "E1B", "B1I"), los))
    }

    @Test fun eachSignalGoesToOneRfChannel() {
        val opt = Signals.rfchOptions(listOf("L1CA"), listOf(1575.42e6, 1575.42e6))
        assertEquals("-RFCH L1CA:1", opt)
    }
}
