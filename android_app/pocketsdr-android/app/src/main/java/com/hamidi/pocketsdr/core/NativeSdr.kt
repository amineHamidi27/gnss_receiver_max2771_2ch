// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati
// Part of gnss_receiver_max2771 - https://github.com/amineHamidi27/gnss_receiver_max2771_2ch
// Uses the Pocket SDR core by Tomoji Takasu (BSD-2-Clause), https://github.com/tomojitakasu/PocketSDR

package com.hamidi.pocketsdr.core

/**
 * JNI bindings to the Pocket SDR core (app/src/main/cpp/pocketsdr_jni.c).
 *
 * Signatures must stay in sync with the C side. All calls are thread-safe.
 */
object NativeSdr {
    init {
        System.loadLibrary("pocketsdr_jni")
    }

    /** Stream types, same values as SDR_STR_* in pocket_sdr.h. */
    const val STR_NMEA = 1
    const val STR_RTCM3 = 2
    const val STR_LOG = 3
    const val STR_IFDATA = 4

    /** IF data formats, same values as SDR_FMT_* in pocket_sdr.h. */
    const val FMT_INT8 = 1
    const val FMT_INT8X2 = 2
    const val FMT_RAW8 = 3
    const val FMT_RAW16 = 4

    @JvmStatic external fun nativeInit(fftwWisdom: String)
    @JvmStatic external fun nativeGetVersion(): String
    @JvmStatic external fun nativeSetOption(key: String, value: Double)

    @JvmStatic external fun nativeStartDevice(
        fd: Int,
        sigs: Array<String>,
        prns: IntArray,
        confFile: String,
        strTypes: IntArray,
        strPaths: Array<String>,
        opt: String,
    ): Boolean

    @JvmStatic external fun nativeStartFile(
        file: String,
        sigs: Array<String>,
        prns: IntArray,
        fmt: Int,
        fs: Double,
        fo: DoubleArray,
        iq: IntArray,
        bits: IntArray,
        toff: Double,
        tscale: Double,
        strTypes: IntArray,
        strPaths: Array<String>,
        opt: String,
    ): Boolean

    @JvmStatic external fun nativeStop()

    /** 0: stopped, 1: running, 2: finished (file replay ended). */
    @JvmStatic external fun nativeGetState(): Int

    @JvmStatic external fun nativeGetRfInfo(): DoubleArray
    @JvmStatic external fun nativeGetChannels(): String
    @JvmStatic external fun nativeGetPvt(): String

    /** PSD of RF channel [ch] (1-based), [n] points, dB/Hz. */
    @JvmStatic external fun nativeGetPsd(ch: Int, n: Int): FloatArray

    /** Histogram of RF channel [ch] (1-based): [n, values…, I…, Q…]. */
    @JvmStatic external fun nativeGetHist(ch: Int): DoubleArray

    /** Gain of RF channel [ch] (0-based) in dB, 0 = AGC, -1 = unavailable. */
    @JvmStatic external fun nativeGetGain(ch: Int): Int
    @JvmStatic external fun nativeSetGain(ch: Int, gain: Int): Boolean
}
