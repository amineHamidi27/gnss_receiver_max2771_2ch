// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlin.math.PI
import kotlin.math.abs
import kotlin.math.cos
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.sin

data class InmarsatState(
    val running: Boolean = false,
    val message: String = "",
    val carrierHz: Double = InmarsatEngine.DEFAULT_CARRIER,
    val ch: Int = 2,
    val loMHz: Double = 0.0,
    val rate: Double = 0.0,
    /** Power in the +-0.9 kHz band around the carrier, dB above the noise 3-6 kHz away. */
    val levelDb: Double = 0.0,
    /** Spectrum +-[InmarsatEngine.SPAN_HZ] around the carrier, dB above the noise. */
    val spectrum: FloatArray = FloatArray(0),
    val audioOn: Boolean = false,
    val audioTarget: String = "",
    val seconds: Double = 0.0,
    val gaps: Int = 0,
)

/**
 * Inmarsat L-band page (1525-1559 MHz): follows one narrow carrier with the native
 * downconverter, shows its spectrum and level, and sends it as audio (carrier at 1 kHz,
 * +-1.1 kHz band) to [AudioOut] so that a decoder such as JAERO (AERO 600/1200 bps) can read it.
 * Found on 2026-10-12: continuous carrier at 1554.8953 MHz, antenna towards 208 deg.
 */
object InmarsatEngine {
    const val DEFAULT_CARRIER = 1554.8953e6
    const val BAND_LO = 1525.0e6
    const val BAND_HI = 1559.0e6
    const val SPAN_HZ = 6000.0
    private const val AUDIO_CENTER = 1000.0
    private const val NFFT = 2048
    private const val NTAP = 255

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Default)
    private val _state = MutableStateFlow(InmarsatState())
    val state: StateFlow<InmarsatState> = _state.asStateFlow()
    private var job: Job? = null
    @Volatile private var restart = false

    fun start() {
        if (_state.value.running) return
        _state.value = _state.value.copy(running = true, message = "Waiting for the receiver…")
        restart = true
        job = scope.launch { loop() }
    }

    fun stop() {
        job?.cancel(); job = null
        NativeSdr.nativeDdcStop()
        closeAudio()
        _state.value = _state.value.copy(running = false, message = "")
    }

    fun setCarrier(hz: Double) {
        _state.value = _state.value.copy(carrierHz = hz.coerceIn(BAND_LO - 10e6, BAND_HI + 10e6))
        restart = true
    }

    fun setChannel(ch: Int) { _state.value = _state.value.copy(ch = ch); restart = true }

    fun setAudio(on: Boolean) {
        if (!on) closeAudio()
        _state.value = _state.value.copy(audioOn = on, audioTarget = if (on) AudioOut.target else "")
    }

    // ---- processing -----------------------------------------------------------------
    private var sink: AudioSink? = null
    private var hist = ComplexRing(48000)                 // last ~1 s of baseband for the spectrum
    private var firR = DoubleArray(NTAP); private var firI = DoubleArray(NTAP); private var firK = 0
    private var taps = DoubleArray(0)
    private var tapsRate = 0.0                            // DDC rate the taps were made for
    private var audioPhase = 0.0
    private var agc = 0.0
    private var total = 0L

    private fun closeAudio() { runCatching { sink?.close() }; sink = null }

    private suspend fun loop() {
        while (currentCoroutineContext().isActive) {
            val rx = ReceiverEngine.state.value
            val st = _state.value
            if (rx.state != ReceiverState.RUNNING) {
                _state.value = st.copy(message = "Start the receiver with pocket_board_INMARSAT_1553MHz.conf (Device tab)")
                restart = true; delay(500); continue
            }
            val ch = st.ch.coerceIn(1, max(1, rx.rf.nrfch))
            val lo = rx.rf.lo.getOrElse(ch - 1) { 0.0 }
            val fs = rx.rf.fs
            val off = st.carrierHz - lo
            if (lo == 0.0 || abs(off) > 0.4 * fs) {
                _state.value = st.copy(loMHz = lo / 1e6, message =
                    "CH$ch is at %.3f MHz: the carrier is outside its band — use pocket_board_INMARSAT_1553MHz.conf".format(lo / 1e6))
                restart = true; delay(500); continue
            }
            if (restart) {
                restart = false
                if (!NativeSdr.nativeDdcStart(ch, off)) { delay(500); restart = true; continue }
                hist = ComplexRing(48000); firR.fill(0.0); firI.fill(0.0); firK = 0
                audioPhase = 0.0; agc = 0.0; total = 0
            }
            val rate = NativeSdr.nativeDdcRate()
            if (rate > 0 && rate != tapsRate) {                 // new sampling rate: new filter
                taps = lowpass(1100.0 / rate); tapsRate = rate; closeAudio()
            }
            val iq = NativeSdr.nativeDdcRead()
            val n = iq.size / 2
            if (n > 0) {
                total += n
                for (k in 0 until n) hist.add(iq[2 * k].toDouble(), iq[2 * k + 1].toDouble())
                if (st.audioOn) audio(iq, n, rate)
            }
            val (spec, level) = spectrum(rate)
            _state.value = _state.value.copy(
                message = "", loMHz = lo / 1e6, rate = rate, spectrum = spec, levelDb = level,
                seconds = total / max(rate, 1.0), gaps = NativeSdr.nativeDdcGaps(),
                audioTarget = if (_state.value.audioOn) AudioOut.target else "",
            )
            delay(100)
        }
    }

    /** +-1.1 kHz band around the carrier, moved to [AUDIO_CENTER] Hz, real part, AGC -> 16-bit. */
    private fun audio(iq: FloatArray, n: Int, rate: Double) {
        if (sink == null) {
            val open = AudioOut.open ?: run { setAudio(false); return }
            sink = open(rate.toInt()) ?: run {
                setAudio(false); _state.value = _state.value.copy(message = "No audio output"); return
            }
        }
        val pcm = ShortArray(n)
        val dph = 2 * PI * AUDIO_CENTER / rate
        for (k in 0 until n) {
            firR[firK] = iq[2 * k].toDouble(); firI[firK] = iq[2 * k + 1].toDouble()
            firK = (firK + 1) % NTAP
            var yr = 0.0; var yi = 0.0
            for (t in 0 until NTAP) {
                val j = (firK + t) % NTAP
                yr += taps[t] * firR[j]; yi += taps[t] * firI[j]
            }
            val a = yr * cos(audioPhase) - yi * sin(audioPhase)
            audioPhase += dph; if (audioPhase > 2 * PI) audioPhase -= 2 * PI
            agc = if (agc == 0.0) abs(a) + 1e-9 else 0.9995 * agc + 0.0005 * abs(a)
            pcm[k] = (a / agc * 0.15 * 32767).coerceIn(-32767.0, 32767.0).toInt().toShort()
        }
        runCatching { sink?.write(pcm) }.onFailure { closeAudio(); setAudio(false) }
    }

    /** Averaged spectrum of the last second, +-SPAN_HZ, dB above the noise 3-6 kHz away. */
    private fun spectrum(rate: Double): Pair<FloatArray, Double> {
        val m = hist.size / NFFT
        if (m < 2 || rate <= 0) return FloatArray(0) to 0.0
        val acc = DoubleArray(NFFT)
        val re = DoubleArray(NFFT); val im = DoubleArray(NFFT)
        for (f in 0 until m) {
            for (k in 0 until NFFT) {
                val w = 0.5 - 0.5 * cos(2 * PI * k / (NFFT - 1))
                re[k] = hist.re(hist.size - (m - f) * NFFT + k) * w
                im[k] = hist.im(hist.size - (m - f) * NFFT + k) * w
            }
            fft(re, im)
            for (k in 0 until NFFT) acc[(k + NFFT / 2) % NFFT] += re[k] * re[k] + im[k] * im[k]
        }
        val df = rate / NFFT
        fun bin(hz: Double) = (NFFT / 2 + hz / df).toInt().coerceIn(0, NFFT - 1)
        val noise = (bin(3000.0)..bin(6000.0)).map { acc[it] }.sorted().let { it[it.size / 2] }
            .let { (it + (bin(-6000.0)..bin(-3000.0)).map { k -> acc[k] }.sorted().let { l -> l[l.size / 2] }) / 2 }
        val band = (bin(-900.0)..bin(900.0)).map { acc[it] }.average()
        val out = FloatArray(bin(SPAN_HZ) - bin(-SPAN_HZ) + 1) { i ->
            (10 * log10(acc[bin(-SPAN_HZ) + i] / noise)).toFloat()
        }
        return out to 10 * log10(band / noise)
    }

    private fun lowpass(fc: Double): DoubleArray {
        val h = DoubleArray(NTAP) { k ->
            val m = k - (NTAP - 1) / 2.0
            val s = if (m == 0.0) 2 * fc else sin(2 * PI * fc * m) / (PI * m)
            s * (0.54 - 0.46 * cos(2 * PI * k / (NTAP - 1)))
        }
        val sum = h.sum(); for (k in h.indices) h[k] /= sum
        return h
    }

    private fun fft(re: DoubleArray, im: DoubleArray) {
        val n = re.size
        var j = 0
        for (i in 1 until n) {
            var bit = n shr 1
            while (j and bit != 0) { j = j xor bit; bit = bit shr 1 }
            j = j xor bit
            if (i < j) { var t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t }
        }
        var len = 2
        while (len <= n) {
            val ang = -2 * PI / len
            for (i in 0 until n step len) for (k in 0 until len / 2) {
                val wr = cos(ang * k); val wi = sin(ang * k)
                val a = i + k; val b = a + len / 2
                val xr = re[b] * wr - im[b] * wi; val xi = re[b] * wi + im[b] * wr
                re[b] = re[a] - xr; im[b] = im[a] - xi; re[a] += xr; im[a] += xi
            }
            len = len shl 1
        }
    }

    /** Fixed-size ring of complex samples, index 0 = oldest. */
    private class ComplexRing(private val cap: Int) {
        private val r = DoubleArray(cap); private val i = DoubleArray(cap)
        private var head = 0
        var size = 0; private set
        fun add(a: Double, b: Double) { r[head] = a; i[head] = b; head = (head + 1) % cap; if (size < cap) size++ }
        private fun idx(k: Int) = (head - size + k + cap) % cap
        fun re(k: Int) = r[idx(k)]
        fun im(k: Int) = i[idx(k)]
    }

}
