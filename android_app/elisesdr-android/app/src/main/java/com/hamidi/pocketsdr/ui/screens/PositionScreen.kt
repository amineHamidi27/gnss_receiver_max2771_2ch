// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.screens

import android.content.Intent
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import com.hamidi.pocketsdr.ui.components.isLandscape
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Icon
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.core.content.FileProvider
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.ChannelStatus
import com.hamidi.pocketsdr.core.ReceiverState
import com.hamidi.pocketsdr.core.TrackPoint
import com.hamidi.pocketsdr.data.CoordFormat
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.components.SdrIcons
import com.hamidi.pocketsdr.ui.components.StatusChip
import com.hamidi.pocketsdr.ui.theme.Sdr
import java.io.File
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.sin

@Composable
fun PositionScreen(vm: MainViewModel) {
    val rx by vm.receiver.collectAsStateWithLifecycle()
    val track by vm.track.collectAsStateWithLifecycle()
    val s by vm.settings.collectAsStateWithLifecycle()
    val pvt = rx.pvt
    val ctx = LocalContext.current
    val usedChannels = rx.channels.filter { it.used }
    val usedSatellites = usedChannels.map { it.sat }.distinct().size
    val meanCn0 = usedChannels.map { it.cn0 }.takeIf { it.isNotEmpty() }?.average()
    val dispersionM = horizontalDispersion(track.takeLast(30))

    Column(Modifier.fillMaxSize()) {
        ScreenHeader("Position") {
            when {
                pvt?.hasFix == true -> StatusChip(pvt.statLabel, Sdr.Green, Sdr.GreenDim, mono = true)
                rx.state == ReceiverState.RUNNING -> StatusChip("NO FIX", Sdr.Amber, mono = true)
                else -> StatusChip("STOPPED", Sdr.Muted, mono = true)
            }
        }
        val sky: @Composable (Modifier) -> Unit = { m ->
            Panel(m) {
                SkyPlot(rx.channels, Modifier.fillMaxWidth().aspectRatio(1f).padding(8.dp))
                Row(
                    Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(14.dp, Alignment.CenterHorizontally),
                ) {
                    Legend("GPS", 'G'); Legend("Galileo", 'E'); Legend("BeiDou", 'C'); Legend("GLONASS", 'R')
                }
            }
        }
        val info: @Composable () -> Unit = {
            Panel {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
                    Text(pvt?.time?.takeIf { it.isNotEmpty() }?.let { "$it GPST" } ?: "—",
                        style = Sdr.mono13.copy(color = Sdr.Muted))
                    Text(pvt?.let { "${it.nsUsed}/${it.nsat}" } ?: "", style = Sdr.mono13.copy(color = Sdr.Muted))
                }
                val fix = pvt?.hasFix == true
                CoordRow("Lat", if (fix) fmtCoord(pvt!!.latDeg, s.coordFormat, "N", "S") else "—")
                CoordRow("Lon", if (fix) fmtCoord(pvt!!.lonDeg, s.coordFormat, "E", "W") else "—")
                CoordRow("Height", if (fix) "%.3f m".format(pvt!!.heightM) else "—")
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    PositionMetric("Satellites utilisés", if (fix) "$usedSatellites / ${pvt!!.nsat}" else "—",
                        Modifier.weight(1f))
                    PositionMetric("C/N₀ moyen utilisé", if (fix && meanCn0 != null) "%.1f dB-Hz".format(meanCn0) else "—",
                        Modifier.weight(1f))
                }
                PositionMetric(
                    "Dispersion horizontale · 30 dernières positions",
                    if (fix && dispersionM != null) "%.1f m".format(dispersionM) else "En attente de plusieurs époques",
                    Modifier.fillMaxWidth(),
                )
                Text(
                    "La dispersion décrit la stabilité récente (elle augmente aussi si le récepteur bouge) ; " +
                        "ce n’est pas une estimation de précision. C/N₀ décrit la qualité radio, pas l’erreur de position.",
                    fontSize = 11.sp,
                    color = Sdr.Muted,
                )
            }
            OutlinedButton(
                onClick = { shareLatest(ctx, File(vm.outputDir), "nmea") },
                modifier = Modifier.fillMaxWidth().heightIn(min = 52.dp),
                shape = RoundedCornerShape(14.dp),
            ) {
                Icon(SdrIcons.Download, contentDescription = null, tint = Sdr.Text)
                Text("  Share latest NMEA log", color = Sdr.Text, fontSize = 15.sp)
            }

            Text("Logs are saved in ${vm.outputDir}", fontSize = 12.sp, color = Sdr.Muted)
        }
        if (isLandscape()) {
            // sky plot on the left (as tall as the screen), coordinates on the right
            Row(
                Modifier.weight(1f).padding(horizontal = 16.dp, vertical = 4.dp),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                Box(Modifier.fillMaxHeight().aspectRatio(0.85f, matchHeightConstraintsFirst = true)) {
                    sky(Modifier.fillMaxSize())
                }
                Column(
                    Modifier.weight(1f).fillMaxHeight().verticalScroll(rememberScrollState()),
                    verticalArrangement = Arrangement.spacedBy(12.dp),
                ) { info() }
            }
        } else {
            Column(
                Modifier.weight(1f).verticalScroll(rememberScrollState())
                    .padding(horizontal = 16.dp, vertical = 4.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp),
            ) {
                sky(Modifier)
                info()
            }
        }
    }
}

private fun horizontalDispersion(points: List<TrackPoint>): Double? {
    if (points.size < 2) return null
    val originLat = points.first().latDeg
    val originLon = points.first().lonDeg
    val metersPerDegreeLat = 111_132.0
    val metersPerDegreeLon = 111_320.0 * kotlin.math.cos(Math.toRadians(originLat))
    val offsets = points.map { point ->
        val deltaLon = ((point.lonDeg - originLon + 540.0) % 360.0) - 180.0
        Pair(
            (point.latDeg - originLat) * metersPerDegreeLat,
            deltaLon * metersPerDegreeLon,
        )
    }
    val meanNorth = offsets.map { it.first }.average()
    val meanEast = offsets.map { it.second }.average()
    val variance = offsets.map { (northOffset, eastOffset) ->
        val north = northOffset - meanNorth
        val east = eastOffset - meanEast
        north * north + east * east
    }.average()
    return kotlin.math.sqrt(variance)
}

@Composable
private fun SkyPlot(channels: List<ChannelStatus>, modifier: Modifier) {
    val measurer = rememberTextMeasurer()
    // one dot per satellite; keep the best C/N0 entry
    val sats = channels.filter { it.elDeg >= 0 }
        .groupBy { it.sat }.values.map { list -> list.maxBy { it.cn0 } }
    Canvas(modifier) {
        val c = Offset(size.width / 2, size.height / 2)
        val r = minOf(size.width, size.height) / 2 - 14.dp.toPx()
        listOf(1f, 2f / 3f, 1f / 3f).forEach {
            drawCircle(if (it == 1f) Sdr.Border else Sdr.Line, r * it, c, style = Stroke(1.dp.toPx()))
        }
        drawLine(Sdr.Line, Offset(c.x, c.y - r), Offset(c.x, c.y + r), 1.dp.toPx())
        drawLine(Sdr.Line, Offset(c.x - r, c.y), Offset(c.x + r, c.y), 1.dp.toPx())
        val nLabel = measurer.measure("N", TextStyle(fontSize = 10.sp, color = Sdr.Muted))
        drawText(nLabel, topLeft = Offset(c.x - nLabel.size.width / 2, c.y - r - nLabel.size.height - 2))

        val dot = 13.dp.toPx()
        sats.forEach { ch ->
            val rr = r * (90.0 - ch.elDeg) / 90.0
            val a = Math.toRadians(ch.azDeg)
            val p = Offset((c.x + rr * sin(a)).toFloat(), (c.y - rr * cos(a)).toFloat())
            val col = Sdr.systemColor(ch.system)
            if (ch.used) drawCircle(col, dot, p)
            else drawCircle(Sdr.Faint, dot, p, style = Stroke(1.5.dp.toPx()))
            val t = measurer.measure(
                ch.sat.drop(1),
                TextStyle(fontSize = 10.sp, fontWeight = FontWeight.Medium, fontFamily = Sdr.Mono,
                    color = if (ch.used) Sdr.Ground else Sdr.Muted),
            )
            drawText(t, topLeft = Offset(p.x - t.size.width / 2, p.y - t.size.height / 2))
        }
    }
}

@Composable
private fun Legend(label: String, sys: Char) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(10.dp).clip(CircleShape).background(Sdr.systemColor(sys)))
        Text(" $label", fontSize = 12.sp, color = Sdr.Muted)
    }
}

@Composable
private fun CoordRow(label: String, value: String) {
    Row(verticalAlignment = Alignment.Bottom) {
        Text(label, Modifier.widthIn(min = 64.dp).width(64.dp), fontSize = 13.sp, color = Sdr.Muted)
        Text(value, fontSize = 22.sp, fontFamily = Sdr.Mono, color = Sdr.Text)
    }
}

@Composable
private fun PositionMetric(label: String, value: String, modifier: Modifier = Modifier) {
    Column(modifier) {
        Text(label, fontSize = 12.sp, color = Sdr.Muted)
        Text(value, fontSize = 16.sp, fontFamily = Sdr.Mono, color = Sdr.Text)
    }
}

private fun fmtCoord(deg: Double, f: CoordFormat, pos: String, neg: String): String =
    when (f) {
        CoordFormat.DECIMAL -> "%.8f°".format(deg)
        CoordFormat.DMS -> {
            val a = abs(deg)
            val d = a.toInt()
            val m = ((a - d) * 60).toInt()
            val sec = (a - d - m / 60.0) * 3600
            "%d°%02d'%07.4f\"%s".format(d, m, sec, if (deg >= 0) pos else neg)
        }
    }

private fun shareLatest(ctx: android.content.Context, dir: File, ext: String) {
    val f = dir.listFiles { x -> x.extension == ext }?.maxByOrNull { it.lastModified() } ?: return
    val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", f)
    val send = Intent(Intent.ACTION_SEND).apply {
        type = "text/plain"
        putExtra(Intent.EXTRA_STREAM, uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    ctx.startActivity(Intent.createChooser(send, f.name))
}
