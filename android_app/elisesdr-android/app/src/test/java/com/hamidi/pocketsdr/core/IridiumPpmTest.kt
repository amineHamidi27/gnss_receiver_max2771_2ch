// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.core

import org.junit.Assert.assertEquals
import org.junit.Test

/** Receiver clock against Iridium time (IridiumPpm): a receiver restart must not mix two time origins. */
class IridiumPpmTest {
    private fun ibc(t: Double, lbfc: Long, wallMs: Long) = IridiumFrameEvent(
        t, wallMs, 1626.27e6, 40.0,
        ParsedFrame(IridiumMsgType.IBC, ibc = IbcInfo(satId = 1, beamId = 1, bcType = 0, iriTime = lbfc, slot = 0),
            bchErrors = 0))

    /** IBC every 4.32 s (48 frames of 90 ms) for [n] points, receiver clock [ppm] fast, time origin [t0]. */
    private fun feed(p: IridiumPpm, lbfc0: Long, n: Int, ppm: Double, t0: Double) {
        for (k in 0 until n) {
            val dIri = k * 48 * 0.090
            p.add(ibc(t0 + dIri * (1 + ppm * 1e-6), lbfc0 + k * 48L, 1_796_521_670_000L + (dIri * 1000).toLong()))
        }
    }

    @Test fun slopeIsTheClockError() {
        val p = IridiumPpm()
        feed(p, 1_000_000L, 100, 2.35, 50.0)
        assertEquals(2.35, p.ppm()!!, 0.01)
    }

    @Test fun receiverRestartStartsANewFit() {
        val p = IridiumPpm()
        feed(p, 1_000_000L, 60, 2.35, 500.0)                // 4 min, receiver at t = 500 s
        feed(p, 1_000_000L + 60 * 48 + 200, 60, 2.35, 3.0)  // restarted: its time starts again near 0
        assertEquals(1, p.restarts)
        assertEquals(60, p.count)
        assertEquals(2.35, p.ppm()!!, 0.01)
    }
}
