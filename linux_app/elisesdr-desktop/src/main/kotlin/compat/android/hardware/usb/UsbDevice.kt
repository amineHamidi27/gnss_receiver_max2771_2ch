// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux desktop stand-ins for android.hardware.usb: a device found in /sys/bus/usb/devices.
// The native receiver opens it itself with libusb (no file descriptor to pass, fd = -1).

package android.hardware.usb

class UsbDevice(
    val vendorId: Int,
    val productId: Int,
    /** /dev/bus/usb/BBB/DDD */
    val deviceName: String,
    val manufacturerName: String?,
    val productName: String?,
    val sysfsPath: String,
)

class UsbDeviceConnection internal constructor() {
    /** No Android fd on Linux: Pocket SDR opens the device with libusb. */
    val fileDescriptor: Int get() = -1
    fun close() {}

    companion object {
        fun forLibusb() = UsbDeviceConnection()
    }
}
