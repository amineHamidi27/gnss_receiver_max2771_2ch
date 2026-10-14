// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.desktop

import com.hamidi.pocketsdr.core.AudioSink
import java.io.OutputStream

/**
 * Linux audio output through `pacat`, 16-bit mono.
 * [open]: Inmarsat page, to the PulseAudio/PipeWire null sink "jaero" (created if missing); the
 * JAERO decoder reads its monitor, nothing is heard on the speakers.
 * [openSpeaker]: Iridium voice, to the default sink (speakers / headphones).
 */
object PulseAudioOut {
    const val SINK = "jaero"

    fun open(rate: Int): AudioSink? = runCatching { ensureSink() }.getOrNull()?.let { pacat(rate, SINK) }

    fun openSpeaker(rate: Int): AudioSink? = pacat(rate, null)

    private fun pacat(rate: Int, device: String?): AudioSink? = runCatching {
        val cmd = mutableListOf("pacat", "--playback", "--raw", "--rate=$rate",
                                "--format=s16le", "--channels=1", "--latency-msec=200")
        if (device != null) cmd += "--device=$device"
        val p = ProcessBuilder(cmd).redirectErrorStream(true).start()
        object : AudioSink {
            private val out: OutputStream = p.outputStream
            override fun write(pcm: ShortArray) {
                val b = ByteArray(pcm.size * 2)
                for (i in pcm.indices) { b[2 * i] = pcm[i].toByte(); b[2 * i + 1] = (pcm[i].toInt() shr 8).toByte() }
                out.write(b); out.flush()
            }
            override fun close() { runCatching { out.close() }; p.destroy() }
        }
    }.getOrNull()

    private fun ensureSink() {
        val list = ProcessBuilder("pactl", "list", "short", "sinks").start().inputStream.bufferedReader().readText()
        if (list.lines().none { it.split('\t').getOrNull(1) == SINK }) {
            ProcessBuilder("pactl", "load-module", "module-null-sink", "sink_name=$SINK",
                           "sink_properties=device.description=JAERO").start().waitFor()
        }
    }
}
