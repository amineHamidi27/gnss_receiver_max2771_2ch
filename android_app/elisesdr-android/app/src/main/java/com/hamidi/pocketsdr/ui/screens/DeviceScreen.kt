// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.screens

import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Icon
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.core.Signals
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.PlatformFiles
import com.hamidi.pocketsdr.ui.components.LabeledValue
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.Pill
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.components.SdrIcons
import com.hamidi.pocketsdr.ui.components.SectionLabel
import com.hamidi.pocketsdr.ui.components.StatusChip
import com.hamidi.pocketsdr.ui.components.ToggleRow
import com.hamidi.pocketsdr.ui.theme.Sdr

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun DeviceScreen(vm: MainViewModel) {
    val rx by vm.receiver.collectAsStateWithLifecycle()
    val fe by vm.frontEnd.collectAsStateWithLifecycle()
    val s by vm.settings.collectAsStateWithLifecycle()
    val running = rx.state == ReceiverState.RUNNING || rx.state == ReceiverState.STARTING

    Column(Modifier.fillMaxSize()) {
        ScreenHeader("Device") {
            when (rx.state) {
                ReceiverState.RUNNING -> StatusChip("Running", Sdr.Green)
                ReceiverState.STARTING -> StatusChip("Starting", Sdr.Amber)
                ReceiverState.ERROR -> StatusChip("Error", Sdr.Red)
                else -> StatusChip("Idle", Sdr.Muted)
            }
        }

        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            // ---- USB front-end ------------------------------------------------
            Panel {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    SectionLabel("USB front-end")
                    if (fe != null) {
                        Text("Connected", fontSize = 13.sp, color = Sdr.Green)
                    } else {
                        Text("Not found", fontSize = 13.sp, color = Sdr.Muted,
                            modifier = Modifier.clickable { vm.refreshDevice() })
                    }
                }
                val f = fe
                if (f == null) {
                    Text("Plug the front-end with a USB OTG adapter.", fontSize = 15.sp,
                        color = Sdr.TextSoft)
                } else {
                    Text(f.name, fontSize = 18.sp, fontWeight = FontWeight.Medium)
                    Row(Modifier.fillMaxWidth()) {
                        Text("VID:PID ${f.vidPid}", style = Sdr.mono13.copy(color = Sdr.TextSoft),
                            modifier = Modifier.weight(1f))
                        Text(f.chip, style = Sdr.mono13.copy(color = Sdr.TextSoft),
                            modifier = Modifier.weight(1f))
                    }
                    if (rx.state == ReceiverState.RUNNING) {
                        Row(Modifier.fillMaxWidth()) {
                            Text("%d RF ch".format(rx.rf.nrfch),
                                style = Sdr.mono13.copy(color = Sdr.TextSoft), modifier = Modifier.weight(1f))
                            Text("%.1f MB/s".format(rx.rf.rateMBs),
                                style = Sdr.mono13.copy(color = Sdr.TextSoft), modifier = Modifier.weight(1f))
                        }
                    }
                }
            }

            // ---- Configuration -----------------------------------------------
            Panel {
                SectionLabel("Configuration")
                ConfPicker(
                    value = s.confFile, options = vm.confFiles, enabled = !running,
                    onPick = { c -> vm.updateSettings { it.copy(confFile = c) } },
                )
                // a .conf from the disk (platform file chooser, Linux for now)
                PlatformFiles.openConf?.let { open ->
                    androidx.compose.material3.OutlinedButton(
                        onClick = { open { name, text -> vm.importConf(name, text) } },
                        enabled = !running,
                    ) { Text("Open a config file…", color = Sdr.Text) }
                }
                if (rx.state == ReceiverState.RUNNING) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        LabeledValue("fs", "%.3f MHz".format(rx.rf.fs / 1e6))
                        rx.rf.lo.take(2).forEachIndexed { i, lo ->
                            LabeledValue("CH${i + 1} LO", "%.3f".format(lo / 1e6), Sdr.rfColors[i])
                        }
                    }
                }
            }

            // ---- Signals --------------------------------------------------------
            Panel {
                SectionLabel("Signals")
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    Signals.all.forEach { sig ->
                        Pill(sig.id, selected = sig.id in s.signals, enabled = !running) {
                            vm.toggleSignal(sig.id)
                        }
                    }
                }
                Text(
                    "Signals must match the bands configured on the front-end.",
                    fontSize = 12.sp, color = Sdr.Muted,
                )
                vm.rfchPreview(s.confFile, s.signals).forEach { (line, ok) ->
                    Text(line, fontSize = 12.sp, fontFamily = Sdr.Mono, color = if (ok) Sdr.Green else Sdr.Red)
                }
            }

            // ---- Outputs ---------------------------------------------------------
            Panel(contentPadding = 16) {
                SectionLabel("Outputs")
                Column {
                    ToggleRow("NMEA log", checked = s.outNmea, enabled = !running) { v ->
                        vm.updateSettings { it.copy(outNmea = v) } }
                    ToggleRow("RTCM3 output", checked = s.outRtcm, enabled = !running) { v ->
                        vm.updateSettings { it.copy(outRtcm = v) } }
                    ToggleRow("Receiver log", checked = s.outLog, enabled = !running) { v ->
                        vm.updateSettings { it.copy(outLog = v) } }
                    ToggleRow("Record raw IF", hint = "≈ fs × channels bytes/s — fills storage fast",
                        checked = s.outRawIf, enabled = !running, showDivider = false) { v ->
                        vm.updateSettings { it.copy(outRawIf = v) } }
                }
            }

            if (rx.state == ReceiverState.ERROR && rx.message.isNotEmpty()) {
                Text(rx.message, color = Sdr.Red, fontSize = 13.sp)
            }
        }

        // ---- Start / stop --------------------------------------------------------
        Box(Modifier.padding(16.dp)) {
            Button(
                onClick = { if (running) vm.stopReceiver() else vm.startReceiver() },
                modifier = Modifier.fillMaxWidth().heightIn(min = 56.dp),
                shape = RoundedCornerShape(16.dp),
                colors = ButtonDefaults.buttonColors(
                    containerColor = if (running) Sdr.Panel else Sdr.Amber,
                    contentColor = if (running) Sdr.Text else Sdr.OnAmber,
                ),
            ) {
                if (rx.state == ReceiverState.STARTING) {
                    CircularProgressIndicator(Modifier.padding(end = 12.dp).size(20.dp),
                        strokeWidth = 2.dp, color = Sdr.Amber)
                }
                Text(
                    if (running) "Stop receiver" else "Start receiver",
                    fontSize = 17.sp, fontWeight = FontWeight.SemiBold,
                )
            }
        }
    }
}

@Composable
private fun ConfPicker(value: String, options: List<String>, enabled: Boolean, onPick: (String) -> Unit) {
    var open by remember { mutableStateOf(false) }
    val shape = RoundedCornerShape(12.dp)
    Box {
        Row(
            Modifier.fillMaxWidth().heightIn(min = 48.dp).clip(shape)
                .border(1.dp, Sdr.Border, shape)
                .clickable(enabled = enabled) { open = true }
                .padding(horizontal = 14.dp),
            verticalAlignment = Alignment.CenterVertically,
        ) {
            Text(
                value.ifEmpty { "Keep front-end configuration" },
                style = Sdr.mono13.copy(fontSize = 14.sp), modifier = Modifier.weight(1f),
            )
            Icon(SdrIcons.ChevronDown, contentDescription = "Choose config", tint = Sdr.Muted)
        }
        DropdownMenu(expanded = open, onDismissRequest = { open = false }) {
            DropdownMenuItem(
                text = { Text("Keep front-end configuration") },
                onClick = { onPick(""); open = false },
            )
            options.forEach { c ->
                DropdownMenuItem(
                    text = { Text(c, fontFamily = Sdr.Mono, fontSize = 13.sp) },
                    onClick = { onPick(c); open = false },
                )
            }
        }
    }
}
