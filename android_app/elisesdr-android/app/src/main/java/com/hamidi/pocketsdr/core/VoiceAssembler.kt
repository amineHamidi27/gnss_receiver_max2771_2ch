// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import kotlin.math.abs

/**
 * Groups channel-decoded voice bursts into calls and writes each finished call as a WAV file.
 *
 * A call is a run of bursts with less than [gapMs] between them. Bursts are also split by
 * direction and by frequency (a burst joins an open call only if it is within [freqTolHz] of the
 * call's last burst): without that, the downlink and uplink of one call, or two calls in view at the
 * same time, would be interleaved in one file. Pass uplink = false and freqHz = NaN to group by
 * wall clock only.
 *
 * Not thread-safe: used from the IridiumEngine Sink coroutine only. Bursts may arrive slightly out
 * of order (2 demod workers); they are sorted by time when the call is closed.
 */
class VoiceAssembler(
    private val outDir: () -> File?,
    private val vocoder: (LongArray) -> ShortArray = AmbeDecoder::decodeAll,
    private val gapMs: Long = GAP_MS,
    private val freqTolHz: Double = FREQ_TOL_HZ,
) {
    companion object {
        const val GAP_MS = 300L
        const val FREQ_TOL_HZ = 20e3            // Doppler drifts < 1 kHz/s; channels are 41.667 kHz apart
        const val MAX_CALL_MS = 10 * 60_000L    // force-close very long calls (memory)
        const val SAMPLE_RATE = 8000

        /** WAV output folder, set by the UI (getExternalFilesDir("iridium")); null = no file. */
        @Volatile var outputDir: File? = null
    }

    private class Burst(val wallMs: Long, val frames: List<LongArray>)

    private class Call(val uplink: Boolean, var freqHz: Double, val startMs: Long) {
        var lastMs = startMs
        val bursts = ArrayList<Burst>()
    }

    private val open = ArrayList<Call>()

    /** Adds one voice burst (the 2 frames of [IridiumVoiceChannel.decode]). */
    fun add(wallMs: Long, frames: List<LongArray>, uplink: Boolean = false, freqHz: Double = Double.NaN) {
        // a call whose last burst is more than gapMs old is finished: it is closed by the next
        // flushIfGap(), never extended (Sink calls add() before flushIfGap())
        val call = open.firstOrNull {
            it.uplink == uplink && wallMs - it.lastMs <= gapMs &&
                (freqHz.isNaN() || it.freqHz.isNaN() || abs(it.freqHz - freqHz) < freqTolHz)
        } ?: Call(uplink, freqHz, wallMs).also { open += it }
        call.bursts += Burst(wallMs, frames)
        if (wallMs > call.lastMs) call.lastMs = wallMs
        if (!freqHz.isNaN()) call.freqHz = freqHz
    }

    /** Closes the calls silent for more than [gapMs] at [nowMs] (or too long); one message per call. */
    fun flushIfGap(nowMs: Long): List<IridiumMessageItem> {
        if (open.isEmpty()) return emptyList()
        val done = open.filter { nowMs - it.lastMs > gapMs || it.lastMs - it.startMs > MAX_CALL_MS }
        if (done.isEmpty()) return emptyList()
        open.removeAll(done.toSet())
        return done.map { close(it) }
    }

    /** Closes every open call (e.g. on stop). */
    fun flushAll(): List<IridiumMessageItem> = open.map { close(it) }.also { open.clear() }

    private fun close(c: Call): IridiumMessageItem {
        val bursts = c.bursts.sortedBy { it.wallMs }
        val frames = bursts.flatMap { it.frames }
        val words = LongArray(frames.size * IridiumVoiceChannel.WORDS_PER_FRAME)
        for ((i, f) in frames.withIndex()) f.copyInto(words, i * IridiumVoiceChannel.WORDS_PER_FRAME)
        // speech frames: first 4 parameter bits != 1111 (IridiumVoiceChannel.classify)
        val speech = frames.count { (it[0] ushr 60).toInt() != 0xf }
        val dir = if (c.uplink) "UL" else "DL"
        val durS = frames.size * IridiumVoiceChannel.SAMPLES_PER_FRAME / SAMPLE_RATE.toDouble()
        val freq = if (c.freqHz.isNaN()) "" else ", %.3f MHz".format(Locale.US, c.freqHz / 1e6)
        val summary = "Voice $dir$freq, %.1f s, ${bursts.size} bursts, ${100 * speech / maxOf(1, frames.size)} %% speech"
            .format(Locale.US, durS)
        val path = runCatching {
            val dir0 = outDir() ?: return@runCatching "(no output folder)"
            val pcm = vocoder(words)
            val f = File(dir0.apply { mkdirs() }, fileName(c.startMs, dir, c.freqHz))
            Wav.write(f, pcm, SAMPLE_RATE)
            f.absolutePath
        }.getOrElse { "(write failed: ${it.message})" }
        return IridiumMessageItem("Voice", c.startMs, c.uplink, summary, path)
    }

    private fun fileName(ms: Long, dir: String, freqHz: Double): String {
        val t = SimpleDateFormat("yyyyMMdd_HHmmss_SSS'Z'", Locale.US).apply { timeZone = TimeZone.getTimeZone("UTC") }
        val f = if (freqHz.isNaN()) "" else "_%.0fkHz".format(Locale.US, freqHz / 1e3)
        return "iridium_voice_${t.format(Date(ms))}_$dir$f.wav"
    }
}

/** Minimal PCM WAV (RIFF) writer: 16-bit little-endian, mono by default. */
object Wav {
    const val HEADER_SIZE = 44

    fun header(numSamples: Int, sampleRate: Int, channels: Int = 1, bitsPerSample: Int = 16): ByteArray {
        val blockAlign = channels * bitsPerSample / 8
        val dataSize = numSamples * blockAlign
        val b = java.nio.ByteBuffer.allocate(HEADER_SIZE).order(java.nio.ByteOrder.LITTLE_ENDIAN)
        b.put("RIFF".toByteArray(Charsets.US_ASCII)).putInt(36 + dataSize).put("WAVE".toByteArray(Charsets.US_ASCII))
        b.put("fmt ".toByteArray(Charsets.US_ASCII)).putInt(16)
            .putShort(1)                                    // PCM
            .putShort(channels.toShort())
            .putInt(sampleRate)
            .putInt(sampleRate * blockAlign)                // byte rate
            .putShort(blockAlign.toShort())
            .putShort(bitsPerSample.toShort())
        b.put("data".toByteArray(Charsets.US_ASCII)).putInt(dataSize)
        return b.array()
    }

    fun bytes(pcm: ShortArray, sampleRate: Int): ByteArray {
        val b = java.nio.ByteBuffer.allocate(HEADER_SIZE + 2 * pcm.size).order(java.nio.ByteOrder.LITTLE_ENDIAN)
        b.put(header(pcm.size, sampleRate))
        for (s in pcm) b.putShort(s)
        return b.array()
    }

    fun write(f: File, pcm: ShortArray, sampleRate: Int) = f.writeBytes(bytes(pcm, sampleRate))
}
