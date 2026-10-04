// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.usb

import android.content.Context
import android.hardware.usb.UsbConstants
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbManager
import android.util.Log

/**
 * Loads the FX2LP firmware into the RAM of a blank EZ-USB (04B4:8613), like `cycfx2prog prg:… run`
 * on a PC: the boot ROM always accepts the Cypress vendor request 0xA0 (write internal RAM).
 * After the load the board re-enumerates as 04B4:1004 with the Pocket SDR protocol.
 * Used when the firmware is not stored in the board EEPROM.
 */
object FirmwareLoader {
    private const val TAG = "FirmwareLoader"
    private const val REQ_FIRMWARE_LOAD = 0xA0
    private const val CPUCS = 0xE600
    private const val CHUNK = 64
    const val FIRMWARE_ASSET = "firmware/my_fw.ihx"

    /** Parses Intel HEX data records into (address, bytes) segments. */
    fun parseIhx(text: String): List<Pair<Int, ByteArray>> {
        val out = mutableListOf<Pair<Int, ByteArray>>()
        for (raw in text.lineSequence()) {
            val line = raw.trim()
            if (!line.startsWith(":") || line.length < 11) continue
            val n = line.substring(1, 3).toInt(16)
            val addr = line.substring(3, 7).toInt(16)
            val type = line.substring(7, 9).toInt(16)
            if (type == 1) break
            if (type != 0) continue
            val data = ByteArray(n) { i -> line.substring(9 + 2 * i, 11 + 2 * i).toInt(16).toByte() }
            out += addr to data
        }
        return out
    }

    /** Returns null on success, or an error message. The device must already have USB permission. */
    fun load(ctx: Context, dev: UsbDevice): String? {
        val usb = ctx.getSystemService(Context.USB_SERVICE) as UsbManager
        val hex = runCatching { ctx.assets.open(FIRMWARE_ASSET).bufferedReader().readText() }
            .getOrElse { return "Firmware file missing in the app (${FIRMWARE_ASSET})" }
        val segments = parseIhx(hex)
        if (segments.isEmpty()) return "Firmware file is empty"
        val conn = usb.openDevice(dev) ?: return "Cannot open the blank FX2 (permission?)"
        try {
            val out = UsbConstants.USB_DIR_OUT or UsbConstants.USB_TYPE_VENDOR
            fun write(addr: Int, data: ByteArray, off: Int, len: Int): Boolean {
                val buf = data.copyOfRange(off, off + len)
                return conn.controlTransfer(out, REQ_FIRMWARE_LOAD, addr, 0, buf, len, 1000) == len
            }
            if (!write(CPUCS, byteArrayOf(1), 0, 1)) return "Cannot stop the 8051 (CPUCS)"
            var total = 0
            for ((addr, data) in segments) {
                var off = 0
                while (off < data.size) {
                    val len = minOf(CHUNK, data.size - off)
                    if (!write(addr + off, data, off, len)) {
                        return "Firmware write failed at 0x%04X".format(addr + off)
                    }
                    off += len
                    total += len
                }
            }
            // releasing the reset starts the firmware, which re-enumerates as 04B4:1004
            write(CPUCS, byteArrayOf(0), 0, 1)
            Log.i(TAG, "firmware loaded: $total bytes, ${segments.size} records")
            return null
        } finally {
            conn.close()
        }
    }
}
