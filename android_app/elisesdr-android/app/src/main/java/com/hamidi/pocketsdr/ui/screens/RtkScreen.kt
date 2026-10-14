// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses RTKLIB by Tomoji Takasu (BSD-2-Clause)

package com.hamidi.pocketsdr.ui.screens

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.NtripState
import com.hamidi.pocketsdr.core.RtkEngine
import com.hamidi.pocketsdr.core.RtkQuality
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.LabeledValue
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.components.SectionLabel
import com.hamidi.pocketsdr.ui.components.StatusChip
import com.hamidi.pocketsdr.ui.theme.Sdr
import kotlin.math.abs
import kotlin.math.max

fun rtkColor(stat: Int): Color = when (stat) {
    RtkQuality.FIX -> Sdr.Green
    RtkQuality.FLOAT -> Sdr.Amber
    RtkQuality.DGPS -> Sdr.Blue
    RtkQuality.SINGLE -> Sdr.Red
    else -> Sdr.Muted
}

/** Half-range of the scatter plot (m): 2 cm … 100 m. */
private val SCALES = listOf(0.02, 0.05, 0.1, 0.2, 0.5, 1.0, 2.0, 5.0, 10.0, 20.0, 50.0, 100.0)

private fun fmtLen(m: Double): String = when {
    m.isNaN() -> "—"
    m < 1.0 -> "%.1f cm".format(m * 100)
    m < 1000.0 -> "%.2f m".format(m)
    else -> "%.2f km".format(m / 1000)
}

@Composable
fun RtkScreen(vm: MainViewModel, onSetup: () -> Unit) {
    val ui by vm.rtk.collectAsStateWithLifecycle()
    val s by vm.settings.collectAsStateWithLifecycle()
    val rx by vm.receiver.collectAsStateWithLifecycle()
    val rxRunning = rx.state == com.hamidi.pocketsdr.core.ReceiverState.RUNNING
    val locked = rx.rf.nlock
    val st = ui.status

    Column(Modifier.fillMaxSize()) {
        ScreenHeader("RTK") {
            StatusChip(if (ui.running) RtkQuality.label(st.stat) else "OFF",
                       if (ui.running) rtkColor(st.stat) else Sdr.Muted, mono = true)
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Row(horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Button(
                    onClick = { if (ui.running) vm.rtkStop() else vm.rtkStart() },
                    modifier = Modifier.weight(1f),
                    colors = ButtonDefaults.buttonColors(containerColor = if (ui.running) Sdr.Panel else Sdr.Amber,
                                                         contentColor = if (ui.running) Sdr.Text else Sdr.OnAmber),
                ) { Text(if (ui.running) "Stop RTK" else "Start RTK") }
                OutlinedButton(onClick = onSetup, modifier = Modifier.weight(1f)) { Text("Setup", color = Sdr.Amber) }
            }

            // ---- NTRIP corrections -------------------------------------------------
            SectionLabel("NTRIP corrections", Modifier.padding(start = 4.dp, top = 4.dp))
            Panel {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("${s.rtkCaster}:${s.rtkPort}/${s.rtkMount.ifEmpty { "?" }}",
                         fontFamily = Sdr.Mono, fontSize = 13.sp, color = Sdr.TextSoft)
                    val (lbl, col) = when (ui.ntrip) {
                        NtripState.OFF -> "off" to Sdr.Muted
                        NtripState.CONNECTING -> "connecting" to Sdr.Amber
                        NtripState.STREAMING -> "streaming" to Sdr.Green
                        NtripState.ERROR -> "error" to Sdr.Red
                    }
                    Text(lbl, fontSize = 13.sp, color = col)
                }
                if (ui.message.isNotEmpty()) Text(ui.message, fontSize = 12.sp, color = Sdr.Muted)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    LabeledValue("Rate", if (ui.rateBps > 0) "%.0f B/s".format(ui.rateBps) else "—")
                    LabeledValue("Base epochs", "${st.baseEpochs}")
                    LabeledValue("Station", if (st.stationId > 0 || st.baseEpochs > 0) "${st.stationId}" else "—")
                    val age = ui.correctionAgeSec
                    LabeledValue("Age", if (age.isNaN()) "—" else "%.1f s".format(age),
                                 if (!age.isNaN() && age > 10) Sdr.Red else Sdr.Text)
                }
                Text(
                    if (st.baseKnown) "Base %.6f°, %.6f°, %.1f m · %d obs".format(st.baseLat, st.baseLon, st.baseH, st.baseNobs)
                    else "Base position: waiting for RTCM 1005/1006",
                    fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Muted,
                )
            }

            // ---- solution ------------------------------------------------------------
            SectionLabel("Solution", Modifier.padding(start = 4.dp, top = 4.dp))
            Panel {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(RtkQuality.label(st.stat), fontSize = 28.sp, fontWeight = FontWeight.SemiBold,
                         color = rtkColor(st.stat))
                    Column {
                        Text("fix rate %.0f %%".format(st.fixRate), fontSize = 13.sp, color = Sdr.TextSoft)
                        Text("${st.nFix} / ${st.nSol} epochs", fontSize = 12.sp, color = Sdr.Muted)
                    }
                }
                if (st.stat != RtkQuality.NONE) {
                    Text("Lat  %.9f°".format(st.latDeg), fontFamily = Sdr.Mono, fontSize = 15.sp, color = Sdr.Text)
                    Text("Lon  %.9f°".format(st.lonDeg), fontFamily = Sdr.Mono, fontSize = 15.sp, color = Sdr.Text)
                    Text("H    %.3f m".format(st.heightM), fontFamily = Sdr.Mono, fontSize = 15.sp, color = Sdr.Text)
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        LabeledValue("σE", fmtLen(st.sdE)); LabeledValue("σN", fmtLen(st.sdN)); LabeledValue("σU", fmtLen(st.sdU))
                    }
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        LabeledValue("Ratio", "%.1f".format(st.ratio))
                        LabeledValue("Sats", "${st.ns}")
                        LabeledValue("Baseline", fmtLen(st.baselineM))
                    }
                } else {
                    Text(
                        when {
                            !ui.running -> "Start RTK to receive the base corrections."
                            !rxRunning -> "Receiver stopped: start it in Device (antenna outside)."
                            st.roverStat == 0 -> "Receiver running, no position yet ($locked satellites locked, 4 needed with navigation data)."
                            !st.baseKnown -> "Waiting for the base position."
                            else -> "Waiting for common satellites with the base."
                        }, fontSize = 13.sp, color = Sdr.Muted,
                    )
                }
                if (ui.engineMsg.isNotEmpty()) Text("RTKLIB: " + ui.engineMsg, fontSize = 12.sp,
                                                    fontFamily = Sdr.Mono, color = Sdr.Muted)
                if (ui.posFile.isNotEmpty()) Text(ui.posFile.substringAfterLast('/'), fontSize = 11.sp,
                                                  fontFamily = Sdr.Mono, color = Sdr.Muted)
            }

            // ---- scatter -------------------------------------------------------------
            SectionLabel("Horizontal scatter", Modifier.padding(start = 4.dp, top = 4.dp))
            Panel {
                Scatter(ui.points.map { it.stat }, RtkEngine.enOffsets(ui.points).first)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { vm.rtkClearPoints() }) { Text("Clear points", color = Sdr.Amber) }
                    val ctx = androidx.compose.ui.platform.LocalContext.current
                    OutlinedButton(onClick = { shareFile(ctx, ui.traceFile) }, enabled = ui.traceFile.isNotEmpty()) {
                        Text("Share debug trace", color = Sdr.Amber) }
                }
            }
            Text("Colors: FIX green · FLOAT amber · DGPS blue. Single-frequency RTK with this board: " +
                 "FLOAT is common, FIX needs a nearby base (< 10–15 km) and a stable TCXO.",
                 fontSize = 12.sp, color = Sdr.Muted, modifier = Modifier.padding(4.dp, 0.dp, 4.dp, 16.dp))
        }
    }
}

@Composable
private fun Scatter(stats: List<Int>, en: List<Pair<Double, Double>>) {
    val maxOff = en.maxOfOrNull { max(abs(it.first), abs(it.second)) } ?: 0.0
    val half = SCALES.firstOrNull { it >= maxOff * 1.1 } ?: SCALES.last()
    val grid = Sdr.Line; val axis = Sdr.Border; val center = Sdr.Text
    val colors = stats.map { rtkColor(it) }
    Column {
        Canvas(Modifier.fillMaxWidth().aspectRatio(1f)) {
            val c = Offset(size.width / 2, size.height / 2)
            val r = size.minDimension / 2 * 0.95f
            for (k in 1..4) drawCircle(grid, radius = r * k / 4, center = c, style = Stroke(1f))
            val dash = PathEffect.dashPathEffect(floatArrayOf(6f, 6f))
            drawLine(axis, Offset(c.x - r, c.y), Offset(c.x + r, c.y), pathEffect = dash)
            drawLine(axis, Offset(c.x, c.y - r), Offset(c.x, c.y + r), pathEffect = dash)
            en.forEachIndexed { i, (e, n) ->
                val p = Offset(c.x + (e / half * r).toFloat(), c.y - (n / half * r).toFloat())
                drawCircle(colors[i].copy(alpha = 0.7f), radius = 4f, center = p)
            }
            drawCircle(center, radius = 5f, center = c, style = Stroke(2f))
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("N ↑  E →", fontSize = 12.sp, color = Sdr.Muted)
            Text("circles: ${fmtLen(half / 4)} · edge ${fmtLen(half)} · ${en.size} pts",
                 fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
        }
    }
}

/** Shares a text file of the output folder (RTKLIB trace). */
private fun shareFile(ctx: android.content.Context, path: String) {
    val f = java.io.File(path)
    if (!f.exists()) return
    runCatching { java.io.FileWriter(f, true).use { it.flush() } }
    val uri = androidx.core.content.FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", f)
    val send = android.content.Intent(android.content.Intent.ACTION_SEND).apply {
        type = "text/plain"
        putExtra(android.content.Intent.EXTRA_STREAM, uri)
        addFlags(android.content.Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    ctx.startActivity(android.content.Intent.createChooser(send, f.name))
}
