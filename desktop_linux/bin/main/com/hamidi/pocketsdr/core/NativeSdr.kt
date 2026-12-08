// SPDX-License-Identifier: BSD-2-Clause
// Copyright (c) 2026 Mohamed Amine Hamidi Touati

package com.hamidi.pocketsdr.core

internal object NativeSdr {
    init {
        System.loadLibrary("pocketsdr_jni")
    }

    external fun nativeInit(fftwWisdom: String)
    external fun nativeGetVersion(): String
    external fun nativeStartDevice(
        fd: Int,
        sigs: Array<String>,
        prns: IntArray,
        confFile: String,
        strTypes: IntArray,
        strPaths: Array<String>,
        opt: String,
    ): Boolean
    external fun nativeStop()
    external fun nativeGetState(): Int
    external fun nativeGetRfInfo(): DoubleArray
    external fun nativeGetChannels(): String
    external fun nativeGetPvt(): String
    external fun nativeGetPsd(ch: Int, n: Int): FloatArray
    external fun nativeSpectrogram(ch: Int, nfft: Int, nrow: Int, winMs: Double): FloatArray
}
