// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import androidx.compose.runtime.getValue
import com.hamidi.pocketsdr.core.RunEngine
import com.hamidi.pocketsdr.core.RunStatus
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.theme.Sdr

/** Sports-watch panel of the Map screen: Start / Pause / Stop, time, distance, pace, km splits. */
@Composable
fun RunPanel(vm: MainViewModel, modifier: Modifier = Modifier) {
    val run by vm.run.collectAsStateWithLifecycle()
    val rx by vm.receiver.collectAsStateWithLifecycle()
    LaunchedEffect(Unit) { vm.runLoadHistory() }
    val active = run.status == RunStatus.RUNNING || run.status == RunStatus.PAUSED

    Panel(modifier, contentPadding = 12) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            SectionLabel("Run", Modifier.weight(1f))
            val (txt, col) = when {
                run.status == RunStatus.PAUSED -> "PAUSED" to Sdr.Amber
                run.status == RunStatus.DONE -> "FINISHED" to Sdr.Blue
                run.status == RunStatus.IDLE -> "READY" to Sdr.Muted
                run.lastFixAgeSec < 0 -> "WAITING FOR FIX" to Sdr.Amber
                run.lastFixAgeSec > 5 -> "NO FIX ${run.lastFixAgeSec} s" to Sdr.Red
                else -> "GNSS OK" to Sdr.Green
            }
            StatusChip(txt, col)
        }

        if (run.status != RunStatus.IDLE) {
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                BigValue("%.2f".format(run.distanceM / 1000), "km", Sdr.Amber)
                BigValue(RunEngine.formatDuration(run.elapsedSec), "time", Sdr.Text)
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                LabeledValue("Pace", run.pace?.let { RunEngine.formatPace(it) + " /km" } ?: "—")
                LabeledValue("Avg pace", run.avgPace?.let { RunEngine.formatPace(it) + " /km" } ?: "—")
                LabeledValue("Speed", "%.1f km/h".format(run.speedMs * 3.6))
            }
            if (run.splits.isNotEmpty()) {
                val laps = run.splits.mapIndexed { i, t -> t - (run.splits.getOrNull(i - 1) ?: 0.0) }
                Text(
                    laps.mapIndexed { i, s -> "km ${i + 1}  ${RunEngine.formatPace(s)}" }.joinToString("   "),
                    color = Sdr.TextSoft, fontSize = 12.sp, fontFamily = Sdr.Mono,
                )
            }
            if (run.savedFile.isNotEmpty()) Text("Saved: ${run.savedFile}", color = Sdr.Muted, fontSize = 12.sp)
        } else if (rx.pvt?.hasFix != true) {
            Text("Start the receiver and wait for a position, then press Start.", color = Sdr.Muted, fontSize = 12.sp)
        }

        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            when (run.status) {
                RunStatus.IDLE, RunStatus.DONE -> {
                    RunButton("Start", Sdr.Green, Modifier.weight(1f)) { vm.runStart() }
                    if (run.status == RunStatus.DONE) RunButton("Clear", Sdr.Panel, Modifier.weight(1f), Sdr.Text) { vm.runReset() }
                }
                RunStatus.RUNNING -> {
                    RunButton("Pause", Sdr.Amber, Modifier.weight(1f)) { vm.runPause() }
                    RunButton("Stop", Sdr.Red, Modifier.weight(1f)) { vm.runStop() }
                }
                RunStatus.PAUSED -> {
                    RunButton("Resume", Sdr.Green, Modifier.weight(1f)) { vm.runResume() }
                    RunButton("Stop", Sdr.Red, Modifier.weight(1f)) { vm.runStop() }
                }
            }
        }

        if (!active && run.history.isNotEmpty()) {
            SectionLabel("Last runs")
            run.history.forEach { Text(it, color = Sdr.TextSoft, fontSize = 12.sp, fontFamily = Sdr.Mono) }
        }
    }
}

@Composable
private fun BigValue(value: String, unit: String, color: Color) {
    Column {
        Text(value, color = color, fontSize = 34.sp, fontWeight = FontWeight.SemiBold, fontFamily = Sdr.Mono)
        Text(unit, color = Sdr.Muted, fontSize = 12.sp)
    }
}

@Composable
private fun RunButton(text: String, bg: Color, modifier: Modifier, fg: Color = Color.White, onClick: () -> Unit) {
    Button(
        onClick = onClick,
        modifier = modifier.heightIn(min = 48.dp),
        shape = RoundedCornerShape(14.dp),
        colors = ButtonDefaults.buttonColors(containerColor = bg, contentColor = fg),
    ) { Text(text, fontSize = 16.sp, fontWeight = FontWeight.SemiBold) }
}
