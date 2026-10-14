// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.AudioOut
import com.hamidi.pocketsdr.core.InmarsatEngine
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.LabeledValue
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.Pill
import com.hamidi.pocketsdr.ui.components.SdrIcons
import com.hamidi.pocketsdr.ui.components.SectionLabel
import com.hamidi.pocketsdr.ui.components.StatusChip
import com.hamidi.pocketsdr.ui.components.ToggleRow
import com.hamidi.pocketsdr.ui.theme.Sdr

/** Inmarsat L-band page: one carrier followed in real time, spectrum, level, audio to JAERO. */
@Composable
fun InmarsatScreen(vm: MainViewModel, onBack: () -> Unit) {
    val ui by vm.inmarsat.collectAsStateWithLifecycle()
    BackHandler(onBack = onBack)

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(start = 8.dp, end = 20.dp, top = 16.dp, bottom = 8.dp)) {
            IconButton(onClick = onBack) { Icon(SdrIcons.Back, contentDescription = "Back", tint = Sdr.Text) }
            Text("Inmarsat", fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = Sdr.Text)
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Button(
                onClick = { if (ui.running) vm.inmarsatStop() else vm.inmarsatStart() },
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(containerColor = if (ui.running) Sdr.Panel else Sdr.Amber,
                                                     contentColor = if (ui.running) Sdr.Text else Sdr.OnAmber),
            ) { Text(if (ui.running) "Stop" else "Start Inmarsat") }

            Panel {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("Carrier %.4f MHz".format(ui.carrierHz / 1e6), fontSize = 15.sp, color = Sdr.Text,
                         fontFamily = Sdr.Mono)
                    val (txt, col) = when {
                        !ui.running -> "stopped" to Sdr.Muted
                        ui.spectrum.isEmpty() -> "waiting" to Sdr.Amber
                        ui.levelDb >= 3 -> "carrier %.1f dB".format(ui.levelDb) to Sdr.Green
                        else -> "no carrier" to Sdr.Red
                    }
                    StatusChip(txt, col)
                }
                Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                    for ((label, d) in listOf("−1k" to -1000.0, "−100" to -100.0, "+100" to 100.0, "+1k" to 1000.0)) {
                        OutlinedButton(onClick = { vm.inmarsatCarrier(ui.carrierHz + d) }) { Text(label, fontSize = 12.sp) }
                    }
                }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Pill("CH1", ui.ch == 1) { vm.inmarsatChannel(1) }
                    Pill("CH2", ui.ch == 2) { vm.inmarsatChannel(2) }
                    Pill("Default", ui.carrierHz == InmarsatEngine.DEFAULT_CARRIER) {
                        vm.inmarsatCarrier(InmarsatEngine.DEFAULT_CARRIER)
                    }
                }
                if (ui.message.isNotEmpty()) Text(ui.message, fontSize = 12.sp, color = Sdr.Muted)
                if (ui.running && ui.rate > 0) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    LabeledValue("LO", "%.3f".format(ui.loMHz))
                    LabeledValue("Offset", "%+.1f kHz".format((ui.carrierHz - ui.loMHz * 1e6) / 1e3))
                    LabeledValue("Rate", "%.0f S/s".format(ui.rate))
                    LabeledValue("Time", "%.0f s".format(ui.seconds))
                    LabeledValue("Gaps", "${ui.gaps}", if (ui.gaps > 0) Sdr.Red else Sdr.Text)
                }
            }

            SectionLabel("Spectrum ±%.0f kHz (dB above noise)".format(InmarsatEngine.SPAN_HZ / 1e3),
                         Modifier.padding(start = 4.dp))
            Panel(contentPadding = 8) {
                val spec = ui.spectrum
                val line = Sdr.Amber; val grid = Sdr.Line; val band = Sdr.GreenDim
                Canvas(Modifier.fillMaxWidth().height(160.dp)) {
                    val w = size.width; val h = size.height
                    val top = 20f; val bot = -3f
                    fun y(db: Float) = h * (1 - (db.coerceIn(bot, top) - bot) / (top - bot))
                    // audio band +-1.1 kHz
                    val x0 = w * (0.5f - 1100f / (2 * InmarsatEngine.SPAN_HZ.toFloat()))
                    val x1 = w * (0.5f + 1100f / (2 * InmarsatEngine.SPAN_HZ.toFloat()))
                    drawRect(band, Offset(x0, 0f), androidx.compose.ui.geometry.Size(x1 - x0, h))
                    for (db in listOf(0f, 5f, 10f, 15f)) drawLine(grid, Offset(0f, y(db)), Offset(w, y(db)))
                    drawLine(grid, Offset(w / 2, 0f), Offset(w / 2, h))
                    if (spec.size > 1) {
                        val p = Path()
                        spec.forEachIndexed { i, v ->
                            val x = w * i / (spec.size - 1)
                            if (i == 0) p.moveTo(x, y(v)) else p.lineTo(x, y(v))
                        }
                        drawPath(p, line, style = Stroke(1.5f))
                    }
                }
                Text("Green band = audio sent to the decoder (carrier at 1000 Hz). Grid every 5 dB.",
                     fontSize = 11.sp, color = Sdr.Muted)
            }

            SectionLabel("Decoder", Modifier.padding(start = 4.dp))
            Panel {
                ToggleRow(
                    "Send audio", if (AudioOut.open == null) "Not available on this platform"
                                  else "To ${AudioOut.target}",
                    checked = ui.audioOn, showDivider = false, enabled = AudioOut.open != null && ui.running,
                ) { vm.inmarsatAudio(it) }
                Text("JAERO: audio source = monitor of the JAERO sink (or \"default\"), centre 1000 Hz, " +
                     "try 1200 then 600 bps.", fontSize = 11.sp, color = Sdr.Muted)
            }
        }
    }
}
