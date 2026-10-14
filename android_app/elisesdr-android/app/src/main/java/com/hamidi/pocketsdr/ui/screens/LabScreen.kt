// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.AlgoLab
import com.hamidi.pocketsdr.core.AlgoParam
import com.hamidi.pocketsdr.core.LabRun
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.Pill
import com.hamidi.pocketsdr.ui.components.SdrIcons
import com.hamidi.pocketsdr.ui.components.SectionLabel
import com.hamidi.pocketsdr.ui.components.ToggleRow
import com.hamidi.pocketsdr.ui.components.ValueRow
import com.hamidi.pocketsdr.ui.theme.Sdr

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun LabScreen(vm: MainViewModel, onBack: () -> Unit) {
    val lab by vm.lab.collectAsStateWithLifecycle()
    val rx by vm.receiver.collectAsStateWithLifecycle()
    val s by vm.settings.collectAsStateWithLifecycle()
    val running = rx.state == ReceiverState.RUNNING
    val busy = lab.running.isNotEmpty()
    var pick by remember { mutableStateOf<AlgoParam?>(null) }
    var duration by remember { mutableIntStateOf(60) }

    BackHandler(onBack = onBack)

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(start = 8.dp, end = 20.dp, top = 16.dp, bottom = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onBack) { Icon(SdrIcons.Back, contentDescription = "Back", tint = Sdr.Text) }
            Text("Algorithm lab", fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = Sdr.Text)
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (!running) Text("Start the receiver (Device) to apply and test parameters live.",
                               fontSize = 13.sp, color = Sdr.Amber)

            // ---- profiles ----------------------------------------------------------
            SectionLabel("Profiles", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    AlgoLab.PROFILES.forEach { p ->
                        Pill(p.name, lab.profile == p.name, enabled = !busy) { vm.labApply(p.values, p.name) }
                    }
                }
                AlgoLab.PROFILES.firstOrNull { it.name == lab.profile }?.let {
                    Text(it.description, fontSize = 12.sp, color = Sdr.Muted)
                }
            }

            // ---- parameters --------------------------------------------------------
            SectionLabel("Parameters (${lab.profile})", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel {
                Column {
                    AlgoLab.PARAMS.forEachIndexed { i, p ->
                        val v = lab.values[p.key] ?: 0.0
                        ValueRow(p.label, p.hint, p.fmt.format(v) + if (p.unit.isNotEmpty()) " ${p.unit}" else "",
                                 showDivider = i < AlgoLab.PARAMS.size - 1) { if (!busy) pick = p }
                    }
                }
                ToggleRow("Keep for the next starts", "Otherwise the Settings values are used again",
                          s.labParams.isNotEmpty(), showDivider = false) { on -> vm.labKeep(on) }
            }

            // ---- tests -------------------------------------------------------------
            SectionLabel("Test", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel {
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text("Duration", fontSize = 14.sp, color = Sdr.Text)
                    listOf(30, 60, 120, 300).forEach { d -> Pill("${d}s", duration == d, enabled = !busy) { duration = d } }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    if (busy) {
                        Button(onClick = { vm.labStop() }, modifier = Modifier.weight(1f),
                               colors = ButtonDefaults.buttonColors(containerColor = Sdr.Red)) { Text("Stop") }
                    } else {
                        Button(onClick = { vm.labTest(duration) }, enabled = running, modifier = Modifier.weight(1f),
                               colors = ButtonDefaults.buttonColors(containerColor = Sdr.Amber, contentColor = Sdr.OnAmber)) {
                            Text("Test current") }
                        OutlinedButton(onClick = { vm.labAuto(duration) }, enabled = running, modifier = Modifier.weight(1f)) {
                            Text("Auto-optimise", color = Sdr.Amber) }
                    }
                }
                Text("Auto-optimise tries the ${AlgoLab.PROFILES.size} profiles for the chosen duration each " +
                     "(≈ ${AlgoLab.PROFILES.size * (duration + 5) / 60} min), keep the antenna still, then applies the best.",
                     fontSize = 12.sp, color = Sdr.Muted)
                if (busy) {
                    Text("Testing: ${lab.running}" + if (lab.autoIndex >= 0) "  (${lab.autoIndex + 1}/${AlgoLab.PROFILES.size})" else "",
                         fontSize = 14.sp, color = Sdr.Text)
                    LinearProgressIndicator(progress = { lab.progress.toFloat() }, modifier = Modifier.fillMaxWidth(),
                                            color = Sdr.Amber)
                    lab.live?.let { RunRow(it, best = false, live = true) }
                }
                if (lab.message.isNotEmpty()) Text(lab.message, fontSize = 13.sp, color = Sdr.Green)
            }

            // ---- results -----------------------------------------------------------
            if (lab.runs.isNotEmpty()) {
                SectionLabel("Results", Modifier.padding(start = 4.dp, top = 8.dp))
                Panel {
                    val best = lab.runs.maxBy { it.score }
                    lab.runs.asReversed().forEach { r -> RunRow(r, best = r === best, live = false) {
                        if (!busy) vm.labApply(r.values, r.profile) } }
                    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        OutlinedButton(onClick = { vm.labApply(best.values, best.profile) }, enabled = !busy) {
                            Text("Apply best", color = Sdr.Amber) }
                        TextButton(onClick = { vm.labClear() }, enabled = !busy) { Text("Clear", color = Sdr.Muted) }
                    }
                    Text("Score = fix availability % + 3 × satellites used + channels locked − 0.5 × losses − spread (m). " +
                         "Compare tests made at the same place within a few minutes: the sky changes.",
                         fontSize = 12.sp, color = Sdr.Muted)
                }
            }
            Text("Rain and clouds attenuate L1 by less than 0.1 dB. Losses in bad weather come from the cold " +
                 "and wind on the TCXO, a wet antenna or trees: try the \"Cold / wind\" and \"Weak signal\" profiles.",
                 fontSize = 12.sp, color = Sdr.Muted, modifier = Modifier.padding(4.dp, 8.dp, 4.dp, 16.dp))
        }
    }

    pick?.let { p ->
        AlertDialog(
            onDismissRequest = { pick = null },
            title = { Text(p.label) },
            text = {
                LazyColumn {
                    items(p.choices.size) { i ->
                        val c = p.choices[i]
                        Text(p.fmt.format(c) + " " + p.unit, Modifier.fillMaxWidth()
                            .clickable { vm.labSet(p.key, c); pick = null }.padding(vertical = 14.dp),
                             fontFamily = Sdr.Mono, fontSize = 14.sp,
                             color = if (lab.values[p.key] == c) Sdr.Amber else Sdr.Text)
                    }
                }
            },
            confirmButton = { TextButton(onClick = { pick = null }) { Text("Cancel") } },
            containerColor = Sdr.Panel,
        )
    }
}

@Composable
private fun RunRow(r: LabRun, best: Boolean, live: Boolean, onClick: (() -> Unit)? = null) {
    Column(Modifier.fillMaxWidth().let { if (onClick != null) it.clickable(onClick = onClick) else it }
        .padding(vertical = 6.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
        Row(Modifier.fillMaxWidth()) {
            Text((if (best) "★ " else "") + r.profile + if (live) " (live)" else "  ${r.seconds}s",
                 fontSize = 14.sp, color = if (best) Sdr.Green else Sdr.Text, modifier = Modifier.weight(1f))
            Text("score %.0f".format(r.score), fontSize = 13.sp, fontFamily = Sdr.Mono,
                 color = if (best) Sdr.Green else Sdr.TextSoft)
        }
        Text("fix %.0f %% · %.1f sats · %.1f locked · C/N0 %.1f · %d losses".format(
                r.availability, r.meanUsed, r.meanLocked, r.meanCn0, r.losses),
             fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.TextSoft)
        Text("spread %s · TTFF %s".format(
                if (r.spread2d.isNaN()) "—" else "%.1f m".format(r.spread2d),
                if (r.ttff.isNaN()) "no fix" else "%.0f s".format(r.ttff)),
             fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
    }
}
