// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.usb

import android.app.PendingIntent
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.usb.UsbDevice
import android.hardware.usb.UsbDeviceConnection
import android.hardware.usb.UsbManager
import android.os.Build
import androidx.core.content.ContextCompat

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

/** Finds the Pocket SDR front-end on the USB bus and handles permission/open. */
class UsbFrontEnd(context: Context) {
    private val ctx = context.applicationContext
    private val usb = ctx.getSystemService(Context.USB_SERVICE) as UsbManager

    fun find(): UsbDevice? = usb.deviceList.values.firstOrNull { isPocketSdr(it) }

    /** Blank EZ-USB FX2 (no firmware in EEPROM): the app loads the firmware into its RAM. */
    fun findBlankFx2(): UsbDevice? = usb.deviceList.values.firstOrNull {
        it.vendorId == VID_CYPRESS && it.productId == PID_FX2_BLANK
    }

    fun info(dev: UsbDevice): FrontEndInfo {
        val perm = usb.hasPermission(dev)
        val name = if (perm) {
            listOfNotNull(dev.manufacturerName, dev.productName).joinToString(" ").ifBlank { null }
        } else null
        return FrontEndInfo(
            name = name ?: "MAX2771 front-end",
            vid = dev.vendorId,
            pid = dev.productId,
            chip = if (dev.productId == PID_FX3) "EZ-USB FX3" else "EZ-USB FX2LP",
            hasPermission = perm,
        )
    }

    fun hasPermission(dev: UsbDevice): Boolean = usb.hasPermission(dev)

    /** Ask the user for USB permission; [onResult] is called on the main thread. */
    fun requestPermission(dev: UsbDevice, onResult: (Boolean) -> Unit) {
        if (usb.hasPermission(dev)) {
            onResult(true)
            return
        }
        val receiver = object : BroadcastReceiver() {
            override fun onReceive(c: Context, intent: Intent) {
                if (intent.action != ACTION_USB_PERMISSION) return
                ctx.unregisterReceiver(this)
                onResult(intent.getBooleanExtra(UsbManager.EXTRA_PERMISSION_GRANTED, false))
            }
        }
        ContextCompat.registerReceiver(
            ctx, receiver, IntentFilter(ACTION_USB_PERMISSION),
            ContextCompat.RECEIVER_NOT_EXPORTED,
        )
        val flags = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            PendingIntent.FLAG_MUTABLE  // the system adds EXTRA_PERMISSION_GRANTED
        } else 0
        val pi = PendingIntent.getBroadcast(
            ctx, 0, Intent(ACTION_USB_PERMISSION).setPackage(ctx.packageName), flags,
        )
        usb.requestPermission(dev, pi)
    }

    /** Open the device. Keep the connection open while the receiver uses its fd. */
    fun open(dev: UsbDevice): UsbDeviceConnection? = usb.openDevice(dev)

    companion object {
        const val VID_CYPRESS = 0x04B4
        const val PID_FX2LP = 0x1004
        const val PID_FX3 = 0x00F1
        const val PID_FX2_BLANK = 0x8613
        private const val ACTION_USB_PERMISSION = "com.hamidi.pocketsdr.USB_PERMISSION"

        fun isPocketSdr(d: UsbDevice) =
            d.vendorId == VID_CYPRESS && (d.productId == PID_FX2LP || d.productId == PID_FX3)
    }
}
