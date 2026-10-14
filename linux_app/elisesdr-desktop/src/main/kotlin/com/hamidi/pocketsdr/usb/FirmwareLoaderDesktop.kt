// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux version of usb/FirmwareLoader.kt: loads the FX2LP firmware (assets/firmware/my_fw.ihx)
// into the RAM of a blank EZ-USB (04B4:8613) with cycfx2prog or fxload.

package com.hamidi.pocketsdr.usb

import android.content.Context
import android.hardware.usb.UsbDevice
import java.io.File
import java.util.concurrent.TimeUnit

object FirmwareLoader {
    const val FIRMWARE_ASSET = "firmware/my_fw.ihx"

    private fun which(cmd: String): String? = System.getenv("PATH").orEmpty().split(':')
        .map { File(it, cmd) }.firstOrNull { it.canExecute() }?.path

    /** Returns null on success, otherwise an error message for the user. */
    fun load(ctx: Context, dev: UsbDevice): String? {
        val ihx = File(ctx.cacheDir, "my_fw.ihx")
        runCatching { ctx.assets.open(FIRMWARE_ASSET).use { i -> ihx.outputStream().use { i.copyTo(it) } } }
            .onFailure { return "Firmware asset missing: $FIRMWARE_ASSET" }
        val busDev = dev.deviceName.removePrefix("/dev/bus/usb/").replace('/', '.')
        // cycfx2prog first (stable syntax), then fxload: the mbed-ce 2.x version has subcommands
        // ("load_ram"), the classic Linux fxload takes the device node
        val cmd = which("cycfx2prog")?.let { listOf(it, "-d=$busDev", "prg:${ihx.path}", "run") }
            ?: which("fxload")?.let { fx ->
                val help = runCatching { ProcessBuilder(fx, "--help").redirectErrorStream(true).start()
                    .inputStream.bufferedReader().readText() }.getOrDefault("")
                if ("load_ram" in help) listOf(fx, "load_ram", "-t", "FX2LP", "-I", ihx.path, "-D", "04b4:8613")
                else listOf(fx, "-t", "fx2lp", "-I", ihx.path, "-D", dev.deviceName)
            }
            ?: return "Blank FX2: install cycfx2prog (or fxload) to load the firmware"
        return runCatching {
            val p = ProcessBuilder(cmd).redirectErrorStream(true).start()
            val out = p.inputStream.bufferedReader().readText()
            if (!p.waitFor(20, TimeUnit.SECONDS)) { p.destroy(); "Firmware load timed out" }
            else if (p.exitValue() != 0) "Firmware load failed: ${out.trim().take(160)}"
            else null
        }.getOrElse { "Firmware load failed: ${it.message}" }
    }
}
