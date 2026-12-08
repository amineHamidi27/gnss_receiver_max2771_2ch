// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.ui.screens

import android.content.Context
import android.content.Intent
import android.graphics.Color as AColor
import android.graphics.Paint
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import com.hamidi.pocketsdr.ui.components.isLandscape
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.viewinterop.AndroidView
import androidx.core.content.FileProvider
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.ReceiverEngine
import com.hamidi.pocketsdr.core.TrackPoint
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.RunPanel
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.components.StatusChip
import com.hamidi.pocketsdr.ui.theme.Sdr
import org.osmdroid.config.Configuration
import org.osmdroid.tileprovider.tilesource.TileSourceFactory
import org.osmdroid.util.GeoPoint
import org.osmdroid.views.MapView
import org.osmdroid.views.overlay.Marker
import org.osmdroid.views.overlay.Polyline
import org.osmdroid.views.overlay.Polygon
import java.io.File
import kotlin.math.atan2
import kotlin.math.cos
import kotlin.math.abs
import kotlin.math.sin
import kotlin.math.sqrt

/** OpenStreetMap view of the receiver trajectory (osmdroid, tiles cached for offline reuse). */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun MapScreen(vm: MainViewModel) {
    val ctx = LocalContext.current
    val allPoints by vm.track.collectAsStateWithLifecycle()
    val rx by vm.receiver.collectAsStateWithLifecycle()
    val settings by vm.settings.collectAsStateWithLifecycle()
    val minSats = settings.mapMinSats
    val track = allPoints.filter { it.nsUsed >= minSats }
    val stats = trackStats(track)
    val run by vm.run.collectAsStateWithLifecycle()
    var follow by remember { mutableStateOf(true) }
    val centred = remember { FollowMemory() }
    val map = remember { createMapView(ctx) }
    // run of the sports-watch mode, drawn over the other layers
    val runLine = remember {
        Polyline(map).apply {
            outlinePaint.color = AColor.rgb(0x1E, 0xB4, 0x5A)
            outlinePaint.strokeWidth = 10f
            outlinePaint.strokeCap = Paint.Cap.ROUND
            outlinePaint.strokeJoin = Paint.Join.ROUND
            outlinePaint.isAntiAlias = true
            infoWindow = null
        }
    }
    val line = remember {
        Polyline(map).apply {
            outlinePaint.color = AColor.rgb(0xF2, 0xA3, 0x3A)
            outlinePaint.strokeWidth = 7f
            outlinePaint.strokeCap = Paint.Cap.ROUND
            outlinePaint.isAntiAlias = true
        }
    }
    // raw positions (noisy), drawn thin and faint under the filtered track
    val rawLine = remember {
        Polyline(map).apply {
            outlinePaint.color = AColor.argb(0x70, 0x80, 0x80, 0x80)
            outlinePaint.strokeWidth = 2f
            outlinePaint.isAntiAlias = true
        }
    }
    val accuracy = remember {
        Polygon(map).apply {
            fillPaint.color = AColor.argb(0x30, 0x1F, 0x63, 0xD6)
            outlinePaint.color = AColor.argb(0x90, 0x1F, 0x63, 0xD6)
            outlinePaint.strokeWidth = 2f
            infoWindow = null
        }
    }
    val marker = remember {
        Marker(map).apply {
            setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_BOTTOM)
            title = "Last position"
        }
    }
    val meanMarker = remember {
        Marker(map).apply {
            setAnchor(Marker.ANCHOR_CENTER, Marker.ANCHOR_CENTER)
            icon = meanIcon(ctx)
            title = "Mean position"
        }
    }

    // osmdroid needs the activity lifecycle (tile threads, location of cache)
    val owner = LocalLifecycleOwner.current
    DisposableEffect(owner) {
        val obs = LifecycleEventObserver { _, e ->
            when (e) {
                Lifecycle.Event.ON_RESUME -> map.onResume()
                Lifecycle.Event.ON_PAUSE -> map.onPause()
                else -> {}
            }
        }
        owner.lifecycle.addObserver(obs)
        map.onResume()
        onDispose { owner.lifecycle.removeObserver(obs); map.onPause() }
    }

    Column(Modifier.fillMaxSize()) {
        ScreenHeader("Map") {
            StatusChip(
                if (track.isEmpty()) "NO TRACK" else "${track.size}/${allPoints.size} PTS",
                if (track.isEmpty()) Sdr.Muted else Sdr.Green,
            )
        }
        val mapArea: @Composable (Modifier) -> Unit = { m -> Box(m.clipToBounds()) {
            AndroidView(
                factory = { map },
                modifier = Modifier.fillMaxSize(),
                update = { mv -> refresh(mv, line, rawLine, accuracy, marker, meanMarker, track, stats, follow, centred, runLine, run.path) },
            )
            if (track.isEmpty()) {
                Text(
                    if (allPoints.isNotEmpty()) "No position with ≥ $minSats satellites yet"
                    else if (rx.pvt?.hasFix == true) "Waiting for the first point…"
                    else "No position yet — start the receiver (Device tab)",
                    color = Sdr.Text, fontSize = 13.sp,
                    modifier = Modifier.align(Alignment.TopCenter).padding(12.dp),
                )
            }
        } }
        val infoPanel: @Composable (Modifier) -> Unit = { m -> Panel(m, contentPadding = 12) {
            Column {
                val last = track.lastOrNull()
                Text(
                    if (last == null) "—"
                    else "Last  %.7f°, %.7f°  h %.1f m  %d sats".format(last.latDeg, last.lonDeg, last.heightM, last.nsUsed),
                    color = Sdr.Text, fontSize = 13.sp,
                )
                if (stats != null) {
                    Text(
                        "Mean  %.7f°, %.7f°  h %.1f m".format(stats.latMean, stats.lonMean, stats.hMean),
                        color = Sdr.Blue, fontSize = 13.sp,
                    )
                    Text(
                        "Spread  N %.1f m · E %.1f m · 2D %.1f m · U %.1f m (rms)"
                            .format(stats.sdNorth, stats.sdEast, stats.sd2d, stats.sdUp),
                        color = Sdr.Muted, fontSize = 12.sp,
                    )
                    Text("Source: " + ReceiverEngine.trackSource.collectAsState().value.ifEmpty { "-" },
                         color = Sdr.Muted, fontSize = 12.sp)
                    Text(
                        "Moved %.1f m  (steps < %.0f m ignored as noise)".format(stats.moved, stats.threshold),
                        color = Sdr.Muted, fontSize = 12.sp,
                    )
                }
                FlowRow(
                    Modifier.fillMaxWidth().padding(top = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    OutlinedButton(onClick = { follow = !follow; centred.last = null; refresh(map, line, rawLine, accuracy, marker, meanMarker, track, stats, follow, centred, runLine, run.path) }) {
                        Text(if (follow) "Follow" else "Free")
                    }
                    OutlinedButton(onClick = {
                        val next = if (minSats >= 12) 4 else minSats + 1   // 3 systems: 10-12 sats are common
                        vm.updateSettings { it.copy(mapMinSats = next) }
                    }) { Text("≥$minSats sats") }
                    OutlinedButton(onClick = { vm.clearTrack() }) { Text("Clear") }
                    OutlinedButton(onClick = { vm.exportTrack()?.let { shareGpx(ctx, it) } }) { Text("GPX") }
                }
            }
        } }
        if (isLandscape()) {
            Row(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 12.dp)) {
                mapArea(Modifier.weight(1f).fillMaxHeight())
                Column(Modifier.width(340.dp).fillMaxHeight().verticalScroll(rememberScrollState())) {
                    RunPanel(vm, Modifier.padding(start = 12.dp, bottom = 12.dp))
                    infoPanel(Modifier.padding(start = 12.dp, bottom = 12.dp))
                }
            }
        } else {
            mapArea(Modifier.weight(1f).fillMaxWidth().padding(horizontal = 12.dp))
            Column(Modifier.heightIn(max = 380.dp).verticalScroll(rememberScrollState())) {
                RunPanel(vm, Modifier.padding(start = 12.dp, end = 12.dp, top = 12.dp))
                infoPanel(Modifier.padding(12.dp))
            }
        }
    }
}

private fun createMapView(ctx: Context): MapView {
    val conf = Configuration.getInstance()
    conf.userAgentValue = ctx.packageName                        // required by the OSM tile policy
    conf.osmdroidBasePath = File(ctx.filesDir, "osmdroid")       // no storage permission needed
    conf.osmdroidTileCache = File(ctx.cacheDir, "osmdroid/tiles")
    return MapView(ctx).apply {
        setTileSource(TileSourceFactory.MAPNIK)
        setMultiTouchControls(true)
        isTilesScaledToDpi = true
        controller.setZoom(3.0)
        controller.setCenter(GeoPoint(47.25, 6.0))
    }
}

private fun refresh(
    mv: MapView, line: Polyline, rawLine: Polyline, accuracy: Polygon, marker: Marker, meanMarker: Marker,
    track: List<TrackPoint>, stats: TrackStats?, follow: Boolean, centred: FollowMemory,
    runLine: Polyline, runPath: List<Pair<Double, Double>>,
) {
    rawLine.setPoints(track.map { GeoPoint(it.latDeg, it.lonDeg) })
    if (!mv.overlays.contains(rawLine)) mv.overlays.add(0, rawLine)
    if (stats != null) {
        // filtered track: anchor points (moves larger than the noise) + current smoothed position
        val pts = stats.anchors.map { GeoPoint(it.first, it.second) } + GeoPoint(stats.smLat, stats.smLon)
        line.setPoints(pts)
        if (!mv.overlays.contains(line)) mv.overlays.add(line)
        val here = GeoPoint(stats.smLat, stats.smLon)
        accuracy.points = Polygon.pointsAsCircle(here, maxOf(stats.sd2d, 1.0))
        if (!mv.overlays.contains(accuracy)) mv.overlays.add(accuracy)
        marker.position = here
        marker.snippet = "smoothed over ${SMOOTH} fixes · ±%.1f m".format(stats.sd2d)
        if (!mv.overlays.contains(marker)) mv.overlays.add(marker)
        if (follow) {
            if (mv.zoomLevelDouble < 15.0) mv.controller.setZoom(18.0)
            // recentre only when the filtered position has really moved (new anchor),
            // not at every refresh: the user can pan / zoom freely in between
            val a = stats.anchors.last()
            if (centred.last != a) {
                if (centred.last == null) mv.controller.setCenter(GeoPoint(a.first, a.second))
                else mv.controller.animateTo(GeoPoint(a.first, a.second))
                centred.last = a
            }
        }
    } else {
        mv.overlays.remove(line); mv.overlays.remove(marker); mv.overlays.remove(accuracy)
    }
    if (runPath.size >= 2) {
        runLine.setPoints(runPath.map { GeoPoint(it.first, it.second) })
        mv.overlays.remove(runLine); mv.overlays.add(runLine)        // keep it on top
    } else {
        mv.overlays.remove(runLine)
    }
    if (stats != null && track.size >= 2) {
        meanMarker.position = GeoPoint(stats.latMean, stats.lonMean)
        meanMarker.snippet = "spread %.1f m rms".format(stats.sd2d)
        if (!mv.overlays.contains(meanMarker)) mv.overlays.add(meanMarker)
    } else {
        mv.overlays.remove(meanMarker)
    }
    mv.invalidate()
}

/** Last anchor the map was centred on (Follow mode). */
private class FollowMemory { var last: Pair<Double, Double>? = null }

/** Blue dot for the mean position. */
private fun meanIcon(ctx: Context): android.graphics.drawable.Drawable {
    val d = ctx.resources.displayMetrics.density
    val px = (18 * d).toInt()
    val bmp = android.graphics.Bitmap.createBitmap(px, px, android.graphics.Bitmap.Config.ARGB_8888)
    val c = android.graphics.Canvas(bmp)
    val p = Paint(Paint.ANTI_ALIAS_FLAG)
    p.color = AColor.WHITE; c.drawCircle(px / 2f, px / 2f, px / 2f, p)
    p.color = AColor.rgb(0x1F, 0x63, 0xD6); c.drawCircle(px / 2f, px / 2f, px / 2f - 3 * d, p)
    return android.graphics.drawable.BitmapDrawable(ctx.resources, bmp)
}

/** Track statistics in a local north / east / up frame around the mean position. */
private data class TrackStats(
    val latMean: Double, val lonMean: Double, val hMean: Double,
    val sdNorth: Double, val sdEast: Double, val sd2d: Double, val sdUp: Double,
    val moved: Double, val threshold: Double,
    /** Filtered track: smoothed positions kept only after a move larger than [threshold]. */
    val anchors: List<Pair<Double, Double>>,
    val smLat: Double, val smLon: Double,
)

private fun trackStats(t: List<TrackPoint>): TrackStats? {
    if (t.isEmpty()) return null
    val lat0 = t.sumOf { it.latDeg } / t.size
    val lon0 = t.sumOf { it.lonDeg } / t.size
    val h0 = t.sumOf { it.heightM } / t.size
    val k = Math.toRadians(1.0) * R_EARTH
    val c = cos(Math.toRadians(lat0))
    val n = t.map { (it.latDeg - lat0) * k }
    val e = t.map { (it.lonDeg - lon0) * k * c }
    fun rms(v: List<Double>) = sqrt(v.sumOf { it * it } / v.size)
    val sdN = rms(n); val sdE = rms(e)
    val sdU = rms(t.map { it.heightM - h0 })
    // Noise-aware distance: positions are smoothed (moving average of SMOOTH points), the
    // epoch noise is estimated from the median step between raw points (insensitive to a slow
    // motion), and a displacement counts only once the smoothed position has left a circle of
    // radius max(5 m, 4 x smoothed noise) around the last anchor point.
    val sm = t.indices.map { i ->
        val w = t.subList(maxOf(0, i - SMOOTH + 1), i + 1)
        Pair(w.sumOf { it.latDeg } / w.size, w.sumOf { it.lonDeg } / w.size)
    }
    val steps = t.zipWithNext { a, b ->
        val dn = (b.latDeg - a.latDeg) * k; val de = (b.lonDeg - a.lonDeg) * k * c
        sqrt(dn * dn + de * de)
    }.sorted()
    val sigma = if (steps.isEmpty()) 0.0 else steps[steps.size / 2] / 1.18
    val thr = maxOf(5.0, 4 * sigma / sqrt(SMOOTH.toDouble()))
    var moved = 0.0
    var anchor = sm.first()
    val anchors = arrayListOf(anchor)
    for (p in sm.drop(1)) {
        val dn = (p.first - anchor.first) * k; val de = (p.second - anchor.second) * k * c
        val d = sqrt(dn * dn + de * de)
        if (d > thr) { moved += d; anchor = p; anchors += p }
    }
    return TrackStats(lat0, lon0, h0, sdN, sdE, sqrt(sdN * sdN + sdE * sdE), sdU, moved, thr,
                      anchors, sm.last().first, sm.last().second)
}

private const val R_EARTH = 6378137.0
private const val SMOOTH = 10

private fun haversine(a: TrackPoint, b: TrackPoint): Double {
    val p1 = Math.toRadians(a.latDeg); val p2 = Math.toRadians(b.latDeg)
    val dp = p2 - p1; val dl = Math.toRadians(b.lonDeg - a.lonDeg)
    val h = sin(dp / 2) * sin(dp / 2) + cos(p1) * cos(p2) * sin(dl / 2) * sin(dl / 2)
    return 2 * R_EARTH * atan2(sqrt(h), sqrt(1 - h))
}

private fun shareGpx(ctx: Context, f: File) {
    val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.files", f)
    val send = Intent(Intent.ACTION_SEND).apply {
        type = "application/gpx+xml"
        putExtra(Intent.EXTRA_STREAM, uri)
        addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    }
    ctx.startActivity(Intent.createChooser(send, f.name))
}
