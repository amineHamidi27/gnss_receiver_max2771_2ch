// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch

package com.hamidi.pocketsdr.core

import com.hamidi.pocketsdr.BuildConfig

/**
 * Iridium AMBE vocoder (JNI, libir77voice.so = osmo-ir77 codec, AGPL-3.0-or-later).
 *
 * Input: frames from [IridiumVoiceChannel.decode], concatenated, [IridiumVoiceChannel.WORDS_PER_FRAME]
 * Longs per frame. Output: 8 kHz mono PCM, [IridiumVoiceChannel.SAMPLES_PER_FRAME] samples per frame
 * (one burst = 2 frames = 90 ms). [decodeAll] uses one fresh decoder per call; live playback uses a
 * persistent native stream so decoder state carries across bursts on the selected channel.
 *
 * Note: mbelib cannot be used here. Iridium AMBE has its own frame format (103 bits, Golay/Hamming
 * FEC) and parameter quantization tables; mbelib only implements the DMR/D-STAR/P25 variants.
 *
 * PATENTS: AMBE is a DVSI codec covered by patents in some countries. The native library is only
 * built and loaded when BuildConfig.IRIDIUM_VOICE is true (debug builds by default, see README_voice.md).
 */
object AmbeDecoder {
    /** True when the feature is compiled in and libir77voice.so loaded. */
    val available: Boolean by lazy {
        BuildConfig.IRIDIUM_VOICE && runCatching { System.loadLibrary("ir77voice") }.isSuccess
    }

    /** Frames (2 Longs each) -> PCM; empty array on malformed input. Call only when [available]. */
    external fun decodeAll(frames: LongArray): ShortArray

    @Synchronized
    fun startStream(): Boolean = BuildConfig.IRIDIUM_VOICE && available && nativeStartStream()

    @Synchronized
    fun decodeStream(frames: LongArray): ShortArray =
        if (available && frames.isNotEmpty() && frames.size % IridiumVoiceChannel.WORDS_PER_FRAME == 0)
            nativeDecodeStream(frames) else ShortArray(0)

    @Synchronized
    fun stopStream() {
        if (BuildConfig.IRIDIUM_VOICE) nativeStopStream()
    }

    private external fun nativeStartStream(): Boolean
    private external fun nativeDecodeStream(frames: LongArray): ShortArray
    private external fun nativeStopStream()
}
