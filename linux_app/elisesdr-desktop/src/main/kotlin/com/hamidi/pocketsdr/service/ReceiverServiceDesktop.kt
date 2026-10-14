// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux version of service/ReceiverService.kt (same API). No foreground service on the desktop:
// the receiver runs as long as the window is open; it is stopped when it ends or fails.

package com.hamidi.pocketsdr.service

import android.content.Context
import android.hardware.usb.UsbDevice
import com.hamidi.pocketsdr.core.ReceiverEngine
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.data.SettingsStore
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

object ReceiverService {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private var watch: Job? = null

    fun start(ctx: Context, device: UsbDevice) {
        val settings = SettingsStore(ctx).settings.value
        scope.launch {
            val ok = ReceiverEngine.start(ctx, device, settings)
            if (!ok) { ReceiverEngine.stop(); return@launch }
            watch?.cancel()
            watch = scope.launch {
                ReceiverEngine.state.first {
                    it.state == ReceiverState.IDLE || it.state == ReceiverState.FINISHED || it.state == ReceiverState.ERROR
                }
                ReceiverEngine.stop()
            }
        }
    }

    fun stop(ctx: Context) {
        scope.launch { watch?.cancel(); ReceiverEngine.stop() }
    }
}
