// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/**
 * Reassemblers against iridium-toolkit reassembler.py (modes ida, sbd, acars, msg, itlmap) on
 * real frames: writes the toolkit's output lines (without the date / time / frequency fields)
 * to IRIDIUM_OUT.<mode>. Runs only when IRIDIUM_RAW and IRIDIUM_OUT are set.
 */
class IridiumReassemblyGoldenTest {
    private val line = Regex("""(RAW|RWA): i-(\d+)-t1 (-?[\d.]+) (\d+) \S+ \S+ +\d+% \S+ +\d+ ([01 ]+)""")

    private fun asc(b: ByteArray, dot: Boolean) = buildString {
        for (x in b) {
            val c = x.toInt() and 0xFF
            when {
                c in 32..126 -> append(c.toChar())
                dot -> append('.')
                c == 0x0d -> append("\\r"); c == 0x0a -> append("\\n")
                else -> append("\\x{%02x}".format(c))
            }
        }
    }
    private fun hex(b: ByteArray, sep: String) = b.joinToString(sep) { "%02x".format(it.toInt() and 0xFF) }

    @Test fun reassemblerOutput() {
        val inp = System.getenv("IRIDIUM_RAW"); val out = System.getenv("IRIDIUM_OUT")
        assumeTrue(inp != null && out != null)
        val ida = IdaReassembler(); val sbd = SbdReassembler(); val pager = PagerReassembler(); val map = IridiumSatMap()
        val wIda = File("$out.ida").printWriter(); val wSbd = File("$out.sbd").printWriter()
        val wAcars = File("$out.acars").printWriter(); val wMsg = File("$out.msg").printWriter()
        File(inp!!).forEachLine { l ->
            val m = line.matchEntire(l) ?: return@forEachLine
            val s = m.groupValues[5].filter { it == '0' || it == '1' }
            val raw = IntArray(s.length) { s[it] - '0' }
            if (m.groupValues[1] == "RAW") for (k in 0 until raw.size - 1 step 2) { val t = raw[k]; raw[k] = raw[k + 1]; raw[k + 1] = t }
            val freq = m.groupValues[4].toDouble()
            val p = IridiumFrameParser.parse(raw, freq)
            // toolkit time: start + ms / 1000, ms printed with 4 decimals
            val t = m.groupValues[2].toDouble() + "%.4f".format(java.util.Locale.US, m.groupValues[3].toDouble()).toDouble() / 1000
            val e = IridiumFrameEvent(t, 0L, freq, 0.0, p)
            map.add(e)
            p.ims?.let { pager.add(t, 0L, it) }?.let { g ->
                wMsg.println("Message %07d %02d (len:%d) %3d    OK: %s".format(g.ric, g.seq, g.parts, g.csum,
                    asc(g.text.toByteArray(Charsets.ISO_8859_1), false)))
            }
            val pk = p.ida?.let { ida.add(t, freq, p.uplink, it) } ?: return@forEachLine
            val (data, ul, _) = pk
            wIda.println("${if (ul) "UL" else "DL"} ${hex(data, " ")} | ${asc(data, true)}")
            val sm = sbd.add(t, 0L, ul, data) ?: return@forEachLine
            val h = "%-8s <%s>".format("${if (sm.ul) "UL" else "DL"}[${sm.typ.filterIndexed { i, _ -> i % 4 == 3 }}]", hex(sm.prehdr, ":"))
            wSbd.println(if (sm.data.isNotEmpty()) "%-99s %s | %s".format(h, hex(sm.data, " "), asc(sm.data, true)) else h)
            val a = AcarsDecoder.decode(sm) ?: return@forEachLine
            val o = StringBuilder()
            o.append(if (a.hdr.isNotEmpty()) "[hdr: ${hex(a.hdr, "")}]" else "%-23s".format("")).append(' ')
            o.append("Dir:${if (a.ul) "UL" else "DL"} Mode:${a.mode} REG:%-7s ".format(a.reg))
            o.append(if (a.ack == "NAK") "NAK   " else "ACK:${a.ack} ")
            o.append("Label:").append(if (a.label == "_\u007f") "_?" else asc(a.label.toByteArray(Charsets.ISO_8859_1), false)).append(' ')
            o.append(a.labelName?.let { "($it)" } ?: "(?)").append(' ')
            o.append("bID:${asc(a.blockId.toByteArray(Charsets.ISO_8859_1), false)} ")
            if (a.ul) o.append("SEQ: ${asc((a.seq ?: "").toByteArray(Charsets.ISO_8859_1), false)}, FNO: ${asc((a.flight ?: "").toByteArray(Charsets.ISO_8859_1), false)} ")
            if (a.text.isNotEmpty()) o.append("[${asc(a.text.toByteArray(Charsets.ISO_8859_1), false)}]")
            if (a.cont) o.append(" CONT'd")
            wAcars.println(o)
        }
        listOf(wIda, wSbd, wAcars, wMsg).forEach { it.close() }
        File("$out.itlmap").printWriter().use { w ->
            map.slotTable().toSortedMap().forEach { (ps, sat) -> w.println("$ps $sat") }
        }
    }
}
