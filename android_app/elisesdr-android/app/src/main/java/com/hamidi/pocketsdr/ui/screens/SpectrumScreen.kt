// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.screens

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.core.RfChannelView
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.EmptyState
import com.hamidi.pocketsdr.ui.components.LabeledValue
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.components.StatusChip
import com.hamidi.pocketsdr.ui.theme.Sdr

@Composable
fun SpectrumScreen(vm: MainViewModel) {
    val rx by vm.receiver.collectAsStateWithLifecycle()
    val running = rx.state == ReceiverState.RUNNING
    val settings by vm.settings.collectAsStateWithLifecycle()
    val itf by vm.interference.collectAsStateWithLifecycle()

    Column(Modifier.fillMaxSize()) {
        ScreenHeader("Spectrum") {
            if (running) {
                val ok = rx.rf.bufferUse < 80.0
                StatusChip("%.1f MB/s".format(rx.rf.rateMBs), if (ok) Sdr.Green else Sdr.Red, mono = true)
            }
        }
        if (!running || rx.rfViews.isEmpty()) {
            EmptyState("No IF data", "Start the receiver on the Device tab.")
            return@Column
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState())
                .padding(horizontal = 16.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp),
        ) {
            rx.rfViews.forEach { v ->
                RfChannelPanel(v, fs = rx.rf.fs, onGain = { g -> vm.setGain(v.index - 1, g) },
                               interference = itf.filter { it.ch == v.index })
            }
            MitigationPanel(itf.filter { it.ch == 0 }, settings.ifmNotch, settings.ifmBlank, vm::setNotch, vm::setBlanking)
            Panel {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    LabeledValue("Buffer", "%.0f %%".format(rx.rf.bufferUse),
                        if (rx.rf.bufferUse < 80) Sdr.Text else Sdr.Red)
                    LabeledValue("Received", "%.0f MB".format(rx.rf.totalMB))
                    LabeledValue("Elapsed", "%d s".format(rx.elapsedSec))
                }
            }
        }
    }
}

@Composable
private fun RfChannelPanel(v: RfChannelView, fs: Double, onGain: (Int) -> Unit,
                           interference: List<com.hamidi.pocketsdr.core.Interference> = emptyList()) {
    val color = Sdr.rfColors[(v.index - 1) % Sdr.rfColors.size]
    val complex = v.iq == 2
    Panel(contentPadding = 14) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(10.dp).clip(CircleShape).background(color))
            Text("  CH${v.index}", fontSize = 15.sp, fontWeight = FontWeight.Medium,
                modifier = Modifier.weight(1f))
            Text("LO %.3f MHz".format(v.lo / 1e6), style = Sdr.mono13.copy(color = Sdr.Muted))
        }
        PsdPlot(v.psd, color, Modifier.fillMaxWidth().height(130.dp))
        val half = fs / 2e6
        val f0 = if (complex) -half else 0.0
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            for (k in 0..4) {
                val f = f0 + (half - f0) * k / 4.0
                Text("%+.1f".format(f), fontSize = 11.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            PsdStats(v.psd)
            Text("MHz from LO", fontSize = 11.sp, color = Sdr.Muted)
        }
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Bottom) {
            Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("I / Q levels", fontSize = 12.sp, color = Sdr.Muted)
                HistBars(v.hist.i, v.hist.q, color)
            }
            if (v.gain >= 0) GainStepper(v.gain, onGain)
        }
        InterferenceList("Interference CH${v.index}", interference)
    }
}

/** Display range of a PSD: top / bottom (dB), rounded so that the grid falls on round values. */
private fun psdRange(psd: FloatArray): Pair<Float, Float>? {
    val finite = psd.filter { it.isFinite() }
    if (finite.isEmpty()) return null
    val hi = finite.max() + 3f
    val lo = hi - maxOf(25f, hi - finite.min())
    val step = dbStep(hi - lo)
    return Pair(kotlin.math.ceil(hi / step) * step, kotlin.math.floor(lo / step) * step)
}

private fun dbStep(span: Float): Float = when {
    span <= 30f -> 5f
    span <= 60f -> 10f
    else -> 20f
}

@Composable
private fun PsdPlot(psd: FloatArray, color: Color, modifier: Modifier) {
    val tm = rememberTextMeasurer()
    val labelStyle = TextStyle(fontSize = 10.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
    val grid = Sdr.Line
    val ground = Sdr.Ground
    Canvas(modifier.clip(RoundedCornerShape(10.dp)).background(ground)) {
        val w = size.width
        val h = size.height
        for (k in 1..3) drawLine(grid, Offset(w * k / 4f, 0f), Offset(w * k / 4f, h), 1f)
        val range = if (psd.size >= 2) psdRange(psd) else null
        if (range == null) {
            for (k in 1..4) drawLine(grid, Offset(0f, h * k / 5f), Offset(w, h * k / 5f), 1f)
            return@Canvas
        }
        val (hi, lo) = range
        val yOf = { db: Float -> h * (1f - (db - lo) / (hi - lo)) }
        // horizontal dB grid + labels
        val step = dbStep(hi - lo)
        var db = lo
        while (db <= hi + 0.01f) {
            val y = yOf(db)
            if (y > 1f && y < h - 1f) drawLine(grid, Offset(0f, y), Offset(w, y), 1f)
            val txt = tm.measure("%.0f".format(db), labelStyle)
            val ty = (y - txt.size.height / 2f).coerceIn(0f, h - txt.size.height)
            drawText(txt, topLeft = Offset(4.dp.toPx(), ty))
            db += step
        }
        val unit = tm.measure("dB", labelStyle)
        drawText(unit, topLeft = Offset(w - unit.size.width - 4.dp.toPx(), 2.dp.toPx()))
        // spectrum
        val path = Path()
        psd.forEachIndexed { i, p ->
            val x = w * i / (psd.size - 1)
            val y = yOf(if (p.isFinite()) p else lo)
            if (i == 0) path.moveTo(x, y) else path.lineTo(x, y)
        }
        drawPath(path, color, style = Stroke(width = 1.5.dp.toPx()))
    }
}

/** Peak, noise floor (median) and their difference, in dB. */
@Composable
private fun PsdStats(psd: FloatArray) {
    val f = psd.filter { it.isFinite() }.sorted()
    if (f.isEmpty()) return
    val peak = f.last()
    val floor = f[f.size / 2]
    Text(
        "peak %.1f dB   floor %.1f dB   Δ %.1f dB".format(peak, floor, peak - floor),
        fontSize = 11.sp, fontFamily = Sdr.Mono, color = Sdr.Muted,
    )
}

@Composable
private fun HistBars(i: List<Double>, q: List<Double>, color: Color) {
    val max = (i + q).maxOrNull()?.takeIf { it > 0 } ?: 1.0
    Row(Modifier.height(40.dp), horizontalArrangement = Arrangement.spacedBy(3.dp),
        verticalAlignment = Alignment.Bottom) {
        i.forEach { Box(Modifier.width(8.dp).height((40 * it / max).dp).background(color)) }
        if (q.any { it > 0 }) {
            Box(Modifier.width(6.dp))
            q.forEach {
                Box(Modifier.width(8.dp).height((40 * it / max).dp).background(color.copy(alpha = 0.55f)))
            }
        }
    }
}

@Composable
private fun GainStepper(gain: Int, onGain: (Int) -> Unit) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        StepButton("−") { onGain((gain - 1).coerceAtLeast(0)) }
        Column(Modifier.widthIn(min = 64.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            Text("GAIN", fontSize = 11.sp, color = Sdr.Muted)
            Text(if (gain == 0) "AGC" else "$gain dB", fontSize = 17.sp, fontFamily = Sdr.Mono)
        }
        StepButton("+") { onGain((gain + 1).coerceAtMost(64)) }
    }
}

@Composable
private fun StepButton(label: String, onClick: () -> Unit) {
    val shape = RoundedCornerShape(12.dp)
    TextButton(
        onClick = onClick,
        modifier = Modifier.size(44.dp).border(1.dp, Sdr.Border, shape),
        shape = shape,
        contentPadding = PaddingValues(0.dp),
    ) { Text(label, fontSize = 20.sp, color = Sdr.Text) }
}

@Composable
private fun InterferenceList(title: String, items: List<com.hamidi.pocketsdr.core.Interference>) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Text(title, fontSize = 13.sp, fontWeight = FontWeight.Medium, modifier = Modifier.weight(1f))
        Text(if (items.isEmpty()) "none detected" else "${items.size} detected", fontSize = 12.sp,
             color = if (items.isEmpty()) Sdr.Green else Sdr.Amber)
    }
    items.forEach { it0 ->
        val removed = it0.notched
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(it0.type.label, fontSize = 14.sp, color = if (removed) Sdr.Green else Sdr.Text,
                     modifier = Modifier.weight(1f))
                if (!it0.levelDb.isNaN()) Text("+%.0f dB".format(it0.levelDb), fontSize = 12.sp,
                                               fontFamily = Sdr.Mono, color = Sdr.Muted)
                if (removed) Text("  removed", fontSize = 12.sp, color = Sdr.Green)
            }
            if (it0.detail.isNotEmpty()) Text(it0.detail, fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.TextSoft)
            Text(it0.type.mitigation, fontSize = 12.sp, color = Sdr.Muted)
        }
    }
}

@Composable
private fun MitigationPanel(
    global: List<com.hamidi.pocketsdr.core.Interference>,
    notch: Boolean, blank: Boolean,
    onNotch: (Boolean) -> Unit, onBlank: (Boolean) -> Unit,
) {
    Panel(contentPadding = 14) {
        Text("Interference mitigation (all channels)", fontSize = 15.sp, fontWeight = FontWeight.Medium)
        if (global.isNotEmpty()) InterferenceList("Receiver", global)
        com.hamidi.pocketsdr.ui.components.ToggleRow("Notch filters (automatic)",
            "Cancels stable narrowband lines (up to 4 per channel)", notch, onChange = onNotch)
        com.hamidi.pocketsdr.ui.components.ToggleRow("Pulse blanking",
            "Zeroes 64-sample blocks whose power jumps far above normal", blank, showDivider = false, onChange = onBlank)
    }
}
