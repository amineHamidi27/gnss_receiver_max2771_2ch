// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import android.content.Context
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import java.io.File
import java.text.SimpleDateFormat
import java.time.LocalDateTime
import java.time.ZoneOffset
import java.time.format.DateTimeFormatter
import java.util.Date
import java.util.Locale
import kotlin.math.cos
import kotlin.math.hypot
import kotlin.math.sqrt

/**
 * Distance and speed of a run from noisy GNSS fixes (like a sports watch).
 *
 * Distance = receiver speed from the Dopplers x time, as sports watches do, but only while the
 * receiver is really moving. At a window (2026-10-12, 35 min without moving, 13 sessions) the
 * Doppler speed itself was 1-3 m/s of noise (raw sum: 3278 m) and the fixes drifted by 5-20 m.
 * Moving = the velocity averaged as a vector over [DOP_W] fixes exceeds [DOP_K] x its own
 * noise / sqrt(DOP_W) (at least [STOP_SPEED]) AND the positions moved over the last
 * [DOP_PW] fixes by more than [DOP_MIN_DISP] and half the way implied by that speed.
 * On the 35 min above: 31 m counted; with a simulated 3 m/s run on the same data: 98 % counted.
 * Without a Doppler speed (fallback), positions are averaged over [SMOOTH] fixes and a step is
 * counted only once the smoothed position has moved more than [STEP_M].
 * The smoothed positions always give the drawn path. Fixes implying an impossible speed are
 * rejected. Times are GNSS times in seconds (not affected by how often the app polls).
 *
 * RTK positions (quality FIX or FLOAT) are centimetre / decimetre level: no smoothing, no Doppler.
 * Every RTK position is a path point candidate; a step is counted once the position has moved more
 * than [RTK_STEP_FIX] (FIX) or [RTK_STEP_FLOAT] (FLOAT) from the last counted point, so that the
 * noise of a standing antenna does not add distance (2026-12-05, 25 min static FIX/FLOAT: 0.5 m),
 * and a 60 m circle is drawn as a circle instead of 7 m chords. Speed = counted distance over
 * [SPEED_WINDOW_S]. When the solution falls back to SINGLE, the Doppler logic above takes over.
 */
class RunTracker {
    /** Counted points (smoothed): the drawn path. */
    val path = ArrayList<Pair<Double, Double>>()
    /** Moving time (s, GNSS time without the pauses) at each completed kilometre. */
    val splits = ArrayList<Double>()
    var distanceM = 0.0; private set
    var fixes = 0; private set
    var rejected = 0; private set

    private val window = ArrayDeque<DoubleArray>()           // t, lat, lon of the last raw fixes
    private val history = ArrayDeque<Pair<Double, Double>>() // t, cumulated distance (for the speed)
    private var activeT = 0.0                                // moving time (s)
    private var lastRaw: DoubleArray? = null
    private var nReject = 0

    /** Distance from the Doppler speed (true) or from the positions (false, no speed given). */
    var usesDoppler = false; private set

    private val dop = ArrayDeque<DoubleArray>()              // t, lat, lon, vE, vN of the current leg
    private var moving = false
    private var dopSpeed = 0.0
    private var lastMovT = Double.NEGATIVE_INFINITY          // time of the last fix counted as moving

    private var rtkAnchor: DoubleArray? = null               // lat, lon of the last counted RTK point
    private var lastRtk = false                              // last fix was RTK FIX / FLOAT

    /** New fix, with the Doppler velocity east / north (m/s) if known and the solution quality
     *  (RtkQuality code). Returns false if rejected as an outlier. */
    fun feed(tSec: Double, lat: Double, lon: Double, velE: Double? = null, velN: Double? = null,
             quality: Int = RtkQuality.SINGLE): Boolean {
        val prev = lastRaw
        if (prev != null) {
            val dt = tSec - prev[0]
            if (dt <= 0) return false
            // impossible jump for a person (beyond the fix noise): drop it, unless it persists
            if (dt < 10 && dist(prev[1], prev[2], lat, lon) > MAX_SPEED * dt + JUMP_MARGIN_M && nReject < 3) {
                nReject++; rejected++; return false
            }
            if (nReject >= 3) window.clear()
        }
        nReject = 0
        val dtLeg = if (prev == null) 0.0 else tSec - prev[0]
        val activeBefore = activeT
        activeT += dtLeg
        lastRaw = doubleArrayOf(tSec, lat, lon)
        fixes++
        val before = distanceM
        if (quality == RtkQuality.FIX || quality == RtkQuality.FLOAT) {
            // RTK: the position itself is precise, count it directly (no smoothing, no Doppler)
            if (!lastRtk) { window.clear(); dop.clear(); moving = false; dopSpeed = 0.0 }
            lastRtk = true
            val step = if (quality == RtkQuality.FIX) RTK_STEP_FIX else RTK_STEP_FLOAT
            val anc = rtkAnchor
            if (anc == null || newLeg) {
                path += lat to lon; rtkAnchor = doubleArrayOf(lat, lon); newLeg = false
            } else {
                val d = dist(anc[0], anc[1], lat, lon)
                if (d > step) {
                    if (dtLeg <= MAX_GAP_S) distanceM += d   // after a gap: path point, no straight line counted
                    path += lat to lon; rtkAnchor = doubleArrayOf(lat, lon)
                }
            }
            while (distanceM > before && (splits.size + 1) * 1000.0 <= distanceM) {
                val km = (splits.size + 1) * 1000.0
                val f = ((km - before) / (distanceM - before)).coerceIn(0.0, 1.0)
                splits += activeBefore + f * dtLeg
            }
            val a = rtkAnchor!!
            history.addLast(tSec to distanceM + dist(a[0], a[1], lat, lon))
            while (history.size > 2 && tSec - history.first().first > SPEED_WINDOW_S) history.removeFirst()
            return true
        }
        if (lastRtk) {
            // RTK lost: the SINGLE logic restarts from here (no jump counted from the RTK point)
            lastRtk = false; rtkAnchor = null; newLeg = true; history.clear()
        }
        val dopp = velE != null && velN != null && velE.isFinite() && velN.isFinite() &&
                   hypot(velE, velN) < MAX_SPEED
        if (dopp) {
            usesDoppler = true
            dop.addLast(doubleArrayOf(tSec, lat, lon, velE!!, velN!!))
            while (dop.size > DOP_PW + 1) dop.removeFirst()
            var mov = false
            if (dop.size >= DOP_W) {
                val w = dop.toList().takeLast(DOP_W)
                val me = w.sumOf { it[3] } / DOP_W; val mn = w.sumOf { it[4] } / DOP_W
                val sig = sqrt(w.sumOf { (it[3] - me) * (it[3] - me) + (it[4] - mn) * (it[4] - mn) } / (2 * DOP_W - 2))
                val vm = hypot(me, mn)
                val a = dop.first()
                val span = tSec - a[0]
                val disp = dist(a[1], a[2], lat, lon)
                mov = vm > maxOf(STOP_SPEED, DOP_K * sig / sqrt(DOP_W.toDouble())) &&
                      disp > maxOf(DOP_MIN_DISP, 0.5 * vm * span)
                if (mov) {
                    // starting to move: the averaging window too, but not the seconds already counted
                    // before a short stop (each on/off flicker at walking pace counted it again)
                    if (!moving) distanceM += vm * maxOf(0.0, tSec - maxOf(w.first()[0], lastMovT))
                    else if (dtLeg <= MAX_GAP_S) distanceM += vm * dtLeg
                    lastMovT = tSec
                }
                dopSpeed = if (mov) vm else 0.0
            }
            moving = mov
        }
        window.addLast(doubleArrayOf(tSec, lat, lon))
        while (window.size > SMOOTH) window.removeFirst()
        val sLat = window.sumOf { it[1] } / window.size
        val sLon = window.sumOf { it[2] } / window.size
        if (window.size >= SMOOTH) {                 // smoothing window full (not at start / after a pause)
            val anchor = path.lastOrNull()
            if (anchor == null || newLeg) {
                path += sLat to sLon; newLeg = false
            } else {
                val d = dist(anchor.first, anchor.second, sLat, sLon)
                // with the Doppler: the drawn path only advances while moving (not the fix drift)
                if (d > STEP_M && (!dopp || moving)) {
                    if (!dopp) distanceM += d
                    path += sLat to sLon
                }
            }
        } else if (!dopp) return true
        // kilometre splits, interpolated inside the step
        while (distanceM > before && (splits.size + 1) * 1000.0 <= distanceM) {
            val km = (splits.size + 1) * 1000.0
            val f = ((km - before) / (distanceM - before)).coerceIn(0.0, 1.0)
            splits += activeBefore + f * dtLeg
        }
        // speed from the continuous progress: with positions, counted distance + way since the
        // last counted point (the counted distance alone moves by steps of STEP_M)
        val a = path.lastOrNull()
        history.addLast(tSec to distanceM + if (dopp || a == null) 0.0 else dist(a.first, a.second, sLat, sLon))
        while (history.size > 2 && tSec - history.first().first > SPEED_WINDOW_S) history.removeFirst()
        return true
    }

    /** After a pause: the next leg starts where the runner is, the pause is not counted as a straight line. */
    fun resume() {
        window.clear(); history.clear(); dop.clear(); lastRaw = null; nReject = 0; newLeg = true
        moving = false; dopSpeed = 0.0; rtkAnchor = null; lastMovT = Double.NEGATIVE_INFINITY
    }
    private var newLeg = false

    /** Current speed (m/s) over the last [SPEED_WINDOW_S] seconds, 0 if not enough data. */
    fun speed(): Double {
        if (usesDoppler && !lastRtk) return dopSpeed
        if (history.size < 2) return 0.0
        val (t0, d0) = history.first(); val (t1, d1) = history.last()
        return if (t1 - t0 < 3) 0.0 else (d1 - d0) / (t1 - t0)
    }

    companion object {
        const val SMOOTH = 5
        const val STEP_M = 7.0
        const val MAX_SPEED = 12.0          // m/s (43 km/h)
        const val JUMP_MARGIN_M = 15.0      // fix noise allowed on top of MAX_SPEED
        const val SPEED_WINDOW_S = 15.0
        const val STOP_SPEED = 0.5          // m/s: Doppler speed below = standing still
        const val MAX_GAP_S = 5.0           // longer gap between fixes: not counted from the speed
        const val DOP_W = 10                // fixes in the velocity average
        const val DOP_PW = 20               // fixes over which the positions must move
        const val DOP_K = 4.0               // moving above DOP_K x velocity noise / sqrt(DOP_W)
        const val DOP_MIN_DISP = 15.0       // m, minimum position change over DOP_PW fixes
        const val RTK_STEP_FIX = 0.20       // m, RTK FIX step (static noise ~1 cm)
        const val RTK_STEP_FLOAT = 0.50     // m, RTK FLOAT step (static noise ~10 cm)
        private const val R_EARTH = 6378137.0

        fun dist(lat1: Double, lon1: Double, lat2: Double, lon2: Double): Double {
            val k = Math.toRadians(1.0) * R_EARTH
            val dn = (lat2 - lat1) * k
            val de = (lon2 - lon1) * k * cos(Math.toRadians((lat1 + lat2) / 2))
            return sqrt(dn * dn + de * de)
        }

        private val GNSS_TIME = DateTimeFormatter.ofPattern("yyyy/MM/dd HH:mm:ss.SSS")

        /** "2026/10/11 16:21:27.000" (RTKLIB time2str) -> seconds, or null. */
        fun parseTime(s: String): Double? = runCatching {
            val t = LocalDateTime.parse(s.trim(), GNSS_TIME)
            t.toEpochSecond(ZoneOffset.UTC) + t.nano * 1e-9
        }.getOrNull()
    }
}

enum class RunStatus { IDLE, RUNNING, PAUSED, DONE }

data class RunUiState(
    val status: RunStatus = RunStatus.IDLE,
    val elapsedSec: Long = 0,
    val distanceM: Double = 0.0,
    val speedMs: Double = 0.0,
    val path: List<Pair<Double, Double>> = emptyList(),
    val splits: List<Double> = emptyList(),   // elapsed GNSS time at each km
    val fixes: Int = 0,
    val lastFixAgeSec: Long = -1,             // -1: no fix yet
    val savedFile: String = "",
    val history: List<String> = emptyList(),  // last runs, one line each
) {
    /** Average pace in s/km, or null. */
    val avgPace: Double? get() = if (distanceM < 50) null else elapsedSec / (distanceM / 1000.0)
    /** Current pace in s/km, or null when (almost) not moving. */
    val pace: Double? get() = if (speedMs < 0.5) null else 1000.0 / speedMs
}

/**
 * Run session (Start / Pause / Stop) fed by the receiver fixes, like a sports watch.
 * Lives with the receiver (not the screen), so it keeps counting with the screen off.
 */
object RunEngine {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow(RunUiState())
    val state: StateFlow<RunUiState> = _state.asStateFlow()

    private var tracker = RunTracker()
    private val points = ArrayList<TrackPoint>()   // raw fixes, for the GPX
    private var activeMs = 0L
    private var runningSince = 0L
    private var lastFixMs = 0L
    private var startDate = Date()
    private var ticker: Job? = null
    private val lock = Any()

    private fun elapsedMs(now: Long = System.currentTimeMillis()) =
        activeMs + if (_state.value.status == RunStatus.RUNNING) now - runningSince else 0

    fun start(ctx: Context) = synchronized(lock) {
        tracker = RunTracker(); points.clear()
        activeMs = 0; lastFixMs = 0; startDate = Date()
        runningSince = System.currentTimeMillis()
        _state.value = RunUiState(status = RunStatus.RUNNING, history = readHistory(ctx))
        startTicker()
    }

    fun pause() = synchronized(lock) {
        if (_state.value.status != RunStatus.RUNNING) return
        activeMs = elapsedMs()
        _state.value = _state.value.copy(status = RunStatus.PAUSED, elapsedSec = activeMs / 1000)
    }

    fun resume() = synchronized(lock) {
        if (_state.value.status != RunStatus.PAUSED) return
        runningSince = System.currentTimeMillis()
        tracker.resume()
        _state.value = _state.value.copy(status = RunStatus.RUNNING)
    }

    /** Ends the run, writes it as GPX and adds a line to runs.csv in the output directory. */
    fun stop(ctx: Context) = synchronized(lock) {
        val st = _state.value.status
        if (st != RunStatus.RUNNING && st != RunStatus.PAUSED) return
        activeMs = elapsedMs()
        ticker?.cancel(); ticker = null
        var saved = ""
        if (points.isNotEmpty()) runCatching {
            val dir = ReceiverEngine.outputDir(ctx)
            val stamp = SimpleDateFormat("yyyyMMdd_HHmmss", Locale.US).format(startDate)
            val f = File(dir, "run_$stamp.gpx")
            writeGpx(f, points, "EliseSDR run $stamp")
            val csv = File(dir, RUNS_CSV)
            if (!csv.exists()) csv.writeText("date,duration_s,distance_m,avg_pace_s_per_km,fixes,gpx\n")
            val pace = if (tracker.distanceM >= 50) activeMs / 1000.0 / (tracker.distanceM / 1000) else 0.0
            csv.appendText(String.format(Locale.US, "%s,%d,%.1f,%.0f,%d,%s\n",
                SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(startDate),
                activeMs / 1000, tracker.distanceM, pace, tracker.fixes, f.name))
            saved = f.name
        }
        _state.value = snapshot(RunStatus.DONE).copy(savedFile = saved, history = readHistory(ctx))
    }

    /** Back to the start screen (after a finished run). */
    fun reset(ctx: Context) = synchronized(lock) {
        if (_state.value.status == RunStatus.RUNNING || _state.value.status == RunStatus.PAUSED) return
        _state.value = RunUiState(history = readHistory(ctx))
    }

    fun loadHistory(ctx: Context) {
        if (_state.value.status == RunStatus.IDLE) _state.value = _state.value.copy(history = readHistory(ctx))
    }

    /** New receiver fix (called by ReceiverEngine for every new PVT epoch with a fix). */
    fun onFix(p: TrackPoint) = synchronized(lock) {
        if (_state.value.status != RunStatus.RUNNING) return
        val t = RunTracker.parseTime(p.time) ?: return
        if (tracker.feed(t, p.latDeg, p.lonDeg, p.velE, p.velN, p.quality)) {
            points += p
            lastFixMs = System.currentTimeMillis()
        }
        _state.value = snapshot(RunStatus.RUNNING)
    }

    private fun snapshot(status: RunStatus): RunUiState {
        val now = System.currentTimeMillis()
        return _state.value.copy(
            status = status,
            elapsedSec = elapsedMs(now) / 1000,
            distanceM = tracker.distanceM,
            speedMs = if (lastFixMs > 0 && now - lastFixMs < 5000) tracker.speed() else 0.0,
            path = ArrayList(tracker.path),
            splits = ArrayList(tracker.splits),
            fixes = tracker.fixes,
            lastFixAgeSec = if (lastFixMs == 0L) -1 else (now - lastFixMs) / 1000,
        )
    }

    private fun startTicker() {
        ticker?.cancel()
        ticker = scope.launch {
            while (isActive) {
                delay(1000)
                synchronized(lock) {
                    val st = _state.value.status
                    if (st == RunStatus.RUNNING || st == RunStatus.PAUSED) _state.value = snapshot(st)
                }
            }
        }
    }

    private const val RUNS_CSV = "runs.csv"

    /** Last runs, newest first: "2026-10-11 18:40 · 5.02 km · 28:14 · 5:37 /km". */
    private fun readHistory(ctx: Context): List<String> = runCatching {
        File(ReceiverEngine.outputDir(ctx), RUNS_CSV).readLines().drop(1).takeLast(5).reversed().mapNotNull { l ->
            val f = l.split(',')
            if (f.size < 4) return@mapNotNull null
            val dur = f[1].toLongOrNull() ?: return@mapNotNull null
            val km = (f[2].toDoubleOrNull() ?: 0.0) / 1000
            val pace = f[3].toDoubleOrNull() ?: 0.0
            "${f[0]} · %.2f km · %s · %s".format(Locale.US, km, formatDuration(dur),
                if (pace > 0) formatPace(pace) + " /km" else "—")
        }
    }.getOrDefault(emptyList())

    fun formatDuration(s: Long): String =
        if (s >= 3600) "%d:%02d:%02d".format(s / 3600, s / 60 % 60, s % 60) else "%02d:%02d".format(s / 60, s % 60)

    fun formatPace(secPerKm: Double): String {
        val s = secPerKm.toLong().coerceAtMost(5999)
        return "%d:%02d".format(s / 60, s % 60)
    }
}

/** GPX 1.1 track of raw fixes. */
internal fun writeGpx(f: File, pts: List<TrackPoint>, name: String) {
    f.bufferedWriter().use { w ->
        w.write("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n")
        w.write("<gpx version=\"1.1\" creator=\"EliseSDR\" xmlns=\"http://www.topografix.com/GPX/1/1\">\n")
        w.write("<trk><name>$name</name><trkseg>\n")
        for (p in pts) {
            val t = p.time.replace('/', '-').replace(' ', 'T').substringBefore('.') + "Z"
            w.write(String.format(Locale.US,
                "<trkpt lat=\"%.9f\" lon=\"%.9f\"><ele>%.3f</ele><time>%s</time><sat>%d</sat></trkpt>\n",
                p.latDeg, p.lonDeg, p.heightM, t, p.nsUsed))
        }
        w.write("</trkseg></trk>\n</gpx>\n")
    }
}
