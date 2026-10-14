// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import org.junit.Assume.assumeTrue
import org.junit.Test
import java.io.File

/**
 * Comparison with iridium-toolkit on real frames (gr-iridium RAW lines): writes one canonical
 * line per frame, in the format of the toolkit-side script, to compare with diff. Runs only when
 * IRIDIUM_RAW (input) and IRIDIUM_OUT (output) are set: the recordings contain other people's
 * communications and stay out of the repository.
 */
class IridiumGoldenTest {
    private val line = Regex("""(RAW|RWA|NC1): ([^ ]*) (-?[\d.]+) (\d+) (?:N:([+-]?\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)|A:(\w+)) [IL]:(\w+) +(\d+)% ([\d.]+|inf|nan) +(\d+) ([\[\]<> 01]+)(.*)""")

    @Test fun canonicalOutput() {
        val inp = System.getenv("IRIDIUM_RAW"); val out = System.getenv("IRIDIUM_OUT")
        assumeTrue(inp != null && out != null)
        File(out!!).printWriter().use { w ->
            File(inp!!).useLines { lines ->
                lines.forEachIndexed { i, l -> w.println("$i ${canon(l)}") }
            }
        }
    }

    private fun canon(l: String): String {
        val m = line.matchEntire(l) ?: return "ERR"
        if (m.groupValues[13].isNotEmpty() || m.groupValues[1] == "NC1") return "ERR"
        val s = m.groupValues[12].filter { it == '0' || it == '1' }
        val raw = IntArray(s.length) { s[it] - '0' }
        if (m.groupValues[1] != "RWA") for (k in 0 until raw.size - 1 step 2) {   // symbol_reverse
            val t = raw[k]; raw[k] = raw[k + 1]; raw[k + 1] = t
        }
        return canonOf(IridiumFrameParser.parse(raw, m.groupValues[4].toDouble()))
    }
}

/** One-line summary of a parsed frame, in the format of the toolkit-side script (canon.py). */
internal fun canonOf(p: ParsedFrame): String {
    fun n(v: Any?) = v?.toString() ?: "-"
    if (p.error != null) return "ERR"
    return when (p.msgType) {
        IridiumMsgType.UNKNOWN -> "ERR"
        IridiumMsgType.IRA -> p.ira!!.let { a ->
            "IRA ${a.satId} ${a.beamId} ${a.xKm} ${a.yKm} ${a.zKm} " +
            a.pages.joinToString(",") { "%08x:%d".format(it.tmsi, it.mscId) }
        }
        IridiumMsgType.IBC -> p.ibc!!.let { "IBC ${it.bcType} ${n(it.satId)} ${n(it.beamId)} ${n(it.slot)} ${n(it.iriTime)}" }
        IridiumMsgType.ITL -> p.itl!!.let { t ->
            "ITL V${t.version} P${n(t.plane)} ${t.sat} ${t.mt} " +
            t.msg.joinToString(" ") { if (it.length == 7 && it.all { c -> c == '0' || c == '1' }) it.toInt(2).toString() else it }
        }
        IridiumMsgType.IDA -> p.ida!!.let { d ->
            "IDA ${if (p.uplink) 1 else 0} ${if (d.cont) 1 else 0} ${d.ctr} ${d.len} ${if (d.crcOk) 1 else 0} " +
            d.data.joinToString("") { "%02x".format(it.toInt() and 0xFF) }
        }
        IridiumMsgType.IMS -> p.ims!!.let { s ->
            when {
                s.ascii != null -> "MSG ${s.ric} ${s.fmt} ${s.seq} ${s.ctr}/${s.ctrMax} ${s.checksum} ${if (s.pktCsumOk) 1 else 0} ${s.ascii}"
                s.bcd != null -> "MS3 ${s.ric} ${s.seq} ${s.bcd}"
                else -> "IMS"
            }
        }
        IridiumMsgType.IAQ -> "IAQ"
        IridiumMsgType.LCW, IridiumMsgType.VOICE -> p.lcw!!.let {
            "LCW ${it.type} ${Integer.toBinaryString(it.lcw2).padStart(6, '0')} ${Integer.toBinaryString(it.lcw3).padStart(21, '0')}"
        }
    }
}
