// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.service

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.hardware.usb.UsbDevice
import android.os.Build
import android.os.PowerManager
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import androidx.core.content.ContextCompat
import androidx.lifecycle.LifecycleService
import androidx.lifecycle.lifecycleScope
import com.hamidi.pocketsdr.R
import com.hamidi.pocketsdr.core.ReceiverEngine
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.data.SettingsStore
import com.hamidi.pocketsdr.ui.MainActivity
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Foreground service that keeps the receiver running with the screen off
 * or the app in background. The USB device comes in the start intent.
 */
class ReceiverService : LifecycleService() {

    private var wakeLock: PowerManager.WakeLock? = null
    private var stopping = false

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        super.onStartCommand(intent, flags, startId)
        when (intent?.action) {
            ACTION_START -> {
                val device = intent.usbDevice()
                if (device == null) {
                    stopSelf()
                    return START_NOT_STICKY
                }
                stopping = false
                goForeground("Starting…")
                acquireWakeLock()
                val settings = SettingsStore(this).settings.value
                lifecycleScope.launch {
                    val ok = ReceiverEngine.start(this@ReceiverService, device, settings)
                    if (!ok) shutdown() else observe()
                }
            }
            ACTION_STOP -> lifecycleScope.launch { shutdown() }
        }
        return START_NOT_STICKY
    }

    private fun observe() {
        lifecycleScope.launch {
            ReceiverEngine.state.collect { s ->
                when (s.state) {
                    ReceiverState.RUNNING -> {
                        val fix = s.pvt?.takeIf { it.hasFix }?.let { "${it.statLabel} · ${it.nsUsed} sats" }
                            ?: "No fix"
                        updateNotification("${s.rf.nlock} ch locked · $fix")
                    }
                    ReceiverState.IDLE, ReceiverState.FINISHED, ReceiverState.ERROR -> shutdown()
                    else -> Unit
                }
            }
        }
    }

    private suspend fun shutdown() {
        if (stopping) return
        stopping = true
        withContext(Dispatchers.Default) { ReceiverEngine.stop() }
        wakeLock?.takeIf { it.isHeld }?.release()
        wakeLock = null
        ServiceCompat.stopForeground(this, ServiceCompat.STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun goForeground(text: String) {
        createChannel()
        val type = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE
        } else 0
        ServiceCompat.startForeground(this, NOTIF_ID, buildNotification(text), type)
    }

    private fun updateNotification(text: String) {
        getSystemService(NotificationManager::class.java).notify(NOTIF_ID, buildNotification(text))
    }

    private fun buildNotification(text: String): Notification {
        val open = PendingIntent.getActivity(
            this, 0, Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val stop = PendingIntent.getService(
            this, 1, Intent(this, ReceiverService::class.java).setAction(ACTION_STOP),
            PendingIntent.FLAG_IMMUTABLE,
        )
        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setSmallIcon(R.drawable.ic_notification)
            .setContentTitle(getString(R.string.notif_running))
            .setContentText(text)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setContentIntent(open)
            .addAction(0, "Stop", stop)
            .build()
    }

    private fun createChannel() {
        val nm = getSystemService(NotificationManager::class.java)
        if (nm.getNotificationChannel(CHANNEL_ID) == null) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL_ID, getString(R.string.notif_channel),
                    NotificationManager.IMPORTANCE_LOW),
            )
        }
    }

    private fun acquireWakeLock() {
        val pm = getSystemService(PowerManager::class.java)
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "EliseSDR:receiver").apply {
            setReferenceCounted(false)
            acquire(WAKELOCK_MAX_MS)       // released at stop; the timeout is only a safety net
        }
    }

    override fun onDestroy() {
        wakeLock?.takeIf { it.isHeld }?.release()
        super.onDestroy()
    }

    companion object {
        private const val ACTION_START = "com.hamidi.pocketsdr.START"
        private const val ACTION_STOP = "com.hamidi.pocketsdr.STOP"
        private const val EXTRA_DEVICE = "device"
        private const val CHANNEL_ID = "receiver"
        private const val NOTIF_ID = 1
        private const val WAKELOCK_MAX_MS = 24L * 3600 * 1000   // longest session expected

        fun start(ctx: Context, device: UsbDevice) {
            val i = Intent(ctx, ReceiverService::class.java)
                .setAction(ACTION_START)
                .putExtra(EXTRA_DEVICE, device)
            ContextCompat.startForegroundService(ctx, i)
        }

        fun stop(ctx: Context) {
            ctx.startService(Intent(ctx, ReceiverService::class.java).setAction(ACTION_STOP))
        }

        @Suppress("DEPRECATION")
        private fun Intent.usbDevice(): UsbDevice? =
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
                getParcelableExtra(EXTRA_DEVICE, UsbDevice::class.java)
            } else getParcelableExtra(EXTRA_DEVICE)
    }
}
