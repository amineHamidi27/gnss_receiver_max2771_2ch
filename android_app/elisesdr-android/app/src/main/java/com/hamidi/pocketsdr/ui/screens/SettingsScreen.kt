// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.screens

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.BuildConfig
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.data.CoordFormat
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.components.SectionLabel
import com.hamidi.pocketsdr.ui.components.ToggleRow
import com.hamidi.pocketsdr.ui.components.ValueRow
import com.hamidi.pocketsdr.ui.theme.Sdr

private sealed interface Edit {
    data class Choice(val title: String, val options: List<String>, val onPick: (Int) -> Unit) : Edit
    data class TextValue(val title: String, val initial: String, val onDone: (String) -> Unit) : Edit
}

@Composable
fun SettingsScreen(vm: MainViewModel, onOpenLab: () -> Unit = {}, onOpenIridium: () -> Unit = {},
                   onOpenInmarsat: () -> Unit = {}) {
    val s by vm.settings.collectAsStateWithLifecycle()
    val rx by vm.receiver.collectAsStateWithLifecycle()
    val tuner by vm.loopTuner.collectAsStateWithLifecycle()
    val locked = rx.state == ReceiverState.RUNNING || rx.state == ReceiverState.STARTING
    var edit by remember { mutableStateOf<Edit?>(null) }

    fun choice(title: String, options: List<String>, onPick: (Int) -> Unit) {
        if (!locked) edit = Edit.Choice(title, options, onPick)
    }

    Column(Modifier.fillMaxSize()) {
        ScreenHeader("Settings")
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (locked) {
                Text("Stop the receiver to change receiver settings.", fontSize = 13.sp, color = Sdr.Amber)
            }

            SectionLabel("Front-end", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel(contentPadding = 16) {
                Column {
                    ValueRow("Device config", "Written to the MAX2771 at start",
                        s.confFile.ifEmpty { "keep" }) {
                        val opts = listOf("Keep front-end configuration") + vm.confFiles
                        choice("Device config", opts) { i ->
                            vm.updateSettings { it.copy(confFile = if (i == 0) "" else vm.confFiles[i - 1]) }
                        }
                    }
                    ToggleRow("Fast acquisition", "Pocket SDR -FAST_SRCH", s.fastAcq,
                        showDivider = false, enabled = !locked) { v ->
                        vm.updateSettings { it.copy(fastAcq = v) } }
                }
            }

            SectionLabel("Algorithm lab", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel(contentPadding = 16) {
                ValueRow("Open the lab", "Profiles for weak signal / cold / multipath, timed tests, auto-optimise",
                         "›", showDivider = true) { onOpenLab() }
                ValueRow("Iridium monitor", "1616–1626.5 MHz waterfall, burst SNR and Doppler (signal only)",
                         "›", showDivider = true) { onOpenIridium() }
                ValueRow("Inmarsat (L-band)", "1525–1559 MHz carrier: spectrum, level, audio to the JAERO decoder",
                         "›", showDivider = false) { onOpenInmarsat() }
            }

            SectionLabel("Receiver", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel(contentPadding = 16) {
                Column {
                    val dops = listOf(3000.0, 5000.0, 8000.0, 10000.0)
                    ValueRow("Max Doppler", "Acquisition search range", "±%.0f Hz".format(s.maxDopplerHz)) {
                        choice("Max Doppler", dops.map { "±%.0f Hz".format(it) }) { i ->
                            vm.updateSettings { it.copy(maxDopplerHz = dops[i]) } }
                    }
                    val masks = listOf(5.0, 10.0, 15.0, 20.0, 30.0)
                    ValueRow("Elevation mask", "Satellites below are not used", "%.0f°".format(s.elMaskDeg)) {
                        choice("Elevation mask", masks.map { "%.0f°".format(it) }) { i ->
                            vm.updateSettings { it.copy(elMaskDeg = masks[i]) } }
                    }
                    ToggleRow("Auto loop bandwidth",
                        "Adapts PLL / FLL to the TCXO jitter (wind, temperature) and to C/N0",
                        s.autoLoops, enabled = !locked) { v -> vm.updateSettings { it.copy(autoLoops = v) } }
                    if (s.autoLoops && tuner.active) {
                        Text("Now: PLL %.0f Hz · FLL %.0f / %.0f Hz".format(tuner.pllHz, tuner.fllWideHz, tuner.fllNarrowHz),
                             fontSize = 13.sp, fontFamily = Sdr.Mono, color = Sdr.Green,
                             modifier = Modifier.padding(top = 8.dp))
                        Text(tuner.reason, fontSize = 12.sp, color = Sdr.Muted, modifier = Modifier.padding(bottom = 8.dp))
                    }
                    val bws = listOf(2.0, 5.0, 10.0, 15.0, 20.0, 30.0)
                    val auto = s.autoLoops
                    ValueRow("PLL bandwidth", if (auto) "Start value, then automatic" else "Carrier phase loop · 20 Hz with an unstable TCXO",
                        "%.0f Hz".format(s.pllBwHz)) {
                        choice("PLL bandwidth", bws.map { "%.0f Hz".format(it) }) { i ->
                            vm.updateSettings { it.copy(pllBwHz = bws[i]) } }
                    }
                    ValueRow("FLL bandwidth (wide)", "Frequency pull-in after acquisition",
                        if (auto) "auto" else "%.0f Hz".format(s.fllWideHz)) {
                        if (!auto) choice("FLL bandwidth (wide)", bws.map { "%.0f Hz".format(it) }) { i ->
                            vm.updateSettings { it.copy(fllWideHz = bws[i]) } }
                    }
                    ValueRow("FLL bandwidth (narrow)", "Frequency loop after pull-in",
                        if (auto) "auto" else "%.0f Hz".format(s.fllNarrowHz)) {
                        if (!auto) choice("FLL bandwidth (narrow)", bws.map { "%.0f Hz".format(it) }) { i ->
                            vm.updateSettings { it.copy(fllNarrowHz = bws[i]) } }
                    }
                    val dlls = listOf(0.25, 0.5, 1.0, 2.0)
                    ValueRow("DLL bandwidth", "Code loop", "%.2f Hz".format(s.dllBwHz)) {
                        choice("DLL bandwidth", dlls.map { "%.2f Hz".format(it) }) { i ->
                            vm.updateSettings { it.copy(dllBwHz = dlls[i]) } }
                    }
                    ValueRow("Loop preset", "Pocket SDR default or this board (unstable TCXO)",
                        if (s.pllBwHz == 5.0 && s.fllWideHz == 5.0 && s.fllNarrowHz == 2.0) "Pocket SDR"
                        else if (s.pllBwHz == 20.0 && s.fllWideHz == 20.0 && s.fllNarrowHz == 10.0) "Board 20 Hz"
                        else "custom") {
                        choice("Loop preset", listOf("Pocket SDR default (5 / 5 / 2 / 0.25 Hz)",
                            "This board, unstable TCXO (20 / 20 / 10 / 0.5 Hz)")) { i ->
                            vm.updateSettings {
                                if (i == 0) it.copy(pllBwHz = 5.0, fllWideHz = 5.0, fllNarrowHz = 2.0, dllBwHz = 0.25)
                                else it.copy(pllBwHz = 20.0, fllWideHz = 20.0, fllNarrowHz = 10.0, dllBwHz = 0.5)
                            }
                        }
                    }
                    val rates = listOf(0.5, 1.0, 2.0, 5.0)
                    ValueRow("PVT interval", "Solution output period", "%.1f s".format(s.pvtIntervalSec)) {
                        choice("PVT interval", rates.map { "%.1f s".format(it) }) { i ->
                            vm.updateSettings { it.copy(pvtIntervalSec = rates[i]) } }
                    }
                    val smooths = listOf(0.0, 30.0, 60.0, 100.0, 200.0)
                    ValueRow("Code smoothing", "Carrier-smoothed pseudoranges (Hatch) for the position, not RTK",
                        if (s.codeSmoothSec > 0) "%.0f s".format(s.codeSmoothSec) else "off") {
                        choice("Code smoothing", smooths.map { if (it > 0) "%.0f s".format(it) else "off" }) { i ->
                            vm.updateSettings { it.copy(codeSmoothSec = smooths[i]) } }
                    }
                    ToggleRow("Position Kalman filter",
                        "Static receivers only (a moving one is not followed). Smooths the position, not RTK; keep Code smoothing on",
                        s.pvtEkf, enabled = !locked) { v -> vm.updateSettings { it.copy(pvtEkf = v) } }
                    ToggleRow("Smoothing slip check (experimental)",
                        "Restarts code smoothing of a satellite whose code minus carrier drifts (> 0.4 m/s over 40 s)",
                        s.pvtSlipCheck, enabled = !locked) { v -> vm.updateSettings { it.copy(pvtSlipCheck = v) } }
                    ValueRow("Extra options", "Passed to the receiver (e.g. -RFCH L5I:2)",
                        s.extraOpt.ifEmpty { "none" }, showDivider = false) {
                        if (!locked) edit = Edit.TextValue("Extra receiver options", s.extraOpt) { t ->
                            vm.updateSettings { it.copy(extraOpt = t) } }
                    }
                }
            }

            SectionLabel("Display", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel(contentPadding = 16) {
                Column {
                    ToggleRow("Light theme", "Off = dark instrument theme", s.lightTheme) { v ->
                        vm.updateSettings { it.copy(lightTheme = v) } }
                    ToggleRow("Keep screen on", "While the receiver is running", s.keepScreenOn) { v ->
                        vm.updateSettings { it.copy(keepScreenOn = v) } }
                    val fmts = listOf("Decimal °", "D° M' S\"")
                    ValueRow("Coordinate format", "Position screen",
                        fmts[s.coordFormat.ordinal], showDivider = false) {
                        edit = Edit.Choice("Coordinate format", fmts) { i ->
                            vm.updateSettings { it.copy(coordFormat = CoordFormat.entries[i]) } }
                    }
                }
            }

            SectionLabel("Storage", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel {
                Text("Output folder", fontSize = 15.sp)
                Text(vm.outputDir, fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
                Text("NMEA, RTCM3, logs and raw IF files are named pocketsdr_<date>_<time>.",
                    fontSize = 12.sp, color = Sdr.Muted)
            }

            Column(Modifier.padding(start = 4.dp, top = 16.dp, bottom = 16.dp)) {
                Text("EliseSDR ${BuildConfig.VERSION_NAME} · core ${vm.coreVersion}",
                    fontSize = 12.sp, color = Sdr.Muted)
                Text("Based on Pocket SDR © T. Takasu (BSD-2-Clause) and max2771_fx2lp © J.-M. Friedt (GPL-3.0)", fontSize = 12.sp, color = Sdr.Muted)
            }
        }
    }

    when (val e = edit) {
        is Edit.Choice -> AlertDialog(
            onDismissRequest = { edit = null },
            title = { Text(e.title) },
            text = {
                LazyColumn {
                    items(e.options.size) { i ->
                        Text(
                            e.options[i],
                            Modifier.fillMaxWidth().clickable { e.onPick(i); edit = null }
                                .padding(vertical = 14.dp),
                            fontFamily = Sdr.Mono, fontSize = 14.sp,
                        )
                    }
                }
            },
            confirmButton = { TextButton(onClick = { edit = null }) { Text("Cancel") } },
            containerColor = Sdr.Panel,
        )
        is Edit.TextValue -> {
            var text by remember(e) { mutableStateOf(e.initial) }
            AlertDialog(
                onDismissRequest = { edit = null },
                title = { Text(e.title) },
                text = { OutlinedTextField(text, { text = it }, singleLine = true) },
                confirmButton = { TextButton(onClick = { e.onDone(text.trim()); edit = null }) { Text("OK") } },
                dismissButton = { TextButton(onClick = { edit = null }) { Text("Cancel") } },
                containerColor = Sdr.Panel,
            )
        }
        null -> Unit
    }
}
