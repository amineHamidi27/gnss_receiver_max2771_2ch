// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.ui.screens

import android.graphics.Bitmap
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Slider
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.DemodResult
import com.hamidi.pocketsdr.core.IridiumEngine
import com.hamidi.pocketsdr.core.IridiumMsgType
import com.hamidi.pocketsdr.core.IridiumPdoa
import com.hamidi.pocketsdr.core.IridiumState
import com.hamidi.pocketsdr.core.QdgFix
import com.hamidi.pocketsdr.core.QdgState
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.LabeledValue
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.components.SectionLabel
import com.hamidi.pocketsdr.ui.components.StatusChip
import com.hamidi.pocketsdr.ui.components.SdrIcons
import com.hamidi.pocketsdr.ui.theme.Sdr

@Composable
fun IridiumScreen(vm: MainViewModel, onBack: () -> Unit) {
    val ui by vm.iridium.collectAsStateWithLifecycle()
    BackHandler(onBack = onBack)

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(start = 8.dp, end = 20.dp, top = 16.dp, bottom = 8.dp)) {
            IconButton(onClick = onBack) { Icon(SdrIcons.Back, contentDescription = "Back", tint = Sdr.Text) }
            Text("Iridium", fontSize = 26.sp, fontWeight = FontWeight.SemiBold, color = Sdr.Text)
        }
        Column(
            Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 4.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp),
        ) {
            Button(
                onClick = { if (ui.running) vm.iridiumStop() else vm.iridiumStart() },
                modifier = Modifier.fillMaxWidth(),
                colors = ButtonDefaults.buttonColors(containerColor = if (ui.running) Sdr.Panel else Sdr.Amber,
                                                     contentColor = if (ui.running) Sdr.Text else Sdr.OnAmber),
            ) { Text(if (ui.running) "Stop monitor" else "Start Iridium monitor") }

            Panel {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text("Band 1616–1626.5 MHz", fontSize = 13.sp, color = Sdr.TextSoft)
                    StatusChip(if (ui.bursts.isEmpty()) "quiet" else "${ui.bursts.size} bursts",
                               if (ui.bursts.isEmpty()) Sdr.Muted else Sdr.Green)
                }
                if (ui.message.isNotEmpty()) Text(ui.message, fontSize = 12.sp, color = Sdr.Muted)
                if (ui.inBand) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    LabeledValue("LO", "%.3f MHz".format(ui.loMHz))
                    LabeledValue("Floor", "%.0f dB".format(ui.floorDb))
                    LabeledValue("Peak", "%.0f dB".format(ui.peakDb))
                    LabeledValue("Rate", "%.1f /s".format(ui.burstRate))
                    LabeledValue("Total", "${ui.totalBursts}")
                }
            }

            // Position fix from Doppler (experimental)
            ui.positionFix?.let { fix ->
                SectionLabel("Position Iridium (Doppler)", Modifier.padding(start = 4.dp))
                Panel {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                        StatusChip(if (fix.converged) "converged" else "computing…",
                                   if (fix.converged) Sdr.Green else Sdr.Amber)
                        LabeledValue("HDOP", "%.1f".format(fix.hdop))
                        LabeledValue("Meas", "${fix.nMeasurements}")
                        LabeledValue("Sats", "${fix.nSatellites}")
                    }
                    LabeledValue("Lat/Lon", "%+.5f / %+.5f".format(fix.lat, fix.lon))
                    LabeledValue("Alt", "%.0f m".format(fix.altM))
                    Text("Needs 5–10 min open sky, ≥2 satellites. Set height in settings for better accuracy.",
                         fontSize = 11.sp, color = Sdr.Muted)
                }
            }

            val qdg by vm.iridiumQdg.collectAsStateWithLifecycle()
            if (ui.running || qdg.qdg != null) QdgPanel(qdg, vm)

            if (ui.running) DecodePanel(ui)
            if (ui.voiceChannels.isNotEmpty()) VoiceChannelsPanel(ui, vm)
            if (ui.sats.isNotEmpty()) SatellitesPanel(ui)
            if (ui.ppmPoints > 0) ClockPanel(ui)
            if (ui.running) MessagesPanel(ui, vm)

            ui.lastDemod?.let { d ->
                if (d.ok) {
                    SectionLabel("Dernière trame décodée", Modifier.padding(start = 4.dp))
                    Panel {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            val label = when (d.msgType) {
                                IridiumMsgType.IRA -> "IRA"
                                IridiumMsgType.IBC -> "IBC"
                                IridiumMsgType.LCW -> "LCW"
                                IridiumMsgType.VOICE -> "VOICE"
                                else -> d.frameKind.ifEmpty { "unknown" }
                            }
                            Text(label, fontSize = 14.sp, fontWeight = FontWeight.SemiBold,
                                 color = when (d.msgType) {
                                     IridiumMsgType.IRA -> Sdr.Green
                                     IridiumMsgType.IBC -> Sdr.Green
                                     IridiumMsgType.VOICE -> Sdr.Amber
                                     else -> when (d.frameKind) {
                                         "ring alert" -> Sdr.Amber; "broadcast" -> Sdr.Green
                                         "voice" -> Sdr.Text; "unknown" -> Sdr.Muted; else -> Sdr.TextSoft
                                     }
                                 })
                            if (d.bchErrors >= 0) StatusChip("BCH ${d.bchErrors} err", if (d.bchErrors == 0) Sdr.Green else Sdr.Amber)
                            if (d.lcwOk) StatusChip("LCW ok", Sdr.Green)
                            StatusChip(d.direction.ifEmpty { "?" },
                                       if (d.direction == "downlink") Sdr.Green else Sdr.TextSoft)
                        }
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                            d.satId?.let { LabeledValue("Sat", "$it") }
                            d.beamId?.let { LabeledValue("Beam", "$it") }
                            LabeledValue("SNR", "%.0f dB".format(d.snrDb))
                            LabeledValue("EVM", "%.0f%%".format(d.evmPct))
                            LabeledValue("Δf", "%+.0f Hz".format(d.freqOffHz))
                        }
                        d.ira?.let { ira ->
                            val posType = if (ira.isSpaceVehicle) "Satellite (SV)" else "Spot beam"
                            LabeledValue("Position", "$posType xyz=(${ira.xKm},${ira.yKm},${ira.zKm}) km")
                            LabeledValue("Geo", "%+.2f° / %+.2f°  alt ${ira.altKm} km".format(ira.lat, ira.lon))
                            ira.pages.forEach { p ->
                                Text("PAGE tmsi=%08x msc=%02d".format(p.tmsi, p.mscId),
                                     fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Green)
                            }
                        }
                        d.iriTimeUtcMs?.let { t ->
                            val fmt = java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss", java.util.Locale.US)
                            fmt.timeZone = java.util.TimeZone.getTimeZone("UTC")
                            LabeledValue("Iridium time", fmt.format(java.util.Date(t)) + " UTC")
                        }
                        if (d.bcHex.isNotEmpty()) LabeledValue("BC", d.bcHex)
                        if (d.lcwHex.isNotEmpty()) LabeledValue("LCW", d.lcwHex)
                        d.lcw?.let { LabeledValue("LCW info", "${it.tag}: ${it.content}") }
                        if (d.text.isNotEmpty()) {
                            Text("TXT: ${d.text}", fontSize = 13.sp, fontFamily = Sdr.Mono, color = Sdr.Green)
                        }
                        if (d.ambeFrames.isNotEmpty()) {
                            Text("VOC payload, 312 bits (raw AMBE, decode externally with iridium-toolkit / ambe):",
                                 fontSize = 12.sp, color = Sdr.Amber)
                            d.ambeFrames.forEach { f ->
                                Text("  ${f.hex.take(40)}…", fontSize = 11.sp,
                                     fontFamily = Sdr.Mono, color = Sdr.Muted)
                            }
                        }
                    }
                }
            }

            // ---------- NOUVEAU : historique des trames décodées ----------
            if (ui.decoded.isNotEmpty()) {
                SectionLabel("Historique (${ui.decoded.size})", Modifier.padding(start = 4.dp))
                Panel {
                    ui.decoded.takeLast(20).reversed().forEach { d -> DecodedRow(d) }
                }
            }

            if (ui.inBand && ui.activity.isNotEmpty()) {
                SectionLabel("Channel activity (max-hold, few seconds)", Modifier.padding(start = 4.dp))
                Panel { ActivityPlot(ui) }
                Text("Each peak above the dashed line is a frequency where a burst occurred recently. " +
                     "This catches bursts even between snapshots.", fontSize = 12.sp, color = Sdr.Muted)
            }

            if (ui.inBand && ui.waterfall.isNotEmpty()) {
                SectionLabel("Waterfall · temps / fréquence", Modifier.padding(start = 4.dp))
                Panel { Waterfall(ui) }
                Text("Affichage relatif au plancher de bruit mesuré. Le haut correspond aux données les plus anciennes, " +
                     "le bas aux plus récentes.", fontSize = 12.sp, color = Sdr.Muted)
            }

            if (ui.bursts.isNotEmpty()) {
                SectionLabel("Bursts (strongest first)", Modifier.padding(start = 4.dp))
                Panel {
                    Row(Modifier.fillMaxWidth()) {
                        listOf("freq MHz" to 1f, "Doppler" to 1f, "dur ms" to 0.7f, "SNR" to 0.6f, "" to 0.8f)
                            .forEach { (h, w) -> Text(h, Modifier.weight(w), fontSize = 11.sp, color = Sdr.Muted) }
                    }
                    ui.bursts.take(12).forEach { b ->
                        Row(Modifier.fillMaxWidth()) {
                            Text("%.3f".format(b.freqHz / 1e6), Modifier.weight(1f), fontSize = 13.sp, fontFamily = Sdr.Mono)
                            Text("%+.0f kHz".format(b.offsetHz / 1e3), Modifier.weight(1f), fontSize = 13.sp,
                                 fontFamily = Sdr.Mono, color = Sdr.TextSoft)
                            Text("%.1f".format(b.durationMs), Modifier.weight(0.7f), fontSize = 13.sp, fontFamily = Sdr.Mono)
                            Text("%.0f".format(b.snrDb), Modifier.weight(0.6f), fontSize = 13.sp, fontFamily = Sdr.Mono,
                                 color = Sdr.Green)
                            Text(if (b.ringAlert) "ring" else "", Modifier.weight(0.8f), fontSize = 12.sp, color = Sdr.Amber)
                        }
                    }
                }
            }
            Text("Every burst is detected and demodulated; frames are parsed as iridium-toolkit does " +
                 "(IRA, IBC, ITL, IDA, IMS, IAQ, LCW) and reassembled into SBD, ACARS and pager messages. " +
                 "Use pocket_board_IRIDIUM_24MHz.conf with a clear-sky L-band antenna.",
                 fontSize = 12.sp, color = Sdr.Muted, modifier = Modifier.padding(4.dp, 8.dp, 4.dp, 16.dp))
        }
    }
}

@Composable
private fun VoiceChannelsPanel(ui: IridiumState, vm: MainViewModel) {
    SectionLabel("Canaux voix détectés", Modifier.padding(start = 4.dp))
    Panel {
        ui.voiceChannels.sortedBy { it.freqHz }.forEach { channel ->
            Row(
                Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically,
            ) {
                Column(Modifier.weight(1f)) {
                    Text(
                        "CH ${channel.id} · %.3f MHz · %s".format(
                            channel.freqHz / 1e6, if (channel.uplink) "UL" else "DL",
                        ),
                        fontSize = 13.sp,
                        color = Sdr.Text,
                    )
                    Text(
                        "${channel.bursts} rafales · ${channel.speechPercent}% parole",
                        fontSize = 11.sp,
                        color = Sdr.Muted,
                    )
                }
                val selected = ui.listenVoiceChannelId == channel.id
                Button(
                    onClick = { vm.iridiumListenVoiceChannel(if (selected) null else channel.id) },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = if (selected) Sdr.Amber else Sdr.Panel,
                        contentColor = if (selected) Sdr.OnAmber else Sdr.Text,
                    ),
                ) {
                    Text(if (selected) "Arrêter" else "Écouter")
                }
            }
        }
        if (ui.voicePlaybackMessage.isNotEmpty())
            Text(ui.voicePlaybackMessage, fontSize = 12.sp, color = Sdr.Muted)
        Text(
            "Les canaux sont séparés par fréquence et sens UL/DL. Des appels en créneaux TDMA différents peuvent encore partager une fréquence.",
            fontSize = 11.sp,
            color = Sdr.Muted,
        )
    }
}

/** Une ligne compacte du tableau d'historique. */
@Composable
private fun DecodedRow(d: DemodResult) {
    Row(Modifier.fillMaxWidth().padding(vertical = 2.dp)) {
        Text(d.frameKind.ifEmpty { "?" }, Modifier.weight(0.9f), fontSize = 12.sp,
             fontFamily = Sdr.Mono,
             color = when (d.frameKind) {
                 "ring alert" -> Sdr.Amber
                 "broadcast", "time/location" -> Sdr.Green
                 "voice"      -> Sdr.Text
                 else         -> Sdr.TextSoft
             })
        Text(d.satId?.toString() ?: "—", Modifier.weight(0.5f), fontSize = 12.sp,
             fontFamily = Sdr.Mono, color = Sdr.TextSoft)
        Text(
            when {
                d.ira != null           -> "IRA %+.1f/%+.1f alt=%dkm".format(d.ira.lat, d.ira.lon, d.ira.altKm)
                d.text.isNotEmpty()     -> d.text.take(40)
                d.voiceFrames > 0       -> "VOC 312 bits"
                d.bcOk || d.lcwOk       -> "BC=${d.bcHex} LCW=${d.lcwHex}"
                else                    -> "SNR %.0f".format(d.snrDb)
            },
            Modifier.weight(2.5f), fontSize = 12.sp, fontFamily = Sdr.Mono,
            color = if (d.text.isNotEmpty()) Sdr.Green else Sdr.Muted,
            maxLines = 2,
        )
    }
}

@Composable
private fun ActivityPlot(ui: IridiumState) {
    val a = ui.activity
    val thr = 7f
    val top = maxOf(a.maxOrNull() ?: 10f, thr + 3f)
    Canvas(Modifier.fillMaxWidth().aspectRatio(2.6f)) {
        val w = size.width; val h = size.height
        val yt = h * (1f - (thr / top))
        drawLine(Sdr.Border, androidx.compose.ui.geometry.Offset(0f, yt),
                 androidx.compose.ui.geometry.Offset(w, yt), strokeWidth = 1.5f,
                 pathEffect = androidx.compose.ui.graphics.PathEffect.dashPathEffect(floatArrayOf(6f, 6f)))
        var prev: androidx.compose.ui.geometry.Offset? = null
        for (k in a.indices) {
            val x = w * k / (a.size - 1).coerceAtLeast(1)
            val y = h * (1f - (a[k].coerceIn(0f, top) / top))
            val o = androidx.compose.ui.geometry.Offset(x, y)
            prev?.let { drawLine(if (a[k] > thr) Sdr.Green else Sdr.Amber, it, o, strokeWidth = 2f) }
            prev = o
        }
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text("1616.0", fontSize = 10.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
        Text("SNR dB · 1621.25", fontSize = 10.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
        Text("1626.5", fontSize = 10.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
    }
}

@Composable
private fun Waterfall(ui: IridiumState) {
    val nfft = ui.nfft
    val rows = ui.rows
    val fs = ui.fsMHz * 1e6; val lo = ui.loMHz * 1e6
    if (nfft <= 0 || rows <= 0 || fs <= 0.0 || ui.waterfall.size < nfft * rows) return
    fun frequency(bin: Int) = lo + (bin - nfft / 2.0) * fs / nfft
    var b0 = nfft
    var b1 = -1
    for (k in 0 until nfft) {
        val hz = frequency(k)
        if (hz in IridiumEngine.BAND_LO..IridiumEngine.BAND_HI) {
            b0 = minOf(b0, k)
            b1 = maxOf(b1, k)
        }
    }
    if (b1 <= b0 || rows == 0) return

    val w = b1 - b0 + 1
    val windowMs = ui.rowMs * rows
    var dynamicRangeDb by remember { mutableFloatStateOf(30f) }
    val minDb = ui.floorDb - 6f
    val maxDb = minDb + dynamicRangeDb

    val image = remember(ui.waterfall, nfft, rows, b0, b1, minDb, maxDb) {
        val bitmap = Bitmap.createBitmap(w, rows, Bitmap.Config.ARGB_8888)
        val pixels = IntArray(w * rows)
        for (r in 0 until rows) {
            val rowBase = r * nfft
            for (k in 0 until w) {
                val db = ui.waterfall[rowBase + b0 + k]
                val linear = ((db - minDb) / dynamicRangeDb).coerceIn(0f, 1f)
                val corrected = Math.pow(linear.toDouble(), 0.78).toFloat()
                pixels[r * w + k] = waterfallColor(corrected)
            }
        }
        bitmap.setPixels(pixels, 0, w, 0, 0, w, rows)
        bitmap.asImageBitmap()
    }

    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("NIVEAU RELATIF", fontSize = 10.sp, fontWeight = FontWeight.SemiBold, color = Sdr.TextSoft)
            Text("Plancher %.1f dB  ·  plage %.0f dB".format(ui.floorDb, dynamicRangeDb),
                 fontSize = 10.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
        }

        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Column(
                Modifier.width(42.dp).height(190.dp),
                verticalArrangement = Arrangement.SpaceBetween,
            ) {
                listOf(1.0, 0.75, 0.5, 0.25, 0.0).map { fraction ->
                    val ms = windowMs * fraction
                    if (ms == 0.0) "0 ms" else "−%.0f ms".format(ms)
                }
                    .forEach { Text(it, fontSize = 9.sp, fontFamily = Sdr.Mono, color = Sdr.Muted) }
            }
            Canvas(Modifier.weight(1f).height(190.dp)) {
                val plot = androidx.compose.ui.geometry.Offset.Zero
                drawRect(androidx.compose.ui.graphics.Color(0xFF08131F))
                drawImageScaled(image, size.width, size.height)

                val gridColor = androidx.compose.ui.graphics.Color(0x66D9E8F5)
                val labelFractions = listOf(0f, 0.25f, 0.5f, 0.75f, 1f)
                labelFractions.forEachIndexed { index, fraction ->
                    val x = size.width * fraction
                    drawLine(
                        color = if (index == 2) Sdr.Green.copy(alpha = 0.8f) else gridColor,
                        start = androidx.compose.ui.geometry.Offset(x, 0f),
                        end = androidx.compose.ui.geometry.Offset(x, size.height),
                        strokeWidth = if (index == 2) 1.4f else 0.8f,
                    )
                }
                for (i in 0..4) {
                    val y = size.height * i / 4f
                    drawLine(
                        color = gridColor,
                        start = androidx.compose.ui.geometry.Offset(0f, y),
                        end = androidx.compose.ui.geometry.Offset(size.width, y),
                        strokeWidth = 0.8f,
                    )
                }
                drawRect(
                    color = androidx.compose.ui.graphics.Color(0x99D9E8F5),
                    topLeft = plot,
                    size = size,
                    style = androidx.compose.ui.graphics.drawscope.Stroke(width = 1f),
                )
            }
            Row(Modifier.width(54.dp).height(190.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                Canvas(Modifier.width(12.dp).height(190.dp)) {
                    drawRect(
                        brush = androidx.compose.ui.graphics.Brush.verticalGradient(
                            colors = listOf(
                                waterfallColor(1f).toComposeColor(),
                                waterfallColor(0.75f).toComposeColor(),
                                waterfallColor(0.45f).toComposeColor(),
                                waterfallColor(0.15f).toComposeColor(),
                                waterfallColor(0f).toComposeColor(),
                            ),
                        ),
                    )
                }
                Column(Modifier.height(190.dp), verticalArrangement = Arrangement.SpaceBetween) {
                    Text("%.0f".format(maxDb), fontSize = 9.sp, fontFamily = Sdr.Mono, color = Sdr.TextSoft)
                    Text("%.0f".format((maxDb + minDb) / 2f), fontSize = 9.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
                    Text("%.0f".format(minDb), fontSize = 9.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
                }
            }
        }

        Row(Modifier.fillMaxWidth().padding(start = 50.dp, end = 50.dp),
            horizontalArrangement = Arrangement.SpaceBetween) {
            listOf(1616.0, 1618.625, 1621.25, 1623.875, 1626.5).forEachIndexed { index, mhz ->
                Text(
                    if (index == 0 || index == 4 || index == 2) "%.2f".format(mhz) else "%.3f".format(mhz),
                    fontSize = 9.sp,
                    fontFamily = Sdr.Mono,
                    color = if (index == 2) Sdr.Green else Sdr.Muted,
                )
            }
        }
        Text("Fréquence (MHz)  ·  Temps relatif (haut → ancien, bas → récent)",
             Modifier.fillMaxWidth(), fontSize = 10.sp, color = Sdr.Muted)

        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            Text("Dynamique", fontSize = 11.sp, color = Sdr.TextSoft)
            Text("%.0f dB".format(dynamicRangeDb), fontSize = 11.sp, fontFamily = Sdr.Mono, color = Sdr.Green)
        }
        Slider(
            value = dynamicRangeDb,
            onValueChange = { dynamicRangeDb = it },
            valueRange = 15f..60f,
            steps = 8,
        )

        Text("Échelle couleur : puissance relative au plancher de bruit (dB)",
             Modifier.fillMaxWidth(), fontSize = 10.sp, color = Sdr.Muted)
    }
}

private fun DrawScope.drawImageScaled(img: androidx.compose.ui.graphics.ImageBitmap, w: Float, h: Float) {
    drawImage(
        img,
        dstSize = androidx.compose.ui.unit.IntSize(w.toInt(), h.toInt()),
        filterQuality = androidx.compose.ui.graphics.FilterQuality.None,
    )
}

private fun Int.toComposeColor() = androidx.compose.ui.graphics.Color(this)

/** Calibrated palette: deep navy → cyan → green → amber → red. */
private fun waterfallColor(t: Float): Int {
    val x = t.coerceIn(0f, 1f)
    val r: Float
    val g: Float
    val b: Float
    when {
        x < 0.15f -> {
            val u = x / 0.15f
            r = 0.05f + u * 0.12f
            g = 0.10f + u * 0.55f
            b = 0.25f + u * 0.55f
        }
        x < 0.45f -> {
            val u = (x - 0.15f) / 0.30f
            r = 0.12f + u * 0.28f
            g = 0.65f + u * 0.20f
            b = 0.80f - u * 0.20f
        }
        x < 0.75f -> {
            val u = (x - 0.45f) / 0.30f
            r = 0.40f + u * 0.45f
            g = 0.85f + u * 0.12f
            b = 0.60f - u * 0.40f
        }
        else -> {
            val u = (x - 0.75f) / 0.25f
            r = 0.85f + u * 0.15f
            g = 0.97f - u * 0.46f
            b = 0.20f - u * 0.18f
        }
    }
    return (0xFF shl 24) or ((r * 255).toInt() shl 16) or ((g * 255).toInt() shl 8) or (b * 255).toInt()
}

// ---- continuous decoding (iridium-toolkit port) -------------------------------------------------

@Composable
private fun DecodePanel(ui: IridiumState) {
    val st = ui.stats
    SectionLabel("Décodage continu (toutes les rafales)", Modifier.padding(start = 4.dp))
    Panel {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            LabeledValue("Rafales", "%.0f /s".format(st.burstsPerS))
            LabeledValue("Trames", "%.1f /s".format(st.framesPerS))
            LabeledValue("Détectées", "${st.detected}")
            LabeledValue("Perdues", "${st.dropped + st.queueDropped}",
                         if (st.dropped + st.queueDropped > 0) Sdr.Amber else Sdr.Text)
        }
        val order = listOf(IridiumMsgType.IRA, IridiumMsgType.IBC, IridiumMsgType.ITL, IridiumMsgType.IDA,
                           IridiumMsgType.IMS, IridiumMsgType.IAQ, IridiumMsgType.LCW, IridiumMsgType.VOICE)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            order.forEach { t -> LabeledValue(t.name, "${st.perType[t] ?: 0}") }
        }
        Text("Non décodées : ${st.perType[IridiumMsgType.UNKNOWN] ?: 0} · paquets IDA : ${st.idaPackets} · " +
             "SBD : ${st.sbdMessages}" + if (st.gaps > 0) " · reprises : ${st.gaps}" else "",
             fontSize = 12.sp, color = Sdr.Muted)
    }
}

@Composable
private fun SatellitesPanel(ui: IridiumState) {
    SectionLabel("Satellites (IRA, plan / position par ITL)", Modifier.padding(start = 4.dp))
    Panel {
        Row(Modifier.fillMaxWidth()) {
            listOf("sat" to 0.5f, "plan" to 0.8f, "lat / lon" to 1.6f, "alt" to 0.6f, "faisc." to 0.6f, "âge" to 0.6f)
                .forEach { (h, w) -> Text(h, Modifier.weight(w), fontSize = 11.sp, color = Sdr.Muted) }
        }
        val now = System.currentTimeMillis()
        ui.sats.take(20).forEach { s ->
            Row(Modifier.fillMaxWidth()) {
                Text("%03d".format(s.satId), Modifier.weight(0.5f), fontSize = 12.sp, fontFamily = Sdr.Mono)
                Text(s.planeSlot ?: "—", Modifier.weight(0.8f), fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Green)
                Text("%+.1f / %+.1f".format(s.lat, s.lon), Modifier.weight(1.6f), fontSize = 12.sp, fontFamily = Sdr.Mono)
                Text("${s.altKm}", Modifier.weight(0.6f), fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.TextSoft)
                Text("${s.beams.size}", Modifier.weight(0.6f), fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.TextSoft)
                Text("%d s".format(((now - s.lastWallMs) / 1000).coerceAtLeast(0)), Modifier.weight(0.6f),
                     fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
            }
        }
        Text("Identifiants internes Iridium. Plan / position (P1–P6, S01–S11) : par la trame ITL émise en même " +
             "temps que l'IRA, 4 canaux plus haut (reassembler itlmap).", fontSize = 11.sp, color = Sdr.Muted)
    }
}

@Composable
private fun ClockPanel(ui: IridiumState) {
    SectionLabel("Horloge du récepteur contre le temps Iridium", Modifier.padding(start = 4.dp))
    Panel {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            LabeledValue("Écart", ui.ppm?.let { "%+.3f ppm".format(it) } ?: "—")
            LabeledValue("Points IBC", "${ui.ppmPoints}")
            LabeledValue("Durée", "%.0f min".format(ui.ppmSpanS / 60))
            if (!ui.clockOffsetS.isNaN()) LabeledValue("Horloge système", "%+.3f s".format(ui.clockOffsetS))
        }
        Text("Pente du temps d'échantillonnage (TCXO du MAX2771) contre l'heure Iridium des trames IBC, comme " +
             "le mode ppm du toolkit. Le temps de propagation (2,6 à 10 ms) n'est pas corrigé : il faut " +
             "plusieurs minutes et plusieurs satellites.", fontSize = 11.sp, color = Sdr.Muted)
        Row(Modifier.fillMaxWidth().padding(top = 8.dp), horizontalArrangement = Arrangement.SpaceBetween) {
            LabeledValue("Échantillons USB / horloge PC", ui.usbPpm?.let { "%+.1f ppm".format(it) } ?: "—")
            LabeledValue("Durée", "%.0f s".format(ui.usbSpanS))
        }
        Text("Pente des échantillons reçus contre l'horloge du PC. Le TCXO et le PC sont à quelques ppm : " +
             "des centaines de ppm en négatif = échantillons perdus avant le compteur (USB / FIFO du FX2). " +
             "Si cette valeur est proche de 0 alors que l'écart Iridium ne l'est pas, l'erreur vient de la " +
             "datation des trames.", fontSize = 11.sp, color = Sdr.Muted)
    }
}

@Composable
private fun QdgPanel(q: QdgState, vm: MainViewModel) {
    var showPos by remember { mutableStateOf(false) }
    SectionLabel("Géolocalisation QDG en temps réel (orbites TLE)", Modifier.padding(start = 4.dp))
    Panel {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
            LabeledValue("Salves ring alert", "${q.bursts}")
            LabeledValue("Durée", "%.1f min".format(q.spanS / 60))
            LabeledValue("TLE", if (q.tleSats > 0) "${q.tleSats} sat." else "—")
            LabeledValue("Âge TLE", if (q.tleAgeH.isFinite()) "%.0f h".format(q.tleAgeH) else "—")
        }
        if (q.message.isNotEmpty()) Text(q.message, fontSize = 12.sp, color = Sdr.Muted)
        if (q.tleMessage.isNotEmpty()) Text(q.tleMessage, fontSize = 11.sp, color = Sdr.Muted)
        if (q.qdg != null || q.twoStep != null) {
            QdgRow("QDG", q.qdg, q.hasRef, Sdr.Amber)
            QdgRow("2 étapes", q.twoStep, q.hasRef, Sdr.Green)
            q.qdg?.let { f ->
                f.rejectedKm?.let {
                    Text(if (f.refined) "Recherche QDG globale rejetée (faux pic à %.0f km de la solution 2 étapes) : QDG affinée autour de la solution 2 étapes (pic de la carte fine, b de la solution 2 étapes)".format(it)
                         else "QDG rejetée : à %.0f km de la solution 2 étapes (faux pic de la QDG)".format(it),
                        fontSize = 11.sp, color = Sdr.Amber)
                }
            }
        }
        if (IridiumPdoa.count > 0) Text("Deux antennes (même LO sur CH1 et CH2) : phase de ${IridiumPdoa.count} salves " +
            "écrite dans ${IridiumPdoa.file?.name ?: "—"} (orientation : pdoa_app.py)", fontSize = 11.sp, color = Sdr.Muted)
        if (q.history.count { it.errQdgKm != null || it.err2sKm != null } >= 2) QdgHistory(q)
        if (q.mapCoarse != null || q.mapFine != null) QdgMaps(q, showPos)
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically) {
            Text("Afficher la position", fontSize = 13.sp, color = Sdr.TextSoft)
            Switch(checked = showPos, onCheckedChange = { showPos = it })
        }
        if (showPos) {
            q.qdg?.let { LabeledValue("QDG lat / lon", "%+.5f / %+.5f".format(it.lat, it.lon)) }
            q.twoStep?.let { LabeledValue("2 étapes lat / lon", "%+.5f / %+.5f".format(it.lat, it.lon)) }
        }
        if (q.qdg != null) Text("Par calcul : ${q.usedQdg} salves (QDG), ${q.used2s} (2 étapes, > 13 dB) · " +
            "calcul %.1f s · heure : %s".format(q.solveMs / 1000.0, q.clockSource), fontSize = 11.sp, color = Sdr.Muted)
        Text("Les satellites Iridium (orbites TLE, SGP4) émettent, le récepteur est l'inconnue. Chaque salve du " +
             "canal ring alert (1626,27 MHz) est compressée (spectre du préambule de 2,56 ms) ; toutes les 30 s, " +
             "la QDG (somme sur les satellites, comme Pojani et al.) et la méthode en 2 étapes (fréquence de chaque " +
             "salve) cherchent la position et le décalage b du TCXO. L'erreur est calculée contre le fix GNSS du " +
             "récepteur ; la hauteur vient du réglage, sinon du GNSS. Il faut plusieurs satellites et ~10 min.",
             fontSize = 11.sp, color = Sdr.Muted)
        TextButton(onClick = { vm.iridiumReloadTle() }) { Text("Mettre à jour les TLE") }
    }
}

@Composable
private fun QdgRow(name: String, f: QdgFix?, hasRef: Boolean, color: androidx.compose.ui.graphics.Color) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(name, fontSize = 13.sp, fontWeight = FontWeight.SemiBold, color = color, modifier = Modifier.width(80.dp))
        LabeledValue("Erreur / GNSS", when {
            f == null -> "—"
            f.errKm != null -> if (f.errKm < 10) "%.2f km".format(f.errKm) else "%.0f km".format(f.errKm)
            hasRef -> "—"
            else -> "pas de fix GNSS"
        })
        LabeledValue("b (TCXO)", f?.let { "%+.0f Hz".format(it.bHz) } ?: "—")
        LabeledValue("Qualité", f?.quality?.takeIf { it.isFinite() }?.let { "%.2f".format(it) } ?: "—")
    }
}

/**
 * QDG score maps: coarse search (+-1200 km, max over b) and around the solution (+-15 km, fitted b).
 * o = QDG solution, x = GNSS fix. The coarse map is centred on the search centre (GNSS fix rounded to 5 deg,
 * or a fixed point): its hot spot and markers give the position to ~20 km, so it is shown only with
 * [showPos]. The fine map is centred on the solution: its offsets are errors only.
 */
@Composable
private fun QdgMaps(q: QdgState, showPos: Boolean) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        for ((m, coarse) in listOf(q.mapCoarse to true, q.mapFine to false)) {
            Column(Modifier.weight(1f)) {
                if (m == null) {
                    Text("—", fontSize = 11.sp, color = Sdr.Muted)
                } else if (coarse && !showPos) {
                    Text("Recherche large ±%.0f km : masquée (elle situe la position à ~20 km près). ".format(m.halfKm) +
                         "Activer « Afficher la position » pour la voir.", fontSize = 11.sp, color = Sdr.Muted)
                } else {
                    QdgMapCanvas(m, coarse)
                    val refTxt = if (m.refDnKm != null && m.refDeKm != null) {
                        val e = kotlin.math.hypot(m.refDnKm - m.fixDnKm, m.refDeKm - m.fixDeKm)
                        val out = kotlin.math.abs(m.refDnKm) > m.halfKm || kotlin.math.abs(m.refDeKm) > m.halfKm
                        " · x à " + (if (e < 10) "%.2f km".format(e) else "%.0f km".format(e)) + (if (out) " (hors carte)" else "")
                    } else " · pas de fix GNSS"
                    Text(if (coarse) "Recherche large ±%.0f km (barre 500 km)%s".format(m.halfKm, refTxt)
                         else "Autour de la solution ±%.0f km (barre 5 km)%s".format(m.halfKm, refTxt),
                         fontSize = 11.sp, color = Sdr.Muted)
                }
            }
        }
    }
    Text("Score QDG (bleu faible → rouge fort) ; o : solution QDG, x : fix GNSS. Le pic se resserre avec le " +
         "nombre de satellites et la durée.", fontSize = 11.sp, color = Sdr.Muted)
}

/** Turbo-like colour map, t in [0, 1] (polynomial fit, A. Mikhailov 2019). Also used by the desktop map overlay. */
internal fun turbo(t0: Float): androidx.compose.ui.graphics.Color {
    val t = t0.coerceIn(0f, 1f).toDouble()
    val r = 0.13572138 + t * (4.61539260 + t * (-42.66032258 + t * (132.13108234 + t * (-152.94239396 + t * 59.28637943))))
    val g = 0.09140261 + t * (2.19418839 + t * (4.84296658 + t * (-14.18503333 + t * (4.27729857 + t * 2.82956604))))
    val b = 0.10667330 + t * (12.64194608 + t * (-60.58204836 + t * (110.36276771 + t * (-89.90310912 + t * 27.34824973))))
    return androidx.compose.ui.graphics.Color(r.toFloat().coerceIn(0f, 1f), g.toFloat().coerceIn(0f, 1f), b.toFloat().coerceIn(0f, 1f))
}

@Composable
private fun QdgMapCanvas(m: com.hamidi.pocketsdr.core.QdgMap, coarse: Boolean) {
    val n = m.n
    val (lo, span) = remember(m) {
        var lo = Float.POSITIVE_INFINITY; var hi = Float.NEGATIVE_INFINITY
        for (x in m.v) if (x.isFinite()) { if (x < lo) lo = x; if (x > hi) hi = x }
        Pair(if (lo.isFinite()) lo else 0f, (hi - lo).takeIf { it > 0f && it.isFinite() } ?: 1f)
    }
    Canvas(Modifier.fillMaxWidth().aspectRatio(1f)) {
        val cw = size.width / n; val ch = size.height / n
        for (gi in 0 until n) for (gj in 0 until n) {
            val v = m.v[gi * n + gj]
            drawRect(turbo(if (v.isFinite()) (v - lo) / span else 0f),
                topLeft = Offset(gj * cw, (n - 1 - gi) * ch), size = androidx.compose.ui.geometry.Size(cw + 0.5f, ch + 0.5f))
        }
        // grid points span -half..half; cells add half a step on each side
        val stepKm = 2 * m.halfKm / (n - 1)
        val ext = 2 * m.halfKm + stepKm
        fun px(dn: Double, de: Double) = Offset(
            ((de + m.halfKm + stepKm / 2) / ext * size.width).toFloat(),
            ((1 - (dn + m.halfKm + stepKm / 2) / ext) * size.height).toFloat())
        val white = androidx.compose.ui.graphics.Color.White
        val r = size.width / 30
        val o = px(m.fixDnKm, m.fixDeKm)
        drawCircle(white, r, o, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 3f))
        if (m.refDnKm != null && m.refDeKm != null) {
            val p = px(m.refDnKm.coerceIn(-m.halfKm, m.halfKm), m.refDeKm.coerceIn(-m.halfKm, m.halfKm))
            drawLine(white, Offset(p.x - r, p.y - r), Offset(p.x + r, p.y + r), strokeWidth = 3f)
            drawLine(white, Offset(p.x - r, p.y + r), Offset(p.x + r, p.y - r), strokeWidth = 3f)
        }
        // scale bar, bottom left
        val barKm = if (coarse) 500.0 else 5.0
        val bw = (barKm / ext * size.width).toFloat()
        val y = size.height - 8f
        drawLine(white, Offset(8f, y), Offset(8f + bw, y), strokeWidth = 4f)
    }
}

/** Error against GNSS over time, log scale: QDG (amber) and two-step (green). */
@Composable
private fun QdgHistory(q: QdgState) {
    val pts = q.history
    val all = pts.flatMap { listOfNotNull(it.errQdgKm, it.err2sKm) }.filter { it > 0 }
    if (all.isEmpty()) return
    val lo = kotlin.math.floor(kotlin.math.log10(all.min().coerceAtLeast(0.01)))
    val hi = kotlin.math.ceil(kotlin.math.log10(all.max().coerceAtLeast(0.02))).coerceAtLeast(lo + 1)
    val t0 = pts.first().minutes; val t1 = pts.last().minutes.coerceAtLeast(t0 + 1e-3)
    Canvas(Modifier.fillMaxWidth().height(120.dp)) {
        fun xy(m: Double, e: Double) = Offset(
            ((m - t0) / (t1 - t0) * size.width).toFloat(),
            (size.height * (1 - (kotlin.math.log10(e.coerceAtLeast(1e-3)) - lo) / (hi - lo))).toFloat())
        var d = lo
        while (d <= hi) {
            val y = (size.height * (1 - (d - lo) / (hi - lo))).toFloat()
            drawLine(Sdr.Muted.copy(alpha = 0.3f), Offset(0f, y), Offset(size.width, y), strokeWidth = 1f)
            d += 1.0
        }
        for ((sel, col) in listOf<Pair<(com.hamidi.pocketsdr.core.QdgPoint) -> Double?, androidx.compose.ui.graphics.Color>>(
                { p: com.hamidi.pocketsdr.core.QdgPoint -> p.errQdgKm } to Sdr.Amber,
                { p: com.hamidi.pocketsdr.core.QdgPoint -> p.err2sKm } to Sdr.Green)) {
            var prev: Offset? = null
            for (p in pts) {
                val e = sel(p) ?: run { prev = null; null } ?: continue
                val o = xy(p.minutes, e)
                prev?.let { drawLine(col, it, o, strokeWidth = 3f) }
                drawCircle(col, 4f, o)
                prev = o
            }
        }
    }
    Text("Erreur contre le GNSS (km, échelle log, lignes : 10^%.0f à 10^%.0f km) en fonction du temps (%.0f à %.0f min)"
        .format(lo, hi, t0, t1), fontSize = 11.sp, color = Sdr.Muted)
}

@Composable
private fun MessagesPanel(ui: IridiumState, vm: MainViewModel) {
    var ask by remember { mutableStateOf(false) }
    SectionLabel("Messages réassemblés (${ui.messages.size})", Modifier.padding(start = 4.dp))
    Panel {
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically) {
            Text("Afficher le contenu", fontSize = 13.sp, color = Sdr.Text)
            Switch(checked = ui.showContent, onCheckedChange = { on -> if (on) ask = true else vm.iridiumShowContent(false) })
        }
        if (ui.messages.isEmpty()) Text("Aucun message SBD, ACARS ou pager pour l'instant.", fontSize = 12.sp, color = Sdr.Muted)
        val fmt = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.US)
        ui.messages.take(50).forEach { m ->
            Column(Modifier.fillMaxWidth().padding(vertical = 3.dp)) {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    StatusChip(m.kind, when (m.kind) { "ACARS" -> Sdr.Green; "Pager" -> Sdr.Amber; else -> Sdr.TextSoft })
                    Text(fmt.format(java.util.Date(m.wallMs)), fontSize = 12.sp, fontFamily = Sdr.Mono, color = Sdr.Muted)
                    Text(m.summary, fontSize = 12.sp, color = Sdr.TextSoft)
                }
                if (ui.showContent) Text(m.content, fontSize = 11.sp, fontFamily = Sdr.Mono, color = Sdr.Text)
            }
        }
    }
    if (ask) AlertDialog(
        onDismissRequest = { ask = false },
        title = { Text("Contenu des messages") },
        text = {
            Text("Ces messages (SBD, ACARS, pager) sont des communications de tiers. Les intercepter, les " +
                 "conserver ou les divulguer peut être interdit (en France : art. 226-15 du Code pénal). " +
                 "L'affichage n'est activé que pour cette session et rien n'est enregistré.")
        },
        confirmButton = { TextButton(onClick = { ask = false; vm.iridiumShowContent(true) }) { Text("Afficher") } },
        dismissButton = { TextButton(onClick = { ask = false }) { Text("Annuler") } },
    )
}
