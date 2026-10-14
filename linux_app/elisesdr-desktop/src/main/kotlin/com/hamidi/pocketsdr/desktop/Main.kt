// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR
//
// EliseSDR for Linux: main window. Same screens, navigation and theme as the Android app
// (ui/MainActivity.kt); the screens themselves are the Android sources.

package com.hamidi.pocketsdr.desktop

import android.app.Application
import android.content.res.Configuration
import androidx.activity.compose.DesktopBackDispatcher
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.NavigationRail
import androidx.compose.material3.NavigationRailItem
import androidx.compose.material3.NavigationRailItemDefaults
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.VerticalDivider
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.LocalConfiguration
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.DpSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.window.Window
import androidx.compose.ui.window.application
import androidx.compose.ui.window.rememberWindowState
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.ReceiverEngine
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.PlatformFiles
import com.hamidi.pocketsdr.ui.components.SdrIcons
import com.hamidi.pocketsdr.ui.screens.DeviceScreen
import com.hamidi.pocketsdr.ui.screens.IridiumScreen
import com.hamidi.pocketsdr.ui.screens.InmarsatScreen
import com.hamidi.pocketsdr.ui.screens.LabScreen
import com.hamidi.pocketsdr.ui.screens.MapScreen
import com.hamidi.pocketsdr.ui.screens.PositionScreen
import com.hamidi.pocketsdr.ui.screens.RtkScreen
import com.hamidi.pocketsdr.ui.screens.RtkSetupScreen
import com.hamidi.pocketsdr.ui.screens.SettingsScreen
import com.hamidi.pocketsdr.ui.screens.SpectrumScreen
import com.hamidi.pocketsdr.ui.screens.TrackingScreen
import com.hamidi.pocketsdr.ui.theme.PocketSdrTheme
import com.hamidi.pocketsdr.ui.theme.Sdr
import kotlinx.coroutines.delay
import java.awt.FileDialog
import java.io.File

/** The desktop "application context" shared by the view model and the screens. */
private object DesktopApp : Application()

fun main() = application {
    val vm = remember { MainViewModel(DesktopApp) }
    val state = rememberWindowState(size = DpSize(1280.dp, 820.dp))
    Window(
        onCloseRequest = { ReceiverEngine.stop(); exitApplication() },
        state = state,
        title = "EliseSDR",
        icon = appIcon(),
        onPreviewKeyEvent = { e ->
            e.type == KeyEventType.KeyDown && e.key == Key.Escape && DesktopBackDispatcher.onBack()
        },
    ) {
        val st by vm.settings.collectAsStateWithLifecycle()
        Sdr.isLight = st.lightTheme
        // "Open a config file…" on the Device screen: system file dialog
        LaunchedEffect(Unit) {
            com.hamidi.pocketsdr.core.AudioOut.open = { rate -> PulseAudioOut.open(rate) }
            com.hamidi.pocketsdr.core.AudioOut.openSpeaker = { rate -> PulseAudioOut.openSpeaker(rate) }
            com.hamidi.pocketsdr.core.AudioOut.target = "PulseAudio sink \"${PulseAudioOut.SINK}\" (JAERO)"
            PlatformFiles.openConf = { onPicked ->
                val d = FileDialog(window, "Open a Pocket SDR config (.conf)", FileDialog.LOAD)
                d.directory = DesktopPaths.confBrowseDir.path
                d.file = "*.conf"
                d.setFilenameFilter { _, n -> n.endsWith(".conf") }
                d.isVisible = true                      // modal
                val name = d.file
                if (name != null && d.directory != null) {
                    val f = File(d.directory, name)
                    DesktopPaths.confBrowseDir = f.parentFile
                    runCatching { f.readText() }.onSuccess { onPicked(f.name, it) }
                }
            }
        }
        BoxWithConstraints(Modifier.fillMaxSize()) {
            val orientation = if (maxWidth >= maxHeight) Configuration.ORIENTATION_LANDSCAPE
                              else Configuration.ORIENTATION_PORTRAIT
            CompositionLocalProvider(
                LocalContext provides DesktopApp,
                LocalConfiguration provides Configuration(orientation),
            ) {
                PocketSdrTheme { App(vm) }
            }
        }
    }
}

@Composable
private fun App(vm: MainViewModel) {
    val toast by vm.toast.collectAsStateWithLifecycle()
    var tab by remember { mutableIntStateOf(0) }
    var rtkSetup by remember { mutableStateOf(false) }
    var labOpen by remember { mutableStateOf(false) }
    var iridiumOpen by remember { mutableStateOf(false) }
    var inmarsatOpen by remember { mutableStateOf(false) }
    var message by remember { mutableStateOf<String?>(null) }

    // USB hot-plug: Android gets a broadcast, here the bus is polled
    LaunchedEffect(Unit) {
        while (true) { delay(2000); vm.refreshDevice() }
    }
    // Android Toast -> message at the bottom of the window for a few seconds
    LaunchedEffect(toast) {
        toast?.let { message = it; vm.toastShown(); delay(4000); if (message == it) message = null }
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
            else -> if (labOpen) LabScreen(vm) { labOpen = false }
                    else if (iridiumOpen) IridiumScreen(vm) { iridiumOpen = false }
                    else if (inmarsatOpen) InmarsatScreen(vm) { inmarsatOpen = false }
                    else SettingsScreen(vm, onOpenLab = { labOpen = true }, onOpenIridium = { iridiumOpen = true },
                                        onOpenInmarsat = { inmarsatOpen = true })
        }
    }

    Box(Modifier.fillMaxSize()) {
        if (LocalConfiguration.current.orientation == Configuration.ORIENTATION_LANDSCAPE) {
            Row(Modifier.fillMaxSize().background(Sdr.Ground)) {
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
            Column(Modifier.fillMaxSize().background(Sdr.Ground)) {
                Box(Modifier.weight(1f).fillMaxWidth().clipToBounds()) { content() }
                HorizontalDivider(color = Sdr.Line)
                NavigationBar(containerColor = Sdr.Nav, tonalElevation = 0.dp, modifier = Modifier.height(72.dp)) {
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
        message?.let {
            Surface(
                Modifier.align(Alignment.BottomCenter).padding(bottom = 88.dp),
                shape = RoundedCornerShape(8.dp), color = Sdr.Text, tonalElevation = 4.dp,
            ) {
                Text(it, color = Sdr.Ground, fontSize = 14.sp, modifier = Modifier.padding(horizontal = 16.dp, vertical = 10.dp))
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
