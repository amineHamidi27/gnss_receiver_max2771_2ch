// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux version of usb/UsbFrontEnd.kt (same API): the front-end is found in /sys/bus/usb/devices,
// the native receiver opens it with libusb. Access needs a udev rule (see linux_app/README.md).

package com.hamidi.pocketsdr.usb

import android.content.Context
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbDeviceConnection
import java.io.File

/** Description of a connected Pocket SDR front-end. */
data class FrontEndInfo(
    val name: String,
    val vid: Int,
    val pid: Int,
    val chip: String,
    val hasPermission: Boolean,
) {
    val vidPid: String get() = "%04X:%04X".format(vid, pid)
}

class UsbFrontEnd(@Suppress("UNUSED_PARAMETER") context: Context) {

    private fun scan(): List<UsbDevice> =
        (File("/sys/bus/usb/devices").listFiles() ?: emptyArray()).mapNotNull { d ->
            fun rd(n: String) = runCatching { File(d, n).readText().trim() }.getOrNull()
            val vid = rd("idVendor")?.toIntOrNull(16) ?: return@mapNotNull null
            val pid = rd("idProduct")?.toIntOrNull(16) ?: return@mapNotNull null
            val bus = rd("busnum")?.toIntOrNull() ?: return@mapNotNull null
            val dev = rd("devnum")?.toIntOrNull() ?: return@mapNotNull null
            UsbDevice(vid, pid, "/dev/bus/usb/%03d/%03d".format(bus, dev), rd("manufacturer"), rd("product"), d.path)
        }

    fun find(): UsbDevice? = scan().firstOrNull { isPocketSdr(it) }

    /** Blank EZ-USB FX2 (no firmware in EEPROM): the app loads the firmware into its RAM. */
    fun findBlankFx2(): UsbDevice? = scan().firstOrNull { it.vendorId == VID_CYPRESS && it.productId == PID_FX2_BLANK }

    fun info(dev: UsbDevice): FrontEndInfo = FrontEndInfo(
        name = listOfNotNull(dev.manufacturerName, dev.productName).joinToString(" ").ifBlank { "MAX2771 front-end" },
        vid = dev.vendorId,
        pid = dev.productId,
        chip = if (dev.productId == PID_FX3) "EZ-USB FX3" else "EZ-USB FX2LP",
        hasPermission = hasPermission(dev),
    )

    /** Read/write access to the device node (udev rule or plugdev group). */
    fun hasPermission(dev: UsbDevice): Boolean = File(dev.deviceName).let { it.canRead() && it.canWrite() }

    /** No permission dialog on Linux: either the udev rule gives access, or it does not. */
    fun requestPermission(dev: UsbDevice, onResult: (Boolean) -> Unit) = onResult(hasPermission(dev))

    /** The native receiver opens the device itself (libusb, first Pocket SDR device). */
    fun open(dev: UsbDevice): UsbDeviceConnection? =
        if (hasPermission(dev)) UsbDeviceConnection.forLibusb() else null

    companion object {
        const val VID_CYPRESS = 0x04B4
        const val PID_FX2LP = 0x1004
        const val PID_FX3 = 0x00F1
        const val PID_FX2_BLANK = 0x8613

        fun isPocketSdr(d: UsbDevice) =
            d.vendorId == VID_CYPRESS && (d.productId == PID_FX2LP || d.productId == PID_FX3)
    }
}
