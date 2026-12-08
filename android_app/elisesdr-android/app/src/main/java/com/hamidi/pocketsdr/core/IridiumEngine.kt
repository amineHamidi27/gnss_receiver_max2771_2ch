// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import com.hamidi.pocketsdr.BuildConfig
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.math.abs

/** One detected Iridium burst in the last window. */
data class IridiumBurst(
    val tMs: Double,
    val durationMs: Double,
    val freqHz: Double,
    val offsetHz: Double,
    val snrDb: Double,
    val ringAlert: Boolean,
    val row: Int = -1,          // first row in the spectrogram
)

/** A reassembled message. [summary] never contains the content; [content] is shown on request. */
data class IridiumMessageItem(
    val kind: String,           // "SBD", "ACARS", "Pager"
    val wallMs: Long,
    val uplink: Boolean,
    val summary: String,
    val content: String,
)

/** Voice carrier discovered from decoded Iridium bursts. */
data class IridiumVoiceChannelInfo(
    val id: Int,
    val uplink: Boolean,
    val freqHz: Double,
    val lastSeenMs: Long,
    val bursts: Long,
    val frames: Long,
    val speechFrames: Long,
) {
    val speechPercent: Int get() = (100 * speechFrames / frames.coerceAtLeast(1)).toInt()
}

/** Continuous decoding counters. */
data class IridiumDecodeStats(
    val detected: Long = 0,         // bursts found by the native detector
    val extracted: Long = 0,        // bursts extracted (baseband)
    val dropped: Long = 0,          // lost: detector / extraction queue full or IF overwritten
    val queueDropped: Long = 0,     // lost: demodulators behind
    val gaps: Long = 0,             // detector restarts (fell behind)
    val demodulated: Long = 0,
    val perType: Map<IridiumMsgType, Long> = emptyMap(),
    val burstsPerS: Double = 0.0,
    val framesPerS: Double = 0.0,
    val idaPackets: Int = 0,
    val sbdMessages: Int = 0,
)

data class IridiumState(
    val running: Boolean = false,
    val loMHz: Double = 0.0,
    val fsMHz: Double = 0.0,
    val inBand: Boolean = false,
    val nfft: Int = 0,
    val rows: Int = 0,
    val rowMs: Double = 0.0,
    val waterfall: FloatArray = FloatArray(0),
    val floorDb: Float = 0f,
    val peakDb: Float = 0f,
    val bursts: List<IridiumBurst> = emptyList(),
    val burstRate: Double = 0.0,
    val totalBursts: Int = 0,
    val activity: FloatArray = FloatArray(0),
    val actB0: Int = 0, val actB1: Int = 0,
    val message: String = "",

    val lastDemod: DemodResult? = null,
    val decoded: List<DemodResult> = emptyList(),
    val decodeCount: Int = 0,

    // Doppler positioning from IRA frames
    val positionFix: IridiumPositionFix? = null,
    val trackedSats: Map<Int, DoubleArray> = emptyMap(),

    // continuous decoding (iridium-toolkit port)
    val stats: IridiumDecodeStats = IridiumDecodeStats(),
    val sats: List<IridiumSat> = emptyList(),
    val ppm: Double? = null,
    val ppmPoints: Int = 0,
    val ppmSpanS: Double = 0.0,
    val clockOffsetS: Double = Double.NaN,    // system clock - Iridium time (s), incl. propagation
    val clockOffsetMedianS: Double = Double.NaN,  // median of the last ~100 values (used by IridiumQdg)
    val usbPpm: Double? = null,               // received samples against the PC clock (ppm)
    val usbSpanS: Double = 0.0,
    val messages: List<IridiumMessageItem> = emptyList(),
    val showContent: Boolean = false,
    val voiceChannels: List<IridiumVoiceChannelInfo> = emptyList(),
    val listenVoiceChannelId: Int? = null,
    val voicePlaybackMessage: String = "",
)

object IridiumEngine {
    const val BAND_LO = 1616.0e6
    const val BAND_HI = 1626.5e6
    const val BAND_CENTRE = 1621.25e6

    private const val NFFT = 1024
    private const val NROW = 200
    private const val WIN_MS = 100.0
    private const val POLL_MS = 250L
    private const val SNR_THRES = 7.0
    private const val ACCUM_DECAY = 0.75

    private const val DETECT_POLL_MS = 40L
    private const val WORKERS = 2
    private const val QUEUE = 512
    private const val DECODED_HISTORY = 40
    private const val MESSAGES_HISTORY = 200
    private const val PUBLISH_MS = 300L

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow(IridiumState())
    val state: StateFlow<IridiumState> = _state.asStateFlow()

    private val jobs = ArrayList<Job>()
    @Volatile private var sink: Sink? = null
    private var rateAvg = 0.0
    private var accum: FloatArray? = null
    private var totalWinMs = 0.0
    private var totalBursts = 0

    fun iridiumChannel(rf: RfInfo): Int {
        for (i in rf.lo.indices) if (abs(rf.lo[i] - BAND_CENTRE) < 12e6) return i + 1
        return 0
    }

    /** Second RF channel on the same LO as Iridium channel [ch] (two antennas, PDOA), 0 if none. */
    fun pairChannel(rf: RfInfo, ch: Int): Int {
        val lo = rf.lo.getOrNull(ch - 1) ?: return 0
        for (i in rf.lo.indices) if (i + 1 != ch && abs(rf.lo[i] - lo) < 1.0) return i + 1
        return 0
    }

    fun start() {
        if (_state.value.running) return
        rateAvg = 0.0; accum = null; totalWinMs = 0.0; totalBursts = 0
        IridiumPositionEngine.reset()
        _state.value = IridiumState(running = true, message = "Waiting for IF data…")
        val bursts = Channel<BurstJob>(QUEUE)
        val results = Channel<Pair<DemodResult, BurstJob>>(QUEUE)
        val sink = Sink()
        this.sink = sink
        jobs += scope.launch { waterfallLoop() }
        jobs += scope.launch { detectorLoop(bursts, sink) }
        repeat(WORKERS) {
            jobs += scope.launch {
                for (j in bursts) {
                    val ds = runCatching { IridiumDemod.demodAll(j.iq, j.fs, j.lo + j.centerHz) }.getOrNull() ?: continue
                    for (d in ds) results.send(d to j)
                }
            }
        }
        jobs += scope.launch { for ((d, j) in results) sink.add(d, j) }
        jobs += scope.launch { while (currentCoroutineContext().isActive) { sink.publish(); delay(PUBLISH_MS) } }
        IridiumQdg.start()
    }

    fun stop() {
        jobs.forEach { it.cancel() }; jobs.clear()
        sink?.stopPlayback()
        sink = null
        NativeSdr.nativeIrdStop()
        IridiumQdg.stop()
        IridiumPdoa.stop()
        IridiumPositionEngine.reset()
        _state.value = IridiumState(running = false)
    }

    /** Show the content of reassembled messages (session only, off at each start). */
    fun setShowContent(on: Boolean) = _state.update { it.copy(showContent = on) }

    /** Select a detected voice carrier for live playback, or null to stop playback. */
    fun listenVoiceChannel(id: Int?) {
        _state.update { it.copy(listenVoiceChannelId = id, voicePlaybackMessage = "") }
        sink?.syncPlayback()
    }

    /** Set assumed receiver height for Doppler positioning (meters ASL). 0 = disabled. */
    fun setPositionHeight(heightM: Double) {
        IridiumPositionEngine.setHeightAiding(heightM)
        IridiumQdg.setHeight(if (heightM > 0) heightM else -1.0)
    }

    // ---- continuous detection ---------------------------------------------------------------

    private class BurstJob(
        val iq: FloatArray, val fs: Double,     // baseband, ~150 kS/s
        val s0: Double, val fsIn: Double,       // input sample index of iq[0], IF rate
        val lo: Double, val centerHz: Double,   // LO, burst centre from the LO
        val snrDb: Double, val wallMs: Long,    // system clock at iq[0]
        val iq2: FloatArray? = null,            // pair channel (two antennas), same samples and filter
    )

    private suspend fun detectorLoop(out: Channel<BurstJob>, sink: Sink) {
        val meta = DoubleArray(7 * 128)
        val iq = FloatArray(2 * 4096 * 128)
        val iq2 = FloatArray(iq.size)
        var started = false
        var lo = 0.0
        var pair = 0
        while (currentCoroutineContext().isActive) {
            val rx = ReceiverEngine.state.value
            val ch = iridiumChannel(rx.rf)
            if (rx.state != ReceiverState.RUNNING || ch == 0) {
                if (started) { NativeSdr.nativeIrdStop(); started = false }
                delay(500); continue
            }
            // conf changed while running (other LO, pair channel gone or new): restart the detector
            if (started && (rx.rf.lo.getOrElse(ch - 1) { 0.0 } != lo || pairChannel(rx.rf, ch) != pair)) {
                NativeSdr.nativeIrdStop(); started = false
            }
            if (!started) {
                lo = rx.rf.lo.getOrElse(ch - 1) { 0.0 }
                started = NativeSdr.nativeIrdStart(ch, lo, BAND_LO, BAND_HI)
                if (!started) { delay(500); continue }
                pair = pairChannel(rx.rf, ch)
                if (pair != 0 && !NativeSdr.nativeIrdSetPair(pair)) pair = 0
            }
            val n = NativeSdr.nativeIrdPoll(meta, iq, if (pair != 0) iq2 else null)
            if (n < 0) { started = false; delay(200); continue }
            val st = NativeSdr.nativeIrdStats()
            val now = System.currentTimeMillis()
            val fsIn = st[5]; val written = st[8]
            sink.native(st)
            sink.usbRate.add(System.nanoTime() * 1e-9, written, fsIn)
            for (k in 0 until n) {
                val m = 7 * k
                val off = meta[m + 5].toInt(); val ns = meta[m + 6].toInt()
                val j = BurstJob(iq.copyOfRange(off, off + 2 * ns), meta[m + 1], meta[m], fsIn, lo, meta[m + 2],
                    meta[m + 3], now - ((written - meta[m]) / fsIn * 1000).toLong(),
                    if (pair != 0) iq2.copyOfRange(off, off + 2 * ns) else null)
                if (out.trySend(j).isFailure) sink.queueDropped++
                IridiumQdg.offer(j.iq, j.fs, j.lo + j.centerHz, j.wallMs)
            }
            delay(DETECT_POLL_MS)
        }
        if (started) NativeSdr.nativeIrdStop()
    }

    /** Frames -> reassemblers and statistics (one coroutine: no locking). */
    private class Sink {
        private val ida = IdaReassembler()
        private val sbd = SbdReassembler()
        private val pager = PagerReassembler()
        private val satMap = IridiumSatMap()
        private val ppm = IridiumPpm()
        val usbRate = SampleRateMeter()
        // voice -> WAV (osmo-ir77 vocoder); null when compiled out or the native lib is missing
        private val voice = if (BuildConfig.IRIDIUM_VOICE && AmbeDecoder.available)
            VoiceAssembler({ VoiceAssembler.outputDir }) else null
        private val perType = HashMap<IridiumMsgType, Long>()
        private val decoded = ArrayDeque<DemodResult>()
        private val messages = ArrayDeque<IridiumMessageItem>()
        private val voiceChannels = ArrayList<IridiumVoiceChannelInfo>()
        private var nextVoiceChannelId = 1
        private var playbackChannelId: Int? = null
        private var playbackSink: AudioSink? = null
        private val playbackLock = Any()
        private var last: DemodResult? = null
        private var demodulated = 0L
        private var sbdCount = 0
        @Volatile var queueDropped = 0L
        @Volatile private var nat = DoubleArray(9)
        private var rateT = 0L; private var rateDet = 0.0; private var rateFrames = 0L
        private var burstsPerS = 0.0; private var framesPerS = 0.0
        private var framesTotal = 0L

        fun native(st: DoubleArray) { nat = st }

        // add() (results coroutine) and publish() (UI timer) run on different Default threads: the deques,
        // lists and maps of the sink are not thread-safe (toList() during removeFirst() gave a null element)
        @Synchronized fun add(d: DemodResult, j: BurstJob) {
            demodulated++
            val f = d.frame ?: return
            perType[f.msgType] = (perType[f.msgType] ?: 0) + 1
            if (f.msgType == IridiumMsgType.UNKNOWN) return
            framesTotal++
            val dt = if (d.uwSample.isNaN()) 0.0 else d.uwSample / j.fs
            val e = IridiumFrameEvent(j.s0 / j.fsIn + dt, j.wallMs + (dt * 1000).toLong(), d.freqHz, j.snrDb, f)
            satMap.add(e)
            ppm.add(e)
            // two antennas: phase between them on this burst (the IRA frames also give the satellite)
            val iq2 = j.iq2
            if (iq2 != null && d.uwSample.isFinite()) {
                val (a0, a1) = IridiumPdoa.window(d.uwSample, j.fs)
                IridiumPdoa.phase(j.iq, iq2, a0, a1)?.let { ph ->
                    IridiumPdoa.log(e.wallMs, ppm.wallOffsetMedianS, d.freqHz, j.snrDb, ph, f.msgType.name,
                        f.ira?.satId, f.ira?.beamId)
                }
            }
            f.ira?.let {
                IridiumPositionEngine.addMeasurement(it, d.freqHz, e.wallMs)
                // three frequency estimates, compared offline (osc_iridium.py --freq): demodulator, QDG, fine
                // QDG estimate on this burst only (a job can hold several bursts): from 1 ms before its preamble
                var fine = Double.NaN; var fq = Double.NaN
                if (IridiumQdg.iraLogging && d.uwSample.isFinite()) {
                    val c0 = j.lo + j.centerHz
                    fine = runCatching { IridiumQdg.fineFreqHz(j.iq, j.fs, d.freqHz - c0, d.uwSample) + c0 }.getOrDefault(Double.NaN)
                    val a0 = maxOf(0, (d.uwSample - 3.56e-3 * j.fs).toInt())
                    val a1 = minOf(j.iq.size / 2, (d.uwSample + 2e-3 * j.fs).toInt())
                    if (a1 > a0) fq = runCatching {
                        QdgCompress.compress(j.iq.copyOfRange(2 * a0, 2 * a1), j.fs, c0, 0.0)?.foa?.plus(QdgCompress.F_RA)
                    }.getOrNull() ?: Double.NaN
                }
                IridiumQdg.logIra(it, d.freqHz, j.snrDb, e.wallMs, f.bchErrors, ppm.wallOffsetMedianS, fq, fine)
            }
            f.ida?.let { info ->
                val pk = ida.add(e.t, e.freqHz, f.uplink, info) ?: return@let
                val sm = sbd.add(e.t, e.wallMs, pk.second, pk.first) ?: return@let
                sbdCount++
                message(sbdItem(sm))
                AcarsDecoder.decode(sm)?.let { message(acarsItem(it)) }
            }
            f.ims?.let { ims -> pager.add(e.t, e.wallMs, ims)?.let { message(pagerItem(it)) } }
            voice?.let { v ->
                if (f.msgType == IridiumMsgType.VOICE && f.ambeFrames.isNotEmpty()) {
                    val decodedBursts = f.ambeFrames.map { it to IridiumVoiceChannel.decodeFrames(it.hex) }
                    val decodedFrames = decodedBursts.flatMap { it.second }
                    val channel = voiceChannel(
                        f.uplink,
                        e.freqHz,
                        e.wallMs,
                        decodedFrames.count { it.ok && it.type == IridiumVoiceChannel.FrameType.SPEECH }.toLong(),
                        decodedFrames.size.toLong(),
                    )
                    syncPlayback()
                    for ((_, frames) in decodedBursts) {
                        v.add(e.wallMs, frames.map { if (it.ok) it.packed else IridiumVoiceChannel.packBits(IridiumVoiceChannel.SILENCE_FRAME) },
                            f.uplink, e.freqHz)
                        if (_state.value.listenVoiceChannelId == channel.id) play(channel.id, frames)
                    }
                }
                // every frame advances the clock, so a call closes even if no voice burst follows
                v.flushIfGap(e.wallMs).forEach { message(it) }
            }
            decoded.addLast(d.copy(constellation = emptyList()))
            while (decoded.size > DECODED_HISTORY) decoded.removeFirst()
            last = d
        }

        private fun message(m: IridiumMessageItem) {
            messages.addFirst(m)
            while (messages.size > MESSAGES_HISTORY) messages.removeLast()
        }

        private fun voiceChannel(
            uplink: Boolean,
            freqHz: Double,
            wallMs: Long,
            speechFrames: Long,
            frameCount: Long,
        ): IridiumVoiceChannelInfo {
            val index = voiceChannels.indexOfFirst {
                it.uplink == uplink && abs(it.freqHz - freqHz) < VoiceAssembler.FREQ_TOL_HZ
            }
            val channel = if (index >= 0) {
                voiceChannels[index].copy(
                    freqHz = voiceChannels[index].freqHz * 0.8 + freqHz * 0.2,
                    lastSeenMs = wallMs,
                    bursts = voiceChannels[index].bursts + 1,
                    frames = voiceChannels[index].frames + frameCount,
                    speechFrames = voiceChannels[index].speechFrames + speechFrames,
                ).also { voiceChannels[index] = it }
            } else {
                IridiumVoiceChannelInfo(nextVoiceChannelId++, uplink, freqHz, wallMs, 1, frameCount, speechFrames)
                    .also { voiceChannels.add(it) }
            }
            voiceChannels.removeAll { wallMs - it.lastSeenMs > 60_000 }
            while (voiceChannels.size > 32) voiceChannels.removeAt(0)
            val selected = _state.value.listenVoiceChannelId
            if (selected != null && voiceChannels.none { it.id == selected }) {
                _state.update { it.copy(listenVoiceChannelId = null) }
                syncPlayback()
            }
            return channel
        }

        fun syncPlayback() = synchronized(playbackLock) {
            val selected = _state.value.listenVoiceChannelId
            if (selected == playbackChannelId) return@synchronized
            playbackSink?.close()
            playbackSink = null
            if (playbackChannelId != null) AmbeDecoder.stopStream()
            playbackChannelId = selected
            if (selected != null) {
                val audio = AudioOut.speaker(VoiceAssembler.SAMPLE_RATE)
                if (audio == null || !AmbeDecoder.startStream()) {
                    audio?.close()
                    playbackChannelId = null
                    _state.update { it.copy(voicePlaybackMessage = "Sortie audio ou décodeur AMBE indisponible") }
                } else {
                    playbackSink = audio
                    _state.update { it.copy(voicePlaybackMessage = "Écoute du canal sélectionné") }
                }
            } else {
                _state.update { it.copy(voicePlaybackMessage = "") }
            }
        }

        private fun play(channelId: Int, frames: List<IridiumVoiceChannel.VoiceFrame>) = synchronized(playbackLock) {
            if (playbackChannelId != channelId || playbackSink == null) return@synchronized
            val packed = frames.flatMap {
                (if (it.ok) it.packed else IridiumVoiceChannel.packBits(IridiumVoiceChannel.SILENCE_FRAME)).asIterable()
            }.toLongArray()
            val pcm = AmbeDecoder.decodeStream(packed)
            if (pcm.isEmpty()) {
                _state.update { it.copy(voicePlaybackMessage = "Le décodeur AMBE n’a pas produit d’audio") }
                return@synchronized
            }
            try {
                playbackSink?.write(pcm)
            } catch (e: IllegalStateException) {
                playbackSink?.close()
                playbackSink = null
                AmbeDecoder.stopStream()
                playbackChannelId = null
                _state.update {
                    it.copy(
                        listenVoiceChannelId = null,
                        voicePlaybackMessage = "Erreur audio : ${e.message ?: "lecture impossible"}",
                    )
                }
            }
        }

        fun stopPlayback() = synchronized(playbackLock) {
            playbackSink?.close()
            playbackSink = null
            if (playbackChannelId != null) AmbeDecoder.stopStream()
            playbackChannelId = null
        }

        @Synchronized fun publish() {
            val now = System.currentTimeMillis()
            val det = nat[1]
            if (rateT > 0 && now > rateT) {
                val s = (now - rateT) / 1000.0
                burstsPerS += 0.3 * ((det - rateDet) / s - burstsPerS)
                framesPerS += 0.3 * ((framesTotal - rateFrames) / s - framesPerS)
            }
            rateT = now; rateDet = det; rateFrames = framesTotal
            val stats = IridiumDecodeStats(
                detected = nat[1].toLong(), extracted = nat[2].toLong(), dropped = nat[3].toLong(),
                queueDropped = queueDropped, gaps = nat[4].toLong(), demodulated = demodulated,
                perType = HashMap(perType), burstsPerS = burstsPerS, framesPerS = framesPerS,
                idaPackets = ida.ok, sbdMessages = sbdCount,
            )
            _state.update {
                it.copy(
                    stats = stats, sats = satMap.snapshot(),
                    ppm = ppm.ppm(), ppmPoints = ppm.count, ppmSpanS = ppm.spanS, clockOffsetS = ppm.wallOffsetS, clockOffsetMedianS = ppm.wallOffsetMedianS,
                    usbPpm = usbRate.ppm(), usbSpanS = usbRate.spanS,
                    messages = messages.toList(),
                    voiceChannels = voiceChannels.sortedBy { it.freqHz },
                    lastDemod = last ?: it.lastDemod, decoded = decoded.toList(), decodeCount = framesTotal.toInt(),
                    trackedSats = IridiumPositionEngine.getTrackedSatellites(),
                )
            }
        }

        private fun hex(b: ByteArray) = b.joinToString(" ") { "%02x".format(it.toInt() and 0xFF) }
        private fun printable(b: ByteArray) = buildString {
            for (x in b) { val c = x.toInt() and 0xFF; append(if (c in 32..126) c.toChar() else '.') }
        }

        private fun sbdItem(m: SbdMessage) = IridiumMessageItem("SBD", m.wallMs, m.ul,
            "SBD ${if (m.ul) "UL" else "DL"} type ${m.typ}, ${m.data.size} bytes",
            "hdr <${hex(m.prehdr)}>  ${hex(m.data)}  |  ${printable(m.data)}")

        private fun acarsItem(a: AcarsMessage) = IridiumMessageItem("ACARS", a.wallMs, a.ul,
            "ACARS ${if (a.ul) "UL" else "DL"} label ${a.label.replace("\u007f", "?")}" +
                (a.labelName?.let { " ($it)" } ?: "") + ", ${a.text.length} chars" + if (a.cont) ", continued" else "",
            "REG ${a.reg}  mode ${a.mode}  ack ${a.ack}  block ${a.blockId}" +
                (a.flight?.let { "  flight $it" } ?: "") + (a.seq?.let { "  seq $it" } ?: "") + "\n${a.text}")

        private fun pagerItem(p: PagerMessage) = IridiumMessageItem("Pager", p.wallMs, false,
            "Pager message (${if (p.fmt == 5) "text" else "numeric"}), ${p.text.length} chars",
            "RIC ${p.ric}  seq ${p.seq}\n${p.text}")
    }

    // ---- waterfall (display) ----------------------------------------------------------------

    private suspend fun waterfallLoop() {
        while (currentCoroutineContext().isActive) {
            val rx = ReceiverEngine.state.value
            if (rx.state != ReceiverState.RUNNING) {
                _state.update { it.copy(message = "Start the receiver with an Iridium conf (1621.25 MHz)") }
                delay(500); continue
            }
            val ch = iridiumChannel(rx.rf)
            if (ch == 0) {
                _state.update { it.copy(inBand = false,
                    message = "No RF channel on the Iridium band — use pocket_board_IRIDIUM_24MHz.conf") }
                delay(500); continue
            }
            val fs = rx.rf.fs
            val lo = rx.rf.lo.getOrElse(ch - 1) { 0.0 }
            val wf = NativeSdr.nativeSpectrogram(ch, NFFT, NROW, WIN_MS)
            if (wf.isEmpty()) { delay(300); continue }
            val rows = wf.size / NFFT
            val a = analyze(wf, rows, fs, lo)
            _state.update {
                it.copy(
                    running = true, loMHz = lo / 1e6, fsMHz = fs / 1e6, nfft = NFFT, rows = rows,
                    rowMs = WIN_MS / rows, inBand = true, waterfall = wf,
                    floorDb = a.floorDb, peakDb = a.peakDb, bursts = a.bursts, burstRate = a.burstRate,
                    totalBursts = a.totalBursts, activity = a.activity, actB0 = a.actB0, actB1 = a.actB1,
                    message = a.message,
                )
            }
            delay(POLL_MS)
        }
    }

    private fun binFreq(bin: Int, fs: Double, lo: Double): Double = lo + (bin - NFFT / 2.0) * fs / NFFT

    /** Burst marks and activity of the waterfall (display only; decoding uses the native detector). */
    private fun analyze(wf: FloatArray, rows: Int, fs: Double, lo: Double): IridiumState {
        // bins inside the band
        var b0 = NFFT; var b1 = 0
        for (k in 0 until NFFT) {
            val f = binFreq(k, fs, lo)
            if (f in BAND_LO..BAND_HI) { if (k < b0) b0 = k; if (k > b1) b1 = k }
        }
        if (b1 <= b0) return IridiumState(message = "Iridium band outside the spectrum")

        // per-bin noise floor (median over time)
        val col = FloatArray(rows)
        val floorBin = FloatArray(NFFT)
        for (k in b0..b1) {
            for (r in 0 until rows) col[r] = wf[r * NFFT + k]
            col.sort()
            floorBin[k] = col[rows / 2]
        }
        val floor = floorBin.copyOfRange(b0, b1 + 1).sorted()[(b1 - b0) / 2]
        var peak = -1e9f
        val rowMs = WIN_MS / rows

        // detect bursts
        data class Hit(val row: Int, val bin: Int, val snr: Float)
        val hits = ArrayList<Hit>()
        for (r in 0 until rows) {
            var bestBin = -1; var best = SNR_THRES.toFloat()
            for (k in b0..b1) {
                val v = wf[r * NFFT + k]
                if (v > peak) peak = v
                val snr = v - floorBin[k]
                if (snr > best) { best = snr; bestBin = k }
            }
            if (bestBin >= 0) hits.add(Hit(r, bestBin, best))
        }

        val bursts = ArrayList<IridiumBurst>()
        var i = 0
        while (i < hits.size) {
            var j = i
            while (j + 1 < hits.size && hits[j + 1].row == hits[j].row + 1 &&
                   abs(hits[j + 1].bin - hits[i].bin) <= 3) j++
            val dur = (hits[j].row - hits[i].row + 1) * rowMs
            if (dur in 1.0..60.0) {
                val bin = hits.subList(i, j + 1).sumOf { it.bin } / (j - i + 1)
                val f = binFreq(bin, fs, lo)
                val snr = hits.subList(i, j + 1).maxOf { it.snr }.toDouble()
                bursts.add(IridiumBurst(hits[i].row * rowMs, dur, f, f - BAND_CENTRE, snr,
                                        abs(f - 1626.0e6) < 0.3e6, hits[i].row))
            }
            i = j + 1
        }

        // activity max-hold
        val nb = b1 - b0 + 1
        val cur = FloatArray(nb)
        for (k in b0..b1) {
            var mx = -1e9f
            for (r in 0 until rows) { val v = wf[r * NFFT + k] - floorBin[k]; if (v > mx) mx = v }
            cur[k - b0] = mx
        }
        var acc = accum
        if (acc == null || acc.size != nb) { acc = cur.copyOf(); accum = acc }
        else for (k in 0 until nb) { acc[k] = maxOf(cur[k], acc[k] * ACCUM_DECAY.toFloat()) }

        // stats
        totalWinMs += WIN_MS
        totalBursts += bursts.size
        val rate = if (totalWinMs > 0) totalBursts / (totalWinMs / 1000.0) else 0.0
        rateAvg += 0.3 * (rate - rateAvg)
        val verdict = when {
            bursts.size >= 3 -> "Iridium active: ${bursts.size} bursts in %.0f ms".format(WIN_MS)
            bursts.isNotEmpty() -> "Weak activity (${bursts.size} bursts) — check antenna / sky"
            else -> "No burst — band quiet or antenna masked"
        }
        return IridiumState(
            floorDb = floor, peakDb = peak,
            bursts = bursts.sortedByDescending { it.snrDb },
            burstRate = rateAvg, totalBursts = totalBursts,
            activity = acc, actB0 = b0, actB1 = b1,
            message = verdict,
        )
    }
}
