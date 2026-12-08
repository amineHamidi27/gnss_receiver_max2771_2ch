// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
//
// Linux version of ui/screens/MapScreen.kt (osmdroid is Android-only): OpenStreetMap tiles drawn
// with Compose, same layers (raw track, filtered track, accuracy circle, last and mean positions),
// same info panel and buttons. Tiles are cached in ~/.cache/elisesdr/tiles.
// Desktop additions for RTK: IGN orthophoto background, points coloured by solution quality,
// zoom past the last tile level (tiles enlarged, scale bar down to the centimetre), RTK base and
// baseline, and a reference point (right click or "Ref = mean") with the E/N/U offset to it.
// Iridium layer (button "Iridium", off by default): QDG score maps of the Iridium screen laid on the
// background (fine map +-15 km around the solution, optionally the coarse search +-1200 km), with the QDG
// and two-step fixes. Their centres are kept in memory only.

package com.hamidi.pocketsdr.ui.screens

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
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
import androidx.compose.runtime.mutableFloatStateOf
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
import androidx.compose.ui.input.pointer.isSecondaryPressed
import androidx.compose.ui.input.pointer.onPointerEvent
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.compose.ui.text.font.FontWeight
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.hamidi.pocketsdr.core.IridiumQdg
import com.hamidi.pocketsdr.core.QdgMap
import com.hamidi.pocketsdr.core.ReceiverEngine
import com.hamidi.pocketsdr.core.RtkEngine
import com.hamidi.pocketsdr.core.RtkQuality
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
import kotlin.math.hypot
import kotlin.math.ln
import kotlin.math.log10
import kotlin.math.pow
import kotlin.math.sqrt
import kotlin.math.tan

private const val TILE = 256
private const val MIN_ZOOM = 2
/** Zoom 24 is about 6 mm per pixel at 47°N; past [MAX_TILE_ZOOM] the last tiles are enlarged. */
private const val MAX_ZOOM = 24
private const val MAX_TILE_ZOOM = 19

/** Map background. IGN = Géoplateforme orthophotos (France only, free, no key). */
private enum class MapLayer(val label: String, val credit: String) {
    OSM("OSM", "© OpenStreetMap contributors"),
    IGN("IGN photo", "© IGN – Géoplateforme"),
}

/** Reference point for the offset readout; [h] is null when set by a click (no height). */
private data class RefPoint(val lat: Double, val lon: Double, val h: Double?)

private val Q_FIX = Color(0xFF1EB45A)
private val Q_FLOAT = Color(0xFFF2A33A)
private val Q_SINGLE = Color(0xFFD64545)
private fun qColor(q: Int) = when (q) { RtkQuality.FIX -> Q_FIX; RtkQuality.FLOAT -> Q_FLOAT; else -> Q_SINGLE }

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
    var layer by remember { mutableStateOf(MapLayer.OSM) }
    var ref by remember { mutableStateOf<RefPoint?>(null) }
    val rtk by RtkEngine.state.collectAsStateWithLifecycle()
    val base = rtk.status.takeIf { rtk.running && it.baseKnown && it.baseLat != 0.0 }
    val fixPts = track.filter { it.quality == RtkQuality.FIX }
    val tiles = remember { TileCache() }
    val scope = rememberCoroutineScope()
    val qdg by IridiumQdg.state.collectAsStateWithLifecycle()
    var iriLayer by remember { mutableStateOf(false) }
    var iriCoarse by remember { mutableStateOf(false) }
    var iriAlpha by remember { mutableFloatStateOf(0.55f) }
    val fineMap = qdg.mapFine?.takeIf { it.latC.isFinite() }
    val coarseMap = qdg.mapCoarse?.takeIf { it.latC.isFinite() }
    // one image per map (pixel = grid point, north up), smoothed when drawn: no seams between cells
    val fineImg = remember(fineMap, iriAlpha) { fineMap?.let { qdgImage(it, iriAlpha) } }
    val coarseImg = remember(coarseMap, iriAlpha) { coarseMap?.let { qdgImage(it, iriAlpha) } }
    // scale bar: 1, 2 or 5 x 10^k metres, about 120 px long
    val scaleLen = (120 * 156543.03392 * cos(Math.toRadians(cLat)) / 2.0.pow(zoom)).let { target ->
        val p10 = 10.0.pow(floor(log10(target)))
        listOf(5.0, 2.0, 1.0).map { it * p10 }.first { it <= target }
    }
    val scaleLabel = if (scaleLen >= 1.0) "%.0f m".format(scaleLen)
                     else if (scaleLen >= 0.01) "%.0f cm".format(scaleLen * 100) else "%.0f mm".format(scaleLen * 1000)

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
                    }
                    // right click: reference point at the clicked place (no height)
                    .onPointerEvent(PointerEventType.Press) { e ->
                        if (!e.buttons.isSecondaryPressed) return@onPointerEvent
                        val pos = e.changes.firstOrNull()?.position ?: return@onPointerEvent
                        val (wx, wy) = project(cLat, cLon, zoom)
                        val (la, lo) = unproject(wx - size.width / 2.0 + pos.x, wy - size.height / 2.0 + pos.y, zoom)
                        ref = RefPoint(la, lo, null)
                    },
            ) {
                val (cx, cy) = project(cLat, cLon, zoom)
                val ox = cx - this.size.width / 2.0
                val oy = cy - this.size.height / 2.0
                fun toScreen(lat: Double, lon: Double): Offset {
                    val (x, y) = project(lat, lon, zoom); return Offset((x - ox).toFloat(), (y - oy).toFloat())
                }
                val mpp = 156543.03392 * cos(Math.toRadians(cLat)) / 2.0.pow(zoom)   // metres per pixel
                // ---- tiles (past MAX_TILE_ZOOM the last level is enlarged) ----
                val tz = minOf(zoom, MAX_TILE_ZOOM)
                val ts = TILE * 2.0.pow(zoom - tz)          // on-screen size of one tile
                val n = 1 shl tz
                val tx0 = floor(ox / ts).toInt(); val ty0 = floor(oy / ts).toInt()
                val tx1 = floor((ox + this.size.width) / ts).toInt(); val ty1 = floor((oy + this.size.height) / ts).toInt()
                for (ty in ty0..ty1) for (tx in tx0..tx1) {
                    if (ty < 0 || ty >= n) continue
                    val x = Math.floorMod(tx, n)
                    val img = tiles.get(layer, tz, x, ty)
                    val dst = IntOffset(floor(tx * ts - ox).toInt(), floor(ty * ts - oy).toInt())
                    val sz = IntSize(ts.toInt() + 1, ts.toInt() + 1)
                    if (img != null) drawImage(img, dstOffset = dst, dstSize = sz)
                    else {
                        drawRect(Color(0xFFE8EAED), Offset(dst.x.toFloat(), dst.y.toFloat()),
                                 androidx.compose.ui.geometry.Size(sz.width.toFloat(), sz.height.toFloat()))
                        tiles.request(layer, tz, x, ty, scope)
                    }
                }
                // ---- Iridium QDG score maps (coarse under fine), then the two fixes ----
                if (iriLayer) {
                    // image extent: grid points span -half..half, pixels add half a step on each side
                    fun overlay(m: QdgMap, img: ImageBitmap) {
                        val e = m.halfKm + m.halfKm / (m.n - 1)
                        val cosC = cos(Math.toRadians(m.latC))
                        fun ll(dn: Double, de: Double) = toScreen(m.latC + Math.toDegrees(dn / 6371.0),
                            m.lonC + Math.toDegrees(de / (6371.0 * cosC)))
                        val nw = ll(e, -e); val se = ll(-e, e)
                        if (se.x < 0 || nw.x > size.width || se.y < 0 || nw.y > size.height) return
                        val fq = androidx.compose.ui.graphics.FilterQuality.Medium
                        if (m.halfKm <= 100.0) {
                            // small map: Mercator ~ linear over it (metres), one smoothed image
                            drawImage(img, dstOffset = IntOffset(nw.x.toInt(), nw.y.toInt()),
                                dstSize = IntSize((se.x - nw.x).toInt().coerceAtLeast(1), (se.y - nw.y).toInt().coerceAtLeast(1)),
                                filterQuality = fq)
                        } else {
                            // large map: Mercator y is not linear in latitude (~100 km off at the centre of
                            // +-1200 km): one strip per grid row at its own latitude, shared integer edges
                            val step = 2 * m.halfKm / (m.n - 1)
                            for (r in 0 until m.n) {                          // image row r = grid row n-1-r
                                val dn = m.halfKm - r * step
                                val top = ll(dn + step / 2, 0.0).y.toInt(); val bot = ll(dn - step / 2, 0.0).y.toInt()
                                if (bot <= top || bot < 0 || top > size.height) continue
                                drawImage(img, srcOffset = IntOffset(0, r), srcSize = IntSize(m.n, 1),
                                    dstOffset = IntOffset(nw.x.toInt(), top),
                                    dstSize = IntSize((se.x - nw.x).toInt().coerceAtLeast(1), bot - top), filterQuality = fq)
                            }
                        }
                    }
                    if (iriCoarse && coarseMap != null && coarseImg != null) overlay(coarseMap, coarseImg)
                    if (fineMap != null && fineImg != null) overlay(fineMap, fineImg)
                    qdg.twoStep?.let { f ->
                        val c = toScreen(f.lat, f.lon)
                        val d = androidx.compose.ui.geometry.Size(16f, 16f)
                        drawRect(Color.White, c - Offset(10f, 10f), androidx.compose.ui.geometry.Size(20f, 20f))
                        drawRect(Sdr.Green, c - Offset(8f, 8f), d)
                    }
                    qdg.qdg?.let { f ->
                        val c = toScreen(f.lat, f.lon)
                        val col = if (f.rejectedKm != null && !f.refined) Color(0xFF888888) else Sdr.Amber
                        drawCircle(Color.White, 12f, c, style = Stroke(6f))
                        drawCircle(col, 12f, c, style = Stroke(3f))
                    }
                }
                // ---- RTK base and baseline ----
                val last = track.lastOrNull()
                if (base != null) {
                    val b = toScreen(base.baseLat, base.baseLon)
                    if (last != null) {
                        drawLine(Color(0xC07A3FD6), toScreen(last.latDeg, last.lonDeg), b, strokeWidth = 2f,
                                 pathEffect = androidx.compose.ui.graphics.PathEffect.dashPathEffect(floatArrayOf(12f, 8f)))
                    }
                    drawRect(Color.White, b - Offset(9f, 9f), androidx.compose.ui.geometry.Size(18f, 18f))
                    drawRect(Color(0xFF7A3FD6), b - Offset(6f, 6f), androidx.compose.ui.geometry.Size(12f, 12f))
                }
                // ---- raw positions (noisy), thin and faint under the filtered track ----
                if (track.size >= 2) {
                    val p = Path()
                    track.forEachIndexed { i, t -> toScreen(t.latDeg, t.lonDeg).let { if (i == 0) p.moveTo(it.x, it.y) else p.lineTo(it.x, it.y) } }
                    drawPath(p, Color(0x70808080), style = Stroke(width = 2f))
                }
                // ---- each position as a dot coloured by quality (fix on top) ----
                val dotR = if (zoom >= 20) 4f else 3f
                for (q in listOf(RtkQuality.SINGLE, RtkQuality.FLOAT, RtkQuality.FIX)) {
                    val c = qColor(q)
                    for (t in track) {
                        val tq = if (t.quality == RtkQuality.FIX || t.quality == RtkQuality.FLOAT) t.quality else RtkQuality.SINGLE
                        if (tq == q) drawCircle(c, dotR, toScreen(t.latDeg, t.lonDeg))
                    }
                }
                if (stats != null) {
                    // filtered track: anchor points + current smoothed position
                    val pts = stats.anchors + (stats.smLat to stats.smLon)
                    if (pts.size >= 2) {
                        val p = Path()
                        pts.forEachIndexed { i, (la, lo) -> toScreen(la, lo).let { if (i == 0) p.moveTo(it.x, it.y) else p.lineTo(it.x, it.y) } }
                        drawPath(p, Color(0xFFF2A33A), style = Stroke(width = 7f, cap = StrokeCap.Round, join = StrokeJoin.Round))
                    }
                    // accuracy circle (2D spread, at least 1 m; 2 cm / 10 cm when the last point is RTK fix / float)
                    val here = toScreen(stats.smLat, stats.smLon)
                    val minR = when (last?.quality) { RtkQuality.FIX -> 0.02; RtkQuality.FLOAT -> 0.1; else -> 1.0 }
                    val r = (maxOf(stats.sd2d, minR) / mpp).toFloat()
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
                // ---- reference point: crosshair, dashed line to the last position ----
                ref?.let { rp ->
                    val c = toScreen(rp.lat, rp.lon)
                    if (last != null) drawLine(Color(0xFF111111), c, toScreen(last.latDeg, last.lonDeg), strokeWidth = 1.5f,
                        pathEffect = androidx.compose.ui.graphics.PathEffect.dashPathEffect(floatArrayOf(6f, 5f)))
                    drawCircle(Color.White, 9f, c, style = Stroke(5f))
                    drawCircle(Color(0xFF111111), 9f, c, style = Stroke(2f))
                    drawLine(Color(0xFF111111), c - Offset(15f, 0f), c + Offset(15f, 0f), strokeWidth = 2f)
                    drawLine(Color(0xFF111111), c - Offset(0f, 15f), c + Offset(0f, 15f), strokeWidth = 2f)
                }
                // ---- scale bar, bottom left ----
                val px = (scaleLen / mpp).toFloat()
                val y0 = this.size.height - 30f
                drawLine(Color.White, Offset(14f, y0), Offset(14f + px, y0), strokeWidth = 7f)
                drawLine(Color(0xFF111111), Offset(14f, y0), Offset(14f + px, y0), strokeWidth = 3f)
            }
            Column(Modifier.align(Alignment.TopEnd).padding(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                OutlinedButton(onClick = { zoom = (zoom + 1).coerceAtMost(MAX_ZOOM) }) { Text("+", fontWeight = FontWeight.Bold) }
                OutlinedButton(onClick = { zoom = (zoom - 1).coerceAtLeast(MIN_ZOOM) }) { Text("−", fontWeight = FontWeight.Bold) }
                OutlinedButton(onClick = { layer = if (layer == MapLayer.OSM) MapLayer.IGN else MapLayer.OSM }) {
                    Text(if (layer == MapLayer.OSM) "IGN photo" else "OSM", fontSize = 12.sp)
                }
                OutlinedButton(onClick = { iriLayer = !iriLayer }) {
                    Text(if (iriLayer) "Iridium ✓" else "Iridium", fontSize = 12.sp)
                }
                if (iriLayer) {
                    OutlinedButton(onClick = { iriCoarse = !iriCoarse }) {
                        Text(if (iriCoarse) "±1200 km ✓" else "±1200 km", fontSize = 12.sp)
                    }
                    OutlinedButton(onClick = { iriAlpha = if (iriAlpha < 0.4f) 0.55f else if (iriAlpha < 0.7f) 0.85f else 0.3f }) {
                        Text("Opacité %.0f %%".format(iriAlpha * 100), fontSize = 12.sp)
                    }
                    (fineMap ?: coarseMap)?.let { m ->
                        OutlinedButton(onClick = {
                            follow = false; cLat = m.latC; cLon = m.lonC
                            zoom = if (m === fineMap && !iriCoarse) 11 else 5
                        }) { Text("Centrer QDG", fontSize = 12.sp) }
                    }
                }
            }
            // legend: counts per quality
            if (track.isNotEmpty()) {
                val nFix = fixPts.size
                val nFloat = track.count { it.quality == RtkQuality.FLOAT }
                Column(Modifier.align(Alignment.TopStart).padding(8.dp)
                    .background(Color(0xD0FFFFFF), androidx.compose.foundation.shape.RoundedCornerShape(6.dp)).padding(8.dp)) {
                    Text("● FIX  $nFix", color = Q_FIX, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    Text("● FLOAT  $nFloat", color = Q_FLOAT, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    Text("● SINGLE  ${track.size - nFix - nFloat}", color = Q_SINGLE, fontSize = 12.sp, fontWeight = FontWeight.Bold)
                    if (base != null) Text("■ base  %.1f m".format(base.baselineM), color = Color(0xFF7A3FD6), fontSize = 12.sp, fontWeight = FontWeight.Bold)
                }
            }
            if (iriLayer) {
                Column(Modifier.align(Alignment.BottomCenter).padding(bottom = 6.dp)
                    .background(Color(0xD0FFFFFF), androidx.compose.foundation.shape.RoundedCornerShape(6.dp)).padding(6.dp)) {
                    Text(if (fineMap == null && coarseMap == null) "Iridium : pas encore de carte QDG (onglet Iridium, ~10 min)"
                         else "Score QDG (bleu → rouge) · ○ QDG" + (qdg.qdg?.let { f -> f.rejectedKm?.let {
                             if (f.refined) " (affinée autour de 2 étapes ; globale rejetée à %.0f km)".format(it) else " (rejetée, grise)" } } ?: "") +
                              " · ■ 2 étapes" + (if (!qdg.running) " · moteur Iridium arrêté : dernière carte" else ""),
                         color = Color(0xFF111111), fontSize = 11.sp)
                }
            }
            Text(scaleLabel, color = Color(0xFF111111), fontSize = 12.sp, fontWeight = FontWeight.Bold,
                 modifier = Modifier.align(Alignment.BottomStart).padding(start = 14.dp, bottom = 4.dp))
            Text(layer.credit, color = Sdr.TextSoft, fontSize = 10.sp,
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
                // RTK fix points only: mean and spread in centimetres
                val fs = enuStats(fixPts)
                if (fs != null) {
                    Text("FIX  %d pts · spread N %.1f · E %.1f · U %.1f cm (rms)"
                            .format(fixPts.size, fs.sdN * 100, fs.sdE * 100, fs.sdU * 100),
                         color = Q_FIX, fontSize = 12.sp)
                }
                // offset of the last point and of the fix mean to the reference point
                ref?.let { rp ->
                    fun off(lat: Double, lon: Double, h: Double): String {
                        val (e, nn) = enuOffset(rp, lat, lon)
                        val u = rp.h?.let { "  U %+.1f".format((h - it) * 100) } ?: ""
                        return "E %+.1f  N %+.1f%s cm  (2D %.1f cm)".format(e * 100, nn * 100, u, hypot(e, nn) * 100)
                    }
                    Text("Ref  %.8f°, %.8f°%s".format(rp.lat, rp.lon, rp.h?.let { "  h %.3f m".format(it) } ?: "  (click, no height)"),
                         color = Sdr.Text, fontSize = 12.sp)
                    last?.let { Text("Last → ref  " + off(it.latDeg, it.lonDeg, it.heightM), color = Sdr.Text, fontSize = 12.sp) }
                    if (fs != null) Text("FIX mean → ref  " + off(fs.lat, fs.lon, fs.h), color = Q_FIX, fontSize = 12.sp)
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
                    // reference = mean of the fix points (with height), else of the shown track
                    OutlinedButton(onClick = {
                        val s = enuStats(fixPts.ifEmpty { track })
                        if (s != null) ref = RefPoint(s.lat, s.lon, s.h)
                    }) { Text("Ref = mean") }
                    if (ref != null) OutlinedButton(onClick = { ref = null }) { Text("Clear ref") }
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

// ---- map tiles (OpenStreetMap or IGN): memory + disk cache, polite download (2 at a time) ---

private class TileCache {
    private val mem = mutableStateMapOf<String, ImageBitmap>()
    private val pending = HashSet<String>()
    private val net = Semaphore(2)
    private val dir = File(DesktopPaths.cacheDir, "tiles")

    fun get(l: MapLayer, z: Int, x: Int, y: Int): ImageBitmap? = mem["$l/$z/$x/$y"]

    fun request(l: MapLayer, z: Int, x: Int, y: Int, scope: kotlinx.coroutines.CoroutineScope) {
        val key = "$l/$z/$x/$y"
        synchronized(pending) { if (!pending.add(key)) return }
        scope.launch {
            val img = withContext(Dispatchers.IO) { load(l, z, x, y) }
            if (img != null) {
                if (mem.size > 600) mem.keys.take(200).forEach { mem.remove(it) }
                mem[key] = img
                synchronized(pending) { pending.remove(key) }
            }
        }
    }

    /** OSM tiles keep the original cache folder (tiles/z/x/y.png); IGN tiles go to tiles/ign/. */
    private suspend fun load(l: MapLayer, z: Int, x: Int, y: Int): ImageBitmap? {
        val f = if (l == MapLayer.OSM) File(dir, "$z/$x/$y.png") else File(dir, "ign/$z/$x/$y.jpg")
        val url = if (l == MapLayer.OSM) "https://tile.openstreetmap.org/$z/$x/$y.png"
                  else "https://data.geopf.fr/wmts?SERVICE=WMTS&REQUEST=GetTile&VERSION=1.0.0" +
                       "&LAYER=ORTHOIMAGERY.ORTHOPHOTOS&STYLE=normal&TILEMATRIXSET=PM" +
                       "&TILEMATRIX=$z&TILEROW=$y&TILECOL=$x&FORMAT=image/jpeg"
        val bytes = if (f.isFile && System.currentTimeMillis() - f.lastModified() < 30L * 86_400_000) f.readBytes()
        else net.withPermit {
            runCatching {
                val c = URI(url).toURL().openConnection() as HttpURLConnection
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

/** Mean position and rms spread (m) in a local east / north / up frame. */
private data class EnuStats(val lat: Double, val lon: Double, val h: Double, val sdE: Double, val sdN: Double, val sdU: Double)

private fun enuStats(t: List<TrackPoint>): EnuStats? {
    if (t.isEmpty()) return null
    val lat0 = t.sumOf { it.latDeg } / t.size
    val lon0 = t.sumOf { it.lonDeg } / t.size
    val h0 = t.sumOf { it.heightM } / t.size
    val k = Math.toRadians(1.0) * R_EARTH
    val c = cos(Math.toRadians(lat0))
    fun rms(v: List<Double>) = sqrt(v.sumOf { it * it } / v.size)
    return EnuStats(lat0, lon0, h0, rms(t.map { (it.lonDeg - lon0) * k * c }), rms(t.map { (it.latDeg - lat0) * k }),
                    rms(t.map { it.heightM - h0 }))
}

/** East and north offset (m) of (lat, lon) from the reference point. */
private fun enuOffset(r: RefPoint, lat: Double, lon: Double): Pair<Double, Double> {
    val k = Math.toRadians(1.0) * R_EARTH
    return (lon - r.lon) * k * cos(Math.toRadians(r.lat)) to (lat - r.lat) * k
}

private const val R_EARTH = 6378137.0
private const val SMOOTH = 10

/**
 * QDG score map as an image: pixel (row 0 = north edge) = grid point, turbo colour, weak scores more
 * transparent ([alpha] x (0.2 + 0.8 t)) so that the background stays readable away from the peak.
 */
private fun qdgImage(m: QdgMap, alpha: Float): ImageBitmap? {
    var lo = Float.POSITIVE_INFINITY; var hi = Float.NEGATIVE_INFINITY
    for (x in m.v) if (x.isFinite()) { if (x < lo) lo = x; if (x > hi) hi = x }
    val span = (hi - lo).takeIf { it > 0f && it.isFinite() } ?: return null
    val n = m.n
    val px = ByteArray(n * n * 4)
    for (gi in 0 until n) for (gj in 0 until n) {
        val v = m.v[gi * n + gj]
        val o = ((n - 1 - gi) * n + gj) * 4
        if (!v.isFinite()) continue                              // transparent
        val t = (v - lo) / span
        val c = turbo(t)
        px[o] = (c.red * 255).toInt().toByte(); px[o + 1] = (c.green * 255).toInt().toByte()
        px[o + 2] = (c.blue * 255).toInt().toByte(); px[o + 3] = (alpha * (0.2f + 0.8f * t) * 255).toInt().toByte()
    }
    val info = org.jetbrains.skia.ImageInfo(n, n, org.jetbrains.skia.ColorType.RGBA_8888, org.jetbrains.skia.ColorAlphaType.UNPREMUL)
    return Image.makeRaster(info, px, n * 4).toComposeImageBitmap()
}
