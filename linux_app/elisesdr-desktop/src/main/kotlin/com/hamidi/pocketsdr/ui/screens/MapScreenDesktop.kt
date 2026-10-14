// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux version of ui/screens/MapScreen.kt (osmdroid is Android-only): OpenStreetMap tiles drawn
// with Compose, same layers (raw track, filtered track, accuracy circle, last and mean positions),
// same info panel and buttons. Tiles are cached in ~/.cache/elisesdr/tiles.

package com.hamidi.pocketsdr.ui.screens

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableDoubleStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.toComposeImageBitmap
import androidx.compose.ui.input.pointer.PointerEventType
import androidx.compose.ui.input.pointer.onPointerEvent
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.font.FontWeight
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.ReceiverEngine
import com.hamidi.pocketsdr.core.TrackPoint
import com.hamidi.pocketsdr.desktop.DesktopPaths
import com.hamidi.pocketsdr.ui.MainViewModel
import com.hamidi.pocketsdr.ui.components.Panel
import com.hamidi.pocketsdr.ui.components.RunPanel
import com.hamidi.pocketsdr.ui.components.ScreenHeader
import com.hamidi.pocketsdr.ui.components.StatusChip
import com.hamidi.pocketsdr.ui.components.isLandscape
import com.hamidi.pocketsdr.ui.theme.Sdr
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Semaphore
import kotlinx.coroutines.sync.withPermit
import kotlinx.coroutines.withContext
import org.jetbrains.skia.Image
import java.io.File
import java.net.HttpURLConnection
import java.net.URI
import kotlin.math.PI
import kotlin.math.atan
import kotlin.math.cos
import kotlin.math.floor
import kotlin.math.ln
import kotlin.math.pow
import kotlin.math.sqrt
import kotlin.math.tan

private const val TILE = 256
private const val MIN_ZOOM = 2
private const val MAX_ZOOM = 19

/** OpenStreetMap view of the receiver trajectory (tiles cached for offline reuse). */
@OptIn(ExperimentalLayoutApi::class, ExperimentalComposeUiApi::class)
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
    var zoom by remember { mutableIntStateOf(3) }
    var cLat by remember { mutableDoubleStateOf(47.25) }
    var cLon by remember { mutableDoubleStateOf(6.0) }
    var centred by remember { mutableStateOf<Pair<Double, Double>?>(null) }
    val tiles = remember { TileCache() }
    val scope = rememberCoroutineScope()

    // Follow: recentre only when the filtered position has really moved (new anchor)
    LaunchedEffect(stats?.anchors?.lastOrNull(), follow) {
        val a = stats?.anchors?.lastOrNull() ?: return@LaunchedEffect
        if (follow && centred != a) {
            if (zoom < 15) zoom = 18
            cLat = a.first; cLon = a.second; centred = a
        }
    }

    Column(Modifier.fillMaxSize()) {
        ScreenHeader("Map") {
            StatusChip(
                if (track.isEmpty()) "NO TRACK" else "${track.size}/${allPoints.size} PTS",
                if (track.isEmpty()) Sdr.Muted else Sdr.Green,
            )
        }
        val mapArea: @Composable (Modifier) -> Unit = { m -> Box(m.clipToBounds()) {
            Canvas(
                Modifier.fillMaxSize()
                    .pointerInput(Unit) {
                        detectDragGestures { _, d ->
                            val (wx, wy) = project(cLat, cLon, zoom)
                            val (la, lo) = unproject(wx - d.x, wy - d.y, zoom)
                            cLat = la.coerceIn(-85.0, 85.0); cLon = lo
                        }
                    }
                    .onPointerEvent(PointerEventType.Scroll) { e ->
                        val dy = e.changes.firstOrNull()?.scrollDelta?.y ?: 0f
                        zoom = (zoom + if (dy < 0) 1 else if (dy > 0) -1 else 0).coerceIn(MIN_ZOOM, MAX_ZOOM)
                    },
            ) {
                val (cx, cy) = project(cLat, cLon, zoom)
                val ox = cx - this.size.width / 2.0
                val oy = cy - this.size.height / 2.0
                fun toScreen(lat: Double, lon: Double): Offset {
                    val (x, y) = project(lat, lon, zoom); return Offset((x - ox).toFloat(), (y - oy).toFloat())
                }
                // ---- tiles ----
                val n = 1 shl zoom
                val tx0 = floor(ox / TILE).toInt(); val ty0 = floor(oy / TILE).toInt()
                val tx1 = floor((ox + this.size.width) / TILE).toInt(); val ty1 = floor((oy + this.size.height) / TILE).toInt()
                for (ty in ty0..ty1) for (tx in tx0..tx1) {
                    if (ty < 0 || ty >= n) continue
                    val x = Math.floorMod(tx, n)
                    val img = tiles.get(zoom, x, ty)
                    val dst = IntOffset((tx * TILE - ox).toInt(), (ty * TILE - oy).toInt())
                    if (img != null) drawImage(img, dstOffset = dst, dstSize = IntSize(TILE, TILE))
                    else {
                        drawRect(Color(0xFFE8EAED), Offset(dst.x.toFloat(), dst.y.toFloat()),
                                 androidx.compose.ui.geometry.Size(TILE.toFloat(), TILE.toFloat()))
                        tiles.request(zoom, x, ty, scope)
                    }
                }
                // ---- raw positions (noisy), thin and faint under the filtered track ----
                if (track.size >= 2) {
                    val p = Path()
                    track.forEachIndexed { i, t -> toScreen(t.latDeg, t.lonDeg).let { if (i == 0) p.moveTo(it.x, it.y) else p.lineTo(it.x, it.y) } }
                    drawPath(p, Color(0x70808080), style = Stroke(width = 2f))
                }
                if (stats != null) {
                    // filtered track: anchor points + current smoothed position
                    val pts = stats.anchors + (stats.smLat to stats.smLon)
                    if (pts.size >= 2) {
                        val p = Path()
                        pts.forEachIndexed { i, (la, lo) -> toScreen(la, lo).let { if (i == 0) p.moveTo(it.x, it.y) else p.lineTo(it.x, it.y) } }
                        drawPath(p, Color(0xFFF2A33A), style = Stroke(width = 7f, cap = StrokeCap.Round, join = StrokeJoin.Round))
                    }
                    // accuracy circle (2D spread, at least 1 m)
                    val here = toScreen(stats.smLat, stats.smLon)
                    val mpp = 156543.03392 * cos(Math.toRadians(stats.smLat)) / 2.0.pow(zoom)
                    val r = (maxOf(stats.sd2d, 1.0) / mpp).toFloat()
                    drawCircle(Color(0x301F63D6), r, here)
                    drawCircle(Color(0x901F63D6), r, here, style = Stroke(2f))
                    // last (smoothed) position: pin
                    drawCircle(Color.White, 10f, here)
                    drawCircle(Color(0xFFD64545), 7f, here)
                    // mean position: blue dot
                    if (track.size >= 2) {
                        val mean = toScreen(stats.latMean, stats.lonMean)
                        drawCircle(Color.White, 9f, mean)
                        drawCircle(Color(0xFF1F63D6), 6f, mean)
                    }
                }
                // ---- run of the sports-watch mode, on top ----
                if (run.path.size >= 2) {
                    val p = Path()
                    run.path.forEachIndexed { i, (la, lo) -> toScreen(la, lo).let { if (i == 0) p.moveTo(it.x, it.y) else p.lineTo(it.x, it.y) } }
                    drawPath(p, Color(0xFF1EB45A), style = Stroke(width = 10f, cap = StrokeCap.Round, join = StrokeJoin.Round))
                }
            }
            Column(Modifier.align(Alignment.TopEnd).padding(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                OutlinedButton(onClick = { zoom = (zoom + 1).coerceAtMost(MAX_ZOOM) }) { Text("+", fontWeight = FontWeight.Bold) }
                OutlinedButton(onClick = { zoom = (zoom - 1).coerceAtLeast(MIN_ZOOM) }) { Text("−", fontWeight = FontWeight.Bold) }
            }
            Text("© OpenStreetMap contributors", color = Sdr.TextSoft, fontSize = 10.sp,
                 modifier = Modifier.align(Alignment.BottomEnd).padding(6.dp))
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
                    Text("Mean  %.7f°, %.7f°  h %.1f m".format(stats.latMean, stats.lonMean, stats.hMean),
                         color = Sdr.Blue, fontSize = 13.sp)
                    Text("Spread  N %.1f m · E %.1f m · 2D %.1f m · U %.1f m (rms)"
                            .format(stats.sdNorth, stats.sdEast, stats.sd2d, stats.sdUp),
                         color = Sdr.Muted, fontSize = 12.sp)
                    Text("Source: " + ReceiverEngine.trackSource.collectAsState().value.ifEmpty { "-" },
                         color = Sdr.Muted, fontSize = 12.sp)
                    Text("Moved %.1f m  (steps < %.0f m ignored as noise)".format(stats.moved, stats.threshold),
                         color = Sdr.Muted, fontSize = 12.sp)
                }
                FlowRow(
                    Modifier.fillMaxWidth().padding(top = 8.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(4.dp),
                ) {
                    OutlinedButton(onClick = { follow = !follow; centred = null }) { Text(if (follow) "Follow" else "Free") }
                    OutlinedButton(onClick = {
                        val next = if (minSats >= 8) 4 else minSats + 1
                        vm.updateSettings { it.copy(mapMinSats = next) }
                    }) { Text("≥$minSats sats") }
                    OutlinedButton(onClick = { vm.clearTrack() }) { Text("Clear") }
                    OutlinedButton(onClick = {
                        vm.exportTrack()?.let { f ->
                            ctx.startActivity(android.content.Intent(android.content.Intent.ACTION_SEND)
                                .putExtra(android.content.Intent.EXTRA_STREAM, android.net.Uri(f)))
                        }
                    }) { Text("GPX") }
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

// ---- Web Mercator ----------------------------------------------------------------------

/** World pixel coordinates of (lat, lon) at [zoom] (256-pixel tiles). */
private fun project(lat: Double, lon: Double, zoom: Int): Pair<Double, Double> {
    val s = TILE * 2.0.pow(zoom)
    val x = (lon + 180.0) / 360.0 * s
    val r = Math.toRadians(lat.coerceIn(-85.05112878, 85.05112878))
    val y = (1.0 - ln(tan(r) + 1.0 / cos(r)) / PI) / 2.0 * s
    return x to y
}

private fun unproject(x: Double, y: Double, zoom: Int): Pair<Double, Double> {
    val s = TILE * 2.0.pow(zoom)
    val lon = x / s * 360.0 - 180.0
    val lat = Math.toDegrees(atan(kotlin.math.sinh(PI * (1 - 2 * y / s))))
    return lat to lon
}

// ---- OpenStreetMap tiles: memory + disk cache, polite download (2 at a time) -------------

private class TileCache {
    private val mem = mutableStateMapOf<String, ImageBitmap>()
    private val pending = HashSet<String>()
    private val net = Semaphore(2)
    private val dir = File(DesktopPaths.cacheDir, "tiles")

    fun get(z: Int, x: Int, y: Int): ImageBitmap? = mem["$z/$x/$y"]

    fun request(z: Int, x: Int, y: Int, scope: kotlinx.coroutines.CoroutineScope) {
        val key = "$z/$x/$y"
        synchronized(pending) { if (!pending.add(key)) return }
        scope.launch {
            val img = withContext(Dispatchers.IO) { load(z, x, y) }
            if (img != null) {
                if (mem.size > 600) mem.keys.take(200).forEach { mem.remove(it) }
                mem[key] = img
                synchronized(pending) { pending.remove(key) }
            }
        }
    }

    private suspend fun load(z: Int, x: Int, y: Int): ImageBitmap? {
        val f = File(dir, "$z/$x/$y.png")
        val bytes = if (f.isFile && System.currentTimeMillis() - f.lastModified() < 30L * 86_400_000) f.readBytes()
        else net.withPermit {
            runCatching {
                val c = URI("https://tile.openstreetmap.org/$z/$x/$y.png").toURL().openConnection() as HttpURLConnection
                // required by the OpenStreetMap tile usage policy
                c.setRequestProperty("User-Agent", "EliseSDR-Desktop/0.1 (+https://github.com/amineHamidi27/gnss_receiver_max2771_2ch)")
                c.connectTimeout = 10_000; c.readTimeout = 15_000
                c.inputStream.use { it.readBytes() }.also { b -> f.parentFile.mkdirs(); f.writeBytes(b) }
            }.getOrNull() ?: f.takeIf { it.isFile }?.readBytes()
        } ?: return null
        return runCatching { Image.makeFromEncoded(bytes).toComposeImageBitmap() }.getOrNull()
    }
}

// ---- track statistics (same as the Android MapScreen) ---------------------------------------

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
