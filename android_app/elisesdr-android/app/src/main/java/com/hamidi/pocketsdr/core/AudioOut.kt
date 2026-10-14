// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

/** Mono 16-bit audio stream opened by [AudioOut.open]. */
interface AudioSink {
    fun write(pcm: ShortArray)
    fun close()
}

/**
 * Audio output of the platform, set by the app shell: Android plays on the speaker,
 * Linux sends to the PulseAudio/PipeWire sink "jaero" read by the JAERO decoder.
 * Null: no audio output on this platform.
 */
object AudioOut {
    var open: ((sampleRate: Int) -> AudioSink?)? = null
    /** Audible output (speakers) when it differs from [open] (Linux: default sink, not "jaero"). */
    var openSpeaker: ((sampleRate: Int) -> AudioSink?)? = null

    /** Opens the audible output: [openSpeaker] if set, else [open]. */
    fun speaker(sampleRate: Int): AudioSink? = (openSpeaker ?: open)?.invoke(sampleRate)
    /** Where the audio goes, shown on the Inmarsat page. */
    var target: String = ""
}
