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

    /**
     * Spectrogram of RF channel [ch] (1-based): [nrow] time rows x [nfft] bins, dB, fftshifted
     * (bin 0 = LO - fs/2), over [winMs] of IF. Returns rows*nfft floats (rows = size/nfft).
     * Base of the Iridium waterfall and burst detection.
     */
    @JvmStatic external fun nativeSpectrogram(ch: Int, nfft: Int, nrow: Int, winMs: Double): FloatArray

    /**
     * Baseband of RF channel [ch] (1-based): downmix by [offsetHz], boxcar-decimate by [decim]
     * over [durMs] starting [preMs] before row [row] of the last [nativeSpectrogram] of [ch]
     * ([row] < 0: the last [durMs]). Returns interleaved I/Q floats at fs/decim, for Iridium
     * DQPSK demod; empty if the samples have left the ring buffer.
     */
    @JvmStatic external fun nativeIridiumGrab(ch: Int, offsetHz: Double, durMs: Double, decim: Int,
                                              row: Int, preMs: Double): FloatArray

    /**
     * Continuous Iridium burst detector / extractor on RF channel [ch] (1-based, LO [lo] Hz),
     * searching [flo]..[fhi] Hz. [nativeIrdPoll] processes the IF written since the previous
     * call and fills [meta] (7 doubles per burst: input sample index of output sample 0,
     * output rate, centre Hz from the LO, SNR dB, duration ms, offset in [iq], samples) and
     * [iq] (interleaved I/Q at ~150 kS/s); returns the number of bursts, -1 if not running.
     * Two antennas (PDOA): [nativeIrdSetPair] (after [nativeIrdStart]) names a second RF channel on the
     * same LO, extracted on the same samples with the same downmix and filter into [iq2] (same offsets;
     * zeros for a burst without pair samples). [iq2] may be null.
     * [nativeIrdStats]: [frames, detected, extracted, dropped, gaps, fs, nfft, open tracks,
     * samples written].
     */
    @JvmStatic external fun nativeIrdStart(ch: Int, lo: Double, flo: Double, fhi: Double): Boolean
    @JvmStatic external fun nativeIrdPoll(meta: DoubleArray, iq: FloatArray, iq2: FloatArray?): Int
    @JvmStatic external fun nativeIrdSetPair(ch2: Int): Boolean
    @JvmStatic external fun nativeIrdStats(): DoubleArray
    @JvmStatic external fun nativeIrdStop()

    /**
     * Continuous downconverter for the Inmarsat page: follows RF channel [ch] (1-based) from
     * now on, shifted by [offsetHz] and decimated to ~48 kS/s ([nativeDdcRate]).
     * [nativeDdcRead] returns the interleaved I/Q samples produced since the previous call
     * (no gaps unless the reader falls a ring buffer behind: [nativeDdcGaps] counts restarts).
     */
    @JvmStatic external fun nativeDdcStart(ch: Int, offsetHz: Double): Boolean
    @JvmStatic external fun nativeDdcRead(): FloatArray
    @JvmStatic external fun nativeDdcRate(): Double
    @JvmStatic external fun nativeDdcGaps(): Int
    @JvmStatic external fun nativeDdcStop()

    /** Histogram of RF channel [ch] (1-based): [n, values…, I…, Q…]. */
    @JvmStatic external fun nativeGetHist(ch: Int): DoubleArray

    /** Gain of RF channel [ch] (0-based) in dB, 0 = AGC, -1 = unavailable. */
    @JvmStatic external fun nativeGetGain(ch: Int): Int
    @JvmStatic external fun nativeSetGain(ch: Int, gain: Int): Boolean

    // ---- RTK (rtk_engine.c) ----------------------------------------------------
    /** RTKLIB navigation system masks (SYS_* in rtklib.h). */
    const val SYS_GPS = 0x01
    const val SYS_GLO = 0x04
    const val SYS_GAL = 0x08
    const val SYS_QZS = 0x10
    const val SYS_CMP = 0x20

    /**
     * mode 0 kinematic / 1 static; armode 0 off, 1 continuous, 2 instantaneous, 3 fix-and-hold;
     * nf 1 = L1, 2 = L1 + L2/L5; base position from RTCM 1005/1006 or manual (deg, deg, m);
     * posPath = RTKLIB .pos output file, "" = none.
     */
    @JvmStatic external fun nativeRtkConfig(
        mode: Int, armode: Int, nf: Int, ratio: Double, navsys: Int, elmask: Double,
        baseFromRtcm: Boolean, baseLat: Double, baseLon: Double, baseH: Double, posPath: String,
    )
    /** Experimental per-satellite GPS L2 phase correction "G05=-0.35,G14=0.27,..." (cycles), "" = off. */
    @JvmStatic external fun nativeRtkL2Corr(table: String)
    /** Rover L2 antenna offset E, N, U in metres relative to the L1 antenna (0,0,0 = one antenna). */
    @JvmStatic external fun nativeRtkL2AntOffset(e: Double, n: Double, u: Double)
    /** TDCP cycle-slip detector on the rover observations (off by default). thr in metres (<= 0: 0.05), mode 0 greedy / 1 consensus. */
    @JvmStatic external fun nativeRtkTdcp(on: Int, thr: Double, mode: Int)
    /** No FIX output during the first `sec` seconds after nativeRtkStart (0 = off). */
    @JvmStatic external fun nativeRtkFixGuard(sec: Double)
    /** C/N0 weighting of the rover code: k (m^2 at snr0 dB-Hz) for L1 and L2; on = 0: off. */
    @JvmStatic external fun nativeRtkCn0Weight(on: Int, kc1: Double, kc2: Double, snr0: Double)
    /** No FIX with fewer than n double-difference ambiguities (0 = off). */
    @JvmStatic external fun nativeRtkMinAmb(n: Int)
    @JvmStatic external fun nativeRtkStart()
    @JvmStatic external fun nativeRtkStop()
    /** Base station RTCM3 bytes received from the NTRIP caster. */
    @JvmStatic external fun nativeRtkInput(data: ByteArray, len: Int)
    /** Status array, layout in RtkStatus.from(). */
    @JvmStatic external fun nativeRtkStatus(): DoubleArray
    /** \$GPGGA of the rover single-point solution ("" if none), sent to VRS mountpoints. */
    @JvmStatic external fun nativeRtkGga(): String
    /** Last diagnostic of the RTK engine (rtkpos error or epoch summary). */
    @JvmStatic external fun nativeRtkMessage(): String
    /** RTKLIB trace to [path] at [level] (0 = off). */
    @JvmStatic external fun nativeRtkTrace(path: String, level: Int)

    // ---- interference mitigation (ifm.c) ---------------------------------------
    @JvmStatic external fun nativeIfmReset()
    /** Notch frequencies (Hz from the LO) of RF channel [ch] (0-based); empty array = none. */
    @JvmStatic external fun nativeIfmSetNotches(ch: Int, freqs: DoubleArray)
    @JvmStatic external fun nativeIfmSetBlanking(on: Boolean)
    /** [pulse fraction, pulse events, blanked fraction, notches] since the previous call. */
    @JvmStatic external fun nativeIfmStats(ch: Int): DoubleArray
}
