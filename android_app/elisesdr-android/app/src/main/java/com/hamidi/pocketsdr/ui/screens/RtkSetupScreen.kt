// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses RTKLIB by Tomoji Takasu (BSD-2-Clause)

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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import java.util.Locale
import com.hamidi.pocketsdr.core.Mountpoint
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.Pill
import com.hamidi.pocketsdr.ui.components.SdrIcons
import com.hamidi.pocketsdr.ui.components.SectionLabel
import com.hamidi.pocketsdr.ui.components.ToggleRow
import com.hamidi.pocketsdr.ui.components.ValueRow
import com.hamidi.pocketsdr.ui.theme.Sdr

/**
 * L2 double-difference offsets measured on 2026-10-19 ~11:40-11:55 GPST (base ENSMM, reference
 * G20 = 0), proposed when the table is first edited. Same satellites about 4 min earlier each day.
 */
private const val L2_TABLE_20261019 = "G20=0,G05=-0.35,G14=0.27,G15=0.09,G18=0.05,G23=0.28,G24=-0.20"

private sealed interface RtkEdit {
    data class Choice(val title: String, val options: List<String>, val onPick: (Int) -> Unit) : RtkEdit
    data class TextValue(val title: String, val initial: String, val number: Boolean = false,
                         val password: Boolean = false, val onDone: (String) -> Unit) : RtkEdit
    data object Mounts : RtkEdit
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun RtkSetupScreen(vm: MainViewModel, onBack: () -> Unit) {
    val s by vm.settings.collectAsStateWithLifecycle()
    val ui by vm.rtk.collectAsStateWithLifecycle()
    var edit by remember { mutableStateOf<RtkEdit?>(null) }
    var mounts by remember { mutableStateOf<List<Mountpoint>?>(null) }
    var mountErr by remember { mutableStateOf<String?>(null) }
    var loading by remember { mutableStateOf(false) }

    BackHandler(onBack = onBack)

    fun text(title: String, initial: String, number: Boolean = false, password: Boolean = false,
             onDone: (String) -> Unit) { edit = RtkEdit.TextValue(title, initial, number, password, onDone) }

    fun loadMounts() {
        loading = true; mountErr = null; edit = RtkEdit.Mounts
        vm.loadMountpoints { list, err -> loading = false; mounts = list; mountErr = err }
    }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(start = 8.dp, end = 20.dp, top = 16.dp, bottom = 8.dp),
            verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onBack) { Icon(SdrIcons.Back, contentDescription = "Back", tint = Sdr.Text) }
            Text("RTK setup", fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = Sdr.Text)
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            if (ui.running) Text("Changes apply at the next Start RTK.", fontSize = 13.sp, color = Sdr.Amber)

            SectionLabel("NTRIP caster", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel {
                Column {
                    ValueRow("Caster", "Host name", s.rtkCaster) {
                        text("Caster", s.rtkCaster) { t -> vm.updateSettings { it.copy(rtkCaster = t) } } }
                    ValueRow("Port", null, "${s.rtkPort}") {
                        text("Port", "${s.rtkPort}", number = true) { t ->
                            t.toIntOrNull()?.let { p -> vm.updateSettings { it.copy(rtkPort = p) } } } }
                    ValueRow("User", null, s.rtkUser.ifEmpty { "none" }) {
                        text("User", s.rtkUser) { t -> vm.updateSettings { it.copy(rtkUser = t) } } }
                    ValueRow("Password", null, if (s.rtkPassword.isEmpty()) "none" else "••••••") {
                        text("Password", s.rtkPassword, password = true) { t -> vm.updateSettings { it.copy(rtkPassword = t) } } }
                    ValueRow("Mountpoint", "Download the list from the caster", s.rtkMount.ifEmpty { "choose" }) {
                        loadMounts() }
                    ToggleRow("Send position (GGA)", "Required by VRS / nearest-base mountpoints",
                              s.rtkSendGga, showDivider = false) { v -> vm.updateSettings { it.copy(rtkSendGga = v) } }
                }
            }

            SectionLabel("Processing", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel {
                Column {
                    val modes = listOf("Kinematic", "Static")
                    ValueRow("Mode", "Static: antenna not moving, faster fix", modes[s.rtkMode.coerceIn(0, 1)]) {
                        edit = RtkEdit.Choice("Mode", modes) { i -> vm.updateSettings { it.copy(rtkMode = i) } } }
                    val ars = listOf("Off (float only)", "Continuous", "Instantaneous", "Fix and hold")
                    ValueRow("Ambiguity resolution", "Integer ambiguity strategy (LAMBDA)", ars[s.rtkArMode.coerceIn(0, 3)]) {
                        edit = RtkEdit.Choice("Ambiguity resolution", ars) { i -> vm.updateSettings { it.copy(rtkArMode = i) } } }
                    val fr = listOf("L1 only", "Multi-frequency (L1 + L2/L5)")
                    ValueRow("Frequencies", "The board receives L1 on CH1 (CH2 optional)", fr[(s.rtkFreqs - 1).coerceIn(0, 1)]) {
                        edit = RtkEdit.Choice("Frequencies", fr) { i -> vm.updateSettings { it.copy(rtkFreqs = i + 1) } } }
                    val l2n = s.rtkL2Corr.split(',', ';', ' ').count { '=' in it }
                    ValueRow("L2 phase table (experimental)",
                             "Per-satellite GPS L2 correction, cycles (only with L1 + L2); others use L1 only",
                             if (l2n > 0) "$l2n satellites" else "off") {
                        text("L2 table, e.g. G05=-0.35,G14=0.27 (empty = off)",
                             s.rtkL2Corr.ifEmpty { L2_TABLE_20261019 }) { t ->
                            vm.updateSettings { it.copy(rtkL2Corr = t.trim()) } } }
                    val l2a = s.rtkL2AntE != 0.0 || s.rtkL2AntN != 0.0 || s.rtkL2AntU != 0.0
                    ValueRow("L2 antenna offset (cm) — East / North / Up",
                             "Position of the L2 antenna (J4) relative to the L1 antenna (J1). Keep both antennas " +
                             "fixed together and oriented the same way (arrow to north). Measure with tools/l2_antfit.py.",
                             if (l2a) "%.1f / %.1f / %.1f".format(s.rtkL2AntE, s.rtkL2AntN, s.rtkL2AntU) else "off") {
                        text("L2 antenna offset in cm: East North Up (e.g. 2.5 9.7 -3.0; empty = off)",
                             if (l2a) "%.1f %.1f %.1f".format(Locale.US, s.rtkL2AntE, s.rtkL2AntN, s.rtkL2AntU) else "") { t ->
                            val v = t.split(' ', ',', ';', '/').filter { it.isNotEmpty() }.map { it.toDoubleOrNull() }
                            if (v.isEmpty()) vm.updateSettings { it.copy(rtkL2AntE = 0.0, rtkL2AntN = 0.0, rtkL2AntU = 0.0) }
                            else if (v.size == 3 && v.all { it != null }) vm.updateSettings {
                                it.copy(rtkL2AntE = v[0]!!, rtkL2AntN = v[1]!!, rtkL2AntU = v[2]!!) } } }
                    // input helper only: E/N/U stays the single stored representation
                    ValueRow("L2 antenna as distance / azimuth / up",
                             "If you rotate the plate, measure the new direction of the arrow J1→J4 with a compass " +
                             "and enter it here. Horizontal distance (cm), azimuth (° clockwise from north), up (cm).",
                             if (l2a) "%.1f cm / %.1f° / %.1f cm".format(
                                 Math.hypot(s.rtkL2AntE, s.rtkL2AntN),
                                 (Math.toDegrees(Math.atan2(s.rtkL2AntE, s.rtkL2AntN)) + 360.0) % 360.0, s.rtkL2AntU) else "off") {
                        text("Distance (cm), azimuth (°), up (cm), e.g. 10.0 14.5 -3.0",
                             "") { t ->
                            val v = t.split(' ', ',', ';', '/').filter { it.isNotEmpty() }.map { it.toDoubleOrNull() }
                            if (v.size == 3 && v.all { it != null } && v[0]!! >= 0.0) {
                                val az = Math.toRadians(v[1]!!)
                                vm.updateSettings { it.copy(rtkL2AntE = v[0]!! * Math.sin(az),
                                                            rtkL2AntN = v[0]!! * Math.cos(az), rtkL2AntU = v[2]!!) }
                            } } }
                    TextButton(onClick = { vm.updateSettings { it.copy(rtkL2AntE = 2.5, rtkL2AntN = 9.7, rtkL2AntU = -3.0) } }) {
                        Text("Use 2026-10-22 measurement (E 2.5, N 9.7, U -3.0)") }
                    val ratios = listOf(2.0, 2.5, 3.0, 4.0, 5.0)
                    ValueRow("Ratio threshold", "Validation of the fixed solution", "%.1f".format(s.rtkRatio)) {
                        edit = RtkEdit.Choice("Ratio threshold", ratios.map { "%.1f".format(it) }) { i ->
                            vm.updateSettings { it.copy(rtkRatio = ratios[i]) } } }
                    ToggleRow("Cycle-slip detector (TDCP)",
                              "Flags phase jumps the receiver does not report (removes most false fixes)",
                              s.rtkTdcp) { v -> vm.updateSettings { it.copy(rtkTdcp = v) } }
                    ToggleRow("C/N0 weighting (experimental)",
                              "Trusts weak satellites less; fewer false fixes in L1 only, not tested in motion",
                              s.rtkCn0Weight) { v -> vm.updateSettings { it.copy(rtkCn0Weight = v) } }
                    val minAmbs = listOf(0, 6, 8, 10)
                    ValueRow("Minimum ambiguities", "No fix with fewer satellite pairs (too few = false fix)",
                             if (s.rtkMinAmb > 0) "${s.rtkMinAmb}" else "off") {
                        edit = RtkEdit.Choice("Minimum ambiguities", minAmbs.map { if (it > 0) "$it" else "off" }) { i ->
                            vm.updateSettings { it.copy(rtkMinAmb = minAmbs[i]) } } }
                    val guards = listOf(0.0, 30.0, 60.0, 120.0)
                    ValueRow("Start-up guard", "No fix before the float solution has converged",
                             if (s.rtkFixGuardSec > 0) "%.0f s".format(s.rtkFixGuardSec) else "off") {
                        edit = RtkEdit.Choice("Start-up guard", guards.map { if (it > 0) "%.0f s".format(it) else "off" }) { i ->
                            vm.updateSettings { it.copy(rtkFixGuardSec = guards[i]) } } }
                    Text("Constellations", fontSize = 15.sp, color = Sdr.Text, modifier = Modifier.padding(top = 12.dp))
                    FlowRow(Modifier.padding(vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        listOf("GPS" to "GPS", "GAL" to "Galileo", "BDS" to "BeiDou", "QZS" to "QZSS", "GLO" to "GLONASS")
                            .forEach { (id, name) ->
                                Pill(name, id in s.rtkSystems) {
                                    vm.updateSettings {
                                        it.copy(rtkSystems = if (id in it.rtkSystems) it.rtkSystems - id else it.rtkSystems + id)
                                    }
                                }
                            }
                    }
                }
            }

            SectionLabel("Base position", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel {
                Column {
                    ToggleRow("From RTCM messages", "Station coordinates 1005 / 1006 sent by the base",
                              s.rtkBaseFromRtcm, showDivider = !s.rtkBaseFromRtcm) { v ->
                        vm.updateSettings { it.copy(rtkBaseFromRtcm = v) } }
                    if (!s.rtkBaseFromRtcm) {
                        ValueRow("Latitude", "Degrees", "%.9f".format(s.rtkBaseLat)) {
                            text("Base latitude (°)", "${s.rtkBaseLat}", number = true) { t ->
                                t.toDoubleOrNull()?.let { v -> vm.updateSettings { it.copy(rtkBaseLat = v) } } } }
                        ValueRow("Longitude", "Degrees", "%.9f".format(s.rtkBaseLon)) {
                            text("Base longitude (°)", "${s.rtkBaseLon}", number = true) { t ->
                                t.toDoubleOrNull()?.let { v -> vm.updateSettings { it.copy(rtkBaseLon = v) } } } }
                        ValueRow("Height", "Ellipsoidal (m)", "%.3f".format(s.rtkBaseH), showDivider = false) {
                            text("Base height (m)", "${s.rtkBaseH}", number = true) { t ->
                                t.toDoubleOrNull()?.let { v -> vm.updateSettings { it.copy(rtkBaseH = v) } } } }
                    }
                }
            }

            SectionLabel("Recording", Modifier.padding(start = 4.dp, top = 8.dp))
            Panel {
                Column {
                    ToggleRow("Save solution (.pos)", "RTKLIB format, readable by RTKPLOT", s.rtkLogPos) { v ->
                        vm.updateSettings { it.copy(rtkLogPos = v) } }
                    ToggleRow("RTKLIB debug trace", "Level 3 trace file (hundreds of MB per hour), for debugging only",
                              s.rtkTrace, showDivider = false) { v -> vm.updateSettings { it.copy(rtkTrace = v) } }
                    Text(vm.outputDir, fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
                }
            }
            Text("Free corrections in France: Centipede-RTK (caster.centipede.fr, user/password centipede). " +
                 "Pick a base less than 10–15 km away for single-frequency RTK.",
                 fontSize = 12.sp, color = Sdr.Muted, modifier = Modifier.padding(4.dp, 8.dp, 4.dp, 16.dp))
        }
    }

    when (val e = edit) {
        is RtkEdit.Choice -> AlertDialog(
            onDismissRequest = { edit = null },
            title = { Text(e.title) },
            text = {
                LazyColumn {
                    items(e.options.size) { i ->
                        Text(e.options[i], Modifier.fillMaxWidth().clickable { e.onPick(i); edit = null }
                            .padding(vertical = 14.dp), fontSize = 14.sp)
                    }
                }
            },
            confirmButton = { TextButton(onClick = { edit = null }) { Text("Cancel") } },
            containerColor = Sdr.Panel,
        )
        is RtkEdit.TextValue -> {
            var t by remember(e) { mutableStateOf(e.initial) }
            AlertDialog(
                onDismissRequest = { edit = null },
                title = { Text(e.title) },
                text = {
                    OutlinedTextField(
                        t, { t = it }, singleLine = true,
                        visualTransformation = if (e.password) PasswordVisualTransformation()
                                               else androidx.compose.ui.text.input.VisualTransformation.None,
                        keyboardOptions = KeyboardOptions(keyboardType = when {
                            e.number -> KeyboardType.Decimal; e.password -> KeyboardType.Password; else -> KeyboardType.Text }),
                    )
                },
                confirmButton = { TextButton(onClick = { e.onDone(t.trim()); edit = null }) { Text("OK") } },
                dismissButton = { TextButton(onClick = { edit = null }) { Text("Cancel") } },
                containerColor = Sdr.Panel,
            )
        }
        RtkEdit.Mounts -> AlertDialog(
            onDismissRequest = { edit = null },
            title = { Text("Mountpoints · ${s.rtkCaster}") },
            text = {
                when {
                    loading -> Row(verticalAlignment = Alignment.CenterVertically,
                                   horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                        CircularProgressIndicator(color = Sdr.Amber)
                        Text("Downloading the sourcetable…")
                    }
                    mountErr != null -> Text("Error: $mountErr", color = Sdr.Red)
                    mounts.isNullOrEmpty() -> Text("No mountpoint in the sourcetable.")
                    else -> LazyColumn(Modifier.heightIn(max = 480.dp)) {
                        items(mounts!!) { m ->
                            Column(Modifier.fillMaxWidth().clickable {
                                vm.updateSettings { it.copy(rtkMount = m.name) }; edit = null
                            }.padding(vertical = 10.dp)) {
                                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                                    Text(m.name, fontFamily = Sdr.Mono, fontSize = 15.sp,
                                         color = if (m.name == s.rtkMount) Sdr.Amber else Sdr.Text)
                                    Text(if (m.distanceKm.isNaN()) "" else "%.1f km".format(m.distanceKm),
                                         fontFamily = Sdr.Mono, fontSize = 13.sp,
                                         color = if (m.distanceKm < 15) Sdr.Green else Sdr.Muted)
                                }
                                Text("${m.identifier} · ${m.format} · ${m.navSystem}" +
                                     (if (m.nmea) " · VRS" else ""), fontSize = 12.sp, color = Sdr.Muted)
                            }
                        }
                    }
                }
            },
            confirmButton = { TextButton(onClick = { edit = null }) { Text("Close") } },
            containerColor = Sdr.Panel,
        )
        null -> Unit
    }
}
