// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui

import android.Manifest
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.hardware.usb.UsbManager
import android.os.Build
import android.os.Bundle
import android.view.WindowManager
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.activity.viewModels
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import com.hamidi.pocketsdr.ui.components.isLandscape
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.Row
import androidx.compose.material3.VerticalDivider
import androidx.compose.material3.NavigationRailItemDefaults
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.ContextCompat
import androidx.core.view.WindowCompat
import androidx.compose.ui.graphics.toArgb
import androidx.compose.runtime.SideEffect
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.ui.components.SdrIcons
import com.hamidi.pocketsdr.ui.screens.DeviceScreen
import com.hamidi.pocketsdr.ui.screens.MapScreen
import com.hamidi.pocketsdr.ui.screens.PositionScreen
import com.hamidi.pocketsdr.ui.screens.RtkScreen
import com.hamidi.pocketsdr.ui.screens.RtkSetupScreen
import com.hamidi.pocketsdr.ui.screens.SettingsScreen
import com.hamidi.pocketsdr.ui.screens.SpectrumScreen
import com.hamidi.pocketsdr.ui.screens.TrackingScreen
import com.hamidi.pocketsdr.ui.theme.PocketSdrTheme
import com.hamidi.pocketsdr.ui.theme.Sdr

class MainActivity : ComponentActivity() {
    private val vm: MainViewModel by viewModels()

    private val usbReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) = vm.refreshDevice()
    }

    private val notifPermission =
        registerForActivityResult(ActivityResultContracts.RequestPermission()) { }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Inmarsat page audio: phone speaker (16-bit mono stream)
        com.hamidi.pocketsdr.core.AudioOut.target = "phone speaker"
        com.hamidi.pocketsdr.core.AudioOut.open = { rate ->
            runCatching {
                val min = android.media.AudioTrack.getMinBufferSize(rate,
                    android.media.AudioFormat.CHANNEL_OUT_MONO, android.media.AudioFormat.ENCODING_PCM_16BIT)
                val t = android.media.AudioTrack.Builder()
                    .setAudioFormat(android.media.AudioFormat.Builder()
                        .setSampleRate(rate).setEncoding(android.media.AudioFormat.ENCODING_PCM_16BIT)
                        .setChannelMask(android.media.AudioFormat.CHANNEL_OUT_MONO).build())
                    .setBufferSizeInBytes(maxOf(min, rate)).build()
                t.play()
                object : com.hamidi.pocketsdr.core.AudioSink {
                    override fun write(pcm: ShortArray) {
                        val written = t.write(pcm, 0, pcm.size, android.media.AudioTrack.WRITE_BLOCKING)
                        if (written < 0) throw IllegalStateException("AudioTrack write failed: $written")
                    }
                    override fun close() { t.stop(); t.release() }
                }
            }.getOrNull()
        }
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            notifPermission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
        ContextCompat.registerReceiver(
            this, usbReceiver,
            IntentFilter().apply {
                addAction(UsbManager.ACTION_USB_DEVICE_ATTACHED)
                addAction(UsbManager.ACTION_USB_DEVICE_DETACHED)
            },
            ContextCompat.RECEIVER_EXPORTED, // system broadcasts
        )
        setContent {
            val st by vm.settings.collectAsStateWithLifecycle()
            Sdr.isLight = st.lightTheme
            SideEffect {
                window.statusBarColor = Sdr.Ground.toArgb()
                window.navigationBarColor = Sdr.Nav.toArgb()
                WindowCompat.getInsetsController(window, window.decorView).apply {
                    isAppearanceLightStatusBars = st.lightTheme
                    isAppearanceLightNavigationBars = st.lightTheme
                }
            }
            PocketSdrTheme { App(vm) }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        vm.refreshDevice() // launched again by USB_DEVICE_ATTACHED
    }

    override fun onDestroy() {
        unregisterReceiver(usbReceiver)
        super.onDestroy()
    }

    @Composable
    private fun App(vm: MainViewModel) {
        val rx by vm.receiver.collectAsStateWithLifecycle()
        val settings by vm.settings.collectAsStateWithLifecycle()
        val toast by vm.toast.collectAsStateWithLifecycle()
        var tab by rememberSaveable { mutableIntStateOf(0) }
        var rtkSetup by rememberSaveable { mutableStateOf(false) }
        var labOpen by rememberSaveable { mutableStateOf(false) }
        var iridiumOpen by rememberSaveable { mutableStateOf(false) }
        var inmarsatOpen by rememberSaveable { mutableStateOf(false) }

        // Keep the screen on while running, if enabled in Settings
        LaunchedEffect(rx.state, settings.keepScreenOn) {
            if (rx.state == ReceiverState.RUNNING && settings.keepScreenOn) {
                window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            } else {
                window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
            }
        }
        LaunchedEffect(toast) {
            toast?.let {
                Toast.makeText(this@MainActivity, it, Toast.LENGTH_LONG).show()
                vm.toastShown()
            }
        }

        val content: @Composable () -> Unit = {
            when (tab) {
                0 -> DeviceScreen(vm)
                1 -> SpectrumScreen(vm)
                2 -> TrackingScreen(vm)
                3 -> PositionScreen(vm)
                4 -> MapScreen(vm)
                5 -> if (rtkSetup) RtkSetupScreen(vm) { rtkSetup = false }
                     else RtkScreen(vm) { rtkSetup = true }
                else -> if (labOpen) com.hamidi.pocketsdr.ui.screens.LabScreen(vm) { labOpen = false }
                        else if (iridiumOpen) com.hamidi.pocketsdr.ui.screens.IridiumScreen(vm) { iridiumOpen = false }
                        else if (inmarsatOpen) com.hamidi.pocketsdr.ui.screens.InmarsatScreen(vm) { inmarsatOpen = false }
                        else SettingsScreen(vm, onOpenLab = { labOpen = true }, onOpenIridium = { iridiumOpen = true },
                                            onOpenInmarsat = { inmarsatOpen = true })
            }
        }
        if (isLandscape()) {
            Row(Modifier.fillMaxSize().background(Sdr.Ground).statusBarsPadding().navigationBarsPadding()) {
                NavigationRail(containerColor = Sdr.Nav) {
                  Column(Modifier.fillMaxHeight().verticalScroll(rememberScrollState()),
                         verticalArrangement = Arrangement.spacedBy(0.dp)) {
                    tabs.forEachIndexed { i, (label, icon) ->
                        NavigationRailItem(
                            selected = tab == i,
                            onClick = { tab = i },
                            icon = { Icon(icon, contentDescription = label) },
                            label = { Text(label, fontSize = 10.sp) },
                            colors = NavigationRailItemDefaults.colors(
                                selectedIconColor = Sdr.Amber, selectedTextColor = Sdr.Amber,
                                unselectedIconColor = Sdr.Muted, unselectedTextColor = Sdr.Muted,
                                indicatorColor = Sdr.Nav,
                            ),
                        )
                    }
                  }
                }
                VerticalDivider(color = Sdr.Line)
                Box(Modifier.weight(1f).fillMaxHeight().clipToBounds()) { content() }
            }
        } else {
            Column(Modifier.fillMaxSize().background(Sdr.Ground).statusBarsPadding()) {
                Box(Modifier.weight(1f).fillMaxWidth().clipToBounds()) { content() }
                HorizontalDivider(color = Sdr.Line)
                NavigationBar(
                    containerColor = Sdr.Nav, tonalElevation = 0.dp,
                    modifier = Modifier.navigationBarsPadding().height(72.dp),
                ) {
                    tabs.forEachIndexed { i, (label, icon) ->
                        NavigationBarItem(
                            selected = tab == i,
                            onClick = { tab = i },
                            icon = { Icon(icon, contentDescription = label) },
                            label = { Text(label, fontSize = 10.sp, maxLines = 1) },
                            colors = NavigationBarItemDefaults.colors(
                                selectedIconColor = Sdr.Amber, selectedTextColor = Sdr.Amber,
                                unselectedIconColor = Sdr.Muted, unselectedTextColor = Sdr.Muted,
                                indicatorColor = Sdr.Nav,
                            ),
                        )
                    }
                }
            }
        }
    }

    private val tabs: List<Pair<String, ImageVector>> = listOf(
        "Device" to SdrIcons.Device,
        "Spectrum" to SdrIcons.Spectrum,
        "Tracking" to SdrIcons.Tracking,
        "Position" to SdrIcons.Position,
        "Map" to SdrIcons.Map,
        "RTK" to SdrIcons.Rtk,
        "Settings" to SdrIcons.Settings,
    )
}
