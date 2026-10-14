// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.desktop

import android.app.Application
import com.hamidi.pocketsdr.core.ReceiverEngine
import kotlin.test.Test
import kotlin.test.assertEquals
import kotlin.test.assertFailsWith
import kotlin.test.assertTrue

/** "Open a config file…": import, listing and reading of user configs (shared engine code). */
class ConfImportTest {
    private val ctx = object : Application() {}
    private val conf = """
        # my own config
        [CH1]
        INT_PLL = 1
        NDIV = 26138
        RDIV = 400
        [CH2]
        INT_PLL = 1
        NDIV = 1023
        RDIV = 20
    """.trimIndent()

    @Test fun importedConfIsListedReadAndSelectable() {
        val name = ReceiverEngine.importConf(ctx, "/somewhere/my board (test).conf", conf)
        assertEquals("my_board__test_.conf", name)                // safe file name
        assertTrue(name in ReceiverEngine.confFiles(ctx))        // listed with the bundled ones
        assertTrue("pocket_board_L1L2_24MHz.conf" in ReceiverEngine.confFiles(ctx))
        assertEquals(conf, ReceiverEngine.confText(ctx, name))    // read back for the receiver
    }

    @Test fun notAConfigIsRefused() {
        val e = assertFailsWith<IllegalArgumentException> { ReceiverEngine.importConf(ctx, "notes.txt", "hello") }
        assertTrue("Not a Pocket SDR config" in e.message!!)
    }

    @Test fun bundledConfStillReadable() {
        assertTrue(ReceiverEngine.confText(ctx, "pocket_board_L1B1_24MHz.conf")!!.contains("NDIV            =   26138"))
    }
}
